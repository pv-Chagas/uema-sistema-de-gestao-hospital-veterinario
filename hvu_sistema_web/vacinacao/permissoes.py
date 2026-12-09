from contas.models import Perfil

# UC06: técnico e médico-veterinário aplicam vacinas e realizam testes rápidos.
PERFIS_VACINACAO = (Perfil.TECNICO, Perfil.VETERINARIO)

# Doses a vencer: a recepção também consulta, para avisar os tutores.
PERFIS_DOSES = (Perfil.RECEPCAO, Perfil.TECNICO, Perfil.VETERINARIO)
