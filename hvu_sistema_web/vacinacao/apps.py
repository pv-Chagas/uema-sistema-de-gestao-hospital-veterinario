from django.apps import AppConfig


class VacinacaoConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'vacinacao'
    verbose_name = 'Vacinação e testes rápidos'

    def ready(self):
        from auditoria.registro import auditar

        from .models import TesteRapido, Vacinacao

        auditar(Vacinacao)
        auditar(TesteRapido)
