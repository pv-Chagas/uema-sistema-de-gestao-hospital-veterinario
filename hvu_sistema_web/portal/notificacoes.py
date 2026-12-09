"""Aviso por e-mail quando um registro fica visível ao tutor (RF20 – desejável).

O e-mail não traz dados clínicos (LGPD): só avisa que há novidade e leva ao portal, que exige login.
"""

import logging

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone

from clinico.models import Exame, Procedimento
from internacao.models import EvolucaoInternacao

from .consultas import animal_do_registro, registro_visivel
from .models import NotificacaoTutor

logger = logging.getLogger(__name__)


def notificar_tutor(registro):
    if not registro_visivel(registro):
        return False
    animal = animal_do_registro(registro)
    tutor = animal.tutor
    if not tutor.email or tutor.usuario_id is None:
        return False
    tipo = ContentType.objects.get_for_model(registro)
    if NotificacaoTutor.objects.filter(content_type=tipo, object_id=registro.pk).exists():
        return False
    link = settings.HVU_URL_BASE.rstrip('/') + reverse('portal:animal', args=[animal.pk])
    try:
        with transaction.atomic():
            NotificacaoTutor.objects.create(
                tutor=tutor, content_type=tipo, object_id=registro.pk, email=tutor.email, enviada_em=timezone.now()
            )
    except IntegrityError:  # outro processo já avisou
        return False
    try:
        send_mail(
            subject=f'HVU/UEMA: novo registro de {animal.nome}',
            message=(
                f'Olá, {tutor.nome}.\n\n'
                f'Há um novo registro do atendimento de {animal.nome} disponível no portal do tutor:\n{link}\n\n'
                'Por segurança, os detalhes só podem ser vistos após o login.\n\n'
                'Hospital Veterinário Universitário – UEMA'
            ),
            from_email=None,
            recipient_list=[tutor.email],
        )
    except Exception:  # o atendimento não pode falhar por causa do e-mail
        logger.exception('Falha ao enviar aviso ao tutor %s', tutor.pk)
        NotificacaoTutor.objects.filter(content_type=tipo, object_id=registro.pk).delete()
        return False
    return True


@receiver(post_save, sender=Exame)
@receiver(post_save, sender=Procedimento)
@receiver(post_save, sender=EvolucaoInternacao)
def _ao_salvar_registro(sender, instance, **kwargs):
    transaction.on_commit(lambda: notificar_tutor(instance))
