from django.apps import AppConfig


class CadastrosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'cadastros'
    verbose_name = 'Cadastros'

    def ready(self):
        # RF24 – registra criação, alteração e exclusão de tutores e animais
        from auditoria.registro import auditar

        from .models import Animal, Tutor

        auditar(Tutor, mascarar=('cpf',))  # RNF09 – o CPF não fica gravado no log
        auditar(Animal)