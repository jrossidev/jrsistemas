/* Exibe a sugestão de associação retornada pelo catálogo completo do USES. */
const renderItensSemCatalogo = render;
render = function renderItensComCatalogo() {
    renderItensSemCatalogo();

    document.querySelectorAll('#items .line').forEach((line, index) => {
        const row = rows[index] || {};
        let badge = line.querySelector('.catalog-match');
        if (!badge) {
            badge = document.createElement('small');
            badge.className = 'catalog-match';
            line.querySelector('.desc')?.appendChild(badge);
        }

        const match = row.catalog_match;
        if (match) {
            badge.className = ['mao_de_obra_generica', 'aproximado', 'ia'].includes(match.method)
                ? 'catalog-match needs-review' : 'catalog-match matched';
            badge.textContent = `Sugestão USES #${match.code} · ${match.description} · ${Math.round((match.score || 0) * 100)}%`;
            if (row.name !== match.description) {
                const usar = document.createElement('button');
                usar.type = 'button';
                usar.className = 'catalog-use';
                usar.textContent = 'Usar sugestão';
                usar.addEventListener('click', event => {
                    event.preventDefault();
                    row.source_name = row.source_name || row.name;
                    if (match.method === 'mao_de_obra_generica') {
                        const notas = document.getElementById('notes');
                        const detalhe = `Serviço: ${row.source_name}`;
                        if (notas && !notas.value.includes(detalhe)) {
                            notas.value = [notas.value.trim(), detalhe].filter(Boolean).join('\n');
                        }
                    }
                    row.name = match.description;
                    render();
                });
                badge.appendChild(usar);
            }
            if (row.source_name) badge.append(` · Original: ${row.source_name}`);
        } else {
            badge.className = 'catalog-match needs-review';
            badge.textContent = 'Sem associação segura no catálogo. Confira a descrição antes de criar a O.S.';
        }
    });
};

const styleCatalogMatch = document.createElement('style');
styleCatalogMatch.textContent = `
    .catalog-match { display: block; margin-top: 6px; font-size: 11px; font-weight: 500; line-height: 1.35; }
    .catalog-match.matched { color: #087443; }
    .catalog-match.needs-review { color: #9a5b00; }
    .catalog-use { margin-left: 8px; padding: 3px 7px; border: 1px solid #b7c8df; border-radius: 5px; background: #eef4ff; color: #1e3a5f; cursor: pointer; }
`;
document.head.appendChild(styleCatalogMatch);

document.getElementById('items')?.addEventListener('input', event => {
    if (event.target?.dataset?.k !== 'name') return;
    const row = rows[Number(event.target.dataset.i)];
    if (row) row.catalog_match = null;
    const badge = event.target.closest('.line')?.querySelector('.catalog-match');
    if (badge) {
        badge.className = 'catalog-match needs-review';
        badge.textContent = 'Descrição alterada; a associação será refeita antes de criar a O.S.';
    }
    agendarBuscaCatalogo(event.target.value);
});

let timerFornecedor = null;
let timerCatalogo = null;

function apiBase() {
    return (window.APP_CONFIG && window.APP_CONFIG.API_BASE_URL) || '';
}

function authHdrs() {
    return (window.APP_CONFIG && window.APP_CONFIG.authHeaders && window.APP_CONFIG.authHeaders()) || {};
}

async function buscarFornecedores(q) {
    const lista = document.getElementById('fornecedoresList');
    const st = document.getElementById('supplierStatus');
    if (!lista || !apiBase()) return;
    try {
        const r = await fetch(`${apiBase()}/api/maintenance/fornecedores?q=${encodeURIComponent(q || '')}`, { headers: authHdrs() });
        if (!r.ok) return;
        const d = await r.json();
        const items = d.items || [];
        lista.replaceChildren(...items.map(it => {
            const o = document.createElement('option');
            o.value = `${it.codigo} - ${it.nome}`;
            if (it.municipio_uf) o.label = `${it.nome} (${it.municipio_uf})`;
            return o;
        }));
        if (!st) return;
        if (!(q || '').trim()) {
            st.textContent = '';
            return;
        }
        if (items.length === 1) {
            st.style.color = '#087443';
            st.textContent = `✓ USES #${items[0].codigo} · ${items[0].nome}${items[0].municipio_uf ? ' (' + items[0].municipio_uf + ')' : ''}`;
        } else if (items.length > 1) {
            st.style.color = '#9a5b00';
            st.textContent = `${items.length} fornecedores encontrados — escolha um da lista.`;
        } else {
            st.style.color = '#9a5b00';
            st.textContent = 'Não achei no CSV local; o robô vai tentar buscar direto no USES.';
        }
    } catch (_) {
        // Silencioso se o servidor local estiver offline
    }
}

async function buscarCatalogo(q) {
    const lista = document.getElementById('catalogoList');
    if (!lista || !apiBase()) return;
    const texto = (q || '').trim();
    if (texto.length < 2) return;
    try {
        const r = await fetch(`${apiBase()}/api/maintenance/catalogo?q=${encodeURIComponent(texto)}`, { headers: authHdrs() });
        if (!r.ok) return;
        const d = await r.json();
        const items = d.items || [];
        lista.replaceChildren(...items.map(it => {
            const o = document.createElement('option');
            o.value = it.description;
            o.label = `#${it.code} · ${it.type}`;
            return o;
        }));
    } catch (_) {
        // Silencioso se o servidor local estiver offline
    }
}

function agendarBuscaCatalogo(q) {
    clearTimeout(timerCatalogo);
    timerCatalogo = setTimeout(() => buscarCatalogo(q), 250);
}

const supplierInput = document.getElementById('supplier');
if (supplierInput) {
    supplierInput.addEventListener('input', () => {
        clearTimeout(timerFornecedor);
        timerFornecedor = setTimeout(() => buscarFornecedores(supplierInput.value), 250);
    });
    supplierInput.addEventListener('change', () => buscarFornecedores(supplierInput.value));
    supplierInput.addEventListener('focus', () => {
        if (supplierInput.value.trim()) buscarFornecedores(supplierInput.value);
    });
}

render();
