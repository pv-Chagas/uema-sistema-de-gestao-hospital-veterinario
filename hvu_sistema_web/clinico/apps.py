from django.apps import AppConfig


class ClinicoConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'clinico'
    verbose_name = 'Prontuário clínico'

    def ready(self):
        from auditoria.registro import auditar

        from .models import Consulta, Exame, Procedimento

        auditar(Consulta)
        auditar(Exame)
        auditar(Procedimento)
