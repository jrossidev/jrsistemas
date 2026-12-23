// Pequeno cliente da API usado pelos módulos Robô e CRLV.
// - Envia a senha em todas as chamadas (cabeçalho X-API-Password).
// - Erros 401/429 viram "fatais": quem faz polling PARA em vez de repetir para sempre
//   (repetir com senha errada só bloquearia o seu IP).
// - Mensagens são sempre texto puro; nada daqui usa innerHTML.
(function () {
    const base = () => (window.APP_CONFIG && window.APP_CONFIG.API_BASE_URL) || 'http://localhost:5000';

    async function apiFetch(caminho, opcoes) {
        const opts = Object.assign({}, opcoes);
        opts.headers = window.APP_CONFIG.authHeaders(opts.headers);
        const resposta = await fetch(base() + caminho, opts);

        if (resposta.status === 401 || resposta.status === 429) {
            let msg = resposta.status === 401 ? 'Senha incorreta ou ausente.' : 'Muitas tentativas. Aguarde alguns minutos.';
            try { msg = (await resposta.clone().json()).mensagem || msg; } catch (e) { /* mantém padrão */ }
            const erro = new Error(msg);
            erro.fatal = true;
            erro.status = resposta.status;
            if (resposta.status === 401) window.APP_CONFIG.setSenha('');
            throw erro;
        }
        return resposta;
    }

    async function apiJson(caminho, opcoes) {
        const resposta = await apiFetch(caminho, opcoes);
        let dados = {};
        try { dados = await resposta.json(); } catch (e) { /* corpo vazio */ }
        if (!resposta.ok) throw new Error(dados.mensagem || 'Erro na requisição');
        return dados;
    }

    // Rotas públicas de documentos comerciais: não exigem a senha do Robô/CRLV.
    async function apiFetchPublic(caminho, opcoes) {
        const opts = Object.assign({}, opcoes);
        opts.headers = Object.assign({ 'ngrok-skip-browser-warning': 'true' }, opts.headers || {});
        return fetch(base() + caminho, opts);
    }

    async function apiJsonPublic(caminho, opcoes) {
        const resposta = await apiFetchPublic(caminho, opcoes);
        let dados = {};
        try { dados = await resposta.json(); } catch (e) { /* corpo vazio */ }
        if (!resposta.ok) throw new Error(dados.mensagem || 'Erro na requisição');
        return dados;
    }

    function postJsonPublic(caminho, corpo) {
        return apiJsonPublic(caminho, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(corpo)
        });
    }

    function postJson(caminho, corpo) {
        return apiJson(caminho, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(corpo)
        });
    }

    // Faz polling de uma tarefa até ela terminar, errar de forma fatal ou estourar o limite.
    // aoAtualizar(task) é chamado a cada resposta; devolve a tarefa final.
    async function aguardarTarefa(taskId, aoAtualizar, { intervaloMs = 2000, maxTentativas = 600 } = {}) {
        for (let i = 0; i < maxTentativas; i++) {
            try {
                const dados = await apiJson('/api/tasks/' + encodeURIComponent(taskId));
                const task = dados.task;
                if (!task) throw new Error('Falha ao obter status');
                if (aoAtualizar) aoAtualizar(task);
                if (task.status === 'COMPLETED' || task.status === 'FAILED') return task;
            } catch (erro) {
                if (erro.fatal) throw erro;   // senha errada / bloqueio: não insiste
            }
            await new Promise(r => setTimeout(r, intervaloMs));
        }
        throw new Error('Sem resposta do servidor. Verifique se o backend está no ar e tente novamente.');
    }

    window.JRS_API = { apiFetch, apiJson, postJson, apiFetchPublic, apiJsonPublic, postJsonPublic, aguardarTarefa };
})();
