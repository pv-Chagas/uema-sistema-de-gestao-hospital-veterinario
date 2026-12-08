from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Perfil, Profissional, TentativaLogin

Usuario = get_user_model()
SENHA = 'Senha-Segura-123'


class UsuarioManagerTests(TestCase):
    def test_cria_usuario_com_email_normalizado_e_senha_com_hash(self):
        usuario = Usuario.objects.create_user('Ana@HVU.UEMA.BR', SENHA, perfil=Perfil.RECEPCAO)
        self.assertEqual(usuario.email, 'Ana@hvu.uema.br')
        self.assertNotEqual(usuario.password, SENHA)
        self.assertTrue(usuario.password.startswith('pbkdf2_sha256$'))
        self.assertFalse(usuario.is_staff)

    def test_email_obrigatorio(self):
        with self.assertRaises(ValueError):
            Usuario.objects.create_user('', SENHA)

    def test_superusuario_recebe_perfil_administrador(self):
        admin = Usuario.objects.create_superuser('admin@hvu.uema.br', SENHA, first_name='Admin')
        self.assertEqual(admin.perfil, Perfil.ADMINISTRADOR)
        self.assertTrue(admin.is_staff and admin.is_superuser)


class LoginTests(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            'vet@hvu.uema.br', SENHA, first_name='Carla', perfil=Perfil.VETERINARIO
        )
        self.url = reverse('contas:login')

    def entrar(self, senha=SENHA, email='vet@hvu.uema.br', **extra):
        return self.client.post(self.url, {'username': email, 'password': senha, **extra})

    def test_pagina_de_login(self):
        resposta = self.client.get(self.url)
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, '<label for="id_username">E-mail</label>', html=True)

    def test_login_valido_redireciona_para_inicio(self):
        resposta = self.entrar()
        self.assertRedirects(resposta, reverse('core:inicio'))
        self.assertEqual(int(self.client.session['_auth_user_id']), self.usuario.pk)

    def test_login_respeita_next(self):
        resposta = self.entrar(next='/admin/')
        self.assertRedirects(resposta, '/admin/', fetch_redirect_response=False)

    def test_senha_errada_exibe_mensagem(self):
        resposta = self.entrar(senha='errada')
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'E-mail ou senha incorretos.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_usuario_inativo_nao_entra(self):
        self.usuario.is_active = False
        self.usuario.save()
        resposta = self.entrar()
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(resposta.status_code, 200)

    def test_usuario_logado_e_redirecionado(self):
        self.client.force_login(self.usuario)
        self.assertRedirects(self.client.get(self.url), reverse('core:inicio'))

    def test_logout_exige_post_e_encerra_sessao(self):
        self.client.force_login(self.usuario)
        self.assertEqual(self.client.get(reverse('contas:logout')).status_code, 405)
        resposta = self.client.post(reverse('contas:logout'))
        self.assertRedirects(resposta, self.url)
        self.assertNotIn('_auth_user_id', self.client.session)


@override_settings(LOGIN_MAX_TENTATIVAS=5, LOGIN_BLOQUEIO_MINUTOS=15)
class BloqueioLoginTests(TestCase):
    """RNF07 – bloqueio temporário após 5 tentativas inválidas."""

    def setUp(self):
        Usuario.objects.create_user('tec@hvu.uema.br', SENHA, perfil=Perfil.TECNICO)
        self.url = reverse('contas:login')

    def entrar(self, senha, email='tec@hvu.uema.br'):
        return self.client.post(self.url, {'username': email, 'password': senha})

    def errar(self, vezes, email='tec@hvu.uema.br'):
        for _ in range(vezes):
            self.entrar('errada', email)

    def test_quatro_falhas_ainda_permitem_entrar(self):
        self.errar(4)
        self.assertFalse(TentativaLogin.esta_bloqueado('tec@hvu.uema.br'))
        self.assertRedirects(self.entrar(SENHA), reverse('core:inicio'))

    def test_quinta_falha_bloqueia_e_informa(self):
        self.errar(4)
        resposta = self.entrar('errada')
        self.assertContains(resposta, 'Acesso bloqueado temporariamente após 5 tentativas')
        self.assertTrue(TentativaLogin.esta_bloqueado('tec@hvu.uema.br'))

    def test_bloqueado_nao_entra_nem_com_senha_correta(self):
        self.errar(5)
        resposta = self.entrar(SENHA)
        self.assertContains(resposta, 'Tente novamente em 15 minutos')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_bloqueio_ignora_maiusculas_no_email(self):
        self.errar(5, email='TEC@hvu.uema.br')
        self.assertTrue(TentativaLogin.esta_bloqueado('tec@hvu.uema.br'))

    def test_bloqueio_vale_para_o_admin(self):
        self.errar(5)
        self.assertFalse(self.client.login(username='tec@hvu.uema.br', password=SENHA))

    def test_bloqueio_expira_e_contagem_recomeca(self):
        self.errar(5)
        TentativaLogin.objects.update(bloqueado_ate=timezone.now() - timedelta(seconds=1))
        self.entrar('errada')
        tentativa = TentativaLogin.objects.get()
        self.assertEqual(tentativa.falhas, 1)
        self.assertFalse(tentativa.bloqueado)
        self.assertRedirects(self.entrar(SENHA), reverse('core:inicio'))

    def test_falhas_durante_bloqueio_nao_prolongam_prazo(self):
        self.errar(5)
        prazo = TentativaLogin.objects.get().bloqueado_ate
        self.errar(2)
        self.assertEqual(TentativaLogin.objects.get().bloqueado_ate, prazo)

    def test_login_valido_zera_contador(self):
        self.errar(3)
        self.entrar(SENHA)
        self.assertFalse(TentativaLogin.objects.exists())

    def test_registrar_falha_sem_email_e_ignorado(self):
        self.assertIsNone(TentativaLogin.registrar_falha(''))


class SessaoTests(TestCase):
    """RNF07 – sessão encerrada após 30 minutos de inatividade."""

    def test_sessao_expira_em_30_minutos_e_renova_a_cada_acesso(self):
        from django.conf import settings

        self.assertEqual(settings.SESSION_COOKIE_AGE, 30 * 60)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)


class GestaoUsuariosBase(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user(
            'admin@hvu.uema.br', SENHA, first_name='Ana', perfil=Perfil.ADMINISTRADOR
        )
        self.client.force_login(self.admin)

    def dados_veterinario(self, **extra):
        return {
            'first_name': 'Carlos',
            'last_name': 'Lima',
            'email': 'carlos@hvu.uema.br',
            'perfil': Perfil.VETERINARIO,
            'matricula': 'M-100',
            'cargo': 'Médico-veterinário',
            'crmv': 'CRMV-MA 1234',
            'password1': SENHA,
            'password2': SENHA,
            **extra,
        }


class AcessoGestaoUsuariosTests(GestaoUsuariosBase):
    def test_somente_administrador_acessa(self):
        for perfil in (Perfil.DIRECAO, Perfil.VETERINARIO, Perfil.TUTOR):
            with self.subTest(perfil=perfil):
                outro = Usuario.objects.create_user(f'{perfil.lower()}@x.br', SENHA, perfil=perfil)
                self.client.force_login(outro)
                self.assertEqual(self.client.get(reverse('contas:usuarios')).status_code, 403)
                self.assertEqual(self.client.get(reverse('contas:usuario_novo')).status_code, 403)

    def test_anonimo_vai_para_login(self):
        self.client.logout()
        resposta = self.client.get(reverse('contas:usuarios'))
        self.assertRedirects(resposta, f'{reverse("contas:login")}?next={reverse("contas:usuarios")}')


class ListaUsuariosTests(GestaoUsuariosBase):
    def setUp(self):
        super().setUp()
        self.vet = Usuario.objects.create_user('vet@hvu.uema.br', SENHA, first_name='Vera', perfil=Perfil.VETERINARIO)
        Profissional.objects.create(usuario=self.vet, matricula='MAT-77', cargo='Veterinária')
        self.inativo = Usuario.objects.create_user(
            'antigo@hvu.uema.br', SENHA, first_name='Otto', perfil=Perfil.TECNICO, is_active=False
        )

    def nomes(self, **params):
        resposta = self.client.get(reverse('contas:usuarios'), params)
        self.assertEqual(resposta.status_code, 200)
        return {u.first_name for u in resposta.context['usuarios']}

    def test_lista_todos(self):
        self.assertEqual(self.nomes(), {'Ana', 'Vera', 'Otto'})

    def test_busca_por_nome_email_e_matricula(self):
        self.assertEqual(self.nomes(q='vera'), {'Vera'})
        self.assertEqual(self.nomes(q='antigo@'), {'Otto'})
        self.assertEqual(self.nomes(q='mat-77'), {'Vera'})

    def test_filtra_por_perfil_e_situacao(self):
        self.assertEqual(self.nomes(perfil=Perfil.VETERINARIO), {'Vera'})
        self.assertEqual(self.nomes(situacao='inativos'), {'Otto'})
        self.assertEqual(self.nomes(situacao='ativos'), {'Ana', 'Vera'})


class CadastroUsuarioTests(GestaoUsuariosBase):
    def postar(self, **dados):
        return self.client.post(reverse('contas:usuario_novo'), dados)

    def test_cadastra_veterinario_com_dados_profissionais(self):
        resposta = self.postar(**self.dados_veterinario())
        usuario = Usuario.objects.get(email='carlos@hvu.uema.br')
        self.assertRedirects(resposta, reverse('contas:usuario_detalhe', args=[usuario.pk]))
        self.assertTrue(usuario.check_password(SENHA))
        self.assertEqual(usuario.profissional.crmv, 'CRMV-MA 1234')
        self.assertEqual(usuario.profissional.matricula, 'M-100')

    def test_veterinario_exige_crmv_matricula_e_cargo(self):
        resposta = self.postar(**self.dados_veterinario(crmv='', matricula='', cargo=''))
        form = resposta.context['form']
        self.assertEqual(set(form.errors), {'crmv', 'matricula', 'cargo'})
        self.assertFalse(Usuario.objects.filter(email='carlos@hvu.uema.br').exists())

    def test_tutor_nao_exige_nem_cria_profissional(self):
        self.postar(**self.dados_veterinario(perfil=Perfil.TUTOR, crmv='', cargo='', matricula='X-1'))
        usuario = Usuario.objects.get(email='carlos@hvu.uema.br')
        self.assertIsNone(usuario.dados_profissionais)

    def test_estudante_com_matricula_opcional(self):
        self.postar(**self.dados_veterinario(perfil=Perfil.ESTUDANTE, crmv='', cargo='Estudante', matricula='E-9'))
        self.assertEqual(Usuario.objects.get(email='carlos@hvu.uema.br').profissional.matricula, 'E-9')

    def test_email_duplicado_ignorando_maiusculas(self):
        resposta = self.postar(**self.dados_veterinario(email='ADMIN@hvu.uema.br'))
        self.assertIn('email', resposta.context['form'].errors)

    def test_matricula_duplicada(self):
        Profissional.objects.create(usuario=self.admin, matricula='M-100', cargo='TI')
        resposta = self.postar(**self.dados_veterinario(matricula='m-100'))
        self.assertIn('matricula', resposta.context['form'].errors)

    def test_senhas_diferentes_ou_fracas(self):
        resposta = self.postar(**self.dados_veterinario(password2='outra-coisa-123'))
        self.assertIn('password2', resposta.context['form'].errors)
        resposta = self.postar(**self.dados_veterinario(password1='123', password2='123'))
        self.assertIn('password2', resposta.context['form'].errors)


class EdicaoUsuarioTests(GestaoUsuariosBase):
    def setUp(self):
        super().setUp()
        self.vet = Usuario.objects.create_user('vet@hvu.uema.br', SENHA, first_name='Vera', perfil=Perfil.VETERINARIO)
        Profissional.objects.create(usuario=self.vet, matricula='MAT-1', cargo='Vet', crmv='CRMV 1')

    def test_edita_dados_e_profissional(self):
        url = reverse('contas:usuario_editar', args=[self.vet.pk])
        resposta = self.client.get(url)
        self.assertEqual(resposta.context['form'].initial['matricula'], 'MAT-1')
        dados = self.dados_veterinario(email='vet@hvu.uema.br', first_name='Vera', matricula='MAT-2', cargo='Chefe')
        resposta = self.client.post(url, dados)
        self.assertRedirects(resposta, reverse('contas:usuario_detalhe', args=[self.vet.pk]))
        self.vet.refresh_from_db()
        self.assertEqual((self.vet.profissional.matricula, self.vet.profissional.cargo), ('MAT-2', 'Chefe'))

    def test_administrador_nao_altera_o_proprio_perfil(self):
        url = reverse('contas:usuario_editar', args=[self.admin.pk])
        self.client.post(url, {'first_name': 'Ana', 'email': 'admin@hvu.uema.br', 'perfil': Perfil.TUTOR})
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.perfil, Perfil.ADMINISTRADOR)
        self.assertEqual(self.client.get(reverse('contas:usuarios')).status_code, 200)

    def test_detalhe_exibe_dados(self):
        resposta = self.client.get(reverse('contas:usuario_detalhe', args=[self.vet.pk]))
        self.assertContains(resposta, 'CRMV 1')
        self.assertContains(resposta, 'Desativar')


class SituacaoESenhaTests(GestaoUsuariosBase):
    def setUp(self):
        super().setUp()
        self.tec = Usuario.objects.create_user('tec@hvu.uema.br', SENHA, first_name='Teo', perfil=Perfil.TECNICO)

    def test_desativa_e_reativa(self):
        url = reverse('contas:usuario_situacao', args=[self.tec.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.tec.refresh_from_db()
        self.assertFalse(self.tec.is_active)
        self.client.post(url)
        self.tec.refresh_from_db()
        self.assertTrue(self.tec.is_active)

    def test_usuario_desativado_perde_a_sessao(self):
        outro = self.client_class()
        outro.force_login(self.tec)
        self.client.post(reverse('contas:usuario_situacao', args=[self.tec.pk]))
        self.assertEqual(outro.get(reverse('core:inicio')).status_code, 302)

    def test_nao_desativa_a_si_mesmo(self):
        resposta = self.client.post(reverse('contas:usuario_situacao', args=[self.admin.pk]), follow=True)
        self.assertContains(resposta, 'Você não pode desativar o seu próprio usuário.')
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_redefine_senha(self):
        url = reverse('contas:usuario_senha', args=[self.tec.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        nova = 'Outra-Senha-456'
        resposta = self.client.post(url, {'new_password1': nova, 'new_password2': nova})
        self.assertRedirects(resposta, reverse('contas:usuario_detalhe', args=[self.tec.pk]))
        self.tec.refresh_from_db()
        self.assertTrue(self.tec.check_password(nova))

    def test_usuario_altera_a_propria_senha(self):
        self.client.force_login(self.tec)
        nova = 'Outra-Senha-456'
        resposta = self.client.post(
            reverse('contas:minha_senha'),
            {'old_password': SENHA, 'new_password1': nova, 'new_password2': nova},
        )
        self.assertRedirects(resposta, reverse('core:inicio'))
        self.tec.refresh_from_db()
        self.assertTrue(self.tec.check_password(nova))


class DataCadastroPadraoBancoTests(TestCase):
    """INSERT direto no banco, sem informar date_joined, grava o momento atual em UTC."""

    def test_insert_sql_preenche_date_joined_com_agora(self):
        from django.db import connection

        antes = timezone.now() - timedelta(seconds=5)
        with connection.cursor() as cursor:
            cursor.execute(
                'INSERT INTO contas_usuario (password, is_superuser, first_name, last_name, is_staff, '
                "is_active, email, perfil) VALUES ('!', 0, 'Sql', '', 0, 1, 'sql@hvu.uema.br', 'RECEPCAO')"
            )
        usuario = Usuario.objects.get(email='sql@hvu.uema.br')
        self.assertGreaterEqual(usuario.date_joined, antes)
        self.assertLessEqual(usuario.date_joined, timezone.now() + timedelta(seconds=5))
