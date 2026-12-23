// Rascunho automático (localStorage) para proposta, contrato Unicampo e contrato PF/PJ.
// - Salva sozinho enquanto você digita (com pequeno atraso) e restaura ao reabrir o módulo.
// - Um rascunho por módulo; expira em 7 dias.
// - Nunca salva campos de senha. Para excluir outro campo, use o atributo data-no-draft.
(function () {
    'use strict';

    var TTL_MS = 7 * 24 * 60 * 60 * 1000;
    var ATRASO_MS = 600;
    var VERSAO = 1;

    var pagina = (location.pathname.split('/').pop() || '').replace(/\.html?$/, '') || 'modulo';
    var CHAVE = 'jrsistemas:rascunho:' + pagina;

    var restaurando = false;
    var pronto = false;
    var sujo = false;
    var descartado = false;
    var timer = null;
    var barra = null;
    var texto = null;

    // ---------- armazenamento (pode falhar em modo privado / cota cheia) ----------
    function ler() {
        try {
            var bruto = localStorage.getItem(CHAVE);
            if (!bruto) return null;
            var d = JSON.parse(bruto);
            if (!d || d.v !== VERSAO || !d.t || Date.now() - d.t > TTL_MS) {
                localStorage.removeItem(CHAVE);
                return null;
            }
            return d;
        } catch (e) {
            return null;
        }
    }

    function gravar(dados) {
        try {
            localStorage.setItem(CHAVE, JSON.stringify(dados));
            return true;
        } catch (e) {
            return false;
        }
    }

    function apagar() {
        try { localStorage.removeItem(CHAVE); } catch (e) { /* ignora */ }
    }

    // ---------- coleta ----------
    var TIPOS_IGNORADOS = /^(password|file|hidden|button|submit|reset|image)$/;

    function camposDoFormulario() {
        return Array.prototype.filter.call(
            document.querySelectorAll('input, select, textarea'),
            function (el) {
                if (el.hasAttribute('data-no-draft')) return false;
                if (TIPOS_IGNORADOS.test(el.type)) return false;
                if (el.type === 'radio') return !!el.name;
                return !!el.id;
            }
        );
    }

    function editaveisSoltos() {
        var tabela = document.getElementById('vehicle-table-body');
        return Array.prototype.filter.call(
            document.querySelectorAll('[contenteditable="true"]'),
            function (el) {
                if (el.id === 'data-proposta') return false; // a data da proposta é sempre a de hoje
                if (tabela && tabela.contains(el)) return false;
                return true;
            }
        );
    }

    function coletar() {
        var dados = { v: VERSAO, t: Date.now(), campos: {}, radios: {}, editaveis: null, tabela: null, condicoesVisivel: null };

        camposDoFormulario().forEach(function (el) {
            if (el.type === 'radio') {
                if (el.checked) dados.radios[el.name] = el.value;
            } else if (el.type === 'checkbox') {
                dados.campos[el.id] = !!el.checked;
            } else {
                dados.campos[el.id] = el.value;
            }
        });

        var soltos = editaveisSoltos();
        if (soltos.length) {
            dados.editaveis = soltos.map(function (el) { return el.innerText; });
        }

        var tbody = document.getElementById('vehicle-table-body');
        if (tbody) {
            dados.tabela = Array.prototype.map.call(tbody.rows, function (tr) {
                return Array.prototype.map.call(tr.querySelectorAll('span[contenteditable]'), function (s) {
                    return s.innerText;
                });
            });
        }

        var cond = document.getElementById('additional-conditions-section');
        if (cond) dados.condicoesVisivel = cond.style.display !== 'none';

        return dados;
    }

    // ---------- restauração ----------
    function disparar(el, tipo) {
        el.dispatchEvent(new Event(tipo, { bubbles: true }));
    }

    function restaurar(d) {
        restaurando = true;
        try {
            // Campos de formulário (inputs, selects, textareas, checkboxes)
            camposDoFormulario().forEach(function (el) {
                if (el.type === 'radio') return;
                if (!Object.prototype.hasOwnProperty.call(d.campos, el.id)) return;
                if (el.type === 'checkbox') {
                    el.checked = !!d.campos[el.id];
                    disparar(el, 'change');
                } else {
                    el.value = d.campos[el.id];
                    disparar(el, 'input'); // reaplica máscaras
                    disparar(el, 'change');
                }
            });

            // Radios
            Object.keys(d.radios || {}).forEach(function (nome) {
                var alvo = Array.prototype.filter.call(
                    document.querySelectorAll('input[type="radio"]'),
                    function (r) { return r.name === nome && r.value === d.radios[nome]; }
                )[0];
                if (alvo) {
                    alvo.checked = true;
                    disparar(alvo, 'change');
                }
            });

            // Textos editáveis soltos (só se a estrutura da página não mudou)
            var soltos = editaveisSoltos();
            if (d.editaveis && d.editaveis.length === soltos.length) {
                soltos.forEach(function (el, i) { el.innerText = d.editaveis[i]; });
            }

            // Tabela de veículos da proposta
            var tbody = document.getElementById('vehicle-table-body');
            if (tbody && d.tabela && d.tabela.length && typeof window.addVehicleRow === 'function') {
                while (tbody.rows.length < d.tabela.length) window.addVehicleRow();
                while (tbody.rows.length > d.tabela.length) tbody.deleteRow(tbody.rows.length - 1);
                d.tabela.forEach(function (celulas, i) {
                    var spans = tbody.rows[i].querySelectorAll('span[contenteditable]');
                    if (spans.length !== celulas.length) return;
                    celulas.forEach(function (valor, j) { spans[j].innerText = valor; });
                });
            }

            var cond = document.getElementById('additional-conditions-section');
            if (cond && d.condicoesVisivel !== null) {
                cond.style.display = d.condicoesVisivel ? 'block' : 'none';
            }
        } finally {
            restaurando = false;
        }
    }

    // ---------- interface ----------
    function hora(ts) {
        var d = new Date(ts);
        return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) + ' às ' +
            d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    }

    function criarBarra() {
        if (barra) return;

        var estilo = document.createElement('style');
        estilo.textContent =
            '#jrs-rascunho{position:fixed;top:10px;right:10px;z-index:9999;display:flex;align-items:center;gap:8px;' +
            'padding:6px 8px 6px 12px;border-radius:999px;background:#fff;color:#334155;font:500 12px/1.2 Inter,system-ui,sans-serif;' +
            'box-shadow:0 2px 10px rgba(0,0,0,.15);border:1px solid #e2e8f0;opacity:0;pointer-events:none;transition:opacity .2s}' +
            '#jrs-rascunho.visivel{opacity:1;pointer-events:auto}' +
            '#jrs-rascunho button{border:0;background:#f1f5f9;color:#b91c1c;border-radius:999px;padding:4px 10px;font:600 12px Inter,system-ui,sans-serif;cursor:pointer}' +
            '#jrs-rascunho button:hover{background:#fee2e2}' +
            '@media print{#jrs-rascunho{display:none!important}}';
        document.head.appendChild(estilo);

        barra = document.createElement('div');
        barra.id = 'jrs-rascunho';
        barra.className = 'no-print';
        barra.setAttribute('data-html2canvas-ignore', 'true');
        barra.setAttribute('role', 'status');
        barra.setAttribute('aria-live', 'polite');

        texto = document.createElement('span');
        var botao = document.createElement('button');
        botao.type = 'button';
        botao.textContent = 'Limpar rascunho';
        botao.addEventListener('click', function () {
            if (!window.confirm('Apagar o rascunho e voltar o formulário ao estado original?')) return;
            descartado = true;
            clearTimeout(timer);
            apagar();
            location.reload();
        });

        barra.appendChild(texto);
        barra.appendChild(botao);
        document.body.appendChild(barra);
    }

    function mostrar(msg) {
        criarBarra();
        texto.textContent = msg;
        barra.classList.add('visivel');
    }

    // ---------- salvamento ----------
    function salvarAgora() {
        clearTimeout(timer);
        timer = null;
        if (!pronto || descartado || !sujo) return;
        sujo = false;
        var dados = coletar();
        if (gravar(dados)) {
            mostrar('💾 Rascunho salvo às ' + new Date(dados.t).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }));
        } else {
            mostrar('⚠️ Não foi possível salvar o rascunho neste navegador');
        }
    }

    function agendar() {
        if (!pronto || restaurando || descartado) return;
        sujo = true;
        clearTimeout(timer);
        timer = setTimeout(salvarAgora, ATRASO_MS);
    }

    function iniciar() {
        var salvo = ler();
        if (salvo) {
            restaurar(salvo);
            mostrar('♻️ Rascunho de ' + hora(salvo.t) + ' restaurado');
        }
        pronto = true;

        document.addEventListener('input', agendar, true);
        document.addEventListener('change', agendar, true);

        // Adicionar/remover linha da tabela de veículos
        var tbody = document.getElementById('vehicle-table-body');
        if (tbody && window.MutationObserver) {
            new MutationObserver(agendar).observe(tbody, { childList: true });
        }
        // Mostrar/ocultar condições adicionais
        var cond = document.getElementById('additional-conditions-section');
        if (cond && window.MutationObserver) {
            new MutationObserver(agendar).observe(cond, { attributes: true, attributeFilter: ['style'] });
        }

        // Não perder o último trecho digitado se a aba for fechada
        window.addEventListener('pagehide', salvarAgora);
        document.addEventListener('visibilitychange', function () {
            if (document.visibilityState === 'hidden') salvarAgora();
        });
    }

    // Os módulos inicializam no evento "load"; restauramos depois deles.
    if (document.readyState === 'complete') {
        setTimeout(iniciar, 0);
    } else {
        window.addEventListener('load', function () { setTimeout(iniciar, 0); });
    }
})();
