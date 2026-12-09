from contas.models import Perfil

# UC15: professor e veterinário pedem dados; a direção autoriza (RF23).
PERFIS_SOLICITAR_EXPORTACAO = (Perfil.PROFESSOR, Perfil.VETERINARIO)
PERFIS_AUTORIZAR_EXPORTACAO = (Perfil.DIRECAO,)
