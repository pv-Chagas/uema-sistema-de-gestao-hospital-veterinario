from django.apps import AppConfig


class TriagemConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'triagem'
    verbose_name = 'Triagem e fila'

    def ready(self):
        from auditoria.registro import auditar

        from .models import Triagem

        auditar(Triagem)
