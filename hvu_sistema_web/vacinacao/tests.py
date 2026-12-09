from datetime import UTC, date, datetime
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from cadastros.models import Animal, Especie, Sexo
from contas.models import Perfil
from triagem.tests import criar_atendimento, criar_usuario

from .models import ResultadoTeste, TesteRapido, Vacinacao

AGORA = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)  # terça, 08/12/2026 09:00 em São Luís
HOJE = date(2026, 12, 8)


class BaseVacinacao(TestCase):
    def setUp(self):
        congelado = mock.patch('django.utils.timezone.now', return_value=AGORA)
        congelado.start()
        self.addCleanup(congelado.stop)
        self.tecnico = criar_usuario(Perfil.TECNICO)
        self.client.force_login(self.tecnico)
        self.animal = criar_atendimento('Rex').animal

    def vacinar(self, animal=None, vacina='V10', aplicacao=date(2025, 12, 1), proxima=None):
        return Vacinacao.objects.create(
            animal=animal or self.animal,
            vacina=vacina,
            lote='L1',
            data_aplicacao=aplicacao,
            proxima_dose=proxima,
            profissional=self.tecnico,
        )


class RegistrarTests(BaseVacinacao):
    def test_registrar_vacina(self):
        url = reverse('vacinacao:vacina_nova', args=[self.animal.pk])
        self.assertEqual(self.client.get(url).context['form']['data_aplicacao'].value(), HOJE)
        dados = {'vacina': 'Antirrábica', 'lote': 'AR-77', 'data_aplicacao': '2026-12-08', 'proxima_dose': '2027-12-08'}
        resposta = self.client.post(url, dados)
        self.assertRedirects(resposta, self.animal.get_absolute_url() + '#vacinas', fetch_redirect_response=False)
        vacinacao = Vacinacao.objects.get()
        self.assertEqual((vacinacao.profissional, vacinacao.proxima_dose), (self.tecnico, date(2027, 12, 8)))
        self.assertEqual(str(vacinacao), 'Antirrábica · Rex · 08/12/2026')
        self.assertTrue(RegistroAuditoria.objects.filter(acao=Acao.CRIACAO, entidade='vacinacao.Vacinacao').exists())
        ficha = self.client.get(self.animal.get_absolute_url())
        self.assertContains(ficha, 'AR-77')
        self.assertContains(ficha, '08/12/2027')

    def test_datas_invalidas(self):
        url = reverse('vacinacao:vacina_nova', args=[self.animal.pk])
        casos = {
            'futuro': {'data_aplicacao': '2026-12-09'},
            'próxima antes': {'data_aplicacao': '2026-12-08', 'proxima_dose': '2026-12-08'},
        }
        for nome, datas in casos.items():
            with self.subTest(nome):
                resposta = self.client.post(url, {'vacina': 'V10', 'lote': 'L', **datas})
                self.assertEqual(resposta.status_code, 200)
                self.assertTrue(resposta.context['form'].errors)
        self.assertFalse(Vacinacao.objects.exists())

    def test_registrar_teste_rapido(self):
        url = reverse('vacinacao:teste_novo', args=[self.animal.pk])
        self.assertContains(self.client.get(url), 'Registrar teste rápido · Rex')
        resposta = self.client.post(url, {'tipo': 'Cinomose', 'resultado': ResultadoTeste.NEGATIVO}, follow=True)
        self.assertContains(resposta, 'Teste Cinomose de Rex: negativo.')
        teste = TesteRapido.objects.get()
        self.assertEqual((teste.data_hora, teste.profissional), (AGORA, self.tecnico))
        self.assertEqual(str(teste), 'Cinomose · Rex · Negativo')
        self.assertContains(resposta, '<strong>Negativo</strong>', html=True)

    def test_perfis(self):
        url = reverse('vacinacao:vacina_nova', args=[self.animal.pk])
        recepcao = criar_usuario(Perfil.RECEPCAO)
        self.client.force_login(recepcao)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertNotContains(self.client.get(self.animal.get_absolute_url()), 'Registrar vacina')
        self.assertEqual(self.client.get(reverse('vacinacao:doses')).status_code, 200)
        self.client.force_login(criar_usuario(Perfil.VETERINARIO))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(criar_usuario(Perfil.TUTOR))
        self.assertEqual(self.client.get(reverse('vacinacao:doses')).status_code, 403)


class DosesAVencerTests(BaseVacinacao):
    def test_lista_vencidas_e_a_vencer_em_7_dias(self):
        mia = Animal.objects.create(tutor=self.animal.tutor, nome='Mia', especie=Especie.FELINA, sexo=Sexo.FEMEA)
        self.vacinar(vacina='V10', proxima=date(2026, 12, 1))  # atrasada 7 dias
        self.vacinar(vacina='Antirrábica', proxima=date(2026, 12, 15))  # limite: 7 dias
        self.vacinar(vacina='Giardia', proxima=date(2026, 12, 16))  # fora do prazo
        self.vacinar(vacina='Leish', proxima=None)  # dose única
        self.vacinar(animal=mia, vacina='V4', proxima=date(2026, 12, 8))  # hoje
        doses = Vacinacao.doses_a_vencer()
        self.assertEqual(
            [(d.animal.nome, d.vacina) for d in doses], [('Rex', 'V10'), ('Mia', 'V4'), ('Rex', 'Antirrábica')]
        )
        resposta = self.client.get(reverse('vacinacao:doses'))
        self.assertContains(resposta, 'Atrasada há 7 dias')
        self.assertContains(resposta, 'Hoje')
        self.assertContains(resposta, 'em 7 dias')
        self.assertContains(resposta, '(98) 98888-7777')

    def test_dose_aplicada_sai_da_lista(self):
        self.vacinar(vacina='V10', aplicacao=date(2025, 12, 1), proxima=date(2026, 12, 1))
        self.vacinar(vacina='v10', aplicacao=date(2026, 12, 5), proxima=date(2027, 12, 5))
        self.assertEqual(list(Vacinacao.doses_a_vencer()), [])

    def test_lista_vazia(self):
        self.assertContains(self.client.get(reverse('vacinacao:doses')), 'Nenhuma dose vencida ou a vencer.')
        self.assertIsNone(self.vacinar().dias_para_proxima_dose)
