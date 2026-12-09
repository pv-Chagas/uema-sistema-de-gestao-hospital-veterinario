from datetime import date, timedelta

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, TemplateView

from core.horario import Turno
from core.permissoes import PerfilRequeridoMixin, usuario_tem_perfil

from .forms import EscalaForm
from .models import Escala, inicio_da_semana
from .permissoes import PERFIS_GESTAO_ESCALA, PERFIS_VER_ESCALA
from .servicos import copiar_semana


def semana_da_requisicao(request):
    try:
        return inicio_da_semana(date.fromisoformat(request.GET.get('semana', '')))
    except ValueError:
        return inicio_da_semana(timezone.localdate())


def url_semana(segunda):
    return f'{reverse("escalas:semana")}?semana={segunda.isoformat()}'


class SemanaView(PerfilRequeridoMixin, TemplateView):
    """Visão semanal da escala, com plantões de fim de semana (RF17)."""

    perfis_permitidos = PERFIS_VER_ESCALA
    template_name = 'escalas/semana.html'

    def get_context_data(self, **kwargs):
        segunda = semana_da_requisicao(self.request)
        dias = [segunda + timedelta(days=i) for i in range(7)]
        so_minhas = self.request.GET.get('minhas') == '1'
        escalas = Escala.objects.filter(data__gte=dias[0], data__lte=dias[-1]).select_related('profissional')
        if so_minhas:
            escalas = escalas.filter(profissional=self.request.user)
        por_celula = {}
        for escala in escalas:
            por_celula.setdefault((escala.turno, escala.data), []).append(escala)
        linhas = [
            {
                'turno': turno,
                'rotulo': rotulo,
                'celulas': [{'dia': dia, 'escalas': por_celula.get((turno, dia), [])} for dia in dias],
            }
            for turno, rotulo in Turno.choices
        ]
        return super().get_context_data(
            segunda=segunda,
            dias=dias,
            hoje=timezone.localdate(),
            linhas=linhas,
            so_minhas=so_minhas,
            anterior=segunda - timedelta(days=7),
            proxima=segunda + timedelta(days=7),
            pode_gerir=usuario_tem_perfil(self.request.user, PERFIS_GESTAO_ESCALA),
            **kwargs,
        )


class GestaoMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_GESTAO_ESCALA


class EscalaCreateView(GestaoMixin, CreateView):
    model = Escala
    form_class = EscalaForm
    template_name = 'escalas/escala_form.html'

    def get_initial(self):
        return {'data': self.request.GET.get('data'), 'turno': self.request.GET.get('turno')}

    def form_valid(self, form):
        self.object = form.save()
        messages.success(self.request, f'{self.object} adicionado à escala.')
        if 'continuar' in self.request.POST:
            return redirect(f'{reverse("escalas:nova")}?data={self.object.data.isoformat()}&turno={self.object.turno}')
        return redirect(url_semana(inicio_da_semana(self.object.data)))


class EscalaDeleteView(GestaoMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        escala = get_object_or_404(Escala, pk=pk)
        escala.delete()
        messages.success(request, f'{escala} removido da escala.')
        return redirect(url_semana(inicio_da_semana(escala.data)))


class CopiarSemanaView(GestaoMixin, View):
    """Repete na semana exibida a escala da semana anterior."""

    http_method_names = ['post']

    def post(self, request):
        destino = semana_da_requisicao(request)
        criadas = copiar_semana(destino - timedelta(days=7), destino)
        messages.success(request, f'{criadas} turno(s) copiados da semana anterior.')
        return redirect(url_semana(destino))
