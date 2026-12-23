"""Leitura e associação dos itens cadastrados no catálogo de peças/serviços USES."""
import csv
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path


CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalogs" / "uses_pecas_servicos.csv"
_STOPWORDS = {
    "a", "as", "ao", "aos", "com", "da", "das", "de", "do", "dos", "e",
    "em", "na", "nas", "no", "nos", "o", "os", "para", "por", "un",
    "unidade", "unidades", "peca", "pecas", "item",
}

_MARCAS_PNEU = {
    'comforser', 'continental', 'barum', 'goodyear', 'michelin', 'pirelli',
    'bridgestone', 'dunlop', 'xbri', 'linglong', 'firestone', 'hankook',
    'kumho', 'sailun', 'westlake', 'lanvigator', 'triangle', 'roadstone',
    'premiorri', 'achilles', 'yokohama', 'ornet', 'ironhead', 'cotechoo',
}
_MEDIDA_PNEU = re.compile(r'\b(\d{3})\s*[/x-]\s*(\d{2})\s*(?:z?r\s*|[/ -]\s*)(\d{2})(?!\d)')
_MODELO_PNEU = re.compile(r'\b[a-z]{1,4}[- ]?\d{2,5}[a-z]?\b')
_SERVICO = re.compile(r'\b(?:mao\s+(?:de\s+)?obra|troca|trocar|substituicao|substituir|'
                      r'instalacao|instalar|montagem|desmontagem|servico|revisao|limpeza)\b')
_OUTRO_OLEO = re.compile(r'\b(?:filtro|cambio|transmissao|diferencial|hidraulico|hidraulica|'
                          r'freio|direcao|compressor|refrigeracao|caixa|graxa)\b')
_PECA_DO_MOTOR = re.compile(r'\b(?:tampa|carter|bomba|sensor|anel|bujao|retentor|mangueira|'
                            r'valvula|flange|radiador|vareta|aditivo|tratamento|fluido|kit)\b')
_LINHA_OLEO_MOTOR = re.compile(r'\b(?:selenia|petronas|magnatec|helix|quartz|motul|'
                               r'mopar\s+maxpro|mobil\s+super|castrol\s+edge)\b')
_EXPANSOES_SERVICO = {
    'subst': 'troca', 'substituicao': 'troca', 'substituir': 'troca',
    'subs': 'troca', 'substit': 'troca', 'trocar': 'troca',
    'valv': 'valvula', 'valcula': 'valvula',
    'estab': 'estabilizadora', 'estb': 'estabilizadora', 'diant': 'dianteiro',
    'tras': 'traseiro', 'dir': 'direito', 'esq': 'esquerdo',
    'ld': 'direito', 'le': 'esquerdo', 'lamp': 'lampada',
}
_OPOSICOES = (
    ({'direito', 'direita'}, {'esquerdo', 'esquerda'}),
    ({'dianteiro', 'dianteira', 'frente'}, {'traseiro', 'traseira', 'tras'}),
)
_ESPECIFICACOES = {
    'lampada': r'\bh[-\s]*\d{1,2}\b',
    'polos': r'\b\d+\s*polos?\b',
    'viscosidade': r'\b\d{1,2}\s*w\s*\d{2}\b',
    'tensao': r'\b\d{1,3}\s*v\b',
    'amperagem': r'\b\d{1,3}\s*ah\b',
}


@lru_cache(maxsize=10000)
def _especificacoes(texto):
    base = _texto_base(texto)
    return {tipo: {re.sub(r'[-\s]+', '', m.group()).rstrip('s') for m in re.finditer(padrao, base)}
            for tipo, padrao in _ESPECIFICACOES.items()}


def _especificacao_incompativel(consulta, candidato):
    origem, alvo = _especificacoes(consulta), _especificacoes(candidato)
    return any(valores and not valores <= origem[tipo] for tipo, valores in alvo.items())


@lru_cache(maxsize=10000)
def _termos_servico(texto):
    return frozenset(_EXPANSOES_SERVICO.get(t, t) for t in normalizar(texto).split())


def _conflito_posicao(consulta, candidato):
    return any((consulta & a and candidato & b) or (consulta & b and candidato & a)
               for a, b in _OPOSICOES)


@lru_cache(maxsize=50000)
def _termo_compativel(termo, origem):
    return termo in origem or (len(termo) >= 5 and any(
        len(outro) >= 5 and SequenceMatcher(None, termo, outro).ratio() >= .84 for outro in origem))


def _servico_compativel(descricao, candidato):
    ignorar = {'mao', 'obra', 'servico', 'm', 'o'}
    origem = _termos_servico(descricao) - ignorar
    alvo = _termos_servico(candidato) - ignorar
    objetos = alvo - {'troca', 'instalacao', 'montagem', 'desmontagem', 'remocao'}
    if objetos and objetos <= {'luz', 'peca', 'componente', 'veiculo'}:
        return False
    return all(_termo_compativel(t, origem) for t in alvo)


def _associar_alinhamento(descricao, itens):
    termos = set(normalizar(descricao).split())
    permitidos = {'alinhamento', 'balanceamento', 'roda', 'coluna', 'carro',
                  'passeio', 'paseio', 'utilitario', 'leve', 'veiculo', 'linha', 'pneu',
                  'geometria', 'servico', 'direcao', 'veicular', 'car', 'aro', 'r', 'p',
                  'rd', '3', 'd'}
    if not termos or not termos <= permitidos | {t for t in termos if t.isdigit()}:
        return None
    alinhamento, balanceamento = 'alinhamento' in termos, 'balanceamento' in termos
    if not (alinhamento or balanceamento):
        return None
    passeio = bool(termos & {'passeio', 'paseio', 'utilitario', 'leve', 'carro'})
    alvo = ('Alinhamento e Balanceamento' if alinhamento and balanceamento else
            'Alinhamento direcao' if alinhamento and 'direcao' in termos and not passeio else
            'Alinhamento passeio' if alinhamento and passeio else
            'Balanceamento passeio' if balanceamento and passeio else
            'Alinhamento' if alinhamento else 'Balanceamento')
    encontrados = [i for i in itens if i['active'] and i['type'] == 'Serviço'
                   and i['normalized'] == normalizar(alvo)]
    if encontrados:
        return _publico(min(encontrados, key=lambda i: int(i['code'])), .95, 'regra')
    return None


def _associar_peca_padrao(descricao, itens):
    t = _texto_base(descricao)
    if _SERVICO.search(t):
        return None
    kit = bool(re.search(r'\b(?:kit|jogo|conjunto|par)\b', t))
    alvo = None
    if kit and not re.search(r'\bkit\s+bat(?:ente)?\s+amort\w*\b', t):
        return None
    if re.search(r'\bbucha\s+(?:da\s+)?bandeja\b', t):
        alvo = 'Bucha da Bandeja'
    elif re.search(r'\bbucha\s+(?:da\s+)?barra\s+(?:estab\w*|estb)\b', t):
        alvo = 'Bucha da barra estabilizadora'
    elif re.search(r'\bcoxim\s+(?:do\s+)?motor\b', t) and not re.search(r'\b(?:cambio|transmissao)\b', t):
        alvo = 'Coxim do motor'
    elif re.search(r'\bkit\s+bat(?:ente)?\s+amort\w*\b', t):
        alvo = ('Kit Batente amortecedor diant' if re.search(r'\bdiant\w*\b', t) else
                'Kit Batente amortecedores traseiros' if re.search(r'\btras\w*\b', t) else
                'Kit Batente amortecedor')
    elif re.search(r'\baditivo\s+(?:de\s+)?radiador\b', t):
        alvo = 'Aditivo de radiador'
    elif re.search(r'\banel\s+(?:do\s+)?bujao\s+carter[a-z]?\b', t):
        alvo = 'Anel do Bujao'
    elif re.search(r'\boleo\s+p?compressor\b', t) and re.search(r'\b(?:ar|condicionado)\b', t):
        alvo = 'Oleo compressor'
    elif re.search(r'\bbujao\s+(?:de\s+)?escoamento\b', t):
        alvo = 'Bujao escoamento'
    elif re.search(r'\bpalhetas?\b', t) and not re.search(r'\b(?:traseir\w*|jogo|kit)\b', t):
        alvo = 'Palheta do Parabriza' if re.search(r'\b(?:parabrisa|para.brisa|dianteir\w*)\b', t) else 'Palheta'
    if not alvo:
        return None
    chave = normalizar(alvo)
    opcoes = []
    for item in itens:
        if not item['active'] or item['type'] != 'Peça':
            continue
        nome = re.sub(r'^[A-Z0-9]*\d[A-Z0-9]*[- ]+', '', item['description'], flags=re.I)
        if normalizar(nome) == chave:
            opcoes.append(item)
    if opcoes:
        return _publico(min(opcoes, key=lambda i: int(i['code'])), .88, 'aproximado')
    return None


def _associar_carroceria(descricao, itens):
    t = _texto_base(descricao)
    if _SERVICO.search(t) or re.search(
            r'\b(?:lamp\w*|guia|moldura|suporte|milha|auxiliar|repar\w*|recup\w*|pint\w*|funilar\w*)\b', t):
        return None
    if len(re.findall(r'\b(?:paralama|farol|capo)\b', t)) != 1:
        return None
    lado = ('esquerdo' if re.search(r'\b(?:esq\w*|l\.?e)\b', t) else
            'direito' if re.search(r'\b(?:dir\w*|l\.?d)\b', t) else '')
    alvos = []
    if re.search(r'\bparalama\b', t) and lado:
        alvos = ['Paralama ' + lado]
    elif re.search(r'\bfarol\b', t) and lado:
        alvos = ['Farol ' + ('esq' if lado == 'esquerdo' else 'dir'),
                 'Farol dianteiro ' + lado]
    elif re.search(r'\bcapo\b', t):
        alvos = ['Capo Dianteiro']
    if not alvos:
        return None
    chaves = [normalizar(a) for a in alvos]
    opcoes = [i for i in itens if i['active'] and i['type'] == 'Peça' and i['normalized'] in chaves]
    if opcoes:
        melhor = min(opcoes, key=lambda i: (chaves.index(i['normalized']), int(i['code'])))
        return _publico(melhor, .89, 'aproximado')
    return None


def _atributos_lampada(descricao):
    t = _texto_base(descricao)
    grupos = set(re.findall(r'\bh[-\s]*\d{1,2}\b|\b\d+\s*polos?\b', t))
    grupos = {re.sub(r'[-\s]+', '', g).rstrip('s') for g in grupos}
    for nome, padrao in {
        'farol': r'\bfarol\b', 'freio': r'\bfreio\b', 'seta': r'\bseta\b',
        'pingo': r'\bpingo\b', 'esmagada': r'\besmagada\b',
        'halogena': r'\bhalogena\b', 'meia luz': r'\bmeia\s+luz\b',
        'milha': r'\bmilha\b', 'neblina': r'\bneblina\b', 'led': r'\bled\b',
        'lanterna': r'\blanterna\b', 'dianteiro': r'\bdiant\w*\b',
        'traseiro': r'\btras\w*\b', 'direito': r'\b(?:dir\w*|l\.?d)\b',
        'esquerdo': r'\b(?:esq\w*|l\.?e)\b',
    }.items():
        if re.search(padrao, t):
            grupos.add(nome)
    if (re.search(r'\bh[-\s]*4\b', t) and re.search(r'\b12\s*v\b', t)
            and re.search(r'\b60\s*/\s*[\d s]{2,4}w\b', t) and 'led' not in grupos):
        grupos.add('halogena')
    return frozenset(grupos)


def _associar_lampada(descricao, itens):
    t = _texto_base(descricao)
    if _SERVICO.search(t) or not re.search(r'\b(?:lamp|lampadas?)\b', t):
        return None
    atributos = _atributos_lampada(descricao)
    if not atributos:
        return None
    opcoes = []
    for item in itens:
        nome = item['description']
        if not item['active'] or item['type'] != 'Peça':
            continue
        if not re.search(r'\blampadas?\b', _texto_base(nome)) or _SERVICO.search(_texto_base(nome)):
            continue
        alvo = _atributos_lampada(nome)
        if alvo and alvo <= atributos and not _especificacao_incompativel(descricao, nome):
            peso = sum(2 if a in {'esmagada', 'pingo', 'halogena'} or a.startswith('h')
                       else 1 for a in alvo)
            opcoes.append((peso, item))
    if not opcoes:
        return None
    opcoes.sort(key=lambda x: (-x[0], int(x[1]['code'])))
    melhor = opcoes[0]
    if len({i['normalized'] for n, i in opcoes if n == melhor[0]}) > 1:
        return None
    return _publico(melhor[1], .90, 'aproximado')


def _associar_revisao(descricao, itens):
    sem_codigo = re.sub(r'^\d{1,2}[.)]?\s+(?=[A-Z0-9]*\d[A-Z0-9]{4,}\s)', '',
                        str(descricao), flags=re.I)
    sem_codigo = re.sub(r'^[A-Z0-9]*\d[A-Z0-9]{4,}\s+', '', sem_codigo, flags=re.I)
    t = normalizar(sem_codigo)
    palavras = set(t.split())
    if 'revisao' not in palavras:
        return None
    permitidas = {'revisao', 'servico', 'mao', 'obra', 'veicular', 'flex', 'km',
                  'primeira', '1', 'a', 'ou'}
    if not palavras <= permitidas:
        return None
    primeira = 'primeira' in palavras or '1' in palavras
    alvo = normalizar('Serviços primeira revisao' if primeira else 'Mao de Obra de Revisao')
    opcoes = [i for i in itens if i['active'] and i['type'] == 'Serviço' and i['normalized'] == alvo]
    if opcoes:
        return _publico(min(opcoes, key=lambda i: int(i['code'])), .9, 'aproximado')
    return None


def _associar_servico(descricao, itens):
    consulta = _termos_servico(descricao)
    acoes = {'troca', 'instalacao', 'montagem', 'desmontagem', 'remocao'}
    ign = {'mao', 'obra', 'servico'} | acoes
    objetos = consulta - ign
    if not objetos:
        return None
    opcoes = []
    for item in itens:
        if not item['active'] or item['type'] != 'Serviço':
            continue
        termos = _termos_servico(item['description'])
        if (_conflito_posicao(consulta, termos) or
                _especificacao_incompativel(descricao, item['description'])):
            continue
        alvo = termos - ign
        if not alvo:
            continue
        if alvo <= {'luz', 'peca', 'componente', 'veiculo'}:
            continue
        # Cada termo específico do cadastro precisa aparecer no orçamento.
        acoes_alvo, acoes_consulta = termos & acoes, consulta & acoes
        if not all(_termo_compativel(t, objetos) for t in alvo) or (acoes_consulta and acoes_alvo - acoes_consulta):
            continue
        if not acoes_consulta and acoes_alvo - {'troca'}:
            continue
        if len(alvo) < 2 and not (termos & consulta & acoes):
            continue
        opcoes.append((len(alvo), len(termos & consulta), item))
    if not opcoes:
        return None
    opcoes.sort(key=lambda x: (-x[0], -x[1], int(x[2]['code'])))
    melhor = opcoes[0]
    empatados = [i for a, b, i in opcoes if (a, b) == melhor[:2]]
    if len({i['normalized'] for i in empatados}) > 1:
        return None
    return _publico(melhor[2], 0.95 if melhor[2]['normalized'] == normalizar(descricao) else 0.89,
                    'regra' if melhor[2]['normalized'] == normalizar(descricao) else 'aproximado')


def _texto_base(texto):
    texto = unicodedata.normalize('NFKD', str(texto or '')).casefold()
    return ''.join(c for c in texto if not unicodedata.combining(c))


def _medida_pneu(texto):
    medidas = {m.groups() for m in _MEDIDA_PNEU.finditer(_texto_base(texto))
               if 125 <= int(m[1]) <= 385 and 20 <= int(m[2]) <= 95 and 10 <= int(m[3]) <= 26}
    return next(iter(medidas)) if len(medidas) == 1 else None


def _marca_pneu(texto):
    palavras = set(re.findall(r'[a-z]+', _marcas_unidas(texto)))
    return palavras & _MARCAS_PNEU


def _marcas_unidas(texto):
    texto = _texto_base(texto)
    return re.sub(r'\bling\s+long\b', 'linglong', texto)


def _modelos_pneu(texto):
    return {re.sub(r'[- ]', '', m.group()) for m in _MODELO_PNEU.finditer(
        _MEDIDA_PNEU.sub(' ', _texto_base(texto)))}


def _atributos_pneu(texto):
    texto = _MEDIDA_PNEU.sub(' ', _marcas_unidas(texto))
    palavras = re.findall(r'[a-z][a-z0-9]*|\d+[a-z]+', texto)
    comuns = _MARCAS_PNEU | {'pneu', 'pneus', 'pn', 'radial', 'tubeless', 'sem', 'camara',
                              'para', 'uso', 'com', 'de', 'do', 'da', 'r'}
    return {p for p in palavras if p not in comuns and len(p) >= 2}


def _familia_filtro(texto):
    t = _texto_base(texto)
    if not re.search(r'\bfiltros?\b', t) or _SERVICO.search(t):
        return None
    if re.search(r'\b(?:cabine|polen|ar\s*[/ -]?\s*c\b|ar\s*condicionado)\b', t):
        return 'cabine'
    if re.search(r'\b(?:oleo|lubrificante|lubrif)\b', t):
        return 'oleo' if not re.search(r'\b(?:cambio|transmissao|hidraulico)\b', t) else None
    if re.search(r'\b(?:combustivel|diesel|gasolina|etanol)\b', t):
        return 'combustivel'
    if re.search(r'\bar\b', t):
        return 'ar'
    return None


def familia_especifica(descricao):
    """Identifica famílias com regras explícitas de associação do cadastro."""
    t = _texto_base(descricao)
    if _SERVICO.search(t):
        return None
    if _medida_pneu(t):
        return 'pneu'
    filtro = _familia_filtro(t)
    if filtro:
        return filtro
    if re.search(r'\bfiltros?\b', t):
        return None
    if not _OUTRO_OLEO.search(t) and not _PECA_DO_MOTOR.search(t):
        motor = re.search(r'\b(?:oleo|lubrificante)\s+(?:(?:de|do|para)\s+)?motor\b', t)
        viscosidade = re.search(r'\b(?:0|5|10|15|20|25)\s*w\s*(?:16|20|30|40|50|60)\b', t)
        if not viscosidade and re.search(r'\boleo\b', t):
            viscosidade = re.search(r'\bow\s*(?:16|20|30|40|50|60)\b', t)
        if motor or (viscosidade and ('oleo' in t or _LINHA_OLEO_MOTOR.search(t))):
            return 'oleo_motor'
    return None


def _associar_familia(descricao, familia, itens):
    ativos = [i for i in itens if i['active'] and i['type'] == 'Peça']
    if familia == 'oleo_motor':
        alvo = normalizar('Oleo de motor para 10.000km')
        encontrados = [i for i in ativos if i['normalized'] == alvo]
        if encontrados:
            return _publico(min(encontrados, key=lambda i: int(i['code'])), 0.99, 'regra')
        return None
    if familia == 'pneu':
        medida, marcas, modelos = _medida_pneu(descricao), _marca_pneu(descricao), _modelos_pneu(descricao)
        atributos = _atributos_pneu(descricao)
        opcoes = []
        for item in ativos:
            nome = item['description']
            if not re.search(r'\b(?:pneus?|pn)\b', _texto_base(nome)) or _medida_pneu(nome) != medida:
                continue
            marca_item, modelo_item = _marca_pneu(nome), _modelos_pneu(nome)
            if marcas and not marcas.intersection(marca_item):
                continue
            if modelo_item and (not modelos or not modelo_item <= modelos):
                continue
            atributos_item = _atributos_pneu(nome)
            if not atributos_item <= atributos:
                continue
            if not marcas and marca_item:
                # Sem marca no orçamento, só aceite um cadastro genérico.
                continue
            opcoes.append((len(atributos_item), bool(marca_item & marcas), item))
        if not opcoes:
            return None
        opcoes.sort(key=lambda x: (-x[0], -x[1], len(x[2]['normalized']), int(x[2]['code'])))
        melhor = opcoes[0]
        return _publico(melhor[2], 0.96 if marcas or melhor[0] else 0.90,
                        'regra' if marcas or melhor[0] else 'aproximado')
    # Prefira o cadastro básico da família, evitando filtros com aplicação específica.
    bases = {
        'oleo': ('filtro oleo', 'filtro oleo motor', 'filtro oleo lubrificante'),
        'ar': ('filtro ar', 'filtro ar motor'),
        'cabine': ('filtro ar condicionado', 'filtro cabine', 'filtro ar cabine', 'filtro polen'),
        'combustivel': ('filtro combustivel',),
    }
    preferidas = [normalizar(s) for s in bases[familia]]
    consulta = normalizar(descricao)
    opcoes = [i for i in ativos if i['normalized'] in preferidas]
    if not opcoes:
        return None
    opcoes.sort(key=lambda i: (i['normalized'] != consulta,
                               -len(set(i['tokens']) & set(consulta.split())),
                               preferidas.index(i['normalized']), int(i['code'])))
    return _publico(opcoes[0], 0.95, 'regra')


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).casefold()
    texto = re.sub(r'\bmano\s+de\s+obra\b', 'mao de obra', texto)
    texto = re.sub(r"\b(?:ar\s*/\s*c|a\s*/\s*c|arcondicionado)\b", " ar condicionado ", texto)
    if "alinhamento" in texto and "balanceamento" in texto:
        texto = re.sub(r"\bkit\b", " ", texto)
    if "alinhamento" in texto:
        texto = re.sub(r"\b3d\b", " ", texto)
        texto = re.sub(r"\bpaseio\b", "passeio", texto)
    if re.search(r"\bbalanceamento\b", texto) and re.search(r"\bpasseio\b", texto) and not re.search(r"\broda\b", texto):
        texto = re.sub(r"\bbalanceamento\b", "balanceamento roda coluna", texto, count=1)
    texto = re.sub(r"\bb[uú]jao\s+rosca\b", "bujao roscado", texto)
    tokens = re.findall(r"[a-z]+|\d+", texto)
    tokens = [t[:-1] if len(t) > 4 and t.endswith("s") else t for t in tokens]
    return " ".join(t for t in tokens if t not in _STOPWORDS)


@lru_cache(maxsize=1)
def carregar_catalogo():
    if not CATALOG_PATH.is_file():
        raise FileNotFoundError(f"Catálogo USES não encontrado: {CATALOG_PATH}")
    itens = []
    with CATALOG_PATH.open("r", encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        obrigatorias = {"Código", "Descrição", "Tipo", "Situação"}
        faltantes = obrigatorias - set(leitor.fieldnames or [])
        if faltantes:
            raise ValueError("Exportação USES sem colunas obrigatórias: " + ", ".join(sorted(faltantes)))
        for row in leitor:
            codigo = str(row.get("Código") or "").strip()
            descricao = str(row.get("Descrição") or "").strip()
            if not codigo or not descricao:
                continue
            normalizado = normalizar(descricao)
            itens.append({
                "code": codigo,
                "description": descricao,
                "type": str(row.get("Tipo") or "").strip(),
                "quantity": str(row.get("Quantidade") or "").strip(),
                "accounting_class": str(row.get("Classificação contábil") or "").strip(),
                "unit": str(row.get("Unidade") or "").strip(),
                "active": str(row.get("Situação") or "").strip().casefold() == "ativo",
                "normalized": normalizado,
                "tokens": frozenset(normalizado.split()),
            })
    if not any(item["active"] for item in itens):
        raise ValueError(f"O catálogo USES não contém itens ativos: {CATALOG_PATH}")
    return itens


def _publico(item, score, method):
    return {
        "code": item["code"],
        "description": item["description"],
        "type": item["type"],
        "accounting_class": item["accounting_class"],
        "score": round(score, 3),
        "method": method,
    }


@lru_cache(maxsize=2048)
def associar_item(descricao):
    """Retorna uma associação segura ou None quando o orçamento não dá contexto suficiente."""
    query = normalizar(descricao)
    if not query:
        return None
    itens = carregar_catalogo()
    familia = familia_especifica(descricao)
    if familia in ('oleo_motor', 'pneu'):
        return _associar_familia(descricao, familia, itens)
    exatos = [item for item in itens if item["normalized"] == query]
    if exatos:
        ativos = [item for item in exatos if item["active"]]
        if not ativos:
            return None
        item = sorted(ativos, key=lambda x: (x["type"] != "Serviço", int(x["code"])))[0]
        return _publico(item, 1.0, "exato")
    if familia:
        return _associar_familia(descricao, familia, itens)
    if (alinhamento := _associar_alinhamento(descricao, itens)):
        return alinhamento
    if (peca := _associar_peca_padrao(descricao, itens)):
        return peca
    if (carroceria := _associar_carroceria(descricao, itens)):
        return carroceria
    if (lampada := _associar_lampada(descricao, itens)):
        return lampada
    if (revisao := _associar_revisao(descricao, itens)):
        return revisao
    servico = bool(_SERVICO.search(_texto_base(descricao)))
    if servico and (achado := _associar_servico(descricao, itens)):
        return achado

    query_tokens = query.split()
    query_tokens = set(query_tokens)
    candidatos = []
    vistos = set()
    if len(query_tokens) >= 2:
        for item in itens:
            if not item["active"]:
                continue
            if servico and item['type'] != 'Serviço':
                continue
            if servico and not _servico_compativel(descricao, item['description']):
                continue
            if _conflito_posicao(_termos_servico(descricao), _termos_servico(item['description'])):
                continue
            if _especificacao_incompativel(descricao, item['description']):
                continue
            # O registro genérico não pode competir com um cadastro específico:
            # ele só entra como fallback depois da busca aproximada.
            if item["type"] == "Serviço" and item["normalized"] == "mao obra":
                continue
            chave = (item["normalized"], item["type"])
            if chave in vistos:
                continue
            vistos.add(chave)
            tokens = item["tokens"]
            if not tokens:
                continue
            cobertura = len(query_tokens & tokens) / len(query_tokens)
            jaccard = len(query_tokens & tokens) / len(query_tokens | tokens)
            texto = SequenceMatcher(None, query, item["normalized"]).ratio()
            score = 0.48 * texto + 0.37 * cobertura + 0.15 * jaccard
            if query_tokens <= tokens and len(query_tokens) >= 3:
                score = max(score, 0.88)
            candidatos.append((score, item))
    candidatos.sort(key=lambda x: (-x[0], int(x[1]["code"])))
    if candidatos:
        melhor_score, melhor = candidatos[0]
        segundo_score = candidatos[1][0] if len(candidatos) > 1 else 0.0
        if melhor_score >= 0.86 and melhor_score - segundo_score >= 0.06:
            return _publico(melhor, melhor_score, "aproximado")

    # Fallback restrito a itens explicitamente descritos como mão de obra.
    # A confiança menor sinaliza que a linha precisa ser conferida.
    if query.split()[:2] == ["mao", "obra"]:
        genericos = [
            item for item in itens
            if item["active"] and item["type"] == "Serviço" and item["normalized"] == "mao obra"
        ]
        if len(genericos) == 1:
            return _publico(genericos[0], 0.78, "mao_de_obra_generica")
    return None
