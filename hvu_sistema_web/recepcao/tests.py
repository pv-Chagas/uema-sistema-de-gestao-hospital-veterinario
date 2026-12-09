from datetime import UTC, date, datetime, time, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from auditoria.models import Acao, RegistroAuditoria
from cadastros.models import Animal, Especie, Sexo, Tutor
from contas.models import Perfil
from core import horario
from core.horario import Turno, combinar

from .models import Agendamento, Atendimento, StatusAgendamento, StatusAtendimento
from .servicos import RegraRecepcaoError, registrar_chegada, salvar_agendamento

Usuario = get_user_model()
SENHA = 'Senha-Segura-123'

# "Agora" fixo: terça-feira, 08/12/2026, 09:00 em São Luís (12:00 UTC)
AGORA = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
HOJE = date(2026, 12, 8)
QUARTA = date(2026, 12, 9)
SABADO = date(2026, 12, 12)


def congelar(momento=AGORA):
    return mock.patch('django.utils.timezone.now', return_value=momento)


def criar_usuario(perfil, email=None, **extra):
    return Usuario.objects.create_user(
        email or f'{perfil.lower()}@hvu.uema.br', SENHA, first_name=perfil.title(), perfil=perfil, **extra
    )


def criar_animal(nome='Rex', cpf='52998224725', tutor=None):
    if tutor is None:
        tutor = Tutor(nome=f'Tutor de {nome}', cpf=cpf, telefone='98988887777', endereco='Rua A')
        tutor.registrar_consentimento()
        tutor.save()
    return Animal.objects.create(tutor=tutor, nome=nome, especie=Especie.CANINA, sexo=Sexo.MACHO)


def agendar(animal, veterinario, data, hora, **extra):
    return Agendamento.objects.create(animal=animal, veterinario=veterinario, data_hora=combinar(data, hora), **extra)


class HorarioTests(SimpleTestCase):
    """RN01, RN04, RN18."""

    def test_horarios_do_dia(self):
        horarios = horario.horarios_do_dia()
        self.assertEqual((horarios[0], horarios[-1], len(horarios)), (time(7, 30), time(16, 30), 19))

    def test_turnos(self):
        casos = [
            (combinar(HOJE, time(8, 0)), Turno.MANHA),
            (combinar(HOJE, time(11, 59)), Turno.MANHA),
            (combinar(HOJE, time(12, 0)), Turno.TARDE),
            (combinar(HOJE, time(16, 59)), Turno.TARDE),
            (combinar(HOJE, time(17, 0)), Turno.PLANTAO),
            (combinar(HOJE, time(7, 0)), Turno.PLANTAO),
            (combinar(SABADO, time(9, 0)), Turno.PLANTAO),
        ]
        for momento, esperado in casos:
            with self.subTest(momento=momento):
                self.assertEqual(horario.turno_do_momento(momento), esperado)

    def test_intervalo_do_dia_respeita_fuso_local(self):
        inicio, fim = horario.intervalo_do_dia(HOJE)
        self.assertEqual(inicio, datetime(2026, 12, 8, 3, 0, tzinfo=UTC))
        self.assertEqual(fim - inicio, timedelta(days=1))


class BaseRecepcao(TestCase):
    def setUp(self):
        self.congelado = congelar()
        self.congelado.start()
        self.addCleanup(self.congelado.stop)
        self.recepcao = criar_usuario(Perfil.RECEPCAO)
        self.vet = criar_usuario(Perfil.VETERINARIO, 'vet@hvu.uema.br')
        self.vet2 = criar_usuario(Perfil.VETERINARIO, 'vet2@hvu.uema.br')
        self.animal = criar_animal()
        self.client.force_login(self.recepcao)


class AgendarTests(BaseRecepcao):
    """RF06 / UC02."""

    def postar(self, animal=None, **dados):
        base = {'data': QUARTA.isoformat(), 'horario': '08:00', 'veterinario': self.vet.pk, 'observacao': ''}
        url = reverse('recepcao:agendamento_novo', args=[(animal or self.animal).pk])
        return self.client.post(url, {**base, **dados})

    def test_agenda_consulta(self):
        resposta = self.postar(observacao='Retorno')
        agendamento = Agendamento.objects.get()
        self.assertRedirects(resposta, f'{reverse("recepcao:agenda")}?data=2026-12-09&veterinario={self.vet.pk}')
        self.assertEqual(agendamento.data_hora, combinar(QUARTA, time(8, 0)))
        self.assertEqual((agendamento.turno, agendamento.status), (Turno.MANHA, StatusAgendamento.AGENDADO))

    def test_turno_da_tarde(self):
        self.postar(horario='14:30')
        self.assertEqual(Agendamento.objects.get().turno, Turno.TARDE)

    def test_fim_de_semana_e_data_passada_recusados(self):
        self.assertIn('data', self.postar(data=SABADO.isoformat()).context['form'].errors)
        self.assertIn('data', self.postar(data='2026-12-07').context['form'].errors)
        self.assertFalse(Agendamento.objects.exists())

    def test_horario_ja_passado_hoje(self):
        resposta = self.postar(data=HOJE.isoformat(), horario='08:30')
        self.assertEqual(resposta.context['form'].errors['horario'], ['Este horário já passou.'])
        self.postar(data=HOJE.isoformat(), horario='09:30')
        self.assertEqual(Agendamento.objects.count(), 1)

    def test_horario_fora_do_expediente(self):
        for hora in ('07:00', '07:15', '17:00', '16:45'):
            with self.subTest(hora=hora):
                self.assertIn('horario', self.postar(horario=hora).context['form'].errors)

    def test_mesmo_veterinario_mesmo_horario_recusado(self):
        agendar(criar_animal('Mia', '11144477735'), self.vet, QUARTA, time(8, 0))
        resposta = self.postar()
        self.assertIn('já tem consulta às 08:00 (Mia)', resposta.context['form'].errors['horario'][0])
        self.assertEqual(Agendamento.objects.count(), 1)

    def test_outro_veterinario_ou_agendamento_cancelado_nao_conflitam(self):
        agendar(criar_animal('Mia', '11144477735'), self.vet, QUARTA, time(8, 0), status=StatusAgendamento.CANCELADO)
        agendar(criar_animal('Bob', '39053344705'), self.vet2, QUARTA, time(8, 0))
        self.postar()
        self.assertEqual(Agendamento.objects.filter(veterinario=self.vet, status='AGENDADO').count(), 1)

    def test_servico_bloqueia_conflito_mesmo_sem_formulario(self):
        agendar(self.animal, self.vet, QUARTA, time(10, 0))
        novo = Agendamento(animal=criar_animal('Mia', '11144477735'), veterinario=self.vet)
        novo.data_hora = combinar(QUARTA, time(10, 0))
        with self.assertRaises(RegraRecepcaoError):
            salvar_agendamento(novo)

    def test_conflito_detectado_no_salvamento_volta_ao_formulario(self):
        with mock.patch('recepcao.views.salvar_agendamento', side_effect=RegraRecepcaoError('Horário tomado.')):
            resposta = self.postar()
        self.assertEqual(resposta.context['form'].errors['horario'], ['Horário tomado.'])

    def test_veterinario_inativo_nao_aparece(self):
        self.vet2.is_active = False
        self.vet2.save()
        resposta = self.client.get(reverse('recepcao:agendamento_novo', args=[self.animal.pk]))
        self.assertEqual(list(resposta.context['form'].fields['veterinario'].queryset), [self.vet])

    def test_horarios_ocupados(self):
        agendar(self.animal, self.vet, QUARTA, time(8, 0))
        agendar(self.animal, self.vet, QUARTA, time(9, 0), status=StatusAgendamento.CANCELADO)
        url = reverse('recepcao:horarios_ocupados')
        resposta = self.client.get(url, {'data': QUARTA.isoformat(), 'veterinario': self.vet.pk})
        self.assertEqual(resposta.json(), {'ocupados': ['08:00']})
        self.assertEqual(self.client.get(url).json(), {'ocupados': []})
        ag = Agendamento.objects.get(status='AGENDADO')
        resposta = self.client.get(url, {'data': QUARTA.isoformat(), 'veterinario': self.vet.pk, 'ignorar': ag.pk})
        self.assertEqual(resposta.json(), {'ocupados': []})

    def test_escolher_animal(self):
        url = reverse('recepcao:agendamento_escolher')
        self.assertEqual(len(self.client.get(url).context['animais']), 0)
        resposta = self.client.get(url, {'q': 'rex'})
        self.assertEqual(list(resposta.context['animais']), [self.animal])
        self.assertContains(resposta, reverse('recepcao:agendamento_novo', args=[self.animal.pk]))
        resposta = self.client.get(reverse('recepcao:chegada_escolher'), {'q': '52998'})
        self.assertContains(resposta, reverse('recepcao:chegada', args=[self.animal.pk]))


class RemarcarCancelarTests(BaseRecepcao):
    def setUp(self):
        super().setUp()
        self.agendamento = agendar(self.animal, self.vet, QUARTA, time(8, 0))

    def test_remarcar(self):
        url = reverse('recepcao:agendamento_remarcar', args=[self.agendamento.pk])
        resposta = self.client.get(url)
        self.assertEqual((resposta.context['form'].initial['horario']), '08:00')
        dados = {'data': '2026-12-10', 'horario': '13:00', 'veterinario': self.vet2.pk, 'observacao': ''}
        self.client.post(url, dados)
        self.agendamento.refresh_from_db()
        self.assertEqual(self.agendamento.data_hora, combinar(date(2026, 12, 10), time(13, 0)))
        self.assertEqual((self.agendamento.veterinario, self.agendamento.turno), (self.vet2, Turno.TARDE))

    def test_remarcar_mantendo_o_horario_nao_conflita_consigo(self):
        url = reverse('recepcao:agendamento_remarcar', args=[self.agendamento.pk])
        dados = {'data': QUARTA.isoformat(), 'horario': '08:00', 'veterinario': self.vet.pk, 'observacao': 'Jejum'}
        self.client.post(url, dados)
        self.agendamento.refresh_from_db()
        self.assertEqual(self.agendamento.observacao, 'Jejum')

    def test_cancelar_exige_motivo(self):
        url = reverse('recepcao:agendamento_cancelar', args=[self.agendamento.pk])
        self.assertIn('motivo', self.client.post(url, {'motivo': ''}).context['form'].errors)
        self.client.post(url, {'motivo': 'Tutor desistiu'})
        self.agendamento.refresh_from_db()
        self.assertEqual(
            (self.agendamento.status, self.agendamento.motivo_cancelamento),
            (StatusAgendamento.CANCELADO, 'Tutor desistiu'),
        )

    def test_cancelado_nao_pode_ser_remarcado_nem_cancelado_de_novo(self):
        self.agendamento.status = StatusAgendamento.CANCELADO
        self.agendamento.save()
        self.assertEqual(
            self.client.get(reverse('recepcao:agendamento_remarcar', args=[self.agendamento.pk])).status_code, 404
        )
        url = reverse('recepcao:agendamento_cancelar', args=[self.agendamento.pk])
        self.assertContains(self.client.get(url), 'já está cancelado')
        resposta = self.client.post(url, {'motivo': 'x'}, follow=True)
        self.assertContains(resposta, 'Só é possível cancelar agendamentos em aberto.')


class AgendaTests(BaseRecepcao):
    def setUp(self):
        super().setUp()
        self.do_vet = agendar(self.animal, self.vet, HOJE, time(10, 0))
        self.do_vet2 = agendar(criar_animal('Mia', '11144477735'), self.vet2, HOJE, time(10, 0))
        self.amanha = agendar(self.animal, self.vet, QUARTA, time(10, 0))

    def ids(self, **params):
        resposta = self.client.get(reverse('recepcao:agenda'), params)
        return {a.pk for a in resposta.context['agendamentos']}

    def test_agenda_do_dia_e_filtros(self):
        self.assertEqual(self.ids(), {self.do_vet.pk, self.do_vet2.pk})
        self.assertEqual(self.ids(data=QUARTA.isoformat()), {self.amanha.pk})
        self.assertEqual(self.ids(veterinario=self.vet2.pk), {self.do_vet2.pk})

    def test_veterinario_ve_a_propria_agenda_por_padrao_e_nao_edita(self):
        self.client.force_login(self.vet)
        resposta = self.client.get(reverse('recepcao:agenda'))
        self.assertEqual({a.pk for a in resposta.context['agendamentos']}, {self.do_vet.pk})
        self.assertNotContains(resposta, 'Remarcar')
        self.assertEqual(self.ids(veterinario=''), {self.do_vet.pk, self.do_vet2.pk})
        self.assertEqual(self.client.get(reverse('recepcao:agendamento_escolher')).status_code, 403)
        self.assertEqual(self.client.get(reverse('recepcao:painel')).status_code, 403)

    def test_outros_perfis_sem_acesso(self):
        for perfil in (Perfil.TECNICO, Perfil.TUTOR, Perfil.DIRECAO):
            with self.subTest(perfil=perfil):
                self.client.force_login(criar_usuario(perfil))
                self.assertEqual(self.client.get(reverse('recepcao:agenda')).status_code, 403)


class ChegadaTests(BaseRecepcao):
    """RF07 / UC03."""

    def chegar(self, animal=None, **dados):
        return self.client.post(reverse('recepcao:chegada', args=[(animal or self.animal).pk]), dados, follow=True)

    def test_chegada_de_agendamento_do_dia(self):
        agendamento = agendar(self.animal, self.vet, HOJE, time(9, 30))
        resposta = self.chegar(agendamento=agendamento.pk)
        self.assertContains(resposta, 'Chegada de Rex registrada às 09:00. Aguardando triagem.')
        atendimento = Atendimento.objects.get()
        agendamento.refresh_from_db()
        self.assertEqual(agendamento.status, StatusAgendamento.COMPARECEU)
        self.assertEqual(atendimento.agendamento, agendamento)
        self.assertEqual(atendimento.data_hora_chegada, AGORA)
        self.assertEqual((atendimento.status, atendimento.turno), (StatusAtendimento.AGUARDANDO_TRIAGEM, Turno.MANHA))

    def test_chegada_espontanea(self):
        self.chegar(observacao='Vômito desde ontem')
        atendimento = Atendimento.objects.get()
        self.assertIsNone(atendimento.agendamento)
        self.assertEqual(atendimento.observacao, 'Vômito desde ontem')

    def test_nao_abre_dois_atendimentos_para_o_mesmo_animal(self):
        self.chegar()
        resposta = self.chegar()
        self.assertContains(resposta, 'Rex já tem um atendimento em aberto.')
        self.assertEqual(Atendimento.objects.count(), 1)
        Atendimento.objects.update(status=StatusAtendimento.FINALIZADO)
        self.chegar()
        self.assertEqual(Atendimento.objects.count(), 2)

    def test_agendamento_de_outro_dia_ou_de_outro_animal(self):
        amanha = agendar(self.animal, self.vet, QUARTA, time(9, 0))
        self.assertContains(self.chegar(agendamento=amanha.pk), 'agendamentos do dia')
        outro = agendar(criar_animal('Mia', '11144477735'), self.vet, HOJE, time(9, 30))
        self.assertContains(self.chegar(agendamento=outro.pk), 'é de outro animal')
        outro.status = StatusAgendamento.CANCELADO
        outro.save()
        self.assertContains(self.chegar(outro.animal, agendamento=outro.pk), 'não está mais em aberto')
        self.assertFalse(Atendimento.objects.exists())

    def test_aviso_fora_do_horario(self):
        with congelar(datetime(2026, 12, 12, 13, 0, tzinfo=UTC)):  # sábado
            self.client.force_login(self.recepcao)  # a sessão de terça já teria expirado (30 min – RNF07)
            resposta = self.chegar()
        self.assertContains(resposta, 'Chegada fora do horário de atendimento ao público')
        self.assertEqual(Atendimento.objects.get().turno, Turno.PLANTAO)

    def test_chegada_exige_post_e_perfil(self):
        url = reverse('recepcao:chegada', args=[self.animal.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.force_login(self.vet)
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_agendamento_invalido_no_formulario(self):
        url = reverse('recepcao:chegada', args=[self.animal.pk])
        self.assertEqual(self.client.post(url, {'agendamento': 'abc'}).status_code, 404)
        self.assertEqual(self.client.post(url, {'agendamento': 9999}).status_code, 404)

    def test_servico_direto(self):
        atendimento = registrar_chegada(self.animal)
        self.assertTrue(atendimento.em_aberto)
        self.assertEqual(Atendimento.em_aberto_do_animal(self.animal), atendimento)

    def test_chegada_auditada(self):
        self.chegar()
        registro = RegistroAuditoria.objects.get(acao=Acao.CRIACAO, entidade='recepcao.Atendimento')
        self.assertEqual(registro.usuario, self.recepcao)


class PainelTests(BaseRecepcao):
    def test_painel_do_dia(self):
        hoje = agendar(self.animal, self.vet, HOJE, time(10, 0))
        agendar(self.animal, self.vet, QUARTA, time(10, 0))
        mia = criar_animal('Mia', '11144477735')
        registrar_chegada(mia)
        resposta = self.client.get(reverse('recepcao:painel'))
        self.assertEqual(list(resposta.context['agendamentos']), [hoje])
        self.assertEqual([a.animal for a in resposta.context['atendimentos']], [mia])
        self.assertContains(resposta, 'Aguardando triagem')
        self.assertContains(resposta, 'Espontânea')

    def test_ficha_do_animal_mostra_acoes_e_proximas_consultas(self):
        agendar(self.animal, self.vet, QUARTA, time(10, 0))
        url = reverse('cadastros:animal_detalhe', args=[self.animal.pk])
        resposta = self.client.get(url)
        self.assertContains(resposta, reverse('recepcao:agendamento_novo', args=[self.animal.pk]))
        self.assertContains(resposta, '09/12/2026 10:00')
        registrar_chegada(self.animal)
        resposta = self.client.get(url)
        self.assertContains(resposta, 'Atendimento em aberto desde')
        self.assertNotContains(resposta, 'Registrar chegada</button>')
        self.client.force_login(self.vet)
        self.assertNotContains(self.client.get(url), 'Agendar consulta')

    def test_representacoes(self):
        agendamento = agendar(self.animal, self.vet, QUARTA, time(10, 0))
        self.assertEqual(str(agendamento), 'Rex · 09/12/2026 10:00')
        self.assertEqual(agendamento.fim, combinar(QUARTA, time(10, 30)))
        self.assertIn('Rex · chegada', str(registrar_chegada(self.animal)))
