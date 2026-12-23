"""OCR local para orçamentos. Nenhum documento é enviado a um serviço externo."""
import csv
import io
import os
import re
import shutil
import subprocess
import threading
import unicodedata
from pathlib import Path

_render_lock = threading.Lock()


def _executavel():
    encontrado = shutil.which('tesseract')
    if encontrado:
        return encontrado
    for caminho in (Path(r'C:\Program Files\Tesseract-OCR\tesseract.exe'),
                    Path(r'C:\Program Files\PDF24\tesseract\tesseract.exe')):
        if caminho.is_file():
            return str(caminho)
    raise RuntimeError('OCR local indisponível. Instale o Tesseract com o idioma português.')


def _dados_idioma():
    raiz = Path(__file__).resolve().parents[2]
    return raiz if (raiz / 'por.traineddata').is_file() else None


def _ocr_campo(imagem):
    buffer = io.BytesIO()
    imagem.save(buffer, format='PNG')
    comando = [_executavel(), 'stdin', 'stdout', '-l', 'eng', '--psm', '7',
               '-c', 'tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-']
    dados = _dados_idioma()
    if dados:
        comando.extend(['--tessdata-dir', str(dados)])
    p = subprocess.run(comando, input=buffer.getvalue(), capture_output=True, timeout=30)
    return re.sub(r'[^A-Z0-9]', '', p.stdout.decode('utf-8', errors='replace').upper())


def _buracos(imagem):
    """Conta regiões claras fechadas em um caractere impresso."""
    from PIL import ImageOps
    cinza = ImageOps.expand(imagem.convert('L'), border=2, fill=255)
    w, h = cinza.size
    claros = {(x, y) for y in range(h) for x in range(w) if cinza.getpixel((x, y)) >= 150}
    encontrados = []
    while claros:
        inicio = claros.pop()
        fila, regiao = [inicio], {inicio}
        while fila:
            x, y = fila.pop()
            for p in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
                if p in claros:
                    claros.remove(p)
                    regiao.add(p)
                    fila.append(p)
        if len(regiao) >= 2 and all(0 < x < w-1 and 0 < y < h-1 for x, y in regiao):
            encontrados.append(len(regiao))
    return len(encontrados)


def _ler_placa(imagem, palavras):
    def caixa(p):
        return tuple(int(p[k]) for k in ('left', 'top', 'width', 'height'))
    def limpo(p):
        texto = unicodedata.normalize('NFKD', p['text']).lower().encode('ascii', 'ignore').decode()
        return re.sub(r'[^a-z]', '', texto)
    for rotulo in palavras:
        if limpo(rotulo) != 'placa':
            continue
        x, y, w, h = caixa(rotulo)
        proximas = []
        for p in palavras:
            a, b, c, d = caixa(p)
            if a >= x+w and abs((b+d/2)-(y+h/2)) < max(h, d)*.6:
                proximas.append((a, b, c, d, p))
        proximas.sort(key=lambda p: p[0])
        if not proximas:
            continue
        a, b, c, d, p = proximas[0]
        bruto = re.sub(r'[^A-Z0-9]', '', p['text'].upper())
        if not 5 <= len(bruto) <= 9:
            continue
        direita = min(imagem.width, x+w+int(h*6),
                      proximas[1][0]-2 if len(proximas) > 1 else imagem.width)
        recorte = imagem.crop((x+w+1, max(0, y-3), direita, min(imagem.height, y+h+4)))
        candidato = _ocr_campo(recorte)
        if re.fullmatch(r'[A-Z]{3}\d[A-Z0-9]\d{2}', candidato):
            return candidato
        # Em posições exclusivamente numéricas, confira formas fechadas na imagem.
        for candidato in (candidato, bruto):
            if len(candidato) != 7:
                continue
            letras = list(candidato)
            for pos in (3, 5, 6):
                if letras[pos].isdigit():
                    continue
                inicio = a + round(c * pos / 7)
                fim = a + round(c * (pos+1) / 7)
                buracos = _buracos(imagem.crop((max(a, inicio-2), max(0, b-3),
                                                 min(a+c, fim+2), min(imagem.height, b+d+4))))
                if letras[pos] in 'OBQ' and buracos == 1:
                    letras[pos] = '0'
                elif letras[pos] in 'SB' and buracos == 2:
                    letras[pos] = '8'
            candidato = ''.join(letras)
            if re.fullmatch(r'[A-Z]{3}\d[A-Z0-9]\d{2}', candidato):
                return candidato
    return ''


def reconhecer_imagem(imagem, psm='3', agrupar_linhas=False):
    """Retorna linhas e confiança média de uma imagem PIL usando o OCR local."""
    buffer = io.BytesIO()
    imagem.convert('RGB').save(buffer, format='PNG')
    comando = [_executavel(), 'stdin', 'stdout', '-l', 'por', '--psm', psm]
    dados = _dados_idioma()
    if dados:
        comando.extend(['--tessdata-dir', str(dados)])
    comando.extend(['-c', 'tessedit_create_tsv=1', '-c', 'tessedit_create_txt=0'])
    ambiente = os.environ.copy()
    ambiente['OMP_THREAD_LIMIT'] = '1'
    processo = subprocess.run(comando, input=buffer.getvalue(), capture_output=True,
                              timeout=90, env=ambiente, check=False)
    if processo.returncode:
        raise RuntimeError('O OCR local não conseguiu ler a imagem.')
    palavras = list(csv.DictReader(io.StringIO(processo.stdout.decode('utf-8', errors='replace')),
                                   delimiter='\t', quoting=csv.QUOTE_NONE))
    palavras_pos = []
    confiancas = []
    for p in palavras:
        palavra = (p.get('text') or '').strip()
        if not palavra:
            continue
        palavras_pos.append((int(p['top']), int(p['left']), int(p['height']), palavra))
        try:
            conf = float(p['conf'])
            if conf >= 0:
                confiancas.append(conf)
        except (TypeError, ValueError):
            pass
    linhas = []
    for y, x, altura, palavra in sorted(palavras_pos):
        centro = y + altura / 2
        if linhas and abs(linhas[-1][0] - centro) <= max(3, altura * .45):
            linhas[-1][1].append((x, palavra))
        else:
            linhas.append([centro, [(x, palavra)]])
    if agrupar_linhas:
        grupos = {}
        for p in palavras:
            if (p.get('text') or '').strip():
                chave = tuple(p.get(k) for k in ('block_num', 'par_num', 'line_num'))
                grupos.setdefault(chave, []).append((int(p['left']), p['text'].strip()))
        texto = '\n'.join(' '.join(t for _, t in sorted(linha)) for linha in grupos.values())
    else:
        texto = '\n'.join(' '.join(t for _, t in sorted(linha)) for _, linha in linhas)
    palavras_validas = [p for p in palavras if (p.get('text') or '').strip()
                        and all(p.get(k, '').isdigit() for k in ('left', 'top', 'width', 'height'))]
    placa = _ler_placa(imagem, palavras_validas)
    return texto, (sum(confiancas) / len(confiancas) / 100 if confiancas else 0.0), placa


def ler_documento(conteudo, extensao):
    """Lê bytes de PDF ou imagem e informa a origem e a confiança do OCR."""
    from PIL import Image, ImageOps
    extensao = extensao.lower()
    if extensao == '.pdf':
        import pdfplumber
        partes, origens, confiancas, tabelas, placas, auxiliares = [], [], [], [], [], []
        with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
            for pagina in pdf.pages:
                texto = pagina.extract_text() or ''
                if len(re.findall(r'[A-Za-zÀ-ÿ0-9]', texto)) >= 30:
                    from .orcamento_tabelas import normalizar_texto_pdf
                    texto = normalizar_texto_pdf(pagina, texto)
                    partes.append(texto)
                    origens.append('pdf-texto')
                    if re.search(r'(?im)(?:descri[çc][ãa]o.*(?:total|valor)|(?:qtde|quant|qtd).*descri[çc][ãa]o.*(?:total|valor|pre[çc]o))', texto):
                        from .orcamento_tabelas import extrair_tabelas
                        tabelas.extend(extrair_tabelas(pagina))
                else:
                    with _render_lock:
                        imagem = pagina.to_image(resolution=220).original.copy()
                    texto, conf, placa, auxiliar = _ler_imagem(imagem)
                    partes.append(texto)
                    confiancas.append(conf)
                    auxiliares.append(auxiliar)
                    if placa:
                        placas.append(placa)
                    origens.append('ocr')
        return {'text': '\n'.join(partes), 'source': '+'.join(sorted(set(origens))),
                'ocr_confidence': min(confiancas) if confiancas else None,
                'ocr_auxiliar': any(auxiliares), 'table_items': tabelas,
                'plate': placas[0] if len(set(placas)) == 1 else ''}
    if extensao not in ('.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff'):
        raise ValueError('Formato de orçamento não suportado.')
    with Image.open(io.BytesIO(conteudo)) as original:
        imagem = ImageOps.exif_transpose(original).convert('RGB')
    texto, conf, placa, auxiliar = _ler_imagem(imagem)
    return {'text': texto, 'source': 'ocr', 'ocr_confidence': conf, 'plate': placa,
            'ocr_auxiliar': auxiliar}


def _ler_imagem(imagem):
    from PIL import ImageOps
    from .orcamento_leitura import extrair_orcamento
    texto, conf, placa = reconhecer_imagem(imagem)
    opcoes = [(texto, conf, placa)]
    def qualidade(opcao):
        t, c, p = opcao
        q = extrair_orcamento(t, {'source': 'ocr', 'plate': p, 'ocr_confidence': c})
        reconciliado = bool(q['items']) and q['total_informado'] and abs(q['total'] - q['calculated_total']) <= .02
        validados = sum(bool(item['line_validated']) for item in q['items'])
        return (reconciliado, len(q['items']) if reconciliado else 0,
                validados, len(q['items']), q['total_informado'], bool(p), c)

    # O modo de bloco recupera linhas de tabelas que o modo automático ignora.
    if not qualidade(opcoes[0])[0]:
        opcoes.append(reconhecer_imagem(imagem, '6'))
        opcoes.append(reconhecer_imagem(imagem, '6', agrupar_linhas=True))
    # Uma segunda leitura ajuda quando o texto pequeno perde vírgulas ou quantidades.
    if max(imagem.size) < 2200:
        ampliada = ImageOps.autocontrast(ImageOps.grayscale(
            imagem.resize((imagem.width*2, imagem.height*2)))).convert('RGB')
        opcoes.append(reconhecer_imagem(ampliada, '6'))
        opcoes.append(reconhecer_imagem(ampliada, '3'))
    if max(imagem.size) < 1200 and not any(qualidade(opcao)[0] for opcao in opcoes):
        from PIL import ImageFilter
        ampliada = ImageOps.autocontrast(imagem.convert('L'))
        ampliada = ampliada.resize((imagem.width * 3, imagem.height * 3))
        ampliada = ampliada.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=3))
        opcoes.append(reconhecer_imagem(ampliada, '6', agrupar_linhas=True))
    if conf < .50 or not any(qualidade(opcao)[0] for opcao in opcoes):
        for angulo in (90, 270, 180):
            girada = imagem.rotate(angulo, expand=True)
            opcoes.append(reconhecer_imagem(girada))
            if not qualidade(opcoes[-1])[0]:
                opcoes.append(reconhecer_imagem(girada, '6'))
            if qualidade(opcoes[-1])[0]:
                break
    melhor = max(opcoes, key=qualidade)
    texto, conf, placa = melhor
    if imagem.width > imagem.height:
        resultado = extrair_orcamento(texto, {'source': 'ocr', 'plate': placa, 'ocr_confidence': conf})
        conciliado = (resultado['total_informado'] and resultado['items']
                      and abs(resultado['total'] - resultado['calculated_total']) <= .02)
        if not conciliado:
            from .orcamento_ocr_auxiliar import ler_tabela
            tabela = ler_tabela(imagem)
            if tabela:
                if resultado['supplier']:
                    tabela = 'Fornecedor: ' + resultado['supplier'] + '\n' + tabela
                novo = extrair_orcamento(tabela, {'source': 'ocr', 'plate': placa, 'ocr_auxiliar': True})
                if (novo['total_informado'] and len(novo['items']) > len(resultado['items'])
                        and abs(novo['total'] - novo['calculated_total']) <= .02):
                    return tabela, min(conf, .64), placa, True
        elif resultado['needs_review']:
            from .orcamento_ocr_auxiliar import ler_cortesias
            extras = ler_cortesias(imagem, resultado['items'])
            if extras:
                candidato = texto + '\n' + '\n'.join(extras)
                novo = extrair_orcamento(candidato, {'source': 'ocr', 'plate': placa, 'ocr_confidence': .64})
                if len(novo['items']) == len(resultado['items']) + len(extras):
                    return candidato, min(conf, .64), placa, True
    return texto, conf, placa, False
