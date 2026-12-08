from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models, transaction
from django.utils import timezone

from core.funcoes import AgoraUTC


class Perfil(models.TextChoices):
    RECEPCAO = 'RECEPCAO', 'Recepção'
    TECNICO = 'TECNICO', 'Técnico'
    VETERINARIO = 'VETERINARIO', 'Médico-veterinário'
    PROFESSOR = 'PROFESSOR', 'Professor'
    ESTUDANTE = 'ESTUDANTE', 'Estudante'
    DIRECAO = 'DIRECAO', 'Direção'
    ADMINISTRADOR = 'ADMINISTRADOR', 'Administrador (TI)'
    TUTOR = 'TUTOR', 'Tutor'


# Perfis da equipe do hospital: exigem matrícula e cargo (classe Profissional do diagrama)
PERFIS_PROFISSIONAIS = (
    Perfil.RECEPCAO,
    Perfil.TECNICO,
    Perfil.VETERINARIO,
    Perfil.PROFESSOR,
    Perfil.DIRECAO,
)


class UsuarioManager(BaseUserManager):
    """Cria usuários usando o e-mail como login (RF01)."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError('O e-mail é obrigatório.')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)  # guarda a senha com hash (RNF07)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('perfil', Perfil.ADMINISTRADOR)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superusuário precisa ter is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superusuário precisa ter is_superuser=True.')
        return self._create_user(email, password, **extra_fields)


class Usuario(AbstractUser):
    """Usuário do sistema (classe Usuario do diagrama de classes)."""

    username = None
    email = models.EmailField('e-mail', unique=True)
    perfil = models.CharField('perfil', max_length=20, choices=Perfil.choices)
    # Preenchida pelo próprio banco quando o INSERT não informa a data (ex.: cadastro via SQL)
    date_joined = models.DateTimeField('data de cadastro', default=timezone.now, db_default=AgoraUTC())

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name']  # o perfil do superusuário é ADMINISTRADOR

    objects = UsuarioManager()

    class Meta:
        verbose_name = 'usuário'
        verbose_name_plural = 'usuários'
        ordering = ['first_name', 'last_name', 'email']

    def __str__(self):
        return self.email

    @property
    def nome_exibicao(self):
        return self.get_full_name() or self.email

    @property
    def dados_profissionais(self):
        """O registro ``Profissional`` do usuário, ou ``None``."""
        try:
            return self.profissional
        except Profissional.DoesNotExist:
            return None


class Profissional(models.Model):
    """Dados funcionais do usuário (classe Profissional, especialização de Usuario no diagrama).

    Implementado como 1-para-1 com ``Usuario``, que já é o ``AUTH_USER_MODEL``.
    """

    usuario = models.OneToOneField(
        Usuario, verbose_name='usuário', on_delete=models.CASCADE, related_name='profissional'
    )
    matricula = models.CharField('matrícula', max_length=30, unique=True)
    cargo = models.CharField('cargo', max_length=80)
    crmv = models.CharField('CRMV', max_length=20, blank=True)

    class Meta:
        verbose_name = 'profissional'
        verbose_name_plural = 'profissionais'
        ordering = ['usuario__first_name', 'usuario__last_name']

    def __str__(self):
        return f'{self.usuario.get_full_name() or self.usuario.email} ({self.matricula})'


class TentativaLogin(models.Model):
    """Controle de tentativas de login inválidas por e-mail (RNF07).

    Após ``LOGIN_MAX_TENTATIVAS`` falhas seguidas, o e-mail fica bloqueado por
    ``LOGIN_BLOQUEIO_MINUTOS``. Um login bem-sucedido zera o contador.
    """

    email = models.CharField('e-mail', max_length=254, unique=True)
    falhas = models.PositiveSmallIntegerField('falhas seguidas', default=0)
    ultima_falha = models.DateTimeField('última falha', null=True, blank=True)
    bloqueado_ate = models.DateTimeField('bloqueado até', null=True, blank=True)

    class Meta:
        verbose_name = 'tentativa de login'
        verbose_name_plural = 'tentativas de login'

    def __str__(self):
        return self.email

    @staticmethod
    def normalizar(email):
        return (email or '').strip().lower()

    @property
    def bloqueado(self):
        return self.bloqueado_ate is not None and self.bloqueado_ate > timezone.now()

    @classmethod
    def esta_bloqueado(cls, email):
        tentativa = cls.objects.filter(email=cls.normalizar(email)).first()
        return bool(tentativa and tentativa.bloqueado)

    @classmethod
    def registrar_falha(cls, email):
        email = cls.normalizar(email)
        if not email:
            return None
        agora = timezone.now()
        with transaction.atomic():
            tentativa, _ = cls.objects.select_for_update().get_or_create(email=email)
            if tentativa.bloqueado:
                return tentativa  # durante o bloqueio, novas falhas não prolongam o prazo
            if tentativa.bloqueado_ate is not None:
                # bloqueio anterior expirou: recomeça a contagem
                tentativa.falhas = 0
                tentativa.bloqueado_ate = None
            tentativa.falhas += 1
            tentativa.ultima_falha = agora
            if tentativa.falhas >= settings.LOGIN_MAX_TENTATIVAS:
                tentativa.bloqueado_ate = agora + timedelta(minutes=settings.LOGIN_BLOQUEIO_MINUTOS)
            tentativa.save()
        return tentativa

    @classmethod
    def limpar(cls, email):
        cls.objects.filter(email=cls.normalizar(email)).delete()
