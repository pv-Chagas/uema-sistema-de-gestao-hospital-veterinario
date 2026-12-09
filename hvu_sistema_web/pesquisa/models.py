"""Pedidos de exportação de dados anonimizados para pesquisa (UC15 · RF23 · RNF09)."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class StatusExportacao(models.TextChoices):
    PENDENTE = 'PENDENTE', 'Aguardando a direção'
    AUTORIZADA = 'AUTORIZADA', 'Autorizada'
    NEGADA = 'NEGADA', 'Negada'


class SolicitacaoExportacao(models.Model):
    solicitante = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='solicitante', on_delete=models.PROTECT, related_name='exportacoes'
    )
    finalidade = models.TextField(
        'finalidade da pesquisa', help_text='Projeto, objetivo e, se houver, aprovação do comitê de ética.'
    )
    inicio = models.DateField('atendimentos de')
    fim = models.DateField('até')
    criada_em = models.DateTimeField('pedida em', default=timezone.now)
    status = models.CharField('situação', max_length=10, choices=StatusExportacao.choices, default='PENDENTE')
    decidida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='decidida por',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='+',
    )
    decidida_em = models.DateTimeField('decidida em', null=True, blank=True)
    justificativa = models.TextField('justificativa da direção', blank=True)

    class Meta:
        verbose_name = 'solicitação de exportação'
        verbose_name_plural = 'solicitações de exportação'
        ordering = ['-criada_em']

    def __str__(self):
        return f'Exportação {self.inicio:%d/%m/%Y}–{self.fim:%d/%m/%Y} · {self.solicitante.nome_exibicao}'

    def clean(self):
        if self.inicio and self.fim and self.inicio > self.fim:
            raise ValidationError({'fim': 'A data final deve ser igual ou posterior à inicial.'})

    @property
    def autorizada(self):
        return self.status == StatusExportacao.AUTORIZADA
