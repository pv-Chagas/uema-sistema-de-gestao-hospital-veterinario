from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class Perfil(models.TextChoices):
    RECEPCAO = 'RECEPCAO', 'Recepção'
    TECNICO = 'TECNICO', 'Técnico'
    VETERINARIO = 'VETERINARIO', 'Médico-veterinário'
    PROFESSOR = 'PROFESSOR', 'Professor'
    ESTUDANTE = 'ESTUDANTE', 'Estudante'
    DIRECAO = 'DIRECAO', 'Direção'
    ADMINISTRADOR = 'ADMINISTRADOR', 'Administrador (TI)'
    TUTOR = 'TUTOR', 'Tutor'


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

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name']  # o perfil do superusuário é ADMINISTRADOR

    objects = UsuarioManager()

    class Meta:
        verbose_name = 'usuário'
        verbose_name_plural = 'usuários'

    def __str__(self):
        return self.email