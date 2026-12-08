from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm

from .models import TentativaLogin


class LoginForm(AuthenticationForm):
    """Login por e-mail e senha (RF01) com aviso de bloqueio temporário (RNF07)."""

    username = forms.EmailField(
        label='E-mail',
        widget=forms.EmailInput(attrs={'autofocus': True, 'autocomplete': 'email'}),
    )

    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'E-mail ou senha incorretos.',
        'inactive': 'Este usuário está desativado.',
        'bloqueado': (
            'Acesso bloqueado temporariamente após %(tentativas)d tentativas inválidas. '
            'Tente novamente em %(minutos)d minutos.'
        ),
    }

    def clean(self):
        email = self.cleaned_data.get('username')
        if email and TentativaLogin.esta_bloqueado(email):
            raise self.erro_bloqueio()
        try:
            return super().clean()
        except forms.ValidationError:
            if email and TentativaLogin.esta_bloqueado(email):
                raise self.erro_bloqueio() from None
            raise

    def erro_bloqueio(self):
        return forms.ValidationError(
            self.error_messages['bloqueado'],
            code='bloqueado',
            params={
                'tentativas': settings.LOGIN_MAX_TENTATIVAS,
                'minutos': settings.LOGIN_BLOQUEIO_MINUTOS,
            },
        )
