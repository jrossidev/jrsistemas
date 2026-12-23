"""Leitura de orçamentos por estrutura e conferência aritmética."""
import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENTAVO = Decimal('0.01')
DINHEIRO = re.compile(r'(?<![\w.,])(?:\d{1,3}(?:\.\d{3})+,\d{2,4}|\d+[,.]\d{2,4})(?!\w|[.,]\d)')
PLACA = re.compile(r'(?<![A-Z0-9])([A-Z]{3})[- ]?(\d[A-Z0-9]\d{2})(?![A-Z0-9])')


def simples(texto):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(texto or ''))
                   if not unicodedata.combining(c)).upper()


def numero(texto):
    s = str(texto).strip().replace('R$', '').strip()
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return Decimal(s)


def moeda(valor):
    return f"{valor.quantize(CENTAVO, rounding=ROUND_HALF_UP):.2f}".replace('.', ',')


def _limpar(texto):
    return re.sub(r'\s+', ' ', texto).strip(' \t|:;.,-–—[]')


def _limpar_nome(texto):
    texto = _limpar(texto)
    texto = re.sub(r'\s*\(\d{6,12}\)\s*$', '', texto)
    texto = re.sub(r'\s+\w+\s+\d{2}:\d{2}(?:\s+\d{2}:\d{2})?$', '', texto)
    texto = re.sub(r'\s+(?:P|S|UN|LT|L|PC|KG|KT)\s*$', '', texto, flags=re.I)
    texto = re.sub(r'\s+\d{4,12}\s*$', '', texto)
    return _limpar(texto)


def _linha_ignorada(linha):
    s = simples(linha).lstrip(' |:()[]-=+')
    s = re.sub(r'^\d{1,2}\s+(?=(?:BOLETO|PARCELA|ENTRADA|PAGAMENTO)\b)', '', s)
    return bool(re.match(
        r'(?:TOTAL(?:\s|:|$)|TOTAIS\b|SUB\s*TOTAL|SUBTOTAL|DESCONTO|ACRESCIMO|'
        r'VL\.?\s+(?:BRUTO|LIQUIDO)|VALOR\s+(?:TOTAL|LIQUIDO|BRUTO|A PAGAR)|'
        r'PAGAMENTO|PAGAMENTOS|PARCELAS|FORMA[S]? DE PAGAMENTO|OBSERVA|ASSINATURA|'
        r'CLIENTE\b|CNPJ\b|CPF\b|ENDERECO\b|PLACA\b|KM\b|DATA\b|'
        r'CODIGO\b|DESCRICAO\b|QUANT(?:IDADE|\.|\b)|PRODUTO[S]?\s+(?:QTD|QUANT)|'
        r'VEICULO\b|NOTA\b|FONES?\b|TELEFONE\b|VENCIMENTO\b|ENTRADA\b|'
        r'BOLETO\b|COND[.I]|ATENDIMENTO\b|PAG[. :]|RECIBO\b|'
        r'MAO DE OBRA/SERVICOS\b|PECAS/PRODUTOS\b|SERVICO GUINCHO\b|'
        r'VALOR DESCONTOS\b|VALOR ACRESCIMOS\b|BENALI\b)', s))


def _linha_item(linha, em_tabela, ocr=False, preco_primeiro=False):
    if _linha_ignorada(linha):
        return None
    tem_cifrao = bool(re.search(r'R\$', linha, re.I))
    linha = re.sub(r'R\$\s*', '', linha, flags=re.I).replace('|', ' ')
    linha = _limpar(linha)
    linha = re.sub(r'^(\d+(?:[,.]\d{1,3})?)(?:LT|L|UN|PC)\s+', r'\1 ', linha, flags=re.I)
    cortesia = re.fullmatch(r'(\d+(?:[,.]\d{1,3})?)\s+(.+?)\s+CORTESIA', linha, re.I)
    if cortesia:
        return {'name': cortesia[2], 'qty': cortesia[1], 'price': '0,00',
                'line_total': '0,00', 'line_validated': True}
    # Algumas extrações unem preço, quantidade e descrição na mesma palavra.
    colada = re.match(r'^(\d+(?:\.\d{3})*,\d{2})(\d{1,3})(?=[A-Za-zÀ-ÿ])(.+)$', linha)
    if colada:
        linha = f'{colada[2]} {colada[3]} {colada[1]}'
        # O total original é recuperado pelo número que encerra a descrição.
        cauda = re.search(r'(\d{6})\s+(\d+(?:\.\d{3})*,\d{2})$', colada[3])
        if not cauda:
            return None
        linha = f'{colada[2]} {colada[3][:cauda.start()].strip()} {colada[1]} {cauda[2]}'
    qtd_inicio = re.match(r'^(\d{1,2}(?:[,.]\d{1,3})?)[. ]+([A-Za-zÀ-ÿ].*)$', linha)
    if qtd_inicio:
        linha = qtd_inicio[2]
    valores = list(DINHEIRO.finditer(linha))
    if not valores:
        return None
    primeiro = valores[0]
    antes = linha[:primeiro.start()].strip()
    if not re.search(r'[A-Za-zÀ-ÿ]{3}', antes):
        return None
    # Código de produto ou serviço no início da linha.
    antes = re.sub(r'^[A-Za-z]{1,2}\s+(?=\d)', '', antes, flags=re.I) if ocr else antes
    codigo = re.match(r'^(?:(?=[A-Z0-9.]*\d)[A-Z0-9.]{5,}|\d{3,}|[A-Z0-9]+-[A-Z0-9.]+)[-\s]+(?=[A-Za-zÀ-ÿ])', antes, re.I)
    if codigo:
        antes = antes[codigo.end():].strip()
    if ocr:
        antes = re.sub(r'^(?:(?:[A-Z]{1,3}\s+)?[A-Z0-9/%.]*\d[A-Z0-9/%.]*\s+)+(?=[A-Za-zÀ-ÿ]{3})', '', antes, flags=re.I)
    candidatos = []
    # Em algumas colunas o preço aparece antes da quantidade. A quantidade
    # impressa após o preço tem prioridade quando a conta confere.
    if preco_primeiro and len(valores) >= 3:
        intervalo = linha[primeiro.end():valores[1].start()].strip()
        if not intervalo and numero(valores[1].group()) <= 100:
            candidatos.append((antes, valores[1].group(), 0, 1))
    if qtd_inicio:
        candidatos.append((antes, qtd_inicio[1], 0, None))
        if ocr and qtd_inicio[1].isdigit() and len(qtd_inicio[1]) in (2, 3):
            candidatos.append((antes, '~' + qtd_inicio[1][:-1] + ',' + qtd_inicio[1][-1], 0, None))
    inicio = re.match(r'^(\d{1,2}(?:[,.]\d{1,3})?)[. ]+(.+)$', antes)
    if inicio:
        candidatos.append((inicio[2], inicio[1], 0, None))
    fim = re.search(r'\s+(\d{1,3}(?:[,.]\d{1,3})?)(?:x)?$', antes, re.I)
    if fim:
        candidatos.append((antes[:fim.start()], fim[1], 0, None))
    qtd_unidade = re.search(r'\s+(\d{1,3}(?:[,.]\d{1,3})?)\s+(?:UN|UND|LT|L|PC|KG|KT)$', antes, re.I)
    if qtd_unidade:
        candidatos.append((antes[:qtd_unidade.start()], qtd_unidade[1], 0, None))
    # Algumas tabelas usam horas ou quantidade decimal antes do preço.
    if len(valores) >= 3 and re.fullmatch(r'\d{1,3}[,.]\d{2}', primeiro.group()):
        nome = re.sub(r'^(?:\d{1,2}\s+)?[A-Z]{1,3}\s+[A-Z0-9]+\s+', '', antes, flags=re.I)
        nome = re.sub(r'\s+\d{1,2}$', '', nome)
        candidatos.append((nome, primeiro.group(), 1, None))
    if ocr and len(valores) >= 2:
        # OCR pode omitir a vírgula da quantidade. Só aceite a correção
        # quando o valor unitário reproduzir o total impresso da linha.
        qtd_sem_virgula = re.search(r'\s+(\d{3,5})$', antes)
        if qtd_sem_virgula:
            candidatos.append((antes[:qtd_sem_virgula.start()],
                               str(Decimal(qtd_sem_virgula[1]) / 100), 0, None))
    # Há tabelas em que a quantidade vem depois do preço unitário.
    if len(valores) >= 2:
        entre = linha[primeiro.end():valores[1].start()].strip()
        qtd = re.match(r'^(?:[A-Z/]{1,3}\s+)*(\d{1,3}(?:[,.]\d{1,3})?)(?:\s|$)', entre, re.I)
        if qtd:
            candidatos.append((antes, qtd[1], 0, None))
    if ocr and em_tabela and len(valores) == 2 and re.search(r'\s(?:P|S|UN|LT)$', antes, re.I):
        candidatos.append((antes, None, 0, None))
    unidade_sem_qtd = re.search(r'\s+(?:UN|LT|PC|KG)(?:\s+[^\s]{1,2})?$', antes, re.I)
    if ocr and em_tabela and len(valores) == 2 and unidade_sem_qtd:
        candidatos.append((antes[:unidade_sem_qtd.start()], None, 0, None))
    if not candidatos and em_tabela and len(valores) == 1 and re.search(r'\.{3,}', linha):
        candidatos.append((antes, '1', 0, None))
    if not candidatos and em_tabela and (tem_cifrao or ocr) and len(valores) == 1:
        nome = _limpar_nome(antes)
        if len(re.findall(r'[A-Za-zÀ-ÿ]', nome)) >= 3 and (tem_cifrao or re.fullmatch(
                r'[A-Za-zÀ-ÿ /-]{4,}', nome)):
            return {'name': nome, 'qty': '', 'price': '', 'line_total': moeda(numero(valores[0].group())),
                    'line_validated': False, 'qty_missing': True}
    if not candidatos:
        return None
    for nome, quantidade, indice, excluir in candidatos:
        nome = _limpar_nome(nome)
        if len(re.findall(r'[A-Za-zÀ-ÿ]', nome)) < 3 or simples(nome) in ('SERVICOS', 'PECAS', 'PRODUTOS', 'TOTAL'):
            continue
        try:
            ajustada = quantidade is None or str(quantidade).startswith('~')
            if quantidade is None:
                unit = numero(valores[0].group())
                if not unit:
                    continue
                q = numero(valores[-1].group()) / unit
            else:
                q = numero(str(quantidade).lstrip('~'))
            if not 0 < q <= 10000:
                continue
            montantes = [numero(v.group()) for j, v in enumerate(valores)
                         if j >= indice and j != excluir]
        except InvalidOperation:
            continue
        if not montantes:
            continue
        if len(montantes) == 1:
            total = montantes[0]
            unitario = total / q
            validado = False
        else:
            total = montantes[-1]
            opcoes = [v for v in montantes[:-1] if abs(q * v - total) <= Decimal('0.02')]
            if not opcoes:
                # Desconto explícito em valor, aplicado ao total da linha.
                if len(montantes) == 3 and abs(q * montantes[0] - montantes[1] - total) <= Decimal('0.02'):
                    unitario = total / q
                else:
                    continue
            else:
                unitario = opcoes[0]
            validado = True
        if unitario == 0 and total != 0:
            continue
        return {'name': nome, 'qty': str(q).replace('.', ','), 'price': moeda(unitario),
                'line_total': moeda(total), 'line_validated': validado, 'qty_adjusted': ajustada,
                'unit_derived': len(montantes) == 1 and q != 1}
    return None


def _placa(texto, sugestao=''):
    if sugestao and PLACA.fullmatch(simples(sugestao).replace('-', '').strip()):
        return simples(sugestao).replace('-', '').strip()
    linhas = texto.splitlines()
    for i, linha in enumerate(linhas):
        rotulo = re.search(r'\bPLACA(?:\s*/\s*S[ÉE]RIE|\s+(?:DO\s+)?VE[IÍ]CULO)?(?:[.\s]*[:–—-]\s*|\s+)', linha, re.I)
        if rotulo:
            trecho = linha[rotulo.end():]
            achado = PLACA.search(simples(trecho))
            if not achado and (not trecho.strip() or simples(linha).startswith('PLACA ')) and i + 1 < len(linhas):
                achado = PLACA.match(simples(linhas[i + 1]).strip())
            if achado:
                return ''.join(achado.groups())
    placas = {''.join(m.groups()) for linha in linhas if re.search(
        r'\b(?:IDENTIFICA[ÇC][ÃA]O|SAVEIRO|STRADA|MONTANA)\b', linha, re.I)
        for m in PLACA.finditer(simples(linha))}
    return next(iter(placas)) if len(placas) == 1 else ''


def _fornecedor(linhas):
    for i, linha in enumerate(linhas[:35]):
        rotulo = re.search(r'\b(?:FORNECEDOR|EMPRESA|RAZAO SOCIAL|VENDEDOR)\s*:\s*(.+)', simples(linha))
        if rotulo and not re.search(r'BENALI|CLIENTE', rotulo[1]):
            if 'VENDEDOR' in simples(linha) and not re.search(r'LTDA|EIRELI|AUTO|COMERCIO|PNEUS', rotulo[1]):
                continue
            pos = rotulo.start(1)
            nome = re.split(r'\s+(?:N[º°O]?\s*DOCUMENTO|TELEFONE|CNPJ|DATA|FONE|VALIDADE|AVENIDA|RUA)\b', linha[pos:], flags=re.I)[0]
            if _limpar(nome):
                return _limpar(nome)
        if simples(linha).strip() in ('EMPRESA:', 'FORNECEDOR:') and i + 1 < len(linhas):
            return linhas[i + 1]
    for linha in linhas[:12]:
        s = simples(linha)
        if re.search(r'\b(?:CLIENTE|BENALI|ENDERECO|CNPJ|CPF|FONES?|TELEFONE)\b', s):
            continue
        if re.search(r'\b(?:LTDA|EIRELI|AUTO\s*CENTER|AUTO[ A-Z-]*CAR|PNEUS|OFICINA|MOTORES|PECAS E SERVICOS|ASSISTENCIA TECNICA|CENTRO AUTOMOTIVO)\b', s):
            if not re.search(r'[A-Z]{3,}', s.replace('LTDA', '').replace('EIRELI', '')):
                continue
            nome = re.sub(r'^\s*ORDEM DE SERVI[ÇC]O\s*[-–]?\s*', '', linha, flags=re.I)
            nome = re.split(r'\s+(?:CNPJ|OR[ÇC]AMENTO|E-MAIL|TEL|AVENIDA|RUA|E-Maii|E-MaII)\b', nome, flags=re.I)[0]
            return _limpar(re.sub(r'^(?:o|D\s*>)\s+', '', nome, flags=re.I))
    for linha in reversed(linhas[-10:]):
        if re.search(r'\bCOMERCIAL\b.*\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}', linha, re.I):
            return _limpar(re.split(r'\s*-?\s*\d{2}\.\d{3}\.\d{3}/', linha, maxsplit=1)[0])
    return ''


def _total(linhas):
    padrao = re.compile(r'\b(?:TOTAL\s+GERAL(?:[I1][º°O]?)?|TOTAL\s+(?:(?:DO\s+)?ORCAMENTO|REVISAO|DA\s+ORDEM\s+DE\s+SERVICO|DA\s+O\.?S\.?|O\.?S\.?|LIQUIDO|PE[ CÇ]AS\s+E\s+SERVICOS)|'
                        r'VL\.?\s+LIQUIDO\s+OS|'
                        r'TOTAL\s+DO\s+VALOR\s+A\s+PAGAR)\b')
    for i, linha in enumerate(linhas):
        m = padrao.search(simples(linha))
        if m:
            valores = list(DINHEIRO.finditer(linha[m.end():]))
            if not valores and i + 1 < len(linhas) and re.match(
                    r'^(?:R\$\s*)?\d+[,.]\d{2}(?:\s|$)', linhas[i + 1]):
                valores = list(DINHEIRO.finditer(linhas[i + 1]))
            if not valores and 'ORDEM DE SERVICO' in m.group() and i + 1 < len(linhas):
                candidatos = list(DINHEIRO.finditer(linhas[i + 1]))
                if len(candidatos) == 1 and 'R$' in linhas[i + 1]:
                    valores = candidatos
            if valores:
                return numero(valores[0].group())
    for i, linha in enumerate(linhas):
        s = simples(linha)
        m = re.match(r'^\s*TOTAL\s*(?:R?\$|[:=]|(?=\d+[,.]\d{2})|$)', s)
        if m:
            valores = list(DINHEIRO.finditer(linha[m.end():]))
            if not valores and i and DINHEIRO.search(linhas[i - 1]):
                valores = list(DINHEIRO.finditer(linhas[i - 1]))
            if valores:
                escolhido = valores[-1] if len(re.findall(r'\bTOTAL\b', s)) > 1 else valores[0]
                return numero(escolhido.group())
    return None


def extrair_orcamento(texto, origem=None):
    texto = str(texto or '')
    texto = re.sub(r'(\d)\s*\.\s*(\d{3}),', r'\1.\2,', texto)
    linhas = [_limpar(l) for l in texto.splitlines() if _limpar(l)]
    # Alguns PDFs repetem cada glifo na camada de texto.
    for i, linha in enumerate(linhas):
        letras = re.findall(r'[A-Za-zÀ-ÿ0-9]', linha)
        pares = len(re.findall(r'([A-Za-zÀ-ÿ0-9])\1', linha))
        if len(letras) > 12 and 2 * pares / len(letras) > .75:
            linhas[i] = re.sub(r'([A-Za-zÀ-ÿ0-9])\1', r'\1', linha)
    texto = '\n'.join(linhas)
    ocr = 'ocr' in (origem or {}).get('source', '')
    items, em_tabela, preco_primeiro, usados = [], False, False, set()
    for i, linha in enumerate(linhas):
        s = simples(linha)
        if re.search(r'(?:DESCRICAO|PRODUTO|PE[ÇC]AS|SERVICOS|QUANT|QTD|QDE).*'
                     r'(?:UNIT|TOTAL|PRE[ÇC]O|VALOR|VLR|QUANT|QTD)', s) and not DINHEIRO.search(linha):
            em_tabela = True
            qtd_col = re.search(r'\b(?:QTDE?|QDE|QUANT(?:IDADE)?|TEMPO)\b', s)
            preco_col = re.search(r'\b(?:PRECO|VALOR|VLR\.?|VAL\.?)\s*(?:UN|UNIT|UNITARIO)', s)
            if qtd_col and preco_col:
                preco_primeiro = preco_col.start() < qtd_col.start()
            continue
        if re.fullmatch(r'(?:ITENS|PRODUTOS|SERVICOS|PE[ÇC]AS)(?:\(S\))?\s*:?', s):
            em_tabela = True
            continue
        if ocr and re.match(r'^ORCAMENTO\b', s) and not DINHEIRO.search(linha):
            em_tabela = True
            continue
        if i in usados:
            continue
        item = _linha_item(linha, em_tabela, ocr, preco_primeiro)
        proxima_numerica = (i + 1 < len(linhas) and bool(re.fullmatch(
            r'[\d\s.,$Rr]+', linhas[i + 1])))
        if (not item or not item['line_validated']) and proxima_numerica and DINHEIRO.search(linha):
            combinado = _linha_item(linha + ' ' + linhas[i + 1], em_tabela, ocr, preco_primeiro)
            if combinado and combinado['line_validated']:
                item = combinado
                usados.add(i + 1)
        if item:
            items.append(item)
    informado = _total(linhas)
    tabela = (origem or {}).get('table_items') or []
    if tabela and informado is not None:
        soma_tabela = sum((numero(x['line_total']) for x in tabela), Decimal(0))
        if abs(soma_tabela - informado) <= Decimal('0.02'):
            items = tabela
    if any(x.get('unit_derived') or x.get('qty_missing') for x in items):
        soma = sum((numero(x['line_total']) for x in items), Decimal(0))
        if informado is None or abs(soma - informado) > Decimal('0.02'):
            items = [x for x in items if not x.get('unit_derived') and not x.get('qty_missing')]
    calculado = sum((numero(x['line_total']) for x in items), Decimal(0))
    avisos = []
    if not items:
        avisos.append('Nenhum item reconhecido.')
    if informado is None:
        avisos.append('Total do orçamento não localizado.')
    elif abs(informado - calculado) > Decimal('0.02'):
        avisos.append('A soma dos itens difere do total informado.')
    if any(not x['line_validated'] for x in items):
        avisos.append('Há itens sem total de linha para conferência.')
    if any(x.get('qty_adjusted') for x in items):
        avisos.append('Quantidade ajustada por conciliação do OCR. Confira a linha.')
    if any(x.get('qty_missing') for x in items):
        avisos.append('Há itens sem quantidade ou valor unitário. Complete os campos antes de criar a O.S.')
    if any(abs(numero(x['qty']) * numero(x['price']) - numero(x['line_total'])) > Decimal('0.02')
           for x in items if x.get('qty') and x.get('price')):
        avisos.append('Há valores unitários que não reproduzem o total da linha.')
    if re.search(r'\b(?:DANFE|CERTIFICADO DE REGISTRO E LICENCIAMENTO)\b', simples(texto)):
        avisos.append('Documento fiscal ou de veículo. Confirme se deve ser usado como orçamento.')
    if re.search(r'\bITENS\s+NAO\s+AUTORIZADOS\b', simples(texto)):
        avisos.append('O documento indica itens não autorizados. Confira a seleção.')
    if (origem or {}).get('ocr_auxiliar'):
        avisos.append('Leitura complementar usada. Confira as linhas e os valores recalculados.')
    plate = _placa(texto, (origem or {}).get('plate', ''))
    supplier = _fornecedor(linhas)
    if not plate:
        avisos.append('Placa não localizada.')
    if not supplier:
        avisos.append('Fornecedor não localizado.')
    nota = max(0, 100 - 18 * len(avisos)) if items else 0
    conf = (origem or {}).get('ocr_confidence')
    if conf is not None and conf < .65:
        avisos.append('OCR com baixa confiança.')
        nota = min(nota, 55)
    km = re.search(r'\b(?:KM|QUILOMETRAGEM|OD[ÔO]METRO)\s*[:–-]?\s*([\d.]+)', texto, re.I)
    return {'plate': plate, 'supplier': supplier, 'km': km[1].replace('.', '') if km else '',
            'items': items, 'total': float(informado if informado is not None else calculado),
            'total_informado': informado is not None,
            'calculated_total': float(calculado), 'confidence': nota / 100,
            'needs_review': bool(avisos), 'warnings': avisos,
            'source': (origem or {}).get('source', 'texto')}
