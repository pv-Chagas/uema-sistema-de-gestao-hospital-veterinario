from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from auditoria.servicos import AuditarAcessoMixin, registrar_acesso
from cadastros.models import Animal
from clinico.models import Exame
from core.permissoes import PerfilRequeridoMixin

from .consultas import evolucoes_visiveis, exames_visiveis, procedimentos_visiveis
from .forms import RespostaSolicitacaoForm, SolicitacaoForm
from .models import SolicitacaoDados, StatusSolicitacao
from .permissoes import PERFIS_ATENDER_SOLICITACOES, PERFIS_TUTOR


class TutorMixin(PerfilRequeridoMixin):
    """Área do tutor: somente leitura e restrita aos próprios animais (RF18, RN07)."""

    perfis_permitidos = PERFIS_TUTOR

    @cached_property
    def tutor(self):
        return getattr(self.request.user, 'tutor', None)

    def get_context_data(self, **kwargs):
        return super().get_context_data(tutor=self.tutor, **kwargs)


class MeusAnimaisView(TutorMixin, TemplateView):
    template_name = 'portal/meus_animais.html'

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        if self.tutor:
            contexto['animais'] = self.tutor.animais.all()
        return contexto


class AnimalPortalView(TutorMixin, AuditarAcessoMixin, DetailView):
    template_name = 'portal/animal.html'
    context_object_name = 'animal'

    def get_queryset(self):
        # Animal de outro tutor responde 404: nem a existência é revelada
        return Animal.objects.filter(tutor=self.tutor) if self.tutor else Animal.objects.none()

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            exames=exames_visiveis(self.object),
            procedimentos=procedimentos_visiveis(self.object),
            evolucoes=evolucoes_visiveis(self.object),
            proximos_agendamentos=self.object.proximos_agendamentos(),
            **kwargs,
        )


class ExameArquivoPortalView(TutorMixin, View):
    def get(self, request, pk):
        exame = get_object_or_404(Exame.objects.select_related('consulta__atendimento__animal'), pk=pk)
        animal = exame.consulta.atendimento.animal
        if not self.tutor or animal.tutor_id != self.tutor.pk or not exames_visiveis(animal).filter(pk=pk).exists():
            raise Http404
        if not exame.arquivo:
            raise Http404
        try:
            arquivo = exame.arquivo.open('rb')
        except FileNotFoundError as erro:
            raise Http404 from erro
        registrar_acesso(request, exame, descricao='Download do anexo pelo tutor')
        nome = f'exame-{exame.pk}{exame.arquivo.name[exame.arquivo.name.rfind(".") :]}'
        return FileResponse(arquivo, filename=nome, as_attachment=not exame.anexo_e_imagem)


class MeusDadosView(TutorMixin, CreateView):
    """Dados cadastrais do tutor e pedidos de acesso/correção (LGPD · RNF09)."""

    form_class = SolicitacaoForm
    template_name = 'portal/meus_dados.html'

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        if self.tutor:
            contexto['solicitacoes'] = self.tutor.solicitacoes.all()
        return contexto

    def form_valid(self, form):
        if not self.tutor:
            raise Http404
        form.instance.tutor = self.tutor
        form.instance.criada_em = timezone.now()
        form.save()
        messages.success(self.request, 'Solicitação enviada. A recepção do HVU responderá por aqui.')
        return redirect('portal:meus_dados')


class AtenderMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_ATENDER_SOLICITACOES


class SolicitacoesView(AtenderMixin, ListView):
    template_name = 'portal/solicitacoes.html'
    context_object_name = 'solicitacoes'

    def get_queryset(self):
        status = self.request.GET.get('status', StatusSolicitacao.ABERTA)
        consulta = SolicitacaoDados.objects.select_related('tutor', 'respondida_por')
        if status in StatusSolicitacao.values:
            consulta = consulta.filter(status=status)
        return consulta.order_by('criada_em')

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            status_atual=self.request.GET.get('status', StatusSolicitacao.ABERTA),
            opcoes_status=StatusSolicitacao.choices,
            **kwargs,
        )


class ResponderSolicitacaoView(AtenderMixin, UpdateView):
    form_class = RespostaSolicitacaoForm
    template_name = 'portal/responder.html'
    context_object_name = 'solicitacao'

    def get_queryset(self):
        return SolicitacaoDados.objects.filter(status=StatusSolicitacao.ABERTA).select_related('tutor')

    def form_valid(self, form):
        form.instance.respondida_em = timezone.now()
        form.instance.respondida_por = self.request.user
        form.save()
        messages.success(self.request, f'Solicitação de {self.object.tutor.nome} respondida.')
        return redirect('portal:solicitacoes')
