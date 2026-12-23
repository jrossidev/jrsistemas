"""Lê a 'Autorização de Locação de Veículos' da Unicampo (PDF) e devolve os campos do contrato.

O PDF do ERP da Unicampo tem a estrutura interna "torta": o pdfplumber nem abre e o pypdf comum devolve os
rótulos separados dos valores. Por isso aqui o texto é reconstruído PELA POSIÇÃO na página (x, y), em Python puro
(funciona no Windows, sem programas externos).

Uso pelo servidor: extrair_autorizacao(caminho_pdf) -> dict
Teste manual:     python -m services.unicampo_pdf arquivo.pdf
"""
import re
import sys


def linhas_por_posicao(path):
    """Devolve as linhas da 1ª página, cada uma com os trechos ordenados da esquerda p/ direita."""
    import pypdf
    pagina = pypdf.PdfReader(path).pages[0]
    trechos = []

    def visitor(texto, cm, tm, _fd, _fs):
        if texto and texto.strip():
            a, b, c, d, e, f = cm
            x = tm[4] * a + tm[5] * c + e
            y = tm[4] * b + tm[5] * d + f
            trechos.append((y, x, texto.strip()))

    pagina.extract_text(visitor_text=visitor)
    linhas = []
    for y, x, t in sorted(trechos, key=lambda z: (-z[0], z[1])):
        if linhas and abs(linhas[-1][0] - y) <= 2.5:
            linhas[-1][1].append((x, t))
        else:
            linhas.append([y, [(x, t)]])
    return [" ".join(t for _x, t in sorted(itens)) for _y, itens in linhas]


def e_autorizacao(linhas):
    u = "\n".join(linhas).upper()
    return "AUTORIZA" in u and "COOPERADO" in u and "LOCA" in u


def _linha(linhas, prefixo):
    for l in linhas:
        if re.match(prefixo, l, re.I):
            return l
    return ""


def _m(padrao, texto, grupo=1, flags=re.I):
    m = re.search(padrao, texto, flags)
    return m.group(grupo).strip() if m else None


def extrair_autorizacao(path):
    L = linhas_por_posicao(path)
    if not e_autorizacao(L):
        raise ValueError("Este PDF não parece ser a Autorização de Locação da Unicampo.")
    d = {}

    l = _linha(L, r"Cooperado:")
    d["cooperado_codigo"] = _m(r"Cooperado:\s*(\d+)", l)
    d["nome"] = _m(r"Cooperado:\s*\d+\s*-\s*(.+)$", l)
    d["locadora"] = _m(r"Locadora:\s*\d*\s*-?\s*(.+)$", _linha(L, r"Locadora:"))

    l = _linha(L, r"RG:")
    d["rg"] = _m(r"(\d{1,2}\.?\d{3}\.?\d{3}-?[\dXx])", l)
    d["rg_orgao"] = _m(r"\b([A-Z]{2,6})\s+[A-Z]{2}\s+\d{2}/\d{2}/\d{4}", l, 1, 0)
    d["rg_uf"] = _m(r"\b[A-Z]{2,6}\s+([A-Z]{2})\s+\d{2}/\d{2}/\d{4}", l, 1, 0)
    d["cpf"] = _m(r"(\d{3}\.\d{3}\.\d{3}-\d{2})", _linha(L, r"CPF:"))
    d["nascimento"] = _m(r"(\d{2}/\d{2}/\d{4})", _linha(L, r"Nascimento:"))

    fones = re.findall(r"\(\d{2}\)\s*\d{4,5}-\d{4}", _linha(L, r"Fixo:"))
    d["telefone"] = re.sub(r"\s+", " ", fones[-1]) if fones else None   # prefere o celular (último)
    d["email"] = _m(r"([\w.\-+]+@[\w.\-]+\.\w+)", _linha(L, r"E-mail:"))

    l = _linha(L, r"Endere[çc]o:")
    m = re.search(r"Endere[çc]o:\s*(.+?)\s+(\d+[A-Za-z]?|S/?N)\s+(.+)$", l, re.I)
    d["logradouro"], d["numero"], d["bairro"] = (x.strip() for x in m.groups()) if m else (None, None, None)
    l = _linha(L, r"Cidade:")
    d["cidade"] = _m(r"Cidade:\s*(.+?)\s+\d{5}-?\d{3}", l) or _m(r"Cidade:\s*(.+)$", l)
    d["cep"] = _m(r"(\d{5}-?\d{3})", l)

    l = _linha(L, r"Tipo:")
    d["cnh_numero"] = _m(r"\b(\d{11})\b", l)
    d["cnh_categoria"] = _m(r"\b\d{11}\s*([A-E]{1,3})\b", l, 1, 0)
    datas = re.findall(r"\d{2}/\d{2}/\d{4}", _linha(L, r"Data Emiss[ãa]o:\s*\d{2}/\d{2}/\d{4}\s*Vencimento") or
                       next((x for x in L if "Vencimento" in x), ""))
    d["cnh_validade"] = datas[-1] if datas else None

    l = _linha(L, r"Marca:")
    d["marca"] = _m(r"Marca:\s*(.+?)\s+Modelo:", l)
    d["modelo"] = _m(r"Modelo:\s*(.+)$", l)
    l = _linha(L, r"Vers[ãa]o:")
    d["versao"] = _m(r"Vers[ãa]o:\s*(.+?)\s+Motoriza", l)
    d["motorizacao"] = _m(r"Motoriza[çc][ãa]o:\s*([\d.,]+)", l)
    d["combustivel"] = _m(r"Combust[íi]vel:\s*(\w+)", _linha(L, r"Combust"))
    placa = (_m(r"Placa:\s*(\S+)", _linha(L, r"Placa:")) or "").upper()
    d["placa_autorizacao"] = placa if re.fullmatch(r"[A-Z]{3}\d[A-Z0-9]\d{2}", placa) else None  # 'INDEFIN' = sem placa
    d["valor_mensal"] = _m(r"Valor Loca[çc][ãa]o:\s*([\d.]+,\d{2})", _linha(L, r"Valor Loca"))
    d["inicio"] = _m(r"Data Entrega:\s*(\d{2}/\d{2}/\d{4})", _linha(L, r"Data Entrega"))
    d["fim"] = _m(r"Devolu[çc][ãa]o do Ve[íi]culo:\s*(\d{2}/\d{2}/\d{4})", _linha(L, r"Data prevista"))
    d["cidade_entrega"] = _m(r"Cidade Entrega:\s*(.+)$", _linha(L, r"Cidade Entrega"))

    obrig = ["nome", "cpf", "rg", "valor_mensal", "inicio", "fim", "modelo", "logradouro", "cep"]
    d["avisos"] = [f"Não encontrei na autorização: {k}" for k in obrig if not d.get(k)]
    return d


if __name__ == "__main__":
    import json
    print(json.dumps(extrair_autorizacao(sys.argv[1]), ensure_ascii=False, indent=2))
