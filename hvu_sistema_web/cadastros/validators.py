"""Mantido só porque a migração 0001 referencia ``cadastros.validators.validar_cpf``.

O código novo deve importar de ``cadastros.validadores``.
"""

from .validadores import somente_digitos, validar_cpf

__all__ = ['somente_digitos', 'validar_cpf']
