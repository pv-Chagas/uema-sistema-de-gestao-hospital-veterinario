from django.apps import AppConfig


class CadastrosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'cadastros'
    verbose_name = 'Tutores e animais'

    def ready(self):
        from auditoria.registro import auditar

        from .models import Animal, Tutor

        auditar(Tutor, mascarar=('cpf',))  # RNF09 – o CPF não fica gravado no log
        auditar(Animal)
