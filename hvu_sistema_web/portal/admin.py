from django.contrib import admin

from .models import NotificacaoTutor, SolicitacaoDados


@admin.register(SolicitacaoDados)
class SolicitacaoDadosAdmin(admin.ModelAdmin):
    list_display = ['criada_em', 'tutor', 'tipo', 'status', 'respondida_em']
    list_filter = ['status', 'tipo']
    raw_id_fields = ['tutor']


@admin.register(NotificacaoTutor)
class NotificacaoTutorAdmin(admin.ModelAdmin):
    list_display = ['enviada_em', 'tutor', 'content_type', 'object_id']
    readonly_fields = [f.name for f in NotificacaoTutor._meta.fields]

    def has_add_permission(self, request):
        return False
