import shutil
import tempfile
from datetime import UTC, datetime, timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from contas.models import Perfil
from recepcao.models import Atendimento, StatusAtendimento
from triagem.models import Gravidade
from triagem.tests import criar_atendimento, criar_usuario, triar

from .models import CategoriaExame, Consulta, Exame, Procedimento, TipoProcedimento
from .servicos import RegraClinicaError, chamar_proximo, finalizar_consulta, iniciar_consulta

AGORA = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
PDF = b'%PDF-1.4\n%fake\n'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 32
MEDIA_TEMP = tempfile.mkdtemp(prefix='hvu-testes-')


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class BaseClinico(TestCase):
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
        self.client.force_login(self.vet)

    def na_fila(self, nome, gravidade=Gravidade.URGENTE, minutos_atras=0, indice=0):
        atendimento = criar_atendimento(nome, minutos_atras=minutos_atras, indice=indice)
        triar(atendimento, gravidade, self.tecnico)
        atendimento.refresh_from_db()
        return atendimento


class FluxoAtendimentoTests(BaseClinico):
    """Fila → consulta → finalização (UC07 · RF10)."""

    def test_chamar_proximo_respeita_a_prioridade(self):
        self.na_fila('Mia', Gravidade.NAO_URGENTE, minutos_atras=40, indice=0)
        self.na_fila('Rex', Gravidade.EMERGENCIA, minutos_atras=5, indice=1)
        resposta = self.client.post(reverse('clinico:chamar_proximo'))
        consulta = Consulta.objects.get()
        self.assertRedirects(resposta, reverse('clinico:consulta', args=[consulta.pk]))
        self.assertEqual(consulta.animal.nome, 'Rex')
        self.assertEqual(consulta.veterinario, self.vet)
        self.assertEqual(consulta.atendimento.status, StatusAtendimento.EM_ATENDIMENTO)

    def test_chamar_com_fila_vazia(self):
        resposta = self.client.post(reverse('clinico:chamar_proximo'), follow=True)
        self.assertContains(resposta, 'Não há animais na fila.')

    def test_chamar_pula_quem_outro_veterinario_ja_chamou(self):
        primeiro = self.na_fila('Rex', Gravidade.EMERGENCIA, indice=0)
        self.na_fila('Mia', Gravidade.URGENTE, indice=1)
        real = iniciar_consulta

        def concorrente(atendimento, veterinario):
            if atendimento.pk == primeiro.pk:
                Atendimento.objects.filter(pk=primeiro.pk).update(status=StatusAtendimento.EM_ATENDIMENTO)
            return real(atendimento, veterinario)

        with mock.patch('clinico.servicos.iniciar_consulta', side_effect=concorrente):
            consulta = chamar_proximo(self.vet)
        self.assertEqual(consulta.animal.nome, 'Mia')

    def test_atender_animal_especifico(self):
        self.na_fila('Rex', Gravidade.EMERGENCIA, indice=0)
        mia = self.na_fila('Mia', Gravidade.NAO_URGENTE, indice=1)
        self.client.post(reverse('clinico:atender', args=[mia.pk]))
        self.assertEqual(Consulta.objects.get().animal.nome, 'Mia')
        resposta = self.client.post(reverse('clinico:atender', args=[mia.pk]), follow=True)
        self.assertContains(resposta, 'Mia não está mais na fila.')

    def test_sem_triagem_nao_pode_ser_atendido(self):
        atendimento = criar_atendimento('Bob')
        with self.assertRaises(RegraClinicaError):
            iniciar_consulta(atendimento, self.vet)

    def test_consultorio_lista_fila_e_consultas_em_andamento(self):
        self.na_fila('Rex', indice=0)
        iniciar_consulta(self.na_fila('Mia', indice=1), self.vet)
        resposta = self.client.get(reverse('clinico:consultorio'))
        self.assertEqual([a.animal.nome for a in resposta.context['fila']], ['Rex'])
        self.assertEqual([c.animal.nome for c in resposta.context['em_andamento']], ['Mia'])

    def test_registrar_e_finalizar(self):
        consulta = iniciar_consulta(self.na_fila('Rex'), self.vet)
        url = reverse('clinico:consulta', args=[consulta.pk])
        dados = {'anamnese': 'Vômitos', 'exame_fisico': 'Desidratado 5%', 'diagnostico': '', 'conduta': ''}
        self.assertRedirects(self.client.post(url, {**dados, 'salvar': ''}), url)
        resposta = self.client.post(url, {**dados, 'finalizar': ''}, follow=True)
        self.assertContains(resposta, 'Preencha diagnóstico e conduta antes de finalizar.')
        consulta.refresh_from_db()
        self.assertFalse(consulta.finalizada)
        self.assertEqual(consulta.anamnese, 'Vômitos')

        dados.update(diagnostico='Gastroenterite', conduta='Fluidoterapia e dieta')
        self.assertRedirects(self.client.post(url, {**dados, 'finalizar': ''}), reverse('clinico:consultorio'))
        consulta.refresh_from_db()
        self.assertEqual(consulta.finalizada_em, AGORA)
        self.assertEqual(consulta.atendimento.status, StatusAtendimento.FINALIZADO)
        with self.assertRaises(RegraClinicaError):
            finalizar_consulta(consulta)

    def test_consulta_finalizada_e_de_outro_vet_e_somente_leitura(self):
        consulta = iniciar_consulta(self.na_fila('Rex'), self.vet)
        url = reverse('clinico:consulta', args=[consulta.pk])
        outro = criar_usuario(Perfil.VETERINARIO, 'outro@hvu.uema.br')
        self.client.force_login(outro)
        resposta = self.client.get(url)
        self.assertFalse(resposta.context['pode_editar'])
        self.assertNotContains(resposta, 'Salvar e finalizar')
        self.assertEqual(self.client.post(url, {'diagnostico': 'x'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('clinico:exame_novo', args=[consulta.pk])).status_code, 403)

        Consulta.objects.filter(pk=consulta.pk).update(finalizada_em=AGORA)
        self.client.force_login(self.vet)
        self.assertEqual(self.client.post(url, {'diagnostico': 'x'}).status_code, 403)

    def test_acesso_a_consulta_auditado(self):
        consulta = iniciar_consulta(self.na_fila('Rex'), self.vet)
        self.client.get(reverse('clinico:consulta', args=[consulta.pk]))
        self.assertTrue(
            RegistroAuditoria.objects.filter(acao=Acao.ACESSO, entidade='clinico.Consulta', usuario=self.vet).exists()
        )

    def test_perfis(self):
        consulta = iniciar_consulta(self.na_fila('Rex'), self.vet)
        self.client.force_login(self.tecnico)
        self.assertEqual(self.client.get(reverse('clinico:consultorio')).status_code, 403)
        self.assertEqual(self.client.get(reverse('clinico:consulta', args=[consulta.pk])).status_code, 200)
        for perfil in (Perfil.RECEPCAO, Perfil.TUTOR):
            with self.subTest(perfil=perfil):
                self.client.force_login(criar_usuario(perfil))
                self.assertEqual(self.client.get(reverse('clinico:consulta', args=[consulta.pk])).status_code, 403)

    def test_representacao(self):
        consulta = iniciar_consulta(self.na_fila('Rex'), self.vet)
        self.assertEqual(str(consulta), 'Consulta de Rex · 08/12/2026 09:00')


class ExamesTests(BaseClinico):
    """UC08 · RF11."""

    def setUp(self):
        super().setUp()
        self.consulta = iniciar_consulta(self.na_fila('Rex'), self.vet)

    def solicitar(self):
        return Exame.objects.create(consulta=self.consulta, categoria=CategoriaExame.LABORATORIAL, tipo='Hemograma')

    def test_solicitar_exame(self):
        url = reverse('clinico:exame_novo', args=[self.consulta.pk])
        dados = {'categoria': CategoriaExame.IMAGEM, 'tipo': 'Raio-X de tórax', 'indicacao': 'Tosse'}
        resposta = self.client.post(url, dados)
        self.assertRedirects(
            resposta, reverse('clinico:consulta', args=[self.consulta.pk]) + '#exames', fetch_redirect_response=False
        )
        exame = Exame.objects.get()
        self.assertTrue(exame.pendente)
        self.assertEqual(str(exame), 'Raio-X de tórax · Rex')

    def test_resultado_com_pdf_pelo_tecnico_apos_finalizar(self):
        exame = self.solicitar()
        Consulta.objects.filter(pk=self.consulta.pk).update(finalizada_em=AGORA)
        self.client.force_login(self.tecnico)
        self.assertContains(self.client.get(reverse('clinico:exames_pendentes')), 'Hemograma')
        arquivo = SimpleUploadedFile('Rex Silva hemograma.pdf', PDF, content_type='application/pdf')
        resposta = self.client.post(
            reverse('clinico:exame_resultado', args=[exame.pk]),
            {'resultado': '', 'arquivo': arquivo, 'visivel_tutor': 'on'},
        )
        self.assertEqual(resposta.status_code, 302)
        exame.refresh_from_db()
        self.assertFalse(exame.pendente)
        self.assertEqual((exame.resultado_por, exame.data_resultado), (self.tecnico, AGORA))
        self.assertTrue(exame.visivel_tutor)
        self.assertNotIn('Rex', exame.arquivo.name)  # nome aleatório (LGPD)
        self.assertTrue(exame.arquivo.name.startswith('exames/2026/12/') and exame.arquivo.name.endswith('.pdf'))

        download = self.client.get(reverse('clinico:exame_arquivo', args=[exame.pk]))
        self.assertEqual(b''.join(download.streaming_content), PDF)
        self.assertIn('attachment', download['Content-Disposition'])
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                acao=Acao.ACESSO, entidade='clinico.Exame', objeto_id=str(exame.pk)
            ).exists()
        )

    def test_correcao_mantem_data_do_primeiro_resultado(self):
        exame = self.solicitar()
        url = reverse('clinico:exame_resultado', args=[exame.pk])
        self.client.post(url, {'resultado': 'Leucocitose'})
        outro_momento = AGORA + timedelta(hours=1)
        with mock.patch('django.utils.timezone.now', return_value=outro_momento):
            self.client.force_login(self.vet)
            self.client.post(url, {'resultado': 'Leucocitose discreta'})
        exame.refresh_from_db()
        self.assertEqual((exame.resultado, exame.data_resultado), ('Leucocitose discreta', AGORA))

    def test_imagem_abre_no_navegador(self):
        exame = self.solicitar()
        self.client.post(
            reverse('clinico:exame_resultado', args=[exame.pk]),
            {'arquivo': SimpleUploadedFile('rx.png', PNG, content_type='image/png')},
        )
        download = self.client.get(reverse('clinico:exame_arquivo', args=[exame.pk]))
        self.assertIn('inline', download['Content-Disposition'])

    def test_validacao_do_resultado_e_do_anexo(self):
        exame = self.solicitar()
        url = reverse('clinico:exame_resultado', args=[exame.pk])
        casos = {
            'vazio': ({'resultado': ' '}, 'Informe o resultado em texto ou anexe o arquivo do exame.'),
            'extensão': ({'arquivo': SimpleUploadedFile('x.exe', PDF)}, 'Envie um arquivo PDF, JPG ou PNG.'),
            'conteúdo': ({'arquivo': SimpleUploadedFile('x.pdf', b'MZ\x90\x00')}, 'não corresponde a um PDF'),
        }
        for nome, (dados, mensagem) in casos.items():
            with self.subTest(nome):
                self.assertContains(self.client.post(url, dados), mensagem)
        with self.settings(HVU_TAMANHO_MAXIMO_ANEXO_MB=0):
            self.assertContains(self.client.post(url, {'arquivo': SimpleUploadedFile('x.pdf', PDF)}), 'no máximo 0 MB')
        exame.refresh_from_db()
        self.assertTrue(exame.pendente)

    def test_download_sem_anexo_ou_arquivo_perdido(self):
        exame = self.solicitar()
        self.assertEqual(self.client.get(reverse('clinico:exame_arquivo', args=[exame.pk])).status_code, 404)
        Exame.objects.filter(pk=exame.pk).update(arquivo='exames/nao-existe.pdf')
        self.assertEqual(self.client.get(reverse('clinico:exame_arquivo', args=[exame.pk])).status_code, 404)

    def test_recepcao_nao_baixa_anexo(self):
        exame = self.solicitar()
        self.client.force_login(criar_usuario(Perfil.RECEPCAO))
        self.assertEqual(self.client.get(reverse('clinico:exame_arquivo', args=[exame.pk])).status_code, 403)


class ProcedimentosTests(BaseClinico):
    """UC09 · RF12."""

    def test_registrar_procedimento(self):
        consulta = iniciar_consulta(self.na_fila('Rex'), self.vet)
        url = reverse('clinico:procedimento_novo', args=[consulta.pk])
        self.assertContains(self.client.get(url), 'Registrar procedimento · Rex')
        self.client.post(url, {'tipo': TipoProcedimento.CIRURGICO, 'nome': 'Sutura', 'descricao': 'Pata dianteira'})
        procedimento = Procedimento.objects.get()
        self.assertEqual((procedimento.realizado_por, procedimento.consulta), (self.vet, consulta))
        self.assertFalse(procedimento.visivel_tutor)
        self.assertEqual(str(procedimento), 'Sutura · Rex')
        self.assertContains(self.client.get(reverse('clinico:consulta', args=[consulta.pk])), 'Pata dianteira')


class ProntuarioTests(BaseClinico):
    def test_historico_do_animal(self):
        atendimento = self.na_fila('Rex', Gravidade.EMERGENCIA)
        consulta = iniciar_consulta(atendimento, self.vet)
        consulta.diagnostico, consulta.conduta = 'Fratura', 'Imobilização'
        consulta.save()
        finalizar_consulta(consulta)
        Exame.objects.create(consulta=consulta, categoria=CategoriaExame.IMAGEM, tipo='Raio-X')
        Procedimento.objects.create(
            consulta=consulta, tipo=TipoProcedimento.CLINICO, nome='Tala', realizado_por=self.vet
        )
        animal = atendimento.animal

        ficha = self.client.get(reverse('cadastros:animal_detalhe', args=[animal.pk]))
        self.assertContains(ficha, reverse('clinico:prontuario', args=[animal.pk]))
        resposta = self.client.get(reverse('clinico:prontuario', args=[animal.pk]))
        for texto in ('Emergência', 'Fratura', 'Imobilização', 'Raio-X (pendente)', 'Tala', 'Finalizado'):
            self.assertContains(resposta, texto)
        self.assertTrue(RegistroAuditoria.objects.filter(acao=Acao.ACESSO, entidade='cadastros.Animal').exists())

    def test_recepcao_nao_ve_prontuario(self):
        animal = self.na_fila('Rex').animal
        self.client.force_login(criar_usuario(Perfil.RECEPCAO))
        self.assertNotContains(self.client.get(reverse('cadastros:animal_detalhe', args=[animal.pk])), 'Ver prontuário')
        self.assertEqual(self.client.get(reverse('clinico:prontuario', args=[animal.pk])).status_code, 403)
