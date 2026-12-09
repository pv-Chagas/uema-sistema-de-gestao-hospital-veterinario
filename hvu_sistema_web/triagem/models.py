"""Triagem do animal e classificação de gravidade (UC04 · RF08, RN03, RN17, RN18)."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Case, IntegerField, Value, When
from django.utils import timezone

from core.horario import Turno
from recepcao.models import Atendimento


class Gravidade(models.TextChoices):
    """Enum Gravidade do diagrama, em ordem de prioridade (RF08)."""

    EMERGENCIA = 'EMERGENCIA', 'Emergência'
    URGENTE = 'URGENTE', 'Urgente'
    POUCO_URGENTE = 'POUCO_URGENTE', 'Pouco urgente'
    NAO_URGENTE = 'NAO_URGENTE', 'Não urgente'


# 1 = atender primeiro (RN17: emergência passa à frente da ordem de chegada)
PRIORIDADE = {
    Gravidade.EMERGENCIA: 1,
    Gravidade.URGENTE: 2,
    Gravidade.POUCO_URGENTE: 3,
    Gravidade.NAO_URGENTE: 4,
}

# RN18: após a triagem o animal vai para o turno da manhã ou da tarde
TURNOS_DE_ENCAMINHAMENTO = [(Turno.MANHA, Turno.MANHA.label), (Turno.TARDE, Turno.TARDE.label)]


def expressao_prioridade(campo='triagem__gravidade'):
    """Expressão SQL com a prioridade numérica da gravidade, para ordenar a fila no banco."""
    return Case(
        *[When(**{campo: gravidade}, then=Value(valor)) for gravidade, valor in PRIORIDADE.items()],
        default=Value(99),
        output_field=IntegerField(),
    )


class Triagem(models.Model):
    """Classe Triagem do diagrama: composição com Atendimento (1 — 0..1)."""

    atendimento = models.OneToOneField(
        Atendimento, verbose_name='atendimento', on_delete=models.CASCADE, related_name='triagem'
    )
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='realizada por', on_delete=models.PROTECT, related_name='triagens'
    )
    data_hora = models.DateTimeField('data e hora', default=timezone.now)
    queixa_principal = models.CharField('queixa principal', max_length=255)
    gravidade = models.CharField('gravidade', max_length=15, choices=Gravidade.choices)
    peso = models.DecimalField(
        'peso (kg)', max_digits=7, decimal_places=3, null=True, blank=True, validators=[MinValueValidator(0.001)]
    )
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
    turno_encaminhado = models.CharField('encaminhar para o turno', max_length=10, choices=TURNOS_DE_ENCAMINHAMENTO)
    observacoes = models.TextField('observações', blank=True)

    class Meta:
        verbose_name = 'triagem'
        verbose_name_plural = 'triagens'
        ordering = ['-data_hora']

    def __str__(self):
        return f'Triagem de {self.atendimento.animal.nome} · {self.get_gravidade_display()}'

    @property
    def prioridade(self):
        return PRIORIDADE[self.gravidade]
