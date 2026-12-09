from datetime import UTC, date, datetime
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from contas.models import Perfil
from core.horario import Turno
from triagem.tests import criar_usuario

from .models import Escala, inicio_da_semana

AGORA = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)  # quarta, 09/12/2026
SEGUNDA = date(2026, 12, 7)
SABADO = date(2026, 12, 12)


class BaseEscala(TestCase):
    def setUp(self):
        congelado = mock.patch('django.utils.timezone.now', return_value=AGORA)
        congelado.start()
        self.addCleanup(congelado.stop)
        self.direcao = criar_usuario(Perfil.DIRECAO)
        self.vet = criar_usuario(Perfil.VETERINARIO)
        self.vet.first_name = 'Ana'
        self.vet.save()
        self.client.force_login(self.direcao)

    def escalar(self, profissional, data, turno, **extra):
        return Escala.objects.create(profissional=profissional, data=data, turno=turno, **extra)


class EscalaTests(BaseEscala):
    def test_inicio_da_semana(self):
        self.assertEqual(inicio_da_semana(date(2026, 12, 13)), SEGUNDA)
        self.assertEqual(inicio_da_semana(SEGUNDA), SEGUNDA)

    def test_direcao_monta_a_semana_com_plantao(self):
        url = reverse('escalas:nova')
        form = self.client.get(url, {'data': '2026-12-12', 'turno': Turno.PLANTAO}).context['form']
        self.assertEqual(form.initial['turno'], Turno.PLANTAO)
        dados = {'profissional': self.vet.pk, 'data': '2026-12-12', 'turno': Turno.PLANTAO, 'funcao': 'Internação'}
        resposta = self.client.post(url, {**dados, 'continuar': ''})
        self.assertRedirects(resposta, f'{url}?data=2026-12-12&turno=PLANTAO', fetch_redirect_response=False)
        resposta = self.client.post(url, {**dados, 'data': '2026-12-08', 'turno': Turno.MANHA})
        self.assertRedirects(resposta, reverse('escalas:semana') + '?semana=2026-12-07')
        self.assertEqual(Escala.objects.count(), 2)
        self.assertTrue(RegistroAuditoria.objects.filter(acao=Acao.CRIACAO, entidade='escalas.Escala').exists())

        semana = self.client.get(reverse('escalas:semana'))
        self.assertEqual(semana.context['segunda'], SEGUNDA)
        plantao = next(linha for linha in semana.context['linhas'] if linha['turno'] == Turno.PLANTAO)
        self.assertEqual([len(c['escalas']) for c in plantao['celulas']], [0, 0, 0, 0, 0, 1, 0])
        self.assertContains(semana, 'Internação')

    def test_regras(self):
        url = reverse('escalas:nova')
        casos = {
            'fim de semana fora do plantão (RN04)': (
                {'data': '2026-12-12', 'turno': Turno.MANHA},
                'Aos sábados e domingos só há plantão (RN04).',
            ),
            'duplicado': ({'data': '2026-12-08', 'turno': Turno.TARDE}, 'já está escalado neste dia e turno'),
        }
        self.escalar(self.vet, date(2026, 12, 8), Turno.TARDE)
        for nome, (dados, mensagem) in casos.items():
            with self.subTest(nome):
                self.assertContains(self.client.post(url, {'profissional': self.vet.pk, **dados}), mensagem)
        tutor = criar_usuario(Perfil.TUTOR)
        resposta = self.client.post(url, {'profissional': tutor.pk, 'data': '2026-12-08', 'turno': Turno.MANHA})
        self.assertIn('profissional', resposta.context['form'].errors)
        with self.assertRaises(ValidationError):
            Escala(profissional=self.vet, data=SABADO, turno=Turno.TARDE).full_clean()
        self.assertEqual(Escala.objects.count(), 1)

    def test_remover_e_copiar_semana(self):
        manha = self.escalar(self.vet, date(2026, 11, 30), Turno.MANHA, funcao='Clínica')
        self.escalar(self.vet, date(2026, 12, 5), Turno.PLANTAO)
        self.escalar(self.vet, date(2026, 12, 7), Turno.MANHA)  # já existe na semana de destino
        resposta = self.client.post(reverse('escalas:copiar') + '?semana=2026-12-07', follow=True)
        self.assertContains(resposta, '1 turno(s) copiados da semana anterior.')
        sabado = Escala.objects.get(data=SABADO)
        self.assertEqual(sabado.turno, Turno.PLANTAO)
        self.assertEqual(Escala.objects.get(data=date(2026, 12, 7)).funcao, '')
        resposta = self.client.post(reverse('escalas:remover', args=[manha.pk]))
        self.assertRedirects(resposta, reverse('escalas:semana') + '?semana=2026-11-30')
        self.assertFalse(Escala.objects.filter(pk=manha.pk).exists())

    def test_profissional_ve_sua_escala_mas_nao_edita(self):
        self.escalar(self.vet, date(2026, 12, 8), Turno.MANHA)
        self.escalar(self.direcao, date(2026, 12, 8), Turno.TARDE)
        self.client.force_login(self.vet)
        resposta = self.client.get(reverse('escalas:semana'), {'semana': 'invalida'})
        self.assertEqual(resposta.context['segunda'], SEGUNDA)
        self.assertFalse(resposta.context['pode_gerir'])
        self.assertNotContains(resposta, 'Adicionar à escala')
        self.assertContains(resposta, 'escala--minha')
        minhas = self.client.get(reverse('escalas:semana'), {'semana': '2026-12-10', 'minhas': '1'})
        celulas = [e for linha in minhas.context['linhas'] for c in linha['celulas'] for e in c['escalas']]
        self.assertEqual([e.profissional for e in celulas], [self.vet])
        self.assertEqual(self.client.get(reverse('escalas:nova')).status_code, 403)
        self.assertEqual(self.client.post(reverse('escalas:copiar')).status_code, 403)
        self.client.force_login(criar_usuario(Perfil.TUTOR))
        self.assertEqual(self.client.get(reverse('escalas:semana')).status_code, 403)

    def test_representacao(self):
        self.assertEqual(str(self.escalar(self.vet, SABADO, Turno.PLANTAO)), 'Ana · 12/12/2026 · Plantão')
