"""Regras da internação: internar, registrar evolução e dar alta (RF13)."""

from django.db import transaction
from django.utils import timezone

from clinico.models import Consulta
from recepcao.models import StatusAtendimento

from .models import Internacao


class RegraInternacaoError(Exception):
    """Operação recusada por uma regra de negócio; a mensagem é exibida ao usuário."""


def internados():
    return Internacao.objects.filter(data_alta__isnull=True).select_related('atendimento__animal__tutor', 'veterinario')


def leito_ocupado(leito):
    return internados().filter(leito__iexact=leito.strip()).first()


@transaction.atomic
def internar(internacao, consulta, veterinario):
    """Encerra a consulta e abre a internação (EM_ATENDIMENTO → INTERNADO)."""
    consulta = Consulta.objects.select_for_update().select_related('atendimento__animal').get(pk=consulta.pk)
    atendimento = consulta.atendimento
    if consulta.finalizada or atendimento.status != StatusAtendimento.EM_ATENDIMENTO:
        raise RegraInternacaoError('Só é possível internar a partir de uma consulta em andamento.')
    # Serializa a escolha de leito: dois internamentos simultâneos não pegam o mesmo leito.
    list(internados().select_for_update())
    internacao.leito = internacao.leito.strip()
    ocupante = leito_ocupado(internacao.leito)
    if ocupante:
        raise RegraInternacaoError(f'O leito {internacao.leito} está ocupado por {ocupante.animal.nome}.')
    agora = timezone.now()
    internacao.atendimento = atendimento
    internacao.consulta = consulta
    internacao.veterinario = veterinario
    internacao.data_entrada = agora
    internacao.save()
    consulta.finalizada_em = agora
    consulta.save()
    atendimento.status = StatusAtendimento.INTERNADO
    atendimento.save()
    return internacao


def registrar_evolucao(evolucao, internacao, profissional):
    """Evoluções podem ser registradas em qualquer dia e horário (plantões – RN04)."""
    # consulta o banco: a alta pode ter sido dada depois que a ficha foi aberta
    if Internacao.objects.filter(pk=internacao.pk, data_alta__isnull=False).exists():
        raise RegraInternacaoError('A internação já recebeu alta.')
    evolucao.internacao = internacao
    evolucao.profissional = profissional
    evolucao.data_hora = timezone.now()
    evolucao.save()
    return evolucao


@transaction.atomic
def dar_alta(internacao, resumo, veterinario):
    internacao = Internacao.objects.select_for_update().select_related('atendimento').get(pk=internacao.pk)
    if not internacao.ativa:
        raise RegraInternacaoError('A internação já recebeu alta.')
    if not resumo.strip():
        raise RegraInternacaoError('Informe o resumo da alta.')
    internacao.data_alta = timezone.now()
    internacao.resumo_alta = resumo.strip()
    internacao.alta_por = veterinario
    internacao.save()
    atendimento = internacao.atendimento
    atendimento.status = StatusAtendimento.FINALIZADO
    atendimento.save()
    return internacao
