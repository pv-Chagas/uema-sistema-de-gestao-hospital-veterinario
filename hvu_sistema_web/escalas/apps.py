from django.apps import AppConfig


class EscalasConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'escalas'
    verbose_name = 'Escalas profissionais'

    def ready(self):
        from auditoria.registro import auditar

        from .models import Escala

        auditar(Escala)
