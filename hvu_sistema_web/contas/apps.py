from django.apps import AppConfig


class ContasConfig(AppConfig):
    name = 'contas'
    verbose_name = 'Contas e perfis'

    def ready(self):
        from auditoria.registro import auditar

        from . import signals  # noqa: F401  (registra os receptores de login)
        from .models import Profissional, Usuario

        auditar(Usuario, ignorar=('last_login',), mascarar=('password',))
        auditar(Profissional)
