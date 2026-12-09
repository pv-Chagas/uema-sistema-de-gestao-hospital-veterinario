from django.contrib import admin

from .models import SolicitacaoExportacao


@admin.register(SolicitacaoExportacao)
class SolicitacaoExportacaoAdmin(admin.ModelAdmin):
    list_display = ['criada_em', 'solicitante', 'inicio', 'fim', 'status', 'decidida_por']
    list_filter = ['status']
