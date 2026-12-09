"""Linha do tempo clínica do animal (UC11 · RF16 · RNF03).

Cada tipo de registro é buscado com uma única consulta (com ``select_related``), e os eventos são
ordenados em memória: o custo fica fixo em poucas consultas, independentemente do tamanho do histórico.
"""

from dataclasses import dataclass, field
from datetime import datetime, time

from django.urls import reverse
from django.utils import timezone


class TipoEvento:
    CHEGADA = 'chegada'
    TRIAGEM = 'triagem'
    CONSULTA = 'consulta'
    EXAME = 'exame'
    PROCEDIMENTO = 'procedimento'
    INTERNACAO = 'internacao'
    EVOLUCAO = 'evolucao'
    ALTA = 'alta'
    VACINA = 'vacina'
    TESTE = 'teste'

    ROTULOS = {
        CHEGADA: 'Chegada',
        TRIAGEM: 'Triagem',
        CONSULTA: 'Consulta',
        EXAME: 'Exame',
        PROCEDIMENTO: 'Procedimento',
        INTERNACAO: 'Internação',
        EVOLUCAO: 'Evolução',
        ALTA: 'Alta',
        VACINA: 'Vacina',
        TESTE: 'Teste rápido',
    }

    # Desempate de registros no mesmo instante, na ordem natural do atendimento
    ORDEM = [CHEGADA, TRIAGEM, CONSULTA, EXAME, PROCEDIMENTO, VACINA, TESTE, INTERNACAO, EVOLUCAO, ALTA]

    # Filtros da tela: agrupam tipos relacionados
    GRUPOS = {
        'atendimentos': (CHEGADA, TRIAGEM, CONSULTA),
        'exames': (EXAME,),
        'procedimentos': (PROCEDIMENTO,),
        'internacoes': (INTERNACAO, EVOLUCAO, ALTA),
        'vacinas': (VACINA, TESTE),
    }
    ROTULOS_GRUPOS = {
        'atendimentos': 'Atendimentos',
        'exames': 'Exames',
        'procedimentos': 'Procedimentos',
        'internacoes': 'Internações',
        'vacinas': 'Vacinas e testes',
    }


@dataclass
class Evento:
    momento: datetime
    tipo: str
    titulo: str
    linhas: list = field(default_factory=list)
    url: str = ''
    autor: str = ''
    so_data: bool = False
    destaque: str = ''  # classe CSS opcional (ex.: gravidade)

    @property
    def rotulo(self):
        return TipoEvento.ROTULOS[self.tipo]


def _inicio_do_dia(data):
    return timezone.make_aware(datetime.combine(data, time.min))


def _sinais(registro):
    partes = []
    if getattr(registro, 'peso', None):
        partes.append(f'{registro.peso.normalize():f} kg'.replace('.', ','))
    if registro.temperatura:
        partes.append(f'{registro.temperatura} °C'.replace('.', ','))
    if registro.freq_cardiaca:
        partes.append(f'FC {registro.freq_cardiaca} bpm')
    if registro.freq_respiratoria:
        partes.append(f'FR {registro.freq_respiratoria} mpm')
    return ' · '.join(partes)


def linha_do_tempo(animal, grupos=None):
    """Eventos do histórico do animal, do mais recente ao mais antigo."""
    from clinico.models import Consulta, Exame, Procedimento
    from internacao.models import EvolucaoInternacao, Internacao
    from recepcao.models import Atendimento
    from triagem.models import Triagem
    from vacinacao.models import TesteRapido, Vacinacao

    tipos = set()
    for grupo in grupos or TipoEvento.GRUPOS:
        tipos.update(TipoEvento.GRUPOS.get(grupo, ()))
    eventos = []

    if TipoEvento.CHEGADA in tipos:
        for at in Atendimento.objects.filter(animal=animal).select_related('agendamento'):
            origem = 'Consulta agendada' if at.agendamento_id else 'Demanda espontânea'
            eventos.append(Evento(at.data_hora_chegada, TipoEvento.CHEGADA, origem, [at.observacao]))

    if TipoEvento.TRIAGEM in tipos:
        for tr in Triagem.objects.filter(atendimento__animal=animal).select_related('profissional'):
            eventos.append(
                Evento(
                    tr.data_hora,
                    TipoEvento.TRIAGEM,
                    tr.get_gravidade_display(),
                    [tr.queixa_principal, _sinais(tr), tr.observacoes],
                    autor=tr.profissional.nome_exibicao,
                    destaque=f'gravidade--{tr.gravidade.lower()}',
                )
            )

    if TipoEvento.CONSULTA in tipos:
        for c in Consulta.objects.filter(atendimento__animal=animal).select_related('veterinario'):
            linhas = [
                f'Anamnese: {c.anamnese}' if c.anamnese else '',
                f'Exame físico: {c.exame_fisico}' if c.exame_fisico else '',
                f'Diagnóstico: {c.diagnostico}' if c.diagnostico else '',
                f'Conduta: {c.conduta}' if c.conduta else '',
            ]
            titulo = 'Consulta finalizada' if c.finalizada else 'Consulta em andamento'
            eventos.append(
                Evento(
                    c.data_hora,
                    TipoEvento.CONSULTA,
                    titulo,
                    linhas,
                    url=reverse('clinico:consulta', args=[c.pk]),
                    autor=c.veterinario.nome_exibicao,
                )
            )

    if TipoEvento.EXAME in tipos:
        for ex in Exame.objects.filter(consulta__atendimento__animal=animal).select_related('resultado_por'):
            if ex.pendente:
                linhas = [ex.indicacao, 'Resultado pendente']
            else:
                linhas = [ex.indicacao, f'Resultado: {ex.resultado}' if ex.resultado else 'Resultado em anexo']
            eventos.append(
                Evento(
                    ex.data_solicitacao,
                    TipoEvento.EXAME,
                    f'{ex.tipo} ({ex.get_categoria_display().lower()})',
                    linhas,
                    url=reverse('clinico:exame_arquivo', args=[ex.pk]) if ex.arquivo else '',
                    autor=ex.resultado_por.nome_exibicao if ex.resultado_por else '',
                )
            )

    if TipoEvento.PROCEDIMENTO in tipos:
        for p in Procedimento.objects.filter(consulta__atendimento__animal=animal).select_related('realizado_por'):
            eventos.append(
                Evento(
                    p.data_hora,
                    TipoEvento.PROCEDIMENTO,
                    f'{p.nome} ({p.get_tipo_display().lower()})',
                    [p.descricao],
                    autor=p.realizado_por.nome_exibicao,
                )
            )

    if tipos & {TipoEvento.INTERNACAO, TipoEvento.ALTA}:
        for i in Internacao.objects.filter(atendimento__animal=animal).select_related('veterinario', 'alta_por'):
            url = reverse('internacao:detalhe', args=[i.pk])
            if TipoEvento.INTERNACAO in tipos:
                eventos.append(
                    Evento(
                        i.data_entrada,
                        TipoEvento.INTERNACAO,
                        f'Internação no leito {i.leito}',
                        [i.motivo],
                        url=url,
                        autor=i.veterinario.nome_exibicao,
                    )
                )
            if i.data_alta and TipoEvento.ALTA in tipos:
                eventos.append(
                    Evento(
                        i.data_alta,
                        TipoEvento.ALTA,
                        f'Alta após {i.dias_internado} dia(s)',
                        [i.resumo_alta],
                        url=url,
                        autor=i.alta_por.nome_exibicao,
                    )
                )

    if TipoEvento.EVOLUCAO in tipos:
        evolucoes = EvolucaoInternacao.objects.filter(internacao__atendimento__animal=animal).select_related(
            'profissional'
        )
        for ev in evolucoes:
            eventos.append(
                Evento(
                    ev.data_hora,
                    TipoEvento.EVOLUCAO,
                    'Evolução da internação',
                    [ev.descricao, _sinais(ev)],
                    autor=ev.profissional.nome_exibicao,
                )
            )

    if TipoEvento.VACINA in tipos:
        for v in Vacinacao.objects.filter(animal=animal).select_related('profissional'):
            proxima = f'Próxima dose: {v.proxima_dose:%d/%m/%Y}' if v.proxima_dose else ''
            eventos.append(
                Evento(
                    _inicio_do_dia(v.data_aplicacao),
                    TipoEvento.VACINA,
                    v.vacina,
                    [f'Lote {v.lote}', proxima, v.observacao],
                    autor=v.profissional.nome_exibicao,
                    so_data=True,
                )
            )

    if TipoEvento.TESTE in tipos:
        for t in TesteRapido.objects.filter(animal=animal).select_related('profissional'):
            eventos.append(
                Evento(
                    t.data_hora,
                    TipoEvento.TESTE,
                    f'{t.tipo}: {t.get_resultado_display().lower()}',
                    [t.observacao],
                    autor=t.profissional.nome_exibicao,
                )
            )

    for evento in eventos:
        evento.linhas = [linha for linha in evento.linhas if linha]
    eventos.sort(key=lambda e: (e.momento, TipoEvento.ORDEM.index(e.tipo)), reverse=True)
    return eventos
