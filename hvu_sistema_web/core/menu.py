"""Itens do menu principal, filtrados pelo perfil do usuário (RN08).

Cada etapa do roadmap acrescenta aqui os itens dos novos módulos.
"""

from dataclasses import dataclass

from django.urls import reverse

from contas.models import PERFIS_PROFISSIONAIS, Perfil

TODOS_OS_PERFIS = tuple(Perfil.values)


@dataclass(frozen=True)
class ItemMenu:
    rotulo: str
    url_name: str
    perfis: tuple = TODOS_OS_PERFIS
    descricao: str = ''
    requer_staff: bool = False

    def visivel_para(self, usuario):
        if not (usuario.is_authenticated and usuario.perfil in self.perfis):
            return False
        return usuario.is_staff or not self.requer_staff


ITENS_MENU = (
    ItemMenu('Início', 'core:inicio'),
    ItemMenu(
        'Tutores e animais',
        'cadastros:tutores',
        perfis=(*PERFIS_PROFISSIONAIS, Perfil.ADMINISTRADOR),
        descricao='Cadastro e consulta de tutores e seus animais.',
    ),
    ItemMenu(
        'Usuários',
        'contas:usuarios',
        perfis=(Perfil.ADMINISTRADOR,),
        descricao='Cadastrar, editar e desativar usuários e atribuir perfis.',
    ),
    ItemMenu(
        'Auditoria',
        'auditoria:lista',
        perfis=(Perfil.ADMINISTRADOR,),
        descricao='Registro de acessos e alterações em dados pessoais e clínicos.',
    ),
    ItemMenu(
        'Administração',
        'admin:index',
        perfis=(Perfil.ADMINISTRADOR,),
        descricao='Usuários, perfis e configurações do sistema.',
        requer_staff=True,
    ),
)


def itens_para(usuario, caminho_atual=''):
    """Lista de dicionários prontos para o template, apenas com o que o perfil pode usar."""
    itens = []
    for item in ITENS_MENU:
        if not item.visivel_para(usuario):
            continue
        url = reverse(item.url_name)
        ativo = caminho_atual == url if url == '/' else caminho_atual.startswith(url)
        itens.append({'rotulo': item.rotulo, 'url': url, 'descricao': item.descricao, 'ativo': ativo})
    return itens
