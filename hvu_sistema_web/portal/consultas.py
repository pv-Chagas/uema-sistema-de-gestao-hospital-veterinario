"""O que o tutor pode ver: só registros marcados como visíveis (RF18, RF19, RN07)."""

from clinico.models import Exame, Procedimento
from internacao.models import EvolucaoInternacao


def exames_visiveis(animal):
    return Exame.objects.filter(
        consulta__atendimento__animal=animal, visivel_tutor=True, data_resultado__isnull=False
    ).order_by('-data_resultado')


def procedimentos_visiveis(animal):
    return Procedimento.objects.filter(consulta__atendimento__animal=animal, visivel_tutor=True).order_by('-data_hora')


def evolucoes_visiveis(animal):
    return EvolucaoInternacao.objects.filter(internacao__atendimento__animal=animal, visivel_tutor=True).order_by(
        '-data_hora'
    )


def registro_visivel(registro):
    """Indica se o registro já aparece no portal (usado também para decidir o aviso por e-mail)."""
    if isinstance(registro, Exame):
        return registro.visivel_tutor and not registro.pendente
    return bool(registro.visivel_tutor)


def animal_do_registro(registro):
    if isinstance(registro, EvolucaoInternacao):
        return registro.internacao.atendimento.animal
    return registro.consulta.atendimento.animal
