"""Robô de cadastro de veículos no USES (sistema legado em PHP).

Roda como PROCESSO SEPARADO (o servidor chama services/uses.py, que abre este arquivo):
o Playwright não convive bem com as threads do Flask e, em processo próprio, o vigia de
inatividade do task_manager consegue matar tudo se o robô travar.

Uso manual (para testar sem o painel), dentro da pasta backend:

    pip install -r requirements.txt && playwright install chromium
    python -m services.uses_robo dados.json --debug-dir storage/debug/teste

dados.json = {"dry_run": true, "veiculos": [ {placa, renavam, chassi, motor, cor, ano_fab,
ano_mod, mes_fab, modelo_nf, nf_numero, nf_data, nf_valor} ]}

Credenciais no backend/.env: USES_ORG, USES_LOGIN, USES_SENHA.
Opcionais: USES_HEADLESS (true/false, padrão false), USES_SLOW_MO (ms, padrão 100),
USES_DRYRUN_ESPERA (segundos que a janela fica aberta no teste sem salvar, padrão 45).

Protocolo com o servidor (linhas no stdout):
    @@V {"i":1,"total":3,"placa":"ABC1D23"}   começou este veículo
    @@RESULT {"resultados":[...]}               resultado final
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(BACKEND_DIR, ".env"))

from services.uses_config import data_br, nf_sem_zeros, perfil_modelo  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

URL = os.getenv("USES_URL", "https://app.uses.com.br/main.php")
# O USES novo abre cada tela direto por ?modulo=...; não existe mais o menu Sistema > Cadastros.
URL_CADASTRO = os.getenv("USES_URL_CADASTRO", URL.split("?")[0] + "?modulo=frotaCadastroVeiculo&paginaAtiva=0")
URL_CONTROLE_SERVICO = os.getenv("USES_URL_CONTROLE_SERVICO", URL.split("?")[0] + "?modulo=frotaControleOrdemServico&paginaAtiva=0")
ORG = os.getenv("USES_ORG", "benali")
LOGIN = os.getenv("USES_LOGIN")
SENHA = os.getenv("USES_SENHA")
HEADLESS = os.getenv("USES_HEADLESS", "false").strip().lower() in ("1", "true", "sim", "yes")
SLOW_MO = int(os.getenv("USES_SLOW_MO", "100"))
DRYRUN_ESPERA = int(os.getenv("USES_DRYRUN_ESPERA", "0" if HEADLESS else "45"))

DEBUG_DIR = None  # definido no main()


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def marca(tag, payload):
    print(f"@@{tag} {json.dumps(payload, ensure_ascii=False)}", flush=True)


def foto(page, nome):
    """Print da tela em DEBUG_DIR (silencioso: nunca derruba o robô)."""
    if not DEBUG_DIR:
        return
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        page.screenshot(path=os.path.join(DEBUG_DIR, f"{nome}.png"))
    except Exception:
        pass


def salvar_html(page, nome):
    """Guarda o HTML de cada frame: mostra como o menu do USES é construído de verdade."""
    if not DEBUG_DIR:
        return
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        for i, fr in enumerate(page.frames):
            try:
                html = fr.content()
            except Exception:
                continue
            with open(os.path.join(DEBUG_DIR, f"{nome}_frame{i}.html"), "w", encoding="utf-8") as f:
                f.write(html[:400_000])
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Frames e campos
# ---------------------------------------------------------------------------
def get_ctx(page, selector, timeout=20000):
    """Página/frame que contém o seletor (funciona com ou sem frames)."""
    fim = time.time() + timeout / 1000
    while time.time() < fim:
        for fr in page.frames:
            try:
                if fr.locator(selector).count() > 0:
                    return fr
            except Exception:
                pass
        page.wait_for_timeout(300)
    raise RuntimeError(f"Não encontrei {selector}")


def digitar(ctx, campo_id, valor):
    el = ctx.locator(f"#{campo_id}")
    el.click()
    el.fill("")
    el.press_sequentially(str(valor), delay=20)
    el.press("Tab")
    lido = el.input_value()
    if lido.strip().lower() != str(valor).strip().lower():
        log(f"   aviso: #{campo_id} esperado '{valor}', ficou '{lido}'")


def selecionar(ctx, campo_id, texto):
    el = ctx.locator(f"#{campo_id}")
    opcoes = el.locator("option").all_inner_texts()
    alvo = next((o for o in opcoes if texto.lower() in o.lower()), None)
    if not alvo:
        raise ValueError(f"'{texto}' não existe em #{campo_id}. Opções: {opcoes}")
    el.select_option(label=alvo)


def lookup(ctx, page, campo_id, valor):
    """Campo com busca (Modelo FIPE, Categoria): confere se o *_CHAVE foi preenchido."""
    digitar(ctx, campo_id, valor)
    page.wait_for_timeout(1200)
    chave = ctx.locator(f"#{campo_id}_CHAVE").input_value()
    if not chave:
        raise RuntimeError(
            f"#{campo_id}: digitar não resolveu o lookup (#{campo_id}_CHAVE vazio). "
            f"Precisa usar o botão de busca da tela do USES."
        )


def esperar_habilitado(ctx, page, elemento_id, timeout=15000):
    """O USES deixa botões desabilitados enquanto a tela carrega (erro de 15:07 no resultado.log)."""
    fim = time.time() + timeout / 1000
    while time.time() < fim:
        try:
            if ctx.locator(f"#{elemento_id}").is_enabled():
                return True
        except Exception:
            pass
        page.wait_for_timeout(250)
    log(f"   aviso: #{elemento_id} continua desabilitado após {timeout // 1000}s")
    return False


# ---------------------------------------------------------------------------
# Mouse "de verdade" (o USES reage a hover/mousedown, não só a click)
# ---------------------------------------------------------------------------
def _centro(box):
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def pairar(page, el, espera=250):
    """Põe o mouse sobre o elemento NUM SÓ PULO. Nada de arrastar em linha reta: no caminho o
    ponteiro passava por cima de outros itens do menu e abria o submenu errado (ex.: 'Locadora'
    em vez de 'Cadastros')."""
    box = el.bounding_box()
    if not box:
        raise RuntimeError("Elemento sem posição na tela")
    x, y = _centro(box)
    page.mouse.move(x, y)
    page.wait_for_timeout(espera)


def clicar(page, el):
    pairar(page, el, espera=150)
    page.mouse.down()
    page.wait_for_timeout(60)
    page.mouse.up()


def clique_real(page, loc):
    loc.wait_for(state="visible", timeout=10000)
    clicar(page, loc)


def afastar(page):
    """Tira o ponteiro de cima do menu (fecha submenus abertos por hover)."""
    page.mouse.move(900, 780)
    page.wait_for_timeout(400)


def _itens(page, texto):
    """Elementos VISÍVEIS com esse texto exato, em todos os frames: [(caixa, elemento)]."""
    saida = []
    for fr in page.frames:
        try:
            loc = fr.get_by_text(texto, exact=True)
            for i in range(loc.count()):
                el = loc.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    box = el.bounding_box()
                except Exception:
                    continue
                if box and box["width"] > 0 and box["height"] > 0:
                    saida.append((box, el))
        except Exception:
            pass
    return saida


def esperar_item(page, texto, pai=None, direcao=None, timeout=3000):
    """Espera um item de menu ficar visível e devolve (caixa, elemento), ou None.

    pai + direcao dizem ONDE o item deve aparecer, para não confundir com outro texto igual
    (ex.: o ícone 'Cadastros' do Painel de Ícones):
      'abaixo'  -> mesma coluna do pai, mais embaixo (itens do menu aberto)
      'direita' -> submenu: mais à direita que o pai e a partir da altura dele
    Sem pai: o item mais alto da tela dentro da barra do topo."""
    fim = time.time() + timeout / 1000
    while True:
        cands = _itens(page, texto)
        if pai is None:
            cands = [c for c in cands if c[0]["x"] < 250 and c[0]["y"] < 60]
        elif direcao == "abaixo":
            cands = [c for c in cands if abs(c[0]["x"] - pai["x"]) < 60 and c[0]["y"] > pai["y"]]
        elif direcao == "direita":
            cands = [c for c in cands if c[0]["x"] > pai["x"] + 60 and c[0]["y"] >= pai["y"] - 12]
        if cands:
            cands.sort(key=lambda c: c[0]["y"])
            return cands[0]
        if time.time() >= fim:
            return None
        page.wait_for_timeout(150)


def descer(page, atual, texto, direcao):
    """Passa o mouse no item `atual` e espera o item `texto` do submenu aparecer.
    Só devolve quando o próximo nível está realmente na tela (não confia em tempo fixo)."""
    for tentativa in range(1, 4):
        pairar(page, atual[1])
        filho = esperar_item(page, texto, atual[0], direcao, timeout=2500)
        if filho:
            return filho
        log(f"   '{texto}' não apareceu ao passar o mouse (tentativa {tentativa}); reforçando o hover")
        try:  # menus antigos usam onmouseover inline: dispara direto no elemento
            for ev in ("mouseover", "mouseenter"):
                atual[1].dispatch_event(ev)
        except Exception:
            pass
        filho = esperar_item(page, texto, atual[0], direcao, timeout=1500)
        if filho:
            return filho
    raise RuntimeError(f"O submenu '{texto}' não abriu")


# ---------------------------------------------------------------------------
# Login e menu  (Sistema > Cadastros > Veículo > Cadastro de Veículos)
# ---------------------------------------------------------------------------
def entrar(page):
    page.goto(URL)
    page.wait_for_load_state("domcontentloaded")
    try:
        ctx = get_ctx(page, "#BOT_OK", timeout=8000)
    except RuntimeError:
        log("Sem tela de login: sessão já estava aberta")
        return
    campos = ctx.locator(
        "form[name='formlogin'] input:not([type='hidden']):not([type='button']):not([type='submit']),"
        "form#formlogin input:not([type='hidden']):not([type='button']):not([type='submit'])"
    )
    n = campos.count()
    if n != 3:
        raise RuntimeError(f"Esperava 3 campos no login (org, login, senha), achei {n}")

    # Ordem da tela: 0 Organização, 1 Login, 2 Senha. Digita um por vez, sem Tab.
    for i, (nome, valor) in enumerate((("organização", ORG), ("login", LOGIN), ("senha", SENHA))):
        el = campos.nth(i)
        el.click()
        el.fill("")
        el.press_sequentially(valor, delay=40)
        lido = el.input_value()
        if nome == "senha":
            if len(lido) != len(valor):
                log(f"   aviso: senha ficou com {len(lido)} caracteres, esperado {len(valor)}")
        elif lido != valor:
            log(f"   aviso: {nome} esperado '{valor}', ficou '{lido}'")
    ctx.locator("#BOT_OK").click()
    page.wait_for_timeout(2500)
    log("Login feito")


def abrir_menu_hover(page):
    """Caminho principal: mouse de verdade, um nível por vez, esperando cada submenu aparecer."""
    afastar(page)
    sistema = esperar_item(page, "Sistema", timeout=10000)
    if not sistema:
        raise RuntimeError("Não achei 'Sistema' na barra do topo")

    cadastros = None
    for tentativa in range(1, 4):
        # O menu pode abrir só de passar o mouse; clicar de novo FECHARIA. Por isso confere antes.
        pairar(page, sistema[1])
        cadastros = esperar_item(page, "Cadastros", sistema[0], "abaixo", timeout=900)
        if cadastros:
            break
        log(f"   clicando em 'Sistema' (tentativa {tentativa})")
        clicar(page, sistema[1])
        cadastros = esperar_item(page, "Cadastros", sistema[0], "abaixo", timeout=2500)
        if cadastros:
            break
        afastar(page)
        sistema = esperar_item(page, "Sistema", timeout=5000) or sistema
    if not cadastros:
        raise RuntimeError("O menu 'Sistema' não abriu")

    veiculo = descer(page, cadastros, "Veículo", "direita")
    final = descer(page, veiculo, "Cadastro de Veículos", "direita")
    clicar(page, final[1])


def _achar_qualquer(page, texto):
    """Primeiro elemento com esse texto em qualquer frame, visível ou não."""
    achado = None
    for fr in page.frames:
        try:
            loc = fr.get_by_text(texto, exact=True)
            for i in range(loc.count()):
                el = loc.nth(i)
                try:
                    if el.is_visible():
                        return el
                except Exception:
                    pass
                achado = achado or el
        except Exception:
            pass
    if achado is None:
        raise RuntimeError(f"Não achei '{texto}' em nenhum frame")
    return achado


def abrir_menu_js(page):
    """Plano B: não depende da posição do mouse. Dispara os eventos nos itens e, no final,
    aciona o handler (onclick) do item 'Cadastro de Veículos' direto no DOM."""
    for texto in ("Sistema", "Cadastros", "Veículo"):
        el = _achar_qualquer(page, texto)
        for ev in ("mouseover", "mouseenter", "mousedown", "mouseup", "click"):
            try:
                el.dispatch_event(ev)
            except Exception:
                pass
        page.wait_for_timeout(500)
    final = _achar_qualquer(page, "Cadastro de Veículos")
    try:
        acao = final.evaluate(
            "e => { let n = e; while (n && !n.onclick && n.tagName !== 'A' && n.parentElement) n = n.parentElement;"
            " return (n && (n.getAttribute('onclick') || n.getAttribute('href'))) || ''; }"
        )
        log(f"   ação do item 'Cadastro de Veículos': {str(acao)[:200] or '(sem onclick)'}")
    except Exception:
        pass
    final.evaluate(
        "e => { let n = e; while (n && !n.onclick && n.tagName !== 'A' && n.parentElement) n = n.parentElement;"
        " (n || e).click(); }"
    )


def abrir_url_direta(page):
    """Caminho principal do USES novo: abre o módulo direto pela URL (sem menu)."""
    page.goto(URL_CADASTRO)
    page.wait_for_load_state("domcontentloaded")


def abrir_link_menu(page):
    """Plano B: aciona o link do módulo na barra de menu (usa o _usesNavTo do próprio USES)."""
    for fr in page.frames:
        try:
            link = fr.locator("a[href*='modulo=frotaCadastroVeiculo']").first
            if link.count() > 0:
                link.evaluate("e => e.click()")
                return
        except Exception:
            pass
    raise RuntimeError("Link 'frotaCadastroVeiculo' não encontrado no menu")


def abrir_cadastro(page):
    metodos = (
        ("URL direta do módulo", abrir_url_direta),
        ("link do menu via DOM", abrir_link_menu),
        ("menu antigo, mouse", abrir_menu_hover),
        ("menu antigo, DOM", abrir_menu_js),
    )
    page.wait_for_timeout(1000)
    for i, (nome, fn) in enumerate(metodos, 1):
        try:
            log(f"Abrindo Cadastro de Veículos ({nome})")
            fn(page)
            get_ctx(page, "#placa", timeout=8000)
            foto(page, f"menu_ok_{i}")
            log("Tela de cadastro aberta")
            return
        except Exception as e:
            log(f"   menu falhou: {e}")
            foto(page, f"menu_falha_{i}")
            if i == 1:
                salvar_html(page, "menu_falha")  # só na 1ª falha: mostra o que o USES entregou
            try:
                afastar(page)
            except Exception:
                pass
    raise RuntimeError("Não consegui abrir Cadastro de Veículos pelo menu (prints e HTML em storage/debug)")


# ---------------------------------------------------------------------------
# Cadastro
# ---------------------------------------------------------------------------
def abrir_aba(page, ctx, btn_id, texto_btn, prova):
    """Clica numa aba e só segue quando um elemento da aba (prova) ficar visível."""
    esperar_habilitado(ctx, page, btn_id)
    tentativas = [
        lambda: ctx.locator(f"#{btn_id}").click(timeout=3000),
        lambda: clique_real(page, ctx.locator(f"#{btn_id}")),
        lambda: clique_real(page, ctx.get_by_text(texto_btn, exact=True).first),
        lambda: ctx.evaluate(f"document.getElementById('{btn_id}').click()"),
    ]
    for i, t in enumerate(tentativas, 1):
        try:
            t()
            ctx.locator(f"#{prova}").wait_for(state="visible", timeout=2000)
            log(f"   aba '{texto_btn}' aberta (tentativa {i})")
            return
        except Exception:
            continue
    raise RuntimeError(f"Não consegui abrir a aba '{texto_btn}'")


def cadastrar(page, v, dry_run=False):
    ctx = get_ctx(page, "#placa")
    P = perfil_modelo(v["modelo_nf"])  # FIXOS + dados do modelo (Saveiro, Strada...)

    ctx.locator("#botIncluirNovo").click()
    page.wait_for_timeout(1000)
    esperar_habilitado(ctx, page, "botOpcionaisId")

    # A frota é informada e conferida no painel junto com os dados extraídos dos PDFs.
    if v.get("numero_frota"):
        campo_frota = "num_frota" if ctx.locator("#num_frota").count() else "frota"
        digitar(ctx, campo_frota, v["numero_frota"])
    digitar(ctx, "placa", v["placa"].upper())
    digitar(ctx, "chassi", v["chassi"].upper())
    digitar(ctx, "cidade_emplacamento", P["cidade_emplacamento"])
    digitar(ctx, "renavam", v["renavam"])
    if v.get("mes_fab"):
        selecionar(ctx, "mes_fabricacao", v["mes_fab"])
    digitar(ctx, "ano", v["ano_fab"])
    digitar(ctx, "mod", v["ano_mod"])
    digitar(ctx, "cor", v["cor"].upper())
    digitar(ctx, "marca", P["marca"])
    digitar(ctx, "modelo", P["modelo"])
    lookup(ctx, page, "modelo_fipe", P["fipe"])

    selecionar(ctx, "combustivel", P["combustivel"])
    digitar(ctx, "tanque_litros", P["tanque_litros"])
    digitar(ctx, "km", P["km"])
    digitar(ctx, "medida_pneu", P["medida_pneu"])
    digitar(ctx, "motor", v["motor"].upper())
    lookup(ctx, page, "categoria", P["categoria"])
    selecionar(ctx, "tipo_locacao", P["tipo_locacao"])

    selecionar(ctx, "filial", P["filial"])
    selecionar(ctx, "assistencia24h", P["assistencia24h"])
    selecionar(ctx, "situacao", P["situacao"])
    digitar(ctx, "observacao", P["observacao"])
    log(f"{v['placa']}: dados principais preenchidos")
    if dry_run:
        foto(page, f"teste_{v['placa']}_1_dados")

    # Opcionais
    abrir_aba(page, ctx, "botOpcionaisId", "Opcionais", "check00")
    for cid, (nome, texto) in P["opcionais"].items():
        cb = ctx.locator(f"#{cid}")
        if not cb.is_checked():
            cb.check()
        if texto:
            ctx.locator(f"#obs{cid.replace('check', '')}").fill(texto)
    log(f"{v['placa']}: opcionais marcados")
    if dry_run:
        foto(page, f"teste_{v['placa']}_2_opcionais")

    # Comprado Em
    abrir_aba(page, ctx, "botDadosCompraId", "Comprado Em", "compra_aquisicao")
    d = data_br(v["nf_data"])
    digitar(ctx, "compra_aquisicao", d)
    digitar(ctx, "compra_origem", P["compra_origem"])
    digitar(ctx, "compra_nota_fiscal", nf_sem_zeros(v["nf_numero"]))
    digitar(ctx, "compra_valor", v["nf_valor"])
    digitar(ctx, "compra_km", P["compra_km"])
    digitar(ctx, "data_compra", d)
    digitar(ctx, "hora_compra", P["hora_compra"])
    log(f"{v['placa']}: dados da compra preenchidos")

    if dry_run:
        foto(page, f"teste_{v['placa']}_3_compra")
        if DRYRUN_ESPERA > 0:
            log(f"{v['placa']}: TESTE, NÃO salvo. Janela aberta por {DRYRUN_ESPERA}s para você conferir.")
            fim = time.time() + DRYRUN_ESPERA
            while time.time() < fim:
                page.wait_for_timeout(10000)
                log(f"   ...{max(0, int(fim - time.time()))}s")
        else:
            log(f"{v['placa']}: TESTE, NÃO salvo (prints em storage/debug).")
        return "TESTE"

    ctx.locator("#botSalvar").click()
    page.wait_for_timeout(1500)
    return "OK" if conferir(page, ctx, v["placa"]) else "VERIFICAR"


def conferir(page, ctx, placa):
    ctx.locator("#inp_formfiltro").fill(placa)
    ctx.locator("#bot_formfiltro").click()
    page.wait_for_timeout(1200)
    ok = ctx.get_by_text(placa).count() > 0
    log(f"{placa}: {'OK, achado na pesquisa' if ok else 'NÃO apareceu na pesquisa'}")
    return ok


def main():
    global DEBUG_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("arquivo", help="JSON com {dry_run, veiculos:[...]}")
    ap.add_argument("--debug-dir", default=os.path.join(BACKEND_DIR, "storage", "debug", "uses-manual"))
    args = ap.parse_args()
    DEBUG_DIR = args.debug_dir

    with open(args.arquivo, encoding="utf-8") as f:
        dados = json.load(f)
    veiculos = dados.get("veiculos") or []
    dry_run = bool(dados.get("dry_run"))
    if dry_run:
        veiculos = veiculos[:1]  # teste sem salvar: 1 veículo só (não há como "descartar" o formulário aberto)

    if not (LOGIN and SENHA):
        marca("RESULT", {"erro": "Defina USES_LOGIN e USES_SENHA no backend/.env", "resultados": []})
        return 2

    from playwright.sync_api import sync_playwright

    resultados = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=HEADLESS, slow_mo=SLOW_MO)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.on("dialog", lambda d: (log(f"Alerta do sistema: {d.message}"), d.accept()))
        try:
            entrar(page)
            abrir_cadastro(page)
            pronto = True
        except Exception as e:
            log(f"ERRO ao preparar o USES: {e}")
            foto(page, "erro_preparo")
            pronto = False
            for v in veiculos:
                resultados.append({"placa": v["placa"], "status": "ERRO", "msg": f"USES não abriu: {e}"})

        if pronto:
            for i, v in enumerate(veiculos, 1):
                marca("V", {"i": i, "total": len(veiculos), "placa": v["placa"]})
                try:
                    status = cadastrar(page, v, dry_run=dry_run)
                    resultados.append({"placa": v["placa"], "status": status, "msg": ""})
                except Exception as e:
                    log(f"{v['placa']}: ERRO {e}")
                    foto(page, f"erro_{v['placa']}")
                    resultados.append({"placa": v["placa"], "status": "ERRO", "msg": str(e)[:300]})
                    if i < len(veiculos):  # formulário ficou sujo: recomeça do login/menu
                        try:
                            entrar(page)
                            abrir_cadastro(page)
                        except Exception as e2:
                            log(f"Não consegui reabrir o cadastro: {e2}")
                            for restante in veiculos[i:]:
                                resultados.append({"placa": restante["placa"], "status": "ERRO",
                                                   "msg": "Não executado: o cadastro não reabriu após erro anterior"})
                            break
        browser.close()

    marca("RESULT", {"resultados": resultados})
    return 0


if __name__ == "__main__":
    sys.exit(main())
