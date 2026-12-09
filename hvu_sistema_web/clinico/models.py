"""Prontuário: consulta, exames e procedimentos (UC07, UC08, UC09 · RF10, RF11, RF12, RF19)."""

import os
import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from recepcao.models import Atendimento

from .validadores import validar_anexo_exame


class Consulta(models.Model):
    """Registro do veterinário no prontuário (classe Consulta do diagrama)."""

    atendimento = models.OneToOneField(
        Atendimento, verbose_name='atendimento', on_delete=models.PROTECT, related_name='consulta'
    )
    veterinario = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='veterinário', on_delete=models.PROTECT, related_name='consultas'
    )
    data_hora = models.DateTimeField('início', default=timezone.now)
    anamnese = models.TextField('anamnese', blank=True)
    exame_fisico = models.TextField('exame físico', blank=True)
    diagnostico = models.TextField('diagnóstico', blank=True)
    conduta = models.TextField('conduta', blank=True)
    finalizada_em = models.DateTimeField('finalizada em', null=True, blank=True)

    class Meta:
        verbose_name = 'consulta'
        verbose_name_plural = 'consultas'
        ordering = ['-data_hora']

    def __str__(self):
        return f'Consulta de {self.atendimento.animal.nome} · {timezone.localtime(self.data_hora):%d/%m/%Y %H:%M}'

    def get_absolute_url(self):
        return reverse('clinico:consulta', args=[self.pk])

    @property
    def animal(self):
        return self.atendimento.animal

    @property
    def finalizada(self):
        return self.finalizada_em is not None

    def pode_editar(self, usuario):
        """Só o veterinário responsável edita, e só enquanto a consulta está aberta."""
        return not self.finalizada and usuario.pk == self.veterinario_id


class CategoriaExame(models.TextChoices):
    LABORATORIAL = 'LABORATORIAL', 'Laboratorial'
    IMAGEM = 'IMAGEM', 'Imagem'
    OUTRO = 'OUTRO', 'Outro'


def caminho_anexo_exame(instancia, nome_arquivo):
    """Nome aleatório: o nome original pode conter dados pessoais."""
    extensao = os.path.splitext(nome_arquivo)[1].lower()
    agora = timezone.localdate()
    return f'exames/{agora:%Y/%m}/{uuid.uuid4().hex}{extensao}'


class Exame(models.Model):
    """Exame solicitado na consulta, com resultado em texto e/ou anexo (classe Exame do diagrama)."""

    consulta = models.ForeignKey(Consulta, verbose_name='consulta', on_delete=models.PROTECT, related_name='exames')
    categoria = models.CharField('categoria', max_length=15, choices=CategoriaExame.choices)
    tipo = models.CharField('exame', max_length=120, help_text='Ex.: hemograma, raio-X de tórax, ultrassom abdominal.')
    indicacao = models.TextField('indicação clínica', blank=True)
    data_solicitacao = models.DateTimeField('solicitado em', default=timezone.now)
    resultado = models.TextField('resultado', blank=True)
    arquivo = models.FileField(
        'anexo (PDF ou imagem)',
        upload_to=caminho_anexo_exame,
        blank=True,
        validators=[validar_anexo_exame],
    )
    data_resultado = models.DateTimeField('resultado em', null=True, blank=True)
    resultado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='resultado registrado por',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='+',
    )
    visivel_tutor = models.BooleanField('visível ao tutor', default=False)

    class Meta:
        verbose_name = 'exame'
        verbose_name_plural = 'exames'
        ordering = ['-data_solicitacao']

    def __str__(self):
        return f'{self.tipo} · {self.consulta.animal.nome}'

    @property
    def pendente(self):
        return self.data_resultado is None

    @property
    def anexo_e_imagem(self):
        return os.path.splitext(self.arquivo.name)[1].lower() in {'.jpg', '.jpeg', '.png'}


class TipoProcedimento(models.TextChoices):
    CLINICO = 'CLINICO', 'Clínico'
    CIRURGICO = 'CIRURGICO', 'Cirúrgico'


class Procedimento(models.Model):
    """Procedimento clínico ou cirúrgico realizado (classe Procedimento do diagrama)."""

    consulta = models.ForeignKey(
        Consulta, verbose_name='consulta', on_delete=models.PROTECT, related_name='procedimentos'
    )
    tipo = models.CharField('tipo', max_length=10, choices=TipoProcedimento.choices)
    nome = models.CharField(
        'procedimento', max_length=120, help_text='Ex.: sutura, fluidoterapia, ovariohisterectomia.'
    )
    descricao = models.TextField('descrição', blank=True)
    data_hora = models.DateTimeField('realizado em', default=timezone.now)
    realizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='registrado por', on_delete=models.PROTECT, related_name='+'
    )
    visivel_tutor = models.BooleanField('visível ao tutor', default=False)

    class Meta:
        verbose_name = 'procedimento'
        verbose_name_plural = 'procedimentos'
        ordering = ['-data_hora']

    def __str__(self):
        return f'{self.nome} · {self.consulta.animal.nome}'
