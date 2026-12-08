from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Profissional, TentativaLogin, Usuario


class ProfissionalInline(admin.StackedInline):
    model = Profissional
    can_delete = False
    extra = 0


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    """Gerenciamento de usuários e perfis pelo admin (RF02)."""

    inlines = [ProfissionalInline]

    ordering = ['email']
    list_display = ['email', 'first_name', 'last_name', 'perfil', 'is_active']
    list_filter = ['perfil', 'is_active', 'is_staff']
    search_fields = ['email', 'first_name', 'last_name']

    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Dados pessoais', {'fields': ('first_name', 'last_name')}),
        (
            'Perfil e permissões',
            {'fields': ('perfil', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')},
        ),
        ('Datas importantes', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('email', 'first_name', 'last_name', 'perfil', 'password1', 'password2'),
            },
        ),
    )


@admin.register(TentativaLogin)
class TentativaLoginAdmin(admin.ModelAdmin):
    """Consulta de bloqueios de login e desbloqueio manual (RNF07)."""

    list_display = ['email', 'falhas', 'ultima_falha', 'bloqueado_ate', 'bloqueado']
    search_fields = ['email']
    readonly_fields = ['email', 'falhas', 'ultima_falha', 'bloqueado_ate']
    actions = ['desbloquear']

    def has_add_permission(self, request):
        return False

    @admin.display(boolean=True, description='bloqueado agora')
    def bloqueado(self, obj):
        return obj.bloqueado

    @admin.action(description='Desbloquear e-mails selecionados')
    def desbloquear(self, request, queryset):
        quantidade = queryset.count()
        queryset.delete()
        self.message_user(request, f'{quantidade} e-mail(s) desbloqueado(s).')
