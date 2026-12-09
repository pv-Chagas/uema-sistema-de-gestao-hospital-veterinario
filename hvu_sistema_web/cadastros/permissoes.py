"""Quem pode ver e alterar cadastros de tutores e animais (RN08, RN11, RNF09)."""

from contas.models import Perfil

# UC01: a recepção mantém os cadastros.
PERFIS_EDICAO = (Perfil.RECEPCAO,)

# Equipe assistencial consulta os dados para o atendimento.
PERFIS_CONSULTA = (Perfil.RECEPCAO, Perfil.TECNICO, Perfil.VETERINARIO)

# UC15 · RF25: importação de cadastros em lote.
PERFIS_IMPORTACAO = (Perfil.ADMINISTRADOR,)
