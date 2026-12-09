"""Regras da recepção que precisam de transação e bloqueio (RF06, RF07)."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from cadastros.models import Animal

from .models import Agendamento, Atendimento, StatusAgendamento


class RegraRecepcaoError(Exception):
    """Operação recusada por uma regra de negócio; a mensagem é exibida ao usuário."""


def descrever_conflito(conflito):
    return (
        f'{conflito.veterinario.nome_exibicao} já tem consulta às '
        f'{timezone.localtime(conflito.data_hora):%H:%M} ({conflito.animal.nome}).'
    )


@transaction.atomic
def salvar_agendamento(agendamento):
    """Grava o agendamento impedindo dois horários sobrepostos do mesmo veterinário (RF06).

    O bloqueio da linha do veterinário serializa agendamentos simultâneos para ele.
    """
    get_user_model().objects.select_for_update().get(pk=agendamento.veterinario_id)
    conflito = Agendamento.conflitos(agendamento.veterinario, agendamento.data_hora, agendamento.pk).first()
    if conflito:
        raise RegraRecepcaoError(descrever_conflito(conflito))
    agendamento.save()
    return agendamento


@transaction.atomic
def cancelar_agendamento(agendamento, motivo):
    agendamento = Agendamento.objects.select_for_update().get(pk=agendamento.pk)
    if not agendamento.ativo:
        raise RegraRecepcaoError('Só é possível cancelar agendamentos em aberto.')
    agendamento.status = StatusAgendamento.CANCELADO
    agendamento.motivo_cancelamento = motivo
    agendamento.save()
    return agendamento


@transaction.atomic
def registrar_chegada(animal, agendamento=None, observacao=''):
    """Abre o atendimento do animal com data e hora de chegada (RF07)."""
    animal = Animal.objects.select_for_update().get(pk=animal.pk)
    if Atendimento.em_aberto_do_animal(animal):
        raise RegraRecepcaoError(f'{animal.nome} já tem um atendimento em aberto.')
    if agendamento is not None:
        agendamento = Agendamento.objects.select_for_update().get(pk=agendamento.pk)
        if agendamento.animal_id != animal.pk:
            raise RegraRecepcaoError('O agendamento informado é de outro animal.')
        if not agendamento.ativo:
            raise RegraRecepcaoError('Este agendamento não está mais em aberto.')
        if not agendamento.e_hoje:
            raise RegraRecepcaoError('Só é possível registrar a chegada de agendamentos do dia.')
        agendamento.status = StatusAgendamento.COMPARECEU
        agendamento.save()
    return Atendimento.objects.create(
        animal=animal, agendamento=agendamento, observacao=observacao, data_hora_chegada=timezone.now()
    )
