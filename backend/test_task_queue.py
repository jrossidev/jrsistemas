import json
import os
import sys
import tempfile
import time

# Antes de importar o app: usa pastas temporárias, para o teste nunca tocar no seu banco real
# (importar o app já roda init_db, que marca tarefas em andamento como falhas).
_tmp = tempfile.mkdtemp(prefix='jrs_fila_')
os.environ['JRS_DATA_DIR'] = os.path.join(_tmp, 'data')
os.environ['JRS_STORAGE_DIR'] = os.path.join(_tmp, 'storage')

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# Adiciona o diretório backend ao sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

import task_manager
from task_manager import (
    create_task,
    enqueue_task,
    get_latest_task,
    get_task,
    init_db,
    list_tasks,
    save_task_artifact,
    set_task_completed,
    set_task_failed,
    set_task_running,
    update_task_progress,
)
os.environ['API_PASSWORD'] = 'senha-teste-fila'  # só para este teste
from app import app

# Isola o banco de dados para testes
TEST_DB_PATH = os.path.join(task_manager.DATA_DIR, 'test_tasks.db')
task_manager.DB_PATH = TEST_DB_PATH


def test_task_manager():
    print("🧪 Testando task_manager básico (em banco isolado de teste)...")
    init_db()

    # 1. Cria tarefa
    task_id = create_task('crlv_detran', {'placa': 'TESTE99', 'renavam': '12345678901'})
    assert task_id.startswith('crlv_'), f"ID inválido: {task_id}"

    task = get_task(task_id)
    assert task['status'] == 'PENDING', f"Status inesperado: {task['status']}"
    assert task['params']['placa'] == 'TESTE99'

    # 2. Inicia tarefa
    set_task_running(task_id, 'Iniciando teste...')
    task = get_task(task_id)
    assert task['status'] == 'RUNNING'

    # 3. Atualiza progresso e logs
    update_task_progress(task_id, 50, 'Metade concluída', 'Log de teste 1')
    update_task_progress(task_id, 80, 'Quase pronto', 'Log de teste 2')
    task = get_task(task_id)
    assert task['progress_pct'] == 80
    assert len(task['logs_list']) >= 3  # Start + 2 logs

    # 4. Salva artefato simulado
    temp_file = os.path.join(os.path.dirname(__file__), 'temp_test.txt')
    with open(temp_file, 'w') as f:
        f.write('PDF simulado')
    saved_path = save_task_artifact(task_id, temp_file, 'test.pdf')
    os.remove(temp_file)
    assert os.path.isfile(saved_path)

    # 5. Completa tarefa
    set_task_completed(task_id, 'Concluído!', {'placa': 'ABC1234'}, artifact_path=saved_path)
    task = get_task(task_id)
    assert task['status'] == 'COMPLETED'
    assert task['artifact_path'] == saved_path

    # Limpa arquivo de teste
    if os.path.isfile(saved_path):
        os.remove(saved_path)

    # 6. Lista tarefas
    tasks = list_tasks(task_type='crlv_detran', limit=5)
    assert len(tasks) >= 1
    assert tasks[0]['id'] == task_id

    print("✅ task_manager passou em todos os testes!")


def test_flask_endpoints():
    print("🧪 Testando endpoints da API Flask...")
    client = app.test_client()

    # Health check
    res = client.get('/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['status'] == 'online'

    auth = {'X-API-Password': 'senha-teste-fila'}

    # Sem senha as rotas protegidas precisam negar
    assert client.get('/api/tasks').status_code == 401
    assert client.get('/config-crlv').status_code == 401

    # List tasks
    res = client.get('/api/tasks', headers=auth)
    assert res.status_code == 200
    data = res.get_json()
    assert 'tasks' in data

    # Config CRLV
    res = client.get('/config-crlv', headers=auth)
    assert res.status_code == 200
    data = res.get_json()
    assert 'cnpj_padrao' in data

    # Teste de senha inválida
    res = client.post('/gerar-crlv', json={'placa': 'ABC1234', 'renavam': '123', 'senha': 'errada'})
    assert res.status_code == 401

    # Rotas legadas (última tarefa de cada tipo) foram removidas
    for rota in ('/status-crlv', '/status-auto', '/status-lote', '/baixar-crlv-pdf'):
        assert client.get(rota, headers=auth).status_code == 404, rota

    print("✅ API Flask passou em todos os testes de rota!")


def test_worker_queue_execution():
    print("🧪 Testando execução do Worker em background com fila...")

    executou = []

    def mock_job(task_id, valor):
        update_task_progress(task_id, 50, f"Processando {valor}", f"Executando valor {valor}")
        time.sleep(0.1)
        executou.append(valor)
        set_task_completed(task_id, f"Sucesso {valor}", {'valor': valor})

    task_id = enqueue_task('totaltrac_mock', mock_job, args=('teste123',), params={'valor': 'teste123'})

    # Aguarda o worker pegar e concluir a tarefa (máx 3s)
    for _ in range(30):
        t = get_task(task_id)
        if t and t['status'] == 'COMPLETED':
            break
        time.sleep(0.1)

    t = get_task(task_id)
    assert t['status'] == 'COMPLETED', f"Tarefa não completou a tempo: {t}"
    assert 'teste123' in executou
    assert t['progress_pct'] == 100
    print("✅ Worker em background executou e concluiu a tarefa com sucesso!")


def test_tarefa_travada_e_cancelada():
    print("🧪 Testando cancelamento de tarefa sem progresso...")
    import task_manager as tm

    class DriverFalso:
        fechado = False

        def quit(self):
            DriverFalso.fechado = True

    def travada(task_id):
        tm.registrar_driver(DriverFalso())
        time.sleep(30)  # simula o Chrome pendurado
        tm.set_task_completed(task_id, 'não deveria valer')

    seguinte = []

    def rapida(task_id):
        seguinte.append(task_id)
        tm.set_task_completed(task_id, 'ok')

    antigo = tm.VIGIA_INTERVALO_SEG
    tm.VIGIA_INTERVALO_SEG = 0.1
    try:
        id1 = enqueue_task('totaltrac_mock', travada, idle_timeout=1)
        id2 = enqueue_task('totaltrac_mock', rapida, idle_timeout=1)

        for _ in range(80):
            if get_task(id2)['status'] == 'COMPLETED':
                break
            time.sleep(0.1)
    finally:
        tm.VIGIA_INTERVALO_SEG = antigo

    t1 = get_task(id1)
    assert t1['status'] == 'FAILED', t1['status']
    assert 'Tempo esgotado' in t1['progress_msg'], t1['progress_msg']
    assert get_task(id2)['status'] == 'COMPLETED', 'a fila ficou presa atrás da tarefa travada'
    time.sleep(0.3)
    assert DriverFalso.fechado, 'o navegador da tarefa travada deveria ter sido fechado'
    print("✅ Tarefa travada foi cancelada e a fila seguiu em frente!")


def test_progresso_adia_o_cancelamento():
    print("🧪 Testando que tarefa lenta mas com progresso NÃO é cancelada...")
    import task_manager as tm

    def lenta(task_id):
        for i in range(6):
            time.sleep(0.4)
            update_task_progress(task_id, 10 + i * 10, f'passo {i}', f'passo {i}')
        tm.set_task_completed(task_id, 'terminou')

    antigo = tm.VIGIA_INTERVALO_SEG
    tm.VIGIA_INTERVALO_SEG = 0.1
    try:
        tid = enqueue_task('totaltrac_mock', lenta, idle_timeout=1)
        for _ in range(100):
            if get_task(tid)['status'] in ('COMPLETED', 'FAILED'):
                break
            time.sleep(0.1)
    finally:
        tm.VIGIA_INTERVALO_SEG = antigo
    assert get_task(tid)['status'] == 'COMPLETED', get_task(tid)['progress_msg']
    print("✅ Progresso zera o relógio de inatividade!")


def test_limpeza_de_dados_antigos():
    print("🧪 Testando limpeza de tarefas e PDFs antigos...")
    import sqlite3
    import task_manager as tm
    from datetime import datetime, timedelta

    pdf_velho = os.path.join(tm.DOWNLOADS_DIR, 'velho.pdf')
    pdf_novo = os.path.join(tm.DOWNLOADS_DIR, 'novo.pdf')
    pdf_fora = os.path.join(_tmp, 'fora_da_pasta.pdf')
    for caminho in (pdf_velho, pdf_novo, pdf_fora):
        with open(caminho, 'wb') as f:
            f.write(b'%PDF')

    velha = create_task('crlv_detran', {'placa': 'OLD1234'})
    set_task_completed(velha, 'ok', artifact_path=pdf_velho)
    fora = create_task('crlv_detran', {'placa': 'OUT1234'})
    set_task_completed(fora, 'ok', artifact_path=pdf_fora)
    nova = create_task('crlv_detran', {'placa': 'NEW1234'})
    set_task_completed(nova, 'ok', artifact_path=pdf_novo)
    pendente_velha = create_task('vex_sync', {})

    antiga = (datetime.now() - timedelta(days=90)).isoformat()
    conn = sqlite3.connect(tm.DB_PATH)
    conn.execute("UPDATE tasks SET created_at = ? WHERE id IN (?, ?, ?)", (antiga, velha, fora, pendente_velha))
    conn.commit()
    conn.close()
    antigo_ts = (datetime.now() - timedelta(days=90)).timestamp()
    os.utime(pdf_velho, (antigo_ts, antigo_ts))

    resumo = tm.limpar_antigos(dias=60)

    assert get_task(velha) is None, 'tarefa velha deveria ter sido apagada'
    assert get_task(fora) is None
    assert get_task(nova) is not None, 'tarefa recente não pode ser apagada'
    assert get_task(pendente_velha) is not None, 'tarefa pendente nunca é apagada'
    assert not os.path.exists(pdf_velho)
    assert os.path.exists(pdf_novo)
    assert os.path.exists(pdf_fora), 'nunca apagar arquivo fora de storage/downloads'
    assert resumo['tarefas'] == 2
    assert tm.limpar_antigos(dias=0) == {'tarefas': 0, 'arquivos': 0}, 'dias=0 desliga a limpeza'
    print("✅ Limpeza removeu só o que era antigo e finalizado!")


if __name__ == '__main__':
    try:
        test_task_manager()
        test_worker_queue_execution()
        test_tarefa_travada_e_cancelada()
        test_progresso_adia_o_cancelamento()
        test_limpeza_de_dados_antigos()
        test_flask_endpoints()
        print("\n🎉 TODOS OS TESTES PASSARAM COM SUCESSO!")
    finally:
        for f in [TEST_DB_PATH, TEST_DB_PATH + '-wal', TEST_DB_PATH + '-shm']:
            if os.path.isfile(f):
                try:
                    os.remove(f)
                except Exception:
                    pass
