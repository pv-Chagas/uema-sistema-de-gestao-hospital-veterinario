from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from auditoria.servicos import AuditarAcessoMixin, registrar_acesso
from cadastros.models import Animal
from core.permissoes import PerfilRequeridoMixin, usuario_tem_perfil
from recepcao.models import Atendimento
from triagem.servicos import fila

from .forms import ConsultaForm, ExameResultadoForm, ExameSolicitacaoForm, ProcedimentoForm
from .historico import TipoEvento, linha_do_tempo
from .models import Consulta, Exame
from .permissoes import PERFIS_CLINICOS, PERFIS_ENSINO, PERFIS_EXAMES, PERFIS_HISTORICO, PERFIS_PRONTUARIO
from .servicos import RegraClinicaError, chamar_proximo, finalizar_consulta, iniciar_consulta, registrar_resultado


class ClinicoMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_CLINICOS


class ConsultorioView(ClinicoMixin, ListView):
    """Painel do veterinário: consultas em andamento e fila para chamar o próximo."""

    template_name = 'clinico/consultorio.html'
    context_object_name = 'em_andamento'

    def get_queryset(self):
        return Consulta.objects.filter(veterinario=self.request.user, finalizada_em__isnull=True).select_related(
            'atendimento__animal__tutor', 'atendimento__triagem'
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(fila=fila(), **kwargs)


class ChamarProximoView(ClinicoMixin, View):
    http_method_names = ['post']

    def post(self, request):
        consulta = chamar_proximo(request.user)
        if consulta is None:
            messages.info(request, 'Não há animais na fila.')
            return redirect('clinico:consultorio')
        messages.success(request, f'{consulta.animal.nome} chamado para o consultório.')
        return redirect('clinico:consulta', consulta.pk)


class AtenderView(ClinicoMixin, View):
    """Chama um animal específico da fila (ex.: emergência que chegou depois de uma consulta já planejada)."""

    http_method_names = ['post']

    def post(self, request, atendimento_pk):
        atendimento = get_object_or_404(Atendimento, pk=atendimento_pk)
        try:
            consulta = iniciar_consulta(atendimento, request.user)
        except RegraClinicaError as erro:
            messages.error(request, str(erro))
            return redirect('clinico:consultorio')
        return redirect('clinico:consulta', consulta.pk)


class OcultarTutorMixin:
    """Professor e estudante veem o caso clínico sem os dados do tutor (LGPD · RNF09)."""

    def get_context_data(self, **kwargs):
        return super().get_context_data(ocultar_tutor=usuario_tem_perfil(self.request.user, PERFIS_ENSINO), **kwargs)


class ConsultaMixin:
    """Carrega a consulta e decide se o usuário pode alterá-la."""

    def carregar_consulta(self, pk, exigir_edicao=False):
        consulta = get_object_or_404(
            Consulta.objects.select_related('atendimento__animal__tutor', 'atendimento__triagem', 'veterinario'), pk=pk
        )
        if exigir_edicao and not consulta.pode_editar(self.request.user):
            raise PermissionDenied('Só o veterinário responsável altera a consulta, e apenas enquanto ela está aberta.')
        return consulta


class ConsultaView(PerfilRequeridoMixin, ConsultaMixin, OcultarTutorMixin, AuditarAcessoMixin, UpdateView):
    """Prontuário da consulta (RF10): editável pelo responsável enquanto aberta; leitura para a equipe."""

    perfis_permitidos = PERFIS_HISTORICO
    form_class = ConsultaForm
    template_name = 'clinico/consulta.html'
    context_object_name = 'consulta'

    def get_object(self, queryset=None):
        return self.carregar_consulta(self.kwargs['pk'])

    def post(self, request, *args, **kwargs):
        self.carregar_consulta(kwargs['pk'], exigir_edicao=True)
        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            pode_editar=self.object.pode_editar(self.request.user),
            exames=self.object.exames.select_related('resultado_por'),
            procedimentos=self.object.procedimentos.select_related('realizado_por'),
            triagem=getattr(self.object.atendimento, 'triagem', None),
            pode_registrar_resultado=usuario_tem_perfil(self.request.user, PERFIS_EXAMES),
        )
        return contexto

    def form_valid(self, form):
        form.save()
        if 'finalizar' in self.request.POST:
            try:
                finalizar_consulta(self.object)
            except RegraClinicaError as erro:
                messages.error(self.request, str(erro))
                return redirect('clinico:consulta', self.object.pk)
            messages.success(self.request, f'Consulta de {self.object.animal.nome} finalizada.')
            return redirect('clinico:consultorio')
        messages.success(self.request, 'Prontuário salvo.')
        return redirect('clinico:consulta', self.object.pk)


class ItemDaConsultaCreateView(ClinicoMixin, ConsultaMixin, CreateView):
    """Base para exames e procedimentos adicionados a uma consulta aberta."""

    template_name = 'clinico/item_form.html'
    titulo = ''

    @cached_property
    def consulta(self):
        return self.carregar_consulta(self.kwargs['consulta_pk'], exigir_edicao=True)

    def get(self, request, *args, **kwargs):
        self.consulta  # noqa: B018 - valida a consulta antes de exibir o formulário
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.consulta  # noqa: B018
        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(consulta=self.consulta, titulo=self.titulo, **kwargs)

    def get_success_url(self):
        return f'{self.consulta.get_absolute_url()}#{self.ancora}'


class ExameCreateView(ItemDaConsultaCreateView):
    """Solicitação de exame (UC08 · RF11)."""

    form_class = ExameSolicitacaoForm
    titulo = 'Solicitar exame'
    ancora = 'exames'

    def form_valid(self, form):
        form.instance.consulta = self.consulta
        messages.success(self.request, f'Exame "{form.instance.tipo}" solicitado.')
        return super().form_valid(form)


class ProcedimentoCreateView(ItemDaConsultaCreateView):
    """Registro de procedimento clínico ou cirúrgico (UC09 · RF12)."""

    form_class = ProcedimentoForm
    titulo = 'Registrar procedimento'
    ancora = 'procedimentos'

    def form_valid(self, form):
        form.instance.consulta = self.consulta
        form.instance.realizado_por = self.request.user
        messages.success(self.request, f'Procedimento "{form.instance.nome}" registrado.')
        return super().form_valid(form)


class ExamesPendentesView(PerfilRequeridoMixin, ListView):
    perfis_permitidos = PERFIS_EXAMES
    template_name = 'clinico/exames_pendentes.html'
    context_object_name = 'exames'

    def get_queryset(self):
        return (
            Exame.objects.filter(data_resultado__isnull=True)
            .select_related('consulta__atendimento__animal', 'consulta__veterinario')
            .order_by('data_solicitacao')
        )


class ExameResultadoView(PerfilRequeridoMixin, UpdateView):
    """Resultado do exame em texto e/ou anexo (RF11); pode chegar depois da consulta finalizada."""

    perfis_permitidos = PERFIS_EXAMES
    model = Exame
    form_class = ExameResultadoForm
    template_name = 'clinico/exame_resultado.html'
    context_object_name = 'exame'

    def get_queryset(self):
        return Exame.objects.select_related('consulta__atendimento__animal')

    def form_valid(self, form):
        registrar_resultado(form.instance, self.request.user)
        messages.success(self.request, f'Resultado de "{self.object.tipo}" registrado.')
        return redirect(f'{self.object.consulta.get_absolute_url()}#exames')


class ExameArquivoView(PerfilRequeridoMixin, View):
    """Entrega o anexo só para quem pode ver o prontuário, registrando o acesso (LGPD · RNF02).

    Professor e estudante não baixam anexos: laudos costumam trazer nome e contato do tutor.
    """

    perfis_permitidos = PERFIS_PRONTUARIO

    def get(self, request, pk):
        exame = get_object_or_404(Exame, pk=pk)
        if not exame.arquivo:
            raise Http404('Exame sem anexo.')
        try:
            arquivo = exame.arquivo.open('rb')
        except FileNotFoundError as erro:
            raise Http404('Arquivo não encontrado.') from erro
        registrar_acesso(request, exame, descricao='Download do anexo do exame')
        nome = f'exame-{exame.pk}{exame.arquivo.name[exame.arquivo.name.rfind(".") :]}'
        return FileResponse(arquivo, filename=nome, as_attachment=not exame.anexo_e_imagem)


class HistoricoBuscaView(PerfilRequeridoMixin, ListView):
    """Busca de animais para consultar o histórico clínico (UC11)."""

    perfis_permitidos = PERFIS_HISTORICO
    template_name = 'clinico/historico_busca.html'
    context_object_name = 'animais'
    paginate_by = 20

    def get_queryset(self):
        self.termo = self.request.GET.get('q', '').strip()
        animais = Animal.objects.select_related('tutor').order_by('nome')
        if self.termo:
            animais = animais.filter(nome__icontains=self.termo)
        return animais

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            termo=self.termo, ocultar_tutor=usuario_tem_perfil(self.request.user, PERFIS_ENSINO), **kwargs
        )


class ProntuarioAnimalView(PerfilRequeridoMixin, OcultarTutorMixin, AuditarAcessoMixin, DetailView):
    """Histórico clínico do animal em ordem cronológica (UC11 · RF16), somente leitura."""

    perfis_permitidos = PERFIS_HISTORICO
    model = Animal
    template_name = 'clinico/prontuario.html'
    context_object_name = 'animal'

    def get_queryset(self):
        return Animal.objects.select_related('tutor')

    def get_context_data(self, **kwargs):
        grupos = [g for g in self.request.GET.getlist('tipo') if g in TipoEvento.GRUPOS]
        eventos = linha_do_tempo(self.object, grupos)
        if usuario_tem_perfil(self.request.user, PERFIS_ENSINO):
            # ensino só abre a consulta (somente leitura); anexos e fichas de internação ficam com a equipe
            for evento in eventos:
                if evento.tipo != TipoEvento.CONSULTA:
                    evento.url = ''
        return super().get_context_data(
            eventos=eventos,
            grupos=TipoEvento.ROTULOS_GRUPOS,
            grupos_marcados=grupos,
            **kwargs,
        )
