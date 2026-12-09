from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from auditoria.models import Acao, RegistroAuditoria
from contas.models import Perfil

from .models import Animal, Especie, Sexo, Tutor
from .validadores import cpf_valido, formatar_cpf, formatar_telefone, mascarar_cpf, validar_telefone

Usuario = get_user_model()
SENHA = 'Senha-Segura-123'
CPF_1 = '52998224725'
CPF_2 = '11144477735'


def criar_tutor(cpf=CPF_1, **extra):
    dados = {'nome': 'Maria Souza', 'telefone': '98988887777', 'endereco': 'Rua A, 10'}
    tutor = Tutor(cpf=cpf, **{**dados, **extra})
    tutor.registrar_consentimento()
    tutor.save()
    return tutor


def criar_usuario(perfil, email=None):
    return Usuario.objects.create_user(
        email or f'{perfil.lower()}@hvu.uema.br', SENHA, first_name='Teste', perfil=perfil
    )


class ValidadoresTests(SimpleTestCase):
    def test_cpf_valido(self):
        self.assertTrue(cpf_valido('529.982.247-25'))
        self.assertTrue(cpf_valido(CPF_2))

    def test_cpf_invalido(self):
        for cpf in ('529.982.247-24', '111.111.111-11', '123', '', None):
            with self.subTest(cpf=cpf):
                self.assertFalse(cpf_valido(cpf))

    def test_formatacao(self):
        self.assertEqual(formatar_cpf(CPF_1), '529.982.247-25')
        self.assertEqual(mascarar_cpf(CPF_1), '***.982.247-**')
        self.assertEqual(mascarar_cpf('1'), '***')
        self.assertEqual(formatar_cpf('123'), '123')
        self.assertEqual(formatar_telefone('98988887777'), '(98) 98888-7777')
        self.assertEqual(formatar_telefone('9832221111'), '(98) 3222-1111')
        self.assertEqual(formatar_telefone('123'), '123')

    def test_telefone(self):
        validar_telefone('(98) 98888-7777')
        with self.assertRaises(ValidationError):
            validar_telefone('8888-7777')


class ModelosTests(TestCase):
    def test_tutor_consentimento_registra_data_e_hora(self):
        tutor = criar_tutor()
        self.assertTrue(tutor.consentimento_lgpd)
        self.assertAlmostEqual(tutor.data_consentimento, timezone.now(), delta=timedelta(seconds=5))
        self.assertEqual(str(tutor), 'Maria Souza')

    def test_idade_por_extenso(self):
        tutor = criar_tutor()
        animal = Animal(tutor=tutor, nome='Rex', especie=Especie.CANINA, sexo=Sexo.MACHO)
        self.assertEqual(animal.idade, '')
        hoje = date(2026, 12, 8)
        with mock.patch('cadastros.models.timezone.localdate', return_value=hoje):
            casos = [
                (date(2023, 10, 8), '3 anos e 2 meses'),
                (date(2025, 12, 8), '1 ano'),
                (date(2026, 11, 8), '1 mês'),
                (date(2026, 12, 1), 'menos de 1 mês'),
                (date(2026, 11, 9), 'menos de 1 mês'),
            ]
            for nascimento, esperado in casos:
                with self.subTest(nascimento=nascimento):
                    animal.data_nascimento = nascimento
                    self.assertEqual(animal.idade, esperado)

    def test_nascimento_no_futuro_e_invalido(self):
        animal = Animal(
            tutor=criar_tutor(),
            nome='Rex',
            especie=Especie.CANINA,
            sexo=Sexo.MACHO,
            data_nascimento=timezone.localdate() + timedelta(days=1),
        )
        with self.assertRaises(ValidationError):
            animal.full_clean()
        animal.data_nascimento = date(1800, 1, 1)
        with self.assertRaises(ValidationError):
            animal.full_clean()

    def test_tutor_com_animal_nao_pode_ser_excluido(self):
        from django.db.models import ProtectedError

        tutor = criar_tutor()
        Animal.objects.create(tutor=tutor, nome='Rex', especie=Especie.CANINA, sexo=Sexo.MACHO)
        with self.assertRaises(ProtectedError):
            tutor.delete()


class PermissoesTests(TestCase):
    def setUp(self):
        self.tutor = criar_tutor()
        self.animal = Animal.objects.create(tutor=self.tutor, nome='Rex', especie=Especie.CANINA, sexo=Sexo.MACHO)

    def status(self, usuario, nome_url, *args):
        self.client.force_login(usuario)
        return self.client.get(reverse(nome_url, args=args)).status_code

    def test_recepcao_consulta_e_edita(self):
        recepcao = criar_usuario(Perfil.RECEPCAO)
        for url, args in [
            ('cadastros:tutores', ()),
            ('cadastros:tutor_novo', ()),
            ('cadastros:tutor_editar', (self.tutor.pk,)),
            ('cadastros:animal_novo', (self.tutor.pk,)),
            ('cadastros:animal_editar', (self.animal.pk,)),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.status(recepcao, url, *args), 200)

    def test_equipe_assistencial_so_consulta(self):
        for perfil in (Perfil.VETERINARIO, Perfil.TECNICO):
            usuario = criar_usuario(perfil)
            with self.subTest(perfil=perfil):
                self.assertEqual(self.status(usuario, 'cadastros:tutor_detalhe', self.tutor.pk), 200)
                self.assertEqual(self.status(usuario, 'cadastros:animal_detalhe', self.animal.pk), 200)
                self.assertEqual(self.status(usuario, 'cadastros:tutor_novo'), 403)
                self.assertEqual(self.status(usuario, 'cadastros:animal_editar', self.animal.pk), 403)

    def test_outros_perfis_sem_acesso(self):
        for perfil in (Perfil.TUTOR, Perfil.ESTUDANTE, Perfil.PROFESSOR, Perfil.DIRECAO, Perfil.ADMINISTRADOR):
            with self.subTest(perfil=perfil):
                self.assertEqual(self.status(criar_usuario(perfil), 'cadastros:tutores'), 403)

    def test_botoes_de_edicao_so_para_recepcao(self):
        self.client.force_login(criar_usuario(Perfil.VETERINARIO))
        resposta = self.client.get(reverse('cadastros:tutor_detalhe', args=[self.tutor.pk]))
        self.assertNotContains(resposta, reverse('cadastros:tutor_editar', args=[self.tutor.pk]))
        self.client.force_login(criar_usuario(Perfil.RECEPCAO))
        resposta = self.client.get(reverse('cadastros:tutor_detalhe', args=[self.tutor.pk]))
        self.assertContains(resposta, reverse('cadastros:tutor_editar', args=[self.tutor.pk]))

    def test_menu_exibe_cadastros(self):
        self.client.force_login(criar_usuario(Perfil.TECNICO))
        resposta = self.client.get(reverse('core:inicio'))
        self.assertContains(resposta, 'Tutores')
        self.assertContains(resposta, 'Animais')


class CadastroTutorTests(TestCase):
    def setUp(self):
        self.recepcao = criar_usuario(Perfil.RECEPCAO)
        self.client.force_login(self.recepcao)
        self.url = reverse('cadastros:tutor_novo')

    def dados(self, **extra):
        return {
            'nome': 'João Pereira',
            'cpf': '529.982.247-25',
            'telefone': '(98) 98888-7777',
            'email': 'joao@exemplo.com',
            'endereco': 'Rua das Flores, 100 – São Luís/MA',
            'consentimento': 'on',
            **extra,
        }

    def test_cadastra_tutor_normalizando_cpf_e_telefone(self):
        resposta = self.client.post(self.url, self.dados())
        tutor = Tutor.objects.get()
        self.assertRedirects(resposta, reverse('cadastros:animal_novo', args=[tutor.pk]))
        self.assertEqual((tutor.cpf, tutor.telefone), (CPF_1, '98988887777'))
        self.assertTrue(tutor.consentimento_lgpd)
        self.assertIsNotNone(tutor.data_consentimento)

    def test_cpf_duplicado_e_recusado(self):
        criar_tutor(cpf=CPF_1)
        resposta = self.client.post(self.url, self.dados(cpf=CPF_1))
        self.assertEqual(resposta.context['form'].errors['cpf'], ['Já existe um tutor cadastrado com este CPF.'])
        self.assertEqual(Tutor.objects.count(), 1)

    def test_cpf_e_telefone_invalidos(self):
        resposta = self.client.post(self.url, self.dados(cpf='529.982.247-24', telefone='12345'))
        self.assertEqual(set(resposta.context['form'].errors), {'cpf', 'telefone'})

    def test_consentimento_obrigatorio(self):
        dados = self.dados()
        del dados['consentimento']
        resposta = self.client.post(self.url, dados)
        self.assertIn('consentimento', resposta.context['form'].errors)
        self.assertFalse(Tutor.objects.exists())

    def test_edicao_mantem_consentimento_original(self):
        tutor = criar_tutor()
        data_original = tutor.data_consentimento
        url = reverse('cadastros:tutor_editar', args=[tutor.pk])
        resposta = self.client.get(url)
        self.assertNotIn('consentimento', resposta.context['form'].fields)
        self.assertEqual(resposta.context['form'].initial['cpf'], '529.982.247-25')
        dados = self.dados(nome='Maria S. Lima')
        del dados['consentimento']
        resposta = self.client.post(url, dados)
        self.assertRedirects(resposta, reverse('cadastros:tutor_detalhe', args=[tutor.pk]))
        tutor.refresh_from_db()
        self.assertEqual((tutor.nome, tutor.data_consentimento), ('Maria S. Lima', data_original))

    def test_edicao_permite_manter_o_proprio_cpf(self):
        tutor = criar_tutor()
        dados = self.dados()
        del dados['consentimento']
        self.client.post(reverse('cadastros:tutor_editar', args=[tutor.pk]), dados)
        tutor.refresh_from_db()
        self.assertEqual(tutor.nome, 'João Pereira')

    def test_vincula_usuario_tutor_ao_portal(self):
        portal = criar_usuario(Perfil.TUTOR, 'portal@exemplo.com')
        outro_perfil = criar_usuario(Perfil.TECNICO, 'tec@exemplo.com')
        resposta = self.client.get(self.url)
        opcoes = list(resposta.context['form'].fields['usuario'].queryset)
        self.assertEqual(opcoes, [portal])
        self.assertNotIn(outro_perfil, opcoes)
        self.client.post(self.url, self.dados(usuario=portal.pk))
        self.assertEqual(Tutor.objects.get().usuario, portal)

    def test_usuario_ja_vinculado_nao_aparece_para_outro_tutor(self):
        portal = criar_usuario(Perfil.TUTOR, 'portal@exemplo.com')
        vinculado = criar_tutor(usuario=portal)
        self.assertEqual(list(self.client.get(self.url).context['form'].fields['usuario'].queryset), [])
        resposta = self.client.get(reverse('cadastros:tutor_editar', args=[vinculado.pk]))
        self.assertEqual(list(resposta.context['form'].fields['usuario'].queryset), [portal])


class CadastroAnimalTests(TestCase):
    def setUp(self):
        self.client.force_login(criar_usuario(Perfil.RECEPCAO))
        self.tutor = criar_tutor()
        self.url = reverse('cadastros:animal_novo', args=[self.tutor.pk])

    def dados(self, **extra):
        return {
            'nome': 'Thor',
            'especie': Especie.CANINA,
            'raca': 'Labrador',
            'sexo': Sexo.MACHO,
            'data_nascimento': '2022-05-10',
            'peso': '28,5',
            'castrado': 'on',
            **extra,
        }

    def test_cadastra_animal_vinculado_ao_tutor(self):
        resposta = self.client.post(self.url, self.dados())
        animal = Animal.objects.get()
        self.assertRedirects(resposta, reverse('cadastros:animal_detalhe', args=[animal.pk]))
        self.assertEqual(animal.tutor, self.tutor)
        self.assertEqual(animal.peso, Decimal('28.5'))
        self.assertEqual(animal.data_nascimento, date(2022, 5, 10))
        self.assertTrue(animal.castrado)

    def test_aceita_data_no_formato_brasileiro_e_campos_opcionais(self):
        self.client.post(self.url, self.dados(data_nascimento='10/05/2022', peso='', raca='', castrado=''))
        animal = Animal.objects.get()
        self.assertEqual(animal.data_nascimento, date(2022, 5, 10))
        self.assertIsNone(animal.peso)
        self.assertFalse(animal.castrado)

    def test_validacoes(self):
        futuro = (timezone.localdate() + timedelta(days=2)).isoformat()
        resposta = self.client.post(self.url, self.dados(nome='', peso='-1', data_nascimento=futuro))
        self.assertEqual(set(resposta.context['form'].errors), {'nome', 'peso', 'data_nascimento'})

    def test_tutor_inexistente(self):
        self.assertEqual(self.client.get(reverse('cadastros:animal_novo', args=[999])).status_code, 404)

    def test_edicao(self):
        animal = Animal.objects.create(tutor=self.tutor, nome='Thor', especie=Especie.CANINA, sexo=Sexo.MACHO)
        url = reverse('cadastros:animal_editar', args=[animal.pk])
        resposta = self.client.post(url, self.dados(peso='30', nome='Thor II'))
        self.assertRedirects(resposta, reverse('cadastros:animal_detalhe', args=[animal.pk]))
        animal.refresh_from_db()
        self.assertEqual((animal.nome, animal.peso, animal.tutor), ('Thor II', Decimal('30'), self.tutor))

    def test_detalhe_exibe_dados(self):
        animal = Animal.objects.create(
            tutor=self.tutor, nome='Mia', especie=Especie.FELINA, sexo=Sexo.FEMEA, peso=Decimal('4.250')
        )
        resposta = self.client.get(reverse('cadastros:animal_detalhe', args=[animal.pk]))
        self.assertContains(resposta, 'Felina')
        self.assertContains(resposta, '4,25 kg')
        self.assertContains(resposta, 'SRD')


class BuscaTests(TestCase):
    def setUp(self):
        self.client.force_login(criar_usuario(Perfil.VETERINARIO))
        self.maria = criar_tutor(CPF_1, nome='Maria Souza')
        self.jose = criar_tutor(CPF_2, nome='José Lima')
        Animal.objects.create(tutor=self.maria, nome='Rex', especie=Especie.CANINA, sexo=Sexo.MACHO)
        Animal.objects.create(tutor=self.jose, nome='Mia', especie=Especie.FELINA, sexo=Sexo.FEMEA)

    def tutores(self, q):
        resposta = self.client.get(reverse('cadastros:tutores'), {'q': q})
        return [t.nome for t in resposta.context['tutores']]

    def animais(self, **params):
        resposta = self.client.get(reverse('cadastros:animais'), params)
        return [a.nome for a in resposta.context['animais']]

    def test_busca_tutor_por_nome_e_cpf(self):
        self.assertEqual(self.tutores('maria'), ['Maria Souza'])
        self.assertEqual(self.tutores('111.444'), ['José Lima'])
        self.assertEqual(self.tutores(''), ['José Lima', 'Maria Souza'])

    def test_lista_mascara_cpf(self):
        resposta = self.client.get(reverse('cadastros:tutores'))
        self.assertContains(resposta, '***.982.247-**')
        self.assertNotContains(resposta, '529.982.247-25')

    def test_busca_animal_por_nome_tutor_e_especie(self):
        self.assertEqual(self.animais(q='rex'), ['Rex'])
        self.assertEqual(self.animais(q='josé'), ['Mia'])
        self.assertEqual(self.animais(q='52998'), ['Rex'])
        self.assertEqual(self.animais(especie=Especie.FELINA), ['Mia'])


class AuditoriaCadastrosTests(TestCase):
    """RF24 – acessos e alterações em dados pessoais ficam registrados."""

    def setUp(self):
        self.recepcao = criar_usuario(Perfil.RECEPCAO)
        self.client.force_login(self.recepcao)

    def test_criacao_alteracao_e_acesso(self):
        tutor = criar_tutor()
        self.client.get(reverse('cadastros:tutor_detalhe', args=[tutor.pk]))
        tutor.telefone = '98911112222'
        tutor.save()
        registros = RegistroAuditoria.objects.filter(entidade='cadastros.Tutor', objeto_id=str(tutor.pk))
        self.assertEqual(set(registros.values_list('acao', flat=True)), {Acao.CRIACAO, Acao.ACESSO, Acao.ALTERACAO})
        acesso = registros.get(acao=Acao.ACESSO)
        self.assertEqual(acesso.usuario, self.recepcao)
        alteracao = registros.get(acao=Acao.ALTERACAO)
        self.assertEqual(alteracao.detalhes['alteracoes']['telefone']['depois'], '98911112222')

    def test_acesso_ao_animal_registrado(self):
        animal = Animal.objects.create(tutor=criar_tutor(), nome='Rex', especie=Especie.CANINA, sexo=Sexo.MACHO)
        self.client.get(reverse('cadastros:animal_detalhe', args=[animal.pk]))
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                acao=Acao.ACESSO, entidade='cadastros.Animal', usuario=self.recepcao
            ).exists()
        )

    def test_cpf_nao_fica_gravado_no_log(self):
        # RNF09
        tutor = criar_tutor()
        tutor.cpf = CPF_2
        tutor.save()
        for registro in RegistroAuditoria.objects.filter(entidade='cadastros.Tutor'):
            texto = f'{registro.descricao} {registro.detalhes}'
            for cpf in (CPF_1, CPF_2, formatar_cpf(CPF_1), formatar_cpf(CPF_2)):
                self.assertNotIn(cpf, texto)

    def test_telas_de_edicao_registram_acesso(self):
        # A edição exibe o CPF completo, então conta como acesso (RF24).
        animal = Animal.objects.create(tutor=criar_tutor(), nome='Rex', especie=Especie.CANINA, sexo=Sexo.MACHO)
        self.client.get(reverse('cadastros:tutor_editar', args=[animal.tutor.pk]))
        self.client.get(reverse('cadastros:animal_editar', args=[animal.pk]))
        acessos = RegistroAuditoria.objects.filter(acao=Acao.ACESSO, usuario=self.recepcao)
        self.assertEqual(set(acessos.values_list('entidade', flat=True)), {'cadastros.Tutor', 'cadastros.Animal'})

    def test_lista_nao_registra_acesso(self):
        criar_tutor()
        self.client.get(reverse('cadastros:tutores'))
        self.client.get(reverse('cadastros:animais'))
        self.assertFalse(RegistroAuditoria.objects.filter(acao=Acao.ACESSO).exists())


class NormalizacaoTests(TestCase):
    def test_cpf_e_telefone_com_mascara_sao_salvos_so_com_digitos(self):
        tutor = Tutor.objects.create(
            nome='Ana', cpf=formatar_cpf(CPF_1), telefone='(98) 98888-7777', endereco='Rua C, 3'
        )
        tutor.refresh_from_db()
        self.assertEqual((tutor.cpf, tutor.telefone), (CPF_1, '98988887777'))


class PesoFormatadoTests(SimpleTestCase):
    def test_remove_zeros_a_direita(self):
        casos = [
            (Decimal('4.250'), '4,25 kg'),
            (Decimal('30.000'), '30 kg'),
            (Decimal('0.125'), '0,125 kg'),
            (None, ''),
        ]
        for peso, esperado in casos:
            with self.subTest(peso=peso):
                self.assertEqual(Animal(peso=peso).peso_formatado, esperado)


class ImportacaoTests(TestCase):
    """UC15 · RF25 – importação de tutores e animais via CSV com relatório de inconsistências."""

    CABECALHO = (
        'tutor_nome;tutor_cpf;tutor_telefone;tutor_email;tutor_endereco;consentimento_lgpd;'
        'animal_nome;especie;raca;sexo;data_nascimento;peso_kg;castrado'
    )

    def setUp(self):

        self.admin = get_user_model().objects.create_user(
            'admin@hvu.uema.br', 'Senha-Segura-123', perfil=Perfil.ADMINISTRADOR
        )
        self.client.force_login(self.admin)
        self.url = reverse('cadastros:importar')

    def enviar(self, linhas, botao='importar', cabecalho=None, codificacao='utf-8'):
        from django.core.files.uploadedfile import SimpleUploadedFile

        texto = '\n'.join([cabecalho or self.CABECALHO, *linhas])
        arquivo = SimpleUploadedFile('dados.csv', texto.encode(codificacao), content_type='text/csv')
        return self.client.post(self.url, {'arquivo': arquivo, botao: ''})

    def test_importa_e_relata_inconsistencias(self):
        criar_tutor()  # CPF_1 já existe
        linhas = [
            f'Ana;{formatar_cpf(CPF_2)};(98) 98888-1111;ana@x.com;Rua B;sim;'
            'Thor;canina;Labrador;Macho;10/02/2021;30,5;sim',
            f'Ana;{CPF_2};98988881111;;Rua B;sim;Luna;Felina;;F;;;não',
            f'Outro nome;{CPF_1};98900000000;;Rua X;não;Bidu;CANINA;;M;;;',
            f'Ana;{CPF_2};98988881111;;Rua B;sim;Thor;Canina;;M;;;',
            'Sem consentimento;39053344705;98911112222;;Rua C;não;Pipoca;Canina;;M;;;',
            'CPF ruim;11111111111;98911112222;;Rua C;sim;Nina;Canina;;F;;;',
            f'Ana;{CPF_2};98988881111;;Rua B;sim;Kiko;Dinossauro;;M;;;',
            f'Ana;{CPF_2};98988881111;;Rua B;sim;Kiko;Ave;;Talvez;31/02/2020;abc;talvez',
            f'Ana;{CPF_2};98988881111;;Rua B;sim;;Ave;;M;;;',
        ]
        resposta = self.enviar(linhas)
        resultado = resposta.context['resultado']
        self.assertFalse(resultado.simulacao)
        self.assertEqual((resultado.linhas_lidas, resultado.tutores_criados, resultado.animais_criados), (9, 1, 3))
        self.assertEqual([linha for linha, _ in resultado.ignorados], [5])
        erros = dict(resultado.erros)
        self.assertIn('consentimento LGPD', erros[6])
        self.assertIn('cpf', erros[7].lower())
        self.assertIn('Dinossauro', erros[8])
        self.assertIn('sexo', erros[9])
        self.assertIn('animal_nome', erros[10])
        ana = Tutor.objects.get(cpf=CPF_2)
        self.assertTrue(ana.consentimento_lgpd)
        self.assertEqual(ana.telefone, '98988881111')
        thor = ana.animais.get(nome='Thor')
        self.assertEqual((thor.especie, thor.sexo, thor.peso, thor.castrado), ('CANINA', 'M', Decimal('30.5'), True))
        self.assertEqual(thor.data_nascimento, date(2021, 2, 10))
        existente = Tutor.objects.get(cpf=CPF_1)
        self.assertNotEqual(existente.nome, 'Outro nome')  # tutor existente não é alterado
        self.assertTrue(existente.animais.filter(nome='Bidu').exists())
        self.assertContains(resposta, 'Inconsistências')
        self.assertTrue(RegistroAuditoria.objects.filter(entidade='cadastros.Importacao').exists())

    def test_conferir_nao_grava(self):
        resposta = self.enviar([f'Ana;{CPF_2};98988881111;;Rua B;sim;Thor;Canina;;M;;;'], botao='conferir')
        resultado = resposta.context['resultado']
        self.assertTrue(resultado.simulacao)
        self.assertEqual((resultado.tutores_criados, resultado.animais_criados), (1, 1))
        self.assertFalse(Tutor.objects.exists())
        self.assertContains(resposta, 'nada foi gravado')

    def test_virgula_e_latin1(self):
        cabecalho = self.CABECALHO.replace(';', ',')
        linha = f'José,{CPF_2},98988881111,,Rua São João,sim,Tóbi,Canina,,M,2021-02-10,"12,5",'
        resultado = self.enviar([linha], cabecalho=cabecalho, codificacao='latin-1').context['resultado']
        self.assertEqual(resultado.animais_criados, 1, resultado.erros)
        self.assertEqual(Tutor.objects.get().nome, 'José')
        self.assertEqual(Animal.objects.get().peso, Decimal('12.5'))

    def test_arquivo_invalido(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        resposta = self.enviar([], cabecalho='nome;cpf')
        self.assertContains(resposta, 'Colunas obrigatórias ausentes')
        texto = self.client.post(self.url, {'arquivo': SimpleUploadedFile('x.txt', b'a'), 'importar': ''})
        self.assertContains(texto, 'Envie um arquivo .csv.')
        with mock.patch('cadastros.forms.ImportacaoForm.TAMANHO_MAXIMO', 1):
            self.assertContains(self.enviar(['x']), 'no máximo 2 MB')
        with mock.patch('cadastros.importacao.MAXIMO_LINHAS', 1):
            linhas = [f'Ana;{CPF_2};98988881111;;Rua B;sim;A{i};Canina;;M;;;' for i in range(2)]
            self.assertContains(self.enviar(linhas), 'mais de 1 linhas')
        self.assertFalse(Animal.objects.exists())

    def test_modelo_e_permissoes(self):
        modelo = self.client.get(reverse('cadastros:importar_modelo'))
        self.assertIn('modelo-importacao-hvu.csv', modelo['Content-Disposition'])
        self.assertIn('tutor_cpf', modelo.content.decode('utf-8-sig'))
        self.assertContains(self.client.get(self.url), 'Baixar planilha modelo')

        recepcao = get_user_model().objects.create_user('r2@hvu.uema.br', 'Senha-Segura-123', perfil=Perfil.RECEPCAO)
        self.client.force_login(recepcao)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(reverse('cadastros:importar_modelo')).status_code, 403)
