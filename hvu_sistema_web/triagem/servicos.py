"""Triagem e fila de atendimento (RF08, RF09 · RN02, RN03, RN17, RN18)."""

from django.db import transaction
from django.utils import timezone

from recepcao.models import Atendimento, StatusAtendimento

from .models import expressao_prioridade


class RegraTriagemError(Exception):
    """Operação recusada por uma regra de negócio; a mensagem é exibida ao usuário."""


def fila(turno=None):
    """Fila de atendimento: gravidade primeiro e, no mesmo nível, ordem de chegada (RF09).

    Só entram animais já triados (RN03): a triagem é o que coloca o atendimento em ``NA_FILA``.
    """
    atendimentos = (
        Atendimento.objects.filter(status=StatusAtendimento.NA_FILA)
        .select_related('triagem', 'animal__tutor')
        .annotate(prioridade=expressao_prioridade())
    )
    if turno:
        atendimentos = atendimentos.filter(turno=turno)
    return atendimentos.order_by('prioridade', 'data_hora_chegada', 'pk')


def aguardando_triagem():
    return (
        Atendimento.objects.filter(status=StatusAtendimento.AGUARDANDO_TRIAGEM)
        .select_related('animal__tutor', 'agendamento')
        .order_by('data_hora_chegada', 'pk')
    )


def _atualizar_atendimento_e_animal(triagem, atendimento):
    atendimento.turno = triagem.turno_encaminhado
    atendimento.save()
    if triagem.peso:
        animal = atendimento.animal
        animal.peso = triagem.peso
        animal.save()


@transaction.atomic
def registrar_triagem(triagem, atendimento, profissional):
    """Grava a triagem e coloca o atendimento na fila do turno escolhido."""
    atendimento = Atendimento.objects.select_for_update().select_related('animal').get(pk=atendimento.pk)
    if atendimento.status != StatusAtendimento.AGUARDANDO_TRIAGEM:
        raise RegraTriagemError(f'O atendimento de {atendimento.animal.nome} não está aguardando triagem.')
    triagem.atendimento = atendimento
    triagem.profissional = profissional
    triagem.data_hora = timezone.now()
    triagem.save()
    atendimento.status = StatusAtendimento.NA_FILA
    _atualizar_atendimento_e_animal(triagem, atendimento)
    return triagem


@transaction.atomic
def reclassificar_triagem(triagem):
    """Atualiza a triagem de quem ainda está na fila (ex.: piora do quadro)."""
    atendimento = Atendimento.objects.select_for_update().select_related('animal').get(pk=triagem.atendimento_id)
    if atendimento.status != StatusAtendimento.NA_FILA:
        raise RegraTriagemError('Só é possível reclassificar animais que ainda estão na fila.')
    triagem.save()
    _atualizar_atendimento_e_animal(triagem, atendimento)
    return triagem
