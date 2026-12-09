from django.contrib import admin

from .models import Consulta, Exame, Procedimento


class ExameInline(admin.TabularInline):
    model = Exame
    extra = 0
    fields = ['categoria', 'tipo', 'data_resultado', 'visivel_tutor']
    readonly_fields = ['data_resultado']


class ProcedimentoInline(admin.TabularInline):
    model = Procedimento
    extra = 0
    fields = ['tipo', 'nome', 'data_hora', 'visivel_tutor']


@admin.register(Consulta)
class ConsultaAdmin(admin.ModelAdmin):
    list_display = ['data_hora', 'atendimento', 'veterinario', 'finalizada_em']
    list_filter = ['veterinario']
    date_hierarchy = 'data_hora'
    raw_id_fields = ['atendimento']
    inlines = [ExameInline, ProcedimentoInline]
