from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from auditoria.models import Acao
from auditoria.servicos import registrar
from core.permissoes import PerfilRequeridoMixin, usuario_tem_perfil

from .anonimizacao import resposta_csv
from .forms import DecisaoForm, SolicitacaoExportacaoForm
from .models import SolicitacaoExportacao, StatusExportacao
from .permissoes import PERFIS_AUTORIZAR_EXPORTACAO, PERFIS_SOLICITAR_EXPORTACAO

PERFIS_PESQUISA = PERFIS_SOLICITAR_EXPORTACAO + PERFIS_AUTORIZAR_EXPORTACAO


class ExportacoesView(PerfilRequeridoMixin, ListView):
    """Pedidos do usuário; para a direção, todos os pedidos."""

    perfis_permitidos = PERFIS_PESQUISA
    template_name = 'pesquisa/lista.html'
    context_object_name = 'solicitacoes'

    def get_queryset(self):
        consulta = SolicitacaoExportacao.objects.select_related('solicitante', 'decidida_por')
        if self.e_direcao:
            return consulta
        return consulta.filter(solicitante=self.request.user)

    @property
    def e_direcao(self):
        return usuario_tem_perfil(self.request.user, PERFIS_AUTORIZAR_EXPORTACAO)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            e_direcao=self.e_direcao,
            pode_solicitar=usuario_tem_perfil(self.request.user, PERFIS_SOLICITAR_EXPORTACAO),
            **kwargs,
        )


class SolicitarView(PerfilRequeridoMixin, CreateView):
    perfis_permitidos = PERFIS_SOLICITAR_EXPORTACAO
    form_class = SolicitacaoExportacaoForm
    template_name = 'pesquisa/form.html'

    def form_valid(self, form):
        form.instance.solicitante = self.request.user
        form.instance.criada_em = timezone.now()
        form.save()
        messages.success(self.request, 'Pedido enviado à direção.')
        return redirect('pesquisa:lista')


class DecidirView(PerfilRequeridoMixin, UpdateView):
    perfis_permitidos = PERFIS_AUTORIZAR_EXPORTACAO
    form_class = DecisaoForm
    template_name = 'pesquisa/decidir.html'
    context_object_name = 'solicitacao'

    def get_queryset(self):
        return SolicitacaoExportacao.objects.filter(status=StatusExportacao.PENDENTE).select_related('solicitante')

    def form_valid(self, form):
        form.instance.decidida_por = self.request.user
        form.instance.decidida_em = timezone.now()
        form.save()
        messages.success(self.request, f'Pedido {form.instance.get_status_display().lower()}.')
        return redirect('pesquisa:lista')


class BaixarView(PerfilRequeridoMixin, View):
    """Download do CSV anonimizado: só o solicitante, só com autorização da direção."""

    perfis_permitidos = PERFIS_SOLICITAR_EXPORTACAO

    def get(self, request, pk):
        solicitacao = get_object_or_404(SolicitacaoExportacao, pk=pk, solicitante=request.user)
        if not solicitacao.autorizada:
            raise Http404('Pedido não autorizado.')
        registrar(
            Acao.ACESSO,
            request=request,
            entidade='pesquisa.SolicitacaoExportacao',
            objeto_id=str(solicitacao.pk),
            descricao='Download de dados anonimizados para pesquisa',
        )
        return resposta_csv(solicitacao)
