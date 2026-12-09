"""Internação e evolução diária (UC10 · RF13, RF19 · RN04, RN19)."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from clinico.models import Consulta
from recepcao.models import Atendimento


class Internacao(models.Model):
    """Classe Internacao do diagrama: nasce de uma consulta e encerra o atendimento na alta."""

    atendimento = models.OneToOneField(
        Atendimento, verbose_name='atendimento', on_delete=models.PROTECT, related_name='internacao'
    )
    consulta = models.OneToOneField(
        Consulta, verbose_name='consulta de origem', on_delete=models.PROTECT, related_name='internacao'
    )
    veterinario = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='veterinário responsável', on_delete=models.PROTECT, related_name='+'
    )
    leito = models.CharField('leito/baia', max_length=20, help_text='Ex.: C-03, Gatil 2, Isolamento.')
    motivo = models.TextField('motivo da internação')
    data_entrada = models.DateTimeField('entrada', default=timezone.now)
    data_alta = models.DateTimeField('alta', null=True, blank=True)
    resumo_alta = models.TextField('resumo da alta e orientações', blank=True)
    alta_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='alta dada por',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='+',
    )

    class Meta:
        verbose_name = 'internação'
        verbose_name_plural = 'internações'
        ordering = ['-data_entrada']
        indexes = [models.Index(fields=['data_alta', 'leito'])]

    def __str__(self):
        return f'Internação de {self.animal.nome} · leito {self.leito}'

    def get_absolute_url(self):
        return reverse('internacao:detalhe', args=[self.pk])

    @property
    def animal(self):
        return self.atendimento.animal

    @property
    def ativa(self):
        return self.data_alta is None

    @property
    def dias_internado(self):
        fim = self.data_alta or timezone.now()
        return (timezone.localdate(fim) - timezone.localdate(self.data_entrada)).days + 1


class EvolucaoInternacao(models.Model):
    """Registro de acompanhamento do internado, em qualquer dia, inclusive nos plantões de fim de semana (RN04)."""

    internacao = models.ForeignKey(
        Internacao, verbose_name='internação', on_delete=models.PROTECT, related_name='evolucoes'
    )
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='registrada por', on_delete=models.PROTECT, related_name='+'
    )
    data_hora = models.DateTimeField('data e hora', default=timezone.now)
    descricao = models.TextField('evolução', help_text='Estado geral, alimentação, medicações administradas etc.')
    temperatura = models.DecimalField(
        'temperatura (°C)',
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(25), MaxValueValidator(45)],
    )
    freq_cardiaca = models.PositiveSmallIntegerField(
        'frequência cardíaca (bpm)', null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(500)]
    )
    freq_respiratoria = models.PositiveSmallIntegerField(
        'frequência respiratória (mpm)',
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(300)],
    )
    visivel_tutor = models.BooleanField('visível ao tutor', default=False)

    class Meta:
        verbose_name = 'evolução da internação'
        verbose_name_plural = 'evoluções da internação'
        ordering = ['-data_hora']

    def __str__(self):
        return f'Evolução de {self.internacao.animal.nome} · {timezone.localtime(self.data_hora):%d/%m/%Y %H:%M}'
