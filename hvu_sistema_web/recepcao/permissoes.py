from contas.models import Perfil

# UC02 / UC03: a recepção agenda e registra a chegada.
PERFIS_RECEPCAO = (Perfil.RECEPCAO,)

# Veterinários consultam a agenda.
PERFIS_AGENDA = (Perfil.RECEPCAO, Perfil.VETERINARIO)
