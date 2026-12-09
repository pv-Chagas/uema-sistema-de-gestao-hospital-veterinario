from functools import cached_property

from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from auditoria.servicos import AuditarAcessoMixin
from contas.models import PERFIS_PROFISSIONAIS, Perfil
from core.permissoes import PerfilRequeridoMixin, usuario_tem_perfil

from .forms import AnimalForm, FiltroTutoresForm, TutorForm
from .models import Animal, Tutor
from .validators import somente_digitos

PERFIS_CONSULTA = (*PERFIS_PROFISSIONAIS, Perfil.ADMINISTRADOR)
PERFIS_EDICAO = (Perfil.RECEPCAO, Perfil.ADMINISTRADOR)


class ConsultaCadastrosMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_CONSULTA

    def get_context_data(self, **kwargs):
        pode_editar = usuario_tem_perfil(self.request.user, PERFIS_EDICAO)
        return super().get_context_data(pode_editar=pode_editar, **kwargs)


class EdicaoCadastrosMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_EDICAO


class TutorListView(ConsultaCadastrosMixin, ListView):
    template_name = 'cadastros/tutor_lista.html'
    context_object_name = 'tutores'
    paginate_by = 20

    def get_queryset(self):
        tutores = Tutor.objects.annotate(total_animais=Count('animais')).order_by('nome', 'pk')
        self.filtro = FiltroTutoresForm(self.request.GET or None)
        if self.filtro.is_valid() and self.filtro.cleaned_data['q'].strip():
            termo = self.filtro.cleaned_data['q'].strip()
            condicao = Q(nome__icontains=termo)
            digitos = somente_digitos(termo)
            if digitos:
                condicao |= Q(cpf__contains=digitos)
            tutores = tutores.filter(condicao)
        return tutores

    def get_context_data(self, **kwargs):
        return super().get_context_data(filtro=self.filtro, **kwargs)


class TutorDetailView(ConsultaCadastrosMixin, AuditarAcessoMixin, DetailView):
    model = Tutor
    template_name = 'cadastros/tutor_detalhe.html'
    context_object_name = 'tutor'

    def get_context_data(self, **kwargs):
        return super().get_context_data(animais=self.object.animais.all(), **kwargs)


class TutorCreateView(EdicaoCadastrosMixin, CreateView):
    model = Tutor
    form_class = TutorForm
    template_name = 'cadastros/tutor_form.html'

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, f'Tutor {self.object.nome} cadastrado.')
        return resposta

    def get_success_url(self):
        return reverse('cadastros:tutor_detalhe', args=[self.object.pk])


class TutorUpdateView(EdicaoCadastrosMixin, AuditarAcessoMixin, UpdateView):
    model = Tutor
    form_class = TutorForm
    template_name = 'cadastros/tutor_form.html'
    context_object_name = 'tutor'

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, 'Dados do tutor atualizados.')
        return resposta

    def get_success_url(self):
        return reverse('cadastros:tutor_detalhe', args=[self.object.pk])


class AnimalDoTutorMixin(EdicaoCadastrosMixin):
    model = Animal
    form_class = AnimalForm
    template_name = 'cadastros/animal_form.html'

    @cached_property
    def tutor(self):
        return get_object_or_404(Tutor, pk=self.kwargs['tutor_pk'])

    def get_context_data(self, **kwargs):
        return super().get_context_data(tutor=self.tutor, **kwargs)

    def get_success_url(self):
        return reverse('cadastros:tutor_detalhe', args=[self.tutor.pk])


class AnimalCreateView(AnimalDoTutorMixin, CreateView):
    def form_valid(self, form):
        form.instance.tutor = self.tutor
        resposta = super().form_valid(form)
        messages.success(self.request, f'Animal {self.object.nome} cadastrado.')
        return resposta


class AnimalUpdateView(AnimalDoTutorMixin, AuditarAcessoMixin, UpdateView):
    context_object_name = 'animal'

    def get_queryset(self):
        return self.tutor.animais.all()

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, f'Dados de {self.object.nome} atualizados.')
        return resposta
