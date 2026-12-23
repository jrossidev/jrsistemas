// Exibe o comunicado em todas as aberturas/recarregamentos do JR Sistemas.
(() => {
    const notice = document.getElementById('testNotice');
    const confirm = document.getElementById('testNoticeConfirm');
    if (!notice || !confirm) return;
    confirm.addEventListener('click', () => { notice.style.display = 'none'; });
    confirm.focus();
})();
