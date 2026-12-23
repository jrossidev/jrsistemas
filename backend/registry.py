"""Armazenamento leve de dados reutilizáveis e documentos do JR Sistemas.
Tudo fica no próprio computador do backend, sem serviço adicional.
"""
import os, sqlite3, json, base64, re, uuid
from contextlib import contextmanager
from datetime import datetime
from flask import Blueprint, request, jsonify, send_file
from security import requer_senha, checar_acesso

BASE = os.path.abspath(os.path.dirname(__file__))
DATA = os.getenv('JRS_DATA_DIR') or os.path.join(BASE, 'data')
FILES = os.getenv('JRS_STORAGE_DIR') or os.path.join(BASE, 'storage')
DOCS = os.path.join(FILES, 'documents')
DB = os.path.join(DATA, 'registry.db')
os.makedirs(DATA, exist_ok=True); os.makedirs(DOCS, exist_ok=True)
bp = Blueprint('registry', __name__)

@contextmanager
def conn():
    c=sqlite3.connect(DB, timeout=20); c.row_factory=sqlite3.Row; c.execute('PRAGMA journal_mode=WAL')
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback(); raise
    finally:
        c.close()

def init_registry():
    with conn() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, cpf TEXT UNIQUE, name TEXT NOT NULL, rg TEXT, cep TEXT, address TEXT, neighborhood TEXT, city TEXT, phone TEXT, email TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS vehicles(id INTEGER PRIMARY KEY, plate TEXT UNIQUE NOT NULL, model TEXT, year TEXT, chassis TEXT, renavam TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, person_name TEXT, cpf TEXT, plate TEXT, created_at TEXT NOT NULL, file_name TEXT, data_json TEXT NOT NULL DEFAULT '{}');
        CREATE INDEX IF NOT EXISTS idx_people_name ON people(name); CREATE INDEX IF NOT EXISTS idx_vehicles_plate ON vehicles(plate); CREATE INDEX IF NOT EXISTS idx_documents_date ON documents(created_at DESC);
        ''')

def clean(v, n=300): return str(v or '').strip()[:n]
def digits(v): return re.sub(r'\D','',str(v or ''))

@bp.route('/api/registry/lookup')
@requer_senha
def lookup():
    q=clean(request.args.get('q'),100); d=digits(q); plate=re.sub(r'[^A-Z0-9]','',q.upper())
    if len(d)<3 and len(plate)<3: return jsonify({'people':[],'vehicles':[]})
    with conn() as c:
        people=c.execute('SELECT * FROM people WHERE cpf LIKE ? OR name LIKE ? ORDER BY updated_at DESC LIMIT 8',(f'%{d or q}%',f'%{q}%')).fetchall()
        vehicles=c.execute('SELECT * FROM vehicles WHERE plate LIKE ? OR renavam LIKE ? ORDER BY updated_at DESC LIMIT 8',(f'%{plate}%',f'%{d}%')).fetchall()
    return jsonify({'people':[dict(x) for x in people], 'vehicles':[dict(x) for x in vehicles]})

@bp.route('/api/registry/contract', methods=['POST'])
def save_contract():  # pública (como a proposta): conta todo contrato gerado; a leitura dos dados segue protegida por senha
    data=request.get_json(silent=True) or {}; person=data.get('person') or {}; vehicle=data.get('vehicle') or {}
    cpf=digits(person.get('cpf')); plate=re.sub(r'[^A-Z0-9]','',clean(vehicle.get('plate'),12).upper())
    name=clean(person.get('name'),160)
    if not name or not plate: return jsonify({'mensagem':'Nome do condutor e placa são obrigatórios.'}),400
    now=datetime.now().isoformat(timespec='seconds'); file_name=''
    pdf=data.get('pdf','')
    if pdf:
        try:
            raw=base64.b64decode(pdf.split(',',1)[-1], validate=True)
            if len(raw)>12*1024*1024: return jsonify({'mensagem':'PDF excede 12 MB.'}),413
            file_name=f"contrato_{plate}_{uuid.uuid4().hex[:8]}.pdf"
            with open(os.path.join(DOCS,file_name),'wb') as f: f.write(raw)
        except Exception: return jsonify({'mensagem':'Arquivo PDF inválido.'}),400
    with conn() as c:
        if cpf:
            c.execute('''INSERT INTO people(cpf,name,rg,cep,address,neighborhood,city,phone,email,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(cpf) DO UPDATE SET name=excluded.name,rg=excluded.rg,cep=excluded.cep,address=excluded.address,neighborhood=excluded.neighborhood,city=excluded.city,phone=excluded.phone,email=excluded.email,updated_at=excluded.updated_at''',(cpf,name,clean(person.get('rg')),clean(person.get('cep')),clean(person.get('address')),clean(person.get('neighborhood')),clean(person.get('city')),clean(person.get('phone')),clean(person.get('email')),now,now))
        c.execute('''INSERT INTO vehicles(plate,model,year,chassis,renavam,created_at,updated_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(plate) DO UPDATE SET model=excluded.model,year=excluded.year,chassis=excluded.chassis,renavam=excluded.renavam,updated_at=excluded.updated_at''',(plate,clean(vehicle.get('model')),clean(vehicle.get('year')),clean(vehicle.get('chassis')),digits(vehicle.get('renavam')),now,now))
        cur=c.execute('INSERT INTO documents(kind,title,person_name,cpf,plate,created_at,file_name,data_json) VALUES(?,?,?,?,?,?,?,?)',('contrato_unicampo',f'Contrato Unicampo - {plate}',name,cpf,plate,now,file_name,json.dumps(data.get('summary') or {},ensure_ascii=False)))
        doc_id=cur.lastrowid
    return jsonify({'status':'sucesso','id':doc_id,'message':'Contrato e dados reutilizáveis salvos.'})

@bp.route('/api/registry/proposal', methods=['POST'])
def save_proposal():
    data=request.get_json(silent=True) or {}; snapshot=clean(data.get('snapshot'), 2_000_000)
    if not snapshot: return jsonify({'mensagem':'Não foi possível guardar o conteúdo da proposta.'}),400
    pdf=data.get('pdf',''); file_name=''
    if pdf:
        try:
            raw=base64.b64decode(pdf.split(',',1)[-1],validate=True)
            if len(raw)>12*1024*1024: return jsonify({'mensagem':'PDF excede 12 MB.'}),413
            file_name=f"proposta_{uuid.uuid4().hex[:12]}.pdf"
            with open(os.path.join(DOCS,file_name),'wb') as f: f.write(raw)
        except Exception: return jsonify({'mensagem':'Arquivo PDF inválido.'}),400
    now=datetime.now().isoformat(timespec='seconds')
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        numero=c.execute("SELECT COUNT(*)+1 AS n FROM documents WHERE kind='proposta'").fetchone()['n']
        title=f'Proposta Comercial #{int(numero):06d}'
        cur=c.execute('INSERT INTO documents(kind,title,person_name,cpf,plate,created_at,file_name,data_json) VALUES(?,?,?,?,?,?,?,?)',('proposta',title,clean(data.get('client'),160),'','',now,file_name,json.dumps({'snapshot':snapshot},ensure_ascii=False)))
        doc_id=cur.lastrowid
    return jsonify({'status':'sucesso','id':doc_id,'number':numero,'title':title})

@bp.route('/api/registry/documents/<int:doc_id>')
def get_document(doc_id):
    with conn() as c: row=c.execute('SELECT * FROM documents WHERE id=?',(doc_id,)).fetchone()
    if not row: return jsonify({'mensagem':'Documento não encontrado.'}),404
    if row['kind'] != 'proposta':
        negado = checar_acesso()
        if negado is not None: return negado
    out=dict(row)
    try: out['data']=json.loads(out.pop('data_json') or '{}')
    except Exception: out['data']={}
    return jsonify({'document':out})

@bp.route('/api/registry/documents')
def documents():
    q=clean(request.args.get('q'),100); kind=clean(request.args.get('kind'),40)
    # O histórico de propostas comerciais é público dentro da aplicação, sem a senha do Robô/CRLV.
    # Consultas de contratos e demais documentos continuam protegidas.
    if kind != 'proposta':
        negado = checar_acesso()
        if negado is not None: return negado
    sql='SELECT id,kind,title,person_name,cpf,plate,created_at,file_name FROM documents WHERE 1=1'; args=[]
    if kind: sql+=' AND kind=?'; args.append(kind)
    if q: sql+=' AND (title LIKE ? OR person_name LIKE ? OR cpf LIKE ? OR plate LIKE ?)'; args += [f'%{q}%']*4
    sql+=' ORDER BY created_at DESC LIMIT 100'
    with conn() as c: rows=c.execute(sql,args).fetchall()
    return jsonify({'documents':[dict(x) for x in rows]})

@bp.route('/api/registry/documents/<int:doc_id>/download')
def download_document(doc_id):
    with conn() as c: row=c.execute('SELECT file_name, kind FROM documents WHERE id=?',(doc_id,)).fetchone()
    if not row or not row['file_name']: return jsonify({'mensagem':'PDF não encontrado.'}),404
    if row['kind'] != 'proposta':
        negado = checar_acesso()
        if negado is not None: return negado
    path=os.path.join(DOCS,row['file_name'])
    if not os.path.isfile(path): return jsonify({'mensagem':'Arquivo não está disponível.'}),404
    return send_file(path,as_attachment=True,download_name=row['file_name'],mimetype='application/pdf')


def get_document_summary():
    """Retorna somente totais agregados para o resumo operacional (sem dados pessoais)."""
    month_start = datetime.now().strftime('%Y-%m-01')
    with conn() as c:
        rows = c.execute('''
            SELECT kind,
                   COUNT(*) AS total,
                   SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS month_total
            FROM documents
            GROUP BY kind
        ''', (month_start,)).fetchall()
    return {row['kind']: {'total': int(row['total'] or 0), 'month': int(row['month_total'] or 0)} for row in rows}


def get_pending_overview():
    """Pendências verificáveis nos dados locais, sem retornar dados pessoais."""
    with conn() as c:
        total = c.execute('SELECT COUNT(*) AS n FROM vehicles').fetchone()['n']
        missing = c.execute('''SELECT COUNT(*) AS n FROM vehicles
            WHERE TRIM(COALESCE(renavam, '')) = '' OR TRIM(COALESCE(chassis, '')) = ''
               OR TRIM(COALESCE(model, '')) = '' OR TRIM(COALESCE(year, '')) = '' ''').fetchone()['n']
        recent = c.execute('''SELECT plate, model, year, renavam, chassis, updated_at
            FROM vehicles ORDER BY updated_at DESC LIMIT 100''').fetchall()
        no_pdf = c.execute("SELECT COUNT(*) AS n FROM documents WHERE kind='contrato_unicampo' AND COALESCE(file_name,'')='' ").fetchone()['n']
        contratos = c.execute("SELECT COUNT(*) AS n FROM documents WHERE kind='contrato_unicampo'").fetchone()['n']
    fields = {'renavam': 'Renavam', 'chassis': 'Chassi', 'model': 'Modelo', 'year': 'Ano'}
    items = []
    for row in recent:
        absent = [label for key, label in fields.items() if not str(row[key] or '').strip()]
        if absent:
            items.append({'plate': row['plate'], 'model': row['model'] or '',
                          'missing': absent, 'updated_at': row['updated_at']})
    return {'vehicles': int(total), 'incomplete': int(missing), 'items': items,
            'contracts_without_pdf': int(no_pdf), 'contracts': int(contratos)}
