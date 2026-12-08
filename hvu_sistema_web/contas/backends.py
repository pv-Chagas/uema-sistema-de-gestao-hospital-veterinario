from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .models import TentativaLogin


class BloqueioModelBackend(ModelBackend):
    """ModelBackend que recusa qualquer login enquanto o e-mail estiver bloqueado (RNF07).

    Vale para todas as telas de login, inclusive a do Django Admin.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(get_user_model().USERNAME_FIELD)
        if username and TentativaLogin.esta_bloqueado(username):
            return None
        return super().authenticate(request, username=username, password=password, **kwargs)
