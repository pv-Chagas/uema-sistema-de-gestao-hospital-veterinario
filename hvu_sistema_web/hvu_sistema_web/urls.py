"""Rotas principais do projeto."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('', include('core.urls')),
    path('contas/', include('contas.urls')),
    path('auditoria/', include('auditoria.urls')),
    path('cadastros/', include('cadastros.urls')),
    path('recepcao/', include('recepcao.urls')),
    path('triagem/', include('triagem.urls')),
    path('clinico/', include('clinico.urls')),
    path('internacao/', include('internacao.urls')),
    path('vacinacao/', include('vacinacao.urls')),
    path('escalas/', include('escalas.urls')),
    path('portal/', include('portal.urls')),
    path('relatorios/', include('relatorios.urls')),
    path('pesquisa/', include('pesquisa.urls')),
    path('admin/', admin.site.urls),
]
