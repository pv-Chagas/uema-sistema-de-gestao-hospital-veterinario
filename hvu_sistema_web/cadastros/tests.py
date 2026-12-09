from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from contas.models import Perfil

from .models import Animal, Tutor
from .validators import validar_cpf

Usuario = get_user_model()
SENHA = 'Senha-Segura-123'
CPF_VALIDO = '529.982.247-25'
OUTRO_CPF = '111.444.777-35'


def criar_tutor(**dados):
    padrao = {'nome': 'Maria', 'cpf': CPF_VALIDO, 'telefone': '98999990000', 'endereco': 'Rua A, 1'}
    padrao.update(dados)
    return Tutor.objects.create(**padrao)


class CpfTests(TestCase):
    def test_cpf_valido_passa(self):
        validar_cpf(CPF_VALIDO)

    def test_cpf_com_digito_errado_e_recusado(self):
        with self.assertRaises(ValidationError):
            validar_cpf('529.982.247-26')

    def test_cpf_com_numeros_repetidos_e_recusado(self):
        with self.assertRaises(ValidationError):
            validar_cpf('111.111.111-11')

    def test_cpf_e_salvo_so_com_numeros(self):
        tutor = criar_tutor()
        self.assertEqual(tutor.cpf, '52998224725')

    def test_cpf_duplicado_e_recusado_mesmo_com_mascara_diferente(self):
        # RF03
        criar_tutor(cpf='529.982.247-25')
        with self.assertRaises(IntegrityError):
            criar_tutor(nome='João', cpf='52998224725')


class ConsentimentoTests(TestCase):
    def test_data_do_consentimento_e_registrada(self):
        # RF05
        tutor = criar_tutor(consentimento_lgpd=True)
        self.assertIsNotNone(tutor.data_consentimento)

    def test_sem_consentimento_nao_ha_data(self):
        tutor = criar_tutor()
        self.assertIsNone(tutor.data_consentimento)


class AnimalTests(TestCase):
    def test_animal_fica_vinculado_ao_tutor(self):
        # RF04
        tutor = criar_tutor()
        Animal.objects.create(tutor=tutor, nome='Rex', especie='Cão', sexo='M')
        self.assertEqual(tutor.animais.count(), 1)


class AuditoriaTests(TestCase):
    def test_criacao_de_tutor_e_auditada_sem_expor_cpf(self):
        # RF24 e RNF09
        tutor = criar_tutor()
        registro = RegistroAuditoria.objects.get(entidade='cadastros.Tutor', acao=Acao.CRIACAO)
        self.assertEqual(registro.objeto_id, str(tutor.pk))
        self.assertNotIn('52998224725', str(registro.detalhes))
        self.assertNotIn('529.982.247-25', registro.descricao)

    def test_alteracao_de_animal_e_auditada(self):
        # RF24
        animal = Animal.objects.create(tutor=criar_tutor(), nome='Rex', especie='Cão', sexo='M')
        animal.peso = '12.50'
        animal.save()
        registro = RegistroAuditoria.objects.get(entidade='cadastros.Animal', acao=Acao.ALTERACAO)
        self.assertIn('peso', registro.detalhes['alteracoes'])


def criar_usuario(perfil):
    return Usuario.objects.create_user(f'{perfil.lower()}@hvu.uema.br', SENHA, perfil=perfil)


def dados_tutor(**extra):
    return {
        'nome': 'Joana Souza',
        'cpf': OUTRO_CPF,
        'telefone': '98988887777',
        'email': 'joana@exemplo.com',
        'endereco': 'Rua B, 2',
        'consentimento_lgpd': 'on',
        **extra,
    }


class TelasCadastrosBase(TestCase):
    def setUp(self):
        self.tutor = criar_tutor()
        self.animal = Animal.objects.create(tutor=self.tutor, nome='Rex', especie='Cão', sexo='M')
        self.client.force_login(criar_usuario(Perfil.RECEPCAO))


class BuscaTutoresTests(TelasCadastrosBase):
    def setUp(self):
        super().setUp()
        criar_tutor(nome='Pedro Alves', cpf=OUTRO_CPF)

    def nomes(self, **params):
        resposta = self.client.get(reverse('cadastros:tutores'), params)
        self.assertEqual(resposta.status_code, 200)
        return {t.nome for t in resposta.context['tutores']}

    def test_lista_todos_com_cpf_formatado(self):
        resposta = self.client.get(reverse('cadastros:tutores'))
        self.assertEqual(self.nomes(), {'Maria', 'Pedro Alves'})
        self.assertContains(resposta, '529.982.247-25')

    def test_busca_por_nome(self):
        self.assertEqual(self.nomes(q='pedro'), {'Pedro Alves'})

    def test_busca_por_cpf_com_e_sem_mascara(self):
        self.assertEqual(self.nomes(q='529.982.247-25'), {'Maria'})
        self.assertEqual(self.nomes(q='52998224725'), {'Maria'})
        self.assertEqual(self.nomes(q='111.444'), {'Pedro Alves'})


class PermissoesCadastrosTests(TelasCadastrosBase):
    def urls_consulta(self):
        return [reverse('cadastros:tutores'), reverse('cadastros:tutor_detalhe', args=[self.tutor.pk])]

    def urls_edicao(self):
        return [
            reverse('cadastros:tutor_novo'),
            reverse('cadastros:tutor_editar', args=[self.tutor.pk]),
            reverse('cadastros:animal_novo', args=[self.tutor.pk]),
            reverse('cadastros:animal_editar', args=[self.tutor.pk, self.animal.pk]),
        ]

    def test_recepcao_e_administrador_acessam_tudo(self):
        for perfil in (Perfil.RECEPCAO, Perfil.ADMINISTRADOR):
            self.client.force_login(Usuario.objects.filter(perfil=perfil).first() or criar_usuario(perfil))
            for url in self.urls_consulta() + self.urls_edicao():
                with self.subTest(perfil=perfil, url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)

    def test_veterinario_so_visualiza(self):
        self.client.force_login(criar_usuario(Perfil.VETERINARIO))
        for url in self.urls_consulta():
            with self.subTest(url=url):
                resposta = self.client.get(url)
                self.assertEqual(resposta.status_code, 200)
                self.assertNotContains(resposta, 'Novo animal')
        for url in self.urls_edicao():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(reverse('cadastros:tutor_novo'), dados_tutor()).status_code, 403)
        self.assertFalse(Tutor.objects.filter(nome='Joana Souza').exists())

    def test_tutor_e_estudante_sao_bloqueados(self):
        for perfil in (Perfil.TUTOR, Perfil.ESTUDANTE):
            self.client.force_login(criar_usuario(perfil))
            for url in self.urls_consulta() + self.urls_edicao():
                with self.subTest(perfil=perfil, url=url):
                    self.assertEqual(self.client.get(url).status_code, 403)

    def test_anonimo_vai_para_login(self):
        self.client.logout()
        for url in self.urls_consulta() + self.urls_edicao():
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f'{reverse("contas:login")}?next={url}')

    def test_menu_exibe_item_conforme_perfil(self):
        url = reverse('cadastros:tutores')
        self.assertContains(self.client.get(reverse('core:inicio')), f'href="{url}"')
        self.client.force_login(criar_usuario(Perfil.TUTOR))
        self.assertNotContains(self.client.get(reverse('core:inicio')), f'href="{url}"')


class CadastroTutorTests(TelasCadastrosBase):
    def test_cadastra_tutor_com_consentimento(self):
        resposta = self.client.post(reverse('cadastros:tutor_novo'), dados_tutor())
        tutor = Tutor.objects.get(nome='Joana Souza')
        self.assertRedirects(resposta, reverse('cadastros:tutor_detalhe', args=[tutor.pk]))
        self.assertEqual(tutor.cpf, '11144477735')
        self.assertIsNotNone(tutor.data_consentimento)

    def test_cpf_duplicado_e_recusado_pelo_formulario(self):
        resposta = self.client.post(reverse('cadastros:tutor_novo'), dados_tutor(cpf='52998224725'))
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('Já existe um tutor cadastrado com este CPF.', resposta.context['form'].errors['cpf'])
        self.assertEqual(Tutor.objects.count(), 1)

    def test_cpf_invalido_e_recusado(self):
        resposta = self.client.post(reverse('cadastros:tutor_novo'), dados_tutor(cpf='123.456.789-00'))
        self.assertIn('cpf', resposta.context['form'].errors)

    def test_edita_tutor_sem_alterar_data_do_consentimento(self):
        self.tutor.consentimento_lgpd = True
        self.tutor.save()
        data = self.tutor.data_consentimento
        url = reverse('cadastros:tutor_editar', args=[self.tutor.pk])
        self.assertNotIn('data_consentimento', self.client.get(url).context['form'].fields)
        dados = dados_tutor(nome='Maria Lima', cpf=CPF_VALIDO, data_consentimento='2000-01-01 00:00')
        self.assertRedirects(self.client.post(url, dados), reverse('cadastros:tutor_detalhe', args=[self.tutor.pk]))
        self.tutor.refresh_from_db()
        self.assertEqual((self.tutor.nome, self.tutor.data_consentimento), ('Maria Lima', data))


class CadastroAnimalTests(TelasCadastrosBase):
    def dados_animal(self, **extra):
        return {'nome': 'Mia', 'especie': 'Gato', 'raca': '', 'sexo': 'F', 'data_nascimento': '2024-03-09', 'peso': '4.20', **extra}

    def test_cadastra_animal_vinculado_ao_tutor(self):
        outro = criar_tutor(nome='Pedro', cpf=OUTRO_CPF)
        resposta = self.client.post(reverse('cadastros:animal_novo', args=[self.tutor.pk]), self.dados_animal(tutor=outro.pk))
        self.assertRedirects(resposta, reverse('cadastros:tutor_detalhe', args=[self.tutor.pk]))
        animal = Animal.objects.get(nome='Mia')
        self.assertEqual(animal.tutor, self.tutor)
        self.assertContains(self.client.get(resposta.url), 'Mia')

    def test_edita_animal(self):
        url = reverse('cadastros:animal_editar', args=[self.tutor.pk, self.animal.pk])
        self.client.post(url, self.dados_animal(nome='Rex', especie='Cão', sexo='M', castrado='on'))
        self.animal.refresh_from_db()
        self.assertTrue(self.animal.castrado)

    def test_animal_de_outro_tutor_nao_e_encontrado(self):
        outro = criar_tutor(nome='Pedro', cpf=OUTRO_CPF)
        url = reverse('cadastros:animal_editar', args=[outro.pk, self.animal.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_tutor_inexistente_retorna_404(self):
        self.assertEqual(self.client.get(reverse('cadastros:animal_novo', args=[999])).status_code, 404)


class AcessoAuditadoTests(TelasCadastrosBase):
    def acessos(self, entidade):
        return RegistroAuditoria.objects.filter(acao=Acao.ACESSO, entidade=entidade)

    def test_detalhe_e_edicao_do_tutor_registram_acesso(self):
        self.client.get(reverse('cadastros:tutor_detalhe', args=[self.tutor.pk]))
        self.client.get(reverse('cadastros:tutor_editar', args=[self.tutor.pk]))
        registros = self.acessos('cadastros.Tutor')
        self.assertEqual(registros.count(), 2)
        self.assertTrue(all(r.usuario_email == 'recepcao@hvu.uema.br' for r in registros))
        self.assertFalse(registros.filter(descricao__contains='52998224725').exists())

    def test_edicao_do_animal_registra_acesso(self):
        self.client.get(reverse('cadastros:animal_editar', args=[self.tutor.pk, self.animal.pk]))
        self.assertEqual(self.acessos('cadastros.Animal').get().objeto_id, str(self.animal.pk))

    def test_lista_nao_registra_acesso(self):
        self.client.get(reverse('cadastros:tutores'))
        self.assertFalse(RegistroAuditoria.objects.filter(acao=Acao.ACESSO).exists())
