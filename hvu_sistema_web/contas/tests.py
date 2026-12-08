from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Perfil, TentativaLogin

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
