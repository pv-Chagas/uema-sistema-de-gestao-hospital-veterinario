from contas.models import PERFIS_PROFISSIONAIS, Perfil

# UC13: a direção monta a escala.
PERFIS_GESTAO_ESCALA = (Perfil.DIRECAO,)

# Todos os profissionais consultam a escala.
PERFIS_VER_ESCALA = PERFIS_PROFISSIONAIS
