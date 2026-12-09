import re

from django.core.exceptions import ValidationError


def somente_digitos(valor):
    """Remove pontos, traços e espaços: '123.456.789-09' -> '12345678909'."""
    return re.sub(r'\D', '', valor or '')


def validar_cpf(valor):
    """Confere tamanho e dígitos verificadores do CPF."""
    cpf = somente_digitos(valor)

    if len(cpf) != 11 or cpf == cpf[0] * 11:
        raise ValidationError('CPF inválido.')

    for tamanho in (9, 10):
        soma = sum(int(cpf[i]) * (tamanho + 1 - i) for i in range(tamanho))
        digito = (soma * 10) % 11 % 10
        if digito != int(cpf[tamanho]):
            raise ValidationError('CPF inválido.')