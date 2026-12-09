from django.apps import AppConfig


class RecepcaoConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'recepcao'
    verbose_name = 'Recepção'

    def ready(self):
        from auditoria.registro import auditar

        from .models import Agendamento, Atendimento

        auditar(Agendamento)
        auditar(Atendimento)
