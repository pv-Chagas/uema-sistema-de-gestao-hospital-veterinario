from datetime import UTC, datetime, timedelta
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from clinico.servicos import iniciar_consulta
from contas.models import Perfil
from recepcao.models import StatusAtendimento
from triagem.models import Gravidade
from triagem.tests import criar_atendimento, criar_usuario, triar

from .models import EvolucaoInternacao, Internacao
from .servicos import RegraInternacaoError, dar_alta, internar, registrar_evolucao

AGORA = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)  # terça, 09:00 em São Luís
SABADO = datetime(2026, 12, 12, 23, 30, tzinfo=UTC)  # sábado, 20:30 – plantão (RN04)


class BaseInternacao(TestCase):
    def setUp(self):
        congelado = mock.patch('django.utils.timezone.now', return_value=AGORA)
        congelado.start()
        self.addCleanup(congelado.stop)
        self.tecnico = criar_usuario(Perfil.TECNICO)
        self.vet = criar_usuario(Perfil.VETERINARIO)
        self.client.force_login(self.vet)

    def consulta_em_andamento(self, nome='Rex', indice=0):
        atendimento = criar_atendimento(nome, indice=indice)
        triar(atendimento, Gravidade.URGENTE, self.tecnico)
        atendimento.refresh_from_db()
        consulta = iniciar_consulta(atendimento, self.vet)
        consulta.diagnostico = 'Parvovirose'
        consulta.save()
        return consulta

    def internado(self, nome='Rex', leito='C-01', indice=0):
        consulta = self.consulta_em_andamento(nome, indice)
        return internar(Internacao(leito=leito, motivo='Fluidoterapia'), consulta, self.vet)


class InternarTests(BaseInternacao):
    def test_internar_a_partir_da_consulta(self):
        consulta = self.consulta_em_andamento()
        url = reverse('internacao:internar', args=[consulta.pk])
        self.assertContains(self.client.get(reverse('clinico:consulta', args=[consulta.pk])), url)
        resposta = self.client.post(url, {'leito': ' C-01 ', 'motivo': 'Desidratação grave'})
        internacao = Internacao.objects.get()
        self.assertRedirects(resposta, reverse('internacao:detalhe', args=[internacao.pk]))
        consulta.refresh_from_db()
        self.assertEqual((internacao.leito, internacao.veterinario), ('C-01', self.vet))
        self.assertEqual(consulta.finalizada_em, AGORA)
        self.assertEqual(consulta.atendimento.status, StatusAtendimento.INTERNADO)
        self.assertEqual(internacao.dias_internado, 1)
        self.assertEqual(str(internacao), 'Internação de Rex · leito C-01')
        # o atendimento continua em aberto: a recepção não registra nova chegada do animal
        self.assertEqual(consulta.animal.atendimento_em_aberto(), consulta.atendimento)
        ficha = self.client.get(reverse('clinico:consulta', args=[consulta.pk]))
        self.assertContains(ficha, 'Encaminhado à internação')

    def test_leito_ocupado(self):
        self.internado('Rex', 'C-01', 0)
        consulta = self.consulta_em_andamento('Mia', 1)
        url = reverse('internacao:internar', args=[consulta.pk])
        self.assertContains(self.client.get(url), 'Leitos ocupados: C-01')
        resposta = self.client.post(url, {'leito': 'c-01', 'motivo': 'x'})
        self.assertContains(resposta, 'Leito ocupado por Rex.')
        with self.assertRaises(RegraInternacaoError):
            internar(Internacao(leito='C-01 ', motivo='x'), consulta, self.vet)

    def test_erro_de_regra_aparece_no_formulario(self):
        consulta = self.consulta_em_andamento()
        with mock.patch('internacao.views.internar', side_effect=RegraInternacaoError('Leito tomado agora.')):
            resposta = self.client.post(
                reverse('internacao:internar', args=[consulta.pk]), {'leito': 'C-02', 'motivo': 'x'}
            )
        self.assertContains(resposta, 'Leito tomado agora.')

    def test_so_consulta_em_andamento_do_responsavel(self):
        consulta = self.consulta_em_andamento()
        url = reverse('internacao:internar', args=[consulta.pk])
        self.client.force_login(criar_usuario(Perfil.VETERINARIO, 'outro@hvu.uema.br'))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.tecnico)
        self.assertEqual(self.client.get(url).status_code, 403)
        internar(Internacao(leito='C-01', motivo='x'), consulta, self.vet)
        with self.assertRaises(RegraInternacaoError):
            internar(Internacao(leito='C-02', motivo='x'), consulta, self.vet)


class EvolucaoTests(BaseInternacao):
    def setUp(self):
        super().setUp()
        self.internacao = self.internado()
        self.url = reverse('internacao:evolucao', args=[self.internacao.pk])

    def test_tecnico_registra_evolucao_no_plantao_de_sabado(self):
        with mock.patch('django.utils.timezone.now', return_value=SABADO):
            self.client.force_login(self.tecnico)
            resposta = self.client.post(
                self.url, {'descricao': 'Alimentou-se bem', 'temperatura': '38,7', 'visivel_tutor': 'on'}
            )
            self.assertRedirects(
                resposta,
                reverse('internacao:detalhe', args=[self.internacao.pk]) + '#evolucoes',
                fetch_redirect_response=False,
            )
            evolucao = EvolucaoInternacao.objects.get()
            self.assertEqual((evolucao.data_hora, evolucao.profissional), (SABADO, self.tecnico))
            self.assertTrue(evolucao.visivel_tutor)
            self.assertEqual(str(evolucao), 'Evolução de Rex · 12/12/2026 20:30')
            detalhe = self.client.get(reverse('internacao:detalhe', args=[self.internacao.pk]))
            self.assertContains(detalhe, 'Sábado, 12/12/2026 20:30')
            self.assertContains(detalhe, '38,7 °C')
            self.assertContains(detalhe, '5º dia')
            self.assertNotContains(detalhe, 'Dar alta')  # técnico não dá alta

    def test_evolucao_invalida_reexibe_a_ficha(self):
        resposta = self.client.post(self.url, {'descricao': '', 'temperatura': '99'})
        self.assertTemplateUsed(resposta, 'internacao/detalhe.html')
        self.assertEqual(set(resposta.context['form_evolucao'].errors), {'descricao', 'temperatura'})
        self.assertFalse(EvolucaoInternacao.objects.exists())

    def test_sem_evolucao_apos_alta(self):
        dar_alta(self.internacao, 'Recuperado', self.vet)
        resposta = self.client.post(self.url, {'descricao': 'Tarde demais'}, follow=True)
        self.assertContains(resposta, 'A internação já recebeu alta.')
        self.assertIsNone(resposta.context['form_evolucao'])
        with self.assertRaises(RegraInternacaoError):
            registrar_evolucao(EvolucaoInternacao(descricao='x'), self.internacao, self.vet)


class AltaTests(BaseInternacao):
    def setUp(self):
        super().setUp()
        self.internacao = self.internado()
        self.url = reverse('internacao:alta', args=[self.internacao.pk])

    def test_dar_alta_finaliza_atendimento_e_libera_leito(self):
        self.assertContains(self.client.get(reverse('internacao:detalhe', args=[self.internacao.pk])), self.url)
        depois = AGORA + timedelta(days=2)
        with mock.patch('django.utils.timezone.now', return_value=depois):
            self.client.force_login(self.vet)
            self.assertContains(self.client.get(self.url), '3º dia')
            resposta = self.client.post(self.url, {'resumo_alta': 'Recuperado. Retorno em 7 dias.'})
        self.assertRedirects(resposta, reverse('internacao:lista'))
        self.internacao.refresh_from_db()
        self.assertEqual((self.internacao.data_alta, self.internacao.alta_por), (depois, self.vet))
        self.assertEqual(self.internacao.atendimento.status, StatusAtendimento.FINALIZADO)
        self.assertEqual(self.internacao.dias_internado, 3)
        # leito livre de novo
        internar(Internacao(leito='C-01', motivo='x'), self.consulta_em_andamento('Mia', 1), self.vet)

    def test_alta_exige_resumo_e_nao_se_repete(self):
        self.assertContains(self.client.post(self.url, {'resumo_alta': ''}), 'Este campo é obrigatório')
        with self.assertRaises(RegraInternacaoError):
            dar_alta(self.internacao, '  ', self.vet)
        dar_alta(self.internacao, 'Ok', self.vet)
        resposta = self.client.get(self.url, follow=True)
        self.assertContains(resposta, 'Esta internação já recebeu alta.')
        resposta = self.client.post(self.url, {'resumo_alta': 'De novo'}, follow=True)
        self.assertContains(resposta, 'A internação já recebeu alta.')

    def test_tecnico_nao_da_alta(self):
        self.client.force_login(self.tecnico)
        self.assertEqual(self.client.get(self.url).status_code, 403)


class ListaTests(BaseInternacao):
    def test_lista_de_internados_por_leito(self):
        self.internado('Rex', 'C-02', 0)
        self.internado('Mia', 'C-01', 1)
        alta = self.internado('Bob', 'C-03', 2)
        dar_alta(alta, 'Ok', self.vet)
        self.client.force_login(self.tecnico)
        resposta = self.client.get(reverse('internacao:lista'))
        self.assertEqual([i.animal.nome for i in resposta.context['internacoes']], ['Mia', 'Rex'])
        self.assertContains(resposta, 'Internados (2)')

    def test_acesso_auditado_e_perfis(self):
        internacao = self.internado()
        self.client.get(reverse('internacao:detalhe', args=[internacao.pk]))
        self.assertTrue(RegistroAuditoria.objects.filter(acao=Acao.ACESSO, entidade='internacao.Internacao').exists())
        self.assertTrue(RegistroAuditoria.objects.filter(acao=Acao.CRIACAO, entidade='internacao.Internacao').exists())
        for perfil in (Perfil.RECEPCAO, Perfil.TUTOR):
            with self.subTest(perfil=perfil):
                self.client.force_login(criar_usuario(perfil))
                self.assertEqual(self.client.get(reverse('internacao:lista')).status_code, 403)

    def test_prontuario_mostra_internacao(self):
        internacao = self.internado()
        registrar_evolucao(EvolucaoInternacao(descricao='Estável'), internacao, self.tecnico)
        resposta = self.client.get(reverse('clinico:prontuario', args=[internacao.animal.pk]))
        self.assertContains(resposta, 'Internação no leito C-01')
        self.assertContains(resposta, 'Estável')
