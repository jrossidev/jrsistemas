from task_manager import update_task_progress, set_task_completed
from services.totaltrac import iniciar_totaltrac, realizar_espelhamento, deletar_espelhamento

def processar_lista_invisivel(task_id, acao, placas):
    driver = iniciar_totaltrac()
    if driver is None:
        raise RuntimeError('Não foi possível acessar o TotalTrac. Confira TOTALTRAC_LOGIN e TOTALTRAC_SENHA no backend/.env.')
    concluidas, erros = [], []
    try:
        total=len(placas)
        def log(msg):
            pct=min(99, int((len(concluidas)+len(erros))*100/max(total,1)))
            update_task_progress(task_id,pct,msg,log_line=msg)
        for i, placa in enumerate(placas,1):
            antes=len(concluidas)+len(erros)
            update_task_progress(task_id,int((i-1)*100/max(total,1)),f'{i}/{total} — {placa}',log_line=f'Processando {placa}')
            logs=[]
            fn=realizar_espelhamento if acao=='adicionar' else deletar_espelhamento
            fn(driver,placa,logs.append)
            # Os helpers legados registram falhas no texto, sem retornar status estruturado.
            falha=any(('ERRO' in x.upper() or 'ERROU' in x.upper() or '🔥' in x) for x in logs)
            (erros if falha else concluidas).append(placa)
            for line in logs: log(line)
        resultado={'total':total,'concluidas':len(concluidas),'erros':len(erros),'placas_concluidas':concluidas,'placas_com_erro':erros}
        set_task_completed(task_id,f'Lote finalizado: {len(concluidas)} concluída(s), {len(erros)} com erro.',result=resultado)
    finally:
        try: driver.quit()
        except Exception: pass
