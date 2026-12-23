"""Executor em subprocesso da automação de O.S. no USES."""
import json
import os
import subprocess
import sys
import tempfile

from task_manager import DEBUG_DIR, registrar_driver, set_task_completed, set_task_failed, update_task_progress

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


class _Processo:
    def __init__(self, proc):
        self.service = type('Service', (), {'process': proc})()
        self.proc = proc

    def quit(self):
        try: self.proc.kill()
        except Exception: pass


def executar_uses_os(task_id, data):
    update_task_progress(task_id, 8, 'Abrindo Controle de Serviços no USES...')
    fd, path = tempfile.mkstemp(prefix='uses_os_', suffix='.json')
    with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False)
    debug = os.path.join(DEBUG_DIR, f'uses-os-{task_id}')
    kwargs = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    try:
        proc = subprocess.Popen([sys.executable, '-u', '-m', 'services.uses_os_robo', '--create', path, debug],
            cwd=BACKEND_DIR, env=dict(os.environ, PYTHONIOENCODING='utf-8'), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', **kwargs)
        registrar_driver(_Processo(proc))
        linhas = []
        for linha in proc.stdout:
            linhas.append(linha)
            if linha.startswith('{'):
                try:
                    evento = json.loads(linha)
                except json.JSONDecodeError:
                    continue
                if evento.get('event') == 'manual_review':
                    nomes = ', '.join(
                        f"{x.get('orcamento', '')} → {x.get('cadastro', '')}"
                        for x in evento.get('missing_items', [])
                    )
                    update_task_progress(
                        task_id, 90,
                        'O.S. NÃO salva: confira no USES, inclua manualmente e clique em Salvar. Itens pendentes: ' + nomes,
                    )
        proc.wait(timeout=30)
        output = ''.join(linhas)
        line = next((x for x in reversed(output.splitlines()) if x.startswith('{')), '{}')
        result = json.loads(line)
        if proc.returncode or not result.get('ok'):
            set_task_failed(task_id, result.get('error') or output[-600:])
        else:
            if result.get('finalize_error'):
                set_task_failed(task_id, f"O.S. {result['os']} JÁ FOI SALVA (não crie outra). "
                                f"Termine no USES. Falha: {result['finalize_error']}")
            elif result.get('pdf'):
                situacao = 'assinado' if result.get('assinado') else 'SEM assinatura'
                set_task_completed(task_id, f"O.S. {result['os']} autorizada e concluída. "
                                   f"PDF {situacao}: {result['pdf']}", result=result)
                if os.name == 'nt':
                    os.startfile(result['pdf'])  # abre para conferir e imprimir
            elif result.get('manual_review'):
                set_task_completed(
                    task_id,
                    f"O.S. {result['os']} salva após revisão manual. Itens adicionados manualmente: "
                    + ', '.join(x.get('cadastro', '') for x in result.get('missing_items', [])),
                    result=result,
                )
            else:
                associacoes = len(result.get('catalog_matches') or [])
                set_task_completed(
                    task_id,
                    f"O.S. {result['os']} criada no USES. Itens associados ao catálogo: {associacoes}.",
                    result=result,
                )
    except Exception as exc:
        set_task_failed(task_id, f'Falha ao criar O.S. no USES: {exc}')
    finally:
        try: os.remove(path)
        except OSError: pass
