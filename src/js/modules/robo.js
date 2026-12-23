const { postJson, aguardarTarefa } = window.JRS_API;

const inputData = document.getElementById('data_corte');
const inputSenha = document.getElementById('senha_master');
const btnIniciar = document.getElementById('btnIniciar');
const btnLoteAdd = document.getElementById('btnLoteAdd');
const btnLoteRem = document.getElementById('btnLoteRem');

const TEXTO_BTN_INICIAR = '▶ INICIAR INTEGRAÇÃO';

// Máscara de data DD/MM/AAAA
if (inputData) {
    inputData.addEventListener('input', function (e) {
        let v = e.target.value.replace(/\D/g, '');
        if (v.length > 2) v = v.substring(0, 2) + '/' + v.substring(2);
        if (v.length > 5) v = v.substring(0, 5) + '/' + v.substring(5, 9);
        e.target.value = v;
    });
    inputData.value = new Date().toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

// A senha digitada vale para a aba toda (o módulo CRLV reaproveita)
if (inputSenha) {
    inputSenha.value = window.APP_CONFIG.getSenha();
    inputSenha.addEventListener('input', () => window.APP_CONFIG.setSenha(inputSenha.value.trim()));
}

function setStatus(msg, type, elId = 'status_msg') {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!msg) {
        el.style.display = 'none';
        el.className = 'status-card';
        el.textContent = '';
        return;
    }
    el.className = 'status-card ' + type;
    el.textContent = msg;            // texto puro: nunca interpreta HTML vindo do servidor
    el.style.display = 'block';
}

function mostrarProgresso(prefixo, pct, msg) {
    const box = document.getElementById(`progress_${prefixo}`);
    const fill = document.getElementById(`progress_${prefixo}_fill`);
    const pctEl = document.getElementById(`progress_${prefixo}_pct`);
    const msgEl = document.getElementById(`progress_${prefixo}_msg`);
    if (box) box.style.display = 'block';
    if (fill) fill.style.width = `${pct}%`;
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (msgEl) msgEl.textContent = msg;
}

function esconderProgresso(prefixo) {
    const box = document.getElementById(`progress_${prefixo}`);
    if (box) box.style.display = 'none';
}

function liberarAuto() {
    btnIniciar.disabled = false;
    btnIniciar.textContent = TEXTO_BTN_INICIAR;
}

function liberarLote() {
    if (btnLoteAdd) btnLoteAdd.disabled = false;
    if (btnLoteRem) btnLoteRem.disabled = false;
}

function exigirSenha(elStatus) {
    if (window.APP_CONFIG.getSenha()) return true;
    setStatus('⚠️ Digite a senha de autorização.', 'error', elStatus);
    if (inputSenha) inputSenha.focus();
    return false;
}

// ── ROBÔ AUTOMÁTICO VEX ──────────────────────────────────────────

async function chamarRobo() {
    const dataCorte = inputData ? inputData.value.trim() : '';

    if (dataCorte.length !== 10) {
        setStatus('⚠️ Digite uma data de corte válida (DD/MM/AAAA).', 'error', 'status_msg');
        return;
    }
    if (!exigirSenha('status_msg')) return;

    btnIniciar.disabled = true;
    btnIniciar.textContent = '⏳ TRABALHANDO...';
    setStatus('📡 Conectando ao VEX...', 'info', 'status_msg');
    mostrarProgresso('auto', 10, 'Conectando ao VEX...');

    try {
        const { task_id } = await postJson('/iniciar-robo', { data: dataCorte });
        setStatus('⏳ Integração em andamento...', 'info', 'status_msg');

        const task = await aguardarTarefa(task_id, (t) =>
            mostrarProgresso('auto', t.progress_pct || 0, t.progress_msg || 'Executando...'),
            { maxTentativas: 600 });

        if (task.status === 'COMPLETED') {
            setStatus(`✅ ${task.progress_msg || 'Sincronização concluída!'}`, 'success', 'status_msg');
        } else {
            setStatus(`❌ ${task.progress_msg || 'Erro na execução da tarefa.'}`, 'error', 'status_msg');
        }
    } catch (erro) {
        setStatus(erro.message, 'error', 'status_msg');
        esconderProgresso('auto');
    } finally {
        liberarAuto();
    }
}

// ── LOTE MANUAL ──────────────────────────────────────────────────

async function enviarLote(acao) {
    const txtPlacas = (document.getElementById('listaPlacas') || {}).value || '';

    if (!txtPlacas.trim()) {
        setStatus('⚠️ A lista está vazia! Cole algumas placas primeiro.', 'error', 'statusLote');
        return;
    }
    if (!exigirSenha('statusLote')) return;

    if (btnLoteAdd) btnLoteAdd.disabled = true;
    if (btnLoteRem) btnLoteRem.disabled = true;
    setStatus('⏳ Iniciando processamento em lote...', 'info', 'statusLote');
    mostrarProgresso('lote', 10, 'Processando no TotalTrac...');

    try {
        const { task_id } = await postJson('/processar-lista', { acao: acao, placas: txtPlacas });
        document.getElementById('listaPlacas').value = '';
        setStatus('⏳ Lote em execução...', 'info', 'statusLote');

        const task = await aguardarTarefa(task_id, (t) =>
            mostrarProgresso('lote', t.progress_pct || 0, t.progress_msg || 'Processando...'),
            { maxTentativas: 900 });

        if (task.status === 'COMPLETED') {
            setStatus(`✅ ${task.progress_msg || 'Lote processado com sucesso!'}`, 'success', 'statusLote');
        } else {
            setStatus(`❌ ${task.progress_msg || 'Erro durante o lote.'}`, 'error', 'statusLote');
        }
    } catch (erro) {
        setStatus(erro.message, 'error', 'statusLote');
        esconderProgresso('lote');
    } finally {
        liberarLote();
    }
}


// Histórico operacional: usa a mesma base SQLite da fila atual, sem criar outro serviço.
let historicoCache = [];
async function carregarHistoricoRobo() {
    const box=document.getElementById('historicoRobo'); if(!box || !window.JRS_API) return;
    box.textContent='Carregando histórico...';
    try {
        const tipo=document.getElementById('filtroTipo')?.value || '';
        const status=document.getElementById('filtroStatus')?.value || '';
        const qs=new URLSearchParams({limit:'100'}); if(tipo) qs.set('type',tipo); if(status) qs.set('status',status);
        const dados=await window.JRS_API.apiJson('/api/tasks?'+qs.toString()); historicoCache=dados.tasks||[];
        box.innerHTML='';
        if(!historicoCache.length){box.textContent='Nenhuma operação encontrada para esses filtros.';return;}
        historicoCache.forEach(t=>{
            const row=document.createElement('article');row.className='task-row';
            const title=document.createElement('strong');title.textContent=(t.type==='vex_sync'?'Integração VEX':t.type==='lote_manual'?'Lote manual':t.type)+' · '+(t.status==='COMPLETED'?'Concluída':t.status==='FAILED'?'Com erro':t.status==='RUNNING'?'Em execução':'Na fila');
            const meta=document.createElement('div');meta.className='task-meta';
            const params=t.params||{};const placas=Array.isArray(params.placas)?params.placas.length+' placas':(params.total_placas||'');
            const r=t.result||{}; const resumo=(r.total!==undefined?`Processadas: ${r.total} · Concluídas: ${r.concluidas||0} · Erros: ${r.erros||0}`:'');
            meta.textContent=[t.created_at||'',params.acao||'',params.data_corte||'',placas,resumo,t.progress_msg||''].filter(Boolean).join(' · ');
            row.append(title,meta);box.appendChild(row);
        });
    } catch(e){box.textContent='Não foi possível carregar o histórico. Verifique a senha e a conexão com o servidor.';}
}
function exportarHistoricoRobo(){
    if(!historicoCache.length){setStatus('Não há operações para exportar.','error','statusLote');return;}
    const linhas=[['Data','Tipo','Status','Detalhes','Total','Concluídas','Erros','Mensagem'],...historicoCache.map(t=>{const p=t.params||{};const r=t.result||{};return [t.created_at||'',t.type||'',t.status||'',p.acao||p.data_corte||((p.total_placas||'')+' placas'),r.total??'',r.concluidas??'',r.erros??'',t.progress_msg||''];})];
    const csv='\ufeff'+linhas.map(l=>l.map(v=>'"'+String(v??'').replace(/"/g,'""')+'"').join(';')).join('\r\n');
    const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8;'}));const a=document.createElement('a');a.href=url;a.download='historico-robo-unicampo.csv';a.click();URL.revokeObjectURL(url);
}
document.addEventListener('DOMContentLoaded',()=>{
    document.getElementById('btnAtualizarHistorico')?.addEventListener('click',carregarHistoricoRobo);
    document.getElementById('btnExportarHistorico')?.addEventListener('click',exportarHistoricoRobo);
    document.getElementById('filtroTipo')?.addEventListener('change',carregarHistoricoRobo);
    document.getElementById('filtroStatus')?.addEventListener('change',carregarHistoricoRobo);
    carregarHistoricoRobo();
});
