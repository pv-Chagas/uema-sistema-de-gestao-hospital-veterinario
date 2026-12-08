from django.contrib.admin.sites import site
from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from django.test import RequestFactory, TestCase
from django.urls import reverse

from contas.models import Perfil, Profissional

from .models import Acao, RegistroAuditoria, RegistroImutavelError
from .registro import MASCARA
from .servicos import registrar

Usuario = get_user_model()
SENHA = 'Senha-Segura-123'


class ImutabilidadeTests(TestCase):
    """RNF10 – registros não podem ser alterados nem excluídos."""

    def setUp(self):
        self.registro = registrar(Acao.ACESSO, descricao='teste')

    def test_nao_altera(self):
        self.registro.descricao = 'mudou'
        with self.assertRaises(RegistroImutavelError):
            self.registro.save()
        with self.assertRaises(RegistroImutavelError):
            RegistroAuditoria.objects.update(descricao='mudou')
        with self.assertRaises(RegistroImutavelError):
            RegistroAuditoria.objects.bulk_update([self.registro], ['descricao'])

    def test_nao_exclui(self):
        with self.assertRaises(RegistroImutavelError):
            self.registro.delete()
        with self.assertRaises(RegistroImutavelError):
            RegistroAuditoria.objects.all().delete()
        self.assertEqual(RegistroAuditoria.objects.count(), 1)

    def test_admin_somente_leitura(self):
        admin = site._registry[RegistroAuditoria]
        requisicao = RequestFactory().get('/')
        requisicao.user = Usuario.objects.create_superuser('root@x.br', SENHA, first_name='Root')
        self.assertFalse(admin.has_add_permission(requisicao))
        self.assertFalse(admin.has_change_permission(requisicao, self.registro))
        self.assertFalse(admin.has_delete_permission(requisicao, self.registro))

    def test_usuario_com_historico_nao_pode_ser_apagado(self):
        usuario = Usuario.objects.create_user('a@x.br', SENHA, perfil=Perfil.TECNICO)
        registrar(Acao.ACESSO, usuario=usuario)
        with self.assertRaises(ProtectedError):
            usuario.delete()

    def test_registro_fora_de_requisicao_fica_sem_usuario(self):
        self.assertIsNone(self.registro.usuario)
        self.assertIsNone(self.registro.ip)
        self.assertIn('sistema', str(self.registro))


class LoginAuditadoTests(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user('vet@x.br', SENHA, perfil=Perfil.VETERINARIO)

    def ultimo(self, acao):
        return RegistroAuditoria.objects.filter(acao=acao).first()

    def test_login_logout_e_falha(self):
        url = reverse('contas:login')
        self.client.post(url, {'username': 'vet@x.br', 'password': 'errada'}, REMOTE_ADDR='10.0.0.5')
        falha = self.ultimo(Acao.LOGIN_FALHOU)
        self.assertEqual((falha.detalhes['email'], falha.ip), ('vet@x.br', '10.0.0.5'))
        self.assertIsNone(falha.usuario)

        self.client.post(url, {'username': 'vet@x.br', 'password': SENHA}, REMOTE_ADDR='10.0.0.5')
        login = self.ultimo(Acao.LOGIN)
        self.assertEqual((login.usuario, login.usuario_email, login.ip), (self.usuario, 'vet@x.br', '10.0.0.5'))

        self.client.post(reverse('contas:logout'))
        self.assertEqual(self.ultimo(Acao.LOGOUT).usuario, self.usuario)

    def test_login_nao_registra_alteracao_de_last_login(self):
        self.client.post(reverse('contas:login'), {'username': 'vet@x.br', 'password': SENHA})
        self.assertFalse(RegistroAuditoria.objects.filter(acao=Acao.ALTERACAO).exists())


class AlteracoesAuditadasTests(TestCase):
    """RF24 – alterações em dados pessoais registram usuário, ação, data e hora."""

    def setUp(self):
        self.admin = Usuario.objects.create_user('admin@x.br', SENHA, first_name='Ana', perfil=Perfil.ADMINISTRADOR)
        self.client.force_login(self.admin)

    def test_criacao_pela_tela_registra_autor_e_mascara_senha(self):
        self.client.post(
            reverse('contas:usuario_novo'),
            {
                'first_name': 'Rui',
                'email': 'rui@x.br',
                'perfil': Perfil.RECEPCAO,
                'matricula': 'R-1',
                'cargo': 'Recepcionista',
                'password1': SENHA,
                'password2': SENHA,
            },
            REMOTE_ADDR='192.168.0.9',
        )
        novo = Usuario.objects.get(email='rui@x.br')
        criacao = RegistroAuditoria.objects.get(acao=Acao.CRIACAO, entidade='contas.Usuario', objeto_id=str(novo.pk))
        self.assertEqual((criacao.usuario, criacao.ip), (self.admin, '192.168.0.9'))
        self.assertEqual(criacao.detalhes['campos']['password'], MASCARA)
        self.assertEqual(criacao.detalhes['campos']['email'], 'rui@x.br')
        self.assertTrue(RegistroAuditoria.objects.filter(acao=Acao.CRIACAO, entidade='contas.Profissional').exists())

    def test_alteracao_registra_somente_o_que_mudou(self):
        alvo = Usuario.objects.create_user('alvo@x.br', SENHA, first_name='Alvo', perfil=Perfil.TECNICO)
        alvo.first_name = 'Novo'
        alvo.save()
        alteracao = RegistroAuditoria.objects.filter(acao=Acao.ALTERACAO).get()
        self.assertEqual(alteracao.detalhes['alteracoes'], {'first_name': {'antes': 'Alvo', 'depois': 'Novo'}})

    def test_salvar_sem_mudancas_nao_registra(self):
        alvo = Usuario.objects.create_user('alvo@x.br', SENHA, perfil=Perfil.TECNICO)
        alvo.save()
        self.assertFalse(RegistroAuditoria.objects.filter(acao=Acao.ALTERACAO).exists())

    def test_troca_de_senha_e_mascarada(self):
        alvo = Usuario.objects.create_user('alvo@x.br', SENHA, perfil=Perfil.TECNICO)
        alvo.set_password('Outra-Senha-456')
        alvo.save()
        alteracao = RegistroAuditoria.objects.get(acao=Acao.ALTERACAO)
        self.assertEqual(alteracao.detalhes['alteracoes']['password'], {'antes': MASCARA, 'depois': MASCARA})

    def test_exclusao_registrada(self):
        alvo = Usuario.objects.create_user('alvo@x.br', SENHA, perfil=Perfil.TECNICO)
        profissional = Profissional.objects.create(usuario=alvo, matricula='T-1', cargo='Técnico')
        profissional.delete()
        exclusao = RegistroAuditoria.objects.get(acao=Acao.EXCLUSAO)
        self.assertEqual(exclusao.entidade, 'contas.Profissional')
        self.assertEqual(exclusao.detalhes['campos']['matricula'], 'T-1')

    def test_visualizar_usuario_registra_acesso(self):
        alvo = Usuario.objects.create_user('alvo@x.br', SENHA, perfil=Perfil.TECNICO)
        self.client.get(reverse('contas:usuario_detalhe', args=[alvo.pk]))
        acesso = RegistroAuditoria.objects.get(acao=Acao.ACESSO)
        self.assertEqual((acesso.usuario, acesso.objeto_id), (self.admin, str(alvo.pk)))


class TelaAuditoriaTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user('admin@x.br', SENHA, perfil=Perfil.ADMINISTRADOR)
        registrar(Acao.ACESSO, usuario=self.admin, entidade='contas.Usuario', descricao='viu')
        registrar(Acao.LOGIN, usuario=self.admin, descricao='entrou')
        self.url = reverse('auditoria:lista')

    def test_somente_administrador(self):
        for perfil in (Perfil.DIRECAO, Perfil.VETERINARIO):
            with self.subTest(perfil=perfil):
                self.client.force_login(Usuario.objects.create_user(f'{perfil}@x.br', SENHA, perfil=perfil))
                self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_lista_e_filtra(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(self.url)
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'entrou')
        resposta = self.client.get(self.url, {'acao': Acao.ACESSO, 'usuario': 'admin', 'entidade': 'usuario'})
        self.assertEqual([r.descricao for r in resposta.context['registros']], ['viu'])

    def test_filtro_por_periodo(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(self.url, {'inicio': '2000-01-01', 'fim': '2000-01-02'})
        self.assertEqual(len(resposta.context['registros']), 0)
        resposta = self.client.get(self.url, {'inicio': '2000-01-02', 'fim': '2000-01-01'})
        self.assertIn('fim', resposta.context['filtro'].errors)
