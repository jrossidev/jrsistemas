// ===== Bloco 1 do módulo contrato =====
// ==================== CACHE DE ELEMENTOS ====================
    const $ = id => document.getElementById(id);
    const elements = {
        form: $('contratoForm'),
        modeloVeiculo: $('modelo_veiculo'),
        placaVeiculo: $('placa_veiculo'),
        nomeCondutor: $('nome_condutor'),
        cpfCondutor: $('cpf_condutor'),
        rgCondutor: $('rg_condutor'),
        cepCondutor: $('cep_condutor'),
        enderecoCondutor: $('endereco_condutor'),
        bairroCondutor: $('bairro_condutor'),
        cidadeCondutor: $('cidade_condutor'),
        telefoneCondutor: $('telefone_condutor'),
        emailCondutor: $('email_condutor'),
        anoVeiculo: $('ano_veiculo'),
        chassiVeiculo: $('chassi_veiculo'),
        renaVeiculo: $('renavam_veiculo'),
        inicioContrato: $('inicio_contrato'),
        fimContrato: $('fim_contrato'),
        valorMensal: $('valor_mensal'),
        multaPages: () => document.querySelector('input[name="multaPages"]:checked'),
        multaPagesGroup: $('multaPagesGroup'),
        checkMultaBranco: $('checkMultaBranco'),
        checkInformativoUnicampo: $('checkInformativoUnicampo'),
        informativoUnicampoCard: $('informativoUnicampoCard'),
        btnConfig: $('btnConfig'),
        btnGerarPDF: $('btnGerarPDF'),
        alertContainer: $('alertContainer')
    };


    // ==================== UTILIDADES ====================
    const showAlert = (message, type = 'error') => {
        const alertDiv = document.createElement('div');
        alertDiv.className = `alert show ${type}`;
        alertDiv.textContent = message;
        elements.alertContainer.innerHTML = '';
        elements.alertContainer.appendChild(alertDiv);
        setTimeout(() => alertDiv.remove(), 5000);
    };

    const showFieldError = (fieldId, message) => {
        const input = $(fieldId);
        const errorEl = $(`err-${fieldId}`);
        if (input) {
            input.classList.add('error');
            if (errorEl) {
                errorEl.textContent = message;
                errorEl.classList.add('show');
            }
        }
    };

    const clearFieldError = (fieldId) => {
        const input = $(fieldId);
        const errorEl = $(`err-${fieldId}`);
        if (input) {
            input.classList.remove('error');
            if (errorEl) {
                errorEl.classList.remove('show');
                errorEl.textContent = '';
            }
        }
    };

    // ==================== MÁSCARAS GENÉRICAS ====================
    const masks = {
        valor: (e) => {
            let v = e.target.value.replace(/\D/g, '');
            if (v === '') { e.target.value = ''; return; }
            v = (v / 100).toFixed(2) + '';
            v = v.replace(".", ",");
            v = v.replace(/(\d)(?=(\d{3})+(?!\d))/g, "$1.");
            e.target.value = v;
        },

        data: (e) => {
            let v = e.target.value.replace(/\D/g, '');
            if (v.length > 2) v = v.substring(0, 2) + '/' + v.substring(2);
            if (v.length > 5) v = v.substring(0, 5) + '/' + v.substring(5, 9);
            e.target.value = v;
        },

        cpf: (e) => {
            let v = e.target.value.replace(/\D/g, '').substring(0, 11);
            v = v.replace(/(\d{3})(\d)/, '$1.$2');
            v = v.replace(/(\d{3})\.(\d{3})(\d)/, '$1.$2.$3');
            v = v.replace(/(\d{3})\.(\d{3})\.(\d{3})(\d{1,2})/, '$1.$2.$3-$4');
            e.target.value = v;
        },

        cep: (e) => {
            const v = e.target.value.replace(/\D/g, '').replace(/^(\d{5})(\d)/, '$1-$2');
            e.target.value = v;
        },

        telefone: (e) => {
            let v = e.target.value.replace(/\D/g, "");
            v = v.substring(0, 11); 
            v = v.replace(/^(\d{2})(\d)/g, "($1) $2"); 
            v = v.replace(/(\d)(\d{4})$/, "$1-$2");    
            e.target.value = v;
        }
    };

    // ==================== BUSCA DE CEP ====================
    const buscaCep = async (e) => {
        const cep = e.target.value.replace(/\D/g, '');
        if (cep.length !== 8) return;

        try {
            const response = await fetch(`https://viacep.com.br/ws/${cep}/json/`);
            if (!response.ok) throw new Error('Erro na requisição');
            
            const data = await response.json();
            if (data.erro) {
                showAlert('CEP não encontrado', 'error');
                return;
            }

            elements.enderecoCondutor.value = data.logradouro || '';
            elements.bairroCondutor.value = data.bairro || '';
            elements.cidadeCondutor.value = `${data.localidade || ''} / ${data.uf || ''}`;
        } catch (error) {
            console.error('Erro ao buscar CEP:', error);
            showAlert('Erro ao buscar CEP. Verifique sua conexão.', 'error');
        }
    };

    const setHoje = () => {
        const hoje = new Date();
        const dia = String(hoje.getDate()).padStart(2, '0');
        const mes = String(hoje.getMonth() + 1).padStart(2, '0');
        const ano = hoje.getFullYear();
        elements.inicioContrato.value = `${dia}/${mes}/${ano}`;
    };

    // ==================== VALIDAÇÃO ====================
    const validateForm = () => {
        let isValid = true;

        ['modelo_veiculo', 'placa_veiculo', 'nome_condutor'].forEach(field => clearFieldError(field));

        if (!elements.placaVeiculo.value.trim()) {
            showFieldError('placa_veiculo', 'Placa é obrigatória');
            isValid = false;
        }

        if (!elements.nomeCondutor.value.trim()) {
            showFieldError('nome_condutor', 'Nome do condutor é obrigatório');
            isValid = false;
        }

        if (!elements.modeloVeiculo.value.trim()) {
            showFieldError('modelo_veiculo', 'Modelo do veículo é obrigatório');
            isValid = false;
        }

        return isValid;
    };

    // ==================== PREENCHIMENTO AUTOMÁTICO ====================
    // Sugestões aparecem diretamente nos campos de condutor e placa. Não há tela
    // separada de busca: basta começar a digitar e escolher o registro sugerido.
    function preencherPessoa(p) {
        const mapa = { nome_condutor:'name', cpf_condutor:'cpf', rg_condutor:'rg', cep_condutor:'cep', endereco_condutor:'address', bairro_condutor:'neighborhood', cidade_condutor:'city', telefone_condutor:'phone', email_condutor:'email' };
        Object.entries(mapa).forEach(([id,chave]) => { if ($(id) && p[chave] != null) $(id).value = p[chave]; });
    }
    function preencherVeiculo(v) {
        const mapa = { placa_veiculo:'plate', modelo_veiculo:'model', ano_veiculo:'year', chassi_veiculo:'chassis', renavam_veiculo:'renavam' };
        Object.entries(mapa).forEach(([id,chave]) => { if ($(id) && v[chave] != null) $(id).value = v[chave]; });
    }
    function configurarSugestoes(campoId, listaId, tipo) {
        const campo = $(campoId), lista = $(listaId);
        if (!campo || !lista || !window.JRS_API) return;
        let timer = null;
        let registros = [];
        campo.addEventListener('input', () => {
            clearTimeout(timer);
            const termo = campo.value.trim();
            if (termo.length < 3) { lista.replaceChildren(); registros = []; return; }
            timer = setTimeout(async () => {
                try {
                    const dados = await window.JRS_API.apiJson('/api/registry/lookup?q=' + encodeURIComponent(termo));
                    registros = tipo === 'person' ? (dados.people || []) : (dados.vehicles || []);
                    lista.replaceChildren();
                    registros.forEach((registro, index) => {
                        const option = document.createElement('option');
                        option.value = tipo === 'person' ? registro.name : registro.plate;
                        option.label = tipo === 'person' ? `CPF ${registro.cpf || ''}` : `${registro.model || 'Veículo'} ${registro.year || ''}`;
                        option.dataset.index = String(index);
                        lista.appendChild(option);
                    });
                    const exato = registros.find(r => (tipo === 'person' ? r.name : r.plate).toLocaleLowerCase('pt-BR') === termo.toLocaleLowerCase('pt-BR'));
                    if (exato) tipo === 'person' ? preencherPessoa(exato) : preencherVeiculo(exato);
                } catch (erro) {
                    // Sem sessão autenticada do Robô/CRLV, o contrato continua utilizável;
                    // apenas as sugestões e a gravação compartilhada ficam indisponíveis.
                    if (erro.status !== 401) console.debug('Sugestões indisponíveis nesta sessão.');
                }
            }, 320);
        });
        campo.addEventListener('change', () => {
            const valor = campo.value.trim().toLocaleLowerCase('pt-BR');
            const escolhido = registros.find(r => (tipo === 'person' ? r.name : r.plate).toLocaleLowerCase('pt-BR') === valor);
            if (escolhido) tipo === 'person' ? preencherPessoa(escolhido) : preencherVeiculo(escolhido);
        });
    }

    // ==================== INICIALIZAÇÃO ====================
    window.addEventListener('load', () => {
        document.getElementById('headerLogo').src = logoBase64;
        configurarSugestoes('nome_condutor', 'sugestoesCondutores', 'person');
        configurarSugestoes('placa_veiculo', 'sugestoesVeiculos', 'vehicle');
        setHoje();

        // Adicionar listeners com event delegation
        elements.valorMensal.addEventListener('input', masks.valor);
        elements.inicioContrato.addEventListener('input', masks.data);
        elements.fimContrato.addEventListener('input', masks.data);
        elements.cpfCondutor.addEventListener('input', masks.cpf);
        elements.cepCondutor.addEventListener('input', masks.cep);
        elements.telefoneCondutor.addEventListener('input', masks.telefone);
        elements.cepCondutor.addEventListener('blur', buscaCep);

        [elements.placaVeiculo, elements.nomeCondutor, elements.modeloVeiculo].forEach(el => {
            el.addEventListener('input', (e) => clearFieldError(e.target.id));
        });

        // Liga/desliga o grupo de páginas de multa conforme o switch
        const toggleMultaPagesGroup = () => {
            const ativo = elements.checkMultaBranco.checked;
            elements.multaPagesGroup.style.opacity = ativo ? '1' : '0.4';
            elements.multaPagesGroup.querySelectorAll('input[name="multaPages"]').forEach(input => {
                input.disabled = !ativo;
            });
        };
        elements.checkMultaBranco.addEventListener('change', toggleMultaPagesGroup);
        toggleMultaPagesGroup();

        // Engrenagem: mostra/esconde o card "Informativo Unicampo"
        // (o informativo continua ligado por padrão, 2 vias, mesmo escondido)
        elements.btnConfig.addEventListener('click', () => {
            const abrir = elements.informativoUnicampoCard.hidden;
            elements.informativoUnicampoCard.hidden = !abrir;
            elements.btnConfig.classList.toggle('active', abrir);
        });
    });

    // ==================== GERAÇÃO DO PDF ====================
    async function gerarPDF() {
        if (!validateForm()) {
            showAlert('Por favor, preencha todos os campos obrigatórios.', 'error');
            return;
        }

        try {
            elements.btnGerarPDF.disabled = true;

            const { jsPDF } = window.jspdf;
            const doc = new jsPDF('p', 'mm', 'a4');

            const lineHeight = 6; 

            const data = {
                nome_condutor: elements.nomeCondutor.value,
                cpf_condutor: elements.cpfCondutor.value,
                rg_condutor: elements.rgCondutor.value,
                cep_condutor: elements.cepCondutor.value,
                endereco_condutor: elements.enderecoCondutor.value,
                bairro_condutor: elements.bairroCondutor.value,
                cidade_condutor: elements.cidadeCondutor.value,
                telefone_condutor: elements.telefoneCondutor.value,
                email_condutor: elements.emailCondutor.value,
                modelo_veiculo: elements.modeloVeiculo.value,
                ano_veiculo: elements.anoVeiculo.value,
                placa_veiculo: elements.placaVeiculo.value,
                chassi_veiculo: elements.chassiVeiculo.value,
                renavam_veiculo: elements.renaVeiculo.value,
                inicio_contrato: elements.inicioContrato.value,
                fim_contrato: elements.fimContrato.value,
                valor_contrato: elements.valorMensal.value || '0,00',
            };

            const margin = 20;
            const pageWidth = doc.internal.pageSize.getWidth();
            const pageHeight = doc.internal.pageSize.getHeight();
            const contentWidth = pageWidth - margin * 2;
            let y = 20;

            // --- Lógica para Data por Extenso ---
            let dataExtenso;
            if (data.inicio_contrato && data.inicio_contrato.length === 10) {
                const partes = data.inicio_contrato.split('/');
                const dia = partes[0];
                const mesIndex = parseInt(partes[1]) - 1;
                const ano = partes[2];
                const meses = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"];
                
                if (meses[mesIndex]) {
                    dataExtenso = `${dia} DE ${meses[mesIndex]} DE ${ano}`;
                } else {
                     const h = new Date();
                     dataExtenso = h.toLocaleDateString('pt-BR', { day: 'numeric', month: 'long', year: 'numeric' }).toUpperCase();
                }
            } else {
                const h = new Date();
                dataExtenso = h.toLocaleDateString('pt-BR', { day: 'numeric', month: 'long', year: 'numeric' }).toUpperCase();
            }
            // ------------------------------------

            const drawTableRow = (label, value) => {
                if (y > pageHeight - margin - 10) {
                    doc.addPage();
                    y = margin;
                }
                const rowHeight = 7;
                doc.setDrawColor(220, 220, 220);
                doc.rect(margin, y, contentWidth, rowHeight);
                doc.setFont("helvetica", "bold");
                doc.setFontSize(9);
                doc.text(label, margin + 2, y + 5);
                doc.setFont("helvetica", "normal");
                doc.setFontSize(9);
                doc.text(String(value || ""), margin + 45, y + 5);
                y += rowHeight;
            };

            // ===== PÁGINA 1: ANEXO UNICAMPO =====
            if (logoBase64 && logoBase64.startsWith("data:image")) {
                doc.addImage(logoBase64, 'PNG', margin, 15, 50, 12);
            }

            y = 45;
            doc.setFont("helvetica", "bold");
            doc.setFontSize(10);
            doc.text(`CONTRATO DE LOCAÇÃO DE VEÍCULO – PLACA ${data.placa_veiculo}`, pageWidth / 2, y, { align: 'center' });
            
            y += lineHeight * 2; 

            doc.setFont("helvetica", "normal");
            const textoBenali = `BENALI RENT A CAR LTDA, pessoa jurídica de direito privado, devidamente inscrita junto ao CNPJ/MF sob n. 15.373.411/0001-08, isenta de Inscrição Estadual, com endereço a Av. Dr Alexandre Rasgulaeff 5442 Jardim Paraizo CEP 87.083-000, na cidade de Maringá, Estado do Paraná, neste ato por seus representantes legais devidamente constituídos, ao final assinado.`;
            
            const linesBenali = doc.splitTextToSize(textoBenali, contentWidth);
            doc.text(linesBenali, margin, y);
            y += linesBenali.length * 5 + 5; 

            // Bloco Locatária
            doc.setFontSize(10);
            doc.setFont("helvetica", "bold");
            doc.text('LOCATÁRIA:', margin, y);
            y += 5;
            drawTableRow('Razão Social', 'Cooperativa de Trabalho dos Profissionais de Agronomia Ltda. Unicampo.');
            drawTableRow('CNPJ nº', '72.042.799/0001-90');
            drawTableRow('Insc. Estadual', 'Isenta');
            drawTableRow('Endereço', 'Av. Carneiro Leão, 65.');
            drawTableRow('Bairro', 'Zona 01');
            drawTableRow('CEP', '87014-010');
            drawTableRow('Cidade/UF', 'Maringá – PR');
            drawTableRow('Telefones', '4009-3829');
            drawTableRow('EMAIL', 'frota@unicampo.coop.br');
            y += 10;

            doc.setFont("helvetica", "normal");
            const textoVinculo = `Tendo em vista que em data anterior as PARTES formalizam CONTRATO DE LOCAÇAO DE VEÍCULOS PARA PESSOA JURIDICA, mediante clausulas e condições naquele pactuadas, RESOLVEM, por este instrumento, discriminar quais VEICULOS e CONDUTORES, estarão vinculados ao contrato principal, ao qual se comprometem em cumprir em todos os seus termos e condições:`;
            const linesVinculo = doc.splitTextToSize(textoVinculo, contentWidth);
            doc.text(linesVinculo, margin, y);
            y += linesVinculo.length * 5 + 5;

            // 1. DO VEÍCULO LOCADO
            doc.setFont("helvetica", "bold");
            doc.text('1. DO VEICULO LOCADO', margin, y);
            y += 5;
            doc.setFont("helvetica", "normal");
            doc.setFontSize(10);
            doc.text('1.1. A LOCADORA disponibilizará, para a LOCATÁRIA, o seguinte veículo:', margin, y);
            y += 5;
            drawTableRow('VEÍCULO / COR', data.modelo_veiculo);
            drawTableRow('ANO / MODELO', data.ano_veiculo);
            drawTableRow('PLACA', data.placa_veiculo);
            drawTableRow('CHASSI', data.chassi_veiculo);
            drawTableRow('RENAVAN', data.renavam_veiculo);
            y += 8;

            // 1.2 CONDUTOR
            doc.setFont("helvetica", "normal");
            doc.setFontSize(10);
            doc.text('1.2. Terá como CONDUTOR, que deverá estar devidamente habilitado:', margin, y);
            y += 5;
            drawTableRow('Nome', data.nome_condutor);
            drawTableRow('CPF', data.cpf_condutor);
            drawTableRow('RG', data.rg_condutor);
            drawTableRow('Endereço/n.o', data.endereco_condutor);
            drawTableRow('BAIRRO', data.bairro_condutor);
            drawTableRow('Cidade / UF', `${data.cidade_condutor} CEP ${data.cep_condutor}`);
            drawTableRow('Telefones', data.telefone_condutor);
            drawTableRow('EMAIL’S', data.email_condutor);

            // Quebra de página se necessário
            if (y > pageHeight - 60) {
                doc.addPage();
                y = margin + 10;
            } else {
                y += 15;
            }

            // 2. DO PRAZO DE LOCAÇÃO
            doc.setFont("helvetica", "bold");
            doc.setFontSize(11);
            doc.text('2. DO PRAZO DE LOCAÇÃO', margin, y);
            y += 7;
            doc.setFont("helvetica", "normal");
            doc.setFontSize(10);
            doc.text(`2.1. Terá início em: ${data.inicio_contrato} termino pactuado em: ${data.fim_contrato}`, margin, y);
            y += 7;
            const textoProrrog = `2.2. Poderá a locação de referido veículo ser prorrogada, mediante formalização de um e-mail, conforme regras estabelecidas no contrato original.`;
            doc.text(doc.splitTextToSize(textoProrrog, contentWidth), margin, y);
            y += 15;

            // 3. DO PREÇO E CONDIÇÕES
            doc.setFont("helvetica", "bold");
            doc.setFontSize(11);
            doc.text('3. DO PREÇO E CONDIÇOES', margin, y);
            y += 7;
            doc.setFont("helvetica", "normal");
            doc.setFontSize(10);
            doc.text(`3.1. O preço de locação mensal para referido veículo será de: R$ ${data.valor_contrato}`, margin, y);
            y += 7;
            doc.text(`3.2. Os valores serão devidamente reajustáveis conforme disciplinado no contrato principal.`, margin, y);
            y += 15;

            // 4. PARTE INTEGRANTE E INSEPARAVEL DO CONTRATO PRINCIPAL
            doc.setFont("helvetica", "bold");
            doc.setFontSize(11);
            doc.text('4. PARTE INTEGRANTE E INSEPARAVEL DO CONTRATO PRINCIPAL', margin, y);
            y += 7;
            doc.setFont("helvetica", "normal");
            const textoParteInt = `4.1. Este anexo é PARTE integrante e inseparável do contrato principal de locação de veículos para pessoa jurídica acima identificado, onde estão disciplinadas as demais condições da locação.`;
            doc.text(doc.splitTextToSize(textoParteInt, contentWidth), margin, y);
            y += 15;

            // 5. DAS DECLARAÇÕES
            doc.setFont("helvetica", "bold");
            doc.setFontSize(11);
            doc.text('5. DAS DECLARAÇOES', margin, y);
            y += 7;
            doc.setFont("helvetica", "normal");
            const textoDeclaracoes = `5.1. O LOCATÁRIO/CONDUTOR recebe o veículo em perfeitas condições de uso, conforme devidamente identificadas por seu preposto/condutor no TERMO DE VISTORIA – CHECK-LIST (ANEXO 01), que também é documento integrante e inseparável do contrato de locação identificado.`;
            doc.text(doc.splitTextToSize(textoDeclaracoes, contentWidth), margin, y);
            y += 20;

            // ENCERRAMENTO E ASSINATURAS
            const textoFinal = `Por estarem assim, justas e acordadas, assinam as PARTES o presente ANEXO em 02 (duas) vias de igual teor e forma, na presença das testemunhas devidamente identificadas, dando tudo por bom, firme e valioso.`;
            doc.text(doc.splitTextToSize(textoFinal, contentWidth), margin, y);
            y += 15;

            // Usando a data formatada baseada no início do contrato
            doc.text(`Maringá-PR, ${dataExtenso}`, margin, y);

            if (y > pageHeight - 60) {
                doc.addPage();
                y = 40;
            } else {
                y += 30;
            }

            const x1 = margin;
            const x2 = pageWidth / 2 + 10;

            y += 25;
            doc.setFontSize(10);
            doc.text('______________________________________', x1, y);
            doc.text('BENALI RENT A CAR LTDA.', x1, y + 5);
            doc.setFontSize(9);
            doc.text('LOCADORA', x1, y + 10);

            doc.setFontSize(10);
            doc.text('______________________________________', x2, y);
            doc.text(data.nome_condutor, x2, y + 5);
            doc.setFontSize(9);
            doc.text('CONDUTOR', x2, y + 10);

            // ===== FORMULÁRIOS DE MULTA (EM BRANCO) =====
if (elements.checkMultaBranco.checked) {
    const totalPagesMulta = Number(elements.multaPages()?.value || 3);
    const formsPerPage = 3;    // 3 autorizações por página = 6 no total
    const pageTopMargin = 8;
    const pageBottomMargin = 8;
    const usableHeight = pageHeight - pageTopMargin - pageBottomMargin;
    const formHeight = usableHeight / formsPerPage;

    for (let p = 0; p < totalPagesMulta; p++) {
        doc.addPage();

        for (let i = 0; i < formsPerPage; i++) {
            const startY = pageTopMargin + (i * formHeight);

            if (logoBase64 && logoBase64.startsWith("data:image")) {
                doc.addImage(logoBase64, 'PNG', margin, startY, 34, 9);
            }

            doc.setFont("helvetica", "bold");
            doc.setFontSize(9); // Título um pouco mais destacado
            doc.text("Autorização de Indicação de Condutor/Infrator", pageWidth / 2, startY + 11, { align: 'center' });

            doc.setFont("helvetica", "normal");
            doc.setFontSize(8); // Aumentado de 6.9 para 8 para ficar igual à Foto 2

            const textWidth = contentWidth;
            const espacoLinha = 1.6; // Controla o espaço ENTRE as linhas de um mesmo parágrafo
            const alturaAproximadaLinha = 4.5; // Em milímetros, base para o cálculo de quebra
            let currentY = startY + 23;

            // --- PARÁGRAFO 1 ---
            const linha1 = "Eu, ______________________________________________________________________________________, portador do RG nº _________________________________, CPF nº _________________________________, carteira Nacional de Habilitação nº _________________________________, validade ________/________/________.";
            const linha1Split = doc.splitTextToSize(linha1, textWidth);
            doc.text(linha1Split, margin, currentY, { lineHeightFactor: espacoLinha });
            
            // Avança o Y baseado na quantidade de linhas geradas
            currentY += (linha1Split.length * alturaAproximadaLinha) + 5;

            // --- PARÁGRAFO 2 ---
            const textoLegal = `Desde já autorizo a _______________________________________________________________________ para fim específico de atender a Resolução nº 404 do CONTRAN, ficando a locadora autorizada a assinar, em meu nome, o campo correspondente à assinatura do condutor infrator, no formulário de identificação do auto de infração nº. ______________________________ do veículo ______________________________ infração mencionado acima.`;
            const textoLegalSplit = doc.splitTextToSize(textoLegal, textWidth);
            doc.text(textoLegalSplit, margin, currentY, { lineHeightFactor: espacoLinha });
            
            // Avança o Y
            currentY += (textoLegalSplit.length * alturaAproximadaLinha) + 5;

            // --- FECHAMENTO E ASSINATURA ---
            doc.text("Para que surta os efeitos, dato e assino.", margin, currentY);
            
            currentY += 8; // Espaçamento maior antes da assinatura
            
            // Coloca a data na esquerda e a assinatura na direita, na MESMA LINHA
            doc.text("Maringá ______/______/______.", margin, currentY);
            doc.text("Assinatura (igual da CNH) ________________________________________________", margin + 48, currentY);

            // Divisória tracejada
            if (i < formsPerPage - 1) {
                const dividerY = startY + formHeight - 3;
                doc.setDrawColor(200);
                doc.setLineDash([2, 2], 0);
                doc.line(margin, dividerY, pageWidth - margin, dividerY);
                doc.setLineDash([]);
            }
        }
    }
}

            // ===== INFORMATIVO UNICAMPO (CONDUTOR/COOPERADO) =====
            if (elements.checkInformativoUnicampo && elements.checkInformativoUnicampo.checked) {

                // Função para desenhar Cabeçalho e Rodapé em cada página
                const drawInfoPageFrame = (pageIndex, totalPages) => {
                    // --- Cabeçalho ---
                    let hY = margin;
                    if (logoBase64 && logoBase64.startsWith("data:image")) {
                        doc.addImage(logoBase64, 'PNG', margin, hY, 50, 12);
                        hY += 20;
                    }
                    doc.setFont("helvetica", "bold");
                    doc.setFontSize(11);
                    doc.setTextColor(100);
                    doc.text("INFORMATIVO - CONTRATO UNICAMPO", pageWidth / 2, hY, { align: 'center' });
                    hY += 5;
                    doc.text("CONDIÇÕES E OBRIGAÇÕES DO CONDUTOR/COOPERADO", pageWidth / 2, hY, { align: 'center' });
                    doc.setTextColor(0);

                    // --- Rodapé ---
                    const footerY = pageHeight - 20;
                    const boxHeight = 12;

                    doc.setDrawColor(100);
                    doc.rect(margin, footerY - 5, contentWidth, boxHeight);

                    doc.setFontSize(8);
                    doc.setTextColor(100);
                    doc.text("Visto:", margin + 2, footerY);

                    doc.setTextColor(0);
                    const signLabel = "CONDUTOR/COOPERADO________________________";
                    const signWidth = doc.getTextWidth(signLabel);
                    doc.text(signLabel, pageWidth - margin - signWidth - 2, footerY + 4);

                    doc.setFontSize(8);
                    doc.setTextColor(100);
                    const pageNumText = `Página ${pageIndex} de ${totalPages}`;
                    doc.text(pageNumText, pageWidth - margin - doc.getTextWidth(pageNumText), pageHeight - 5);

                    return hY + 15; // Retorna Y inicial para o conteúdo
                };

                // ===== CONTEÚDO ATUALIZADO (conforme "Informacoes_-_NOVO.docx") =====
                const infoContent = [
                    { type: 'text', val: "Para melhor informar a CONDUTOR do veículo locado, de propriedade da LOCADORA, está com intuito de resguardar futuros direitos e bem ainda, proporcionar maior clareza na locação que se inicia a mesma apresenta referidas informações, condições e obrigações:" },

                    { type: 'title', val: "1. CONSTITUEM OBRIGAÇÕES DA LOCATÁRIA/PREPOSTO/CONDUTOR" },
                    { type: 'item', id: "1.1.", val: "Utilizar o veículo somente para atividades lícita e de acordo com as especificações do fabricante para sua utilização." },
                    { type: 'item', id: "1.2.", val: "Devolver, no termo final do contrato, ou qualquer outra data avençada, o veículo no endereço da LOCADORA ou em qualquer outro local devidamente combinado, juntamente com toda a documentação recebida, em perfeito estado de uso e conservação, tal como recebeu no momento de assinatura do TERMO DE VISTORIA, ressalvados os desgastes naturais." },
                    { type: 'item', id: "1.3.", val: "Entregar os veículos somente a motorista(s) devidamente habilitado(s) e autorizado(s) que deverá(ão) seguir expressamente as disposições do Código Nacional de Trânsito, Código Penal e quaisquer outras, aplicáveis a espécie, sob pena de rescisão automática do presente, com a cobrança de 20% sobre o valor pactuado, excluídas as despesas que decorram de tal falta." },
                    { type: 'item', id: "1.4.", val: "Utilizar, sempre que estacionar o carro qualquer que seja o tempo previsto de permanência, o dispositivo antifurto, evitando o estacionamento em locais ermos ou perigosos." },
                    { type: 'item', id: "1.5.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR devem se abster terminantemente de conduzir/utilizar o veículo não podendo, sob qualquer pretexto, ser utilizado para fins diversos da destinação específica, conforme previsto no Certificado de Registro e/ou especificações do fabricante, tais como:" },
                    { type: 'subitem', id: "1.5.1.", val: "Transportar materiais ilícitos, químicos ou inflamáveis;" },
                    { type: 'subitem', id: "1.5.2.", val: "Transporte de passageiro ou carga mediante pagamento;" },
                    { type: 'subitem', id: "1.5.3.", val: "Utilizar o veículo para rebocar, guinchar ou empurrar outro veículo ou qualquer espécie de objeto ou equipamento, salvo sob autorização formal da LOCADORA;" },
                    { type: 'subitem', id: "1.5.4.", val: "Utilizar o veículo para transporte de: entulhos, tijolos, areia, pedras, e quaisquer objetos que o danifique;" },
                    { type: 'subitem', id: "1.5.5.", val: "Cometimento de ilícitos penais;" },
                    { type: 'subitem', id: "1.5.6.", val: "Em atividades desportivas, \"rachas\", ou competições de qualquer espécie;" },
                    { type: 'subitem', id: "1.5.7.", val: "Sob efeito de álcool, entorpecentes, narcóticos ou medicamentos que possam afetar a capacidade de condução do veículo." },
                    { type: 'item', id: "1.6.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR responderá civil e criminalmente por troca, falta e substituição indevida de acessórios, componentes ou peças integrantes dos veículos efetuadas indevidamente e/ou sem anuência expressa da LOCADORA." },
                    { type: 'item', id: "1.7.", val: "Tem conhecimento a LOCATÁRIA/PREPOSTO/CONDUTOR que a LOCADORA mantém os pneus e baterias dos veículos totalmente identificados e os mesmos serão exigidos momento de trocas/substituições, sob pena de pagamento do valor do mesmo." },
                    { type: 'item', id: "1.8.", val: "Arcar com despesas de combustíveis, consertos de pneus e câmaras." },
                    { type: 'item', id: "1.9.", val: "Arcar com despesas de pedágio e verificação dos devidos aplicativos para pagamento." },
                    { type: 'item', id: "1.10.", val: "Fazer a manutenção periódica preventiva do(s) veículo(s) locado(s), conforme manual do fabricante, tais como: verificação do nível de óleo, nível de água dos reservatórios, calibragem dos pneus, trocas de óleo, entre outros." },
                    { type: 'item', id: "1.11.", val: "Conservar os veículos em bom estado e não utilizar o(s) veículo(s) para rebocar ou empurrar outro bem como qualquer espécie de objeto ou equipamento." },

                    { type: 'title', val: "2. MULTAS E PENALIDADES COMETIDAS DURANTE O USO DO VEÍCULO" },
                    { type: 'item', id: "2.1.", val: "Assumir a responsabilidade objetiva por quaisquer multas que incidam sobre o(s) veículo(s) objeto(s) do contrato, que venham a ser aplicadas no prazo de vigência da locação." },
                    { type: 'item', id: "2.2.", val: "Pagar, todas as multas e penalidades decorrentes de infrações às leis e regulamentos de trânsito independente de qualquer discussão quanto à procedência ou improcedência, justiça ou injustiça das penalidades, estendendo-se, também, ao usuário do veículo locado, empregado ou preposto, estendendo-se tal responsabilidade mesmo depois de findo este contrato, desde que a penalidade se refira ao período de utilização do veículo pela LOCATÁRIA, ressalvadas as hipóteses de penalização por irregularidade na documentação ou mesmo do(s) veículo(s), onde a LOCADORA responderá pela multa, estendendo-se tal responsabilidade mesmo depois de findo o contrato e desde que se refira ao período de utilização do veículo pela LOCATÁRIA/PREPOSTO/CONDUTOR." },
                    { type: 'item', id: "2.3.", val: "Em razão de qualquer multa aplicada, a informação sobre o CONDUTOR é de inteira e exclusiva responsabilidade da LOCATÁRIA/PREPOSTO/CONDUTOR, bem como a entrega dos documentos necessários e, não o fazendo, poderá a LOCADORA cobrar daquela todos e quaisquer prejuízos decorrentes da omissão." },
                    { type: 'item', id: "2.4.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR, no momento da indicação à LOCADORA do condutor do veículo, deverá entregar ou enviar via WhatsApp cópia da carteira de habilitação, bem como a autorização assinada igualmente a CNH, onde o condutor outorga à LOCADORA poderes específicos para que esta proceda à identificação dele perante os órgãos de trânsito competentes." },
                    { type: 'item', id: "2.5.", val: "A LOCADORA obriga-se a comunicar o condutor e a LOCATÁRIA/PREPOSTO/CONDUTOR por e-mail a ocorrência da notificação de infração. Estipula-se o prazo de 7 dias corridos para resposta, onde o CONDUTOR pode optar em se identificar e pagar o valor normal da multa ou não se identificar e pagar o valor da multa dobrado. Caso tenha decorrido esse prazo e não obtenhamos resposta a multa é identificada no nome do cooperado." },
                    { type: 'item', id: "2.6.", val: "Quando a multa estiver vinculada ao nome do cooperado será avisado via e-mail e caso deseje efetuar o pagamento com o desconto concedido pelo Detran (20% ou 40%, conforme cadastro), é necessário que o pagamento seja realizado até a data informada. Após o pagamento é obrigatório o envio do comprovante para que possamos dar baixa no sistema e concluir o processo internamente." },
                    { type: 'item', id: "2.7.", val: "Independentemente da apresentação de defesa ou recurso por parte da LOCATÁRIA/PREPOSTO/CONDUTOR, à infração comunicada, quando a mesma estiver disponível será paga pela LOCADORA e faturada ao LOCATÁRIA/PREPOSTO/CONDUTOR." },
                    { type: 'item', id: "2.8.", val: "Tem ciência e concorda a LOCATÁRIA/PREPOSTO/CONDUTOR que se for paga até o prazo de validade há desconto de 20% (vinte por cento), porém será cobrada uma taxa de administração pela LOCADORA à LOCATÁRIA/PREPOSTO de 20% (vinte por cento), sobre a mesma, sendo essa a taxa administrativa de multas prevista em contrato." },
                    { type: 'item', id: "2.9.", val: "Caso o pagamento não seja efetuado e comprovado até a data limite, daremos sequência ao pagamento da infração diretamente via Locadora/Unicampo, sem o repasse de qualquer desconto, mesmo que o aplicativo do Detran ainda mostre o prazo válido. Pagamentos realizados após a data limite não serão reembolsados, pois a locadora necessita de um tempo hábil para processar o pagamento e evitar inadimplência ou duplicidade." },

                    { type: 'title', val: "3. DAS OBRIGAÇÕES DA LOCATÁRIA/PREPOSTO/CONDUTOR EM CASO DE FURTO, ROUBO OU INCÊNDIO, SINISTRO" },
                    { type: 'item', id: "3.1.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR deverá providenciar, em caso de furto, roubo, incêndio ou sinistro do veículo, no prazo máximo de 24 horas, a contar do evento, ou de que dele tenha conhecimento, o registro da ocorrência perante repartição policial competente, extraindo a respectiva certidão, que deverá ser entregue à LOCADORA para acionamento do seguro." },
                    { type: 'item', id: "3.2.", val: "Requerer, em caso de acidente de trânsito, a realização de Perícia – Danos ou Perícia – Crime (em caso de existir vítima), ao DETRAN ou autoridade policial competente e inexistindo condições para a realização de perícia, tem ciência que torna-se obrigatória a solicitação da presença de autoridade policial no local, para anotações e emissão de Boletim de Ocorrência e assim deverá fazê-lo." },
                    { type: 'item', id: "3.3.", val: "No caso da inexistência de autoridade policial local, a LOCATÁRIA/PREPOSTO/CONDUTOR ficará obrigada a fazer o registro da ocorrência na repartição policial mais próxima, obtendo respectiva certidão, para imediata entrega à LOCADORA." },
                    { type: 'item', id: "3.4.", val: "Anotar, sempre que existentes, nomes, dados pessoais e endereços completos de testemunhas presenciais de acidentes envolvendo o veículo locado." },
                    { type: 'item', id: "3.5.", val: "Não fazer qualquer tipo de acordo, negociação ou promessa com terceiros envolvidos em acidentes, devendo eximir a LOCADORA de qualquer responsabilidade neste sentido." },
                    { type: 'item', id: "3.6.", val: "Reembolsar todo o processo de sinistro (quando validado), no prazo máximo de 72 horas, a contar do efetivo comunicado de sua validação, via e-mail." },

                    { type: 'title', val: "4. DAS PENALIDADES" },
                    { type: 'item', id: "4.1.", val: "Em caso da ocorrência de qualquer sinistro, deverá a LOCATÁRIA/PREPOSTO/CONDUTOR pagar o valor de R$ 2.000,00 (dois mil reais) a título de compensação, sem prejuízo das demais penalidades aplicáveis. Sendo a culpa da colisão do terceiro e se este cobrir integralmente o valor dos danos, a LOCATÁRIA/PREPOSTO/CONDUTOR ficará isenta do pagamento do valor estabelecido." },
                    { type: 'item', id: "4.2.", val: "Caso a LOCATÁRIA/PREPOSTO/CONDUTOR descumpra a obrigação de informar o condutor do veículo, apresentar a documentação, ou pagar a multa devida, no prazo e modo acordado, tem ciência que suportará multa de 2,00% (dois por cento) do valor faturado relativo ao mês da infração contratual." },
                    { type: 'item', id: "4.3.", val: "Se a LOCATÁRIA/PREPOSTO/CONDUTOR proceder com notória negligência na guarda e/ou utilização do carro, especialmente deixá-lo abandonado ou estacionado com portas destravadas ou vidros abaixados, chave na ignição, etc, transitar com o veículo fora do território nacional ou se proceder com culpa grave ou dolo, nos casos de acidentes de trânsito ou quaisquer outros eventos que possam envolver o veículo locado, suportará integralmente com o pagamento referente ao dano." },
                    { type: 'item', id: "4.4.", val: "Caso a LOCATÁRIA/PREPOSTO/CONDUTOR não devolva o veículo em perfeitas condições de uso, tal como recebeu, e apresentando qualquer tipo de avaria a LOCADORA se reserva no direito de efetuar a realização de três orçamentos, podendo adotar qualquer uma das condutas abaixo, sem prejuízo da aplicação da penalidade:" },
                    { type: 'subitem', id: "4.4.1.", val: "Promover os reparos necessários de acordo com o menor orçamento obtido, ou" },
                    { type: 'subitem', id: "4.4.2.", val: "Promover as medidas judiciais ou administrativas cabíveis para seu integral ressarcimento." },
                    { type: 'item', id: "4.5.", val: "Se a LOCATÁRIA/PREPOSTO/CONDUTOR não proceder a lavratura do boletim de ocorrência, bem como, não informar a autoridade policial sobre ocorrido, impossibilitando assim o recebimento do seguro contratado, deverá suportar todas e quaisquer despesas decorrentes, de forma ampla e integral, inclusive no que diz respeito a eventuais indenizações, seja em relação a LOCADORA ou terceiros envolvidos no acidente, fato que desde já tem ciência e concorda." },
                    { type: 'item', id: "4.6.", val: "Em caso de furto, roubo, incêndio ou perda total do veículo locado a LOCATÁRIA/PREPOSTO/CONDUTOR pagará a LOCADORA o valor de 16% (dezesseis por cento) do valor comercial do veículo de acordo com a Tabela FIPE." },
                    { type: 'item', id: "4.7.", val: "Em caso de sinistro, a LOCATÁRIA/PREPOSTO/CONDUTOR pagará a LOCADORA o valor de 8% (oito por cento) do valor comercial do veículo de acordo com a Tabela FIPE." },
                    { type: 'item', id: "4.8.", val: "Fica estabelecido que a vida útil do pneu é de 35.000km e, em caso de troca do mesmo com quilometragem inferior a este limite, a LOCATÁRIA/PREPOSTO/CONDUTOR pagará à LOCADORA o valor dos custos do mesmo." },

                    { type: 'title', val: "5. DO SEGURO DO VEÍCULO" },
                    { type: 'item', id: "5.1.", val: "Tem conhecimento a LOCATÁRIA/PREPOSTO/CONDUTOR que o veículo locado possui apenas seguro em relação a terceiros, com os seguintes limites:" },
                    { type: 'subitem', id: "5.1.1.", val: "Danos materiais (DM) provocados em veículos ou bens de terceiros até a importância de R$ 150.000,00 (cento e cinquenta mil reais)." },
                    { type: 'subitem', id: "5.1.2.", val: "Danos corporais (DC) causados a terceiros até a importância de R$ 150.000,00 (cento e cinquenta mil reais)." },
                    { type: 'item', id: "5.2.", val: "Em virtude dos limites estabelecidos, será de única e integral responsabilidade da LOCATÁRIA/PREPOSTO/CONDUTOR o pagamento de todo e qualquer valor que exceda a cada um." },
                    { type: 'item', id: "5.3.", val: "Ocorrendo sinistro/colisão, furto ou roubo do veículo locado, em qualquer circunstância, a LOCATÁRIA/PREPOSTO/CONDUTOR pagará à LOCADORA, também, as diárias e despesas de locação até a data do registro da ocorrência junto à autoridade policial competente." },
                    { type: 'item', id: "5.4.", val: "Fica devidamente acordado e esclarecido entre as PARTES que a LOCATÁRIA/PREPOSTO/CONDUTOR responderá pelos danos causados a terceiros, quando o valor destes danos for superior aos cobertos pela proteção \"DM\" e \"DC\" mencionados nesta cláusula, seja por força de ordem judicial e/ou extrajudicial." },
                    { type: 'item', id: "5.5.", val: "Responde a LOCATÁRIA/PREPOSTO/CONDUTOR diretamente pelos acidentes em que o(s) veículo(s) por si locado(s) se envolver(em), independentemente da culpa ou de quem estiver conduzindo-o, tanto no âmbito cível, criminal ou trabalhista." },
                    { type: 'item', id: "5.6.", val: "Fica pactuado que a perda total do veículo se dará e assim será considerada também quando os valores apresentados para recuperação do veículo, for igual ou superior a 50% (cinquenta por cento) do valor do mesmo, de acordo com a tabela FIPE." },
                    { type: 'item', id: "5.7.", val: "Caso a LOCADORA, por sua conveniência, resolva reparar o dano do veículo, esta se reserva no direito de exigir o pagamento do reparo da LOCATÁRIA/PREPOSTO/CONDUTOR, que será comprovado via nota fiscal e feito pelo menor de três orçamentos." },
                    { type: 'item', id: "5.8.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR fica obrigada a suportar integralmente o dano em caso de furto, caso seja comprovada a existência de negligência na guarda do veículo e, em caso de sinistro, seja comprovada a existência de imprudência, negligência e imperícia na condução e manuseio do veículo." },
                    { type: 'item', id: "5.9.", val: "Se comprovado o dolo, seja da LOCATÁRIA/PREPOSTO/CONDUTOR, seu proposto ou condutor, o ressarcimento do dano será feito em qualquer hipótese." },

                    { type: 'title', val: "6. DISPOSIÇÕES GERAIS" },
                    { type: 'item', id: "6.1.", val: "O veículo locado pode trafegar somente em território nacional, ressalvada a hipótese de autorização expressa da LOCADORA para a transposição das fronteiras nacionais." },
                    { type: 'item', id: "6.2.", val: "A LOCADORA, através de seus prepostos, poderá exercer a fiscalização e acompanhamento, que consistirá no direito de vistoriar o(s) veículo(s) quando do recebimento e durante o período de permanência dos mesmos na posse da LOCATÁRIA/PREPOSTO/CONDUTOR e, a seu critério, solicitar as substituições e os reparos que forem julgados necessários." },
                    { type: 'item', id: "6.3.", val: "A LOCADORA poderá acompanhar e fiscalizar a forma de utilização do(s) veículo(s) locado(s), orientando a LOCATÁRIA/PREPOSTO/CONDUTOR no sentido de atender às especificações recomendadas pelas montadoras." },
                    { type: 'item', id: "6.4.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR arcará com todos os danos causados ao(s) veículo(s), quando utilizados em condições anormais, isto é, fora das especificações recomendadas pelas montadoras." },
                    { type: 'item', id: "6.5.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR torna-se civil e criminalmente responsável pelas declarações prestadas no ato da assinatura do presente contrato." },
                    { type: 'item', id: "6.6.", val: "Este contrato é pessoal e intransferível, tornando a LOCATÁRIA/PREPOSTO/CONDUTOR, enquanto vigente, depositária do veículo locado, sendo vedada a sublocação ou empréstimo, a qualquer título, sem prévia e expressa autorização da LOCADORA." },
                    { type: 'item', id: "6.7.", val: "A LOCATÁRIA/PREPOSTO/CONDUTOR reconhece expressamente que a LOCADORA torna-se credora de dívida líquida, certa e exigível dos valores devidos a título de locação e demais valores que integram o presente contrato, tais como multas de trânsito, penalidades, valores de ressarcimento, etc." },
                    { type: 'item', id: "6.8.", val: "As PARTES convencionam que a LOCADORA poderá oferecer como caução os créditos originados do presente contrato, independentemente de qualquer notificação à LOCATÁRIA/PREPOSTO/CONDUTOR, onde por este instrumento, já exara sua ciência e concordância." },
                    { type: 'item', id: "6.9.", val: "Eventuais tolerâncias da LOCADORA para com a LOCATÁRIA/PREPOSTO/CONDUTOR no cumprimento das obrigações ajustadas neste Instrumento constituem mera liberalidade, não importando em hipótese alguma em novação, permanecendo íntegras as cláusulas e condições aqui contratadas." },

                    { type: 'bold_text', val: "Por este instrumento, o CONDUTOR declara que recebeu o presente e leu todas as cláusulas obrigacionais que estão disciplinadas no presente instrumento, não podendo alegar desconhecimento de suas cláusulas, condições e obrigações." },
                    { type: 'date', val: `Maringá-PR, ${dataExtenso}`, keepWithNext: true },
                    { type: 'signature_info' }
                ];

                // Estima a altura (em mm) que cada elemento vai ocupar, replicando os incrementos usados no desenho
                const estimateElementHeight = (element) => {
                    doc.setFontSize(10);
                    if (element.type === 'title') {
                        const lines = doc.splitTextToSize(element.val, contentWidth);
                        return lines.length * 5 + 5;
                    } else if (element.type === 'item') {
                        const width = contentWidth - 10;
                        const lines = doc.splitTextToSize(element.val, width);
                        return lines.length * 4 + 2;
                    } else if (element.type === 'subitem') {
                        const width = contentWidth - 20;
                        const lines = doc.splitTextToSize(element.val, width);
                        return lines.length * 4 + 2;
                    } else if (element.type === 'text') {
                        const lines = doc.splitTextToSize(element.val, contentWidth);
                        return lines.length * 4 + 5;
                    } else if (element.type === 'bold_text') {
                        const lines = doc.splitTextToSize(element.val, contentWidth);
                        return lines.length * 4 + 10;
                    } else if (element.type === 'date') {
                        return 12;
                    } else if (element.type === 'signature_info') {
                        return 18;
                    }
                    return 0;
                };

                // Divide o conteúdo em páginas automaticamente, respeitando o espaço disponível
                const infoStartY = margin + 40; // altura fixa do cabeçalho (logo + 2 linhas de título)
                const infoMaxY = pageHeight - 26; // reserva espaço para o rodapé
                const infoAvailableHeight = infoMaxY - infoStartY;

                const infoPagesData = [];
                let currentPage = [];
                let usedHeight = 0;
                let i = 0;
                while (i < infoContent.length) {
                    // Monta uma "corrente" de elementos que precisam ficar juntos na mesma página
                    // (ex.: declaração final + data + assinatura, para não deixar a assinatura sozinha)
                    let chain = [infoContent[i]];
                    let chainHeight = estimateElementHeight(infoContent[i]);
                    let j = i;
                    while (infoContent[j] && infoContent[j].keepWithNext && infoContent[j + 1]) {
                        j++;
                        chain.push(infoContent[j]);
                        chainHeight += estimateElementHeight(infoContent[j]);
                    }

                    if (usedHeight + chainHeight > infoAvailableHeight && currentPage.length > 0) {
                        infoPagesData.push(currentPage);
                        currentPage = [];
                        usedHeight = 0;
                    }
                    chain.forEach(el => currentPage.push(el));
                    usedHeight += chainHeight;
                    i = j + 1;
                }
                if (currentPage.length > 0) {
                    infoPagesData.push(currentPage);
                }

                // Pega a quantidade de vias selecionada (1 ou 2, padrão 2)
                const infoCopiesEl = document.querySelector('input[name="infoCopies"]:checked');
                const infoCopies = infoCopiesEl ? parseInt(infoCopiesEl.value, 10) : 2;

                // Loop para gerar as vias (1 ou 2 vezes), cada uma com todas as páginas
                for (let via = 0; via < infoCopies; via++) {
                    infoPagesData.forEach((pageContent, index) => {
                        doc.addPage();
                        let yPos = drawInfoPageFrame(index + 1, infoPagesData.length);
                        doc.setFontSize(10);

                        pageContent.forEach(element => {
                            if (element.type === 'title') {
                                doc.setFont("helvetica", "bold");
                                yPos += 5;
                                const titleLines = doc.splitTextToSize(element.val, contentWidth);
                                doc.text(titleLines, margin, yPos);
                                yPos += titleLines.length * 5 + 5;
                            } else if (element.type === 'item') {
                                doc.setFont("helvetica", "normal");
                                const indent = margin + 10;
                                const width = contentWidth - 10;
                                const lines = doc.splitTextToSize(element.val, width);
                                doc.text(element.id, margin, yPos);
                                doc.text(lines, indent, yPos);
                                yPos += lines.length * 4 + 2;
                            } else if (element.type === 'subitem') {
                                doc.setFont("helvetica", "normal");
                                const indent = margin + 20;
                                const width = contentWidth - 20;
                                const lines = doc.splitTextToSize(element.val, width);
                                doc.text(element.id, margin + 10, yPos);
                                doc.text(lines, indent, yPos);
                                yPos += lines.length * 4 + 2;
                            } else if (element.type === 'text') {
                                doc.setFont("helvetica", "normal");
                                const lines = doc.splitTextToSize(element.val, contentWidth);
                                doc.text(lines, margin, yPos);
                                yPos += lines.length * 4 + 5;
                            } else if (element.type === 'bold_text') {
                                doc.setFont("helvetica", "bold");
                                yPos += 5;
                                const lines = doc.splitTextToSize(element.val, contentWidth);
                                doc.text(lines, margin, yPos);
                                yPos += lines.length * 4 + 5;
                            } else if (element.type === 'date') {
                                doc.setFont("helvetica", "normal");
                                yPos += 8;
                                doc.text(element.val, margin, yPos);
                                yPos += 4;
                            } else if (element.type === 'signature_info') {
                                // Bloco de Assinatura Centralizado
                                yPos += 10;
                                const lineLength = 80;
                                const centerX = pageWidth / 2;
                                const lineStart = centerX - (lineLength / 2);
                                const lineEnd = centerX + (lineLength / 2);

                                doc.setDrawColor(0);
                                doc.line(lineStart, yPos, lineEnd, yPos);

                                doc.setFont("helvetica", "bold");
                                doc.text(data.nome_condutor, centerX, yPos + 5, { align: 'center' });

                                doc.setFontSize(9);
                                doc.setFont("helvetica", "normal");
                                doc.text('CONDUTOR/COOPERADO(A)', centerX, yPos + 9, { align: 'center' });
                            }
                        });
                    });
                }
            }

            doc.save(`Contrato_Unicampo_${data.placa_veiculo}.pdf`);
            // O histórico e os dados reutilizáveis ficam no backend local (mesmo servidor do robô).
            try {
                if (window.JRS_API) {
                    const pdfData = doc.output('datauristring');
                    await window.JRS_API.postJsonPublic('/api/registry/contract', {
                        person: { name:data.nome_condutor, cpf:data.cpf_condutor, rg:data.rg_condutor, cep:data.cep_condutor, address:data.endereco_condutor, neighborhood:data.bairro_condutor, city:data.cidade_condutor, phone:data.telefone_condutor, email:data.email_condutor },
                        vehicle: { plate:data.placa_veiculo, model:data.modelo_veiculo, year:data.ano_veiculo, chassis:data.chassi_veiculo, renavam:data.renavam_veiculo },
                        summary: { start:data.inicio_contrato, end:data.fim_contrato, monthly_value:data.valor_contrato },
                        pdf: pdfData
                    });
                    showAlert('PDF gerado e dados do condutor/veículo atualizados para a próxima locação.', 'success');
                } else {
                    showAlert('PDF gerado.', 'success');
                }
            } catch (saveError) {
                console.warn('Não foi possível salvar o histórico:', saveError);
                showAlert('PDF gerado, mas não foi possível registrar o contrato no servidor. Verifique se o servidor e o ngrok estão ligados.', 'warning');
            }
        } catch (error) {
            console.error('Erro ao gerar PDF:', error);
            showAlert(`Erro ao gerar PDF: ${error.message}`, 'error');
        } finally {
            elements.btnGerarPDF.disabled = false;
        }
    }

// ==================== IMPORTAR AUTORIZAÇÃO UNICAMPO + CRLV ====================
// Lê os PDFs no servidor e preenche o formulário. Nada é gerado aqui: o operador confere e baixa como sempre.
window.addEventListener('load', () => {
    const btn = $('btnImportarDocs');
    if (!btn) return;
    const box = $('importarDocsAvisos');
    const msg = (texto, cor) => { box.textContent = texto; box.style.color = cor; box.style.display = texto ? 'block' : 'none'; };

    btn.addEventListener('click', async () => {
        const aut = $('arq_autorizacao').files[0];
        const crlv = $('arq_crlv').files[0];
        if (!aut) { msg('Escolha o PDF da Autorização da Unicampo.', '#b45309'); return; }
        if (!window.JRS_API || !window.APP_CONFIG) { msg('API não carregada. Recarregue a página.', '#b91c1c'); return; }
        if (!window.APP_CONFIG.getSenha()) {
            const s = window.prompt('Senha de autorização do sistema:');
            if (!s) return;
            window.APP_CONFIG.setSenha(s.trim());
        }
        btn.disabled = true;
        const textoOriginal = btn.textContent;
        btn.textContent = '⏳ Lendo...';
        msg('', '');
        try {
            const form = new FormData();
            form.append('autorizacao', aut, aut.name);
            if (crlv) form.append('crlv', crlv, crlv.name);
            const dados = await window.JRS_API.apiJson('/api/contrato/ler-documentos', { method: 'POST', body: form });

            Object.entries(dados.campos || {}).forEach(([id, valor]) => {
                const el = $(id);
                if (el && valor !== '') { el.value = valor; clearFieldError(id); }
            });

            // A autorização traz só o nome da cidade; a UF vem do CEP (ViaCEP). Falhou? Fica só o nome.
            const cep = (dados.campos.cep_condutor || '').replace(/\D/g, '');
            if (cep.length === 8) {
                try {
                    const r = await fetch(`https://viacep.com.br/ws/${cep}/json/`);
                    const c = await r.json();
                    if (c && !c.erro && c.uf) elements.cidadeCondutor.value = `${dados.campos.cidade_condutor || c.localidade} / ${c.uf}`;
                } catch (e) { /* mantém só o nome da cidade */ }
            }

            const avisos = dados.avisos || [];
            msg(avisos.length ? '⚠️ Confira:\n• ' + avisos.join('\n• ') : '✅ Campos preenchidos. Confira e baixe o PDF.',
                avisos.length ? '#b45309' : '#15803d');
        } catch (erro) {
            msg('❌ ' + erro.message, '#b91c1c');
        } finally {
            btn.disabled = false;
            btn.textContent = textoOriginal;
        }
    });
});
