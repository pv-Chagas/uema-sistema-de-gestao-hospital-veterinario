from django.contrib import messages
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.functional import cached_property
from django.views.generic import CreateView, ListView

from cadastros.models import Animal
from core.permissoes import PerfilRequeridoMixin

from .forms import TesteRapidoForm, VacinacaoForm
from .models import DIAS_AVISO_DOSE, Vacinacao
from .permissoes import PERFIS_DOSES, PERFIS_VACINACAO


class DosesAVencerView(PerfilRequeridoMixin, ListView):
    """Doses vencidas ou a vencer nos próximos 7 dias (RF14)."""

    perfis_permitidos = PERFIS_DOSES
    template_name = 'vacinacao/doses.html'
    context_object_name = 'doses'

    def get_queryset(self):
        return Vacinacao.doses_a_vencer()

    def get_context_data(self, **kwargs):
        return super().get_context_data(dias_aviso=DIAS_AVISO_DOSE, hoje=timezone.localdate(), **kwargs)


class RegistroDoAnimalMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_VACINACAO
    template_name = 'vacinacao/registro_form.html'
    titulo = ''

    @cached_property
    def animal(self):
        return get_object_or_404(Animal.objects.select_related('tutor'), pk=self.kwargs['animal_pk'])

    def get_context_data(self, **kwargs):
        return super().get_context_data(animal=self.animal, titulo=self.titulo, **kwargs)

    def form_valid(self, form):
        form.instance.animal = self.animal
        form.instance.profissional = self.request.user
        messages.success(self.request, self.mensagem(form.instance))
        return super().form_valid(form)

    def get_success_url(self):
        return self.animal.get_absolute_url() + '#vacinas'


class VacinacaoCreateView(RegistroDoAnimalMixin, CreateView):
    form_class = VacinacaoForm
    titulo = 'Registrar vacina'

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # o clean() do modelo valida datas; precisa do animal para não falhar
        form.instance.animal = self.animal
        return form

    def mensagem(self, vacinacao):
        return f'Vacina {vacinacao.vacina} registrada para {self.animal.nome}.'


class TesteRapidoCreateView(RegistroDoAnimalMixin, CreateView):
    form_class = TesteRapidoForm
    titulo = 'Registrar teste rápido'

    def form_valid(self, form):
        form.instance.data_hora = timezone.now()
        return super().form_valid(form)

    def mensagem(self, teste):
        return f'Teste {teste.tipo} de {self.animal.nome}: {teste.get_resultado_display().lower()}.'
