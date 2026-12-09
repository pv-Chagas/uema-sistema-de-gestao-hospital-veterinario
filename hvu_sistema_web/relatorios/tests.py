import csv
import io
from datetime import date, timedelta
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from clinico.models import CategoriaExame, Exame, Procedimento, TipoProcedimento
from clinico.servicos import iniciar_consulta
from contas.models import Perfil
from internacao.models import Internacao
from internacao.servicos import dar_alta, internar
from triagem.models import Gravidade
from triagem.tests import AGORA, criar_atendimento, criar_usuario, triar
from vacinacao.models import Vacinacao

from .servicos import gerar_relatorio, indicadores_do_dia


def agora_mais(minutos):
    return mock.patch('django.utils.timezone.now', return_value=AGORA + timedelta(minutes=minutos))


class BaseRelatorio(TestCase):
    def setUp(self):
        congelado = mock.patch('django.utils.timezone.now', return_value=AGORA)
        congelado.start()
        self.addCleanup(congelado.stop)
        self.tecnico = criar_usuario(Perfil.TECNICO)
        self.vet = criar_usuario(Perfil.VETERINARIO)
        self.direcao = criar_usuario(Perfil.DIRECAO)
        self.client.force_login(self.direcao)

    def montar_dados(self):
        # Rex: urgente, chegou 60 min antes, consulta agora (espera 60), internado e com alta
        rex = criar_atendimento('Rex', minutos_atras=60, indice=0)
        triar(rex, Gravidade.URGENTE, self.tecnico)
        rex.refresh_from_db()
        consulta = iniciar_consulta(rex, self.vet)
        Exame.objects.create(consulta=consulta, categoria=CategoriaExame.IMAGEM, tipo='Raio-X', data_solicitacao=AGORA)
        Procedimento.objects.create(
            consulta=consulta, tipo=TipoProcedimento.CIRURGICO, nome='Sutura', realizado_por=self.vet, data_hora=AGORA
        )
        internacao = internar(Internacao(leito='C-01', motivo='x'), consulta, self.vet)
        with agora_mais(60 * 24 * 2):
            dar_alta(internacao, 'Ok', self.vet)
        # Mia: emergência, chegou 10 min antes, consulta agora (espera 10)
        mia = criar_atendimento('Mia', minutos_atras=10, indice=1)
        triar(mia, Gravidade.EMERGENCIA, self.tecnico)
        mia.refresh_from_db()
        iniciar_consulta(mia, self.vet)
        # Bob: chegou ontem e não foi triado
        criar_atendimento('Bob', minutos_atras=60 * 24, indice=2)
        # fora do período
        criar_atendimento('Velho', minutos_atras=60 * 24 * 40, indice=3)
        Vacinacao.objects.create(
            animal=mia.animal, vacina='V4', lote='1', data_aplicacao=date(2026, 12, 8), profissional=self.tecnico
        )
        Vacinacao.objects.create(
            animal=mia.animal,
            vacina='Antirrábica',
            lote='2',
            data_aplicacao=date(2025, 12, 1),
            proxima_dose=date(2026, 12, 1),
            profissional=self.tecnico,
        )


class GerarRelatorioTests(BaseRelatorio):
    def test_numeros_do_periodo(self):
        self.montar_dados()
        relatorio = gerar_relatorio(date(2026, 12, 1), date(2026, 12, 10))
        resumo = dict(relatorio.resumo)
        self.assertEqual(resumo['Atendimentos'], 3)
        self.assertEqual(resumo['Espera média até a consulta'], '35 min')
        self.assertEqual((resumo['Internações iniciadas'], resumo['Altas'], resumo['Vacinas aplicadas']), (1, 1, 1))
        secoes = {s.titulo: s.linhas for s in relatorio.secoes}
        self.assertEqual(len(secoes['Atendimentos por dia']), 10)
        self.assertIn(['07/12/2026', 1], secoes['Atendimentos por dia'])
        self.assertIn(['08/12/2026', 2], secoes['Atendimentos por dia'])
        self.assertEqual(
            secoes['Atendimentos por gravidade'],
            [['Emergência', 1], ['Urgente', 1], ['Pouco urgente', 0], ['Não urgente', 0], ['Sem triagem', 1]],
        )
        self.assertEqual(secoes['Tempo de espera até a consulta'][0], ['Emergência', 1, '10 min'])
        self.assertEqual(secoes['Tempo de espera até a consulta'][-1], ['Todas', 2, '35 min'])
        self.assertEqual(secoes['Atendimentos por espécie'], [['Canina', 3]])
        self.assertIn(['Permanência média (dias)', '3,0'], secoes['Internações'])
        self.assertEqual(secoes['Vacinas aplicadas'], [['V4', 1]])
        self.assertEqual(secoes['Exames solicitados'], [['Imagem', 1]])
        self.assertEqual(secoes['Procedimentos realizados'], [['Cirúrgico', 1]])
        situacoes = dict(secoes['Atendimentos por situação'])
        self.assertEqual(situacoes, {'Finalizado': 1, 'Em atendimento': 1, 'Aguardando triagem': 1})

    def test_periodo_vazio(self):
        relatorio = gerar_relatorio(date(2026, 1, 1), date(2026, 1, 1))
        self.assertEqual(dict(relatorio.resumo)['Espera média até a consulta'], '—')

    def test_espera_longa_em_horas(self):
        from .servicos import _formatar_minutos

        self.assertEqual(_formatar_minutos(125), '2 h 05 min')

    def test_indicadores_do_dia(self):
        self.montar_dados()
        indicadores = indicadores_do_dia()
        self.assertEqual(indicadores['atendimentos'], 2)
        self.assertEqual(indicadores['aguardando_triagem'], 2)  # Bob e Velho
        self.assertEqual((indicadores['na_fila'], indicadores['em_atendimento']), (0, 1))
        self.assertEqual(indicadores['internados'], 0)
        self.assertEqual(indicadores['doses_atrasadas'], 1)
        self.assertEqual(indicadores['espera_media'], '35 min')


class TelasTests(BaseRelatorio):
    def test_painel_e_relatorio(self):
        self.montar_dados()
        self.assertContains(self.client.get(reverse('relatorios:painel')), 'leitos ocupados')
        resposta = self.client.get(reverse('relatorios:periodo'))
        self.assertEqual(resposta.context['relatorio'].inicio, date(2026, 12, 1))
        self.assertContains(resposta, 'data-rotulo="Gravidade"')
        resposta = self.client.get(reverse('relatorios:periodo'), {'inicio': '2026-12-08', 'fim': '2026-12-08'})
        self.assertEqual(dict(resposta.context['relatorio'].resumo)['Atendimentos'], 2)

    def test_periodo_invalido(self):
        url = reverse('relatorios:periodo')
        casos = {
            'invertido': ({'inicio': '2026-12-08', 'fim': '2026-12-01'}, 'anterior ou igual à final'),
            'longo': ({'inicio': '2024-01-01', 'fim': '2026-12-01'}, 'até um ano'),
        }
        for nome, (dados, mensagem) in casos.items():
            with self.subTest(nome):
                resposta = self.client.get(url, dados)
                self.assertContains(resposta, mensagem)
                self.assertNotIn('relatorio', resposta.context)

    def test_exportar_csv(self):
        self.montar_dados()
        resposta = self.client.get(
            reverse('relatorios:periodo'), {'inicio': '2026-12-01', 'fim': '2026-12-10', 'formato': 'csv'}
        )
        self.assertEqual(resposta['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('relatorio-hvu-20261201-20261210.csv', resposta['Content-Disposition'])
        linhas = list(csv.reader(io.StringIO(resposta.content.decode('utf-8-sig')), delimiter=';'))
        self.assertIn(['Resumo', 'Atendimentos', '3'], linhas)
        self.assertIn(['Emergência', '1'], linhas)
        self.assertTrue(
            RegistroAuditoria.objects.filter(acao=Acao.ACESSO, entidade='relatorios.Relatorio', usuario=self.direcao)
            .filter(descricao__startswith='Exportação CSV')
            .exists()
        )

    def test_exportar_pdf(self):
        self.montar_dados()
        resposta = self.client.get(
            reverse('relatorios:periodo'), {'inicio': '2026-11-01', 'fim': '2026-11-02', 'formato': 'pdf'}
        )
        self.assertEqual(resposta['Content-Type'], 'application/pdf')
        self.assertTrue(resposta.content.startswith(b'%PDF'))
        resposta = self.client.get(
            reverse('relatorios:periodo'), {'inicio': '2026-12-01', 'fim': '2026-12-10', 'formato': 'pdf'}
        )
        self.assertGreater(len(resposta.content), 1000)

    def test_somente_direcao(self):
        for perfil in (Perfil.VETERINARIO, Perfil.RECEPCAO, Perfil.ADMINISTRADOR, Perfil.TUTOR):
            with self.subTest(perfil=perfil):
                self.client.force_login(criar_usuario(perfil, f'outro.{perfil.lower()}@hvu.uema.br'))
                self.assertEqual(self.client.get(reverse('relatorios:painel')).status_code, 403)
                self.assertEqual(self.client.get(reverse('relatorios:periodo')).status_code, 403)
