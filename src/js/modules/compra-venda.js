(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const form = $('vendaForm');
  const tipo = $('tipoContrato');
  const avarias = $('avariasFieldset');
  const btn = $('btnGerar');
  const notice = $('moduleNotice');
  const noticeConfirm = $('moduleNoticeConfirm');

  if (notice && noticeConfirm) {
    const closeNotice = () => {
      notice.classList.add('is-closing');
      notice.style.display = 'none';
    };
    noticeConfirm.addEventListener('click', closeNotice);
    notice.addEventListener('click', event => {
      if (event.target === notice) closeNotice();
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && notice.style.display !== 'none') closeNotice();
    });
    noticeConfirm.focus();
  }

  const val = id => ($(id)?.value || '').trim();
  const moeda = value => value ? `R$ ${value}` : 'não informado';
  const dataBR = value => {
    if (!value) return '';
    const [year, month, day] = value.split('-');
    return `${day}/${month}/${year}`;
  };

  $('dataContrato').value = new Date().toISOString().slice(0, 10);

  tipo.addEventListener('change', () => {
    const isAditivo = tipo.value === 'aditivo';
    avarias.hidden = !isAditivo;
    $('descricaoAvarias').required = isAditivo;
  });

  function dados() {
    return {
      modalidade: tipo.value,
      cidade: val('cidadeContrato'),
      data: dataBR(val('dataContrato')),
      vendedor: {
        nome: val('vendedorNome'), doc: val('vendedorDoc'), rg: val('vendedorRg'),
        end: val('vendedorEndereco'), contato: val('vendedorContato')
      },
      comprador: {
        nome: val('compradorNome'), doc: val('compradorDoc'), rg: val('compradorRg'),
        nasc: dataBR(val('compradorNascimento')), tel: val('compradorTelefone'),
        email: val('compradorEmail'), end: val('compradorEndereco')
      },
      veiculo: {
        modelo: val('veiculoModelo'), af: val('veiculoAnoFab'), am: val('veiculoAnoMod'),
        placa: val('veiculoPlaca').toUpperCase(), renavam: val('veiculoRenavam'),
        chassi: val('veiculoChassi'), cor: val('veiculoCor'), km: val('veiculoKm'),
        comb: val('veiculoCombustivel')
      },
      preco: val('precoTotal'), forma: val('formaPagamento'), entrada: val('entrada'),
      saldo: val('saldo'), pagamento: val('detalhesPagamento'),
      transferencia: val('prazoTransferencia') || '30 dias', foro: val('foro'),
      obs: val('observacoes'), danos: val('descricaoAvarias'), csv: val('laudoCsv'),
      ciencia: val('cienciaComprador'), principal: val('contratoPrincipal'),
      terceiro: val('terceiroInterveniente')
    };
  }

  function gerar() {
    if (!form.reportValidity()) return;
    if (!window.jspdf?.jsPDF) {
      alert('Não foi possível carregar o gerador de PDF. Atualize a página e tente novamente.');
      return;
    }

    const d = dados();
    const { jsPDF } = window.jspdf;
    const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
    const PAGE_W = 210;
    const margin = 20;
    const width = PAGE_W - margin * 2;
    const bottom = 280;
    let y = 20;

    // Documento propositalmente monocromático: sem logotipo, faixas, caixas ou rodapé comercial.
    const black = [0, 0, 0];
    const setText = (style = 'normal', size = 9.5) => {
      pdf.setFont('helvetica', style);
      pdf.setFontSize(size);
      pdf.setTextColor(...black);
    };
    const addPage = () => {
      pdf.addPage();
      y = 20;
    };
    const ensure = height => {
      if (y + height > bottom) addPage();
    };

    // Permite destacar apenas os termos importantes em negrito, como no contrato de referência.
    const richParagraph = (segments, options = {}) => {
      const size = options.size ?? 9.5;
      const lineH = options.lineH ?? 4.35;
      const indent = options.indent ?? 0;
      const maxWidth = width - indent;
      let line = [];
      let lineWidth = 0;

      const flushLine = () => {
        if (!line.length) return;
        ensure(lineH);
        let x = margin + indent;
        line.forEach(part => {
          setText(part.bold ? 'bold' : 'normal', size);
          pdf.text(part.text, x, y);
          x += pdf.getTextWidth(part.text);
        });
        y += lineH;
        line = [];
        lineWidth = 0;
      };

      segments.forEach(segment => {
        const words = String(segment.text ?? '').match(/\S+/g) || [];
        words.forEach(word => {
          setText(segment.bold ? 'bold' : 'normal', size);
          const wordWidth = pdf.getTextWidth(word);
          const spaceWidth = line.length ? pdf.getTextWidth(' ') : 0;
          if (line.length && lineWidth + spaceWidth + wordWidth > maxWidth) flushLine();
          const separator = line.length ? ' ' : '';
          setText(segment.bold ? 'bold' : 'normal', size);
          const token = separator + word;
          line.push({ text: token, bold: !!segment.bold });
          lineWidth += pdf.getTextWidth(token);
        });
      });
      flushLine();
      y += options.after ?? 2;
    };

    const paragraph = (text, options = {}) => {
      richParagraph([{ text, bold: !!options.bold }], options);
    };

    const section = text => {
      ensure(8);
      y += 1.2;
      setText('bold', 10);
      pdf.text(text, margin, y);
      y += 5.4;
    };

    const drawVehicleTable = () => {
      const v = d.veiculo;
      const rows = [
        ['VEÍCULO', v.modelo],
        ['ANO DE FABRICAÇÃO', v.af],
        ['ANO / MODELO', v.am],
        ['COR', v.cor],
        ['PLACA', v.placa],
        ['CHASSI', v.chassi],
        ['RENAVAM', v.renavam],
        ['KM', v.km ? `${v.km} km` : ''],
        ['COMBUSTÍVEL', v.comb]
      ];
      const labelW = 45;
      rows.forEach(([label, value]) => {
        const shown = value || 'Não informado';
        setText('normal', 9.1);
        const valueLines = pdf.splitTextToSize(String(shown), width - labelW - 5);
        const rowH = Math.max(6.2, valueLines.length * 4.15 + 1.8);
        ensure(rowH);
        pdf.setDrawColor(...black);
        pdf.setLineWidth(0.22);
        pdf.rect(margin, y, width, rowH, 'S');
        pdf.line(margin + labelW, y, margin + labelW, y + rowH);
        setText('bold', 8.2);
        pdf.text(label, margin + 1.8, y + 4.15);
        setText('normal', 9.1);
        valueLines.forEach((line, index) => {
          pdf.text(line, margin + labelW + 2.2, y + 4.15 + index * 4.15);
        });
        y += rowH;
      });
      y += 2.5;
    };

    const drawPaymentItems = () => {
      if (!d.pagamento) return;
      const items = String(d.pagamento)
        .split(/\r?\n/)
        .map(item => item.replace(/^\s*(?:[•●▪*-]\s*|\d+[.)-]\s*)/, '').trim())
        .filter(Boolean);
      if (!items.length) return;

      paragraph('Detalhamento dos pagamentos:', { bold: true, size: 9.5, after: 1.2 });
      items.forEach(item => {
        setText('normal', 9.2);
        const lines = pdf.splitTextToSize(item, width - 9);
        const lineH = 4.25;
        ensure(lines.length * lineH + 2.5);
        pdf.setFillColor(...black);
        pdf.circle(margin + 2.2, y - 1.05, 0.55, 'F');
        setText('normal', 9.2);
        lines.forEach((line, index) => {
          pdf.text(line, margin + 7, y + index * lineH);
        });
        y += lines.length * lineH + 2.1;
      });
    };

    const drawSignatures = () => {
      // Assinaturas e testemunhas em campos independentes, sem caixas ou cores.
      const blockHeight = 52;
      ensure(blockHeight + 3);
      y += 4;

      const gap = 14;
      const colW = (width - gap) / 2;
      const leftX = margin;
      const rightX = margin + colW + gap;
      const lineEnd = x => x + colW;

      pdf.setDrawColor(...black);
      pdf.setLineWidth(0.25);

      // Vendedor e comprador — coluna esquerda.
      pdf.line(leftX, y + 8, lineEnd(leftX), y + 8);
      setText('bold', 8.7);
      pdf.text(d.vendedor.nome || 'VENDEDOR', leftX, y + 12.2);
      setText('normal', 8.2);
      pdf.text('VENDEDOR', leftX, y + 16.2);

      pdf.line(leftX, y + 31, lineEnd(leftX), y + 31);
      setText('bold', 8.7);
      pdf.text(d.comprador.nome || 'COMPRADOR', leftX, y + 35.2);
      setText('normal', 8.2);
      pdf.text('COMPRADOR', leftX, y + 39.2);

      // Duas testemunhas — campos individuais de assinatura, nome e CPF.
      const drawWitness = (x, top, number) => {
        pdf.line(x, top + 8, lineEnd(x), top + 8);
        setText('bold', 8.4);
        pdf.text(`TESTEMUNHA ${number}`, x, top + 12.2);
        setText('normal', 8.1);
        pdf.text('Nome: __________________________________', x, top + 17.1);
        pdf.text('CPF:    __________________________________', x, top + 22.0);
      };

      drawWitness(rightX, y, 1);
      drawWitness(rightX, y + 23, 2);
      y += blockHeight;
    };

    // PARTES — início direto do contrato, sem capa ou identificação comercial.
    setText('bold', 9.8);
    pdf.text('PARTES:', margin, y);
    y += 5.2;
    richParagraph([
      { text: 'VENDEDOR: ', bold: true },
      { text: d.vendedor.nome || 'não informado', bold: true },
      { text: `, inscrito(a) no CPF/CNPJ sob nº ${d.vendedor.doc || 'não informado'}, RG/IE ${d.vendedor.rg || 'não informado'}, com endereço em ${d.vendedor.end || 'não informado'}${d.vendedor.contato ? ', contato ' + d.vendedor.contato : ''}, denominado VENDEDOR.` }
    ]);
    richParagraph([
      { text: 'De outro lado, denominado ' },
      { text: 'COMPRADOR, ', bold: true },
      { text: d.comprador.nome || 'não informado', bold: true },
      { text: `, inscrito(a) no CPF/CNPJ sob nº ${d.comprador.doc || 'não informado'}, RG/IE ${d.comprador.rg || 'não informado'}${d.comprador.nasc ? ', nascido(a) em ' + d.comprador.nasc : ''}, residente/sediado(a) em ${d.comprador.end || 'não informado'}${d.comprador.tel ? ', telefone ' + d.comprador.tel : ''}${d.comprador.email ? ', e-mail ' + d.comprador.email : ''}, denominado COMPRADOR.` }
    ]);
    paragraph('Têm entre si, de maneira justa e acordada, o presente CONTRATO PARTICULAR DE COMPRA E VENDA DE VEÍCULO/AUTOMÓVEL USADO, ficando desde já aceito pelas cláusulas abaixo descritas.', { after: 2.2 });

    // CLÁUSULA 1ª — OBJETO E IDENTIFICAÇÃO DO VEÍCULO
    section('Cláusula 1ª - Do Objeto do Contrato');
    paragraph('O presente tem como OBJETO o veículo/automóvel com as características e nas seguintes condições acordadas:', { after: 1.4 });
    drawVehicleTable();
    paragraph('O comprador declara que teve oportunidade de examinar o veículo e seus documentos, realizar vistoria e solicitar avaliação técnica independente, sem prejuízo dos direitos que a legislação assegura.');

    // CLÁUSULA 2ª — RESPONSABILIDADES DO VENDEDOR
    section('Cláusula 2ª - Das Responsabilidades do Vendedor');
    paragraph('O VENDEDOR responderá pelos débitos, multas e encargos cujo fato gerador seja anterior à data da efetiva entrega, desde que comprovados e não informados/assumidos expressamente pelo COMPRADOR.');

    // CLÁUSULA 3ª — RESPONSABILIDADES DO COMPRADOR
    section('Cláusula 3ª - Das Responsabilidades do Comprador');
    paragraph('É dever do COMPRADOR verificar, até o momento da entrega do veículo/automóvel, se o mesmo se encontra nas condições negociadas. Após a posse direta, o COMPRADOR responderá pelos fatos geradores posteriores à entrega, observadas as regras legais e a comunicação da venda.');

    // CLÁUSULA 4ª — PREÇO E PAGAMENTO
    section('Cláusula 4ª - Do Preço e Forma de Pagamento');
    richParagraph([
      { text: 'O COMPRADOR concorda em realizar o pagamento do preço total de ' },
      { text: moeda(d.preco), bold: true },
      { text: `, por meio de ${d.forma || 'forma não informada'}.` }
    ]);
    if (d.entrada) richParagraph([{ text: 'Entrada: ', bold: true }, { text: moeda(d.entrada) }], { after: 1.2 });
    if (d.saldo) richParagraph([{ text: 'Saldo / parcelamento: ', bold: true }, { text: d.saldo }], { after: 1.2 });
    drawPaymentItems();
    paragraph('A quitação será reconhecida após a efetiva compensação/identificação dos valores. Eventual financiamento ou pagamento por terceiro observará as condições expressamente aprovadas pelas partes.');

    // CLÁUSULA 5ª — CONDIÇÕES DO CONTRATO
    if (d.modalidade === 'garantia') {
      section('Cláusula 5ª - Da Garantia e Conservação');
      paragraph('Além das garantias legais aplicáveis, o vendedor concede garantia contratual de 90 (noventa) dias, contados da entrega, limitada aos componentes internos do motor e do câmbio/caixa de transmissão, observadas as condições e exclusões válidas previstas neste instrumento.');
      paragraph('A garantia contratual não reduz nem substitui a garantia legal eventualmente aplicável, inclusive quanto a outros vícios e prazos previstos no Código de Defesa do Consumidor. O comprador deverá comunicar prontamente eventual defeito, disponibilizar o veículo para diagnóstico e não autorizar reparos cobertos sem prévia comunicação ao vendedor, ressalvadas situações urgentes e direitos legais.');
      paragraph('Não se incluem na cobertura contratual adicional danos decorrentes de mau uso comprovado, colisão posterior à entrega, uso inadequado, adulterações, modificações não autorizadas ou falta de manutenção conforme manual, sem prejuízo da análise do nexo causal e dos direitos legais do consumidor.');
    } else if (d.modalidade === 'repasse') {
      section('Cláusula 5ª - Das Condições Gerais do Contrato');
      paragraph('As partes registram que a negociação é realizada na modalidade de repasse/lojista, pelo preço e nas condições comerciais aqui descritos. O veículo é adquirido no estado de conservação e funcionamento em que se encontra, consideradas as condições aparentes e as ressalvas expressamente registradas neste instrumento e em eventual laudo, vistoria ou anexo assinado.');
      paragraph('O comprador declara que teve oportunidade de inspecionar o bem, realizar teste e avaliação por profissional de sua confiança, e que os apontamentos conhecidos foram considerados na formação do preço. Não há concessão de garantia contratual adicional voluntária pelo vendedor, sem que esta disposição represente renúncia a direitos ou exclusão de responsabilidades que sejam obrigatórios por lei, inclusive em eventual relação de consumo.');
    } else {
      section('Cláusula 5ª - Do Objeto do Aditivo');
      paragraph(`Este termo aditivo complementa o instrumento principal de compra e venda ${d.principal ? 'identificado como ' + d.principal : 'celebrado entre as partes'}, permanecendo ratificadas as demais cláusulas que não conflitarem com as disposições específicas abaixo.`);
      if (d.terceiro) paragraph(`TERCEIRO INTERVENIENTE: ${d.terceiro}. Sua participação e responsabilidade limitam-se às obrigações expressamente assumidas e assinadas neste instrumento.`);
      paragraph(`O comprador declara ter recebido informação clara e específica sobre as avarias conhecidas: ${d.danos}.`);
      paragraph(`Quanto a laudos, inspeções e regularização: ${d.csv || 'a situação deverá ser apurada e documentada antes da circulação/regularização, conforme exigências dos órgãos competentes.'}`);
      paragraph(`Declarações e documentos adicionais: ${d.ciencia || 'não informado'}.`);
      paragraph('Quando aplicável, o veículo poderá exigir inspeção técnica, emissão de Certificado de Segurança Veicular (CSV), avaliação por organismo competente acreditado e regularização perante o DETRAN, conforme classificação do dano e normas vigentes. A necessidade e o procedimento devem ser confirmados para este veículo específico.');
      paragraph('O comprador declara ciência das avarias descritas e dos riscos técnicos e econômicos relacionados a reparos, peças, estrutura, sistemas de segurança, inspeções, regularização e eventual restrição de circulação ou transferência. O preço foi negociado considerando as condições informadas. Esta ciência não exonera o vendedor de dolo, omissão de informação relevante, vícios não informados ou responsabilidades inderrogáveis por lei.');
      paragraph('A assunção de custos e providências pelo comprador limita-se às avarias e exigências expressamente informadas neste aditivo, não abrangendo defeitos ocultados, informações falsas ou obrigações legais atribuídas ao vendedor.');
    }
    if (d.obs) richParagraph([{ text: 'Observações adicionais: ', bold: true }, { text: d.obs }]);

    // CLÁUSULA 6ª — TRANSFERÊNCIA DA PROPRIEDADE
    section('Cláusula 6ª - Da Transferência da Propriedade');
    paragraph(`A formalização da transferência de propriedade do veículo será feita no prazo máximo de ${d.transferencia}, a partir da data da assinatura do contrato. O preço referido acima não inclui os custos inerentes a esta transferência.`);

    // CLÁUSULA 7ª — DISPOSIÇÕES FINAIS
    section('Cláusula 7ª - Das Disposições Finais');
    paragraph('O presente contrato passa a vigorar entre as partes a partir da assinatura do mesmo, as quais elegem foro da cidade de ' + (d.foro || d.cidade || 'domicílio legalmente competente') + ' para dirimirem quaisquer dúvidas provenientes da execução e cumprimento do mesmo. Os herdeiros ou sucessores das partes contratantes se obrigam desde já ao inteiro teor deste contrato.');
    richParagraph([
      { text: 'E, por estarem de pleno acordo, as partes assinam o presente CONTRATO DE COMPRA E VENDA DE VEÍCULO USADO, de forma irretratável e irrenunciável, ', bold: true },
      { text: 'em duas vias de igual teor e forma, juntamente com 2 (duas) testemunhas.' }
    ], { after: 1.5 });
    paragraph(`${d.cidade || '________________'} ${d.data || '____/____/________'}.`, { after: 1.5 });

    drawSignatures();

    // Numeração simples no canto superior direito, como no contrato de referência.
    const totalPages = pdf.getNumberOfPages();
    for (let pageNumber = 1; pageNumber <= totalPages; pageNumber++) {
      pdf.setPage(pageNumber);
      setText('normal', 8);
      pdf.text(String(pageNumber), PAGE_W - margin, 9, { align: 'right' });
    }

    pdf.setProperties({ title: 'Contrato Particular de Compra e Venda de Veículo' });
    const safePlate = (d.veiculo.placa || 'SEM-PLACA').replace(/[^A-Z0-9-]/g, '');
    pdf.save(`contrato_${d.modalidade}_${safePlate}.pdf`);
  }

  btn.addEventListener('click', () => {
    try {
      btn.disabled = true;
      gerar();
    } catch (error) {
      console.error(error);
      alert('Ocorreu um erro ao gerar o contrato. Confira os campos e tente novamente.');
    } finally {
      btn.disabled = false;
    }
  });
})();
