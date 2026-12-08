"""Guarda a requisição atual para que sinais de modelo saibam quem fez a alteração."""

from contextvars import ContextVar

_requisicao_atual = ContextVar('requisicao_atual', default=None)


def definir_requisicao(request):
    return _requisicao_atual.set(request)


def restaurar(token):
    _requisicao_atual.reset(token)


def requisicao_atual():
    return _requisicao_atual.get()


def ip_da_requisicao(request):
    if request is None:
        return None
    return request.META.get('REMOTE_ADDR') or None


class AuditoriaMiddleware:
    """Deve vir depois do AuthenticationMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = definir_requisicao(request)
        try:
            return self.get_response(request)
        finally:
            restaurar(token)
