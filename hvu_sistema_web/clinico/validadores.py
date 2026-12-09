"""Validação dos anexos de exames: PDF ou imagem (RF11)."""

import os

from django.conf import settings
from django.core.exceptions import ValidationError

# Assinatura (primeiros bytes) de cada formato aceito: não confia só na extensão do arquivo
ASSINATURAS = {
    '.pdf': (b'%PDF-',),
    '.png': (b'\x89PNG\r\n\x1a\n',),
    '.jpg': (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
}


def tamanho_maximo_bytes():
    return getattr(settings, 'HVU_TAMANHO_MAXIMO_ANEXO_MB', 10) * 1024 * 1024


def validar_anexo_exame(arquivo):
    extensao = os.path.splitext(arquivo.name)[1].lower()
    if extensao not in ASSINATURAS:
        raise ValidationError('Envie um arquivo PDF, JPG ou PNG.', code='extensao')
    if arquivo.size > tamanho_maximo_bytes():
        limite = tamanho_maximo_bytes() // (1024 * 1024)
        raise ValidationError(f'O arquivo deve ter no máximo {limite} MB.', code='tamanho')
    posicao = arquivo.tell() if hasattr(arquivo, 'tell') else 0
    arquivo.seek(0)
    inicio = arquivo.read(16)
    arquivo.seek(posicao)
    if not any(inicio.startswith(assinatura) for assinatura in ASSINATURAS[extensao]):
        raise ValidationError('O conteúdo do arquivo não corresponde a um PDF ou imagem válido.', code='conteudo')
