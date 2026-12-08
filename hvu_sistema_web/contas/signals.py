from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from .models import TentativaLogin


@receiver(user_login_failed)
def contar_falha_de_login(sender, credentials, request=None, **kwargs):
    TentativaLogin.registrar_falha(credentials.get('username') or credentials.get('email'))


@receiver(user_logged_in)
def zerar_falhas_de_login(sender, request, user, **kwargs):
    TentativaLogin.limpar(user.email)
