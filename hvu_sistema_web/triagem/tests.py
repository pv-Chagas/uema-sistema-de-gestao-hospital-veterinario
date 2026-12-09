from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from cadastros.models import Animal, Especie, Sexo, Tutor
from contas.models import Perfil
from core.horario import Turno
from recepcao.models import Atendimento, StatusAtendimento

from .models import Gravidade, Triagem
from .servicos import RegraTriagemError, fila, reclassificar_triagem, registrar_triagem

Usuario = get_user_model()
SENHA = 'Senha-Segura-123'
AGORA = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)  # terça, 09:00 em São Luís
CPFS = ['52998224725', '11144477735', '39053344705', '15350946056', '86288366757']


def criar_usuario(perfil, email=None):
    return Usuario.objects.create_user(email or f'{perfil.lower()}@hvu.uema.br', SENHA, first_name='T', perfil=perfil)


def criar_atendimento(nome, minutos_atras=0, indice=0, status=StatusAtendimento.AGUARDANDO_TRIAGEM):
    tutor = Tutor(nome=f'Tutor {nome}', cpf=CPFS[indice], telefone='98988887777', endereco='Rua A')
    tutor.registrar_consentimento()
    tutor.save()
    animal = Animal.objects.create(tutor=tutor, nome=nome, especie=Especie.CANINA, sexo=Sexo.MACHO)
    return Atendimento.objects.create(
        animal=animal, data_hora_chegada=AGORA - timedelta(minutes=minutos_atras), status=status
    )


def triar(atendimento, gravidade, profissional, turno=Turno.MANHA, **extra):
    triagem = Triagem(queixa_principal='Queixa', gravidade=gravidade, turno_encaminhado=turno, **extra)
    return registrar_triagem(triagem, atendimento, profissional)


class BaseTriagem(TestCase):
    def setUp(self):
        congelado = mock.patch('django.utils.timezone.now', return_value=AGORA)
        congelado.start()
        self.addCleanup(congelado.stop)
        self.tecnico = criar_usuario(Perfil.TECNICO)
        self.client.force_login(self.tecnico)


class FilaOrdemTests(BaseTriagem):
    """RF09, RN02, RN17 – gravidade primeiro, depois ordem de chegada."""

    def test_ordem_por_gravidade_e_chegada(self):
        a = criar_atendimento('A', minutos_atras=50, indice=0)
        b = criar_atendimento('B', minutos_atras=40, indice=1)
        c = criar_atendimento('C', minutos_atras=30, indice=2)
        d = criar_atendimento('D', minutos_atras=20, indice=3)
        e = criar_atendimento('E', minutos_atras=5, indice=4)
        triar(a, Gravidade.NAO_URGENTE, self.tecnico)
        triar(b, Gravidade.URGENTE, self.tecnico)
        triar(c, Gravidade.NAO_URGENTE, self.tecnico)
        triar(d, Gravidade.URGENTE, self.tecnico)
        triar(e, Gravidade.EMERGENCIA, self.tecnico)  # chegou por último, mas é emergência (RN17)
        self.assertEqual([at.animal.nome for at in fila()], ['E', 'B', 'D', 'A', 'C'])
        self.assertEqual([at.prioridade for at in fila()], [1, 2, 2, 4, 4])

    def test_calcular_prioridade(self):
        at = criar_atendimento('A')
        self.assertIsNone(at.calcular_prioridade())
        triar(at, Gravidade.POUCO_URGENTE, self.tecnico)
        at.refresh_from_db()
        self.assertEqual(at.calcular_prioridade(), 3)

    def test_sem_triagem_nao_entra_na_fila(self):
        criar_atendimento('A')
        self.assertEqual(list(fila()), [])

    def test_filtro_por_turno(self):
        a = criar_atendimento('A', indice=0)
        b = criar_atendimento('B', indice=1)
        triar(a, Gravidade.URGENTE, self.tecnico, turno=Turno.MANHA)
        triar(b, Gravidade.URGENTE, self.tecnico, turno=Turno.TARDE)
        self.assertEqual([at.animal.nome for at in fila(Turno.TARDE)], ['B'])


class RegistrarTriagemTests(BaseTriagem):
    """RF08 / UC04."""

    def setUp(self):
        super().setUp()
        self.atendimento = criar_atendimento('Rex', minutos_atras=10)
        self.url = reverse('triagem:triar', args=[self.atendimento.pk])

    def dados(self, **extra):
        return {
            'gravidade': Gravidade.URGENTE,
            'queixa_principal': 'Vômitos há 2 dias',
            'peso': '12,5',
            'temperatura': '39,4',
            'freq_cardiaca': '120',
            'freq_respiratoria': '32',
            'turno_encaminhado': Turno.MANHA,
            'observacoes': '',
            **extra,
        }

    def test_formulario_sugere_turno_e_peso(self):
        self.atendimento.animal.peso = Decimal('11.000')
        self.atendimento.animal.save()
        form = self.client.get(self.url).context['form']
        self.assertEqual(form.initial['turno_encaminhado'], Turno.MANHA)
        self.assertEqual(form.initial['peso'], Decimal('11.000'))
        self.assertNotIn('', [valor for valor, _ in form.fields['gravidade'].choices])

    def test_registra_triagem_e_coloca_na_fila(self):
        resposta = self.client.post(self.url, self.dados(turno_encaminhado=Turno.TARDE))
        self.assertRedirects(resposta, reverse('triagem:aguardando'))
        triagem = Triagem.objects.get()
        self.atendimento.refresh_from_db()
        self.assertEqual(triagem.profissional, self.tecnico)
        self.assertEqual((triagem.temperatura, triagem.freq_cardiaca), (Decimal('39.4'), 120))
        self.assertEqual(self.atendimento.status, StatusAtendimento.NA_FILA)
        self.assertEqual(self.atendimento.turno, Turno.TARDE)
        self.assertEqual(self.atendimento.animal.peso, Decimal('12.5'))

    def test_campos_obrigatorios_e_limites(self):
        resposta = self.client.post(
            self.url, self.dados(gravidade='', queixa_principal='', temperatura='60', freq_cardiaca='0')
        )
        erros = resposta.context['form'].errors
        self.assertEqual(set(erros), {'gravidade', 'queixa_principal', 'temperatura', 'freq_cardiaca'})
        self.assertFalse(Triagem.objects.exists())

    def test_sinais_vitais_opcionais(self):
        self.client.post(self.url, self.dados(peso='', temperatura='', freq_cardiaca='', freq_respiratoria=''))
        self.assertIsNone(Triagem.objects.get().peso)
        self.atendimento.animal.refresh_from_db()
        self.assertIsNone(self.atendimento.animal.peso)

    def test_nao_tria_duas_vezes(self):
        self.client.post(self.url, self.dados())
        resposta = self.client.get(self.url, follow=True)
        self.assertRedirects(resposta, reverse('triagem:fila'))
        self.assertContains(resposta, 'Rex já foi triado.')
        with self.assertRaises(RegraTriagemError):
            triar(self.atendimento, Gravidade.URGENTE, self.tecnico)

    def test_atendimento_ja_na_fila_e_recusado_pelo_servico(self):
        Atendimento.objects.filter(pk=self.atendimento.pk).update(status=StatusAtendimento.NA_FILA)
        with self.assertRaises(RegraTriagemError):
            triar(self.atendimento, Gravidade.URGENTE, self.tecnico)

    def test_erro_de_corrida_ao_salvar_exibe_mensagem(self):
        with mock.patch('triagem.views.registrar_triagem', side_effect=RegraTriagemError('Outro técnico já triou.')):
            resposta = self.client.post(self.url, self.dados(), follow=True)
        self.assertContains(resposta, 'Outro técnico já triou.')

    def test_lista_aguardando(self):
        criar_atendimento('Mia', minutos_atras=30, indice=1)
        resposta = self.client.get(reverse('triagem:aguardando'))
        self.assertEqual([a.animal.nome for a in resposta.context['atendimentos']], ['Mia', 'Rex'])
        self.assertContains(resposta, '(30 min)')

    def test_triagem_auditada(self):
        self.client.post(self.url, self.dados())
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                acao=Acao.CRIACAO, entidade='triagem.Triagem', usuario=self.tecnico
            ).exists()
        )


class ReclassificarTests(BaseTriagem):
    def setUp(self):
        super().setUp()
        self.atendimento = criar_atendimento('Rex')
        self.triagem = triar(self.atendimento, Gravidade.NAO_URGENTE, self.tecnico)
        self.url = reverse('triagem:reclassificar', args=[self.triagem.pk])

    def test_reclassifica_e_muda_posicao(self):
        outro = criar_atendimento('Mia', minutos_atras=30, indice=1)
        triar(outro, Gravidade.URGENTE, self.tecnico)
        self.assertEqual([a.animal.nome for a in fila()], ['Mia', 'Rex'])
        dados = {
            'gravidade': Gravidade.EMERGENCIA,
            'queixa_principal': 'Piorou: convulsão',
            'turno_encaminhado': Turno.MANHA,
        }
        self.assertRedirects(self.client.post(self.url, dados), reverse('triagem:fila'))
        self.assertEqual([a.animal.nome for a in fila()], ['Rex', 'Mia'])
        alteracao = RegistroAuditoria.objects.filter(acao=Acao.ALTERACAO, entidade='triagem.Triagem').get()
        self.assertEqual(alteracao.detalhes['alteracoes']['gravidade']['depois'], Gravidade.EMERGENCIA)

    def test_formulario_de_reclassificacao(self):
        resposta = self.client.get(self.url)
        self.assertContains(resposta, 'Reclassificar · Rex')
        self.assertEqual(resposta.context['form'].instance.gravidade, Gravidade.NAO_URGENTE)

    def test_fora_da_fila_nao_reclassifica(self):
        Atendimento.objects.filter(pk=self.atendimento.pk).update(status=StatusAtendimento.EM_ATENDIMENTO)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.triagem.refresh_from_db()
        with self.assertRaises(RegraTriagemError):
            reclassificar_triagem(self.triagem)

    def test_erro_de_corrida_exibe_mensagem(self):
        dados = {'gravidade': Gravidade.URGENTE, 'queixa_principal': 'x', 'turno_encaminhado': Turno.MANHA}
        with mock.patch('triagem.views.reclassificar_triagem', side_effect=RegraTriagemError('Já foi chamado.')):
            resposta = self.client.post(self.url, dados, follow=True)
        self.assertContains(resposta, 'Já foi chamado.')


class FilaTelaTests(BaseTriagem):
    def setUp(self):
        super().setUp()
        triar(criar_atendimento('Rex', minutos_atras=12), Gravidade.EMERGENCIA, self.tecnico)
        triar(criar_atendimento('Mia', indice=1), Gravidade.NAO_URGENTE, self.tecnico, turno=Turno.TARDE)
        criar_atendimento('Bob', indice=2)

    def test_pagina_completa(self):
        resposta = self.client.get(reverse('triagem:fila'))
        self.assertContains(resposta, '1 emergência')
        self.assertContains(resposta, '1 aguardando triagem')
        self.assertContains(resposta, 'gravidade--emergencia')
        self.assertContains(resposta, '(12 min)')
        self.assertContains(resposta, 'data-url="/triagem/fila/?parcial=1"')
        self.assertContains(resposta, 'Reclassificar')

    def test_parcial_para_atualizacao_automatica(self):
        resposta = self.client.get(reverse('triagem:fila'), {'parcial': '1', 'turno': Turno.TARDE})
        self.assertTemplateUsed(resposta, 'triagem/_fila.html')
        self.assertTemplateNotUsed(resposta, 'core/base.html')
        self.assertEqual([a.animal.nome for a in resposta.context['fila']], ['Mia'])

    def test_recepcao_ve_a_fila_mas_nao_tria(self):
        self.client.force_login(criar_usuario(Perfil.RECEPCAO))
        resposta = self.client.get(reverse('triagem:fila'))
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, 'Reclassificar')
        self.assertEqual(self.client.get(reverse('triagem:aguardando')).status_code, 403)

    def test_perfis_sem_acesso(self):
        for perfil in (Perfil.TUTOR, Perfil.ESTUDANTE, Perfil.ADMINISTRADOR):
            with self.subTest(perfil=perfil):
                self.client.force_login(criar_usuario(perfil))
                self.assertEqual(self.client.get(reverse('triagem:fila')).status_code, 403)

    def test_menu_marca_so_o_item_mais_especifico(self):
        resposta = self.client.get(reverse('triagem:fila'))
        ativos = [i['rotulo'] for i in resposta.context['menu'] if i['ativo']]
        self.assertEqual(ativos, ['Fila'])

    def test_representacao(self):
        self.assertEqual(str(Triagem.objects.get(gravidade=Gravidade.EMERGENCIA)), 'Triagem de Rex · Emergência')
