from django.contrib import admin

from .models import TesteRapido, Vacinacao


@admin.register(Vacinacao)
class VacinacaoAdmin(admin.ModelAdmin):
    list_display = ['data_aplicacao', 'animal', 'vacina', 'lote', 'proxima_dose']
    search_fields = ['vacina', 'lote', 'animal__nome']
    raw_id_fields = ['animal']


@admin.register(TesteRapido)
class TesteRapidoAdmin(admin.ModelAdmin):
    list_display = ['data_hora', 'animal', 'tipo', 'resultado']
    list_filter = ['resultado']
    raw_id_fields = ['animal']
