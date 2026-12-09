"""Fluxo do atendimento clínico: chamar da fila, finalizar e registrar resultados (RF10–RF12)."""

from django.db import transaction
from django.utils import timezone

from recepcao.models import Atendimento, StatusAtendimento
from triagem.servicos import fila

from .models import Consulta


class RegraClinicaError(Exception):
    """Operação recusada por uma regra de negócio; a mensagem é exibida ao usuário."""


@transaction.atomic
def iniciar_consulta(atendimento, veterinario):
    """Tira o animal da fila (NA_FILA → EM_ATENDIMENTO) e abre a consulta."""
    atendimento = Atendimento.objects.select_for_update().select_related('animal').get(pk=atendimento.pk)
    if atendimento.status != StatusAtendimento.NA_FILA:
        raise RegraClinicaError(f'{atendimento.animal.nome} não está mais na fila.')
    atendimento.status = StatusAtendimento.EM_ATENDIMENTO
    atendimento.save()
    return Consulta.objects.create(atendimento=atendimento, veterinario=veterinario, data_hora=timezone.now())


def chamar_proximo(veterinario, turno=None):
    """Chama o primeiro da fila (gravidade + chegada).

    Se outro veterinário o chamou ao mesmo tempo, tenta o seguinte.
    """
    for atendimento in fila(turno):
        try:
            return iniciar_consulta(atendimento, veterinario)
        except RegraClinicaError:
            continue
    return None


@transaction.atomic
def finalizar_consulta(consulta):
    """Encerra a consulta e o atendimento. Exige diagnóstico e conduta (RF10)."""
    consulta = Consulta.objects.select_for_update().select_related('atendimento').get(pk=consulta.pk)
    if consulta.finalizada:
        raise RegraClinicaError('Esta consulta já foi finalizada.')
    faltando = [
        nome
        for nome, valor in (('diagnóstico', consulta.diagnostico), ('conduta', consulta.conduta))
        if not valor.strip()
    ]
    if faltando:
        raise RegraClinicaError(f'Preencha {" e ".join(faltando)} antes de finalizar.')
    consulta.finalizada_em = timezone.now()
    consulta.save()
    atendimento = consulta.atendimento
    atendimento.status = StatusAtendimento.FINALIZADO
    atendimento.save()
    return consulta


def registrar_resultado(exame, usuario):
    """Marca data e autor do resultado (o primeiro registro; correções mantêm a data original)."""
    if exame.data_resultado is None:
        exame.data_resultado = timezone.now()
        exame.resultado_por = usuario
    exame.save()
    return exame
