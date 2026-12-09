from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import Acao
from .servicos import registrar


@receiver(user_logged_in, dispatch_uid='auditoria:login')
def registrar_login(sender, request, user, **kwargs):
    registrar(Acao.LOGIN, usuario=user, request=request, descricao='Entrou no sistema')


@receiver(user_logged_out, dispatch_uid='auditoria:logout')
def registrar_logout(sender, request, user, **kwargs):
    if user is not None:
        registrar(Acao.LOGOUT, usuario=user, request=request, descricao='Saiu do sistema')


@receiver(user_login_failed, dispatch_uid='auditoria:login_falhou')
def registrar_login_recusado(sender, credentials, request=None, **kwargs):
    email = credentials.get('username') or credentials.get('email') or ''
    registrar(
        Acao.LOGIN_FALHOU,
        request=request,
        descricao=f'Login recusado para {email}'[:255],
        detalhes={'email': email},
    )
