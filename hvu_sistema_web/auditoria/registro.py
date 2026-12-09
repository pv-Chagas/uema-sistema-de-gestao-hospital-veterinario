"""Auditoria automática de criação, alteração e exclusão de modelos (RF24).

Cada app chama ``auditar(Modelo, ...)`` no seu ``AppConfig.ready()`` para os
modelos com dados pessoais ou clínicos.
"""

from django.db.models.signals import post_delete, post_save, pre_save

from .models import Acao
from .servicos import nome_entidade, registrar

MASCARA = '••••••'
_configuracoes = {}


def _valor(instancia, campo):
    valor = getattr(instancia, campo.attname)
    if valor is None or isinstance(valor, bool | int | float | str):
        return valor
    return str(valor)


def _campos(modelo):
    return [c for c in modelo._meta.concrete_fields if not c.primary_key]


def _foto(instancia, config):
    return {c.name: _valor(instancia, c) for c in _campos(type(instancia)) if c.name not in config['ignorar']}


def _mascarar(dados, config):
    return {nome: (MASCARA if nome in config['mascarar'] else valor) for nome, valor in dados.items()}


def _antes_de_salvar(sender, instance, raw=False, **kwargs):
    if raw or instance._state.adding or instance.pk is None:
        instance._auditoria_antes = None
        return
    anterior = sender._default_manager.filter(pk=instance.pk).first()
    instance._auditoria_antes = _foto(anterior, _configuracoes[sender]) if anterior else None


def _depois_de_salvar(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    config = _configuracoes[sender]
    depois = _foto(instance, config)
    if created:
        registrar(
            Acao.CRIACAO,
            entidade=nome_entidade(instance),
            objeto_id=instance.pk,
            descricao=f'Criou {instance._meta.verbose_name}: {instance}',
            detalhes={'campos': _mascarar(depois, config)},
        )
        return
    antes = getattr(instance, '_auditoria_antes', None) or {}
    alteracoes = {
        nome: {'antes': antes.get(nome), 'depois': valor} for nome, valor in depois.items() if antes.get(nome) != valor
    }
    if not alteracoes:
        return
    for nome in alteracoes.keys() & config['mascarar']:
        alteracoes[nome] = {'antes': MASCARA, 'depois': MASCARA}
    registrar(
        Acao.ALTERACAO,
        entidade=nome_entidade(instance),
        objeto_id=instance.pk,
        descricao=f'Alterou {instance._meta.verbose_name}: {instance}',
        detalhes={'alteracoes': alteracoes},
    )


def _depois_de_excluir(sender, instance, **kwargs):
    config = _configuracoes[sender]
    registrar(
        Acao.EXCLUSAO,
        entidade=nome_entidade(instance),
        objeto_id=instance.pk,
        descricao=f'Excluiu {instance._meta.verbose_name}: {instance}',
        detalhes={'campos': _mascarar(_foto(instance, config), config)},
    )


def auditar(modelo, ignorar=(), mascarar=()):
    """Passa a registrar criação, alteração e exclusão de ``modelo``.

    ``ignorar``: campos que não geram registro (ex.: ``last_login``).
    ``mascarar``: campos cujo valor não é gravado no log (ex.: ``password``).
    """
    _configuracoes[modelo] = {'ignorar': set(ignorar), 'mascarar': set(mascarar)}
    uid = f'auditoria:{modelo._meta.label}'
    pre_save.connect(_antes_de_salvar, sender=modelo, dispatch_uid=f'{uid}:pre_save')
    post_save.connect(_depois_de_salvar, sender=modelo, dispatch_uid=f'{uid}:post_save')
    post_delete.connect(_depois_de_excluir, sender=modelo, dispatch_uid=f'{uid}:post_delete')


def modelos_auditados():
    return set(_configuracoes)
