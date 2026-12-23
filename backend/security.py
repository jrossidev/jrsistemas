"""Autenticação, limite de tentativas e validação de entradas da API JR Sistemas.

- A senha pode vir no cabeçalho  X-API-Password  (codificada como URL, para aceitar acentos)
  ou no campo "senha" do JSON.
- Comparação em tempo constante e "fail closed": sem API_PASSWORD no .env, ninguém entra.
- Tentativas erradas são contadas por IP (o IP real vem do X-Forwarded-For do ngrok,
  aceito apenas quando a conexão chega do próprio computador).
"""
import hmac
import os
import re
import threading
import time
from datetime import datetime
from functools import wraps
from urllib.parse import unquote

from flask import jsonify, request

MAX_FALHAS = int(os.getenv('AUTH_MAX_FALHAS', '8'))
JANELA_SEG = int(os.getenv('AUTH_JANELA_SEG', '600'))   # 10 min
BLOQUEIO_SEG = int(os.getenv('AUTH_BLOQUEIO_SEG', '300'))  # 5 min

_lock = threading.Lock()
_falhas = {}      # ip -> [timestamps]
_bloqueados = {}  # ip -> instante em que o bloqueio termina


def ip_do_cliente():
    remoto = request.remote_addr or ''
    if remoto in ('127.0.0.1', '::1'):
        encaminhado = request.headers.get('X-Forwarded-For', '')
        if encaminhado:
            return encaminhado.split(',')[0].strip()
    return remoto


def _segundos_bloqueado(ip):
    with _lock:
        fim = _bloqueados.get(ip)
        if not fim:
            return 0
        restante = fim - time.time()
        if restante <= 0:
            _bloqueados.pop(ip, None)
            _falhas.pop(ip, None)
            return 0
        return int(restante) + 1


def _registrar_falha(ip):
    agora = time.time()
    with _lock:
        recentes = [t for t in _falhas.get(ip, []) if agora - t < JANELA_SEG]
        recentes.append(agora)
        _falhas[ip] = recentes
        if len(recentes) >= MAX_FALHAS:
            _bloqueados[ip] = agora + BLOQUEIO_SEG


def _limpar_falhas(ip):
    with _lock:
        _falhas.pop(ip, None)
        _bloqueados.pop(ip, None)


def senha_confere(recebida):
    esperada = os.getenv('API_PASSWORD') or ''
    if not esperada or not isinstance(recebida, str) or not recebida:
        return False
    return hmac.compare_digest(recebida.encode('utf-8'), esperada.encode('utf-8'))


def checar_acesso():
    """Retorna None se liberado, ou uma resposta (json, status) de erro."""
    ip = ip_do_cliente()

    restante = _segundos_bloqueado(ip)
    if restante:
        resp = jsonify({'status': 'erro',
                        'mensagem': f'⛔ Muitas tentativas incorretas. Tente de novo em {restante // 60 + 1} min.'})
        resp.headers['Retry-After'] = str(restante)
        return resp, 429

    senha = request.headers.get('X-API-Password')
    if senha is not None:
        senha = unquote(senha)
    else:
        corpo = request.get_json(silent=True)
        if isinstance(corpo, dict):
            senha = corpo.get('senha')

    if senha_confere(senha):
        _limpar_falhas(ip)
        return None

    # Sem senha nenhuma (ex.: tela recém-aberta) não conta como tentativa de adivinhar.
    if senha:
        _registrar_falha(ip)
    return jsonify({'status': 'erro', 'mensagem': '❌ Acesso Negado! Senha incorreta.'}), 401


def requer_senha(func):
    @wraps(func)
    def envelope(*args, **kwargs):
        negado = checar_acesso()
        if negado is not None:
            return negado
        return func(*args, **kwargs)
    return envelope


# ── Validação de entradas ─────────────────────────────────────────────────

_RE_PLACA = re.compile(r'^[A-Z0-9]{7}$')
_RE_RENAVAM = re.compile(r'^\d{9,11}$')


def normalizar_placa(texto):
    """'tay-7d45' -> 'TAY7D45'. Retorna None se não for uma placa válida (7 caracteres)."""
    placa = re.sub(r'[\s\-]', '', (texto or '')).upper()
    return placa if _RE_PLACA.match(placa) else None


def normalizar_renavam(texto):
    renavam = re.sub(r'\D', '', texto or '')
    return renavam if _RE_RENAVAM.match(renavam) else None


def validar_cnpj(texto):
    """Aceita com ou sem máscara; devolve o texto original limpo se tiver 14 dígitos."""
    texto = (texto or '').strip()
    if not re.fullmatch(r'[\d./\-]+', texto):
        return None
    return texto if len(re.sub(r'\D', '', texto)) == 14 else None


def validar_data_br(texto):
    try:
        datetime.strptime((texto or '').strip(), '%d/%m/%Y')
        return texto.strip()
    except ValueError:
        return None
