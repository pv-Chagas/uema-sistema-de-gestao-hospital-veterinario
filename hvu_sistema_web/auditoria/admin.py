from django.contrib import admin

from .models import RegistroAuditoria


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    """Somente consulta: ninguém altera ou exclui registros de auditoria (RNF10)."""

    list_display = ['data_hora', 'usuario_email', 'acao', 'entidade', 'objeto_id', 'ip']
    list_filter = ['acao', 'entidade', 'data_hora']
    search_fields = ['usuario_email', 'descricao', 'objeto_id', 'ip']
    date_hierarchy = 'data_hora'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
