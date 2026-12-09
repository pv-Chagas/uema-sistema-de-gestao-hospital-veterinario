"""Agendamento de consultas e chegada do animal (UC02, UC03 · RF06, RF07)."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from cadastros.models import Animal
from core.horario import Turno, duracao_consulta, turno_do_momento


class StatusAgendamento(models.TextChoices):
    AGENDADO = 'AGENDADO', 'Agendado'
    CANCELADO = 'CANCELADO', 'Cancelado'
    COMPARECEU = 'COMPARECEU', 'Compareceu'


class Agendamento(models.Model):
    """Consulta marcada para um animal com um veterinário (classe Agendamento do diagrama)."""

    animal = models.ForeignKey(Animal, verbose_name='animal', on_delete=models.PROTECT, related_name='agendamentos')
    veterinario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='veterinário',
        on_delete=models.PROTECT,
        related_name='agendamentos',
        limit_choices_to={'perfil': 'VETERINARIO'},
    )
    data_hora = models.DateTimeField('data e hora', db_index=True)
    turno = models.CharField('turno', max_length=10, choices=Turno.choices)
    status = models.CharField(
        'situação', max_length=12, choices=StatusAgendamento.choices, default=StatusAgendamento.AGENDADO
    )
    observacao = models.CharField('observação', max_length=255, blank=True)
    motivo_cancelamento = models.CharField('motivo do cancelamento', max_length=255, blank=True)
    criado_em = models.DateTimeField('criado em', auto_now_add=True)
    atualizado_em = models.DateTimeField('atualizado em', auto_now=True)

    class Meta:
        verbose_name = 'agendamento'
        verbose_name_plural = 'agendamentos'
        ordering = ['data_hora']
        indexes = [models.Index(fields=['veterinario', 'data_hora'])]

    def __str__(self):
        return f'{self.animal.nome} · {timezone.localtime(self.data_hora):%d/%m/%Y %H:%M}'

    def save(self, *args, **kwargs):
        self.turno = turno_do_momento(self.data_hora)
        super().save(*args, **kwargs)

    @property
    def fim(self):
        return self.data_hora + duracao_consulta()

    @property
    def ativo(self):
        return self.status == StatusAgendamento.AGENDADO

    @property
    def e_hoje(self):
        return timezone.localtime(self.data_hora).date() == timezone.localdate()

    @classmethod
    def conflitos(cls, veterinario, data_hora, ignorar_pk=None):
        """Agendamentos ativos do veterinário que se sobrepõem ao horário (RF06)."""
        duracao = duracao_consulta()
        return (
            cls.objects.filter(
                veterinario=veterinario,
                status=StatusAgendamento.AGENDADO,
                data_hora__gt=data_hora - duracao,
                data_hora__lt=data_hora + duracao,
            )
            .exclude(pk=ignorar_pk)
            .select_related('animal')
        )


class StatusAtendimento(models.TextChoices):
    """Enum StatusAtendimento do diagrama de classes."""

    AGUARDANDO_TRIAGEM = 'AGUARDANDO_TRIAGEM', 'Aguardando triagem'
    NA_FILA = 'NA_FILA', 'Na fila'
    EM_ATENDIMENTO = 'EM_ATENDIMENTO', 'Em atendimento'
    INTERNADO = 'INTERNADO', 'Internado'
    FINALIZADO = 'FINALIZADO', 'Finalizado'


STATUS_EM_ABERTO = (
    StatusAtendimento.AGUARDANDO_TRIAGEM,
    StatusAtendimento.NA_FILA,
    StatusAtendimento.EM_ATENDIMENTO,
    StatusAtendimento.INTERNADO,
)


class Atendimento(models.Model):
    """Passagem do animal pelo hospital, aberta na chegada (classe Atendimento do diagrama)."""

    animal = models.ForeignKey(Animal, verbose_name='animal', on_delete=models.PROTECT, related_name='atendimentos')
    agendamento = models.OneToOneField(
        Agendamento,
        verbose_name='agendamento de origem',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='atendimento',
    )
    data_hora_chegada = models.DateTimeField('chegada', default=timezone.now, db_index=True)
    turno = models.CharField('turno', max_length=10, choices=Turno.choices)
    status = models.CharField(
        'situação', max_length=20, choices=StatusAtendimento.choices, default=StatusAtendimento.AGUARDANDO_TRIAGEM
    )
    observacao = models.CharField('observação da recepção', max_length=255, blank=True)

    class Meta:
        verbose_name = 'atendimento'
        verbose_name_plural = 'atendimentos'
        ordering = ['-data_hora_chegada']

    def __str__(self):
        return f'{self.animal.nome} · chegada {timezone.localtime(self.data_hora_chegada):%d/%m/%Y %H:%M}'

    def save(self, *args, **kwargs):
        if not self.turno:
            self.turno = turno_do_momento(self.data_hora_chegada)
        super().save(*args, **kwargs)

    @property
    def em_aberto(self):
        return self.status in STATUS_EM_ABERTO

    def calcular_prioridade(self):
        """Prioridade na fila (1 = emergência … 4 = não urgente); ``None`` sem triagem (RN02, RN17).

        Empates são decididos pela ordem de chegada (ver ``triagem.servicos.fila``).
        """
        triagem = getattr(self, 'triagem', None)
        return triagem.prioridade if triagem else None

    @property
    def minutos_de_espera(self):
        return max(int((timezone.now() - self.data_hora_chegada).total_seconds() // 60), 0)

    @classmethod
    def em_aberto_do_animal(cls, animal):
        return cls.objects.filter(animal=animal, status__in=STATUS_EM_ABERTO).first()
