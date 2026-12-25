import json
import os
import re
import tempfile
from datetime import datetime, timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file, send_from_directory
from flask_cors import CORS

load_dotenv()

from security import (  # noqa: E402  (precisa vir depois do load_dotenv)
    normalizar_placa,
    normalizar_renavam,
    checar_acesso,
    requer_senha,
    validar_cnpj,
    validar_data_br,
)
from services.fornecedores import listar_fornecedores, procurar, rotulo  # noqa: E402
from services.crlv_pr import CNPJ_PADRAO, executar_crlv_invisivel  # noqa: E402
from services.lote import processar_lista_invisivel  # noqa: E402
from services.vex import executar_automacao_invisivel  # noqa: E402
from services.uses import executar_uses_cadastro  # noqa: E402
from services.uses_os import executar_uses_os  # noqa: E402
from services.uses_catalog import associar_item, carregar_catalogo, normalizar  # noqa: E402
from services.uses_config import MESES, dados_modelo  # noqa: E402
from registry import bp as registry_bp, init_registry, get_document_summary, get_pending_overview  # noqa: E402
from task_manager import (  # noqa: E402
    DATA_DIR,
    enqueue_task,
    get_task,
    list_tasks,
    public_task,
    start_workers,
    get_task_summary,
)

MAX_PLACAS_POR_LOTE = 300
MAX_VEICULOS_USES = 20
MAX_PDFS_USES = 12

app = Flask(__name__)
app.register_blueprint(registry_bp)
init_registry()
app.config['MAX_CONTENT_LENGTH'] = 18 * 1024 * 1024  # contratos PDF podem chegar a 12 MB

# CORS só para os sites autorizados. Quando o Flask serve o próprio painel (ngrok/LAN) a
# requisição é de mesma origem e não depende disto. Ajuste ALLOWED_ORIGINS no .env se mudar o domínio.
_ORIGENS_PADRAO = (
    'https://jrsistemas.netlify.app,'
    'http://localhost:5000,http://127.0.0.1:5000'
)
ALLOWED_ORIGINS = [o.strip() for o in os.getenv('ALLOWED_ORIGINS', _ORIGENS_PADRAO).split(',') if o.strip()]
CORS(app, origins=ALLOWED_ORIGINS, allow_headers=['Content-Type', 'X-API-Password', 'ngrok-skip-browser-warning'])

if not os.getenv('API_PASSWORD'):
    print('⚠️  API_PASSWORD não está definida no .env: TODAS as rotas protegidas vão negar acesso.')

# Inicia as filas e workers em background
start_workers()


@app.after_request
def cabecalhos_de_seguranca(resp):
    resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
    resp.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    if request.path.startswith(('/api/', '/config-', '/gerar-', '/iniciar-', '/processar-')):
        resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.before_request
def limitar_corpo_por_rota():
    if request.path in (
        '/api/uses/ler-pdfs',
        '/api/contrato/ler-documentos',
        '/api/maintenance/parse-quote',
    ):
        limite = 17 * 1024 * 1024  # PDFs de NF, CRLV, contrato e orçamento
    elif request.path in ('/api/registry/contract', '/api/registry/proposal'):
        limite = 17 * 1024 * 1024
    else:
        limite = 256 * 1024
    if request.content_length is not None and request.content_length > limite:
        return jsonify({'status':'erro','mensagem':'Arquivo ou requisição acima do limite permitido.'}), 413


def _erro(mensagem, codigo=400):
    return jsonify({'status': 'erro', 'mensagem': mensagem}), codigo


# ── Serve o frontend ──────────────────────────────────────────
@app.route('/')
def index():
    pasta_raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    return send_from_directory(pasta_raiz, 'index.html')


@app.route('/src/<path:filename>')
def static_src(filename):
    pasta_src = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src'))
    return send_from_directory(pasta_src, filename)
# ─────────────────────────────────────────────────────────────


@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'online',
        'mensagem': 'JR Sistemas API online com Task Queue ativo.'
    })


def _carregar_historico_base():
    """Totais de antes do sistema contar sozinho. Edite backend/data/historico_base.json."""
    try:
        with open(os.path.join(DATA_DIR, 'historico_base.json'), encoding='utf-8') as f:
            dados = json.load(f)
        return {k: max(0, int(dados.get(k, 0) or 0)) for k in ('propostas', 'contratos', 'crlv', 'robo')}
    except Exception:
        return {'propostas': 0, 'contratos': 0, 'crlv': 0, 'robo': 0}


@app.route('/api/summary', methods=['GET'])
def api_operational_summary():
    """Fornece apenas indicadores agregados; não retorna nomes, placas ou documentos."""
    docs = get_document_summary()
    tasks = get_task_summary()
    proposals = docs.get('proposta', {'total': 0, 'month': 0})
    contracts = docs.get('contrato_unicampo', {'total': 0, 'month': 0})
    crlv = tasks['by_type'].get('crlv_detran', {'total': 0, 'month': 0, 'completed': 0, 'failed': 0, 'running': 0, 'month_completed': 0})
    crlv['month'] = crlv.get('month_completed', 0)
    robot_types = ('vex_sync', 'lote_manual')
    robot = {'total': 0, 'month': 0, 'completed': 0, 'failed': 0, 'running': 0, 'month_completed': 0}
    for task_type in robot_types:
        item = tasks['by_type'].get(task_type, {})
        for key in robot:
            robot[key] += int(item.get(key, 0))
    base = _carregar_historico_base()
    proposals = dict(proposals); proposals['total'] = proposals.get('total', 0) + base['propostas']
    contracts = dict(contracts); contracts['total'] = contracts.get('total', 0) + base['contratos']
    crlv['completed'] = crlv.get('completed', 0) + base['crlv']
    robot['total'] += base['robo']
    return jsonify({
        'status': 'sucesso',
        'period': datetime.now().strftime('%m/%Y'),
        'proposals': proposals,
        'contracts': contracts,
        'crlv': crlv,
        'robot': robot,
        'recent': tasks['recent']
    })


@app.route('/api/automation/overview', methods=['GET'])
@requer_senha
def api_automation_overview():
    """Estado agregado do engine, construído a partir da fila persistida existente."""
    summary = get_task_summary()
    names = {
        'vex_sync': 'Sincronização VEX', 'lote_manual': 'Processamento de lotes',
        'crlv_detran': 'Emissão de CRLV-e', 'uses_cadastro': 'Cadastro no USES',
    }
    agents = []
    for kind, counts in summary['by_type'].items():
        agents.append({
            'id': kind, 'name': names.get(kind, kind.replace('_', ' ').title()),
            'status': 'working' if counts['running'] else 'ready',
            **counts,
        })
    tasks = list_tasks(limit=20)
    failures = [public_task(t) for t in tasks if t.get('status') == 'FAILED'][:8]
    totals = {'total': 0, 'completed': 0, 'failed': 0, 'running': 0}
    for agent in agents:
        for key in totals:
            totals[key] += int(agent.get(key, 0))
    return jsonify({'status': 'sucesso', 'agents': agents, 'totals': totals,
                    'recent': [public_task(t) for t in tasks[:10]], 'failures': failures,
                    'pending': get_pending_overview()})


# ── Rotas de Criação de Tarefas na Fila ───────────────────────

@app.route('/iniciar-robo', methods=['POST'])
@requer_senha
def iniciar_robo():
    dados = request.get_json(silent=True) or {}

    data_corte = validar_data_br(dados.get('data', ''))
    if not data_corte:
        return _erro('Data de corte inválida. Use o formato DD/MM/AAAA.')

    task_id = enqueue_task(
        task_type='vex_sync',
        target_func=executar_automacao_invisivel,
        args=(data_corte,),
        params={'data_corte': data_corte}
    )

    return jsonify({
        'status': 'sucesso',
        'task_id': task_id,
        'mensagem': 'Tarefa de sincronização VEX adicionada à fila.'
    })


@app.route('/processar-lista', methods=['POST'])
@requer_senha
def processar_lista():
    dados = request.get_json(silent=True) or {}

    acao = str(dados.get('acao', '')).strip().lower()
    if acao not in {'adicionar', 'remover'}:
        return _erro('Ação inválida. Use "adicionar" ou "remover".')

    linhas = [linha for linha in str(dados.get('placas', '')).split('\n') if linha.strip()]
    if not linhas:
        return _erro('Lista de placas vazia.')
    if len(linhas) > MAX_PLACAS_POR_LOTE:
        return _erro(f'Lote grande demais: máximo de {MAX_PLACAS_POR_LOTE} placas por vez.')

    lista_placas, invalidas = [], []
    for linha in linhas:
        placa = normalizar_placa(linha)
        if placa:
            if placa not in lista_placas:
                lista_placas.append(placa)
        else:
            invalidas.append(linha.strip()[:15])
    if invalidas:
        return _erro('Placa(s) inválida(s): ' + ', '.join(invalidas[:5]) + ('…' if len(invalidas) > 5 else ''))

    task_id = enqueue_task(
        task_type='lote_manual',
        target_func=processar_lista_invisivel,
        args=(acao, lista_placas),
        params={'acao': acao, 'total_placas': len(lista_placas), 'placas': lista_placas}
    )

    return jsonify({
        'status': 'sucesso',
        'task_id': task_id,
        'mensagem': f'Lote de {len(lista_placas)} placa(s) adicionado à fila.'
    })


# ── Cadastro de veículos no USES (sistema legado PHP) ─────────
_RE_CHASSI = re.compile(r'^[A-HJ-NPR-Z0-9]{17}$')
_RE_MOTOR = re.compile(r'^[A-Z0-9]{4,20}$')
_RE_ANO = re.compile(r'^(19|20)\d{2}$')
_RE_NF_NUM = re.compile(r'^\d{1,12}$')
_RE_VALOR = re.compile(r'^\d{1,3}(\.\d{3})*,\d{2}$')
_RE_COR = re.compile(r'^[A-ZÀ-Ú ]{3,30}$')


def _validar_veiculo_uses(bruto):
    """Valida/normaliza um veículo vindo do painel. Devolve (veiculo, erro)."""
    g = lambda k: str((bruto or {}).get(k) or '').strip()  # noqa: E731
    placa = normalizar_placa(g('placa'))
    renavam = normalizar_renavam(g('renavam'))
    chassi = re.sub(r'\s', '', g('chassi')).upper()
    motor = re.sub(r'\s', '', g('motor')).upper()
    cor = g('cor').upper()
    mes = g('mes_fab')
    nf_data = validar_data_br(g('nf_data'))
    nf_numero = re.sub(r'\D', '', g('nf_numero'))
    nf_valor = g('nf_valor')
    modelo_nf = g('modelo_nf')[:80]
    numero_frota = re.sub(r'\s+', '', g('numero_frota'))
    rotulo = placa or g('placa')[:10] or '?'

    checks = (
        (placa, 'placa inválida'), (renavam, 'Renavam inválido'),
        (_RE_CHASSI.match(chassi), 'chassi deve ter 17 caracteres'),
        (_RE_MOTOR.match(motor), 'motor inválido'),
        (_RE_COR.match(cor), 'cor inválida'),
        (_RE_ANO.match(g('ano_fab')), 'ano de fabricação inválido'),
        (_RE_ANO.match(g('ano_mod')), 'ano do modelo inválido'),
        (not mes or mes in MESES, 'mês de fabricação inválido'),
        (nf_data, 'data da NF inválida (DD/MM/AAAA)'),
        (_RE_NF_NUM.match(nf_numero), 'número da NF inválido'),
        (_RE_VALOR.match(nf_valor), 'valor da NF inválido (ex.: 79.826,11)'),
        (not numero_frota or re.fullmatch(r'[A-Z0-9-]{1,20}', numero_frota, re.I),
         'número da frota inválido (use até 20 letras ou números)'),
    )
    for ok, msg in checks:
        if not ok:
            return None, f'{rotulo}: {msg}'
    try:
        dados_modelo(modelo_nf)
    except ValueError as e:
        return None, f'{rotulo}: {e}'
    return {
        'placa': placa, 'renavam': renavam, 'chassi': chassi, 'motor': motor, 'cor': cor,
        'ano_fab': g('ano_fab'), 'ano_mod': g('ano_mod'), 'mes_fab': mes, 'modelo_nf': modelo_nf,
        'nf_numero': nf_numero, 'nf_data': nf_data, 'nf_valor': nf_valor,
        'numero_frota': numero_frota,
    }, None


@app.route('/api/uses/ler-pdfs', methods=['POST'])
@requer_senha
def uses_ler_pdfs():
    """Recebe NF (DANFE) e CRLV-e em PDF, extrai os dados e devolve para CONFERÊNCIA.
    Não cadastra nada: quem manda cadastrar é o painel, depois de o usuário revisar."""
    arquivos = request.files.getlist('arquivos')
    if not arquivos:
        return _erro('Envie os PDFs da nota fiscal e do CRLV.')
    if len(arquivos) > MAX_PDFS_USES:
        return _erro(f'Máximo de {MAX_PDFS_USES} PDFs por vez.')
    if any(not str(arq.filename or '').strip() for arq in arquivos):
        return _erro('Um dos arquivos enviados está sem nome. Selecione novamente os PDFs.')
    extensoes = [os.path.splitext(str(arq.filename or ''))[1].lower() for arq in arquivos]
    invalidos = [nome for nome, ext in zip((a.filename for a in arquivos), extensoes) if ext != '.pdf']
    if invalidos:
        return _erro('Envie somente arquivos com extensão PDF.')

    try:
        from services.uses_pdf import carregar_pasta
    except ImportError:
        return _erro('pdfplumber não está instalado no servidor. Rode: pip install -r requirements.txt', 500)

    with tempfile.TemporaryDirectory(prefix='uses_pdf_') as pasta:
        for i, arq in enumerate(arquivos, 1):
            cabeca = arq.stream.read(5)
            arq.stream.seek(0)
            if cabeca != b'%PDF-':
                return _erro(f'"{(arq.filename or "arquivo")[:40]}" não é um PDF.')
            arq.save(os.path.join(pasta, f'arquivo_{i:02d}.pdf'))  # nome gerado por nós, nunca o do usuário
        try:
            veiculos, avisos = carregar_pasta(pasta)
        except Exception as e:  # noqa: BLE001 - PDF escaneado, corrompido etc.
            return _erro(f'Não consegui ler os PDFs: {e}')

    saida = []
    for v in veiculos:
        item = {k: v.get(k) for k in ('numero_frota', 'placa', 'renavam', 'chassi', 'motor', 'cor', 'ano_fab', 'ano_mod',
                                      'mes_fab', 'modelo_nf', 'nf_numero', 'nf_data', 'nf_valor')}
        item['avisos'] = list(v.get('_avisos', []))
        try:
            dados_modelo(item['modelo_nf'])
        except ValueError as e:
            item['avisos'].append(str(e))
        saida.append(item)
    return jsonify({'status': 'sucesso', 'veiculos': saida, 'avisos': avisos, 'meses': MESES})


@app.route('/api/maintenance/parse-quote', methods=['POST'])
def parse_maintenance_quote():
    from services.orcamento_api import ler_requisicao
    return ler_requisicao()


@app.route('/api/maintenance/create-os', methods=['POST'])
def create_maintenance_os():
    data = request.get_json(silent=True) or {}
    # Autorizar libera o serviço na oficina: só com a senha do painel.
    if data.get('finalize') is True and (negado := checar_acesso()) is not None:
        return negado
    plate = normalizar_placa(str(data.get('plate') or ''))
    items = data.get('items')
    supplier = str(data.get('supplier') or '').strip()[:160]
    supplier_code = None
    candidatos = procurar(supplier)
    if len(candidatos) > 1:
        return _erro('Vários fornecedores possíveis, informe um: '
                     + '; '.join(rotulo(x) for x in candidatos[:5]))
    if candidatos:
        supplier, supplier_code = candidatos[0]['nome'], candidatos[0]['codigo']
    classification = str(data.get('classification') or '').strip()
    classes = {
        '31301001 - Manutenção/Revisao -> Benali Rent': '31301001 - Manutenção/Revisao -> Benali Rent',
        '31301011 - Sinistro/Avarias -> Benali Rent': '31301011 - Sinistro/Avarias -> Benali Rent',
    }
    if not plate or not supplier or classification not in classes:
        return _erro('Informe uma placa válida, fornecedor e uma das classificações contábeis permitidas.')
    if not isinstance(items, list) or not items or len(items) > 60:
        return _erro('Inclua de 1 a 60 itens na O.S.')
    clean_items = []
    total = 0.0
    for item in items:
        name = str((item or {}).get('name') or '').strip()[:180]
        qty = str((item or {}).get('qty') or '').strip()
        price = str((item or {}).get('price') or '').strip()
        try:
            q = float(qty.replace(',', '.'))
            value = float(price.replace('.', '').replace(',', '.'))
        except ValueError:
            return _erro(f'Quantidade ou valor inválido no item: {name or "sem descrição"}.')
        if not name or q <= 0 or value < 0 or q > 10000 or value > 10000000:
            return _erro(f'Confira descrição, quantidade e valor do item: {name or "sem descrição"}.')
        clean_items.append({'name': name, 'qty': qty, 'price': price})
        total += q * value
    due = str(data.get('due') or '').strip()[:10]
    if not due:
        due = (datetime.now() + timedelta(days=30)).strftime('%d/%m/%Y')
    data = {'plate': plate, 'supplier': supplier, 'supplier_match': supplier, 'supplier_code': supplier_code,
            'classification': classification, 'classification_match': classes[classification],
            'km': re.sub(r'\D', '', str(data.get('km') or ''))[:8],
            'due': due, 'finalize': data.get('finalize') is True,
            'notes': str(data.get('notes') or '')[:500], 'items': clean_items, 'total': round(total, 2)}
    task_id = enqueue_task('uses_os', executar_uses_os, args=(data,),
                           params={'plate': plate, 'items': len(clean_items), 'total': data['total']})
    return jsonify({'status': 'sucesso', 'task_id': task_id, 'total': data['total']})


@app.route('/api/maintenance/create-os/<task_id>', methods=['GET'])
def get_maintenance_os_task(task_id):
    task = get_task(task_id)
    if not task or task.get('type') != 'uses_os':
        return _erro('Tarefa de O.S. não encontrada.', 404)
    return jsonify({'status': 'sucesso', 'task': public_task(task)})


@app.route('/api/maintenance/fornecedores', methods=['GET'])
def search_maintenance_suppliers():
    q = (request.args.get('q') or '').strip()[:120]
    try:
        items = listar_fornecedores(q, limite=25)
    except Exception:
        items = []
    return jsonify({'status': 'sucesso', 'items': items})


@app.route('/api/maintenance/catalogo', methods=['GET'])
def search_maintenance_catalog():
    q = (request.args.get('q') or '').strip()[:120]
    try:
        ativos = [i for i in carregar_catalogo() if i.get('active')]
        if not q:
            achados = ativos[:30]
        else:
            qn = normalizar(q)
            tokens = qn.split()
            achados = [
                i for i in ativos
                if (q.isdigit() and str(i.get('code', '')).startswith(q))
                or (tokens and all(t in i.get('normalized', '') for t in tokens))
            ][:30]
        items = [
            {'code': i['code'], 'description': i['description'], 'type': i['type']}
            for i in achados
        ]
    except Exception:
        items = []
    return jsonify({'status': 'sucesso', 'items': items})


@app.route('/api/uses/cadastrar', methods=['POST'])
@requer_senha
def uses_cadastrar():
    dados = request.get_json(silent=True) or {}
    brutos = dados.get('veiculos')
    if not isinstance(brutos, list) or not brutos:
        return _erro('Nenhum veículo para cadastrar.')
    if len(brutos) > MAX_VEICULOS_USES:
        return _erro(f'Máximo de {MAX_VEICULOS_USES} veículos por vez.')
    teste = bool(dados.get('teste'))

    veiculos, vistos = [], set()
    for bruto in brutos:
        veiculo, erro = _validar_veiculo_uses(bruto)
        if erro:
            return _erro(erro)
        if veiculo['placa'] in vistos:
            return _erro(f"Placa repetida na lista: {veiculo['placa']}")
        vistos.add(veiculo['placa'])
        veiculos.append(veiculo)
    if teste:
        veiculos = veiculos[:1]  # o teste sem salvar usa só o 1º veículo

    task_id = enqueue_task(
        task_type='uses_cadastro',
        target_func=executar_uses_cadastro,
        args=(veiculos, teste),
        params={'placas': [v['placa'] for v in veiculos], 'total_placas': len(veiculos), 'teste': teste},
    )
    quando = 'Teste (sem salvar)' if teste else 'Cadastro'
    return jsonify({
        'status': 'sucesso',
        'task_id': task_id,
        'mensagem': f'{quando} de {len(veiculos)} veículo(s) no USES adicionado à fila.',
    })


def _titulo(txt):
    return " ".join(w.capitalize() if len(w) > 2 else w.lower() for w in (txt or "").split())


@app.route('/api/contrato/ler-documentos', methods=['POST'])
@requer_senha
def contrato_ler_documentos():
    """Contrato Unicampo: recebe a Autorização de Locação (PDF) + CRLV-e (PDF, opcional) e devolve os campos do
    formulário já preenchidos. Não gera nada: o operador confere na tela e só então baixa o contrato."""
    from datetime import datetime as _dt
    aut = request.files.get('autorizacao')
    crlv = request.files.get('crlv')
    if not aut:
        return _erro('Envie o PDF da Autorização de Locação da Unicampo.')
    try:
        from services.unicampo_pdf import extrair_autorizacao
    except ImportError:
        return _erro('pypdf não está instalado no servidor. Rode: pip install -r requirements.txt', 500)

    with tempfile.TemporaryDirectory(prefix='unicampo_') as pasta:
        caminhos = {}
        for nome, arq in (('autorizacao', aut), ('crlv', crlv)):
            if not arq:
                continue
            cabeca = arq.stream.read(5)
            arq.stream.seek(0)
            if cabeca != b'%PDF-':
                return _erro(f'O arquivo de {nome} não é um PDF.')
            caminhos[nome] = os.path.join(pasta, f'{nome}.pdf')  # nome gerado por nós, nunca o do usuário
            arq.save(caminhos[nome])
        try:
            a = extrair_autorizacao(caminhos['autorizacao'])
        except ValueError as e:
            return _erro(str(e))
        except Exception as e:  # noqa: BLE001
            return _erro(f'Não consegui ler a autorização: {e}')
        v = {}
        avisos = list(a.pop('avisos', []))
        if 'crlv' in caminhos:
            try:
                from services.uses_pdf import ler_texto, extrair_crlv
                v = extrair_crlv(ler_texto(caminhos['crlv']))
            except Exception as e:  # noqa: BLE001
                avisos.append(f'Não consegui ler o CRLV: {e}')

    if 'crlv' in caminhos and v:
        faltam = [k for k in ('placa', 'chassi', 'renavam', 'cor') if not v.get(k)]
        if faltam:
            avisos.append('CRLV: não achei ' + ', '.join(faltam) + '. Preencha à mão.')
        if v.get('modelo_nf') and a.get('modelo') and a['modelo'].upper() not in v['modelo_nf'].upper():
            avisos.append(f"Modelo do CRLV ({v['modelo_nf']}) não bate com a autorização ({a['modelo']}). Confira o carro.")
    elif 'crlv' not in caminhos:
        avisos.append('Sem CRLV: placa, chassi, Renavam e ano ficaram em branco.')

    try:  # CNH vencida na data do início?
        if a.get('cnh_validade') and a.get('inicio') and \
                _dt.strptime(a['cnh_validade'], '%d/%m/%Y') < _dt.strptime(a['inicio'], '%d/%m/%Y'):
            avisos.append(f"CNH vencida ({a['cnh_validade']}) antes do início da locação.")
    except ValueError:
        pass

    # Strada e Saveiro têm descrição fixa; o CRLV manda, a autorização é o reserva.
    origem = (v.get('modelo_nf') or a.get('modelo') or '').upper()
    if 'SAVEIRO' in origem:
        modelo = 'Saveiro Robust 1.6 Total Flex 16V'
    elif 'STRADA' in origem:
        modelo = 'Strada Endurance 1.3 Flex 8V CS'
    else:
        modelo = ' '.join(x for x in (_titulo(a.get('versao') or a.get('modelo')), a.get('motorizacao')) if x)
    if v.get('cor'):
        modelo += f" - {_titulo(v['cor'])}"
    endereco = ', '.join(x for x in (a.get('logradouro'), a.get('numero')) if x)
    ano = f"{v['ano_fab']}/{v['ano_mod']}" if v.get('ano_fab') and v.get('ano_mod') else ''

    campos = {
        'nome_condutor': a.get('nome'), 'cpf_condutor': a.get('cpf'), 'rg_condutor': a.get('rg'),
        'cep_condutor': a.get('cep'), 'endereco_condutor': endereco, 'bairro_condutor': a.get('bairro'),
        'cidade_condutor': a.get('cidade'), 'telefone_condutor': a.get('telefone'), 'email_condutor': a.get('email'),
        'modelo_veiculo': modelo, 'ano_veiculo': ano, 'placa_veiculo': v.get('placa') or a.get('placa_autorizacao'),
        'chassi_veiculo': v.get('chassi'), 'renavam_veiculo': v.get('renavam'),
        'inicio_contrato': a.get('inicio'), 'fim_contrato': a.get('fim'), 'valor_mensal': a.get('valor_mensal'),
    }
    return jsonify({'status': 'sucesso', 'campos': {k: (x or '') for k, x in campos.items()},
                    'avisos': avisos, 'referencia': {'cooperado': a.get('cooperado_codigo'), 'cnh': a.get('cnh_numero'),
                                                    'cnh_validade': a.get('cnh_validade'), 'cidade_entrega': a.get('cidade_entrega')}})


@app.route('/config-crlv', methods=['GET'])
@requer_senha
def config_crlv():
    return jsonify({'cnpj_padrao': CNPJ_PADRAO})


@app.route('/gerar-crlv', methods=['POST'])
@requer_senha
def gerar_crlv():
    dados = request.get_json(silent=True) or {}

    renavam = normalizar_renavam(str(dados.get('renavam') or ''))
    placa = normalizar_placa(str(dados.get('placa') or ''))
    if not renavam or not placa:
        return _erro('Informe um Renavam (9 a 11 dígitos) e uma Placa (7 caracteres) válidos.')

    cnpj_digitado = str(dados.get('cnpj') or '').strip()
    cnpj = validar_cnpj(cnpj_digitado) if cnpj_digitado else CNPJ_PADRAO
    if not cnpj:
        return _erro('CNPJ inválido (precisa ter 14 dígitos) ou não configurado no servidor.')

    task_id = enqueue_task(
        task_type='crlv_detran',
        target_func=executar_crlv_invisivel,
        args=(renavam, placa, cnpj),
        params={'renavam': renavam, 'placa': placa, 'cnpj': cnpj}
    )

    return jsonify({
        'status': 'sucesso',
        'task_id': task_id,
        'mensagem': f'Emissão do CRLV-e da placa {placa} adicionada à fila.'
    })


# ── REST API: Gerenciamento e Consulta de Tarefas ─────────────

@app.route('/api/tasks', methods=['GET'])
@requer_senha
def api_list_tasks():
    task_type = request.args.get('type')
    try:
        limit = max(1, min(int(request.args.get('limit', 20)), 100))
    except (TypeError, ValueError):
        limit = 20
    status_filter = (request.args.get('status') or '').upper()
    tasks = [public_task(t) for t in list_tasks(task_type=task_type, limit=limit)]
    if status_filter:
        tasks = [t for t in tasks if str(t.get('status', '')).upper() == status_filter]
    return jsonify({'status': 'sucesso', 'tasks': tasks})


@app.route('/api/tasks/<task_id>', methods=['GET'])
@requer_senha
def api_get_task(task_id):
    task = get_task(task_id)
    if not task:
        return _erro('Tarefa não encontrada.', 404)
    return jsonify({'status': 'sucesso', 'task': public_task(task)})


@app.route('/api/tasks/<task_id>/download', methods=['GET'])
@requer_senha
def api_download_task_artifact(task_id):
    task = get_task(task_id)
    if not task:
        return _erro('Tarefa não encontrada.', 404)

    caminho = task.get('artifact_path')
    if not caminho or not os.path.isfile(caminho):
        return _erro('Nenhum arquivo disponível para download nesta tarefa.', 404)

    placa = normalizar_placa(str(task.get('params', {}).get('placa', ''))) or 'CRLV'
    return send_file(caminho, mimetype='application/pdf', as_attachment=True, download_name=f'CRLV-e_{placa}.pdf')


if __name__ == '__main__':
    host = os.getenv('JRS_HOST', '0.0.0.0')
    porta = int(os.getenv('JRS_PORT', '5000'))
    threads = int(os.getenv('JRS_THREADS', '8'))

    try:
        from waitress import serve
    except ImportError:
        print('⚠️  waitress não está instalado: usando o servidor de testes do Flask.')
        print('    Instale com:  pip install -r requirements.txt')
        print(f'🚀 Servidor JR Sistemas ON em {host}:{porta}...')
        app.run(host=host, port=porta)
    else:
        print(f'🚀 Servidor JR Sistemas ON (waitress) em {host}:{porta}...')
        # O ngrok roda neste mesmo computador e manda o IP real no X-Forwarded-For. O waitress só
        # aceita esse cabeçalho vindo de 127.0.0.1 (o ngrok); de qualquer outro lugar ele é
        # descartado, então ninguém na rede consegue forjar o IP para driblar o limite de tentativas.
        serve(
            app, host=host, port=porta, threads=threads,
            trusted_proxy='127.0.0.1',
            trusted_proxy_headers={'x-forwarded-for', 'x-forwarded-proto', 'x-forwarded-host'},
            clear_untrusted_proxy_headers=True,
        )
