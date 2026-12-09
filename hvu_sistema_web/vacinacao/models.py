"""Vacinação e testes rápidos (UC06 · RF14, RF15)."""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Exists, OuterRef
from django.utils import timezone

from cadastros.models import Animal

DIAS_AVISO_DOSE = 7


class Vacinacao(models.Model):
    """Classe Vacinacao do diagrama (RF14)."""

    animal = models.ForeignKey(Animal, verbose_name='animal', on_delete=models.PROTECT, related_name='vacinacoes')
    vacina = models.CharField('vacina', max_length=120, help_text='Ex.: V10, antirrábica, V4 felina.')
    fabricante = models.CharField('fabricante', max_length=80, blank=True)
    lote = models.CharField('lote', max_length=40)
    data_aplicacao = models.DateField('data da aplicação', default=timezone.localdate)
    proxima_dose = models.DateField('próxima dose', null=True, blank=True)
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='aplicada por', on_delete=models.PROTECT, related_name='+'
    )
    observacao = models.CharField('observação', max_length=255, blank=True)
    registrado_em = models.DateTimeField('registrado em', default=timezone.now)

    class Meta:
        verbose_name = 'vacinação'
        verbose_name_plural = 'vacinações'
        ordering = ['-data_aplicacao', '-registrado_em']
        indexes = [models.Index(fields=['proxima_dose'])]

    def __str__(self):
        return f'{self.vacina} · {self.animal.nome} · {self.data_aplicacao:%d/%m/%Y}'

    def clean(self):
        hoje = timezone.localdate()
        if self.data_aplicacao and self.data_aplicacao > hoje:
            raise ValidationError({'data_aplicacao': 'A data da aplicação não pode estar no futuro.'})
        if self.proxima_dose and self.data_aplicacao and self.proxima_dose <= self.data_aplicacao:
            raise ValidationError({'proxima_dose': 'A próxima dose deve ser depois da aplicação.'})

    @property
    def dias_para_proxima_dose(self):
        if self.proxima_dose is None:
            return None
        return (self.proxima_dose - timezone.localdate()).days

    @property
    def dias_de_atraso(self):
        dias = self.dias_para_proxima_dose
        return -dias if dias is not None and dias < 0 else 0

    @classmethod
    def doses_a_vencer(cls, dias=DIAS_AVISO_DOSE):
        """Próximas doses vencidas ou que vencem em até ``dias`` dias.

        Uma dose deixa de ser pendente quando o animal recebe outra aplicação da mesma vacina depois dela.
        """
        limite = timezone.localdate() + timedelta(days=dias)
        aplicada_depois = cls.objects.filter(
            animal=OuterRef('animal'),
            vacina__iexact=OuterRef('vacina'),
            data_aplicacao__gt=OuterRef('data_aplicacao'),
        )
        return (
            cls.objects.filter(proxima_dose__isnull=False, proxima_dose__lte=limite)
            .exclude(Exists(aplicada_depois))
            .select_related('animal__tutor')
            .order_by('proxima_dose', 'animal__nome')
        )


class ResultadoTeste(models.TextChoices):
    NEGATIVO = 'NEGATIVO', 'Negativo'
    POSITIVO = 'POSITIVO', 'Positivo'
    INCONCLUSIVO = 'INCONCLUSIVO', 'Inconclusivo'


class TesteRapido(models.Model):
    """Classe TesteRapido do diagrama (RF15)."""

    animal = models.ForeignKey(Animal, verbose_name='animal', on_delete=models.PROTECT, related_name='testes_rapidos')
    tipo = models.CharField('teste', max_length=120, help_text='Ex.: FIV/FeLV, cinomose, parvovirose, leishmaniose.')
    resultado = models.CharField('resultado', max_length=15, choices=ResultadoTeste.choices)
    data_hora = models.DateTimeField('data e hora', default=timezone.now)
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='realizado por', on_delete=models.PROTECT, related_name='+'
    )
    observacao = models.CharField('observação', max_length=255, blank=True)

    class Meta:
        verbose_name = 'teste rápido'
        verbose_name_plural = 'testes rápidos'
        ordering = ['-data_hora']

    def __str__(self):
        return f'{self.tipo} · {self.animal.nome} · {self.get_resultado_display()}'
