from django.apps import AppConfig


class PortalConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'portal'
    verbose_name = 'Portal do tutor'

    def ready(self):
        from auditoria.registro import auditar

        from . import notificacoes  # noqa: F401 - conecta os sinais de aviso ao tutor (RF20)
        from .models import SolicitacaoDados

        auditar(SolicitacaoDados)
