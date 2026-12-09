from django.contrib import admin

from .models import Animal, Tutor


class AnimalInline(admin.TabularInline):
    model = Animal
    extra = 0
    fields = ['nome', 'especie', 'raca', 'sexo', 'data_nascimento', 'peso', 'castrado']


@admin.register(Tutor)
class TutorAdmin(admin.ModelAdmin):
    list_display = ['nome', 'cpf_mascarado', 'telefone_formatado', 'consentimento_lgpd', 'data_consentimento']
    search_fields = ['nome', 'cpf', 'email']
    readonly_fields = ['consentimento_lgpd', 'data_consentimento', 'criado_em', 'atualizado_em']
    inlines = [AnimalInline]


@admin.register(Animal)
class AnimalAdmin(admin.ModelAdmin):
    list_display = ['nome', 'especie', 'raca', 'sexo', 'tutor']
    list_filter = ['especie', 'sexo', 'castrado']
    search_fields = ['nome', 'tutor__nome', 'tutor__cpf']
    autocomplete_fields = ['tutor']
