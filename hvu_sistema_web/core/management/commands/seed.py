"""Popula o banco com dados fictícios de todos os módulos, para testes e demonstração.

Uso:
    python manage.py seed                       # senha padrão Hvu@Teste2026, 60 animais, 30 dias de histórico
    python manage.py seed --senha 'Outra-Senha-123' --animais 120 --dias 60

Cria, de forma reprodutível (mesmos dados a cada banco limpo):
- usuários de todos os perfis: <perfil>@demo.hvu, <perfil>2@demo.hvu…;
- tutores (com consentimento LGPD) e animais de várias espécies; alguns tutores com acesso ao portal;
- histórico dos dias úteis anteriores: chegada, triagem, consulta, exames, procedimentos e internações
  com evoluções duas vezes por dia (inclusive fins de semana) e alta;
- o dia de hoje em andamento: finalizados, em consulta, na fila e aguardando triagem;
- agenda dos próximos dias úteis, vacinas (com doses atrasadas e a vencer), testes rápidos,
  escala de 4 semanas, pedidos LGPD dos tutores e pedidos de dados para pesquisa.

Rodar de novo não duplica nada. Para recriar do zero: ``python manage.py flush`` (apaga TUDO) e o seed.
"""

import random
from datetime import time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.signals import post_save
from django.utils import timezone

from cadastros.models import Animal, Especie, Sexo, Tutor
from clinico.models import CategoriaExame, Consulta, Exame, Procedimento, TipoProcedimento
from contas.models import Perfil, Profissional, Usuario
from core.horario import Turno, combinar, dia_util, horarios_do_dia, turno_do_horario
from escalas.models import Escala, inicio_da_semana
from internacao.models import EvolucaoInternacao, Internacao
from pesquisa.models import SolicitacaoExportacao, StatusExportacao
from portal.models import SolicitacaoDados, StatusSolicitacao, TipoSolicitacao
from recepcao.models import Agendamento, Atendimento, StatusAgendamento, StatusAtendimento
from triagem.models import Gravidade, Triagem
from vacinacao.models import ResultadoTeste, TesteRapido, Vacinacao

DOMINIO = 'demo.hvu'
SENHA_PADRAO = 'Hvu@Teste2026'

QUANTIDADE_POR_PERFIL = {
    Perfil.RECEPCAO: 2,
    Perfil.TECNICO: 3,
    Perfil.VETERINARIO: 4,
    Perfil.PROFESSOR: 1,
    Perfil.ESTUDANTE: 2,
    Perfil.DIRECAO: 1,
    Perfil.ADMINISTRADOR: 1,
    Perfil.TUTOR: 3,
}
PERFIS_COM_MATRICULA = (Perfil.RECEPCAO, Perfil.TECNICO, Perfil.VETERINARIO, Perfil.PROFESSOR, Perfil.DIRECAO)

NOMES = [
    'Ana', 'Bruno', 'Carla', 'Diego', 'Elisa', 'Fábio', 'Gabriela', 'Hugo', 'Isabela', 'João', 'Karla', 'Lucas',
    'Mariana', 'Natália', 'Otávio', 'Paula', 'Rafael', 'Sabrina', 'Thiago', 'Vanessa', 'Wesley', 'Yasmin',
]  # fmt: skip
SOBRENOMES = [
    'Silva', 'Souza', 'Costa', 'Pereira', 'Lima', 'Araújo', 'Ribeiro', 'Carvalho', 'Ferreira', 'Almeida',
    'Nascimento', 'Mendes', 'Barbosa', 'Rocha', 'Castro', 'Moraes',
]  # fmt: skip
BAIRROS = ['Cohama', 'Renascença', 'Calhau', 'Turu', 'Cohab', 'Centro', 'Vinhais', 'Anil', 'São Francisco']
NOMES_ANIMAIS = [
    'Rex', 'Mia', 'Thor', 'Luna', 'Bidu', 'Mel', 'Fred', 'Nina', 'Tom', 'Lola', 'Simba', 'Bela', 'Pipoca', 'Zeus',
    'Amora', 'Bob', 'Pandora', 'Tobias', 'Chica', 'Faísca', 'Pretinha', 'Marley', 'Frajola', 'Princesa',
]  # fmt: skip
ESPECIES = [Especie.CANINA] * 6 + [Especie.FELINA] * 4 + [Especie.AVE, Especie.ROEDOR, Especie.EQUINA]
RACAS = {
    Especie.CANINA: ['', '', 'Poodle', 'Shih Tzu', 'Pinscher', 'Labrador', 'Pastor Alemão', 'Golden Retriever'],
    Especie.FELINA: ['', '', 'Siamês', 'Persa', 'Maine Coon'],
    Especie.AVE: ['Calopsita', 'Periquito'],
    Especie.ROEDOR: ['Hamster sírio', 'Porquinho-da-índia'],
    Especie.EQUINA: ['Quarto de Milha', 'Mangalarga'],
}
# espécie: (peso mín., peso máx., FC mín., FC máx., FR mín., FR máx.)
FISIOLOGIA = {
    Especie.CANINA: (3, 38, 70, 140, 15, 35),
    Especie.FELINA: (2, 7, 140, 220, 20, 40),
    Especie.AVE: (0.08, 0.4, 200, 400, 30, 60),
    Especie.ROEDOR: (0.1, 1.2, 250, 400, 40, 80),
    Especie.EQUINA: (280, 520, 28, 44, 8, 16),
}

# Casos: queixa, anamnese, exame físico, diagnóstico, conduta, exames [(categoria, tipo)], procedimentos
CASOS = [
    (
        'Vômitos e diarreia há 2 dias',
        'Tutor relata vômitos (4x/dia) e fezes pastosas. Alimentação com ração e restos de comida.',
        'Desidratação leve (5%), dor à palpação abdominal.',
        'Gastroenterite alimentar',
        'Fluidoterapia, antiemético e dieta leve por 5 dias. Retorno se piorar.',
        [(CategoriaExame.LABORATORIAL, 'Hemograma'), (CategoriaExame.LABORATORIAL, 'Parasitológico de fezes')],
        [(TipoProcedimento.CLINICO, 'Fluidoterapia subcutânea')],
    ),
    (
        'Claudicação do membro posterior direito',
        'Começou a mancar após brincadeira no quintal.',
        'Dor à manipulação do joelho direito, teste de gaveta duvidoso.',
        'Suspeita de ruptura de ligamento cruzado cranial',
        'Anti-inflamatório por 7 dias, repouso e radiografia.',
        [(CategoriaExame.IMAGEM, 'Radiografia do joelho direito')],
        [],
    ),
    (
        'Coceira intensa e queda de pelo',
        'Prurido há 3 semanas, principalmente à noite.',
        'Alopecia e crostas em região lombar, presença de pulgas.',
        'Dermatite alérgica à picada de pulgas',
        'Antipulgas, banho terapêutico semanal e controle ambiental.',
        [(CategoriaExame.LABORATORIAL, 'Raspado de pele')],
        [],
    ),
    (
        'Ferida na pata após briga',
        'Brigou com outro animal na rua ontem à noite.',
        'Laceração de 3 cm no coxim, sangramento controlado.',
        'Ferida lacerante em membro torácico',
        'Limpeza, sutura, antibiótico por 7 dias e curativo a cada 2 dias.',
        [],
        [(TipoProcedimento.CIRURGICO, 'Sutura de ferida'), (TipoProcedimento.CLINICO, 'Curativo')],
    ),
    (
        'Tosse seca há uma semana',
        'Tosse pior à noite, contato com outros cães em creche.',
        'Ausculta com ruídos discretos, sem febre.',
        'Traqueobronquite infecciosa canina',
        'Antitussígeno e acompanhamento. Isolar de outros animais.',
        [(CategoriaExame.IMAGEM, 'Radiografia de tórax')],
        [],
    ),
    (
        'Não come há 2 dias e está prostrado',
        'Animal apático, recusa alimento e água.',
        'Febre (40,1 °C), mucosas hipocoradas.',
        'Suspeita de hemoparasitose',
        'Doxiciclina por 28 dias e reavaliação com hemograma.',
        [(CategoriaExame.LABORATORIAL, 'Hemograma'), (CategoriaExame.LABORATORIAL, 'Pesquisa de hemoparasitas')],
        [(TipoProcedimento.CLINICO, 'Coleta de sangue')],
    ),
    (
        'Consulta de rotina',
        'Sem queixas. Veio para revisão anual.',
        'Exame físico sem alterações.',
        'Animal hígido',
        'Vacinação em dia, vermifugação e retorno em 1 ano.',
        [],
        [],
    ),
    (
        'Dificuldade para urinar',
        'Vai à caixa de areia várias vezes sem urinar.',
        'Bexiga distendida e dolorosa.',
        'Obstrução uretral',
        'Desobstrução sob sedação, sonda uretral e internação para observação.',
        [(CategoriaExame.LABORATORIAL, 'Urinálise'), (CategoriaExame.IMAGEM, 'Ultrassonografia abdominal')],
        [(TipoProcedimento.CLINICO, 'Sondagem uretral')],
    ),
    (
        'Atropelamento',
        'Atropelado por moto há 1 hora.',
        'Escoriações, dor em pelve, mucosas rosadas, consciente.',
        'Politraumatismo com suspeita de fratura pélvica',
        'Analgesia, radiografia e internação para monitoramento.',
        [(CategoriaExame.IMAGEM, 'Radiografia de pelve'), (CategoriaExame.LABORATORIAL, 'Hemograma')],
        [(TipoProcedimento.CLINICO, 'Analgesia e estabilização')],
    ),
    (
        'Castração eletiva',
        'Tutor deseja castração. Jejum de 8 horas.',
        'Apta para cirurgia.',
        'Animal hígido para procedimento eletivo',
        'Ovariohisterectomia. Roupa cirúrgica e retorno em 10 dias para retirada de pontos.',
        [(CategoriaExame.LABORATORIAL, 'Hemograma pré-operatório')],
        [(TipoProcedimento.CIRURGICO, 'Ovariohisterectomia')],
    ),
]
CASOS_GRAVES = {5, 7, 8}  # maior chance de urgência e internação
RESULTADOS = {
    'Hemograma': 'Leucocitose discreta por neutrofilia. Demais parâmetros dentro da normalidade.',
    'Hemograma pré-operatório': 'Sem alterações. Apto para anestesia.',
    'Parasitológico de fezes': 'Positivo para Ancylostoma spp.',
    'Raspado de pele': 'Negativo para ácaros.',
    'Pesquisa de hemoparasitas': 'Presença de mórulas de Ehrlichia spp.',
    'Urinálise': 'Cristais de estruvita em grande quantidade, hematúria.',
}
VACINAS = {
    Especie.CANINA: ['V10', 'Antirrábica', 'Giárdia', 'Gripe canina'],
    Especie.FELINA: ['V4 felina', 'Antirrábica', 'FeLV'],
}
TESTES = {
    Especie.CANINA: ['Cinomose', 'Parvovirose', 'Leishmaniose', 'Erliquiose'],
    Especie.FELINA: ['FIV/FeLV'],
}
LEITOS = ['C-01', 'C-02', 'C-03', 'C-04', 'C-05', 'G-01', 'G-02', 'G-03', 'ISO-1']
EVOLUCOES = [
    'Alimentou-se bem, urina e fezes normais.',
    'Ativo e responsivo. Mantida a medicação.',
    'Aceitou pouco alimento; oferecida dieta úmida.',
    'Sem dor à palpação. Curativo trocado.',
    'Estável, parâmetros dentro da normalidade.',
    'Mais disposto, interagindo com a equipe.',
]


def cpf_ficticio(semente):
    """CPF com dígitos verificadores válidos, gerado a partir de um número (não pertence a ninguém conhecido)."""
    base = [int(d) for d in f'{semente:09d}'[-9:]]
    for _ in range(2):
        peso = len(base) + 1
        resto = sum(d * (peso - i) for i, d in enumerate(base)) * 10 % 11
        base.append(0 if resto == 10 else resto)
    return ''.join(map(str, base))


class Command(BaseCommand):
    help = 'Popula o banco com dados fictícios de todos os módulos (usuários <perfil>@demo.hvu).'

    def add_arguments(self, parser):
        parser.add_argument('--senha', default=SENHA_PADRAO, help=f'Senha dos usuários (padrão: {SENHA_PADRAO}).')
        parser.add_argument('--animais', type=int, default=60)
        parser.add_argument('--dias', type=int, default=30, help='Dias de histórico de atendimentos.')
        parser.add_argument('--semente', type=int, default=2026, help='Outra semente gera outros dados.')
        parser.add_argument('--forcar', action='store_true', help='Permite rodar com DEBUG desligado.')

    def handle(self, *args, **opcoes):
        if not settings.DEBUG and not opcoes['forcar']:
            raise CommandError('Dados fictícios não devem ir para produção. Use --forcar se tiver certeza.')
        self.rnd = random.Random(opcoes['semente'])
        self.agora = timezone.now()
        self.hoje = timezone.localdate()
        self.contagem = {}

        # Os avisos por e-mail ao tutor (RF20) ficam desligados durante a carga.
        from portal import notificacoes

        avisados = (Exame, Procedimento, EvolucaoInternacao)
        for modelo in avisados:
            post_save.disconnect(notificacoes._ao_salvar_registro, sender=modelo)
        try:
            with transaction.atomic():
                self.criar_usuarios(opcoes['senha'])
                self.criar_tutores_e_animais(opcoes['animais'])
                if Atendimento.objects.filter(animal__in=self.animais).exists():
                    self.stdout.write(
                        self.style.WARNING(
                            'Já havia atendimentos de demonstração: só usuários e cadastros foram conferidos.'
                        )
                    )
                else:
                    self.livre_em = {}  # animal → momento a partir do qual pode ter novo atendimento
                    self.leito_livre_em = {}
                    self.horarios_ocupados = set()
                    self.criar_historico(opcoes['dias'])
                    self.criar_dia_de_hoje()
                    self.criar_agenda_futura()
                    self.criar_vacinas_e_testes()
                    self.criar_escalas()
                    self.criar_pedidos()
        finally:
            for modelo in avisados:
                post_save.connect(notificacoes._ao_salvar_registro, sender=modelo)

        self.stdout.write(self.style.SUCCESS('Banco populado com dados fictícios:'))
        for nome, total in self.contagem.items():
            self.stdout.write(f'  {nome}: {total}')
        self.stdout.write(f'Entre com <perfil>@{DOMINIO} (ex.: recepcao@{DOMINIO}, veterinario@{DOMINIO}).')

    # ------------------------------------------------------------------ utilitários

    def contar(self, nome, quantidade=1):
        self.contagem[nome] = self.contagem.get(nome, 0) + quantidade

    def escolher(self, *perfis):
        return self.rnd.choice(self.usuarios[self.rnd.choice(perfis)])

    def momento(self, dia, de=time(7, 30), ate=time(16, 30)):
        minutos = self.rnd.randint(de.hour * 60 + de.minute, ate.hour * 60 + ate.minute)
        return combinar(dia, time(minutos // 60, minutos % 60))

    def decimal(self, minimo, maximo, casas=1):
        return Decimal(str(round(self.rnd.uniform(minimo, maximo), casas)))

    def fisiologia(self, animal):
        return FISIOLOGIA.get(animal.especie, (1, 50, 60, 120, 15, 40))

    # ------------------------------------------------------------------ cadastros

    def criar_usuarios(self, senha):
        self.usuarios = {}
        for perfil, quantidade in QUANTIDADE_POR_PERFIL.items():
            self.usuarios[perfil] = []
            for n in range(1, quantidade + 1):
                email = f'{perfil.lower()}{"" if n == 1 else n}@{DOMINIO}'
                usuario = Usuario.objects.filter(email=email).first()
                if usuario is None:
                    usuario = Usuario.objects.create_user(
                        email,
                        senha,
                        first_name=self.rnd.choice(NOMES),
                        last_name=self.rnd.choice(SOBRENOMES),
                        perfil=perfil,
                    )
                    if perfil in PERFIS_COM_MATRICULA:
                        Profissional.objects.create(
                            usuario=usuario,
                            matricula=f'DEMO-{perfil[:3]}-{n:02d}',
                            cargo=Perfil(perfil).label,
                            crmv=f'CRMV-MA {1000 + n}' if perfil == Perfil.VETERINARIO else '',
                        )
                    self.contar('usuários')
                self.usuarios[perfil].append(usuario)

    def criar_tutores_e_animais(self, quantidade):
        quantidade_tutores = max(1, round(quantidade * 0.7))
        tutores = []
        for i in range(quantidade_tutores):
            cpf = cpf_ficticio(910_000_000 + i)
            tutor = Tutor.objects.filter(cpf=cpf).first()
            if tutor is None:
                tutor = Tutor(
                    nome=f'{self.rnd.choice(NOMES)} {self.rnd.choice(SOBRENOMES)} {self.rnd.choice(SOBRENOMES)}',
                    cpf=cpf,
                    telefone=f'989{self.rnd.randint(10_000_000, 99_999_999)}',
                    email=f'tutor.{i + 1}@{DOMINIO}' if self.rnd.random() < 0.8 or i < 3 else '',
                    endereco=(
                        f'Rua {self.rnd.randint(1, 60)}, nº {self.rnd.randint(1, 900)}, '
                        f'{self.rnd.choice(BAIRROS)}, São Luís - MA'
                    ),
                )
                tutor.registrar_consentimento(self.agora - timedelta(days=self.rnd.randint(40, 400)))
                tutor.save()
                self.contar('tutores')
            tutores.append(tutor)

        # Os primeiros tutores ganham acesso ao portal (tutor@demo.hvu, tutor2@demo.hvu…)
        for tutor, usuario in zip(tutores, self.usuarios[Perfil.TUTOR], strict=False):
            if tutor.usuario_id is None and not Tutor.objects.filter(usuario=usuario).exists():
                tutor.usuario = usuario
                tutor.save()

        self.animais = []
        for i in range(quantidade):
            tutor = tutores[i % quantidade_tutores]
            sufixo = '' if i < len(NOMES_ANIMAIS) else f' {i // len(NOMES_ANIMAIS) + 1}'
            nome = NOMES_ANIMAIS[i % len(NOMES_ANIMAIS)] + sufixo
            animal = tutor.animais.filter(nome=nome).first()
            if animal is None:
                especie = ESPECIES[i % len(ESPECIES)]
                peso_min, peso_max, *_ = FISIOLOGIA[especie]
                nascimento = self.hoje - timedelta(days=self.rnd.randint(90, 5000))
                animal = Animal.objects.create(
                    tutor=tutor,
                    nome=nome,
                    especie=especie,
                    raca=self.rnd.choice(RACAS[especie]),
                    sexo=self.rnd.choice([Sexo.MACHO, Sexo.FEMEA]),
                    data_nascimento=nascimento if self.rnd.random() < 0.85 else None,
                    peso=self.decimal(peso_min, peso_max, 3),
                    castrado=self.rnd.random() < 0.45,
                )
                self.contar('animais')
            self.animais.append(animal)

    # ------------------------------------------------------------------ atendimentos

    def criar_historico(self, dias):
        for deslocamento in range(dias, 0, -1):
            dia = self.hoje - timedelta(days=deslocamento)
            if not dia_util(dia):
                continue  # RN04: fim de semana só plantão (as evoluções das internações continuam)
            for _ in range(self.rnd.randint(3, 6)):
                chegada = self.momento(dia)
                animal = self.animal_livre(chegada)
                if animal:
                    self.atendimento_completo(animal, chegada)

    def animal_livre(self, momento):
        candidatos = [a for a in self.animais if self.livre_em.get(a.pk, momento) <= momento]
        return self.rnd.choice(candidatos) if candidatos else None

    def agendar(self, animal, momento, veterinario, status):
        horario = momento.replace(minute=0 if momento.minute < 30 else 30, second=0, microsecond=0)
        if (veterinario.pk, horario) in self.horarios_ocupados:
            return None
        self.horarios_ocupados.add((veterinario.pk, horario))
        self.contar('agendamentos')
        return Agendamento.objects.create(animal=animal, veterinario=veterinario, data_hora=horario, status=status)

    def triar(self, atendimento, momento, grave=False):
        animal = atendimento.animal
        if grave:
            gravidade = self.rnd.choice([Gravidade.EMERGENCIA, Gravidade.URGENTE, Gravidade.URGENTE])
        else:
            gravidade = self.rnd.choices(
                [Gravidade.EMERGENCIA, Gravidade.URGENTE, Gravidade.POUCO_URGENTE, Gravidade.NAO_URGENTE],
                [3, 15, 42, 40],
            )[0]
        _, _, fc_min, fc_max, fr_min, fr_max = self.fisiologia(animal)
        triagem = Triagem.objects.create(
            atendimento=atendimento,
            profissional=self.escolher(Perfil.TECNICO),
            data_hora=momento,
            queixa_principal=self.caso[0],
            gravidade=gravidade,
            peso=animal.peso,
            temperatura=self.decimal(37.6, 40.4) if animal.especie in (Especie.CANINA, Especie.FELINA) else None,
            freq_cardiaca=self.rnd.randint(fc_min, fc_max),
            freq_respiratoria=self.rnd.randint(fr_min, fr_max),
            turno_encaminhado=turno_do_horario(timezone.localtime(momento).time()),
        )
        self.contar('triagens')
        return triagem

    def atendimento_completo(self, animal, chegada):
        """Atendimento já encerrado: chegada → triagem → consulta → (internação) → finalizado."""
        indice = self.rnd.randrange(len(CASOS))
        self.caso = CASOS[indice]
        grave = indice in CASOS_GRAVES
        veterinario = self.escolher(Perfil.VETERINARIO)
        agendamento = None
        if self.rnd.random() < 0.4:
            agendamento = self.agendar(animal, chegada, veterinario, StatusAgendamento.COMPARECEU)
        atendimento = Atendimento.objects.create(
            animal=animal,
            agendamento=agendamento,
            data_hora_chegada=chegada,
            status=StatusAtendimento.FINALIZADO,
            observacao='Retorno' if agendamento and self.rnd.random() < 0.3 else '',
        )
        self.contar('atendimentos')
        triagem = self.triar(atendimento, chegada + timedelta(minutes=self.rnd.randint(3, 15)), grave)
        espera = {Gravidade.EMERGENCIA: (0, 5), Gravidade.URGENTE: (5, 30), Gravidade.POUCO_URGENTE: (20, 90)}
        inicio = triagem.data_hora + timedelta(minutes=self.rnd.randint(*espera.get(triagem.gravidade, (30, 150))))
        consulta = self.consulta(atendimento, veterinario, inicio)
        consulta.finalizada_em = inicio + timedelta(minutes=self.rnd.randint(20, 45))
        consulta.save()
        livre = consulta.finalizada_em + timedelta(days=1)
        if (grave and self.rnd.random() < 0.6) or self.rnd.random() < 0.04:
            livre = self.internar(atendimento, consulta) or livre
        self.livre_em[animal.pk] = livre

    def consulta(self, atendimento, veterinario, inicio, finalizar=True):
        queixa, anamnese, exame_fisico, diagnostico, conduta, exames, procedimentos = self.caso
        consulta = Consulta.objects.create(
            atendimento=atendimento,
            veterinario=veterinario,
            data_hora=inicio,
            anamnese=anamnese,
            exame_fisico=exame_fisico,
            diagnostico=diagnostico if finalizar else '',
            conduta=conduta if finalizar else '',
        )
        self.contar('consultas')
        for categoria, tipo in exames:
            exame = Exame(consulta=consulta, categoria=categoria, tipo=tipo, indicacao=queixa, data_solicitacao=inicio)
            resultado_em = inicio + timedelta(hours=self.rnd.randint(1, 48))
            if finalizar and resultado_em < self.agora and self.rnd.random() < 0.85:
                exame.data_resultado = resultado_em
                exame.resultado_por = self.escolher(Perfil.TECNICO)
                exame.resultado = RESULTADOS.get(tipo, 'Laudo: sem alterações dignas de nota.')
                exame.visivel_tutor = self.rnd.random() < 0.6
            exame.save()
            self.contar('exames')
        for tipo, nome in procedimentos if finalizar else []:
            Procedimento.objects.create(
                consulta=consulta,
                tipo=tipo,
                nome=nome,
                descricao=conduta,
                data_hora=inicio + timedelta(minutes=15),
                realizado_por=veterinario,
                visivel_tutor=self.rnd.random() < 0.5,
            )
            self.contar('procedimentos')
        return consulta

    def internar(self, atendimento, consulta):
        """Interna ao fim da consulta, com evoluções às 8h e às 18h, e dá alta se ela já passou."""
        entrada = consulta.finalizada_em
        leito = next((x for x in LEITOS if self.leito_livre_em.get(x, entrada) <= entrada), None)
        if leito is None:
            return None  # sem leito livre: o animal vai para casa
        alta = entrada + timedelta(days=self.rnd.randint(1, 5), hours=self.rnd.randint(0, 6))
        internacao = Internacao.objects.create(
            atendimento=atendimento,
            consulta=consulta,
            veterinario=consulta.veterinario,
            leito=leito,
            motivo=f'{consulta.diagnostico}. {consulta.conduta}',
            data_entrada=entrada,
        )
        self.contar('internações')
        _, _, fc_min, fc_max, _, _ = self.fisiologia(atendimento.animal)
        dia = timezone.localtime(entrada).date()
        limite = min(alta, self.agora)
        while combinar(dia, time(0, 0)) < limite:
            for hora in (time(8, 0), time(18, 0)):  # todos os dias, inclusive fins de semana (plantão)
                momento = combinar(dia, hora)
                if entrada < momento < limite:
                    EvolucaoInternacao.objects.create(
                        internacao=internacao,
                        profissional=self.escolher(Perfil.TECNICO, Perfil.VETERINARIO),
                        data_hora=momento,
                        descricao=self.rnd.choice(EVOLUCOES),
                        temperatura=self.decimal(37.8, 39.4),
                        freq_cardiaca=self.rnd.randint(fc_min, fc_max),
                        visivel_tutor=self.rnd.random() < 0.5,
                    )
                    self.contar('evoluções de internação')
            dia += timedelta(days=1)
        if alta < self.agora:
            internacao.data_alta = alta
            internacao.alta_por = consulta.veterinario
            internacao.resumo_alta = 'Recuperado. Manter a medicação em casa e retornar em 7 dias.'
            internacao.save()
        else:
            atendimento.status = StatusAtendimento.INTERNADO
            atendimento.save()
            self.contar('internados agora')
        self.leito_livre_em[leito] = alta
        return alta + timedelta(days=1)

    def criar_dia_de_hoje(self):
        """Hospital funcionando agora: já atendidos, em consulta, na fila e aguardando triagem."""
        roteiro = [
            ('finalizado', 200),
            ('finalizado', 160),
            ('consulta', 50),
            ('fila', 40),
            ('fila', 30),
            ('fila', 25),
            ('fila emergência', 15),
            ('aguardando', 8),
            ('aguardando', 3),
        ]
        for situacao, minutos_atras in roteiro:
            chegada = self.agora - timedelta(minutes=minutos_atras)
            animal = self.animal_livre(chegada)
            if animal is None:
                continue
            if situacao == 'finalizado':
                self.atendimento_completo(animal, chegada)
                self.livre_em[animal.pk] = self.agora + timedelta(days=365)
                continue
            self.livre_em[animal.pk] = self.agora + timedelta(days=365)
            self.caso = CASOS[self.rnd.randrange(len(CASOS))]
            atendimento = Atendimento.objects.create(animal=animal, data_hora_chegada=chegada)
            self.contar('atendimentos')
            if situacao == 'aguardando':
                continue
            self.triar(atendimento, chegada + timedelta(minutes=2), grave=situacao == 'fila emergência')
            if situacao == 'consulta':
                atendimento.status = StatusAtendimento.EM_ATENDIMENTO
                veterinario = self.usuarios[Perfil.VETERINARIO][0]
                self.consulta(atendimento, veterinario, chegada + timedelta(minutes=20), finalizar=False)
            else:
                atendimento.status = StatusAtendimento.NA_FILA
            atendimento.save()

    def criar_agenda_futura(self):
        horarios = horarios_do_dia()
        dia, dias_uteis = self.hoje, 0
        while dias_uteis < 10:
            dia += timedelta(days=1)
            if not dia_util(dia):
                continue
            dias_uteis += 1
            for _ in range(self.rnd.randint(4, 8)):
                momento = combinar(dia, self.rnd.choice(horarios))
                animal = self.animal_livre(momento)
                if animal is None:
                    continue
                veterinario = self.escolher(Perfil.VETERINARIO)
                agendamento = self.agendar(animal, momento, veterinario, StatusAgendamento.AGENDADO)
                if agendamento and self.rnd.random() < 0.1:
                    agendamento.status = StatusAgendamento.CANCELADO
                    agendamento.motivo_cancelamento = 'Tutor pediu para remarcar.'
                    agendamento.save()

    # ------------------------------------------------------------------ vacinas, escalas e pedidos

    def vacinar(self, animal, vacina, aplicacao):
        Vacinacao.objects.create(
            animal=animal,
            vacina=vacina,
            fabricante=self.rnd.choice(['Zoetis', 'MSD', 'Boehringer', 'Ceva']),
            lote=f'L{self.rnd.randint(10000, 99999)}',
            data_aplicacao=aplicacao,
            proxima_dose=aplicacao + timedelta(days=365),
            profissional=self.escolher(Perfil.TECNICO, Perfil.VETERINARIO),
            registrado_em=combinar(aplicacao, time(10, 0)),
        )
        self.contar('vacinas')

    def criar_vacinas_e_testes(self):
        for animal in self.animais:
            vacinas = VACINAS.get(animal.especie)
            if not vacinas:
                continue
            for vacina in self.rnd.sample(vacinas, self.rnd.randint(0, len(vacinas))):
                self.vacinar(animal, vacina, self.hoje - timedelta(days=self.rnd.randint(30, 340)))
            if self.rnd.random() < 0.3:
                TesteRapido.objects.create(
                    animal=animal,
                    tipo=self.rnd.choice(TESTES[animal.especie]),
                    resultado=self.rnd.choices(
                        [ResultadoTeste.NEGATIVO, ResultadoTeste.POSITIVO, ResultadoTeste.INCONCLUSIVO], [75, 20, 5]
                    )[0],
                    data_hora=self.momento(self.hoje - timedelta(days=self.rnd.randint(1, 120))),
                    profissional=self.escolher(Perfil.TECNICO),
                )
                self.contar('testes rápidos')
        # Exemplos garantidos na lista de doses: atrasadas, vencendo hoje e nos próximos dias
        caes = [a for a in self.animais if a.especie == Especie.CANINA]
        for deslocamento, animal in zip((-12, -3, 0, 2, 6), caes, strict=False):
            self.vacinar(animal, 'Leptospirose', self.hoje + timedelta(days=deslocamento - 365))

    def criar_escalas(self):
        inicio = inicio_da_semana(self.hoje) - timedelta(days=14)
        semana = [(Perfil.VETERINARIO, 2), (Perfil.TECNICO, 1), (Perfil.RECEPCAO, 1)]
        for deslocamento in range(28):
            dia = inicio + timedelta(days=deslocamento)
            if dia_util(dia):
                turnos = {Turno.MANHA: semana, Turno.TARDE: semana}
            else:  # RN04: fim de semana só plantão
                turnos = {Turno.PLANTAO: [(Perfil.VETERINARIO, 1), (Perfil.TECNICO, 1)]}
            for turno, equipe in turnos.items():
                for perfil, quantidade in equipe:
                    for profissional in self.rnd.sample(self.usuarios[perfil], quantidade):
                        if turno == Turno.PLANTAO:
                            funcao = 'Internação'
                        else:
                            funcao = 'Clínica médica' if perfil == Perfil.VETERINARIO else ''
                        _, criada = Escala.objects.get_or_create(
                            profissional=profissional, data=dia, turno=turno, defaults={'funcao': funcao}
                        )
                        self.contar('turnos de escala', int(criada))

    def criar_pedidos(self):
        tutores = list(Tutor.objects.filter(usuario__in=self.usuarios[Perfil.TUTOR]))
        if tutores:
            recepcao = self.usuarios[Perfil.RECEPCAO][0]
            pedidos = [
                (TipoSolicitacao.CORRECAO, 'Mudei de endereço: agora moro na Rua 12, nº 45, Cohama.', ''),
                (TipoSolicitacao.ACESSO, 'Gostaria de uma cópia de todos os meus dados cadastrados.', ''),
                (TipoSolicitacao.CORRECAO, 'Meu telefone mudou para (98) 98111-2233.', 'Telefone atualizado.'),
            ]
            for indice, (tipo, descricao, resposta) in enumerate(pedidos):
                pedido = SolicitacaoDados(
                    tutor=tutores[indice % len(tutores)],
                    tipo=tipo,
                    descricao=descricao,
                    criada_em=self.agora - timedelta(days=2),
                )
                if resposta:
                    pedido.status = StatusSolicitacao.ATENDIDA
                    pedido.resposta = resposta
                    pedido.respondida_em = self.agora - timedelta(days=1)
                    pedido.respondida_por = recepcao
                pedido.save()
                self.contar('pedidos LGPD')

        professor = self.usuarios[Perfil.PROFESSOR][0]
        direcao = self.usuarios[Perfil.DIRECAO][0]
        exportacoes = [
            (
                professor,
                'Perfil epidemiológico das gastroenterites atendidas no HVU (TCC, parecer CEUA nº 012/2026).',
                StatusExportacao.PENDENTE,
                '',
            ),
            (
                professor,
                'Casuística de traumas em cães para a disciplina de Clínica Cirúrgica.',
                StatusExportacao.AUTORIZADA,
                '',
            ),
            (
                self.usuarios[Perfil.VETERINARIO][0],
                'Levantamento geral.',
                StatusExportacao.NEGADA,
                'Descreva o projeto e informe a aprovação do comitê de ética.',
            ),
        ]
        for solicitante, finalidade, status, justificativa in exportacoes:
            pedido = SolicitacaoExportacao(
                solicitante=solicitante,
                finalidade=finalidade,
                inicio=self.hoje - timedelta(days=90),
                fim=self.hoje,
                status=status,
                justificativa=justificativa,
                criada_em=self.agora - timedelta(days=3),
            )
            if status != StatusExportacao.PENDENTE:
                pedido.decidida_por = direcao
                pedido.decidida_em = self.agora - timedelta(days=1)
            pedido.save()
            self.contar('pedidos de dados para pesquisa')
