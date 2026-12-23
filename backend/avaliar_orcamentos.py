"""Avalia somente a leitura local de orçamentos, sem executar integrações."""
import argparse
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from pathlib import Path

from services.orcamento_ocr import ler_documento
from services.orcamento_leitura import extrair_orcamento as ler

RAIZ = Path(__file__).resolve().parents[1]
LOCAL = RAIZ / 'logs' / 'orcamento-avaliacao'


def decimal(valor):
    texto = str(valor).replace('R$', '').strip()
    if ',' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    return Decimal(texto)


def placa(valor):
    return re.sub(r'[^A-Z0-9]', '', str(valor or '').upper())


def validar_resultado(resultado):
    """Verifica a conciliação e a sinalização de dados incertos."""
    erros = []
    revisar = bool(resultado.get('needs_review'))
    itens = resultado.get('items') or []
    soma = Decimal(0)
    soma_completa = True
    tolerancia = Decimal('0.02')
    if not revisar and (not itens or not resultado.get('plate') or
                        not resultado.get('supplier') or not resultado.get('total_informado') or
                        resultado.get('warnings')):
        erros.append('dados incompletos ou avisos sem revisão')
    try:
        confianca = decimal(resultado.get('confidence'))
        if not 0 <= confianca <= 1:
            erros.append('confiança fora do intervalo')
        elif confianca < Decimal('0.75') and not revisar:
            erros.append('baixa confiança sem revisão')
    except (InvalidOperation, ValueError):
        erros.append('confiança inválida')
    for indice, item in enumerate(itens, 1):
        try:
            total = decimal(item.get('line_total'))
            soma += total
        except (InvalidOperation, ValueError):
            soma_completa = False
            total = None
        try:
            quantidade = decimal(item.get('qty'))
            unitario = decimal(item.get('price'))
            valido = quantidade > 0 and unitario >= 0 and total is not None and abs(
                quantidade * unitario - total) <= tolerancia
        except (InvalidOperation, ValueError):
            valido = False
        if item.get('line_validated') and not valido:
            erros.append(f'linha {indice} marcada como válida sem conciliação')
        if not revisar and (not valido or not item.get('line_validated')):
            erros.append(f'linha {indice} sem validação ou revisão')
    try:
        calculado = decimal(resultado.get('calculated_total'))
        if soma_completa and abs(soma - calculado) > tolerancia:
            erros.append('total calculado difere da soma das linhas')
        if resultado.get('total_informado') and not revisar and abs(
                decimal(resultado.get('total')) - calculado) > tolerancia:
            erros.append('total informado divergente sem revisão')
    except (InvalidOperation, ValueError):
        erros.append('total inválido')
    return erros


def avaliar(esperado, obtido):
    erros = validar_resultado(obtido)
    if 'review' in esperado and bool(obtido.get('needs_review')) != esperado['review']:
        erros.append('revisão: estado incorreto')
    for chave in ('plate', 'supplier', 'total', 'count'):
        if chave not in esperado:
            continue
        valor = len(obtido.get('items', [])) if chave == 'count' else obtido.get(chave)
        alvo = esperado[chave]
        if chave == 'total':
            try:
                ok = abs(decimal(valor) - decimal(alvo)) <= Decimal('0.02')
            except (InvalidOperation, ValueError):
                ok = False
        elif chave == 'plate':
            ok = placa(valor) == placa(alvo)
        elif chave == 'supplier':
            ok = str(alvo).casefold() in str(valor or '').casefold()
        else:
            ok = valor == alvo
        if not ok:
            erros.append(f'{chave}: {valor!s} != {alvo!s}')
    for alvo in esperado.get('items', []):
        encontrados = []
        for item in obtido.get('items', []):
            if alvo['name'].casefold() not in item.get('name', '').casefold():
                continue
            try:
                if decimal(item.get('qty')) == decimal(alvo['qty']) and abs(
                        decimal(item.get('price')) - decimal(alvo['price'])) <= Decimal('0.02'):
                    encontrados.append(item)
            except (InvalidOperation, ValueError):
                pass
        if not encontrados:
            erros.append('item: ' + alvo['name'])
    return erros


def carregar_arquivo(conteudo, extensao):
    chave = hashlib.sha256(b'ocr-v10\0' + conteudo).hexdigest()
    cache = LOCAL / 'textos'
    cache.mkdir(parents=True, exist_ok=True)
    arquivo = cache / (chave + '.json')
    if arquivo.is_file():
        salvo = json.loads(arquivo.read_text(encoding='utf-8'))
        if salvo.get('text'):
            if extensao.lower() == '.pdf' and 'pdf-texto' in salvo.get('source', '') and re.search(r'\d\s+\d{1,3},\d{2}', salvo['text']):
                import pdfplumber
                from services.orcamento_tabelas import normalizar_texto_pdf
                with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
                    for pagina in pdf.pages:
                        texto = pagina.extract_text() or ''
                        if texto and texto in salvo['text']:
                            salvo['text'] = salvo['text'].replace(texto, normalizar_texto_pdf(pagina, texto), 1)
            if extensao.lower() == '.pdf':
                if re.search(r'(?im)(?:descri[çc][ãa]o.*(?:total|valor)|(?:qtde|quant|qtd).*descri[çc][ãa]o.*(?:total|valor|pre[çc]o))', salvo['text']):
                    from services.orcamento_tabelas import tabelas_pdf
                    salvo['table_items'] = tabelas_pdf(conteudo)
                else:
                    salvo['table_items'] = []
            return salvo
    resultado = ler_documento(conteudo, extensao)
    arquivo.write_text(json.dumps(resultado, ensure_ascii=False), encoding='utf-8')
    return resultado


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--preparar', action='store_true', help='extrai e guarda textos locais do ZIP')
    p.add_argument('--inventario', action='store_true', help='mostra a revisão e conciliação de cada arquivo')
    p.add_argument('--manifesto', type=Path, default=LOCAL / 'manifesto.json', help='gabaritos locais opcionais')
    args = p.parse_args()
    caminho_exemplos = RAIZ / 'backend' / 'orcamento_exemplos.json'
    if not caminho_exemplos.is_file():
        print('Conjunto local de exemplos não encontrado. Adicione seus exemplos privados para avaliar.')
        return 2
    exemplos = json.loads(caminho_exemplos.read_text(encoding='utf-8'))
    acertos = 0
    for exemplo in exemplos:
        try:
            erros = avaliar(exemplo['expected'], ler(exemplo['text']))
        except Exception as exc:
            erros = [type(exc).__name__ + ': ' + str(exc)]
        if erros:
            print(exemplo['id'] + ': FALHOU | ' + '; '.join(erros))
        else:
            acertos += 1
    print(f'Exemplos de estrutura {acertos}/{len(exemplos)}')
    manifesto = args.manifesto
    if not manifesto.is_file():
        return 0 if acertos == len(exemplos) else 1
    dados = json.loads(manifesto.read_text(encoding='utf-8'))
    arquivo = Path(dados['zip'])
    rotulos = dados.get('labels', {})

    with zipfile.ZipFile(arquivo) as z:
        entradas = [(str(i), x) for i, x in enumerate(z.infolist())
                    if Path(x.filename).suffix.lower() in ('.pdf', '.jpg', '.jpeg', '.png')]
        def processar(entrada):
            indice, info = entrada
            try:
                texto = carregar_arquivo(z.read(info), Path(info.filename).suffix)
                return indice, texto, None
            except Exception as exc:
                return indice, {}, type(exc).__name__ + ': ' + str(exc)
        if args.preparar:
            with ThreadPoolExecutor(max_workers=4) as executor:
                preparados = list(executor.map(processar, entradas))
        else:
            preparados = [processar(e) for e in entradas]

    passou = avaliados = falhas_leitura = 0
    for indice, texto, erro in preparados:
        if erro:
            falhas_leitura += 1
        if args.inventario and not erro:
            resultado = ler(texto.get('text', ''), texto)
            print(f"{indice}: {len(resultado['items'])} itens | "
                  f"{round(resultado['confidence'] * 100)}% | "
                  f"{'revisão' if resultado['needs_review'] else 'conciliado'}")
        if indice not in rotulos:
            continue
        avaliados += 1
        try:
            obtido = ler(texto.get('text', ''), texto) if not erro else {}
            erros = avaliar(rotulos[indice], obtido)
        except Exception as exc:
            erros = [type(exc).__name__ + ': ' + str(exc)]
        if erros:
            print(f'{indice}: FALHOU | ' + '; '.join(erros))
        else:
            passou += 1
            print(f'{indice}: OK')
    print(f'Placar {passou}/{avaliados} | documentos {len(entradas)} | '
          f'sem gabarito {len(entradas)-avaliados} | falhas na leitura {falhas_leitura}')
    return 0 if passou == avaliados and acertos == len(exemplos) and not falhas_leitura else 1


if __name__ == '__main__':
    sys.exit(main())
