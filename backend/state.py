"""Compatibilidade com rotinas antigas; o estado atual é consultado pela API de tarefas."""
def set_status_crlv(*args, **kwargs):
    # Mantido apenas para compatibilidade com o robô CRLV legado.
    return None


def set_status_auto(finalizado=False, mensagem="", *args, **kwargs):
    # Compatibilidade com a automação VEX; o progresso real vai pelo task_manager.
    if mensagem:
        print(mensagem, flush=True)
    return None