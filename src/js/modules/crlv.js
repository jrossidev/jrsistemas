const { apiFetch, apiJson, postJson, aguardarTarefa } = window.JRS_API;

const btnCrlv = document.getElementById('btnCrlv');
const inputCrlvCnpj = document.getElementById('crlv_cnpj');
const inputCrlvPlaca = document.getElementById('crlv_placa');
const inputCrlvRenavam = document.getElementById('crlv_renavam');
const inputSenha = document.getElementById('senha_master');
const listaHistorico = document.getElementById('history_crlv_list');

const TEXTO_BTN = '📄 BAIXAR CRLV-e';

const esc = (valor) => String(valor == null ? '' : valor).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

function setStatus(msg, type, elId = 'status_crlv') {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!msg) {
        el.style.display = 'none';
        el.className = 'status-card';
        el.textContent = '';
        return;
    }
    el.className = 'status-card ' + type;
    el.textContent = msg;            // texto puro
    el.style.display = 'block';
}

function mostrarProgresso(pct, msg) {
    const box = document.getElementById('progress_crlv');
    const fill = document.getElementById('progress_crlv_fill');
    const pctEl = document.getElementById('progress_crlv_pct');
    const msgEl = document.getElementById('progress_crlv_msg');
    if (box) box.style.display = 'block';
    if (fill) fill.style.width = `${pct}%`;
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (msgEl) msgEl.textContent = msg;
}

function mensagemHistorico(texto) {
    if (listaHistorico) {
        listaHistorico.innerHTML =
            `<div style="text-align:center; padding:15px; color:#9ca3af; font-size:12px;">${esc(texto)}</div>`;
    }
}

// ── Senha + dados que dependem dela (CNPJ padrão e histórico) ────

function carregarConfig() {
    if (!window.APP_CONFIG.getSenha()) return;
    apiJson('/config-crlv')
        .then((data) => {
            if (data.cnpj_padrao && inputCrlvCnpj && !inputCrlvCnpj.value) {
                inputCrlvCnpj.value = data.cnpj_padrao;
            }
        })
        .catch(() => console.log('Não foi possível carregar o CNPJ padrão.'));
}

function iniciarComSenha() {
    carregarConfig();
    carregarHistoricoCrlv();
}

if (inputSenha) {
    inputSenha.value = window.APP_CONFIG.getSenha();
    inputSenha.addEventListener('input', () => window.APP_CONFIG.setSenha(inputSenha.value.trim()));
    inputSenha.addEventListener('change', iniciarComSenha);   // ao sair do campo / Enter
}
iniciarComSenha();

// ── FLUXO DE EMISSÃO CRLV-e ──────────────────────────────────────

const detranFora = (task) => !!(task && task.result && task.result.motivo === 'detran_indisponivel');

async function gerarCrlv() {
    const renavam = (inputCrlvRenavam ? inputCrlvRenavam.value : '').trim();
    const placa = (inputCrlvPlaca ? inputCrlvPlaca.value : '').trim().toUpperCase();
    const cnpj = (inputCrlvCnpj ? inputCrlvCnpj.value : '').trim();

    if (!renavam || !placa) {
        setStatus('⚠️ Informe o Renavam e a Placa do veículo.', 'error');
        return;
    }
    if (!window.APP_CONFIG.getSenha()) {
        setStatus('⚠️ Digite a senha de autorização.', 'error');
        if (inputSenha) inputSenha.focus();
        return;
    }

    btnCrlv.disabled = true;
    btnCrlv.textContent = '⏳ GERANDO...';
    setStatus('📡 Conectando ao robô Detran-PR...', 'info');
    mostrarProgresso(10, 'Iniciando emissão no Detran-PR...');

    try {
        const { task_id } = await postJson('/gerar-crlv', { renavam, placa, cnpj });
        setStatus('⏳ Emissão em andamento no Detran-PR...', 'info');

        const task = await aguardarTarefa(task_id, (t) =>
            mostrarProgresso(t.progress_pct || 0, t.progress_msg || 'Processando no Detran...'),
            { maxTentativas: 300 });

        if (task.status === 'COMPLETED') {
            setStatus(`✅ ${task.progress_msg || 'CRLV-e gerado com sucesso!'}`, 'success');
            baixarPdfTarefa(task_id, placa);     // download automático
        } else if (detranFora(task)) {
            setStatus(`🛑 ${task.progress_msg}`, 'warning');
            const box = document.getElementById('progress_crlv');
            if (box) box.style.display = 'none';
        } else {
            setStatus(`❌ ${task.progress_msg || 'Erro ao emitir CRLV-e.'}`, 'error');
        }
    } catch (erro) {
        setStatus(erro.message, 'error');
        const box = document.getElementById('progress_crlv');
        if (box) box.style.display = 'none';
    } finally {
        btnCrlv.disabled = false;
        btnCrlv.textContent = TEXTO_BTN;
        carregarHistoricoCrlv();
    }
}

async function baixarPdfTarefa(taskId, placa = 'CRLV') {
    setStatus('📥 Baixando arquivo PDF...', 'info');
    const nomeSeguro = String(placa).toUpperCase().replace(/[^A-Z0-9]/g, '') || 'CRLV';

    try {
        const response = await apiFetch(`/api/tasks/${encodeURIComponent(taskId)}/download`);
        if (!response.ok) {
            let msg = 'Não foi possível baixar o PDF.';
            try { msg = (await response.json()).mensagem || msg; } catch (e) { /* mantém */ }
            throw new Error(msg);
        }
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `CRLV-e_${nomeSeguro}.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
        setStatus(`✅ CRLV-e (${nomeSeguro}) baixado com sucesso!`, 'success');
    } catch (erro) {
        setStatus(`❌ Erro no download: ${erro.message}`, 'error');
    }
}

// ── HISTÓRICO DE CRLVS JÁ EMITIDOS ──────────────────────────────

if (listaHistorico) {
    // Delegação de eventos: nada de onclick montado com texto vindo do servidor
    listaHistorico.addEventListener('click', (evento) => {
        const botao = evento.target.closest('button[data-task]');
        if (botao) baixarPdfTarefa(botao.dataset.task, botao.dataset.placa || 'CRLV');
    });
}

function carregarHistoricoCrlv() {
    if (!listaHistorico) return;
    if (!window.APP_CONFIG.getSenha()) {
        mensagemHistorico('Digite a senha de autorização para ver o histórico.');
        return;
    }

    apiJson('/api/tasks?type=crlv_detran&limit=10')
        .then((data) => {
            if (data.status !== 'sucesso' || !data.tasks) return;

            // Exibe apenas tarefas reais de CRLV
            const tasks = data.tasks.filter((t) => {
                const placa = ((t.params || {}).placa || '').toUpperCase().trim();
                return placa && !placa.includes('TESTE') && !placa.includes('ABC1234');
            });

            if (!tasks.length) {
                mensagemHistorico('Nenhum CRLV emitido recentemente.');
                return;
            }

            listaHistorico.innerHTML = tasks.map((t) => {
                const p = t.params || {};
                const placa = p.placa ? String(p.placa).toUpperCase() : 'VEÍCULO';
                const renavam = p.renavam || '';

                let badgeClass = 'badge-pending';
                let badgeText = 'Pendente';
                let botaoBaixar = '';

                if (t.status === 'RUNNING') {
                    badgeClass = 'badge-running';
                    badgeText = 'Emitindo';
                } else if (t.status === 'COMPLETED') {
                    badgeClass = 'badge-completed';
                    badgeText = 'Pronto';
                    if (t.has_artifact) {
                        botaoBaixar = `<button type="button" class="btn-download-mini" data-task="${esc(t.id)}" data-placa="${esc(placa)}">📥 Baixar PDF</button>`;
                    }
                } else if (t.status === 'FAILED') {
                    if (detranFora(t)) {
                        badgeClass = 'badge-warning';
                        badgeText = 'Detran fora do ar';
                    } else {
                        badgeClass = 'badge-failed';
                        badgeText = 'Falhou';
                    }
                }

                const quando = t.created_at ? new Date(t.created_at) : null;
                const hora = quando ? quando.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : '';
                const dataStr = quando ? quando.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) : '';

                return `
                <div class="history-item">
                    <div class="history-meta">
                        <span class="history-title-text">🚗 Placa: ${esc(placa)}</span>
                        <span class="history-sub-text">${esc(dataStr)} às ${esc(hora)} • Renavam: ${esc(renavam || 'N/A')}</span>
                    </div>
                    <div class="history-action">
                        ${botaoBaixar}
                        <span class="badge ${badgeClass}">${badgeText}</span>
                    </div>
                </div>`;
            }).join('');
        })
        .catch((erro) => {
            mensagemHistorico(erro.fatal ? erro.message : 'Histórico offline.');
        });
}
