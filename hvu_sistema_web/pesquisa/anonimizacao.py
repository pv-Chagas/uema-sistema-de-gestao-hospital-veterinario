"""Conjunto de dados anonimizado: sem nome, CPF, telefone, e-mail ou endereço (RF23 · RNF09).

O animal é identificado por um pseudônimo (HMAC com a SECRET_KEY): o mesmo animal tem o mesmo código em
todos os atendimentos, o que permite estudos longitudinais, mas o código não leva ao cadastro.
Campos de texto livre que costumam citar pessoas (queixa, anamnese, observações) ficam de fora.
"""

import csv
import hashlib
import hmac

from django.conf import settings
from django.db.models import Prefetch
from django.http import HttpResponse
from django.utils import timezone

from clinico.models import Exame, Procedimento
from core.horario import intervalo_do_dia
from recepcao.models import Atendimento

COLUNAS = [
    'animal',
    'data_atendimento',
    'especie',
    'raca',
    'sexo',
    'castrado',
    'idade_anos',
    'peso_kg',
    'temperatura_c',
    'freq_cardiaca',
    'freq_respiratoria',
    'gravidade',
    'diagnostico',
    'exames',
    'procedimentos',
    'internado',
    'dias_internacao',
    'situacao',
]


def pseudonimo(animal_pk):
    chave = settings.SECRET_KEY.encode()
    return hmac.new(chave, f'animal:{animal_pk}'.encode(), hashlib.sha256).hexdigest()[:12]


def _idade_em_anos(nascimento, data):
    if not nascimento:
        return ''
    return data.year - nascimento.year - ((data.month, data.day) < (nascimento.month, nascimento.day))


def _decimal(valor):
    return '' if valor is None else str(valor).replace('.', ',')


def linhas(inicio, fim):
    de, ate = intervalo_do_dia(inicio)[0], intervalo_do_dia(fim)[1]
    atendimentos = (
        Atendimento.objects.filter(data_hora_chegada__gte=de, data_hora_chegada__lt=ate)
        .select_related('animal', 'triagem', 'consulta', 'internacao')
        .prefetch_related(
            Prefetch('consulta__exames', queryset=Exame.objects.order_by('pk')),
            Prefetch('consulta__procedimentos', queryset=Procedimento.objects.order_by('pk')),
        )
        .order_by('data_hora_chegada', 'pk')
    )
    for at in atendimentos:
        animal = at.animal
        data = timezone.localtime(at.data_hora_chegada).date()
        triagem = getattr(at, 'triagem', None)
        consulta = getattr(at, 'consulta', None)
        internacao = getattr(at, 'internacao', None)
        yield [
            pseudonimo(animal.pk),
            data.isoformat(),
            animal.get_especie_display(),
            animal.raca or 'SRD',
            animal.get_sexo_display(),
            'sim' if animal.castrado else 'não',
            _idade_em_anos(animal.data_nascimento, data),
            _decimal(triagem.peso) if triagem else '',
            _decimal(triagem.temperatura) if triagem else '',
            (triagem.freq_cardiaca or '') if triagem else '',
            (triagem.freq_respiratoria or '') if triagem else '',
            triagem.get_gravidade_display() if triagem else '',
            consulta.diagnostico if consulta else '',
            ' | '.join(e.tipo for e in consulta.exames.all()) if consulta else '',
            ' | '.join(p.nome for p in consulta.procedimentos.all()) if consulta else '',
            'sim' if internacao else 'não',
            internacao.dias_internado if internacao and internacao.data_alta else '',
            at.get_status_display(),
        ]


def resposta_csv(solicitacao):
    resposta = HttpResponse(content_type='text/csv; charset=utf-8')
    nome = f'hvu-pesquisa-{solicitacao.pk}-{solicitacao.inicio:%Y%m%d}-{solicitacao.fim:%Y%m%d}.csv'
    resposta['Content-Disposition'] = f'attachment; filename="{nome}"'
    resposta.write('﻿')
    escritor = csv.writer(resposta, delimiter=';')
    escritor.writerow(COLUNAS)
    escritor.writerows(linhas(solicitacao.inicio, solicitacao.fim))
    return resposta
