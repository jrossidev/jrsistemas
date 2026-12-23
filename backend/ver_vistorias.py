"""
Lista as vistorias NAO EXPORTADAS do VEX, SO LEITURA.
Não marca nada como exportada e não mexe no TotalTrac.

Uso (dentro da pasta backend):
    venv\\Scripts\\python.exe ver_vistorias.py 19/11/2026

O argumento é a data de corte (dd/mm/aaaa). Sem argumento, mostra tudo.
"""
import os
import sys
from datetime import datetime

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = 'https://gateway.vexsoft.com.br/api/v3'
DETALHE = 'https://gateway.vexsoft.com.br/api/vistoria/v3/vistoria'

uuid = os.getenv('VEX_UUID')
key = os.getenv('VEX_API_KEY')
if not uuid or not key:
    sys.exit('Faltou VEX_UUID ou VEX_API_KEY no .env')

headers = {'X-API-Key': key, 'Content-Type': 'application/json'}


def parse(d):
    d = str(d or '')[:10]
    return datetime.strptime(d, '%Y-%m-%d' if '-' in d else '%d/%m/%Y').date()


corte = datetime.strptime(sys.argv[1], '%d/%m/%Y').date() if len(sys.argv) > 1 else None

r = requests.get(f'{BASE}/empresa/{uuid}/vistorias/naoexportadas', headers=headers, timeout=30)
r.raise_for_status()
fila = r.json().get('data', [])
print(f'{len(fila)} vistoria(s) não exportada(s) no VEX\n')

print(f'{"PLACA":<10}{"TIPO":<10}{"DATA":<12}{"UNICAMPO":<10}{"O ROBÔ FARIA":<16}CLIENTE')
for item in fila:
    v = requests.get(f'{DETALHE}/{uuid}/{item.get("id")}', headers=headers, timeout=30)
    v.raise_for_status()
    v = v.json()
    v = v[0] if isinstance(v, list) else v

    placa = v.get('placa')
    tipo = 'ADICIONAR' if int(v.get('tipo_vistoria', 0)) == 1 else 'REMOVER'
    cliente = str(v.get('cliente', ''))
    data = parse(v.get('data', v.get('data_inclusao', '')))
    unicampo = 'UNICAMPO' in cliente.upper()

    if corte and data < corte:
        acao = 'IGNORA (antiga)'
    elif unicampo:
        acao = tipo
    else:
        acao = 'IGNORA (outro)'

    print(f'{placa:<10}{tipo:<10}{data.strftime("%d/%m/%Y"):<12}{"sim" if unicampo else "não":<10}{acao:<16}{cliente}')
