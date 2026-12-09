import shutil
import tempfile
from datetime import UTC, datetime
from unittest import mock

from django.core import mail
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from clinico.models import CategoriaExame, Exame, Procedimento, TipoProcedimento
from clinico.servicos import iniciar_consulta, registrar_resultado
from contas.models import Perfil
from internacao.models import EvolucaoInternacao, Internacao
from internacao.servicos import internar, registrar_evolucao
from triagem.models import Gravidade
from triagem.tests import criar_atendimento, criar_usuario, triar

from .models import NotificacaoTutor, SolicitacaoDados, StatusSolicitacao, TipoSolicitacao
from .notificacoes import notificar_tutor

AGORA = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
MEDIA_TEMP = tempfile.mkdtemp(prefix='hvu-portal-')


@override_settings(MEDIA_ROOT=MEDIA_TEMP, HVU_URL_BASE='https://hvu.uema.br')
class BasePortal(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMP, ignore_errors=True)

    def setUp(self):
        congelado = mock.patch('django.utils.timezone.now', return_value=AGORA)
        congelado.start()
        self.addCleanup(congelado.stop)
        self.tecnico = criar_usuario(Perfil.TECNICO)
        self.vet = criar_usuario(Perfil.VETERINARIO)
        atendimento = criar_atendimento('Rex')
        triar(atendimento, Gravidade.URGENTE, self.tecnico)
        atendimento.refresh_from_db()
        self.consulta = iniciar_consulta(atendimento, self.vet)
        self.animal = atendimento.animal
        self.tutor = self.animal.tutor
        self.usuario_tutor = criar_usuario(Perfil.TUTOR, 'tutor.rex@exemplo.com')
        self.tutor.usuario = self.usuario_tutor
        self.tutor.email = 'tutor.rex@exemplo.com'
        self.tutor.save()
        self.client.force_login(self.usuario_tutor)

    def exame(self, visivel=True, com_resultado=True, **extra):
        exame = Exame.objects.create(
            consulta=self.consulta,
            categoria=CategoriaExame.LABORATORIAL,
            tipo='Hemograma',
            visivel_tutor=visivel,
            **extra,
        )
        if com_resultado:
            exame.resultado = 'Normal'
            registrar_resultado(exame, self.tecnico)
        return exame


class VisibilidadeTests(BasePortal):
    """RF18, RF19, RN07 – só o que foi liberado, só dos próprios animais."""

    def test_meus_animais(self):
        resposta = self.client.get(reverse('portal:inicio'))
        self.assertContains(resposta, reverse('portal:animal', args=[self.animal.pk]))

    def test_so_registros_visiveis(self):
        self.exame(visivel=True)
        self.exame(visivel=False, com_resultado=True)
        Exame.objects.create(consulta=self.consulta, categoria=CategoriaExame.IMAGEM, tipo='Raio-X', visivel_tutor=True)
        Procedimento.objects.create(
            consulta=self.consulta,
            tipo=TipoProcedimento.CLINICO,
            nome='Curativo',
            realizado_por=self.vet,
            visivel_tutor=True,
        )
        Procedimento.objects.create(
            consulta=self.consulta, tipo=TipoProcedimento.CLINICO, nome='Sedação', realizado_por=self.vet
        )
        internacao = internar(Internacao(leito='C-01', motivo='Observação'), self.consulta, self.vet)
        registrar_evolucao(EvolucaoInternacao(descricao='Brincando', visivel_tutor=True), internacao, self.tecnico)
        registrar_evolucao(EvolucaoInternacao(descricao='Nota interna'), internacao, self.tecnico)

        resposta = self.client.get(reverse('portal:animal', args=[self.animal.pk]))
        self.assertEqual([e.tipo for e in resposta.context['exames']], ['Hemograma'])  # Raio-X sem resultado
        self.assertEqual([p.nome for p in resposta.context['procedimentos']], ['Curativo'])
        self.assertContains(resposta, 'Brincando')
        for oculto in ('Sedação', 'Nota interna', 'Raio-X', 'Observação', self.vet.email):
            self.assertNotContains(resposta, oculto)
        self.assertTrue(RegistroAuditoria.objects.filter(acao=Acao.ACESSO, usuario=self.usuario_tutor).exists())

    def test_animal_de_outro_tutor_responde_404(self):
        outro = criar_atendimento('Mia', indice=1).animal
        self.assertEqual(self.client.get(reverse('portal:animal', args=[outro.pk])).status_code, 404)

    def test_tutor_sem_cadastro_vinculado(self):
        self.client.force_login(criar_usuario(Perfil.TUTOR, 'novo@exemplo.com'))
        for nome in ('portal:inicio', 'portal:meus_dados'):
            self.assertContains(self.client.get(reverse(nome)), 'não está vinculado a um cadastro')
        self.assertEqual(self.client.get(reverse('portal:animal', args=[self.animal.pk])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse('portal:meus_dados'), {'tipo': 'ACESSO', 'descricao': 'x'}).status_code, 404
        )

    def test_tutor_nao_acessa_areas_internas(self):
        for nome, args in (
            ('cadastros:animal_detalhe', [self.animal.pk]),
            ('clinico:prontuario', [self.animal.pk]),
            ('clinico:consulta', [self.consulta.pk]),
            ('triagem:fila', []),
            ('portal:solicitacoes', []),
        ):
            with self.subTest(nome):
                self.assertEqual(self.client.get(reverse(nome, args=args)).status_code, 403)

    def test_equipe_nao_usa_o_portal(self):
        self.client.force_login(self.vet)
        self.assertEqual(self.client.get(reverse('portal:inicio')).status_code, 403)


class AnexoPortalTests(BasePortal):
    def test_download_do_anexo_visivel(self):
        exame = self.exame()
        exame.arquivo.save('x.pdf', ContentFile(b'%PDF-1.4 teste'))
        url = reverse('portal:exame_arquivo', args=[exame.pk])
        resposta = self.client.get(url)
        self.assertEqual(b''.join(resposta.streaming_content), b'%PDF-1.4 teste')
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                acao=Acao.ACESSO, entidade='clinico.Exame', usuario=self.usuario_tutor
            ).exists()
        )
        self.assertContains(self.client.get(reverse('portal:animal', args=[self.animal.pk])), url)

    def test_anexo_oculto_ausente_ou_de_outro_tutor(self):
        oculto = self.exame(visivel=False)
        oculto.arquivo.save('y.pdf', ContentFile(b'%PDF'))
        sem_arquivo = self.exame()
        perdido = self.exame()
        Exame.objects.filter(pk=perdido.pk).update(arquivo='exames/nao-existe.pdf')
        for exame in (oculto, sem_arquivo, perdido):
            with self.subTest(exame=exame.pk):
                self.assertEqual(self.client.get(reverse('portal:exame_arquivo', args=[exame.pk])).status_code, 404)
        self.client.force_login(criar_usuario(Perfil.TUTOR, 'outro@exemplo.com'))
        visivel = self.exame()
        visivel.arquivo.save('z.pdf', ContentFile(b'%PDF'))
        self.assertEqual(self.client.get(reverse('portal:exame_arquivo', args=[visivel.pk])).status_code, 404)


class AvisoEmailTests(BasePortal):
    """RF20 – e-mail ao tutor quando um registro visível é publicado, sem dados clínicos."""

    def test_aviso_quando_exame_fica_visivel_com_resultado(self):
        with self.captureOnCommitCallbacks(execute=True):
            exame = self.exame(visivel=False)
        self.assertEqual(len(mail.outbox), 0)
        with self.captureOnCommitCallbacks(execute=True):
            exame.visivel_tutor = True
            exame.save()
        self.assertEqual(len(mail.outbox), 1)
        mensagem = mail.outbox[0]
        self.assertEqual(mensagem.to, ['tutor.rex@exemplo.com'])
        self.assertIn('novo registro de Rex', mensagem.subject)
        self.assertIn(f'https://hvu.uema.br/portal/animal/{self.animal.pk}/', mensagem.body)
        self.assertNotIn('Normal', mensagem.body)  # sem resultado no e-mail
        with self.captureOnCommitCallbacks(execute=True):
            exame.save()  # não repete
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(NotificacaoTutor.objects.get().registro, exame)

    def test_procedimento_e_evolucao_visiveis(self):
        with self.captureOnCommitCallbacks(execute=True):
            Procedimento.objects.create(
                consulta=self.consulta,
                tipo=TipoProcedimento.CLINICO,
                nome='Curativo',
                realizado_por=self.vet,
                visivel_tutor=True,
            )
            internacao = internar(Internacao(leito='C-01', motivo='x'), self.consulta, self.vet)
            registrar_evolucao(EvolucaoInternacao(descricao='Ok', visivel_tutor=True), internacao, self.tecnico)
            registrar_evolucao(EvolucaoInternacao(descricao='Interna'), internacao, self.tecnico)
        self.assertEqual(len(mail.outbox), 2)

    def test_sem_email_ou_sem_acesso_ao_portal_nao_avisa(self):
        self.tutor.email = ''
        self.tutor.save()
        self.assertFalse(notificar_tutor(self.exame()))
        self.tutor.email = 'a@b.com'
        self.tutor.usuario = None
        self.tutor.save()
        self.assertFalse(notificar_tutor(self.exame()))
        self.assertEqual(len(mail.outbox), 0)

    def test_falha_de_envio_nao_quebra_o_atendimento(self):
        exame = self.exame()
        with mock.patch('portal.notificacoes.send_mail', side_effect=OSError('smtp fora')), self.assertLogs('portal'):
            self.assertFalse(notificar_tutor(exame))
        self.assertFalse(NotificacaoTutor.objects.exists())  # tentará de novo no próximo salvamento
        self.assertTrue(notificar_tutor(exame))

    def test_aviso_concorrente_nao_duplica(self):
        exame = self.exame()
        with mock.patch(
            'portal.notificacoes.NotificacaoTutor.objects.create', side_effect=__import__('django').db.IntegrityError
        ):
            self.assertFalse(notificar_tutor(exame))
        self.assertEqual(len(mail.outbox), 0)


class SolicitacaoDadosTests(BasePortal):
    """RNF09 – pedido de cópia/correção dos dados pelo titular."""

    def test_fluxo_completo(self):
        url = reverse('portal:meus_dados')
        resposta = self.client.get(url)
        self.assertContains(resposta, '***.')  # CPF mascarado
        self.assertNotContains(resposta, self.tutor.cpf_formatado)
        resposta = self.client.post(
            url, {'tipo': TipoSolicitacao.CORRECAO, 'descricao': 'Meu telefone mudou'}, follow=True
        )
        self.assertContains(resposta, 'Solicitação enviada.')
        solicitacao = SolicitacaoDados.objects.get()
        self.assertEqual((solicitacao.tutor, solicitacao.criada_em), (self.tutor, AGORA))
        self.assertEqual(str(solicitacao), 'Correção de dados · Tutor Rex')

        recepcao = criar_usuario(Perfil.RECEPCAO)
        self.client.force_login(recepcao)
        lista = self.client.get(reverse('portal:solicitacoes'))
        self.assertContains(lista, 'Meu telefone mudou')
        responder = reverse('portal:responder', args=[solicitacao.pk])
        self.assertContains(self.client.get(responder), 'faça a correção no cadastro')
        self.assertIn(
            'resposta', self.client.post(responder, {'status': 'ATENDIDA', 'resposta': ''}).context['form'].errors
        )
        resposta = self.client.post(
            responder, {'status': StatusSolicitacao.ATENDIDA, 'resposta': 'Telefone atualizado.'}
        )
        self.assertRedirects(resposta, reverse('portal:solicitacoes'))
        solicitacao.refresh_from_db()
        self.assertEqual((solicitacao.status, solicitacao.respondida_por), (StatusSolicitacao.ATENDIDA, recepcao))
        self.assertEqual(self.client.get(responder).status_code, 404)  # já respondida
        atendidas = self.client.get(reverse('portal:solicitacoes'), {'status': 'ATENDIDA'})
        self.assertEqual(list(atendidas.context['solicitacoes']), [solicitacao])
        self.assertEqual(
            len(self.client.get(reverse('portal:solicitacoes'), {'status': 'x'}).context['solicitacoes']), 1
        )

        self.client.force_login(self.usuario_tutor)
        self.assertContains(self.client.get(url), 'Telefone atualizado.')


class RepresentacaoTests(BasePortal):
    def test_aviso(self):
        notificar_tutor(self.exame())
        self.assertEqual(str(NotificacaoTutor.objects.get()), 'Aviso a Tutor Rex · 08/12/2026 09:00')
