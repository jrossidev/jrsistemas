"""Adaptação da leitura local de orçamentos para a tela de rascunho."""
from pathlib import Path

from flask import jsonify, request

from .orcamento_leitura import extrair_orcamento
from .orcamento_ocr import ler_documento
from .os_pdf import orcamento_bc


def _associar_catalogo(itens):
    try:
        from .uses_ia import associar, associar_codigo
        from .uses_catalog import familia_especifica
    except ImportError:
        for item in itens:
            item['catalog_match'] = None
        return False

    disponivel = True
    for item in itens:
        try:
            sugestao = (associar(item['name']) if familia_especifica(item['name']) else
                        associar_codigo(item.get('source_code')) or associar(item['name']))
        except (FileNotFoundError, ValueError):
            sugestao = None
            disponivel = False
        item['catalog_match'] = sugestao
        if sugestao and sugestao.get('method') in ('exato', 'aproximado', 'apelido', 'ia', 'regra'):
            if item['name'] != sugestao['description']:
                item['source_name'] = item['name']
                item['name'] = sugestao['description']
    return disponivel


def ler_requisicao():
    """Lê um arquivo ou texto e devolve um rascunho para conferência."""
    arquivo = request.files.get('file')
    texto = (request.form.get('text') or '').strip()
    if not arquivo and not texto:
        return jsonify(status='erro', mensagem='Selecione um arquivo ou cole o texto.'), 400
    try:
        resultado = None
        if arquivo:
            extensao = Path(arquivo.filename or '').suffix.lower()
            conteudo = arquivo.read()
            if extensao == '.pdf':
                resultado = orcamento_bc(conteudo)
            if resultado is None:
                origem = ler_documento(conteudo, extensao)
        else:
            origem = {'text': texto, 'source': 'texto'}
        if resultado is None:
            resultado = extrair_orcamento(origem['text'], origem)
        catalogo_disponivel = _associar_catalogo(resultado['items'])
        if resultado['items'] and not catalogo_disponivel:
            resultado['warnings'].append('Catálogo indisponível. Confira as associações manualmente.')
            resultado['needs_review'] = True
        elif any(not item.get('catalog_match') for item in resultado['items']):
            resultado['warnings'].append('Há itens sem associação segura no catálogo.')
            resultado['needs_review'] = True
        if any((item.get('catalog_match') or {}).get('method') == 'mao_de_obra_generica'
               for item in resultado['items']):
            resultado['warnings'].append('Há sugestões de mão de obra genérica. Confira cada serviço.')
            resultado['needs_review'] = True
        if any((item.get('catalog_match') or {}).get('method') == 'aproximado'
               for item in resultado['items']):
            resultado['warnings'].append('Há associações aproximadas. Confira os itens sugeridos.')
            resultado['needs_review'] = True
        if any((item.get('catalog_match') or {}).get('method') == 'ia'
               for item in resultado['items']):
            resultado['warnings'].append('Há associações feitas por IA. Confira os itens sugeridos.')
            resultado['needs_review'] = True
    except (ValueError, OSError, RuntimeError, TimeoutError):
        return jsonify(status='erro', mensagem='Não foi possível ler este arquivo localmente. Confira o formato ou cole o texto.'), 422
    except Exception:
        return jsonify(status='erro', mensagem='Não foi possível interpretar o orçamento. Confira o arquivo e tente novamente.'), 422
    return jsonify(status='sucesso', quote=resultado)
