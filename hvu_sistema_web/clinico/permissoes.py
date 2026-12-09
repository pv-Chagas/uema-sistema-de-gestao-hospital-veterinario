from contas.models import Perfil

# UC07, UC08, UC09: o médico-veterinário registra consulta, exames e procedimentos.
PERFIS_CLINICOS = (Perfil.VETERINARIO,)

# Exames: o técnico (laboratório/imagem) também registra resultados.
PERFIS_EXAMES = (Perfil.VETERINARIO, Perfil.TECNICO)

# Leitura do prontuário pela equipe assistencial.
PERFIS_PRONTUARIO = (Perfil.VETERINARIO, Perfil.TECNICO)
