"""Associação inteligente: apelidos fixos -> regras locais -> IA.

A IA só ESCOLHE um código entre candidatos do catálogo; nunca inventa cadastro.
"""
import json
import logging
import os
import re
from difflib import SequenceMatcher
from pathlib import Path

import requests

from . import uses_catalog as cat

BASE = Path(__file__).resolve().parents[1]
APELIDOS_PATH = BASE / "catalogs" / "uses_apelidos.json"
APRENDIDAS_PATH = BASE / "data" / "uses_aprendidas.json"
_ABREV = {
    "combus": "combustivel", "comb": "combustivel", "sint": "sintetico",
    "diant": "dianteiro", "tras": "traseiro", "estab": "estabilizadora",
    "alinh": "alinhamento", "bal": "balanceamento", "subst": "substituicao",
}
log = logging.getLogger(__name__)


def _expandir(texto):
    return [_ABREV.get(t, t) for t in cat.normalizar(texto).split()]


def _ler(caminho):
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return {cat.normalizar(k): str(v) for k, v in dados.items()}
    except FileNotFoundError:
        return {}
    except (ValueError, AttributeError, OSError) as erro:
        log.warning("Arquivo de associações inválido (%s): %s", caminho.name, erro)
        return {}


def _por_codigo(codigo, score, metodo):
    for item in cat.carregar_catalogo():
        if item["code"] == codigo and item["active"]:
            return cat._publico(item, score, metodo)
    return None


def candidatos(descricao, limite=40):
    palavras = _expandir(descricao)
    frase = " ".join(palavras)

    def nota(item):
        alvo = item["tokens"]
        # Prefixo cobre abreviações que não estão na tabela.
        achou = sum(any(t == a or (len(t) >= 4 and a.startswith(t)) for a in alvo) for t in palavras)
        return achou / max(len(palavras), 1) + 0.5 * SequenceMatcher(None, frase, item["normalized"]).ratio()

    ativos = [i for i in cat.carregar_catalogo() if i["active"]]
    lista = sorted(ativos, key=nota, reverse=True)[:limite]
    # A mão de obra genérica sempre fica disponível como opção.
    lista += [i for i in ativos if i["normalized"] == "mao obra" and i not in lista]
    return lista


def perguntar_ia(descricao):
    chave = os.getenv("ANTHROPIC_API_KEY")
    if not chave:
        return None
    opcoes = candidatos(descricao)
    lista = "\n".join(f'{i["code"]} | {i["type"]} | {i["description"]}' for i in opcoes)
    prompt = (
        "Você associa itens de orçamento de oficina ao cadastro de uma locadora.\n"
        f"Item do orçamento: {json.dumps(descricao, ensure_ascii=False)}\n"
        f"Cadastros disponíveis (codigo | tipo | descrição):\n{lista}\n\n"
        "Escolha o cadastro equivalente. Não confunda peça com serviço de troca, nem lado, "
        "posição ou modelo de veículo diferentes. Use confianca \"alta\" só se for claramente "
        "o mesmo item; se houver dúvida, \"baixa\". Responda SOMENTE o JSON: "
        '{"codigo": "123" ou null, "confianca": "alta" ou "baixa"}'
    )
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": chave, "anthropic-version": "2023-06-01"},
            json={"model": os.getenv("USES_IA_MODELO", "claude-haiku-5-5"), "max_tokens": 1000,
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=30,
        )
        r.raise_for_status()
        texto = "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")
        resposta = json.loads(re.search(r"\{.*\}", texto, re.S).group(0))
        codigo = str(resposta.get("codigo"))
        if resposta.get("confianca") != "alta" or codigo not in {i["code"] for i in opcoes}:
            return None
        return codigo
    except Exception as erro:  # sem IA o item só fica pendente
        log.warning("IA indisponível para associar %r: %s", descricao, erro)
        return None


def _gravar(descricao, codigo):
    dados = _ler(APRENDIDAS_PATH)
    dados[cat.normalizar(descricao)] = codigo
    try:
        APRENDIDAS_PATH.parent.mkdir(parents=True, exist_ok=True)
        APRENDIDAS_PATH.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as erro:
        log.warning("Não consegui gravar a associação: %s", erro)


def associar_codigo(codigo_oficina):
    """Associa pelo código da peça/serviço na oficina (catalogs/bc_codigos.json)."""
    if not codigo_oficina:
        return None
    try:
        mapa = json.loads((BASE / "catalogs" / "bc_codigos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        log.warning("bc_codigos.json indisponível: %s", erro)
        return None
    codigo = mapa.get(str(codigo_oficina))
    return _por_codigo(str(codigo), 1.0, "apelido") if codigo else None


def associar(descricao):
    chave = cat.normalizar(descricao)
    if not chave:
        return None
    # Medida, família e a regra explícita de óleo precedem apelidos antigos.
    if cat.familia_especifica(descricao):
        return cat.associar_item(descricao)
    # Apelido escrito à mão vence tudo.
    codigo = _ler(APELIDOS_PATH).get(chave)
    if codigo and (achado := _por_codigo(codigo, 1.0, "apelido")):
        if cat.normalizar(achado['description']) == 'mao obra':
            local = cat.associar_item(descricao)
            if local and local['method'] != 'mao_de_obra_generica':
                return local
            achado.update(score=0.78, method='mao_de_obra_generica')
        return achado
    local = cat.associar_item(descricao)
    if local and local["method"] != "mao_de_obra_generica":
        return local
    codigo = _ler(APRENDIDAS_PATH).get(chave)
    if codigo and (achado := _por_codigo(codigo, 0.9, "ia")):
        return achado
    # A associação de orçamentos permanece inteiramente local.
    return local
