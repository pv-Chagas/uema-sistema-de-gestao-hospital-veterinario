from django.apps import AppConfig


class ContasConfig(AppConfig):
    name = 'contas'
    verbose_name = 'Contas e perfis'

    def ready(self):
        from . import signals  # noqa: F401  (registra os receptores de login)
