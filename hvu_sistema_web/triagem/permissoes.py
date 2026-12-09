from contas.models import Perfil

# UC04: técnico e médico-veterinário realizam a triagem.
PERFIS_TRIAGEM = (Perfil.TECNICO, Perfil.VETERINARIO)

# UC05: a fila é acompanhada pela recepção e pela equipe assistencial.
PERFIS_FILA = (Perfil.RECEPCAO, Perfil.TECNICO, Perfil.VETERINARIO)
