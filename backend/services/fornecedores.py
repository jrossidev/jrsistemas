"""Associa o fornecedor do orçamento à lista exportada do USES (catalogs/fornecedores_uses.csv)."""
import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / 'catalogs' / 'fornecedores_uses.csv'
SUFIXOS = {'ltda', 'eireli', 'me', 'epp', 'sa'}


def _nome(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c)).casefold()
    return ' '.join(p for p in re.findall(r'[a-z0-9]+', texto) if p not in SUFIXOS)


def _compacto(texto):
    return ''.join(p for p in _nome(texto).split() if p != 'e')


@lru_cache(maxsize=1)
def carregar():
    if not ARQUIVO.exists():
        return []
    with ARQUIVO.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


def rotulo(item):
    return f"{item['codigo']} - {item['nome']}"


def procurar(nome, texto=''):
    """Devolve os candidatos: código informado, depois CNPJ, depois nome/razão social."""
    lista = carregar()
    com_codigo = re.match(r'\s*(\d+)\s*-\s*(.+)', nome or '')
    if com_codigo:
        achados = [x for x in lista if x['codigo'] == com_codigo[1]]
        if achados and _nome(achados[0]['nome']) in _nome(com_codigo[2]):
            return achados

    cnpjs = {re.sub(r'\D', '', c) for c in re.findall(r'\d{2}\.?\d{3}\.?\d{3}/\d{4}-?\d{2}', texto)}
    achados = [x for x in lista if re.sub(r'\D', '', x['cnpj_cpf']) in cnpjs]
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
    # Começo do nome, sem ligar para espaços, "&" ou "e": "BC", "B e C", "b & c au".
    curto = _compacto(nome)
    if len(curto) < 2 or (len(alvo.split()) < 2 and len(curto) > 3):
        return []
    return [x for x in lista if _compacto(x['nome']).startswith(curto)]
