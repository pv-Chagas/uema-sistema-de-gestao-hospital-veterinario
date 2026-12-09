from .menu import itens_para


def menu(request):
    usuario = getattr(request, 'user', None)
    if usuario is None or not usuario.is_authenticated:
        return {'menu': []}
    return {'menu': itens_para(usuario, request.path)}
