"""Escalas de trabalho por profissional, data e turno (UC13 · RF17 · RN04 · RN06)."""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from contas.models import PERFIS_PROFISSIONAIS
from core.horario import Turno, dia_util


def inicio_da_semana(data):
    """Segunda-feira da semana de ``data``."""
    return data - timedelta(days=data.weekday())


class Escala(models.Model):
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='profissional',
        on_delete=models.PROTECT,
        related_name='escalas',
        limit_choices_to={'perfil__in': PERFIS_PROFISSIONAIS, 'is_active': True},
    )
    data = models.DateField('data')
    turno = models.CharField('turno', max_length=10, choices=Turno.choices)
    funcao = models.CharField('função', max_length=80, blank=True, help_text='Ex.: clínica médica, internação.')
    observacao = models.CharField('observação', max_length=255, blank=True)

    class Meta:
        verbose_name = 'escala'
        verbose_name_plural = 'escalas'
        ordering = ['data', 'turno', 'profissional__first_name']
        constraints = [
            models.UniqueConstraint(
                fields=['profissional', 'data', 'turno'],
                name='escala_unica_por_turno',
                violation_error_message='Este profissional já está escalado neste dia e turno.',
            )
        ]

    def __str__(self):
        return f'{self.profissional.nome_exibicao} · {self.data:%d/%m/%Y} · {self.get_turno_display()}'

    def clean(self):
        # RN04: fins de semana são reservados aos plantões internos
        if self.data and self.turno and not dia_util(self.data) and self.turno != Turno.PLANTAO:
            raise ValidationError({'turno': 'Aos sábados e domingos só há plantão (RN04).'})
