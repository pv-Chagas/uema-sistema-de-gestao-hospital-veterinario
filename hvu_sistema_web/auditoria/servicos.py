"""Funções para gravar registros de auditoria (RF24)."""

from .contexto import ip_da_requisicao, requisicao_atual
from .models import Acao, RegistroAuditoria


def _usuario_da_requisicao(request):
    usuario = getattr(request, 'user', None)
    if usuario is not None and usuario.is_authenticated:
        return usuario
    return None


def registrar(acao, *, usuario=None, request=None, entidade='', objeto_id='', descricao='', detalhes=None):
    """Grava um registro. Sem ``usuario``/``request``, usa a requisição atual (se houver)."""
    request = request or requisicao_atual()
    if usuario is None:
        usuario = _usuario_da_requisicao(request)
    return RegistroAuditoria.objects.create(
        acao=acao,
        usuario=usuario,
        usuario_email=getattr(usuario, 'email', '') or '',
        entidade=entidade,
        objeto_id='' if objeto_id is None else str(objeto_id),
        descricao=descricao[:255],
        detalhes=detalhes or {},
        ip=ip_da_requisicao(request),
    )


def nome_entidade(obj_ou_modelo):
    return obj_ou_modelo._meta.label


def registrar_acesso(request, obj, descricao=''):
    """Registra a visualização de dados pessoais ou clínicos de ``obj`` (RF24)."""
    return registrar(
        Acao.ACESSO,
        request=request,
        entidade=nome_entidade(obj),
        objeto_id=obj.pk,
        descricao=descricao or f'Visualizou {obj._meta.verbose_name}: {obj}',
    )


class AuditarAcessoMixin:
    """Para DetailView/UpdateView: registra o acesso ao objeto exibido em requisições GET."""

    def get(self, request, *args, **kwargs):
        resposta = super().get(request, *args, **kwargs)
        objeto = getattr(self, 'object', None)
        if objeto is not None and resposta.status_code == 200:
            registrar_acesso(request, objeto)
        return resposta
