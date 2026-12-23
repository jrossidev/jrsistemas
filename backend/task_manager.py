import json
import os
import queue
import shutil
import sqlite3
import subprocess
import threading
import time
import sys
import uuid
from datetime import datetime, timedelta

# Garante suporte a UTF-8 no console Windows sem erros de codec
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# Diretórios base
BACKEND_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.getenv('JRS_DATA_DIR') or os.path.join(BACKEND_DIR, 'data')
STORAGE_DIR = os.getenv('JRS_STORAGE_DIR') or os.path.join(BACKEND_DIR, 'storage')
DEBUG_DIR = os.path.join(STORAGE_DIR, 'debug')
DEBUG_RETENCAO_DIAS = 14
# Histórico (placa/Renavam/CNPJ) e PDFs de CRLV são apagados depois deste prazo. 0 = nunca apagar.
RETENCAO_DIAS = int(os.getenv('JRS_RETENCAO_DIAS', '60'))
LIMPEZA_INTERVALO_SEG = 6 * 3600

# Tempo máximo SEM NENHUM PROGRESSO antes de cancelar uma tarefa (o relógio zera a cada
# update_task_progress). Um lote grande pode demorar horas, desde que continue andando.
IDLE_PADRAO_SEG = {
    'crlv_detran': int(os.getenv('JRS_IDLE_CRLV_SEG', '300')),
    'vex_sync': int(os.getenv('JRS_IDLE_TOTALTRAC_SEG', '900')),
    'lote_manual': int(os.getenv('JRS_IDLE_TOTALTRAC_SEG', '900')),
    'uses_cadastro': int(os.getenv('JRS_IDLE_USES_SEG', '300')),
}
IDLE_FALLBACK_SEG = int(os.getenv('JRS_IDLE_TOTALTRAC_SEG', '900'))
VIGIA_INTERVALO_SEG = 1.0
DOWNLOADS_DIR = os.path.join(STORAGE_DIR, 'downloads')
DB_PATH = os.path.join(DATA_DIR, 'tasks.db')

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(DOWNLOADS_DIR, exist_ok=True)

# Lock para sincronização de gravação no SQLite
_db_lock = threading.Lock()

# Filas de tarefas categorizadas para controle rigoroso de concorrência
# Cada fila possui um worker dedicado (1 tarefa por vez por serviço externo)
queue_totaltrac = queue.Queue()
queue_detran = queue.Queue()
queue_uses = queue.Queue()

# Controle de tarefas em execução (vigia de inatividade)
_ctx = threading.local()      # task_id da tarefa que está rodando NESTA thread
_ctl_lock = threading.Lock()
_ultima_atividade = {}        # task_id -> time.time() do último progresso
_drivers = {}                 # task_id -> [webdrivers abertos pela tarefa]


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db():
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                status TEXT NOT NULL,
                params_json TEXT,
                progress_pct INTEGER DEFAULT 0,
                progress_msg TEXT DEFAULT '',
                result_json TEXT,
                artifact_path TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                logs TEXT DEFAULT ''
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_type ON tasks(type, created_at DESC);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);")

        # A fila vive na memória: se o servidor caiu/reiniciou, o que estava PENDING/RUNNING
        # nunca vai terminar. Marca como falha para o painel não ficar esperando para sempre.
        agora = datetime.now()
        cursor.execute("""
            UPDATE tasks
            SET status = 'FAILED',
                completed_at = ?,
                progress_msg = 'Interrompida: o servidor foi reiniciado. Envie novamente.',
                logs = CASE WHEN logs = '' THEN ? ELSE logs || CHAR(10) || ? END
            WHERE status IN ('PENDING', 'RUNNING')
        """, (agora.isoformat(),
               f"[{agora.strftime('%H:%M:%S')}] ❌ Interrompida por reinício do servidor",
               f"[{agora.strftime('%H:%M:%S')}] ❌ Interrompida por reinício do servidor"))
        conn.commit()
        conn.close()
    limpar_debug_antigo()
    limpar_antigos()


def row_to_dict(row):
    if not row:
        return None
    d = dict(row)
    if d.get('params_json'):
        try:
            d['params'] = json.loads(d['params_json'])
        except Exception:
            d['params'] = {}
    else:
        d['params'] = {}

    if d.get('result_json'):
        try:
            d['result'] = json.loads(d['result_json'])
        except Exception:
            d['result'] = {}
    else:
        d['result'] = {}

    # Lista de logs linha por linha para fácil consumo no frontend
    raw_logs = d.get('logs') or ''
    d['logs_list'] = [line for line in raw_logs.split('\n') if line]
    return d


def limpar_debug_antigo():
    """Apaga pastas de debug (screenshots/HTML de falhas) com mais de DEBUG_RETENCAO_DIAS dias."""
    if not os.path.isdir(DEBUG_DIR):
        return
    limite = time.time() - DEBUG_RETENCAO_DIAS * 86400
    for nome in os.listdir(DEBUG_DIR):
        caminho = os.path.join(DEBUG_DIR, nome)
        try:
            if os.path.isdir(caminho) and os.path.getmtime(caminho) < limite:
                shutil.rmtree(caminho, ignore_errors=True)
        except OSError:
            pass


def preservar_debug(task_id, pasta_origem):
    """Copia a pasta 'debug' de uma execução que falhou para storage/debug/<task_id>."""
    origem = os.path.join(pasta_origem, 'debug')
    if not os.path.isdir(origem):
        return None
    destino = os.path.join(DEBUG_DIR, str(task_id))
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        shutil.copytree(origem, destino, dirs_exist_ok=True)
        return destino
    except OSError:
        return None


def public_task(task):
    """Versão da tarefa segura para a API: sem caminhos do disco, só um indicador de PDF pronto."""
    if not task:
        return task
    publica = dict(task)
    caminho = publica.pop('artifact_path', None)
    publica['has_artifact'] = bool(caminho and os.path.isfile(caminho))
    publica.pop('params_json', None)
    publica.pop('result_json', None)
    resultado = dict(publica.get('result') or {})
    resultado.pop('arquivo', None)
    publica['result'] = resultado
    return publica


def create_task(task_type, params=None):
    task_id = f"{task_type[:4]}_{uuid.uuid4().hex[:10]}"
    now = datetime.now().isoformat()
    params_str = json.dumps(params or {})

    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO tasks (id, type, status, params_json, progress_pct, progress_msg, created_at, logs)
            VALUES (?, ?, 'PENDING', ?, 0, 'Aguardando na fila de execução...', ?, '')
        """, (task_id, task_type, params_str, now))
        conn.commit()
        conn.close()

    return task_id


def get_task(task_id):
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        row = cursor.fetchone()
        conn.close()
    return row_to_dict(row)


def get_latest_task(task_type=None):
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        if task_type:
            cursor.execute("SELECT * FROM tasks WHERE type = ? ORDER BY created_at DESC LIMIT 1", (task_type,))
        else:
            cursor.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 1")
        row = cursor.fetchone()
        conn.close()
    return row_to_dict(row)


def list_tasks(task_type=None, limit=20):
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        if task_type:
            cursor.execute("SELECT * FROM tasks WHERE type = ? ORDER BY created_at DESC LIMIT ?", (task_type, limit))
        else:
            cursor.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        conn.close()
    return [row_to_dict(r) for r in rows]


def update_task_progress(task_id, pct, msg, log_line=None):
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        if log_line:
            timestamp = datetime.now().strftime('%H:%M:%S')
            formatted_line = f"[{timestamp}] {log_line}"
            cursor.execute("""
                UPDATE tasks
                SET progress_pct = ?,
                    progress_msg = ?,
                    logs = CASE WHEN logs = '' THEN ? ELSE logs || CHAR(10) || ? END
                WHERE id = ? AND status IN ('PENDING', 'RUNNING')
            """, (pct, msg, formatted_line, formatted_line, task_id))
        else:
            cursor.execute("""
                UPDATE tasks
                SET progress_pct = ?,
                    progress_msg = ?
                WHERE id = ? AND status IN ('PENDING', 'RUNNING')
            """, (pct, msg, task_id))
        conn.commit()
        conn.close()
    _marcar_atividade(task_id)


def set_task_running(task_id, msg='Iniciando automação...'):
    now = datetime.now().isoformat()
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        timestamp = datetime.now().strftime('%H:%M:%S')
        formatted_line = f"[{timestamp}] Tarefa iniciada."
        cursor.execute("""
            UPDATE tasks
            SET status = 'RUNNING',
                started_at = ?,
                progress_pct = 5,
                progress_msg = ?,
                logs = CASE WHEN logs = '' THEN ? ELSE logs || CHAR(10) || ? END
            WHERE id = ?
        """, (now, msg, formatted_line, formatted_line, task_id))
        conn.commit()
        conn.close()
    _marcar_atividade(task_id)


def set_task_completed(task_id, msg='Concluído com sucesso!', result=None, artifact_path=None):
    now = datetime.now().isoformat()
    result_str = json.dumps(result or {})
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        timestamp = datetime.now().strftime('%H:%M:%S')
        formatted_line = f"[{timestamp}] ✅ {msg}"
        cursor.execute("""
            UPDATE tasks
            SET status = 'COMPLETED',
                completed_at = ?,
                progress_pct = 100,
                progress_msg = ?,
                result_json = ?,
                artifact_path = ?,
                logs = logs || CHAR(10) || ?
            WHERE id = ? AND status IN ('PENDING', 'RUNNING')
        """, (now, msg, result_str, artifact_path, formatted_line, task_id))
        conn.commit()
        conn.close()


def set_task_failed(task_id, error_msg, log_line=None, result=None):
    now = datetime.now().isoformat()
    result_str = json.dumps(result or {})
    with _db_lock:
        conn = get_db()
        cursor = conn.cursor()
        timestamp = datetime.now().strftime('%H:%M:%S')
        formatted_line = f"[{timestamp}] ❌ {error_msg}"
        if log_line:
            formatted_line += f"\n[{timestamp}] Detalhes: {log_line}"

        cursor.execute("""
            UPDATE tasks
            SET status = 'FAILED',
                completed_at = ?,
                progress_msg = ?,
                result_json = ?,
                logs = logs || CHAR(10) || ?
            WHERE id = ? AND status IN ('PENDING', 'RUNNING')
        """, (now, error_msg, result_str, formatted_line, task_id))
        conn.commit()
        conn.close()


def save_task_artifact(task_id, source_file_path, filename_suffix='crlv.pdf'):
    """Salva um arquivo gerado (como PDF do CRLV) na pasta permanente de storage."""
    if not source_file_path or not os.path.isfile(source_file_path):
        return None

    # Prefixo por data e placa facilita localizar PDFs sem criar cadastro paralelo da frota.
    stamp = datetime.now().strftime('%Y-%m-%d')
    safe_suffix = os.path.basename(str(filename_suffix)).replace('\\', '_').replace('/', '_')
    dest_filename = f"{stamp}_{safe_suffix.rsplit('.', 1)[0]}_{task_id}.pdf"
    dest_path = os.path.join(DOWNLOADS_DIR, dest_filename)
    shutil.copy2(source_file_path, dest_path)
    return dest_path



# ── LIMPEZA DE DADOS ANTIGOS ───────────────────────────────────────

def _dentro_de(pasta, caminho):
    try:
        pasta = os.path.realpath(pasta)
        caminho = os.path.realpath(caminho)
        return os.path.commonpath([pasta, caminho]) == pasta
    except ValueError:
        return False


def limpar_antigos(dias=None):
    """Apaga tarefas FINALIZADAS e PDFs com mais de `dias` dias (padrão: JRS_RETENCAO_DIAS).

    Placa, Renavam e CNPJ ficam no histórico; não faz sentido guardá-los para sempre.
    Tarefas pendentes/rodando nunca são apagadas. Só remove arquivos dentro de storage/downloads.
    Devolve {'tarefas': n, 'arquivos': n}.
    """
    dias = RETENCAO_DIAS if dias is None else dias
    resumo = {'tarefas': 0, 'arquivos': 0}
    if dias <= 0:
        return resumo

    limite = datetime.now() - timedelta(days=dias)
    caminhos = []
    with _db_lock:
        conn = get_db()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, artifact_path FROM tasks WHERE created_at < ? AND status IN ('COMPLETED', 'FAILED')",
                (limite.isoformat(),))
            antigas = cursor.fetchall()
            for linha in antigas:
                if linha['artifact_path']:
                    caminhos.append(linha['artifact_path'])
            cursor.executemany("DELETE FROM tasks WHERE id = ?", [(l['id'],) for l in antigas])
            conn.commit()
            resumo['tarefas'] = len(antigas)
        finally:
            conn.close()

    # PDFs das tarefas apagadas + qualquer PDF solto e velho na pasta de downloads
    for caminho in caminhos:
        try:
            if os.path.isfile(caminho) and _dentro_de(DOWNLOADS_DIR, caminho):
                os.remove(caminho)
                resumo['arquivos'] += 1
        except OSError:
            pass
    if os.path.isdir(DOWNLOADS_DIR):
        corte = limite.timestamp()
        for nome in os.listdir(DOWNLOADS_DIR):
            caminho = os.path.join(DOWNLOADS_DIR, nome)
            try:
                if os.path.isfile(caminho) and os.path.getmtime(caminho) < corte:
                    os.remove(caminho)
                    resumo['arquivos'] += 1
            except OSError:
                pass

    if resumo['tarefas'] or resumo['arquivos']:
        print(f"🧹 Limpeza: {resumo['tarefas']} tarefa(s) e {resumo['arquivos']} arquivo(s) com mais de {dias} dias removidos.")
    return resumo


def _loop_limpeza():
    while True:
        time.sleep(LIMPEZA_INTERVALO_SEG)
        try:
            limpar_debug_antigo()
            limpar_antigos()
        except Exception as e:
            print(f"⚠️ Falha na limpeza periódica: {e}")


# ── VIGIA DE INATIVIDADE ───────────────────────────────────────────

def _marcar_atividade(task_id):
    with _ctl_lock:
        if task_id in _ultima_atividade or _drivers.get(task_id) is not None:
            _ultima_atividade[task_id] = time.time()


def registrar_driver(driver):
    """Os robôs chamam isto logo depois de abrir o Chrome. Se a tarefa travar, o vigia usa este
    registro para fechar o navegador dela (e só o dela)."""
    task_id = getattr(_ctx, 'task_id', None)
    if task_id and driver is not None:
        with _ctl_lock:
            _drivers.setdefault(task_id, []).append(driver)


def _matar_arvore(pid):
    """Encerra o processo e seus filhos (chromedriver + Chrome)."""
    if not pid:
        return
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                           capture_output=True, timeout=15)
        else:
            subprocess.run(['pkill', '-KILL', '-P', str(pid)], capture_output=True, timeout=15)
            os.kill(pid, 9)
    except Exception:
        pass


def _fechar_drivers(task_id):
    with _ctl_lock:
        drivers = _drivers.get(task_id, [])
        _drivers[task_id] = []
    for driver in drivers:
        pid = None
        try:
            pid = driver.service.process.pid
        except Exception:
            pass
        _matar_arvore(pid)
        # quit() pode ficar pendurado com o navegador morto: roda em thread descartável
        threading.Thread(target=lambda d=driver: _silencioso(d.quit), daemon=True).start()


def _silencioso(func):
    try:
        func()
    except Exception:
        pass


def _esquecer_tarefa(task_id):
    with _ctl_lock:
        _ultima_atividade.pop(task_id, None)
        _drivers.pop(task_id, None)


def _idle_da_tarefa(task_type, override=None):
    if override is not None:
        return override
    return IDLE_PADRAO_SEG.get(task_type, IDLE_FALLBACK_SEG)


def _executar_com_vigia(task_id, func, args, kwargs, idle_seg):
    """Roda a tarefa numa thread e cancela se ficar `idle_seg` segundos sem progresso.
    Devolve normalmente (a tarefa já ficou como FALHOU) ou relança o erro da tarefa."""
    resultado = {}

    def _executar():
        _ctx.task_id = task_id
        try:
            func(task_id, *args, **kwargs)
        except BaseException as e:  # noqa: BLE001 - repassado ao worker
            resultado['erro'] = e

    with _ctl_lock:
        _drivers.setdefault(task_id, [])
        _ultima_atividade[task_id] = time.time()

    thread = threading.Thread(target=_executar, daemon=True, name=f'Task_{task_id}')
    thread.start()
    try:
        while thread.is_alive():
            thread.join(timeout=VIGIA_INTERVALO_SEG)
            if not thread.is_alive() or not idle_seg or idle_seg <= 0:
                continue
            with _ctl_lock:
                parada_ha = time.time() - _ultima_atividade.get(task_id, time.time())
            if parada_ha > idle_seg:
                minutos = max(1, int(idle_seg // 60)) if idle_seg >= 60 else None
                tempo = f'{minutos} min' if minutos else f'{int(idle_seg)} s'
                print(f"⏱️ Tarefa {task_id} sem progresso há {int(parada_ha)}s: cancelando.")
                set_task_failed(
                    task_id,
                    f'Tempo esgotado: a tarefa ficou {tempo} sem progresso e foi cancelada. Envie novamente.')
                _fechar_drivers(task_id)
                return
    finally:
        _esquecer_tarefa(task_id)

    if 'erro' in resultado:
        raise resultado['erro']

# ── WORKERS EM BACKGROUND ──────────────────────────────────────────

def _worker_loop(task_queue, worker_name):
    print(f"👷 Worker '{worker_name}' iniciado e aguardando tarefas...")
    while True:
        try:
            item = task_queue.get()
            if item is None:
                break

            task_id, func, args, kwargs, idle_seg = item
            set_task_running(task_id)

            try:
                _executar_com_vigia(task_id, func, args, kwargs, idle_seg)
            except Exception as e:
                print(f"🔥 Erro no worker '{worker_name}' processando tarefa {task_id}: {e}")
                set_task_failed(task_id, f"Erro na execução da tarefa: {e}")
            finally:
                task_queue.task_done()
        except Exception as e:
            print(f"🔥 Erro inesperado no loop do worker '{worker_name}': {e}")
            time.sleep(1)


def enqueue_task(task_type, target_func, args=(), kwargs=None, params=None, idle_timeout=None):
    """Cria a tarefa no banco e a despacha para a fila correspondente."""
    kwargs = kwargs or {}
    task_id = create_task(task_type, params=params)
    idle_seg = _idle_da_tarefa(task_type, idle_timeout)

    if task_type in ('vex_sync', 'lote_manual'):
        queue_totaltrac.put((task_id, target_func, args, kwargs, idle_seg))
    elif task_type == 'crlv_detran':
        queue_detran.put((task_id, target_func, args, kwargs, idle_seg))
    elif task_type in ('uses_cadastro', 'uses_os'):
        queue_uses.put((task_id, target_func, args, kwargs, idle_seg))
    else:
        # Fallback genérico
        queue_totaltrac.put((task_id, target_func, args, kwargs, idle_seg))

    return task_id


def start_workers():
    """Inicia as threads dos workers de background."""
    init_db()

    thread_totaltrac = threading.Thread(
        target=_worker_loop,
        args=(queue_totaltrac, 'TotalTrac_Worker'),
        daemon=True,
        name='Worker_TotalTrac'
    )
    thread_totaltrac.start()

    thread_detran = threading.Thread(
        target=_worker_loop,
        args=(queue_detran, 'Detran_Worker'),
        daemon=True,
        name='Worker_Detran'
    )
    thread_detran.start()

    thread_uses = threading.Thread(
        target=_worker_loop,
        args=(queue_uses, 'USES_Worker'),
        daemon=True,
        name='Worker_USES'
    )
    thread_uses.start()

    threading.Thread(target=_loop_limpeza, daemon=True, name='Limpeza_Periodica').start()


def get_task_summary():
    """Resumo agregado das tarefas, sem expor placas, parâmetros ou dados dos usuários."""
    month_start = datetime.now().strftime('%Y-%m-01')
    with _db_lock:
        conn = get_db()
        try:
            rows = conn.execute('''
                SELECT type, status,
                       COUNT(*) AS total,
                       SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS month_total
                FROM tasks
                GROUP BY type, status
            ''', (month_start,)).fetchall()
            latest = conn.execute('''
                SELECT type, status, created_at, completed_at
                FROM tasks ORDER BY created_at DESC LIMIT 5
            ''').fetchall()
        finally:
            conn.close()
    grouped = {}
    for row in rows:
        item = grouped.setdefault(row['type'], {'total': 0, 'month': 0, 'completed': 0, 'failed': 0, 'running': 0, 'month_completed': 0})
        item['total'] += int(row['total'] or 0)
        item['month'] += int(row['month_total'] or 0)
        status = str(row['status'] or '').upper()
        if status == 'COMPLETED':
            item['completed'] += int(row['total'] or 0)
            item['month_completed'] += int(row['month_total'] or 0)
        elif status == 'FAILED': item['failed'] += int(row['total'] or 0)
        elif status in ('PENDING', 'RUNNING'): item['running'] += int(row['total'] or 0)
    recent = [{'type': r['type'], 'status': r['status'], 'created_at': r['created_at'], 'completed_at': r['completed_at']} for r in latest]
    return {'by_type': grouped, 'recent': recent}
