from django.contrib import admin

from .models import Triagem


@admin.register(Triagem)
class TriagemAdmin(admin.ModelAdmin):
    list_display = ['data_hora', 'atendimento', 'gravidade', 'turno_encaminhado', 'profissional']
    list_filter = ['gravidade', 'turno_encaminhado']
    date_hierarchy = 'data_hora'
    raw_id_fields = ['atendimento']
