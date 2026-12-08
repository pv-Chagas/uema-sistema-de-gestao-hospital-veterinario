from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .menu import itens_para


@login_required
def inicio(request):
    """Página inicial: atalhos para os módulos liberados ao perfil do usuário."""
    atalhos = [item for item in itens_para(request.user) if item['url'] != request.path]
    return render(request, 'core/inicio.html', {'atalhos': atalhos})
