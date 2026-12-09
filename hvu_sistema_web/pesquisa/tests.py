import csv
import io
from datetime import date, timedelta
from decimal import Decimal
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

from .anonimizacao import COLUNAS, pseudonimo
from .models import SolicitacaoExportacao, StatusExportacao


class BasePesquisa(TestCase):
    def setUp(self):
        congelado = mock.patch('django.utils.timezone.now', return_value=AGORA)
        congelado.start()
        self.addCleanup(congelado.stop)
        self.professor = criar_usuario(Perfil.PROFESSOR)
        self.direcao = criar_usuario(Perfil.DIRECAO)
        self.tecnico = criar_usuario(Perfil.TECNICO)
        self.vet = criar_usuario(Perfil.VETERINARIO)

    def pedido(self, status=StatusExportacao.PENDENTE, solicitante=None):
        return SolicitacaoExportacao.objects.create(
            solicitante=solicitante or self.professor,
            finalidade='Estudo de gastroenterites',
            inicio=date(2026, 12, 1),
            fim=date(2026, 12, 31),
            status=status,
        )


class FluxoAutorizacaoTests(BasePesquisa):
    def test_pedido_decisao_e_download(self):
        self.client.force_login(self.professor)
        url = reverse('pesquisa:nova')
        self.assertContains(
            self.client.post(url, {'finalidade': 'x', 'inicio': '2026-12-31', 'fim': '2026-12-01'}),
            'A data final deve ser igual ou posterior à inicial.',
        )
        resposta = self.client.post(url, {'finalidade': 'Estudo', 'inicio': '2026-12-01', 'fim': '2026-12-31'})
        self.assertRedirects(resposta, reverse('pesquisa:lista'))
        pedido = SolicitacaoExportacao.objects.get()
        self.assertEqual((pedido.solicitante, pedido.status, pedido.criada_em), (self.professor, 'PENDENTE', AGORA))
        self.assertEqual(self.client.get(reverse('pesquisa:baixar', args=[pedido.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('pesquisa:decidir', args=[pedido.pk])).status_code, 403)

        self.client.force_login(self.direcao)
        lista = self.client.get(reverse('pesquisa:lista'))
        self.assertContains(lista, reverse('pesquisa:decidir', args=[pedido.pk]))
        decidir = reverse('pesquisa:decidir', args=[pedido.pk])
        self.assertContains(
            self.client.post(decidir, {'status': 'NEGADA', 'justificativa': ''}), 'Explique ao solicitante'
        )
        self.assertRedirects(self.client.post(decidir, {'status': 'AUTORIZADA'}), reverse('pesquisa:lista'))
        pedido.refresh_from_db()
        self.assertEqual((pedido.status, pedido.decidida_por, pedido.decidida_em), ('AUTORIZADA', self.direcao, AGORA))
        self.assertEqual(self.client.get(decidir).status_code, 404)  # já decidido
        self.assertEqual(self.client.get(reverse('pesquisa:baixar', args=[pedido.pk])).status_code, 403)

        self.client.force_login(self.professor)
        self.assertContains(self.client.get(reverse('pesquisa:lista')), 'Baixar CSV')
        resposta = self.client.get(reverse('pesquisa:baixar', args=[pedido.pk]))
        self.assertEqual(resposta['Content-Type'], 'text/csv; charset=utf-8')
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                acao=Acao.ACESSO, entidade='pesquisa.SolicitacaoExportacao', usuario=self.professor
            ).exists()
        )
        self.assertEqual(str(pedido), 'Exportação 01/12/2026–31/12/2026 · T')

    def test_cada_um_ve_os_seus_pedidos(self):
        self.pedido()
        outro = self.pedido(status=StatusExportacao.AUTORIZADA, solicitante=self.vet)
        self.client.force_login(self.professor)
        self.assertEqual(len(self.client.get(reverse('pesquisa:lista')).context['solicitacoes']), 1)
        self.assertEqual(self.client.get(reverse('pesquisa:baixar', args=[outro.pk])).status_code, 404)
        self.client.force_login(self.direcao)
        self.assertEqual(len(self.client.get(reverse('pesquisa:lista')).context['solicitacoes']), 2)

    def test_perfis_sem_acesso(self):
        for perfil in (Perfil.ESTUDANTE, Perfil.RECEPCAO, Perfil.TUTOR):
            with self.subTest(perfil=perfil):
                self.client.force_login(criar_usuario(perfil, f'x.{perfil.lower()}@hvu.uema.br'))
                self.assertEqual(self.client.get(reverse('pesquisa:lista')).status_code, 403)


class AnonimizacaoTests(BasePesquisa):
    def test_csv_sem_dados_pessoais(self):
        atendimento = criar_atendimento('Rex', minutos_atras=30)
        animal = atendimento.animal
        animal.raca = 'Poodle'
        animal.data_nascimento = date(2020, 12, 9)
        animal.save()
        triar(atendimento, Gravidade.URGENTE, self.tecnico, peso=Decimal('12.5'), temperatura=Decimal('39.4'))
        atendimento.refresh_from_db()
        consulta = iniciar_consulta(atendimento, self.vet)
        consulta.anamnese = 'Tutora Maria relata vômitos'
        consulta.diagnostico = 'Gastroenterite'
        consulta.save()
        Exame.objects.create(consulta=consulta, categoria=CategoriaExame.LABORATORIAL, tipo='Hemograma')
        Procedimento.objects.create(
            consulta=consulta, tipo=TipoProcedimento.CLINICO, nome='Fluidoterapia', realizado_por=self.vet
        )
        internacao = internar(Internacao(leito='C-01', motivo='x'), consulta, self.vet)
        with mock.patch('django.utils.timezone.now', return_value=AGORA + timedelta(days=1)):
            dar_alta(internacao, 'Ok', self.vet)
        mia = criar_atendimento('Mia', indice=1)  # sem triagem nem consulta
        criar_atendimento('Fora', minutos_atras=60 * 24 * 60, indice=2)

        pedido = self.pedido(status=StatusExportacao.AUTORIZADA)
        self.client.force_login(self.professor)
        conteudo = self.client.get(reverse('pesquisa:baixar', args=[pedido.pk])).content.decode('utf-8-sig')
        linhas = list(csv.reader(io.StringIO(conteudo), delimiter=';'))
        self.assertEqual(linhas[0], COLUNAS)
        self.assertEqual(len(linhas), 3)
        rex = dict(zip(COLUNAS, linhas[1], strict=True))
        self.assertEqual(rex['animal'], pseudonimo(animal.pk))
        self.assertEqual(
            {
                k: rex[k]
                for k in ('especie', 'raca', 'idade_anos', 'peso_kg', 'temperatura_c', 'gravidade', 'diagnostico')
            },
            {
                'especie': 'Canina',
                'raca': 'Poodle',
                'idade_anos': '5',
                'peso_kg': '12,500',
                'temperatura_c': '39,4',
                'gravidade': 'Urgente',
                'diagnostico': 'Gastroenterite',
            },
        )
        self.assertEqual((rex['exames'], rex['procedimentos']), ('Hemograma', 'Fluidoterapia'))
        self.assertEqual((rex['internado'], rex['dias_internacao'], rex['situacao']), ('sim', '2', 'Finalizado'))
        semtriagem = dict(zip(COLUNAS, linhas[2], strict=True))
        self.assertEqual((semtriagem['gravidade'], semtriagem['internado']), ('', 'não'))
        for proibido in (
            'Rex',
            'Mia',
            'Tutor',
            'Maria',
            animal.tutor.cpf,
            mia.animal.tutor.cpf,
            '98988887777',
            'Rua A',
        ):
            self.assertNotIn(proibido, conteudo)

    def test_pseudonimo_estavel_e_depende_da_chave(self):
        original = pseudonimo(1)
        self.assertEqual(pseudonimo(1), original)
        self.assertNotEqual(pseudonimo(2), original)
        self.assertEqual(len(original), 12)
        with self.settings(SECRET_KEY='outra-chave-' + 'x' * 50):
            self.assertNotEqual(pseudonimo(1), original)
