from datetime import timedelta

from django.db import transaction

from .models import Escala


@transaction.atomic
def copiar_semana(origem, destino):
    """Copia a escala da semana ``origem`` (segunda) para ``destino`` (segunda); ignora o que já existe."""
    criadas = 0
    deslocamento = destino - origem
    for escala in Escala.objects.filter(data__gte=origem, data__lt=origem + timedelta(days=7)):
        _, nova = Escala.objects.get_or_create(
            profissional_id=escala.profissional_id,
            data=escala.data + deslocamento,
            turno=escala.turno,
            defaults={'funcao': escala.funcao, 'observacao': escala.observacao},
        )
        criadas += nova
    return criadas
