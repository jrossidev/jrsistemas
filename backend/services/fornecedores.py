"""Associa o fornecedor do orçamento à lista exportada do USES (catalogs/fornecedores_uses.csv)."""
import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / 'catalogs' / 'fornecedores_uses.csv'
SUFIXOS = {'ltda', 'eireli', 'me', 'epp', 'sa', 's', 'a', 'cia'}
CONECTORES = {'de', 'da', 'do', 'das', 'dos', 'e', 'em'}


def _nome(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c)).casefold()
    return ' '.join(p for p in re.findall(r'[a-z0-9]+', texto) if p not in SUFIXOS)


def _tokens_sig(texto):
    return [p for p in _nome(texto).split() if p not in CONECTORES and len(p) > 0]


def _compacto(texto):
    return ''.join(p for p in _nome(texto).split() if p != 'e')


def _chave_completa(item):
    return ' '.join(x for x in (item.get('nome', ''), item.get('razao_social', ''),
                                item.get('municipio_uf', '')) if x)


@lru_cache(maxsize=1)
def carregar():
    if not ARQUIVO.exists():
        return []
    with ARQUIVO.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


def rotulo(item):
    mun = (item.get('municipio_uf') or '').strip()
    base = f"{item['codigo']} - {item['nome']}"
    return f"{base} ({mun})" if mun else base


def procurar(nome, texto=''):
    """Devolve os candidatos: código informado, CNPJ, nome/razão social e tokens com cidade/UF."""
    lista = carregar()
    com_codigo = re.match(r'\s*(\d+)\s*-\s*(.+)', nome or '')
    if com_codigo:
        achados = [x for x in lista if x['codigo'] == com_codigo[1]]
        if achados:
            return achados

    cnpjs = {re.sub(r'\D', '', c) for c in re.findall(r'\d{2}\.?\d{3}\.?\d{3}/\d{4}-?\d{2}', texto)}
    cnpjs.discard('')
    if cnpjs:
        achados = [x for x in lista if re.sub(r'\D', '', x.get('cnpj_cpf', '')) in cnpjs]
        if achados:
            return achados

    alvo = _nome(nome)
    if not alvo:
        return []
    exatos = [x for x in lista if alvo in (_nome(x['nome']), _nome(x['razao_social']),
                                           _nome(f"{x['nome']} {x['razao_social']}"))]
    if exatos:
        return exatos
    if len(alvo.split()) > 1:
        contidos = [x for x in lista
                    if any(f' {alvo} ' in f' {_nome(x[c])} ' for c in ('nome', 'razao_social'))]
        if contidos:
            return contidos
    # Match por tokens significativos em nome + razão social + cidade/UF
    # Cobre casos como "B&C AUTO CENTER - CASCAVEL PR" ou "DPASCHOAL - PONTA GROSSA PR".
    tokens = _tokens_sig(nome)
    if len(tokens) >= 2:
        por_tokens = []
        for x in lista:
            alvo_item = set(_tokens_sig(_chave_completa(x)))
            if all(t in alvo_item or (len(t) >= 4 and any(a.startswith(t) for a in alvo_item))
                   for t in tokens):
                por_tokens.append(x)
        if por_tokens:
            return por_tokens
        # Tenta ignorar sufixo " - Cidade/UF" quando a cidade divergir ou faltar no CSV.
        sem_cidade = re.split(r'\s*-\s*', str(nome or ''), maxsplit=1)[0].strip()
        if sem_cidade and _nome(sem_cidade) != alvo:
            return procurar(sem_cidade, '')
    # Começo do nome, sem ligar para espaços, "&" ou "e": "BC", "B e C", "b & c au".
    curto = _compacto(nome)
    if len(curto) < 2 or (len(alvo.split()) < 2 and len(curto) > 3):
        return []
    return [x for x in lista if _compacto(x['nome']).startswith(curto)]


def listar_fornecedores(busca='', limite=25):
    """Lista fornecedores para autocomplete na tela de O.S."""
    lista = carregar()
    q = (busca or '').strip()
    if not q:
        return [{'codigo': x['codigo'], 'nome': x['nome'],
                 'municipio_uf': (x.get('municipio_uf') or '').strip(),
                 'label': rotulo(x)} for x in lista[:limite]]
    # Se já digitou parte de um nome ou código
    if q.isdigit():
        achados = [x for x in lista if x['codigo'].startswith(q)]
    else:
        achados = procurar(q)
        if not achados:
            tokens = _tokens_sig(q)
            if tokens:
                achados = [x for x in lista if all(
                    t in _nome(_chave_completa(x)) for t in tokens
                )]
    return [{'codigo': x['codigo'], 'nome': x['nome'],
             'municipio_uf': (x.get('municipio_uf') or '').strip(),
             'label': rotulo(x)} for x in achados[:limite]]
