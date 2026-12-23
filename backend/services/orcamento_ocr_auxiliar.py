"""Recupera linhas de cortesia com OCR local do Windows quando disponível."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from statistics import mean, median

from .orcamento_leitura import moeda, numero, simples


def _cortesias(palavras, existentes):
    """Exige quantidade, preço zero e total zero em colunas explícitas."""
    def centro(p):
        return p['x'] + p['width'] / 2, p['y'] + p['height'] / 2

    def rotulo(p):
        return re.sub(r'[^A-Z]', '', simples(p['text']))

    descricao = next((p for p in palavras if rotulo(p).startswith('DESCR')), None)
    if not descricao:
        return []
    xd, yd = centro(descricao)

    def cabecalho(nomes, depois=0):
        candidatos = [p for p in palavras if rotulo(p) in nomes
                      and centro(p)[0] > depois and abs(centro(p)[1] - yd) < 100]
        return min(candidatos, key=lambda p: abs(centro(p)[1] - yd), default=None)

    codigo = cabecalho(('CODIGO',))
    qtd = cabecalho(('QTD', 'QTDE', 'QUANTIDADE'), xd)
    preco = cabecalho(('PRECO', 'UNITARIO', 'VLR'), centro(qtd)[0] if qtd else xd)
    total = cabecalho(('TOTAL',), centro(preco)[0] if preco else xd)
    if not all((codigo, qtd, preco, total)):
        return []
    pontos = [centro(p) for p in (codigo, descricao, qtd, preco, total)]
    mx, my = mean(x for x, _ in pontos), mean(y for _, y in pontos)
    divisor = sum((x - mx) ** 2 for x, _ in pontos)
    if not divisor:
        return []
    inclinacao = sum((x - mx) * (y - my) for x, y in pontos) / divisor

    def altura_corrigida(p):
        x, y = centro(p)
        return y - inclinacao * (x - mx)

    xc, _ = centro(codigo)
    xq, _ = centro(qtd)
    xp, _ = centro(preco)
    xt, _ = centro(total)
    limite_codigo = (xc + xd) / 2
    limite_qtd = xq - (xp - xq) * .45
    limite_preco, limite_total = (xq + xp) / 2, (xp + xt) / 2
    margem = median(p['height'] for p in (descricao, qtd, preco, total)) * 1.15
    acima = altura_corrigida(descricao) + margem
    codigos = [p for p in palavras if re.fullmatch(r'\d{1,6}', p['text'])
               and centro(p)[0] < limite_codigo and altura_corrigida(p) > acima]
    ja_lidos = {simples(item.get('name', '')) for item in existentes}
    resultado = []
    for c in sorted(codigos, key=altura_corrigida):
        y = altura_corrigida(c)
        nome = ' '.join(p['text'] for p in sorted(palavras, key=lambda p: p['x'])
                        if descricao['x'] - 10 <= centro(p)[0] < limite_qtd
                        and abs(altura_corrigida(p) - y) < margem * .75)
        if len(re.findall(r'[A-Za-zÀ-ÿ]', nome)) < 3 or 'TOTAL' in simples(nome):
            continue
        if any(simples(nome) in n or n in simples(nome) for n in ja_lidos if n):
            continue

        def mais_proximo(inicio, fim, padrao):
            opcoes = [p for p in palavras if inicio <= centro(p)[0] < fim
                      and re.fullmatch(padrao, p['text'])
                      and abs(altura_corrigida(p) - y) < margem]
            return min(opcoes, key=lambda p: abs(altura_corrigida(p) - y), default=None)

        quantidade = mais_proximo(limite_qtd, limite_preco, r'\d{1,3}(?:[,.]\d{1,3})?')
        unitario = mais_proximo(limite_preco, limite_total, r'\d+[,.]\d{2}')
        valor = mais_proximo(limite_total, float('inf'), r'\d+[,.]\d{2}')
        if quantidade and unitario and valor and numero(unitario['text']) == numero(valor['text']) == 0:
            if numero(quantidade['text']) > 0:
                resultado.append(f"{quantidade['text']} {nome} 0,00 0,00")
    return resultado


def _ler_palavras(imagem):
    """O recurso é opcional e falha de forma segura quando o OCR do Windows não existe."""
    if os.name != 'nt':
        return []
    try:
        from PIL import ImageFilter, ImageOps

        auxiliar = ImageOps.autocontrast(imagem.convert('L'))
        escala = min(2, 2600 / max(auxiliar.size))
        auxiliar = auxiliar.resize((max(1, round(auxiliar.width * escala)),
                                     max(1, round(auxiliar.height * escala))))
        auxiliar = auxiliar.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=3))
        with tempfile.TemporaryDirectory(prefix='orcamento-ocr-') as pasta:
            caminho = Path(pasta) / 'pagina.png'
            auxiliar.convert('RGB').save(caminho)
            script = Path(__file__).with_name('orcamento_ocr_windows.ps1')
            processo = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(script), str(caminho)],
                capture_output=True, timeout=35, check=True,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        linhas = json.loads(processo.stdout.decode('utf-8-sig'))
        return [p for linha in linhas for p in linha.get('words', [])]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return []


def ler_cortesias(imagem, existentes):
    return _cortesias(_ler_palavras(imagem), existentes)


def _tabela(palavras):
    """Aceita uma tabela auxiliar somente quando todas as linhas fecham com o total."""
    def centro(p):
        return p['x'] + p['width'] / 2, p['y'] + p['height'] / 2

    def rotulo(p):
        return re.sub(r'[^A-Z]', '', simples(p['text']))

    descricao = next((p for p in palavras if rotulo(p).startswith('DESCR')), None)
    if not descricao:
        return None
    xd, yd = centro(descricao)

    def cabecalho(nomes, depois=0):
        opcoes = [p for p in palavras if rotulo(p) in nomes and centro(p)[0] > depois
                  and abs(centro(p)[1] - yd) < 100]
        return min(opcoes, key=lambda p: abs(centro(p)[1] - yd), default=None)

    codigo = cabecalho(('CODIGO',))
    qtd = cabecalho(('QTD', 'QTDE', 'QUANTIDADE'), xd)
    preco = cabecalho(('PRECO', 'UNITARIO', 'VLR'), centro(qtd)[0] if qtd else xd)
    total = cabecalho(('TOTAL',), centro(preco)[0] if preco else xd)
    if not all((codigo, qtd, preco, total)):
        return None
    pontos = [centro(p) for p in (codigo, descricao, qtd, preco, total)]
    mx, my = mean(x for x, _ in pontos), mean(y for _, y in pontos)
    divisor = sum((x - mx) ** 2 for x, _ in pontos)
    if not divisor:
        return None
    inclinacao = sum((x - mx) * (y - my) for x, y in pontos) / divisor

    def altura(p):
        x, y = centro(p)
        return y - inclinacao * (x - mx)

    xc, xq, xp, xt = (centro(p)[0] for p in (codigo, qtd, preco, total))
    limite_codigo = (xc + xd) / 2
    inicio_qtd = xq - (xp - xq) * .45
    inicio_preco, inicio_total = (xq + xp) / 2, (xp + xt) / 2
    inicio = altura(descricao) + 25
    margem = median(p['height'] for p in (descricao, qtd, preco, total)) * .85
    nomes = []
    for c in sorted((p for p in palavras if re.fullmatch(r'\d{1,6}', p['text'])
                     and centro(p)[0] < limite_codigo and altura(p) > inicio), key=altura):
        nome = ' '.join(p['text'] for p in sorted(palavras, key=lambda p: p['x'])
                        if limite_codigo <= centro(p)[0] < inicio_qtd
                        and abs(altura(p) - altura(c)) < margem)
        if len(re.findall(r'[A-Za-zÀ-ÿ]', nome)) >= 3 and 'TOTAL' not in simples(nome):
            nomes.append(nome)
    rotulos_total = [p for p in palavras if rotulo(p) == 'TOTAL' and altura(p) > inicio]
    valores = sorted((p for p in palavras if centro(p)[0] >= inicio_total
                      and altura(p) > inicio and re.fullmatch(r'\d+(?:\.\d{3})*,\d{2}', p['text'])
                      and not any(abs(altura(p) - altura(r)) < margem for r in rotulos_total)), key=altura)
    finais = [p for p in palavras if rotulo(p) == 'GERAL']
    totais_gerais = [p for p in palavras if re.fullmatch(r'\d+(?:\.\d{3})*,\d{2}', p['text'])
                     and any(centro(p)[0] > centro(f)[0] and abs(altura(p) - altura(f)) < margem
                             for f in finais)]
    if not nomes or len(nomes) != len(valores) or len(totais_gerais) != 1:
        return None

    def mais_proximo(valor, esquerda, direita, padrao):
        candidatos = [p for p in palavras if esquerda <= centro(p)[0] < direita
                      and re.fullmatch(padrao, p['text']) and abs(altura(p) - altura(valor)) < margem]
        return min(candidatos, key=lambda p: abs(altura(p) - altura(valor)), default=None)

    itens, usados, divergencias = [], set(), 0
    for nome, valor in zip(nomes, valores):
        quantidade = mais_proximo(valor, inicio_qtd, inicio_preco, r'\d{1,3}(?:[,.]\d{1,3})?')
        unitario = mais_proximo(valor, inicio_preco, inicio_total, r'\d+[,.]\d{2}')
        if not quantidade and not unitario:
            return None
        for campo in (quantidade, unitario):
            if campo:
                if id(campo) in usados:
                    return None
                usados.add(id(campo))
        v = numero(valor['text'])
        q = numero(quantidade['text']) if quantidade else None
        u = numero(unitario['text']) if unitario else None
        if q is None and u:
            q = v / u
        if not q or q > 10000:
            return None
        if u is None:
            u = v / q
        if abs(q * u - v) > numero('0,02'):
            divergencias += 1
            v = q * u
        if abs(q * numero(moeda(u)) - v) > numero('0,02'):
            return None
        itens.append(f"{str(q).replace('.', ',')} {nome} {moeda(u)} {moeda(v)}")
    soma = sum((numero(l.split()[-1]) for l in itens), numero('0'))
    informado = numero(totais_gerais[0]['text'])
    if divergencias > 1 or abs(soma - informado) > numero('0,02'):
        return None
    return '\n'.join(itens + [f'Total Geral: {moeda(informado)}'])


def ler_tabela(imagem):
    return _tabela(_ler_palavras(imagem))
