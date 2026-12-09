"""Itens do menu principal, filtrados pelo perfil do usuário (RN08).

Cada etapa do roadmap acrescenta aqui os itens dos novos módulos.
"""

from dataclasses import dataclass

from django.urls import reverse

from cadastros.permissoes import PERFIS_CONSULTA as PERFIS_CADASTROS
from cadastros.permissoes import PERFIS_IMPORTACAO
from clinico.permissoes import PERFIS_CLINICOS, PERFIS_EXAMES, PERFIS_HISTORICO
from contas.models import Perfil
from escalas.permissoes import PERFIS_VER_ESCALA
from internacao.permissoes import PERFIS_PLANTAO
from pesquisa.permissoes import PERFIS_AUTORIZAR_EXPORTACAO, PERFIS_SOLICITAR_EXPORTACAO
from portal.permissoes import PERFIS_ATENDER_SOLICITACOES, PERFIS_TUTOR
from recepcao.permissoes import PERFIS_AGENDA, PERFIS_RECEPCAO
from relatorios.permissoes import PERFIS_RELATORIOS
from triagem.permissoes import PERFIS_FILA, PERFIS_TRIAGEM
from vacinacao.permissoes import PERFIS_DOSES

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


# Ícone de cada módulo (símbolos em core/templates/core/_icones.html)
ICONES = {
    'core:inicio': 'casa',
    'recepcao:painel': 'prancheta',
    'recepcao:agenda': 'calendario',
    'triagem:aguardando': 'pulso',
    'triagem:fila': 'lista',
    'clinico:consultorio': 'estetoscopio',
    'clinico:exames_pendentes': 'frasco',
    'internacao:lista': 'leito',
    'vacinacao:doses': 'seringa',
    'clinico:historico': 'livro',
    'escalas:semana': 'relogio',
    'portal:inicio': 'pata',
    'portal:meus_dados': 'usuario',
    'cadastros:tutores': 'pessoas',
    'cadastros:animais': 'pata',
    'portal:solicitacoes': 'escudo',
    'relatorios:painel': 'grafico',
    'pesquisa:lista': 'banco',
    'cadastros:importar': 'enviar',
    'contas:usuarios': 'pessoas',
    'auditoria:lista': 'documento',
    'admin:index': 'ajustes',
}


ITENS_MENU = (
    ItemMenu('Início', 'core:inicio'),
    ItemMenu(
        'Recepção',
        'recepcao:painel',
        perfis=PERFIS_RECEPCAO,
        descricao='Consultas do dia, chegadas e atendimentos aguardando triagem.',
    ),
    ItemMenu(
        'Agenda',
        'recepcao:agenda',
        perfis=PERFIS_AGENDA,
        descricao='Agendar, remarcar e cancelar consultas.',
    ),
    ItemMenu(
        'Triagem',
        'triagem:aguardando',
        perfis=PERFIS_TRIAGEM,
        descricao='Animais que chegaram e aguardam triagem.',
    ),
    ItemMenu(
        'Fila',
        'triagem:fila',
        perfis=PERFIS_FILA,
        descricao='Fila por gravidade e ordem de chegada, atualizada automaticamente.',
    ),
    ItemMenu(
        'Consultório',
        'clinico:consultorio',
        perfis=PERFIS_CLINICOS,
        descricao='Chamar o próximo da fila e registrar consultas, exames e procedimentos.',
    ),
    ItemMenu(
        'Exames',
        'clinico:exames_pendentes',
        perfis=PERFIS_EXAMES,
        descricao='Exames aguardando resultado.',
    ),
    ItemMenu(
        'Internação',
        'internacao:lista',
        perfis=PERFIS_PLANTAO,
        descricao='Animais internados, evoluções e alta.',
    ),
    ItemMenu(
        'Vacinas',
        'vacinacao:doses',
        perfis=PERFIS_DOSES,
        descricao='Doses vencidas ou a vencer nos próximos 7 dias.',
    ),
    ItemMenu(
        'Histórico clínico',
        'clinico:historico',
        perfis=PERFIS_HISTORICO,
        descricao='Linha do tempo de cada animal: consultas, exames, internações e vacinas.',
    ),
    ItemMenu(
        'Escala',
        'escalas:semana',
        perfis=PERFIS_VER_ESCALA,
        descricao='Escala semanal por turno, com plantões de fim de semana.',
    ),
    ItemMenu(
        'Meus animais',
        'portal:inicio',
        perfis=PERFIS_TUTOR,
        descricao='Exames, procedimentos e boletins liberados pela equipe do HVU.',
    ),
    ItemMenu(
        'Meus dados',
        'portal:meus_dados',
        perfis=PERFIS_TUTOR,
        descricao='Seus dados cadastrais e pedidos de cópia ou correção (LGPD).',
    ),
    ItemMenu(
        'Tutores',
        'cadastros:tutores',
        perfis=PERFIS_CADASTROS,
        descricao='Cadastro de tutores, com consentimento LGPD.',
    ),
    ItemMenu(
        'Animais',
        'cadastros:animais',
        perfis=PERFIS_CADASTROS,
        descricao='Pacientes do hospital e seus tutores.',
    ),
    ItemMenu(
        'Solicitações LGPD',
        'portal:solicitacoes',
        perfis=PERFIS_ATENDER_SOLICITACOES,
        descricao='Pedidos de tutores para cópia ou correção dos dados.',
    ),
    ItemMenu(
        'Indicadores',
        'relatorios:painel',
        perfis=PERFIS_RELATORIOS,
        descricao='Indicadores do dia e relatórios por período (CSV e PDF).',
    ),
    ItemMenu(
        'Dados para pesquisa',
        'pesquisa:lista',
        perfis=PERFIS_SOLICITAR_EXPORTACAO + PERFIS_AUTORIZAR_EXPORTACAO,
        descricao='Exportação anonimizada mediante autorização da direção.',
    ),
    ItemMenu(
        'Importar cadastros',
        'cadastros:importar',
        perfis=PERFIS_IMPORTACAO,
        descricao='Tutores e animais a partir de planilha CSV.',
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
    """Lista de dicionários prontos para o template, apenas com o que o perfil pode usar.

    Só o item com o endereço mais específico que contém a página atual fica marcado como ativo
    (ex.: em ``/triagem/fila/`` o ativo é "Fila", não "Triagem").
    """
    itens = []
    for item in ITENS_MENU:
        if not item.visivel_para(usuario):
            continue
        url = reverse(item.url_name)
        itens.append(
            {
                'rotulo': item.rotulo,
                'url': url,
                'descricao': item.descricao,
                'icone': ICONES.get(item.url_name, 'casa'),
                'ativo': False,
            }
        )
    candidatos = [
        i for i in itens if (caminho_atual == i['url'] if i['url'] == '/' else caminho_atual.startswith(i['url']))
    ]
    if candidatos:
        max(candidatos, key=lambda i: len(i['url']))['ativo'] = True
    return itens
