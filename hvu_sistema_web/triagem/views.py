from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import CreateView, ListView, UpdateView

from core.permissoes import PerfilRequeridoMixin, usuario_tem_perfil
from recepcao.models import Atendimento, StatusAtendimento

from .forms import FiltroFilaForm, TriagemForm
from .models import Gravidade, Triagem
from .permissoes import PERFIS_FILA, PERFIS_TRIAGEM
from .servicos import RegraTriagemError, aguardando_triagem, fila, reclassificar_triagem, registrar_triagem


class TriagemMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_TRIAGEM


class AguardandoTriagemView(TriagemMixin, ListView):
    """Animais que chegaram e ainda não passaram pela triagem (RN03)."""

    template_name = 'triagem/aguardando.html'
    context_object_name = 'atendimentos'

    def get_queryset(self):
        return aguardando_triagem()


class TriagemCreateView(TriagemMixin, CreateView):
    model = Triagem
    form_class = TriagemForm
    template_name = 'triagem/triagem_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.atendimento = get_object_or_404(
            Atendimento.objects.select_related('animal__tutor'), pk=kwargs['atendimento_pk']
        )
        if request.user.is_authenticated and self.atendimento.status != StatusAtendimento.AGUARDANDO_TRIAGEM:
            if usuario_tem_perfil(request.user, PERFIS_TRIAGEM):
                messages.info(request, f'{self.atendimento.animal.nome} já foi triado.')
                return redirect('triagem:fila')
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'animal': self.atendimento.animal}

    def get_context_data(self, **kwargs):
        return super().get_context_data(atendimento=self.atendimento, **kwargs)

    def form_valid(self, form):
        try:
            self.object = registrar_triagem(form.instance, self.atendimento, self.request.user)
        except RegraTriagemError as erro:
            messages.error(self.request, str(erro))
            return redirect('triagem:aguardando')
        messages.success(
            self.request,
            f'{self.atendimento.animal.nome} triado como {self.object.get_gravidade_display()} '
            f'e encaminhado à fila da {self.object.get_turno_encaminhado_display().lower()}.',
        )
        return redirect('triagem:aguardando')


class TriagemUpdateView(TriagemMixin, UpdateView):
    """Reclassificar a gravidade de quem ainda está na fila."""

    form_class = TriagemForm
    template_name = 'triagem/triagem_form.html'
    context_object_name = 'triagem'

    def get_queryset(self):
        return Triagem.objects.filter(atendimento__status=StatusAtendimento.NA_FILA).select_related(
            'atendimento__animal__tutor'
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(atendimento=self.object.atendimento, **kwargs)

    def form_valid(self, form):
        try:
            reclassificar_triagem(form.instance)
        except RegraTriagemError as erro:  # ex.: o veterinário chamou o animal enquanto se editava
            messages.error(self.request, str(erro))
        else:
            messages.success(self.request, f'Triagem de {self.object.atendimento.animal.nome} atualizada.')
        return redirect('triagem:fila')


class FilaView(PerfilRequeridoMixin, ListView):
    """Fila por gravidade e ordem de chegada, com atualização automática (UC05 · RF09)."""

    perfis_permitidos = PERFIS_FILA
    template_name = 'triagem/fila.html'
    context_object_name = 'fila'
    intervalo_atualizacao = 15  # segundos

    def get_queryset(self):
        self.filtro = FiltroFilaForm(self.request.GET or None)
        turno = self.filtro.cleaned_data['turno'] if self.filtro.is_valid() else None
        return fila(turno)

    def get_template_names(self):
        if self.request.GET.get('parcial'):
            return ['triagem/_fila.html']
        return [self.template_name]

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            filtro=self.filtro,
            atualizado_em=timezone.localtime(),
            intervalo_atualizacao=self.intervalo_atualizacao,
            total_aguardando_triagem=aguardando_triagem().count(),
            pode_triar=usuario_tem_perfil(self.request.user, PERFIS_TRIAGEM),
            emergencias=sum(1 for a in contexto['fila'] if a.triagem.gravidade == Gravidade.EMERGENCIA),
            url_parcial=f'{reverse("triagem:fila")}?{self._parametros_parcial()}',
        )
        return contexto

    def _parametros_parcial(self):
        parametros = self.request.GET.copy()
        parametros['parcial'] = '1'
        return parametros.urlencode()
