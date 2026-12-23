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
});

render();
