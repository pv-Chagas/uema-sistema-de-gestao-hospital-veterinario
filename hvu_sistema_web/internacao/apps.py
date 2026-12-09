from django.apps import AppConfig


class InternacaoConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'internacao'
    verbose_name = 'Internação'

    def ready(self):
        from auditoria.registro import auditar

        from .models import EvolucaoInternacao, Internacao

        auditar(Internacao)
        auditar(EvolucaoInternacao)
