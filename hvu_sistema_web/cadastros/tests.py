from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

from auditoria.models import Acao, RegistroAuditoria

from .models import Animal, Tutor
from .validators import validar_cpf

CPF_VALIDO = '529.982.247-25'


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