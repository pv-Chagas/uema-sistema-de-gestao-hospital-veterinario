"""Portal do tutor: solicitações de titular (LGPD · RNF09) e avisos por e-mail (RF20)."""

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone

from cadastros.models import Tutor


class TipoSolicitacao(models.TextChoices):
    ACESSO = 'ACESSO', 'Cópia dos meus dados'
    CORRECAO = 'CORRECAO', 'Correção de dados'


class StatusSolicitacao(models.TextChoices):
    ABERTA = 'ABERTA', 'Aberta'
    ATENDIDA = 'ATENDIDA', 'Atendida'
    RECUSADA = 'RECUSADA', 'Recusada'


class SolicitacaoDados(models.Model):
    tutor = models.ForeignKey(Tutor, verbose_name='tutor', on_delete=models.CASCADE, related_name='solicitacoes')
    tipo = models.CharField('tipo', max_length=10, choices=TipoSolicitacao.choices)
    descricao = models.TextField('descrição', help_text='Para correções, informe o dado certo.')
    status = models.CharField('situação', max_length=10, choices=StatusSolicitacao.choices, default='ABERTA')
    criada_em = models.DateTimeField('aberta em', default=timezone.now)
    resposta = models.TextField('resposta', blank=True)
    respondida_em = models.DateTimeField('respondida em', null=True, blank=True)
    respondida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='respondida por',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='+',
    )

    class Meta:
        verbose_name = 'solicitação de dados'
        verbose_name_plural = 'solicitações de dados'
        ordering = ['-criada_em']

    def __str__(self):
        return f'{self.get_tipo_display()} · {self.tutor.nome}'

    @property
    def aberta(self):
        return self.status == StatusSolicitacao.ABERTA


class NotificacaoTutor(models.Model):
    """Registro dos avisos enviados, para não repetir o e-mail do mesmo registro (RF20)."""

    tutor = models.ForeignKey(Tutor, verbose_name='tutor', on_delete=models.CASCADE, related_name='notificacoes')
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    registro = GenericForeignKey('content_type', 'object_id')
    email = models.EmailField('e-mail')
    enviada_em = models.DateTimeField('enviada em', default=timezone.now)

    class Meta:
        verbose_name = 'aviso ao tutor'
        verbose_name_plural = 'avisos ao tutor'
        constraints = [models.UniqueConstraint(fields=['content_type', 'object_id'], name='aviso_unico_por_registro')]

    def __str__(self):
        return f'Aviso a {self.tutor.nome} · {timezone.localtime(self.enviada_em):%d/%m/%Y %H:%M}'
