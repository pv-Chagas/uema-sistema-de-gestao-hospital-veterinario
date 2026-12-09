from django.contrib import admin

from .models import EvolucaoInternacao, Internacao


class EvolucaoInline(admin.TabularInline):
    model = EvolucaoInternacao
    extra = 0
    fields = ['data_hora', 'profissional', 'descricao', 'visivel_tutor']


@admin.register(Internacao)
class InternacaoAdmin(admin.ModelAdmin):
    list_display = ['data_entrada', 'atendimento', 'leito', 'veterinario', 'data_alta']
    list_filter = ['data_alta']
    raw_id_fields = ['atendimento', 'consulta']
    inlines = [EvolucaoInline]
