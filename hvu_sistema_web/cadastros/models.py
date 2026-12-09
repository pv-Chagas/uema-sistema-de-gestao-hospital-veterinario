"""Tutores e animais (UC01 · RF03, RF04, RF05)."""

from datetime import date

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .validadores import formatar_cpf, formatar_telefone, mascarar_cpf, somente_digitos, validar_cpf


class Tutor(models.Model):
    """Responsável pelo animal (classe Tutor do diagrama)."""

    nome = models.CharField('nome', max_length=150)
    cpf = models.CharField('CPF', max_length=11, unique=True, validators=[validar_cpf], help_text='Somente dígitos.')
    telefone = models.CharField('telefone', max_length=11)
    email = models.EmailField('e-mail', blank=True)
    endereco = models.CharField('endereço', max_length=255)
    consentimento_lgpd = models.BooleanField('consentimento LGPD', default=False)
    data_consentimento = models.DateTimeField('data do consentimento', null=True, blank=True)
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        verbose_name='acesso ao portal',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tutor',
        limit_choices_to={'perfil': 'TUTOR'},
    )
    criado_em = models.DateTimeField('cadastrado em', auto_now_add=True)
    atualizado_em = models.DateTimeField('atualizado em', auto_now=True)

    class Meta:
        verbose_name = 'tutor'
        verbose_name_plural = 'tutores'
        ordering = ['nome']

    def __str__(self):
        return self.nome

    def save(self, *args, **kwargs):
        # Guarda só os dígitos também quando o cadastro não passa pelo formulário (admin, shell, importação).
        self.cpf = somente_digitos(self.cpf)
        self.telefone = somente_digitos(self.telefone)
        super().save(*args, **kwargs)

    @property
    def cpf_formatado(self):
        return formatar_cpf(self.cpf)

    @property
    def cpf_mascarado(self):
        return mascarar_cpf(self.cpf)

    @property
    def telefone_formatado(self):
        return formatar_telefone(self.telefone)

    def registrar_consentimento(self, momento=None):
        """RF05: guarda o consentimento do tutor com data e hora."""
        self.consentimento_lgpd = True
        self.data_consentimento = momento or timezone.now()


class Especie(models.TextChoices):
    CANINA = 'CANINA', 'Canina'
    FELINA = 'FELINA', 'Felina'
    EQUINA = 'EQUINA', 'Equina'
    BOVINA = 'BOVINA', 'Bovina'
    OVINA = 'OVINA', 'Ovina'
    CAPRINA = 'CAPRINA', 'Caprina'
    SUINA = 'SUINA', 'Suína'
    AVE = 'AVE', 'Ave'
    ROEDOR = 'ROEDOR', 'Roedor'
    REPTIL = 'REPTIL', 'Réptil'
    OUTRA = 'OUTRA', 'Outra'


class Sexo(models.TextChoices):
    MACHO = 'M', 'Macho'
    FEMEA = 'F', 'Fêmea'
    INDEFINIDO = 'I', 'Não identificado'


class Animal(models.Model):
    """Paciente do hospital (classe Animal do diagrama)."""

    tutor = models.ForeignKey(Tutor, verbose_name='tutor', on_delete=models.PROTECT, related_name='animais')
    nome = models.CharField('nome', max_length=100)
    especie = models.CharField('espécie', max_length=10, choices=Especie.choices)
    raca = models.CharField('raça', max_length=80, blank=True, help_text='Deixe em branco se for SRD.')
    sexo = models.CharField('sexo', max_length=1, choices=Sexo.choices)
    data_nascimento = models.DateField(
        'data de nascimento', null=True, blank=True, help_text='Se não souber, deixe em branco.'
    )
    peso = models.DecimalField(
        'peso (kg)',
        max_digits=7,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(0.001)],
    )
    castrado = models.BooleanField('castrado', default=False)
    criado_em = models.DateTimeField('cadastrado em', auto_now_add=True)
    atualizado_em = models.DateTimeField('atualizado em', auto_now=True)

    class Meta:
        verbose_name = 'animal'
        verbose_name_plural = 'animais'
        ordering = ['nome']

    def __str__(self):
        return f'{self.nome} ({self.get_especie_display()})'

    def get_absolute_url(self):
        return reverse('cadastros:animal_detalhe', args=[self.pk])

    def proximos_agendamentos(self):
        """Consultas futuras ainda em aberto (módulo de recepção)."""
        return self.agendamentos.filter(status='AGENDADO', data_hora__gte=timezone.now()).select_related('veterinario')

    def atendimento_em_aberto(self):
        return self.atendimentos.exclude(status='FINALIZADO').first()

    @property
    def peso_formatado(self):
        """Peso sem zeros à direita e com vírgula, ex.: '4,25 kg'."""
        if self.peso is None:
            return ''
        return f'{format(self.peso.normalize(), "f").replace(".", ",")} kg'

    @property
    def idade(self):
        """Idade por extenso, ex.: '3 anos e 2 meses'."""
        if not self.data_nascimento:
            return ''
        hoje = timezone.localdate()
        meses = (hoje.year - self.data_nascimento.year) * 12 + hoje.month - self.data_nascimento.month
        if hoje.day < self.data_nascimento.day:
            meses -= 1
        meses = max(meses, 0)
        anos, meses = divmod(meses, 12)
        partes = []
        if anos:
            partes.append(f'{anos} ano{"s" if anos > 1 else ""}')
        if meses:
            partes.append(f'{meses} {"meses" if meses > 1 else "mês"}')
        return ' e '.join(partes) or 'menos de 1 mês'

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.data_nascimento and self.data_nascimento > timezone.localdate():
            raise ValidationError({'data_nascimento': 'A data de nascimento não pode estar no futuro.'})
        if self.data_nascimento and self.data_nascimento < date(1900, 1, 1):
            raise ValidationError({'data_nascimento': 'Data de nascimento inválida.'})
