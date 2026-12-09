"""Horário de atendimento e turnos do HVU (RN01, RN04, RN18).

RN01: a comunidade externa é atendida de segunda a sexta, das 7h30 às 17h.
RN04: fins de semana são reservados aos plantões internos (internação).
RN18: após a triagem, os animais são encaminhados ao turno da manhã ou da tarde.
"""

from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class Turno(models.TextChoices):
    MANHA = 'MANHA', 'Manhã'
    TARDE = 'TARDE', 'Tarde'
    PLANTAO = 'PLANTAO', 'Plantão'


def _hora(texto):
    horas, minutos = (int(parte) for parte in texto.split(':'))
    return time(horas, minutos)


def hora_inicio():
    return _hora(getattr(settings, 'HVU_HORA_INICIO', '07:30'))


def hora_fim():
    return _hora(getattr(settings, 'HVU_HORA_FIM', '17:00'))


def inicio_tarde():
    return _hora(getattr(settings, 'HVU_INICIO_TARDE', '12:00'))


def duracao_consulta():
    return timedelta(minutes=getattr(settings, 'HVU_DURACAO_CONSULTA_MINUTOS', 30))


def dia_util(data):
    """Segunda (0) a sexta (4)."""
    return data.weekday() < 5


def turno_do_horario(hora):
    return Turno.MANHA if hora < inicio_tarde() else Turno.TARDE


def turno_do_momento(momento):
    """Turno de um datetime: plantão fora dos dias úteis ou do horário de atendimento."""
    local = timezone.localtime(momento)
    if not dia_util(local.date()) or not (hora_inicio() <= local.time() < hora_fim()):
        return Turno.PLANTAO
    return turno_do_horario(local.time())


def em_horario_de_atendimento(momento):
    return turno_do_momento(momento) != Turno.PLANTAO


def horarios_do_dia():
    """Horários de início de consulta: 07:30, 08:00, … até o último que termina às 17h."""
    duracao = duracao_consulta()
    atual = datetime.combine(datetime.min.date(), hora_inicio())
    limite = datetime.combine(datetime.min.date(), hora_fim())
    horarios = []
    while atual + duracao <= limite:
        horarios.append(atual.time())
        atual += duracao
    return horarios


def combinar(data, hora):
    """Data + hora locais → datetime com fuso (America/Fortaleza)."""
    return timezone.make_aware(datetime.combine(data, hora))


def intervalo_do_dia(data):
    """(início, fim) do dia local em datetimes com fuso, para filtros ``__gte``/``__lt``.

    Evita ``__date`` no MySQL, que depende das tabelas de fuso horário do servidor.
    """
    inicio = combinar(data, time.min)
    return inicio, combinar(data + timedelta(days=1), time.min)
