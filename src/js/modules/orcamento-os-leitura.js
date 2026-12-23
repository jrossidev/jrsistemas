/* Leitura local e revisão do rascunho de orçamento. */
(() => {
  let precisaRevisao = rows.length > 0;
  const botaoCriar = $('createOS');
  const criarOrdem = botaoCriar.onclick;
  const rotuloInicial = botaoCriar.textContent;
  const mensagemConfirmacao = 'Clique novamente em Criar O.S. para confirmar a revisão.';
  let confirmacaoAte = 0;
  let temporizador = null;
  let enviando = false;
  $('status').setAttribute('role', 'status');
  $('status').setAttribute('aria-live', 'polite');

  function cancelarConfirmacao() {
    if (temporizador) clearTimeout(temporizador);
    temporizador = null;
    confirmacaoAte = 0;
    botaoCriar.textContent = rotuloInicial;
    if ($('status').textContent === mensagemConfirmacao) {
      $('status').textContent = '';
    }
  }

  function definirRevisao(necessaria) {
    precisaRevisao = necessaria;
    cancelarConfirmacao();
  }
  definirRevisao(precisaRevisao);
  $('items').addEventListener('input', () => definirRevisao(true));
  $('items').addEventListener('click', evento => {
    if (evento.target.closest('button')) definirRevisao(true);
  }, true);
  $('add').addEventListener('click', () => definirRevisao(true));
  for (const id of ['plate', 'supplier', 'km', 'classification', 'due', 'notes']) {
    $(id).addEventListener('input', () => definirRevisao(true));
  }

  $('read').onclick = async () => {
    const arquivo = $('files').files[0];
    const texto = $('sourceText').value.trim();
    if (!arquivo && !texto) {
      $('readStatus').textContent = 'Selecione um arquivo ou cole o texto.';
      $('readStatus').className = 'status warning';
      return;
    }
    const origemLocal = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)
      && ['http:', 'https:'].includes(window.location.protocol);
    if (!origemLocal) {
      $('readStatus').textContent = 'Abra esta tela pelo servidor local para manter o orçamento neste computador.';
      $('readStatus').className = 'status warning';
      return;
    }
    const dados = new FormData();
    if (arquivo) dados.append('file', arquivo);
    else dados.append('text', texto);
    $('read').disabled = true;
    $('readStatus').textContent = 'Lendo orçamento localmente…';
    $('readStatus').className = 'status';
    try {
      const resposta = await fetch(`${window.location.origin}/api/maintenance/parse-quote`, {
        method: 'POST', headers: window.APP_CONFIG?.authHeaders?.() || {}, body: dados
      });
      const resultado = await resposta.json();
      if (!resposta.ok) throw new Error(resultado.mensagem || 'Não consegui ler o orçamento.');
      const q = resultado.quote;
      $('plate').value = q.plate || '';
      $('supplier').value = q.supplier || '';
      $('km').value = q.km || '';
      $('due').value = defaultDue();
      rows = q.items || [];
      render();
      definirRevisao(q.needs_review || !rows.length);
      const avisos = (q.warnings || []).join('\n');
      const total = q.total_informado ? ` Total informado R$ ${fmt(q.total)}.` : '';
      $('readStatus').textContent = `${rows.length} item(ns). Confiança ${Math.round(q.confidence * 100)}%.${total}` +
        (avisos ? `\n${avisos}\nConfira os dados antes de criar a O.S.` : '\nConfira os dados antes de criar a O.S.');
      $('readStatus').className = 'status ' + (precisaRevisao ? 'warning' : 'ok');
    } catch (erro) {
      $('readStatus').textContent = erro.message;
      $('readStatus').className = 'status warning';
    } finally {
      $('read').disabled = false;
    }
  };

  botaoCriar.onclick = async evento => {
    if (enviando) return;
    const numeroValido = valor => /^\d+(?:[.,]\d+)?$|^\d{1,3}(?:\.\d{3})+,\d{2}$/.test(String(valor ?? '').trim());
    if (rows.some(item => !String(item.name || '').trim() || !numeroValido(item.qty) ||
      Number(String(item.qty).replace(',', '.')) <= 0 || !numeroValido(item.price))) {
      evento.preventDefault();
      cancelarConfirmacao();
      $('status').textContent = 'Complete a descrição, a quantidade e o valor unitário de cada item.';
      $('status').className = 'status warning';
      return;
    }
    if (precisaRevisao && Date.now() > confirmacaoAte) {
      evento.preventDefault();
      cancelarConfirmacao();
      confirmacaoAte = Date.now() + 2500;
      botaoCriar.textContent = 'Confirmar criação da O.S.';
      $('status').textContent = mensagemConfirmacao;
      $('status').className = 'status warning';
      temporizador = setTimeout(cancelarConfirmacao, 2500);
      return;
    }
    cancelarConfirmacao();
    enviando = true;
    botaoCriar.disabled = true;
    try {
      await criarOrdem.call(botaoCriar, evento);
    } finally {
      enviando = false;
      botaoCriar.disabled = false;
      botaoCriar.textContent = rotuloInicial;
    }
  };
})();
