(function () {
    const base = () => (window.APP_CONFIG && window.APP_CONFIG.API_BASE_URL) || 'http://localhost:5000';
    const $ = (id) => document.getElementById(id);

    function formatarTipo(tipo) {
        return ({
            vex_sync: 'Robô Unicampo',
            lote_manual: 'Lote de placas',
            crlv_detran: 'Download CRLV',
            uses_cadastro: 'Cadastro USES'
        })[tipo] || 'Operação';
    }

    function criarCard(titulo, total, classe) {
        const card = document.createElement('article');
        card.className = 'summary-card ' + (classe || '');
        const label = document.createElement('span');
        label.className = 'summary-card-label';
        label.textContent = titulo;
        const number = document.createElement('strong');
        number.className = 'summary-card-number';
        number.textContent = Number(total || 0).toLocaleString('pt-BR');
        card.append(label, number);
        return card;
    }

    function renderizar(data) {
        const cards = $('summaryCards');
        if (!cards) return;
        cards.replaceChildren(
            criarCard('Propostas emitidas', data.proposals?.total, 'blue'),
            criarCard('Contratos Unicampo', data.contracts?.total, 'violet'),
            criarCard('CRLV concluídos', data.crlv?.completed, 'teal'),
            criarCard('Tarefas do robô', data.robot?.total, 'amber')
        );
        $('summaryPeriod').textContent = 'Total acumulado';
    }

    async function atualizarResumo() {
        const cards = $('summaryCards');
        if (!cards) return;
        const button = $('refreshSummary');
        if (button) { button.disabled = true; button.textContent = 'Atualizando...'; }
        try {
            const response = await fetch(base() + '/api/summary', {
                headers: { 'ngrok-skip-browser-warning': 'true' },
                cache: 'no-store'
            });
            if (!response.ok) throw new Error('Não foi possível consultar o resumo.');
            const data = await response.json();
            if (data.status !== 'sucesso') throw new Error('Resposta inválida do servidor.');
            renderizar(data);
        } catch (error) {
            cards.replaceChildren();
            const aviso = document.createElement('div');
            aviso.className = 'summary-error';
            aviso.textContent = 'Não foi possível carregar os indicadores. Verifique se o servidor está ligado e tente atualizar.';
            cards.append(aviso);
            $('summaryPeriod').textContent = 'Servidor indisponível';
        } finally {
            if (button) { button.disabled = false; button.textContent = '↻ Atualizar'; }
        }
    }

    document.addEventListener('DOMContentLoaded', () => {
        const button = $('refreshSummary');
        if (button) button.addEventListener('click', atualizarResumo);
        atualizarResumo();
        // Atualiza as métricas automaticamente enquanto o módulo estiver aberto.
        window.setInterval(atualizarResumo, 60000);
    });
})();