from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import CreateView, DetailView, FormView, ListView

from auditoria.servicos import AuditarAcessoMixin
from clinico.models import Consulta
from core.permissoes import PerfilRequeridoMixin, usuario_tem_perfil

from .forms import AltaForm, EvolucaoForm, InternacaoForm
from .models import EvolucaoInternacao, Internacao
from .permissoes import PERFIS_INTERNAR, PERFIS_PLANTAO
from .servicos import RegraInternacaoError, dar_alta, internados, internar, registrar_evolucao


class InternadosView(PerfilRequeridoMixin, ListView):
    """Lista dos internados para a equipe de plantão, em qualquer dia (RN04)."""

    perfis_permitidos = PERFIS_PLANTAO
    template_name = 'internacao/lista.html'
    context_object_name = 'internacoes'

    def get_queryset(self):
        return internados().order_by('leito')


class InternarView(PerfilRequeridoMixin, CreateView):
    perfis_permitidos = PERFIS_INTERNAR
    model = Internacao
    form_class = InternacaoForm
    template_name = 'internacao/internar.html'

    def get(self, request, *args, **kwargs):
        self.carregar_consulta()
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.carregar_consulta()
        return super().post(request, *args, **kwargs)

    def carregar_consulta(self):
        self.consulta = get_object_or_404(
            Consulta.objects.select_related('atendimento__animal__tutor'), pk=self.kwargs['consulta_pk']
        )
        if not self.consulta.pode_editar(self.request.user):
            raise PermissionDenied('Só o veterinário responsável pela consulta em andamento pode internar.')

    def get_context_data(self, **kwargs):
        return super().get_context_data(consulta=self.consulta, ocupados=internados().order_by('leito'), **kwargs)

    def form_valid(self, form):
        try:
            self.object = internar(form.instance, self.consulta, self.request.user)
        except RegraInternacaoError as erro:
            form.add_error(None, str(erro))
            return self.form_invalid(form)
        messages.success(self.request, f'{self.object.animal.nome} internado no leito {self.object.leito}.')
        return redirect(self.object)


class InternacaoDetailView(PerfilRequeridoMixin, AuditarAcessoMixin, DetailView):
    """Ficha da internação com as evoluções e o formulário de nova evolução."""

    perfis_permitidos = PERFIS_PLANTAO
    template_name = 'internacao/detalhe.html'
    context_object_name = 'internacao'

    def get_queryset(self):
        return Internacao.objects.select_related(
            'atendimento__animal__tutor', 'atendimento__triagem', 'consulta', 'veterinario', 'alta_por'
        )

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        ativa = self.object.ativa
        contexto.update(
            evolucoes=self.object.evolucoes.select_related('profissional'),
            form_evolucao=kwargs.get('form_evolucao') or (EvolucaoForm() if ativa else None),
            pode_dar_alta=ativa and usuario_tem_perfil(self.request.user, PERFIS_INTERNAR),
        )
        return contexto


class EvolucaoCreateView(PerfilRequeridoMixin, CreateView):
    perfis_permitidos = PERFIS_PLANTAO
    model = EvolucaoInternacao
    form_class = EvolucaoForm
    http_method_names = ['post']

    def post(self, request, *args, **kwargs):
        self.internacao = get_object_or_404(Internacao, pk=kwargs['pk'])
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            registrar_evolucao(form.instance, self.internacao, self.request.user)
        except RegraInternacaoError as erro:
            messages.error(self.request, str(erro))
        else:
            messages.success(self.request, 'Evolução registrada.')
        return redirect(f'{self.internacao.get_absolute_url()}#evolucoes')

    def form_invalid(self, form):
        visao = InternacaoDetailView(request=self.request, kwargs={'pk': self.internacao.pk})
        visao.object = visao.get_object()
        return visao.render_to_response(visao.get_context_data(form_evolucao=form))


class AltaView(PerfilRequeridoMixin, FormView):
    perfis_permitidos = PERFIS_INTERNAR
    form_class = AltaForm
    template_name = 'internacao/alta.html'

    def dispatch(self, request, *args, **kwargs):
        self.internacao = get_object_or_404(Internacao.objects.select_related('atendimento__animal'), pk=kwargs['pk'])
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        if not self.internacao.ativa:
            messages.info(request, 'Esta internação já recebeu alta.')
            return redirect(self.internacao)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(internacao=self.internacao, **kwargs)

    def form_valid(self, form):
        try:
            dar_alta(self.internacao, form.cleaned_data['resumo_alta'], self.request.user)
        except RegraInternacaoError as erro:
            messages.error(self.request, str(erro))
            return redirect(self.internacao)
        messages.success(self.request, f'Alta de {self.internacao.animal.nome} registrada.')
        return redirect('internacao:lista')
