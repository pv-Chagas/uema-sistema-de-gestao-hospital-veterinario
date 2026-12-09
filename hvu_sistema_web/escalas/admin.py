from django.contrib import admin

from .models import Escala


@admin.register(Escala)
class EscalaAdmin(admin.ModelAdmin):
    list_display = ['data', 'turno', 'profissional', 'funcao']
    list_filter = ['turno']
    date_hierarchy = 'data'
