from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.generic import CreateView, DetailView, FormView, ListView, UpdateView

from auditoria.models import Acao
from auditoria.servicos import AuditarAcessoMixin, registrar
from core.permissoes import PerfilRequeridoMixin, perfil_requerido, usuario_tem_perfil

from .forms import AnimalForm, BuscaForm, FiltroAnimaisForm, ImportacaoForm, TutorForm
from .importacao import ImportacaoError, csv_modelo, importar
from .models import Animal, Tutor
from .permissoes import PERFIS_CONSULTA, PERFIS_EDICAO, PERFIS_IMPORTACAO
from .validadores import somente_digitos


class ConsultaMixin(PerfilRequeridoMixin):
    perfis_permitidos = PERFIS_CONSULTA

    def get_context_data(self, **kwargs):
        pode_editar = usuario_tem_perfil(self.request.user, PERFIS_EDICAO)
        return super().get_context_data(pode_editar=pode_editar, **kwargs)


class EdicaoMixin(ConsultaMixin):
    perfis_permitidos = PERFIS_EDICAO


def filtrar_por_nome_ou_cpf(queryset, termo, prefixo=''):
    termo = (termo or '').strip()
    if not termo:
        return queryset
    filtro = Q(**{f'{prefixo}nome__icontains': termo})
    digitos = somente_digitos(termo)
    if len(digitos) >= 3:
        filtro |= Q(**{f'{prefixo}cpf__contains': digitos})
    return queryset.filter(filtro)


# Tutores – RF03, RF05


class TutorListView(ConsultaMixin, ListView):
    template_name = 'cadastros/tutor_lista.html'
    context_object_name = 'tutores'
    paginate_by = 20

    def get_queryset(self):
        self.busca = BuscaForm(self.request.GET or None, ajuda='Nome ou CPF do tutor.')
        # order_by explícito: consultas com GROUP BY não usam o Meta.ordering
        tutores = Tutor.objects.annotate(total_animais=Count('animais')).order_by('nome')
        if self.busca.is_valid():
            tutores = filtrar_por_nome_ou_cpf(tutores, self.busca.cleaned_data['q'])
        return tutores

    def get_context_data(self, **kwargs):
        return super().get_context_data(busca=self.busca, **kwargs)


class TutorDetailView(ConsultaMixin, AuditarAcessoMixin, DetailView):
    model = Tutor
    template_name = 'cadastros/tutor_detalhe.html'
    context_object_name = 'tutor'

    def get_queryset(self):
        return Tutor.objects.select_related('usuario').prefetch_related('animais')


class TutorCreateView(EdicaoMixin, CreateView):
    model = Tutor
    form_class = TutorForm
    template_name = 'cadastros/tutor_form.html'

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, f'Tutor {self.object.nome} cadastrado. Agora cadastre o animal.')
        return resposta

    def get_success_url(self):
        return reverse('cadastros:animal_novo', args=[self.object.pk])


class TutorUpdateView(EdicaoMixin, AuditarAcessoMixin, UpdateView):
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


# Animais – RF04


class AnimalListView(ConsultaMixin, ListView):
    template_name = 'cadastros/animal_lista.html'
    context_object_name = 'animais'
    paginate_by = 20

    def get_queryset(self):
        self.filtro = FiltroAnimaisForm(self.request.GET or None, ajuda='Nome do animal, nome ou CPF do tutor.')
        animais = Animal.objects.select_related('tutor')
        if self.filtro.is_valid():
            dados = self.filtro.cleaned_data
            termo = (dados['q'] or '').strip()
            if termo:
                por_tutor = filtrar_por_nome_ou_cpf(Tutor.objects.all(), termo)
                animais = animais.filter(Q(nome__icontains=termo) | Q(tutor__in=por_tutor))
            if dados['especie']:
                animais = animais.filter(especie=dados['especie'])
        return animais

    def get_context_data(self, **kwargs):
        return super().get_context_data(filtro=self.filtro, **kwargs)


class AnimalDetailView(ConsultaMixin, AuditarAcessoMixin, DetailView):
    model = Animal
    template_name = 'cadastros/animal_detalhe.html'
    context_object_name = 'animal'

    def get_queryset(self):
        return Animal.objects.select_related('tutor')

    def get_context_data(self, **kwargs):
        from clinico.permissoes import PERFIS_PRONTUARIO
        from recepcao.permissoes import PERFIS_RECEPCAO
        from vacinacao.permissoes import PERFIS_VACINACAO

        return super().get_context_data(
            pode_recepcionar=usuario_tem_perfil(self.request.user, PERFIS_RECEPCAO),
            pode_ver_prontuario=usuario_tem_perfil(self.request.user, PERFIS_PRONTUARIO),
            proximos_agendamentos=self.object.proximos_agendamentos(),
            atendimento_em_aberto=self.object.atendimento_em_aberto(),
            pode_vacinar=usuario_tem_perfil(self.request.user, PERFIS_VACINACAO),
            vacinacoes=self.object.vacinacoes.all()[:10],
            testes_rapidos=self.object.testes_rapidos.all()[:10],
            **kwargs,
        )


class AnimalCreateView(EdicaoMixin, CreateView):
    model = Animal
    form_class = AnimalForm
    template_name = 'cadastros/animal_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.tutor = get_object_or_404(Tutor, pk=kwargs['tutor_pk'])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(tutor=self.tutor, **kwargs)

    def form_valid(self, form):
        form.instance.tutor = self.tutor
        resposta = super().form_valid(form)
        messages.success(self.request, f'Animal {self.object.nome} cadastrado para {self.tutor.nome}.')
        return resposta

    def get_success_url(self):
        return reverse('cadastros:animal_detalhe', args=[self.object.pk])


class AnimalUpdateView(EdicaoMixin, AuditarAcessoMixin, UpdateView):
    model = Animal
    form_class = AnimalForm
    template_name = 'cadastros/animal_form.html'
    context_object_name = 'animal'

    def get_queryset(self):
        return Animal.objects.select_related('tutor')

    def get_context_data(self, **kwargs):
        return super().get_context_data(tutor=self.object.tutor, **kwargs)

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, 'Dados do animal atualizados.')
        return resposta

    def get_success_url(self):
        return reverse('cadastros:animal_detalhe', args=[self.object.pk])


class ImportacaoView(PerfilRequeridoMixin, FormView):
    """Importação de tutores e animais via CSV com relatório de inconsistências (RF25)."""

    perfis_permitidos = PERFIS_IMPORTACAO
    form_class = ImportacaoForm
    template_name = 'cadastros/importacao.html'

    def form_valid(self, form):
        simulacao = 'importar' not in self.request.POST
        try:
            resultado = importar(form.cleaned_data['arquivo'], simulacao=simulacao)
        except ImportacaoError as erro:
            form.add_error('arquivo', str(erro))
            return self.form_invalid(form)
        if not simulacao:
            registrar(
                Acao.CRIACAO,
                request=self.request,
                entidade='cadastros.Importacao',
                descricao=(
                    f'Importação CSV: {resultado.tutores_criados} tutor(es) e {resultado.animais_criados} animal(is); '
                    f'{resultado.linhas_com_erro} linha(s) com erro'
                ),
            )
        return self.render_to_response(self.get_context_data(form=ImportacaoForm(), resultado=resultado))


@perfil_requerido(*PERFIS_IMPORTACAO)
def modelo_importacao(request):
    resposta = HttpResponse(csv_modelo(), content_type='text/csv; charset=utf-8')
    resposta['Content-Disposition'] = 'attachment; filename="modelo-importacao-hvu.csv"'
    return resposta
