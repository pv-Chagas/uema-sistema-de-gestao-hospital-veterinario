from django.contrib import admin

from .models import Agendamento, Atendimento


@admin.register(Agendamento)
class AgendamentoAdmin(admin.ModelAdmin):
    list_display = ['data_hora', 'animal', 'veterinario', 'turno', 'status']
    list_filter = ['status', 'turno', 'veterinario']
    date_hierarchy = 'data_hora'
    search_fields = ['animal__nome', 'animal__tutor__nome']
    raw_id_fields = ['animal']


@admin.register(Atendimento)
class AtendimentoAdmin(admin.ModelAdmin):
    list_display = ['data_hora_chegada', 'animal', 'turno', 'status']
    list_filter = ['status', 'turno']
    date_hierarchy = 'data_hora_chegada'
    search_fields = ['animal__nome', 'animal__tutor__nome']
    raw_id_fields = ['animal', 'agendamento']
