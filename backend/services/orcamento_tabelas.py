"""Leitura de colunas explícitas em PDFs com texto posicionável."""
import re
from decimal import Decimal, InvalidOperation

from .orcamento_leitura import DINHEIRO, moeda, numero, simples


def _linhas_posicionadas(pagina):
    grupos = []
    for palavra in sorted(pagina.extract_words(), key=lambda p: (p['top'], p['x0'])):
        y = palavra['top']
        if grupos and abs(grupos[-1][0] - y) <= 3:
            grupos[-1][1].append(palavra)
        else:
            grupos.append([y, [palavra]])
    return [sorted(linha, key=lambda p: p['x0']) for _, linha in grupos]


def normalizar_texto_pdf(pagina, texto):
    """Une fragmentos numéricos cujas caixas se tocam na camada de texto."""
    if not re.search(r'\d\s+\d{1,3},\d{2}', texto):
        return texto
    for linha in _linhas_posicionadas(pagina):
        partes = []
        for i, palavra in enumerate(linha):
            atual = palavra['text']
            if i and re.fullmatch(r'\d+', linha[i-1]['text']) and re.fullmatch(r'\d{1,3},\d{2}', atual):
                if palavra['x0'] - linha[i-1]['x1'] <= .5:
                    partes[-1] += atual
                    continue
            partes.append(atual)
        original = ' '.join(p['text'] for p in linha)
        corrigida = ' '.join(partes)
        if original != corrigida:
            texto = texto.replace(original, corrigida, 1)
    return texto


def extrair_tabelas(pagina):
    """Retorna itens apenas de linhas com descrição, quantidade e total explícitos."""
    itens, colunas = [], None
    for linha in _linhas_posicionadas(pagina):
        palavras = [simples(p['text']).strip('.:') for p in linha]
        descricao = next((i for i, p in enumerate(palavras) if p == 'DESCRICAO'), None)
        quantidade = next((i for i, p in enumerate(palavras) if p in ('QTDE', 'QTD', 'QUANT', 'QUANTIDADE')), None)
        if descricao is not None and quantidade is not None and quantidade < descricao:
            preco = next((i for i in range(descricao + 1, len(linha))
                          if palavras[i] in ('PRECO', 'VALOR', 'VLR', 'UNITARIO', 'TOTAL')), None)
            if preco is not None:
                fim_nome = next((i for i in range(descricao + 1, preco)
                                 if palavras[i] in ('MARCA', 'REFERENCIA', 'TECNICO')), preco)
                colunas = ('quantidade-primeiro', linha[quantidade]['x0'] - 4,
                           linha[quantidade + 1]['x0'] - 4, linha[descricao]['x0'] - 3,
                           linha[fim_nome]['x0'] - 3, linha[preco]['x0'] - 4)
                continue
        if descricao is not None and quantidade is not None and 'TOTAL' in palavras:
            extras = {'MARCA', 'REFERENCIA', 'LOCALIZACAO', 'TECNICO', 'UN', 'QTDE', 'QTD', 'QUANTIDADE'}
            fim = next((i for i in range(descricao + 1, len(linha)) if palavras[i] in extras), None)
            if fim is not None and descricao < fim <= quantidade:
                colunas = ('descricao-primeiro', linha[descricao]['x0'] - 3, linha[fim]['x0'] - 3,
                           linha[quantidade]['x0'] - 4)
                continue
        if not colunas:
            continue
        texto = ' '.join(p['text'] for p in linha)
        if re.match(r'^(?:TOTAL|SUB.?TOTAL|DESCONTO|OBSERVA|ASSINATURA)\b', simples(texto)) or re.search(r'REGISTROS LISTADOS', simples(texto)):
            colunas = None
            continue
        if colunas[0] == 'quantidade-primeiro':
            _, inicio_qtd, fim_qtd, inicio, fim, inicio_preco = colunas
            faixa_qtd = ' '.join(p['text'] for p in linha if inicio_qtd <= p['x0'] < fim_qtd)
            qtd = re.fullmatch(r'\d+(?:[,.]\d{1,3})?', faixa_qtd)
            nome = ' '.join(p['text'] for p in linha if inicio <= p['x0'] < fim)
            cauda = ' '.join(p['text'] for p in linha if p['x0'] >= inicio_preco)
            valores = list(DINHEIRO.finditer(cauda))
            quantidade_texto = qtd.group() if qtd else ''
        else:
            _, inicio, fim, inicio_qtd = colunas
            nome = ' '.join(p['text'] for p in linha if inicio <= p['x0'] < fim)
            cauda = ' '.join(p['text'] for p in linha if p['x0'] >= inicio_qtd)
            qtd = re.match(r'^(\d+(?:[,.]\d{1,3})?)(?:\s|$)', cauda)
            valores = list(DINHEIRO.finditer(cauda[qtd.end():] if qtd else ''))
            quantidade_texto = qtd[1] if qtd else ''
        if not nome or not qtd or not valores:
            continue
        try:
            q = numero(quantidade_texto)
            montantes = [numero(v.group()) for v in valores]
            total = montantes[-1]
            if not 0 < q <= 10000 or total <= 0:
                continue
            unitario = montantes[-2] if len(montantes) >= 2 else total / q
            if abs(q * Decimal(moeda(unitario).replace(',', '.')) - total) > Decimal('0.02'):
                continue
        except (InvalidOperation, ZeroDivisionError):
            continue
        itens.append({'name': nome, 'qty': str(q).replace('.', ','), 'price': moeda(unitario),
                      'line_total': moeda(total), 'line_validated': True,
                      'unit_derived': len(montantes) == 1})
    return itens


def tabelas_pdf(conteudo):
    import io
    import pdfplumber

    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        return [item for pagina in pdf.pages for item in extrair_tabelas(pagina)]
