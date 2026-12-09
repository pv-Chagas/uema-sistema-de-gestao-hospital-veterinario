from contas.models import Perfil

# UC10: o veterinário interna e dá alta.
PERFIS_INTERNAR = (Perfil.VETERINARIO,)

# Acompanhamento dos internados e registro de evolução pela equipe de plantão.
PERFIS_PLANTAO = (Perfil.VETERINARIO, Perfil.TECNICO)
