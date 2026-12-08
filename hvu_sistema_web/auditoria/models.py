"""Log de auditoria (RF24) imutável e retido por no mínimo 5 anos (RNF10)."""

from django.conf import settings
from django.db import models


class RegistroImutavelError(Exception):
    """Registros de auditoria não podem ser alterados nem excluídos (RNF10)."""

    def __init__(self, mensagem='Registros de auditoria não podem ser alterados nem excluídos.'):
        super().__init__(mensagem)


class RegistroAuditoriaQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise RegistroImutavelError

    def delete(self):
        raise RegistroImutavelError

    def bulk_update(self, objs, fields, batch_size=None):
        raise RegistroImutavelError


class Acao(models.TextChoices):
    LOGIN = 'LOGIN', 'Login'
    LOGIN_FALHOU = 'LOGIN_FALHOU', 'Login recusado'
    LOGOUT = 'LOGOUT', 'Logout'
    ACESSO = 'ACESSO', 'Acesso a dados'
    CRIACAO = 'CRIACAO', 'Criação'
    ALTERACAO = 'ALTERACAO', 'Alteração'
    EXCLUSAO = 'EXCLUSAO', 'Exclusão'


class RegistroAuditoria(models.Model):
    """Classe RegistroAuditoria do diagrama de classes (Usuario 1 — gera — 0..* RegistroAuditoria)."""

    data_hora = models.DateTimeField('data e hora', auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='usuário',
        on_delete=models.PROTECT,  # usuários com histórico não podem ser apagados, só desativados
        null=True,
        blank=True,
        related_name='registros_auditoria',
    )
    usuario_email = models.CharField('e-mail do usuário', max_length=254, blank=True)
    acao = models.CharField('ação', max_length=20, choices=Acao.choices, db_index=True)
    entidade = models.CharField('entidade', max_length=100, blank=True, db_index=True)
    objeto_id = models.CharField('identificador do registro', max_length=64, blank=True)
    descricao = models.CharField('descrição', max_length=255, blank=True)
    detalhes = models.JSONField('detalhes', default=dict, blank=True)
    ip = models.GenericIPAddressField('IP', null=True, blank=True)

    objects = RegistroAuditoriaQuerySet.as_manager()

    class Meta:
        verbose_name = 'registro de auditoria'
        verbose_name_plural = 'registros de auditoria'
        ordering = ['-data_hora', '-id']
        default_permissions = ('view',)

    def __str__(self):
        return f'{self.data_hora:%d/%m/%Y %H:%M} · {self.usuario_email or "sistema"} · {self.get_acao_display()}'

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RegistroImutavelError
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RegistroImutavelError
