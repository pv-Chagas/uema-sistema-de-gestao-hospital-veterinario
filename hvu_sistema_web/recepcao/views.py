from datetime import timedelta

from django.contrib import messages
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, FormView, ListView, TemplateView, UpdateView

from cadastros.models import Animal, Tutor
from cadastros.views import filtrar_por_nome_ou_cpf
from contas.models import Perfil
from core.horario import combinar, duracao_consulta, em_horario_de_atendimento, horarios_do_dia, intervalo_do_dia
from core.permissoes import PerfilRequeridoMixin, usuario_tem_perfil

from .forms import AgendamentoForm, CancelamentoForm, ChegadaForm, FiltroAgendaForm
from .models import Agendamento, Atendimento, StatusAgendamento
from .permissoes import PERFIS_AGENDA, PERFIS_RECEPCAO
from .servicos import RegraRecepcaoError, cancelar_agendamento, registrar_chegada, salvar_agendamento


class RecepcaoMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_RECEPCAO


class PainelRecepcaoView(RecepcaoMixin, TemplateView):
    """Tela do dia: consultas a receber e chegadas já registradas (UC03)."""

    template_name = 'recepcao/painel.html'

    def get_context_data(self, **kwargs):
        hoje = timezone.localdate()
        inicio, fim = intervalo_do_dia(hoje)
        return super().get_context_data(
            agendamentos=Agendamento.objects.filter(
                data_hora__gte=inicio, data_hora__lt=fim, status=StatusAgendamento.AGENDADO
            )
            .select_related('animal__tutor', 'veterinario')
            .order_by('data_hora'),
            atendimentos=Atendimento.objects.filter(data_hora_chegada__gte=inicio, data_hora_chegada__lt=fim)
            .select_related('animal__tutor', 'agendamento')
            .order_by('data_hora_chegada'),
            hoje=hoje,
            **kwargs,
        )


class AgendaView(PerfilRequeridoMixin, ListView):
    """Agenda do dia, filtrável por veterinário (UC02)."""

    perfis_permitidos = PERFIS_AGENDA
    template_name = 'recepcao/agenda.html'
    context_object_name = 'agendamentos'

    def get_queryset(self):
        dados = self.request.GET.copy()
        usuario = self.request.user
        if 'veterinario' not in dados and usuario.perfil == Perfil.VETERINARIO:
            dados['veterinario'] = usuario.pk  # o veterinário abre direto na própria agenda
        self.filtro = FiltroAgendaForm(dados)
        self.data = timezone.localdate()
        agendamentos = Agendamento.objects.select_related('animal__tutor', 'veterinario')
        if self.filtro.is_valid():
            self.data = self.filtro.cleaned_data['data'] or self.data
            if self.filtro.cleaned_data['veterinario']:
                agendamentos = agendamentos.filter(veterinario=self.filtro.cleaned_data['veterinario'])
        inicio, fim = intervalo_do_dia(self.data)
        return agendamentos.filter(data_hora__gte=inicio, data_hora__lt=fim).order_by(
            'data_hora', 'veterinario__first_name'
        )

    def get_context_data(self, **kwargs):
        veterinario = self.filtro.cleaned_data.get('veterinario') if self.filtro.is_valid() else None
        parametros_vet = f'&veterinario={veterinario.pk}' if veterinario else '&veterinario='
        return super().get_context_data(
            filtro=self.filtro,
            data=self.data,
            dia_anterior=f'?data={(self.data - timedelta(days=1)).isoformat()}{parametros_vet}',
            dia_seguinte=f'?data={(self.data + timedelta(days=1)).isoformat()}{parametros_vet}',
            pode_editar=usuario_tem_perfil(self.request.user, PERFIS_RECEPCAO),
            **kwargs,
        )


class EscolherAnimalView(RecepcaoMixin, ListView):
    """Busca do animal antes de agendar ou registrar chegada espontânea."""

    template_name = 'recepcao/escolher_animal.html'
    context_object_name = 'animais'
    paginate_by = 20
    acao = 'agendar'

    def get_queryset(self):
        self.termo = (self.request.GET.get('q') or '').strip()
        if not self.termo:
            return Animal.objects.none()
        tutores = filtrar_por_nome_ou_cpf(Tutor.objects.all(), self.termo)
        return Animal.objects.filter(Q(nome__icontains=self.termo) | Q(tutor__in=tutores)).select_related('tutor')

    def get_context_data(self, **kwargs):
        return super().get_context_data(acao=self.acao, termo=self.termo, **kwargs)


class AgendamentoFormMixin(RecepcaoMixin):
    model = Agendamento
    form_class = AgendamentoForm
    template_name = 'recepcao/agendamento_form.html'

    def form_valid(self, form):
        try:
            self.object = salvar_agendamento(form.instance)
        except RegraRecepcaoError as erro:
            form.add_error('horario', str(erro))
            return self.form_invalid(form)
        messages.success(self.request, self.mensagem_sucesso())
        return redirect(self.get_success_url())

    def get_success_url(self):
        data = timezone.localtime(self.object.data_hora).date().isoformat()
        return f'{reverse("recepcao:agenda")}?data={data}&veterinario={self.object.veterinario_id}'


class AgendamentoCreateView(AgendamentoFormMixin, CreateView):
    def dispatch(self, request, *args, **kwargs):
        self.animal = get_object_or_404(Animal.objects.select_related('tutor'), pk=kwargs['animal_pk'])
        return super().dispatch(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.instance.animal = self.animal
        return form

    def get_context_data(self, **kwargs):
        return super().get_context_data(animal=self.animal, **kwargs)

    def mensagem_sucesso(self):
        return (
            f'Consulta de {self.animal.nome} agendada para {timezone.localtime(self.object.data_hora):%d/%m/%Y %H:%M}.'
        )


class AgendamentoUpdateView(AgendamentoFormMixin, UpdateView):
    """Remarcar: muda data, horário ou veterinário de um agendamento em aberto."""

    context_object_name = 'agendamento'

    def get_queryset(self):
        return Agendamento.objects.filter(status=StatusAgendamento.AGENDADO).select_related('animal__tutor')

    def get_context_data(self, **kwargs):
        return super().get_context_data(animal=self.object.animal, **kwargs)

    def mensagem_sucesso(self):
        return f'Consulta remarcada para {timezone.localtime(self.object.data_hora):%d/%m/%Y %H:%M}.'


class AgendamentoCancelarView(RecepcaoMixin, FormView):
    form_class = CancelamentoForm
    template_name = 'recepcao/agendamento_cancelar.html'

    def dispatch(self, request, *args, **kwargs):
        self.agendamento = get_object_or_404(
            Agendamento.objects.select_related('animal__tutor', 'veterinario'), pk=kwargs['pk']
        )
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(agendamento=self.agendamento, **kwargs)

    def form_valid(self, form):
        try:
            cancelar_agendamento(self.agendamento, form.cleaned_data['motivo'])
        except RegraRecepcaoError as erro:
            messages.error(self.request, str(erro))
        else:
            messages.success(self.request, f'Consulta de {self.agendamento.animal.nome} cancelada.')
        data = timezone.localtime(self.agendamento.data_hora).date().isoformat()
        return redirect(f'{reverse("recepcao:agenda")}?data={data}')


class RegistrarChegadaView(RecepcaoMixin, View):
    """Registra a chegada e abre o atendimento (RF07), com ou sem agendamento."""

    http_method_names = ['post']

    def post(self, request, animal_pk):
        animal = get_object_or_404(Animal, pk=animal_pk)
        form = ChegadaForm(request.POST)
        if not form.is_valid():
            raise Http404
        agendamento = None
        if form.cleaned_data['agendamento']:
            agendamento = get_object_or_404(Agendamento, pk=form.cleaned_data['agendamento'])
        try:
            atendimento = registrar_chegada(animal, agendamento, form.cleaned_data['observacao'])
        except RegraRecepcaoError as erro:
            messages.error(request, str(erro))
        else:
            momento = timezone.localtime(atendimento.data_hora_chegada)
            messages.success(request, f'Chegada de {animal.nome} registrada às {momento:%H:%M}. Aguardando triagem.')
            if not em_horario_de_atendimento(atendimento.data_hora_chegada):
                messages.warning(
                    request, 'Chegada fora do horário de atendimento ao público (seg. a sex., 7h30–17h – RN01).'
                )
        return redirect('recepcao:painel')


class HorariosOcupadosView(RecepcaoMixin, View):
    """JSON com os horários já ocupados do veterinário no dia (usado no formulário de agendamento)."""

    def get(self, request):
        form = FiltroAgendaForm(request.GET)
        if not form.is_valid() or not form.cleaned_data['data'] or not form.cleaned_data['veterinario']:
            return JsonResponse({'ocupados': []})
        data, veterinario = form.cleaned_data['data'], form.cleaned_data['veterinario']
        ignorar = request.GET.get('ignorar')
        ignorar = int(ignorar) if ignorar and ignorar.isdigit() else None
        marcados = [
            ag.data_hora
            for ag in Agendamento.objects.filter(
                veterinario=veterinario,
                status=StatusAgendamento.AGENDADO,
                data_hora__gte=intervalo_do_dia(data)[0] - duracao_consulta(),
                data_hora__lt=intervalo_do_dia(data)[1] + duracao_consulta(),
            ).exclude(pk=ignorar)
        ]
        duracao = duracao_consulta()
        ocupados = [
            horario.strftime('%H:%M')
            for horario in horarios_do_dia()
            if any(abs(combinar(data, horario) - marcado) < duracao for marcado in marcados)
        ]
        return JsonResponse({'ocupados': ocupados})
