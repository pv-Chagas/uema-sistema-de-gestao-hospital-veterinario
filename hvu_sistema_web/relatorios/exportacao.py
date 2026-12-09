"""Exportação dos relatórios em CSV e PDF (RF21)."""

import csv
import io

from django.http import HttpResponse
from django.utils import timezone


def _nome_arquivo(relatorio, extensao):
    return f'relatorio-hvu-{relatorio.inicio:%Y%m%d}-{relatorio.fim:%Y%m%d}.{extensao}'


def resposta_csv(relatorio):
    resposta = HttpResponse(content_type='text/csv; charset=utf-8')
    resposta['Content-Disposition'] = f'attachment; filename="{_nome_arquivo(relatorio, "csv")}"'
    resposta.write('﻿')  # BOM: o Excel abre os acentos corretamente
    escritor = csv.writer(resposta, delimiter=';')
    escritor.writerow(['Relatório HVU/UEMA', f'{relatorio.inicio:%d/%m/%Y} a {relatorio.fim:%d/%m/%Y}'])
    for rotulo, valor in relatorio.resumo:
        escritor.writerow(['Resumo', rotulo, valor])
    for secao in relatorio.secoes:
        escritor.writerow([])
        escritor.writerow([secao.titulo])
        escritor.writerow(secao.colunas)
        escritor.writerows(secao.linhas)
    return resposta


def resposta_pdf(relatorio):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    documento = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title='Relatório HVU/UEMA',
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    estilos = getSampleStyleSheet()
    estilo_tabela = TableStyle(
        [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e6f0fa')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#c8d2dc')),
            ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
        ]
    )
    conteudo = [
        Paragraph('Hospital Veterinário Universitário – UEMA', estilos['Title']),
        Paragraph(f'Relatório de {relatorio.inicio:%d/%m/%Y} a {relatorio.fim:%d/%m/%Y}', estilos['Heading2']),
        Paragraph(f'Gerado em {timezone.localtime():%d/%m/%Y %H:%M}', estilos['Normal']),
        Spacer(1, 0.4 * cm),
        Table(
            [['Indicador', 'Valor'], *[[r, str(v)] for r, v in relatorio.resumo]], style=estilo_tabela, hAlign='LEFT'
        ),
    ]
    for secao in relatorio.secoes:
        conteudo += [Spacer(1, 0.5 * cm), Paragraph(secao.titulo, estilos['Heading3'])]
        if secao.nota:
            conteudo.append(Paragraph(secao.nota, estilos['Italic']))
        if secao.linhas:
            dados = [secao.colunas, *[[str(c) for c in linha] for linha in secao.linhas]]
            conteudo.append(Table(dados, style=estilo_tabela, hAlign='LEFT', repeatRows=1))
        else:
            conteudo.append(Paragraph('Sem registros no período.', estilos['Normal']))
    documento.build(conteudo)
    resposta = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    resposta['Content-Disposition'] = f'attachment; filename="{_nome_arquivo(relatorio, "pdf")}"'
    return resposta
