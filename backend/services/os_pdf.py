"""Le a O.S. da B&C sem misturar colunas e sem duplicar a segunda via."""
import io
import re

import pdfplumber

NUM = r"\d{1,3}(?:\.\d{3})*,\d{2}"
# \D+? tambem atravessa a quebra de linha do nome do produtivo (GUILHERM / E)
ITEM = re.compile(
    rf"^(\d+) (\S+) \d{{2}}/\d{{2}}/\d{{4}} \D+?({NUM}) ({NUM}) (.+?) Normal \d+ ({NUM})\b", re.M)
SERVICO = re.compile(rf"^(\d+) - (.+?) ({NUM}) ({NUM}) ", re.M)


def _n(s):
    return float(s.replace(".", "").replace(",", "."))


def ler_os(caminho):
    with pdfplumber.open(caminho) as pdf:
        texto = "\n".join(p.extract_text(use_text_flow=True) or "" for p in pdf.pages)

    # So a primeira via: corta no primeiro rodape de totais
    fim = texto.find("OS não atualizada")
    via = texto[:fim] if fim >= 0 else texto

    itens = []
    for m in ITEM.finditer(via):
        seq, cod, qtd, total, desc, unit = m.groups()
        itens.append(dict(seq=int(seq), codigo=cod, descricao=desc.strip(),
                          qtd=_n(qtd), unitario=_n(unit), total=_n(total)))
    itens.sort(key=lambda i: i["seq"])

    servicos = [dict(codigo=c, descricao=d.strip(" -"), qtd=_n(q), total=_n(t))
                for c, d, q, t in SERVICO.findall(via)]

    # Confere com os totais impressos antes de deixar usar
    def impresso(padrao):
        m = re.search(padrao, via)
        return _n(m.group(1)) if m else None

    esperado_itens = impresso(rf"({NUM}) Total Itens")
    esperado_mao = impresso(rf"Total Mão de Obra \(=\): ({NUM})")
    for nome, lista, esperado in (("itens", itens, esperado_itens),
                                  ("mão de obra", servicos, esperado_mao)):
        soma = round(sum(x["total"] for x in lista), 2)
        if esperado is None or abs(soma - esperado) > 0.01:
            raise ValueError(f"Leitura de {nome} não confere: {soma} x {esperado}")

    return dict(itens=itens, servicos=servicos,
                total_itens=esperado_itens, total_mao_obra=esperado_mao,
                total=round(esperado_itens + esperado_mao, 2))


def orcamento_bc(caminho_ou_bytes):
    """Devolve o rascunho no formato da tela, ou None se não for O.S. deste layout."""
    origem = caminho_ou_bytes
    if isinstance(origem, bytes):
        origem = io.BytesIO(origem)
    with pdfplumber.open(origem) as pdf:
        texto = "\n".join(p.extract_text(use_text_flow=True) or "" for p in pdf.pages)
    if not all(t in texto for t in ("Total Ordem de Serviço", "OS não atualizada", "Total Itens")):
        return None
    if hasattr(origem, "seek"):
        origem.seek(0)
    dados = ler_os(origem)
    br = lambda v: f"{v:.2f}".replace(".", ",")
    itens = [dict(name=x["descricao"], source_code=x["codigo"], qty=br(x["qtd"]),
                  price=br(x["total"] / x["qtd"]), line_total=br(x["total"]), line_validated=True)
             for x in dados["itens"] + dados["servicos"]]
    placa = re.search(r"Placa:\s*([A-Z]{3}\d[A-Z0-9]\d{2})", texto)
    km = re.search(r"Placa:\s*\S+\s+\D*?(\d+)\s*\n", texto)
    return dict(plate=placa.group(1) if placa else "", supplier="33 - B & C Auto Center", km=km.group(1) if km else "",
                items=itens, total=dados["total"], total_informado=True,
                calculated_total=dados["total"], confidence=1.0, needs_review=True,
                warnings=[],
                source="pdf-os-bc")
