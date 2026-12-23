"""Depois de salvar a O.S.: autorizar, concluir, baixar a impressão e assinar.

Opcionais no backend/.env:
  USES_PASTA_OS    onde salvar os PDFs (padrão: Documentos/OS)
  USES_ASSINATURA  imagem PNG da assinatura (padrão: backend/data/assinatura.png)
"""
import io
import os
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def _valor(texto):
    limpo = re.sub(r'[^\d,]', '', str(texto or '')).replace(',', '.')
    return float(limpo) if limpo else 0.0


def _clicar(page, botao):
    page.wait_for_function(
        "id => { const b = document.getElementById(id); return b && !b.disabled; }",
        arg=botao, timeout=20000)
    page.locator(f'#{botao}').click()
    page.wait_for_timeout(2500)


def _baixar_impressao(page):
    """Intercepta a resposta PDF, pois o visualizador do Chrome não entrega o arquivo."""
    capturado = []

    def interceptar(route):
        resposta = route.fetch()
        corpo = resposta.body()
        if corpo.startswith(b'%PDF-'):
            capturado.append(corpo)
        route.fulfill(response=resposta, body=corpo)

    page.context.route(re.compile(r'\.pdf'), interceptar)
    _clicar(page, 'botVisualizarImpressao')
    for _ in range(60):
        if capturado:
            return capturado[0]
        page.wait_for_timeout(500)
    raise RuntimeError('O PDF da impressão não chegou.')


def assinar(pdf, imagem):
    """Coloca a imagem da assinatura sobre a linha mais baixa do documento."""
    import pdfplumber
    from PIL import Image
    from pypdf import PdfReader, PdfWriter, Transformation

    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        pagina = doc.pages[-1]
        linhas = [o for o in pagina.lines + pagina.rects
                  if o['height'] < 2 and o['width'] > 150 and o['top'] > pagina.height * 0.4]
    if not linhas:
        raise RuntimeError('Não achei a linha de assinatura no PDF.')
    linha = max(linhas, key=lambda o: o['top'])

    foto = Image.open(imagem).convert('RGBA')
    fundo = Image.new('RGB', foto.size, 'white')
    fundo.paste(foto, mask=foto.getchannel('A'))
    carimbo = io.BytesIO()
    fundo.save(carimbo, 'PDF', resolution=72)  # 1 pixel = 1 ponto

    escala = min(160 / foto.width, 40 / foto.height)
    x = linha['x0'] + (linha['width'] - foto.width * escala) / 2
    y = pagina.height - linha['top'] + 1
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(pdf)))
    writer.pages[-1].merge_transformed_page(
        PdfReader(io.BytesIO(carimbo.getvalue())).pages[0],
        Transformation().scale(escala).translate(x, y))
    saida = io.BytesIO()
    writer.write(saida)
    return saida.getvalue()


def finalizar(page, numero, total, debug_dir):
    na_tela = _valor(page.locator('#totalGeral').input_value())
    if abs(na_tela - float(total)) > 0.01:
        raise RuntimeError(f'Total do USES ({na_tela:.2f}) difere do orçamento ({float(total):.2f}). '
                           'Não autorizei.')
    _clicar(page, 'botAutorizar')
    _clicar(page, 'botConcluir')
    if not page.locator('#concluidaem').input_value().strip():
        raise RuntimeError('O USES não preencheu "Concluído em".')

    pdf = _baixar_impressao(page)
    pasta = Path(os.getenv('USES_PASTA_OS') or Path.home() / 'Documents' / 'OS')
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f'O.S {int(numero)}.pdf'
    destino.write_bytes(pdf)  # guarda o original antes de tentar assinar

    imagem = Path(os.getenv('USES_ASSINATURA') or BASE / 'data' / 'assinatura.png')
    assinado = imagem.is_file()
    if assinado:
        destino.write_bytes(assinar(pdf, imagem))
    return {'pdf': str(destino), 'assinado': assinado}
