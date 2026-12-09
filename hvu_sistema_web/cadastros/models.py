from django.conf import settings
from django.db import models
from django.utils import timezone

from .validators import somente_digitos, validar_cpf
from contas.models import Perfil

class Tutor(models.Model):
    """Responsável pelo animal (classe Tutor do diagrama de classes)."""

    nome = models.CharField('nome', max_length=150)
    cpf = models.CharField(
        'CPF',
        max_length=14,
        unique=True,  # RF03 – impede CPF duplicado
        validators=[validar_cpf],
        help_text='Pode digitar com ou sem pontos e traço.',
        error_messages={'unique': 'Já existe um tutor cadastrado com este CPF.'},
    )
    telefone = models.CharField('telefone', max_length=20)
    email = models.EmailField('e-mail', blank=True)
    endereco = models.CharField('endereço', max_length=255)

    # RF05 – consentimento LGPD com data e hora
    consentimento_lgpd = models.BooleanField('consentimento LGPD', default=False)
    data_consentimento = models.DateTimeField('data do consentimento', null=True, blank=True, editable=False)

    # Tutor "1" -- "0..1" Usuario : acessa portal
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        limit_choices_to={'perfil': Perfil.TUTOR},  # só usuários com perfil Tutor
        related_name='tutor',
        verbose_name='usuário do portal',
    )

    class Meta:
        verbose_name = 'tutor'
        verbose_name_plural = 'tutores'
        ordering = ['nome']

    def __str__(self):
        return self.nome  # sem CPF: este texto aparece nos registros de auditoria

    @property
    def cpf_formatado(self):
        c = self.cpf
        return f'{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}' if len(c) == 11 else c

    def clean(self):
        # salva só os 11 números, para "123.456.789-09" e "12345678909" serem o mesmo CPF
        self.cpf = somente_digitos(self.cpf)

    def save(self, *args, **kwargs):
        self.cpf = somente_digitos(self.cpf)
        # registra quando o consentimento foi dado (e limpa se for retirado)
        if self.consentimento_lgpd and self.data_consentimento is None:
            self.data_consentimento = timezone.now()
        elif not self.consentimento_lgpd:
            self.data_consentimento = None
        super().save(*args, **kwargs)


class Animal(models.Model):
    """Animal atendido (classe Animal do diagrama de classes)."""

    class Sexo(models.TextChoices):
        MACHO = 'M', 'Macho'
        FEMEA = 'F', 'Fêmea'

    # Tutor "1" -- "1..*" Animal : é responsável por (RF04)
    tutor = models.ForeignKey(Tutor, on_delete=models.PROTECT, related_name='animais', verbose_name='tutor')
    nome = models.CharField('nome', max_length=100)
    especie = models.CharField('espécie', max_length=50)
    raca = models.CharField('raça', max_length=50, blank=True)
    sexo = models.CharField('sexo', max_length=1, choices=Sexo.choices)
    data_nascimento = models.DateField('data de nascimento', null=True, blank=True)
    peso = models.DecimalField('peso (kg)', max_digits=6, decimal_places=2, null=True, blank=True)
    castrado = models.BooleanField('castrado', default=False)

    class Meta:
        verbose_name = 'animal'
        verbose_name_plural = 'animais'
        ordering = ['nome']

    def __str__(self):
        return f'{self.nome} ({self.especie}) – {self.tutor.nome}'