"""Controle de acesso por perfil (RN08, RN11, RNF07)."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ImproperlyConfigured, PermissionDenied


def usuario_tem_perfil(usuario, perfis):
    """Indica se o usuário autenticado e ativo pertence a um dos perfis informados."""
    return bool(usuario.is_authenticated and usuario.is_active and usuario.perfil in perfis)


def perfil_requerido(*perfis):
    """Decorator para views baseadas em função.

    Uso: ``@perfil_requerido(Perfil.RECEPCAO, Perfil.VETERINARIO)``.
    Usuário anônimo vai para o login; perfil não autorizado recebe 403.
    """
    if not perfis:
        raise ValueError('Informe ao menos um perfil.')

    def decorator(view):
        @wraps(view)
        @login_required
        def _view(request, *args, **kwargs):
            if not usuario_tem_perfil(request.user, perfis):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return _view

    return decorator


class PerfilRequeridoMixin(LoginRequiredMixin):
    """Mixin para views baseadas em classe.

    Uso: ``perfis_permitidos = (Perfil.RECEPCAO,)``.
    """

    perfis_permitidos = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not self.perfis_permitidos:
            raise ImproperlyConfigured(f'{type(self).__name__} precisa definir perfis_permitidos.')
        if not usuario_tem_perfil(request.user, self.perfis_permitidos):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
