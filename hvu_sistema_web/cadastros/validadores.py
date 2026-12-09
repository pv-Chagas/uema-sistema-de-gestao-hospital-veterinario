"""Validação e formatação de CPF e telefone (RF03)."""

import re

from django.core.exceptions import ValidationError


def somente_digitos(valor):
    return re.sub(r'\D', '', valor or '')


def cpf_valido(cpf):
    cpf = somente_digitos(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(int(digito) * peso for digito, peso in zip(cpf[:tamanho], range(tamanho + 1, 1, -1), strict=True))
        verificador = (soma * 10) % 11 % 10
        if verificador != int(cpf[tamanho]):
            return False
    return True


def validar_cpf(valor):
    if not cpf_valido(valor):
        raise ValidationError('CPF inválido.', code='cpf_invalido')


def validar_telefone(valor):
    if len(somente_digitos(valor)) not in (10, 11):
        raise ValidationError('Informe o telefone com DDD (10 ou 11 dígitos).', code='telefone_invalido')


def formatar_cpf(cpf):
    cpf = somente_digitos(cpf)
    if len(cpf) != 11:
        return cpf
    return f'{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}'


def mascarar_cpf(cpf):
    """Exibe só os dígitos centrais (minimização de dados – RNF09): ***.456.789-**."""
    cpf = somente_digitos(cpf)
    if len(cpf) != 11:
        return '***'
    return f'***.{cpf[3:6]}.{cpf[6:9]}-**'


def formatar_telefone(telefone):
    telefone = somente_digitos(telefone)
    if len(telefone) == 11:
        return f'({telefone[:2]}) {telefone[2:7]}-{telefone[7:]}'
    if len(telefone) == 10:
        return f'({telefone[:2]}) {telefone[2:6]}-{telefone[6:]}'
    return telefone
