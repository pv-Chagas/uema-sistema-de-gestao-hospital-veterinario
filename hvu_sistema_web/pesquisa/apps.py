from django.apps import AppConfig


class PesquisaConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'pesquisa'
    verbose_name = 'Dados para pesquisa'

    def ready(self):
        from auditoria.registro import auditar

        from .models import SolicitacaoExportacao

        auditar(SolicitacaoExportacao)
