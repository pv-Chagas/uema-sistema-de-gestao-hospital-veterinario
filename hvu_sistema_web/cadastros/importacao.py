"""Importação de tutores e animais via CSV (UC15 · RF25).

Cada linha traz um animal e o seu tutor. O tutor é reaproveitado se o CPF já existir (os dados dele não são
alterados); o animal é ignorado se o tutor já tiver um animal com o mesmo nome e espécie. Cada linha é
gravada de forma independente: linhas com erro entram no relatório e não impedem as demais.
"""

import csv
import io
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Animal, Especie, Sexo, Tutor
from .validadores import somente_digitos

COLUNAS = [
    'tutor_nome',
    'tutor_cpf',
    'tutor_telefone',
    'tutor_email',
    'tutor_endereco',
    'consentimento_lgpd',
    'animal_nome',
    'especie',
    'raca',
    'sexo',
    'data_nascimento',
    'peso_kg',
    'castrado',
]
OBRIGATORIAS = {
    'tutor_nome',
    'tutor_cpf',
    'tutor_telefone',
    'tutor_endereco',
    'consentimento_lgpd',
    'animal_nome',
    'especie',
    'sexo',
}
MAXIMO_LINHAS = 5000
SIM = {'sim', 's', 'yes', 'y', 'true', '1', 'x'}
NAO = {'nao', 'n', 'no', 'false', '0', ''}

EXEMPLO = [
    COLUNAS,
    [
        'Maria da Silva',
        '529.982.247-25',
        '(98) 98888-7777',
        'maria@exemplo.com',
        'Rua A, 10, São Luís',
        'sim',
        'Rex',
        'Canina',
        'SRD',
        'M',
        '15/03/2020',
        '12,5',
        'não',
    ],
]


class ImportacaoError(Exception):
    pass


class PontoEVirgula(csv.excel):
    delimiter = ';'


@dataclass
class ResultadoImportacao:
    simulacao: bool
    linhas_lidas: int = 0
    tutores_criados: int = 0
    animais_criados: int = 0
    ignorados: list = field(default_factory=list)  # (linha, motivo)
    erros: list = field(default_factory=list)  # (linha, mensagem)

    @property
    def linhas_com_erro(self):
        return len({linha for linha, _ in self.erros})


def _sem_acento(texto):
    return ''.join(c for c in unicodedata.normalize('NFKD', texto) if not unicodedata.combining(c)).lower().strip()


def _escolha(valor, choices, campo):
    alvo = _sem_acento(valor)
    for codigo, rotulo in choices:
        if alvo in {_sem_acento(codigo), _sem_acento(rotulo)}:
            return codigo
    opcoes = ', '.join(rotulo for _, rotulo in choices)
    raise ImportacaoError(f'{campo}: "{valor}" não reconhecido (use: {opcoes}).')


def _booleano(valor, campo):
    texto = _sem_acento(valor)
    if texto in SIM:
        return True
    if texto in NAO:
        return False
    raise ImportacaoError(f'{campo}: use "sim" ou "não".')


def _data(valor):
    if not valor.strip():
        return None
    for formato in ('%d/%m/%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(valor.strip(), formato).date()
        except ValueError:
            continue
    raise ImportacaoError(f'data_nascimento: "{valor}" inválida (use dd/mm/aaaa).')


def _peso(valor):
    if not valor.strip():
        return None
    try:
        return Decimal(valor.strip().replace('.', '').replace(',', '.') if ',' in valor else valor.strip())
    except InvalidOperation as erro:
        raise ImportacaoError(f'peso_kg: "{valor}" inválido.') from erro


def _mensagens(erro):
    if hasattr(erro, 'message_dict'):
        return [f'{campo}: {" ".join(msgs)}' for campo, msgs in erro.message_dict.items()]
    return list(erro.messages)


def ler_csv(arquivo):
    bruto = arquivo.read()
    for codificacao in ('utf-8-sig', 'latin-1'):
        try:
            texto = bruto.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    amostra = texto[:4096]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=';,')
    except csv.Error:
        dialeto = PontoEVirgula
    leitor = csv.DictReader(io.StringIO(texto), dialect=dialeto)
    cabecalho = [(c or '').strip().lower() for c in (leitor.fieldnames or [])]
    faltando = OBRIGATORIAS - set(cabecalho)
    if faltando:
        raise ImportacaoError(f'Colunas obrigatórias ausentes: {", ".join(sorted(faltando))}.')
    leitor.fieldnames = cabecalho
    return leitor


def _importar_linha(dados, resultado, numero):
    valor = {c: (dados.get(c) or '').strip() for c in COLUNAS}
    faltando = [c for c in sorted(OBRIGATORIAS) if c != 'consentimento_lgpd' and not valor[c]]
    if faltando:
        raise ImportacaoError(f'Campos vazios: {", ".join(faltando)}.')

    cpf = somente_digitos(valor['tutor_cpf'])
    tutor = Tutor.objects.filter(cpf=cpf).first()
    if tutor is None:
        if not _booleano(valor['consentimento_lgpd'], 'consentimento_lgpd'):
            raise ImportacaoError('Tutor novo sem consentimento LGPD (RF05): não pode ser cadastrado.')
        tutor = Tutor(
            nome=valor['tutor_nome'],
            cpf=cpf,
            telefone=somente_digitos(valor['tutor_telefone']),
            email=valor['tutor_email'],
            endereco=valor['tutor_endereco'],
        )
        tutor.registrar_consentimento()
        tutor.full_clean(exclude=['usuario'])
        tutor.save()
        resultado.tutores_criados += 1

    especie = _escolha(valor['especie'], Especie.choices, 'especie')
    if tutor.animais.filter(nome__iexact=valor['animal_nome'], especie=especie).exists():
        resultado.ignorados.append((numero, f'{valor["animal_nome"]} já cadastrado para {tutor.nome}.'))
        return
    animal = Animal(
        tutor=tutor,
        nome=valor['animal_nome'],
        especie=especie,
        raca=valor['raca'],
        sexo=_escolha(valor['sexo'], Sexo.choices, 'sexo'),
        data_nascimento=_data(valor['data_nascimento']),
        peso=_peso(valor['peso_kg']),
        castrado=_booleano(valor['castrado'], 'castrado'),
    )
    animal.full_clean()
    animal.save()
    resultado.animais_criados += 1


def importar(arquivo, simulacao=False):
    """Importa o CSV. Em ``simulacao`` tudo é desfeito no fim: serve para conferir o arquivo antes."""
    resultado = ResultadoImportacao(simulacao=simulacao)
    leitor = ler_csv(arquivo)
    with transaction.atomic():
        for numero, dados in enumerate(leitor, start=2):  # linha 1 é o cabeçalho
            resultado.linhas_lidas += 1
            if resultado.linhas_lidas > MAXIMO_LINHAS:
                raise ImportacaoError(f'O arquivo tem mais de {MAXIMO_LINHAS} linhas; divida-o em partes.')
            try:
                with transaction.atomic():
                    _importar_linha(dados, resultado, numero)
            except ImportacaoError as erro:
                resultado.erros.append((numero, str(erro)))
            except ValidationError as erro:
                resultado.erros.extend((numero, mensagem) for mensagem in _mensagens(erro))
        if simulacao:
            transaction.set_rollback(True)
    return resultado


def csv_modelo():
    saida = io.StringIO()
    saida.write('﻿')
    csv.writer(saida, delimiter=';').writerows(EXEMPLO)
    return saida.getvalue()
