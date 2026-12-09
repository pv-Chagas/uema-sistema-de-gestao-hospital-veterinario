from django.contrib import admin

from .models import Animal, Tutor


class AnimalInline(admin.TabularInline):
    """Permite cadastrar os animais na mesma tela do tutor."""

    model = Animal
    extra = 1


@admin.register(Tutor)
class TutorAdmin(admin.ModelAdmin):
    list_display = ['nome', 'cpf_formatado', 'telefone', 'email', 'consentimento_lgpd']
    search_fields = ['nome', 'cpf', 'email']
    list_filter = ['consentimento_lgpd']
    readonly_fields = ['data_consentimento']
    inlines = [AnimalInline]

    @admin.display(description='CPF')
    def cpf_formatado(self, obj):
        return obj.cpf_formatado


@admin.register(Animal)
class AnimalAdmin(admin.ModelAdmin):
    list_display = ['nome', 'especie', 'raca', 'sexo', 'tutor']
    search_fields = ['nome', 'tutor__nome', 'tutor__cpf']
    list_filter = ['especie', 'sexo', 'castrado']
    autocomplete_fields = ['tutor']