"""Relatórios por período e indicadores do dia (UC14 · RF21, RF22).

Agrupamentos por data são feitos em Python, no fuso local: no MySQL, funções de data com fuso exigem as
tabelas de time zone carregadas no servidor, o que nem toda instalação tem.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from cadastros.models import Especie
from clinico.models import CategoriaExame, Consulta, Exame, Procedimento, TipoProcedimento
from core.horario import intervalo_do_dia
from internacao.models import Internacao
from recepcao.models import Atendimento, StatusAtendimento
from triagem.models import Gravidade
from vacinacao.models import Vacinacao


@dataclass
class Secao:
    titulo: str
    colunas: list
    linhas: list = field(default_factory=list)
    nota: str = ''

    @property
    def linhas_rotuladas(self):
        """Pares (coluna, valor) para o rótulo das células no celular."""
        return [list(zip(self.colunas, linha, strict=False)) for linha in self.linhas]


@dataclass
class Relatorio:
    inicio: object
    fim: object
    resumo: list
    secoes: list


def _periodo(inicio, fim):
    return intervalo_do_dia(inicio)[0], intervalo_do_dia(fim)[1]


def _formatar_minutos(minutos):
    if minutos is None:
        return '—'
    horas, resto = divmod(round(minutos), 60)
    return f'{horas} h {resto:02d} min' if horas else f'{resto} min'


def _media(valores):
    return sum(valores) / len(valores) if valores else None


def _contagem_por_rotulo(contagem, choices):
    rotulos = dict(choices)
    return [[rotulos.get(chave, chave or 'Não informado'), total] for chave, total in contagem]


def esperas_em_minutos(consultas):
    """Minutos entre a chegada e o início da consulta."""
    return [
        (c.data_hora - c.atendimento.data_hora_chegada).total_seconds() / 60
        for c in consultas
        if c.data_hora >= c.atendimento.data_hora_chegada
    ]


def gerar_relatorio(inicio, fim):
    de, ate = _periodo(inicio, fim)
    atendimentos = Atendimento.objects.filter(data_hora_chegada__gte=de, data_hora_chegada__lt=ate)
    total = atendimentos.count()

    por_dia = Counter(timezone.localtime(d).date() for d in atendimentos.values_list('data_hora_chegada', flat=True))
    dias = []
    dia = inicio
    while dia <= fim:
        dias.append([dia.strftime('%d/%m/%Y'), por_dia.get(dia, 0)])
        dia += timedelta(days=1)

    por_status = atendimentos.values_list('status').annotate(n=Count('pk')).order_by('-n')
    por_especie = atendimentos.values_list('animal__especie').annotate(n=Count('pk')).order_by('-n')
    por_gravidade = dict(atendimentos.values_list('triagem__gravidade').annotate(n=Count('pk')))
    linhas_gravidade = [[rotulo, por_gravidade.get(valor, 0)] for valor, rotulo in Gravidade.choices]
    sem_triagem = por_gravidade.get(None, 0)
    if sem_triagem:
        linhas_gravidade.append(['Sem triagem', sem_triagem])

    consultas = Consulta.objects.filter(atendimento__in=atendimentos).select_related('atendimento__triagem')
    esperas = Counter()
    soma = Counter()
    for consulta in consultas:
        espera = esperas_em_minutos([consulta])
        if espera:
            gravidade = getattr(getattr(consulta.atendimento, 'triagem', None), 'gravidade', None)
            esperas[gravidade] += 1
            soma[gravidade] += espera[0]
    todas = esperas_em_minutos(consultas)
    linhas_espera = [
        [rotulo, esperas[valor], _formatar_minutos(soma[valor] / esperas[valor] if esperas[valor] else None)]
        for valor, rotulo in Gravidade.choices
    ]
    linhas_espera.append(['Todas', len(todas), _formatar_minutos(_media(todas))])

    entradas = Internacao.objects.filter(data_entrada__gte=de, data_entrada__lt=ate)
    altas = Internacao.objects.filter(data_alta__gte=de, data_alta__lt=ate)
    permanencias = [i.dias_internado for i in altas]
    media_permanencia = _media(permanencias)

    vacinas = (
        Vacinacao.objects.filter(data_aplicacao__gte=inicio, data_aplicacao__lte=fim)
        .values_list('vacina')
        .annotate(n=Count('pk'))
        .order_by('-n', 'vacina')
    )
    exames = (
        Exame.objects.filter(data_solicitacao__gte=de, data_solicitacao__lt=ate)
        .values_list('categoria')
        .annotate(n=Count('pk'))
        .order_by('-n')
    )
    procedimentos = (
        Procedimento.objects.filter(data_hora__gte=de, data_hora__lt=ate)
        .values_list('tipo')
        .annotate(n=Count('pk'))
        .order_by('-n')
    )

    resumo = [
        ('Atendimentos', total),
        ('Espera média até a consulta', _formatar_minutos(_media(todas))),
        ('Internações iniciadas', entradas.count()),
        ('Altas', altas.count()),
        ('Vacinas aplicadas', sum(n for _, n in vacinas)),
    ]
    secoes = [
        Secao('Atendimentos por dia', ['Dia', 'Atendimentos'], dias),
        Secao(
            'Atendimentos por situação',
            ['Situação', 'Atendimentos'],
            _contagem_por_rotulo(por_status, StatusAtendimento.choices),
        ),
        Secao(
            'Atendimentos por espécie', ['Espécie', 'Atendimentos'], _contagem_por_rotulo(por_especie, Especie.choices)
        ),
        Secao('Atendimentos por gravidade', ['Gravidade', 'Atendimentos'], linhas_gravidade),
        Secao(
            'Tempo de espera até a consulta',
            ['Gravidade', 'Consultas', 'Espera média'],
            linhas_espera,
            nota='Da chegada na recepção ao início da consulta.',
        ),
        Secao(
            'Internações',
            ['Indicador', 'Valor'],
            [
                ['Internações iniciadas', entradas.count()],
                ['Altas', altas.count()],
                ['Permanência média (dias)', f'{media_permanencia:.1f}'.replace('.', ',') if permanencias else '—'],
            ],
        ),
        Secao('Vacinas aplicadas', ['Vacina', 'Doses'], [list(v) for v in vacinas]),
        Secao('Exames solicitados', ['Categoria', 'Exames'], _contagem_por_rotulo(exames, CategoriaExame.choices)),
        Secao(
            'Procedimentos realizados',
            ['Tipo', 'Procedimentos'],
            _contagem_por_rotulo(procedimentos, TipoProcedimento.choices),
        ),
    ]
    return Relatorio(inicio, fim, resumo, secoes)


def indicadores_do_dia():
    """Painel do dia (RF22 – desejável)."""
    hoje = timezone.localdate()
    de, ate = intervalo_do_dia(hoje)
    atendimentos = Atendimento.objects.filter(data_hora_chegada__gte=de, data_hora_chegada__lt=ate)
    consultas = Consulta.objects.filter(atendimento__in=atendimentos).select_related('atendimento')
    return {
        'hoje': hoje,
        'atendimentos': atendimentos.count(),
        'aguardando_triagem': Atendimento.objects.filter(status=StatusAtendimento.AGUARDANDO_TRIAGEM).count(),
        'na_fila': Atendimento.objects.filter(status=StatusAtendimento.NA_FILA).count(),
        'em_atendimento': Atendimento.objects.filter(status=StatusAtendimento.EM_ATENDIMENTO).count(),
        'espera_media': _formatar_minutos(_media(esperas_em_minutos(consultas))),
        'internados': Internacao.objects.filter(data_alta__isnull=True).count(),
        'doses_atrasadas': Vacinacao.doses_a_vencer(dias=-1).count(),
    }
