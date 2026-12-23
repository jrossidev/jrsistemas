const { apiJson, postJson, aguardarTarefa } = window.JRS_API;
const $ = (id) => document.getElementById(id);

const CAMPOS = [
    ['numero_frota', 'Nº Frota (obrigatório)'], ['placa', 'Placa'], ['renavam', 'Renavam'],
    ['chassi', 'Chassi'], ['motor', 'Motor'],
    ['cor', 'Cor'], ['modelo_nf', 'Modelo (NF/CRLV)'],
    ['ano_fab', 'Ano de fabricação'], ['ano_mod', 'Ano do modelo'],
    ['mes_fab', 'Mês de fabricação'], ['nf_numero', 'Nº da NF'],
    ['nf_data', 'Data da NF (DD/MM/AAAA)'], ['nf_valor', 'Valor da NF (ex.: 79.826,11)'],
];

let arquivos = [];
let meses = [];
let veiculos = [];          // dados lidos dos PDFs (os inputs da tela são a fonte final)

const inputSenha = $('senha_master');
inputSenha.value = window.APP_CONFIG.getSenha();
inputSenha.addEventListener('input', () => window.APP_CONFIG.setSenha(inputSenha.value.trim()));

function setStatus(id, msg, tipo) {
    const el = $(id);
    if (!msg) { el.style.display = 'none'; el.textContent = ''; el.className = 'status-card'; return; }
    el.className = 'status-card ' + tipo;
    el.textContent = msg;              // texto puro: nunca interpreta HTML vindo do servidor
    el.style.display = 'block';
}

function progresso(pct, msg) {
    $('progress_uses').style.display = 'block';
    $('progress_uses_fill').style.width = pct + '%';
    $('progress_uses_pct').textContent = pct + '%';
    $('progress_uses_msg').textContent = msg;
}

function exigirSenha(statusId) {
    if (window.APP_CONFIG.getSenha()) return true;
    setStatus(statusId, '⚠️ Digite a senha de autorização.', 'error');
    inputSenha.focus();
    return false;
}

// ── Escolha dos PDFs ─────────────────────────────────────────────
function definirArquivos(lista) {
    const recebidos = Array.from(lista);
    const invalidos = recebidos.filter((f) => !(/\.pdf$/i.test(f.name) || f.type === 'application/pdf'));
    arquivos = recebidos.filter((f) => /\.pdf$/i.test(f.name) || f.type === 'application/pdf');
    const ul = $('listaArquivos');
    ul.replaceChildren();
    if (invalidos.length) {
        const aviso = document.createElement('li');
        aviso.textContent = `⚠️ ${invalidos.length} arquivo(s) ignorado(s): envie somente PDFs.`;
        ul.appendChild(aviso);
    }
    if (arquivos.length > 12) {
        const aviso = document.createElement('li');
        aviso.textContent = '⚠️ Limite de 12 PDFs por leitura. Remova arquivos antes de continuar.';
        ul.appendChild(aviso);
    }
    arquivos.forEach((f) => {
        const li = document.createElement('li');
        li.textContent = '📄 ' + f.name + ' (' + Math.max(1, Math.round(f.size / 1024)) + ' KB)';
        ul.appendChild(li);
    });
    $('btnLer').disabled = arquivos.length === 0 || arquivos.length > 12;
}

const drop = $('drop');
drop.addEventListener('click', () => $('arquivos').click());
drop.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('arquivos').click(); } });
drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over'); });
drop.addEventListener('dragleave', () => drop.classList.remove('over'));
drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('over'); definirArquivos(e.dataTransfer.files); });
$('arquivos').addEventListener('change', (e) => definirArquivos(e.target.files));

// ── Leitura dos PDFs ─────────────────────────────────────────────
$('btnLer').addEventListener('click', async () => {
    if (!exigirSenha('statusLer')) return;
    const btn = $('btnLer');
    btn.disabled = true;
    btn.textContent = '⏳ LENDO...';
    setStatus('statusLer', '', '');
    try {
        const form = new FormData();
        arquivos.forEach((f) => form.append('arquivos', f, f.name));
        const dados = await apiJson('/api/uses/ler-pdfs', { method: 'POST', body: form });
        meses = dados.meses || [];
        veiculos = dados.veiculos || [];
        const frotas = $('listaFrotas').value.split(/[\n,;\t]+/).map((x) => x.trim()).filter(Boolean);
        if (frotas.length && frotas.length !== veiculos.length) {
            throw new Error(`Foram informadas ${frotas.length} frota(s), mas os PDFs formaram ${veiculos.length} veículo(s). Informe uma frota para cada veículo, na mesma ordem dos documentos.`);
        }
        if (frotas.length) veiculos = veiculos.map((v, i) => ({ ...v, numero_frota: frotas[i] }));
        const placas = new Set();
        const duplicadas = [];
        veiculos.forEach((v) => {
            const placa = String(v.placa || '').replace(/[\s-]/g, '').toUpperCase();
            if (placas.has(placa)) duplicadas.push(placa);
            placas.add(placa);
        });
        if (duplicadas.length) throw new Error(`Placa(s) repetida(s) nos PDFs: ${[...new Set(duplicadas)].join(', ')}. Confira os documentos antes de continuar.`);
        const avisosGerais = dados.avisos || [];
        if (!veiculos.length) {
            setStatus('statusLer', '⚠️ Nenhum veículo montado.\n' + avisosGerais.join('\n'), 'warning');
            $('conferencia').hidden = true;
            return;
        }
        renderizar(veiculos);
        $('conferencia').hidden = false;
        setStatus('statusLer', avisosGerais.length ? '⚠️ ' + avisosGerais.join('\n') : `✅ ${veiculos.length} veículo(s) lido(s). Confira abaixo.`,
            avisosGerais.length ? 'warning' : 'success');
    } catch (erro) {
        setStatus('statusLer', '❌ ' + erro.message, 'error');
    } finally {
        btn.textContent = '🔍 LER PDFs';
        btn.disabled = arquivos.length === 0;
    }
});

function criarCampo(nome, rotulo, valor) {
    const grupo = document.createElement('div');
    grupo.className = 'input-group';
    const label = document.createElement('label');
    label.textContent = rotulo;
    let campo;
    if (nome === 'mes_fab') {
        campo = document.createElement('select');
        ['', ...meses].forEach((m) => {
            const op = document.createElement('option');
            op.value = m;
            op.textContent = m || '(não informar)';
            campo.appendChild(op);
        });
    } else {
        campo = document.createElement('input');
        campo.type = 'text';
    }
    campo.value = valor || '';
    campo.dataset.campo = nome;
    grupo.append(label, campo);
    return grupo;
}

function renderizar(lista) {
    const box = $('veiculos');
    box.replaceChildren();
    lista.forEach((v) => {
        const card = document.createElement('article');
        card.className = 'veic';

        const head = document.createElement('div');
        head.className = 'veic-head';
        const marcar = document.createElement('input');
        marcar.type = 'checkbox';
        marcar.checked = true;
        marcar.className = 'sel';
        marcar.setAttribute('aria-label', 'Incluir ' + v.placa);
        const titulo = document.createElement('strong');
        titulo.textContent = v.placa + ' — ' + (v.modelo_nf || '');
        head.append(marcar, titulo);

        const grade = document.createElement('div');
        grade.className = 'grid';
        CAMPOS.forEach(([nome, rotulo]) => grade.appendChild(criarCampo(nome, rotulo, v[nome])));

        card.append(head, grade);
        if (v.avisos && v.avisos.length) {
            const av = document.createElement('div');
            av.className = 'avisos';
            v.avisos.forEach((a) => { const d = document.createElement('div'); d.textContent = '⚠️ ' + a; av.appendChild(d); });
            card.appendChild(av);
        }
        box.appendChild(card);
    });
}

function coletar() {
    const saida = [];
    document.querySelectorAll('#veiculos .veic').forEach((card) => {
        if (!card.querySelector('.sel').checked) return;
        const v = {};
        card.querySelectorAll('[data-campo]').forEach((el) => { v[el.dataset.campo] = el.value.trim(); });
        saida.push(v);
    });
    return saida;
}

// ── Cadastro ─────────────────────────────────────────────────────
function travar(travado) {
    $('btnTeste').disabled = travado;
    $('btnCadastrar').disabled = travado;
}

async function executar(teste) {
    const lista = coletar();
    if (!lista.length) { setStatus('statusUses', '⚠️ Marque pelo menos um veículo.', 'error'); return; }
    const faltantes = lista.flatMap((v) => {
        const campos = [['placa','placa'],['renavam','Renavam'],['chassi','chassi'],['motor','motor'],['cor','cor'],['modelo_nf','modelo'],['ano_fab','ano de fabricação'],['ano_mod','ano do modelo'],['nf_numero','número da NF'],['nf_data','data da NF'],['nf_valor','valor da NF']];
        return campos.filter(([k]) => !String(v[k] || '').trim()).map(([, label]) => `${v.placa || 'Veículo'}: falta ${label}`);
    });
    if (faltantes.length) {
        setStatus('statusUses', `⚠️ Complete os campos obrigatórios antes de enviar:\n${faltantes.join('\n')}`, 'error');
        return;
    }
    const placas = lista.map((v) => String(v.placa).replace(/[\s-]/g, '').toUpperCase());
    if (new Set(placas).size !== placas.length) {
        setStatus('statusUses', '⚠️ Há placas repetidas na seleção. Desmarque ou corrija o veículo duplicado.', 'error');
        return;
    }
    if (!exigirSenha('statusUses')) return;
    if (!teste && !window.confirm(`Cadastrar ${lista.length} veículo(s) no USES agora? Isso grava no sistema.`)) return;

    travar(true);
    setStatus('statusUses', '', '');
    progresso(5, 'Enviando para a fila...');
    try {
        const { task_id } = await postJson('/api/uses/cadastrar', { veiculos: lista, teste });
        setStatus('statusUses', teste ? '🧪 Teste em andamento (nada será salvo)...' : '⏳ Cadastro em andamento...', 'info');
        const task = await aguardarTarefa(task_id, (t) => progresso(t.progress_pct || 0, t.progress_msg || 'Executando...'),
            { maxTentativas: 900 });
        const linhas = ((task.result || {}).resultados || []).map((r) =>
            `${r.status === 'OK' || r.status === 'TESTE' ? '✔' : '✖'} ${r.placa} — ${r.status}${r.msg ? ': ' + r.msg : ''}`);
        const detalhe = linhas.length ? '\n' + linhas.join('\n') : '';
        if (task.status === 'COMPLETED') setStatus('statusUses', `✅ ${task.progress_msg}${detalhe}`, 'success');
        else setStatus('statusUses', `❌ ${task.progress_msg || 'Erro na execução.'}${detalhe}`, 'error');
    } catch (erro) {
        setStatus('statusUses', '❌ ' + erro.message, 'error');
        $('progress_uses').style.display = 'none';
    } finally {
        travar(false);
        carregarHistorico();
    }
}
$('btnTeste').addEventListener('click', () => executar(true));
$('btnCadastrar').addEventListener('click', () => executar(false));

// ── Histórico ────────────────────────────────────────────────────
async function carregarHistorico() {
    const box = $('historicoUses');
    try {
        const dados = await apiJson('/api/tasks?type=uses_cadastro&limit=15');
        const tarefas = dados.tasks || [];
        box.replaceChildren();
        if (!tarefas.length) { box.textContent = 'Nenhum cadastro feito ainda.'; return; }
        tarefas.forEach((t) => {
            const row = document.createElement('article');
            row.className = 'task-row';
            const titulo = document.createElement('strong');
            const p = t.params || {};
            titulo.textContent = (p.teste ? 'Teste · ' : '') + ((p.placas || []).join(', ') || 'USES') + ' · ' +
                (t.status === 'COMPLETED' ? 'Concluído' : t.status === 'FAILED' ? 'Com erro' : t.status === 'RUNNING' ? 'Em execução' : 'Na fila');
            const meta = document.createElement('div');
            meta.className = 'task-meta';
            meta.textContent = [t.created_at || '', t.progress_msg || ''].filter(Boolean).join(' · ');
            row.append(titulo, meta);
            box.appendChild(row);
        });
    } catch (e) {
        box.textContent = 'Não foi possível carregar o histórico. Verifique a senha e a conexão com o servidor.';
    }
}
$('btnAtualizarHistorico').addEventListener('click', carregarHistorico);
document.addEventListener('DOMContentLoaded', carregarHistorico);
