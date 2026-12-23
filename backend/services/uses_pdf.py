"""Lê NF (DANFE) e CRLV-e em PDF e devolve os dados no formato que o robô do USES usa.

Uso pelo servidor: carregar_pasta(pasta) -> (veiculos, avisos).
Teste manual:  python -m services.uses_pdf pasta_com_pdfs [--dump]
"""
import json
import os
import re
import sys
from glob import glob

try:
    from services.uses_config import MESES
except ImportError:  # execução direta, fora do pacote
    from uses_config import MESES

RE_VIN = re.compile(r"\b(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-HJ-NPR-Z0-9]{17}\b")
RE_PLACA = re.compile(r"\b[A-Z]{3}\d[A-Z0-9]\d{2}\b")
RE_DINHEIRO = re.compile(r"\b\d{1,3}(?:\.\d{3})*,\d{2}\b")
# Motor: VW traz letras+números (CNX309709); Fiat traz só números (463579159844449)
RE_MOTOR = re.compile(r"^(?:(?=.*[A-Z])(?=.*\d)[A-Z0-9]{6,20}|\d{9,20})$")


def ler_texto(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        texto = "\n".join((p.extract_text() or "") for p in pdf.pages)
    if len(texto.strip()) < 50:
        raise RuntimeError(f"{os.path.basename(path)}: PDF sem texto (escaneado?). Precisa de OCR.")
    return texto


def tipo_doc(texto):
    u = texto.upper()
    if "DANFE" in u or "CHAVE DE ACESSO" in u:
        return "nf"
    if "LICENCIAMENTO" in u and "RENAVAM" in u:
        return "crlv"
    return None


def _linhas(texto):
    return [l.strip() for l in texto.splitlines() if l.strip()]


def _apos(linhas, padrao, n=2):
    """Devolve as n linhas seguintes à primeira linha que casa com o padrão."""
    for i, l in enumerate(linhas):
        if re.search(padrao, l, re.I):
            return linhas[i + 1:i + 1 + n]
    return []


def extrair_crlv(texto):
    u = texto.upper()
    linhas = _linhas(u)
    d = {}

    m = re.search(r"RENAVAM\D{0,40}?(\d{9,11})", u)
    d["renavam"] = m.group(1) if m else None

    ini = u.find("PLACA")
    m = RE_PLACA.search(u[ini:] if ini >= 0 else u)
    d["placa"] = m.group(0) if m else None

    m = re.search(r"ANO FABRICA\w+\s+ANO MODELO[^\n]*\n\s*(\d{4})\s+(\d{4})", u)
    d["ano_fab"], d["ano_mod"] = (m.group(1), m.group(2)) if m else (None, None)

    m = RE_VIN.search(u)
    d["chassi"] = m.group(0) if m else None

    # Motor: token alfanumérico nas linhas logo após o rótulo MOTOR
    d["motor"] = None
    excluir = {d["chassi"], d["placa"], d["renavam"]}
    for i, l in enumerate(linhas):
        if re.search(r"\bMOTOR\b", l):
            for prox in linhas[i + 1:i + 3]:
                for tok in prox.split():
                    if RE_MOTOR.match(tok) and tok not in excluir:
                        d["motor"] = tok
                        break
                if d["motor"]:
                    break
            if d["motor"]:
                break

    # Cor: o CRLV intercala textos de outras colunas logo abaixo do rótulo (ex.: "DEPARTAMENTO
    # NACIONAL DE TRÂNSITO"), então varre as linhas seguintes até achar "<COR> <COMBUSTÍVEL>".
    d["cor"] = None
    comb = r"(?:ALCOOL|ÁLCOOL|GASOLINA|DIESEL|FLEX|EL[ÉE]TRIC|GNV|H[ÍI]BRID)"
    for prox in _apos(linhas, r"COR PREDOMINANTE", 5):
        m = re.match(r"([A-ZÀ-Ú]+(?: [A-ZÀ-Ú]+)?)\s+" + comb, prox)
        if m:
            d["cor"] = m.group(1).strip()
            break

    # Modelo (ex.: VW/SAVEIRO CS RB MF). A linha traz o texto da coluna ao lado ("DADOS DO SEGURO...").
    d["modelo_nf"] = None
    for prox in _apos(linhas, r"MARCA\s*/\s*MODELO", 1):
        d["modelo_nf"] = re.split(r"\s+DADOS DO SEGURO", prox)[0].strip()

    return d


def extrair_nf(texto):
    u = texto.upper()
    linhas = _linhas(u)
    d = {}

    # 1) Nº com pontos (000.405.528); 2) chave de acesso de 44 dígitos (o nº da NF são os dígitos
    # 26-34: funciona em qualquer DANFE); 3) "Nº. 8634657" sem pontos.
    d["nf_numero"] = None
    m = re.search(r"N[ºO°]\.?\s*(\d{3}\.\d{3}\.\d{3})", u)
    if m:
        d["nf_numero"] = m.group(1).replace(".", "")
    if not d["nf_numero"]:
        # GM sometimes prints the NF as "N.º" (instead of "Nº.") and
        # the contiguous 44-digit access key is recovered from that label.
        m = re.search(r"N[ºO°]\.?\s*(\d{6,9})\b", u)
        d["nf_numero"] = m.group(1) if m else None
    if not d["nf_numero"]:
        # PDF text extraction may garble the superscript ordinal into "N.�".
        m = re.search(r"\bN[^A-Z0-9]{1,4}(\d{6,9})\b", u)
        d["nf_numero"] = m.group(1) if m else None
    if not d["nf_numero"]:
        m = re.search(r"(?<!\d)((?:\d{4}\s?){10}\d{4})(?!\d)", u)
        if m:
            d["nf_numero"] = re.sub(r"\s", "", m.group(1))[25:34]
    if not d["nf_numero"]:
        m = re.search(r"N[ºO°]\.?\s*(\d{6,9})\b", u)
        d["nf_numero"] = m.group(1) if m else None

    m = re.search(r"DATA DA EMISS[ÃA]O.*?(\d{2}[/.]\d{2}[/.]\d{4})", u, re.S)
    if not m:
        m = re.search(r"EMISS[ÃA]O:\s*(\d{2}[/.]\d{2}[/.]\d{4})", u)
    d["nf_data"] = m.group(1) if m else None
    if d["nf_data"]:
        d["nf_data"] = d["nf_data"].replace(".", "/")

    d["nf_valor"] = None
    for i, l in enumerate(linhas):
        if "VALOR TOTAL DA NOTA" in l or "VALOR TOTAL:" in l or "V. TOTAL DA NOTA" in l:
            for prox in linhas[i + 1:i + 3]:
                vals = RE_DINHEIRO.findall(prox)
                if vals:
                    # DANFEs de montadoras trazem vários valores na mesma linha; total fica
                    # ao fim da seção tributária, normalmente depois do rótulo V. TOTAL DA NOTA.
                    d["nf_valor"] = vals[-1]
                    break
            break
    if not d["nf_valor"]:
        m = re.search(r"VALOR TOTAL:\s*R\$?\s*(\d{1,3}(?:\.\d{3})*,\d{2})", u)
        if m:
            d["nf_valor"] = m.group(1)
    if not d["nf_valor"]:
        for l in linhas:
            if "V. TOTAL DA NOTA" in l:
                vals = RE_DINHEIRO.findall(l)
                if vals:
                    d["nf_valor"] = vals[-1]
                    break
    return d


def _compacto(s):
    return re.sub(r"\s+", "", s.upper())


def montar(crlv, nf, txt_nf):
    d = {**crlv, **nf}
    d["mes_fab"] = MESES[int(nf["nf_data"][3:5]) - 1] if nf.get("nf_data") else None
    obrig = ["placa", "chassi", "renavam", "ano_fab", "ano_mod", "cor", "motor",
             "modelo_nf", "nf_numero", "nf_data", "nf_valor"]
    faltando = [k for k in obrig if not d.get(k)]
    if faltando:
        raise ValueError(f"Não consegui extrair: {', '.join(faltando)}")
    avisos = []
    if _compacto(d["chassi"]) not in _compacto(txt_nf):
        avisos.append("chassi do CRLV não encontrado no texto da NF (conferir se é a NF certa)")
    if _compacto(d["motor"]) not in _compacto(txt_nf):
        avisos.append("motor do CRLV não encontrado no texto da NF")
    d["_avisos"] = avisos
    return d


def carregar_pasta(pasta, dump=False):
    """Lê todos os PDFs da pasta, classifica em NF/CRLV e pareia pelo chassi."""
    nfs, crlvs, ignorados = [], [], []
    for path in sorted(glob(os.path.join(pasta, "*.pdf"))):
        texto = ler_texto(path)
        if dump:
            with open(path + ".txt", "w", encoding="utf-8") as f:
                f.write(texto)
        t = tipo_doc(texto)
        if t == "nf":
            nfs.append((path, texto))
        elif t == "crlv":
            crlvs.append((path, texto))
        else:
            ignorados.append(path)

    veiculos, avisos = [], [f"Ignorado (nem NF nem CRLV): {p}" for p in ignorados]
    usadas = set()
    for cpath, ctxt in crlvs:
        crlv = extrair_crlv(ctxt)
        par = None
        if crlv.get("chassi"):
            for npath, ntxt in nfs:
                if npath not in usadas and _compacto(crlv["chassi"]) in _compacto(ntxt):
                    par = (npath, ntxt)
                    break
        if par is None:
            livres = [x for x in nfs if x[0] not in usadas]
            if len(crlvs) == 1 and len(livres) == 1:
                par = livres[0]  # único par na pasta
            else:
                avisos.append(f"{os.path.basename(cpath)}: nenhuma NF com esse chassi")
                continue
        usadas.add(par[0])
        try:
            veiculos.append(montar(crlv, extrair_nf(par[1]), par[1]))
        except ValueError as e:
            avisos.append(f"{os.path.basename(cpath)} + {os.path.basename(par[0])}: {e}")
    for npath, _ in nfs:
        if npath not in usadas:
            avisos.append(f"{os.path.basename(npath)}: NF sem CRLV correspondente")
    return veiculos, avisos


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    vs, avs = carregar_pasta(sys.argv[1], dump="--dump" in sys.argv)
    for v in vs:
        print(json.dumps(v, ensure_ascii=False, indent=2))
    for a in avs:
        print("AVISO:", a)
