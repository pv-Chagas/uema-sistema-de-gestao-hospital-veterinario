from django.views.generic import TemplateView

from auditoria.models import Acao
from auditoria.servicos import registrar
from core.permissoes import PerfilRequeridoMixin

from .exportacao import resposta_csv, resposta_pdf
from .forms import PeriodoForm
from .permissoes import PERFIS_RELATORIOS
from .servicos import gerar_relatorio, indicadores_do_dia


class RelatorioView(PerfilRequeridoMixin, TemplateView):
    """Relatório por período com exportação CSV e PDF (RF21)."""

    perfis_permitidos = PERFIS_RELATORIOS
    template_name = 'relatorios/relatorio.html'

    def get(self, request, *args, **kwargs):
        form = PeriodoForm(request.GET if 'inicio' in request.GET else None, initial=PeriodoForm.periodo_padrao())
        if form.is_bound and not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        periodo = form.cleaned_data if form.is_bound else PeriodoForm.periodo_padrao()
        relatorio = gerar_relatorio(periodo['inicio'], periodo['fim'])
        formato = request.GET.get('formato')
        if formato in {'csv', 'pdf'}:
            registrar(
                Acao.ACESSO,
                request=request,
                entidade='relatorios.Relatorio',
                descricao=f'Exportação {formato.upper()} de {relatorio.inicio:%d/%m/%Y} a {relatorio.fim:%d/%m/%Y}',
            )
            return resposta_csv(relatorio) if formato == 'csv' else resposta_pdf(relatorio)
        return self.render_to_response(self.get_context_data(form=form, relatorio=relatorio))


class PainelView(PerfilRequeridoMixin, TemplateView):
    """Indicadores do dia (RF22)."""

    perfis_permitidos = PERFIS_RELATORIOS
    template_name = 'relatorios/painel.html'

    def get_context_data(self, **kwargs):
        return super().get_context_data(indicadores=indicadores_do_dia(), **kwargs)
