// Atalhos de produtividade compartilhados pelos módulos
(function () {
    // Ctrl/Cmd + Enter → gera o PDF da aba visível
    document.addEventListener('keydown', function (e) {
        if (!(e.key === 'Enter' && (e.ctrlKey || e.metaKey))) return;
        e.preventDefault();
        var alt = document.getElementById('tabAlternativo');
        var usaAlt = alt && !alt.hidden && typeof window.gerarPDFAlt === 'function';
        var fn = usaAlt ? window.gerarPDFAlt : window.gerarPDF;
        if (typeof fn === 'function') fn();
    });

    // Enter → próximo campo (como em formulário de sistema); não afeta botões/selects/textarea
    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Enter' || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing) return;
        var el = e.target;
        if (!el || el.tagName !== 'INPUT' || !/^(text|number|email|tel)$/.test(el.type)) return;
        var form = el.form || el.closest('form');
        if (!form) return;
        var campos = Array.prototype.filter.call(
            form.querySelectorAll('input:not([type=hidden]):not([type=radio]):not([type=checkbox]):not(:disabled), select:not(:disabled)'),
            function (c) { return c.offsetParent !== null; }
        );
        var i = campos.indexOf(el);
        if (i > -1 && i < campos.length - 1) {
            e.preventDefault();
            campos[i + 1].focus();
            if (campos[i + 1].select) campos[i + 1].select();
        }
    });
})();
