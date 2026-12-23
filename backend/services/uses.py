"""Tarefa 'uses_cadastro': cadastra veículos no USES (sistema legado em PHP).

O robô (services/uses_robo.py, Playwright) roda em processo separado; aqui a gente só
abre o processo, repassa cada linha de log para o painel e decide o resultado final.
"""
import json
import os
import subprocess
import sys
import tempfile

from task_manager import (
    DEBUG_DIR,
    registrar_driver,
    set_task_completed,
    set_task_failed,
    update_task_progress,
)

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


class _Processo:
    """Faz o subprocesso parecer um webdriver para o vigia de inatividade do task_manager:
    ele lê .service.process.pid (mata a árvore: python + Chromium) e depois chama quit()."""

    def __init__(self, proc):
        self._proc = proc
        self.service = type('Servico', (), {'process': proc})()

    def quit(self):
        try:
            self._proc.kill()
        except Exception:
            pass


def _resumo_falhas(resultados):
    return '; '.join(
        f"{r.get('placa')}: {(r.get('msg') or r.get('status') or '').strip()[:120]}"
        for r in resultados if r.get('status') in ('ERRO', 'VERIFICAR')
    )


def executar_uses_cadastro(task_id, veiculos, dry_run=False):
    update_task_progress(task_id, 8, 'Abrindo o navegador do USES...', 'Iniciando robô do USES.')

    debug_dir = os.path.join(DEBUG_DIR, f'uses-{task_id}')
    fd, caminho_json = tempfile.mkstemp(prefix='uses_', suffix='.json')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump({'dry_run': bool(dry_run), 'veiculos': veiculos}, f, ensure_ascii=False)

    ambiente = dict(os.environ, PYTHONIOENCODING='utf-8')
    kwargs = {}
    if os.name == 'nt':
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW  # sem janela de console extra

    resultado = None
    ultimas = []
    pct, msg = 8, 'Abrindo o navegador do USES...'
    proc = None
    try:
        proc = subprocess.Popen(
            [sys.executable, '-u', '-m', 'services.uses_robo', caminho_json, '--debug-dir', debug_dir],
            cwd=BACKEND_DIR, env=ambiente,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace', bufsize=1, **kwargs,
        )
        registrar_driver(_Processo(proc))

        for linha in proc.stdout:
            linha = linha.rstrip()
            if not linha:
                continue
            if linha.startswith('@@V '):
                try:
                    d = json.loads(linha[4:])
                    pct = 10 + int(85 * (d['i'] - 1) / max(d['total'], 1))
                    msg = f"{d['i']}/{d['total']} — {d['placa']}"
                except Exception:
                    pass
                update_task_progress(task_id, pct, msg, log_line=msg)
            elif linha.startswith('@@RESULT '):
                try:
                    resultado = json.loads(linha[9:])
                except Exception:
                    resultado = None
            else:
                ultimas = (ultimas + [linha])[-12:]
                update_task_progress(task_id, pct, msg, log_line=linha[:400])
        proc.wait()
    except Exception as erro:  # noqa: BLE001
        set_task_failed(task_id, 'Não consegui iniciar o robô do USES.', log_line=str(erro))
        return
    finally:
        try:
            os.remove(caminho_json)
        except OSError:
            pass
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass

    texto_final = '\n'.join(ultimas)
    if resultado is None:
        if 'No module named' in texto_final and 'playwright' in texto_final:
            set_task_failed(task_id, 'Playwright não está instalado. Rode: pip install -r requirements.txt '
                                     'e depois: playwright install chromium', log_line=texto_final[-500:])
        else:
            set_task_failed(task_id, 'O robô do USES terminou sem informar o resultado.', log_line=texto_final[-500:])
        return

    if resultado.get('erro'):
        set_task_failed(task_id, resultado['erro'])
        return

    resultados = resultado.get('resultados', [])
    total = len(resultados)
    ok = sum(1 for r in resultados if r.get('status') in ('OK', 'TESTE'))
    dados = {'total': total, 'concluidas': ok, 'erros': total - ok, 'resultados': resultados,
             'teste': bool(dry_run), 'debug': f'uses-{task_id}'}

    if total and ok == total:
        if dry_run:
            set_task_completed(task_id, 'Teste concluído: tudo preenchido, NADA foi salvo no USES.', result=dados)
        else:
            set_task_completed(task_id, f'{ok} veículo(s) cadastrado(s) no USES e conferido(s) na pesquisa.',
                               result=dados)
    else:
        # Falha real tem que aparecer como falha (nada de "sucesso" quando um veículo não entrou).
        set_task_failed(task_id, f'{total - ok} de {total} com problema: {_resumo_falhas(resultados)}'[:480],
                        result=dados)
