"""Ferramentas de descoberta e preparação da automação de O.S. no USES.

Este módulo mapeia a tela autenticada sem salvar alterações. O preenchimento da O.S.
será habilitado após os seletores e fluxos de pesquisa serem conferidos no DOM real.
"""
import json
import os
import re
import sys
import unicodedata
from datetime import datetime

from services.uses_robo import (
    BACKEND_DIR, URL_CONTROLE_SERVICO, entrar,
)
from services.uses_ia import associar
from services.os_finalizar import finalizar


def inventariar_controles(page):
    """Devolve um inventário sem valores preenchidos, para mapear a tela com segurança."""
    controles = []
    for frame_index, frame in enumerate(page.frames):
        try:
            itens = frame.locator('input, select, textarea, button, a[role="button"]')
            for i in range(min(itens.count(), 500)):
                el = itens.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    info = el.evaluate("""e => ({tag:e.tagName.toLowerCase(), type:e.type||'', id:e.id||'',
                        name:e.name||'', label:e.getAttribute('aria-label')||'',
                        placeholder:e.getAttribute('placeholder')||'', text:(e.innerText||e.value||'').trim().slice(0,100),
                        options:e.tagName==='SELECT'?Array.from(e.options).slice(0,80).map(o=>({text:o.text,value:o.value})):[]})""")
                    controles.append({'frame': frame_index, **info})
                except Exception:
                    continue
        except Exception:
            continue
    return controles


def descobrir_tela(debug_dir=None):
    """Abre Controle de Serviços, salva captura/inventário local e não clica em Salvar."""
    debug_dir = debug_dir or os.path.join(BACKEND_DIR, 'storage', 'debug', 'uses-os-discovery')
    os.makedirs(debug_dir, exist_ok=True)
    if not (os.getenv('USES_LOGIN') and os.getenv('USES_SENHA')):
        raise RuntimeError('Defina USES_LOGIN e USES_SENHA no backend/.env')
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=os.getenv('USES_HEADLESS', 'false').lower() in ('1', 'true', 'sim'),
            slow_mo=int(os.getenv('USES_SLOW_MO', '100')),
        )
        page = browser.new_page(viewport={'width': 1600, 'height': 1000})
        try:
            entrar(page)
            page.goto(URL_CONTROLE_SERVICO)
            page.wait_for_load_state('domcontentloaded')
            page.wait_for_timeout(2500)
            page.locator('#botNovo').click()
            page.wait_for_timeout(1200)
            screenshot = os.path.join(debug_dir, 'controle_servicos.png')
            page.screenshot(path=screenshot, full_page=True)
            dados = {
                'url': page.url,
                'captured_at': datetime.now().isoformat(timespec='seconds'),
                'frames': [{'index': i, 'url': f.url, 'title': f.title()} for i, f in enumerate(page.frames)],
                'controls': inventariar_controles(page),
            }
            with open(os.path.join(debug_dir, 'controle_servicos.json'), 'w', encoding='utf-8') as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
            for i, frame in enumerate(page.frames):
                try:
                    with open(os.path.join(debug_dir, f'frame_{i}.html'), 'w', encoding='utf-8') as f:
                        f.write(frame.content()[:1_000_000])
                except Exception:
                    pass
            return dados
        finally:
            browser.close()


def _chave_texto(value):
    value = unicodedata.normalize('NFKD', str(value or ''))
    value = ''.join(c for c in value if not unicodedata.combining(c)).casefold()
    return re.sub(r'[^a-z0-9]+', '', value)


def corresponde(label, exact):
    """O USES mostra 'código - nome - cidade - UF - razão social'."""
    wanted = _chave_texto(exact)
    if not wanted:
        return False
    partes = re.split(r'\s+-\s+', str(label or '').strip())
    return _chave_texto(label) == wanted or any(_chave_texto(p) == wanted for p in partes)


def selecionar(page, field, query, button, exact=None, catalog_code=None):
    campo = page.locator(f'#{field}')
    chave = page.locator(f'#{field}_CHAVE')
    chave.evaluate('(e) => e.value = ""')
    campo.fill(query)
    page.locator(f'[name="{button}"]').click()
    page.wait_for_timeout(1400)
    result = chave.input_value()
    if exact:
        options = page.locator('#list_busca option')
        option_data = options.evaluate_all("els => els.map(e => ({label:e.textContent.trim(), value:e.value}))")
        chosen = next((o for o in option_data
                       if catalog_code and (str(o['value']).strip() == str(catalog_code)
                                            or o['label'].startswith(f'{catalog_code} - '))
                       and _chave_texto(exact) in _chave_texto(o['label'])), None)
        if not chosen:
            iguais = [o for o in option_data if corresponde(o['label'], exact)]
            if len(iguais) > 1:
                raise RuntimeError(f'Há mais de um cadastro para {exact}: '
                                   + ' | '.join(o['label'] for o in iguais[:5]))
            chosen = iguais[0] if iguais else None
        if chosen:
            if chosen['value']:
                page.locator('#list_busca').select_option(value=chosen['value'])
            else:
                page.locator('#list_busca').select_option(label=chosen['label'])
            page.locator('#list_busca').press('Enter')
            page.wait_for_timeout(300)
            result = chave.input_value()
        elif corresponde(campo.input_value(), exact):
            # Algumas telas já aplicam o resultado ao campo antes de preencher
            # #list_busca. Nesse caso, validar o campo evita falso erro.
            result = chave.input_value() or campo.input_value()
        else:
            vistas = ' | '.join(o['label'] for o in option_data[:5]) or campo.input_value() or 'nenhuma'
            raise RuntimeError(f'Opção cadastrada não encontrada: {exact}. USES mostrou: {vistas}')
    if not result:
        raise RuntimeError(f'Não consegui associar {field} ao cadastro do USES: {query}')
    return result


def criar_os(dados, debug_dir=None):
    """Cria O.S. após chamada explícita do painel e verifica pelo número no formulário."""
    debug_dir = debug_dir or os.path.join(BACKEND_DIR, 'storage', 'debug', 'uses-os')
    os.makedirs(debug_dir, exist_ok=True)
    if not (os.getenv('USES_LOGIN') and os.getenv('USES_SENHA')):
        raise RuntimeError('Defina USES_LOGIN e USES_SENHA no backend/.env')
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=os.getenv('USES_HEADLESS', 'false').lower() in ('1', 'true', 'sim'),
                                    slow_mo=int(os.getenv('USES_SLOW_MO', '100')))
        page = browser.new_page(viewport={'width': 1600, 'height': 1000})
        dialogs = []
        page.on('dialog', lambda d: (dialogs.append(d.message), d.accept()))
        try:
            entrar(page)
            page.goto(URL_CONTROLE_SERVICO)
            page.wait_for_load_state('domcontentloaded')
            page.wait_for_timeout(1600)
            page.locator('#botNovo').click()
            page.wait_for_timeout(500)
            selecionar(page, 'veiculo', dados['plate'], 'busca_veiculo')
            selecionar(page, 'fornecedor', dados['supplier'], 'busca_fornecedor', dados['supplier_match'], dados.get('supplier_code'))
            selecionar(page, 'classificacaoContabil', dados['classification'], 'busca_classificacaoContabil', dados['classification_match'])
            if dados.get('km'):
                page.locator('#km').fill(str(dados['km']))
            if dados.get('due'):
                page.locator('#vencimentoOS').fill(dados['due'])
            if dados.get('notes'):
                page.locator('#obsFaturamento').fill(dados['notes'])
            itens_pendentes = []
            itens_inseridos = []
            associacoes_catalogo = []
            for item in dados['items']:
                nome_orcamento = str(item.get('name') or '').strip()
                associado = associar(nome_orcamento)
                if not associado:
                    itens_pendentes.append({
                        'orcamento': nome_orcamento,
                        'cadastro': 'Associação manual necessária',
                        'quantidade': str(item.get('qty') or ''),
                        'valor_unitario': str(item.get('price') or ''),
                        'erro': 'Não encontrei uma associação segura no catálogo; escolha o cadastro manualmente.',
                    })
                    continue
                nome_uses = associado['description']
                associacao = {
                    'orcamento': nome_orcamento,
                    'codigo': associado['code'],
                    'cadastro': nome_uses,
                    'tipo': associado['type'],
                    'confianca': associado['score'],
                    'metodo': associado['method'],
                }
                associacoes_catalogo.append(associacao)
                try:
                    selecionar(page, 'tipoServicoVeiculo', nome_uses, 'busca_tipoServicoVeiculo',
                              nome_uses, associado['code'])
                    linhas_antes = page.locator('#winItemOS tr').filter(has_text=nome_uses).count()
                    page.locator('#qtde').fill(str(item['qty']))
                    page.locator('#valorUnitario').fill(str(item['price']))
                    page.locator('#botAdicionar').click()
                    page.wait_for_timeout(700)
                    linhas_depois = page.locator('#winItemOS tr').filter(has_text=nome_uses).count()
                    if linhas_depois <= linhas_antes:
                        raise RuntimeError('O USES não confirmou a inclusão na tabela.')
                    itens_inseridos.append(nome_uses)
                except Exception as erro:  # tenta os próximos; qualquer falha bloqueia o salvamento automático
                    itens_pendentes.append({
                        'orcamento': str(item.get('name') or ''),
                        'cadastro': nome_uses,
                        'codigo': associado['code'],
                        'quantidade': str(item.get('qty') or ''),
                        'valor_unitario': str(item.get('price') or ''),
                        'erro': str(erro)[:180],
                    })
                    continue
            page.screenshot(path=os.path.join(debug_dir, 'antes_de_salvar.png'), full_page=True)
            if itens_pendentes:
                page.screenshot(path=os.path.join(debug_dir, 'revisao_manual.png'), full_page=True)
                print(json.dumps({'event': 'manual_review', 'missing_items': itens_pendentes,
                                  'added_items': itens_inseridos}, ensure_ascii=False), flush=True)
                try:
                    page.wait_for_function(
                        "() => { const os = document.querySelector('#OS'); return os && os.value.trim(); }",
                        timeout=20 * 60 * 1000,
                    )
                except Exception:
                    faltantes = ', '.join(x['cadastro'] for x in itens_pendentes)
                    raise RuntimeError('A O.S. ficou aberta para revisão e não foi salva. Itens pendentes: ' + faltantes)
                number = page.locator('#OS').input_value().strip()
                return {'os': number, 'dialogs': dialogs, 'manual_review': True,
                        'missing_items': itens_pendentes, 'added_items': itens_inseridos,
                        'catalog_matches': associacoes_catalogo}
            page.locator('#botSalvar').click()
            page.wait_for_timeout(1800)
            number = page.locator('#OS').input_value().strip()
            if not number:
                raise RuntimeError('O USES não confirmou o número da O.S. após salvar: ' + ' | '.join(dialogs))
            resultado = {'os': number, 'dialogs': dialogs, 'catalog_matches': associacoes_catalogo}
            if dados.get('finalize'):
                # A O.S. já existe: uma falha daqui em diante não pode virar "crie de novo".
                try:
                    resultado.update(finalizar(page, number, dados['total'], debug_dir))
                except Exception as erro:
                    page.screenshot(path=os.path.join(debug_dir, 'falha_ao_finalizar.png'), full_page=True)
                    resultado['finalize_error'] = str(erro)[:250]
            return resultado
        finally:
            browser.close()


if __name__ == '__main__':
    try:
        if len(sys.argv) > 1 and sys.argv[1] == '--create':
            with open(sys.argv[2], encoding='utf-8') as f:
                result = criar_os(json.load(f), sys.argv[3] if len(sys.argv) > 3 else None)
            print(json.dumps({'ok': True, **result}, ensure_ascii=False))
            sys.exit(0)
        saida = descobrir_tela(sys.argv[1] if len(sys.argv) > 1 else None)
        print(json.dumps({'ok': True, 'url': saida['url'], 'controls': len(saida['controls'])}, ensure_ascii=False))
    except Exception as erro:
        print(json.dumps({'ok': False, 'error': str(erro)}, ensure_ascii=False))
        sys.exit(1)
