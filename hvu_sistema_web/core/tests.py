import datetime
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.http import HttpResponse
from django.template import Context, Template
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.views import View

from contas.models import Perfil

from .menu import itens_para
from .permissoes import PerfilRequeridoMixin, perfil_requerido

Usuario = get_user_model()


def criar_usuario(perfil, **extra):
    return Usuario.objects.create_user(f'{perfil.lower()}@hvu.uema.br', 'Senha-Segura-123', perfil=perfil, **extra)


@perfil_requerido(Perfil.RECEPCAO, Perfil.VETERINARIO)
def view_funcao(request):
    return HttpResponse('ok')


class ViewClasse(PerfilRequeridoMixin, View):
    perfis_permitidos = (Perfil.VETERINARIO,)

    def get(self, request):
        return HttpResponse('ok')


class ViewSemPerfis(PerfilRequeridoMixin, View):
    def get(self, request):
        return HttpResponse('ok')


class PermissoesTests(TestCase):
    def setUp(self):
        self.fabrica = RequestFactory()

    def requisicao(self, usuario=None):
        from django.contrib.auth.models import AnonymousUser

        requisicao = self.fabrica.get('/teste/')
        requisicao.user = usuario or AnonymousUser()
        return requisicao

    def test_decorator_permite_perfil_autorizado(self):
        resposta = view_funcao(self.requisicao(criar_usuario(Perfil.RECEPCAO)))
        self.assertEqual(resposta.status_code, 200)

    def test_decorator_nega_perfil_nao_autorizado(self):
        with self.assertRaises(PermissionDenied):
            view_funcao(self.requisicao(criar_usuario(Perfil.TUTOR)))

    def test_decorator_redireciona_anonimo_para_login(self):
        resposta = view_funcao(self.requisicao())
        self.assertEqual(resposta.status_code, 302)
        self.assertIn(reverse('contas:login'), resposta.url)

    def test_decorator_exige_perfis(self):
        with self.assertRaises(ValueError):
            perfil_requerido()

    def test_mixin_permite_e_nega(self):
        view = ViewClasse.as_view()
        self.assertEqual(view(self.requisicao(criar_usuario(Perfil.VETERINARIO))).status_code, 200)
        with self.assertRaises(PermissionDenied):
            view(self.requisicao(criar_usuario(Perfil.ESTUDANTE)))

    def test_mixin_redireciona_anonimo(self):
        resposta = ViewClasse.as_view()(self.requisicao())
        self.assertEqual(resposta.status_code, 302)

    def test_mixin_sem_perfis_e_erro_de_configuracao(self):
        with self.assertRaises(ImproperlyConfigured):
            ViewSemPerfis.as_view()(self.requisicao(criar_usuario(Perfil.DIRECAO)))

    def test_superusuario_nao_ignora_perfil(self):
        admin = Usuario.objects.create_superuser('root@hvu.uema.br', 'Senha-Segura-123', first_name='Root')
        with self.assertRaises(PermissionDenied):
            ViewClasse.as_view()(self.requisicao(admin))


class MenuTests(TestCase):
    def rotulos(self, usuario):
        return [item['rotulo'] for item in itens_para(usuario)]

    def test_administrador_staff_ve_administracao(self):
        admin = criar_usuario(Perfil.ADMINISTRADOR, is_staff=True)
        self.assertEqual(
            self.rotulos(admin), ['Início', 'Importar cadastros', 'Usuários', 'Auditoria', 'Administração']
        )

    def test_administrador_sem_staff_nao_ve_administracao(self):
        self.assertNotIn('Administração', self.rotulos(criar_usuario(Perfil.ADMINISTRADOR)))

    def test_outros_perfis_nao_veem_administracao(self):
        esperados = {
            Perfil.RECEPCAO: [
                'Início',
                'Recepção',
                'Agenda',
                'Fila',
                'Vacinas',
                'Escala',
                'Tutores',
                'Animais',
                'Solicitações LGPD',
            ],
            Perfil.VETERINARIO: [
                'Início',
                'Agenda',
                'Triagem',
                'Fila',
                'Consultório',
                'Exames',
                'Internação',
                'Vacinas',
                'Histórico clínico',
                'Escala',
                'Tutores',
                'Animais',
                'Dados para pesquisa',
            ],
            Perfil.TUTOR: ['Início', 'Meus animais', 'Meus dados'],
        }
        for perfil, rotulos in esperados.items():
            with self.subTest(perfil=perfil):
                self.assertEqual(self.rotulos(criar_usuario(perfil)), rotulos)

    def test_item_ativo_conforme_caminho(self):
        usuario = criar_usuario(Perfil.RECEPCAO)
        self.assertTrue(itens_para(usuario, '/')[0]['ativo'])
        self.assertFalse(itens_para(usuario, '/outra/')[0]['ativo'])


class InicioTests(TestCase):
    def test_exige_login(self):
        resposta = self.client.get(reverse('core:inicio'))
        self.assertRedirects(resposta, f'{reverse("contas:login")}?next=/')

    def test_exibe_perfil_e_menu(self):
        usuario = criar_usuario(Perfil.RECEPCAO, first_name='Bia')
        self.client.force_login(usuario)
        resposta = self.client.get(reverse('core:inicio'))
        self.assertContains(resposta, 'Olá, Bia')
        self.assertContains(resposta, 'Recepção')
        self.assertContains(resposta, 'aria-current="page"')
        self.assertContains(resposta, 'Cadastro de tutores, com consentimento LGPD.')
        self.assertNotContains(resposta, 'Administração')

    def test_perfil_sem_modulos_ve_aviso(self):
        self.client.force_login(criar_usuario(Perfil.TUTOR))
        with mock.patch('core.menu.ITENS_MENU', ()):
            self.assertContains(self.client.get(reverse('core:inicio')), 'Nenhum módulo disponível')

    def test_administrador_ve_atalho_de_administracao(self):
        self.client.force_login(criar_usuario(Perfil.ADMINISTRADOR, is_staff=True))
        resposta = self.client.get(reverse('core:inicio'))
        self.assertContains(resposta, 'Usuários, perfis e configurações do sistema.')

    def test_template_403(self):
        from django.views.defaults import permission_denied

        requisicao = RequestFactory().get('/')
        requisicao.user = criar_usuario(Perfil.TUTOR)
        resposta = permission_denied(requisicao, PermissionDenied())
        self.assertEqual(resposta.status_code, 403)
        self.assertIn('Acesso negado', resposta.content.decode())

    def test_template_404(self):
        self.client.force_login(criar_usuario(Perfil.TECNICO))
        resposta = self.client.get('/nao-existe/')
        self.assertEqual(resposta.status_code, 404)
        self.assertContains(resposta, 'Página não encontrada', status_code=404)


class FormatoDataTests(TestCase):
    """RNF16 – datas no formato dd/mm/aaaa."""

    def test_filtro_date_usa_dd_mm_aaaa(self):
        texto = Template('{{ data|date }} {{ momento|date:"SHORT_DATETIME_FORMAT" }}').render(
            Context({'data': datetime.date(2026, 3, 9), 'momento': datetime.datetime(2026, 3, 9, 14, 5)})
        )
        self.assertEqual(texto, '09/03/2026 09/03/2026 14:05')


@override_settings(DEBUG=True)
class SeedTests(TestCase):
    def test_popula_todos_os_modulos_sem_duplicar(self):
        from io import StringIO

        from django.core.management import call_command

        from cadastros.models import Animal, Tutor
        from cadastros.validadores import cpf_valido
        from clinico.models import Consulta, Exame
        from escalas.models import Escala
        from internacao.models import Internacao
        from pesquisa.models import SolicitacaoExportacao
        from portal.models import NotificacaoTutor, SolicitacaoDados
        from recepcao.models import STATUS_EM_ABERTO, Agendamento, Atendimento
        from vacinacao.models import Vacinacao

        with self.captureOnCommitCallbacks(execute=True):
            call_command('seed', senha='Senha-Seed-123', animais=20, dias=10, stdout=StringIO())

        self.assertTrue(self.client.login(username='veterinario@demo.hvu', password='Senha-Seed-123'))
        self.assertEqual(
            set(get_user_model().objects.filter(email__endswith='@demo.hvu').values_list('perfil', flat=True)),
            set(Perfil.values),
        )
        self.assertEqual(Animal.objects.count(), 20)
        self.assertTrue(all(cpf_valido(cpf) for cpf in Tutor.objects.values_list('cpf', flat=True)))
        self.assertTrue(Tutor.objects.filter(usuario__email='tutor@demo.hvu').exists())
        for modelo in (Consulta, Exame, Agendamento, Vacinacao, Escala, SolicitacaoDados, SolicitacaoExportacao):
            self.assertTrue(modelo.objects.exists(), modelo.__name__)
        self.assertEqual(Atendimento.objects.filter(status='AGUARDANDO_TRIAGEM').count(), 2)
        self.assertTrue(Atendimento.objects.filter(status='NA_FILA').exists())
        self.assertGreaterEqual(Vacinacao.doses_a_vencer().count(), 3)
        abertos = list(Atendimento.objects.filter(status__in=STATUS_EM_ABERTO).values_list('animal', flat=True))
        self.assertEqual(len(abertos), len(set(abertos)))  # no máximo um atendimento aberto por animal
        leitos = list(Internacao.objects.filter(data_alta__isnull=True).values_list('leito', flat=True))
        self.assertEqual(len(leitos), len(set(leitos)))
        self.assertFalse(Escala.objects.filter(data__week_day__in=[1, 7]).exclude(turno='PLANTAO').exists())  # RN04
        self.assertFalse(NotificacaoTutor.objects.exists())  # a carga não dispara e-mails

        totais = Atendimento.objects.count(), Escala.objects.count(), Vacinacao.objects.count()
        saida = StringIO()
        call_command('seed', senha='Senha-Seed-123', animais=20, dias=10, stdout=saida)
        self.assertIn('Já havia', saida.getvalue())
        self.assertEqual((Atendimento.objects.count(), Escala.objects.count(), Vacinacao.objects.count()), totais)

    def test_bloqueado_em_producao(self):
        from django.core.management import CommandError, call_command

        with self.settings(DEBUG=False), self.assertRaises(CommandError):
            call_command('seed')
