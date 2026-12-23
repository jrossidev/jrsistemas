// ===== Bloco 1 do módulo proposta =====

        // Carrega a logo ao iniciar a página
        window.onload = function() {
            document.getElementById('header-logo').src = logoBase64;
        };

        // Preenche a data de hoje em português ao carregar
        (function() {
            const meses = ['janeiro','fevereiro','março','abril','maio','junho',
                           'julho','agosto','setembro','outubro','novembro','dezembro'];
            const hoje = new Date();
            const texto = hoje.getDate() + ' de ' + meses[hoje.getMonth()] + ' de ' + hoje.getFullYear();
            document.getElementById('data-proposta').textContent = texto;
        })();

        function addVehicleRow() {
            const tbody = document.getElementById("vehicle-table-body");
            const row = tbody.insertRow();
            row.innerHTML = `
                <td class="model-cell"><span contenteditable="true">Novo Modelo</span></td>
                <td class="grupo-12m td-valor-group"><span class="check-valor-12m" contenteditable="true">R$ 0,00</span></td>
                <td class="grupo-12m"><span contenteditable="true">0,00</span></td>
                <td class="grupo-18m td-valor-group"><span class="check-valor-18m" contenteditable="true">R$ 0,00</span></td>
                <td class="grupo-18m"><span contenteditable="true">0,00</span></td>
                <td class="grupo-24m td-valor-group"><span class="check-valor-24m" contenteditable="true">R$ 0,00</span></td>
                <td class="grupo-24m"><span contenteditable="true">0,00</span></td>
                <td class="no-print"><button class="btn-remove" onclick="removeRow(this)">X</button></td>
            `;
        }

        function removeRow(btn) {
            if (confirm("Tem certeza que deseja remover esta linha?")) {
                btn.closest("tr").remove();
            }
        }

        function toggleAdditionalConditions() {
            const el = document.getElementById("additional-conditions-section");
            el.style.display = (el.style.display === "none") ? "block" : "none";
        }

        function isGroupEmpty(classeValor) {
            const vazios = ["R$ 0,00", "0", "0,00", ""];
            const elementos = document.querySelectorAll(classeValor);
            for (const el of elementos) {
                const texto = el.innerText.trim();
                if (texto && !vazios.includes(texto)) return false;
            }
            return true;
        }

        function removerElementos(seletor) {
            const removidos = [];
            document.querySelectorAll(seletor).forEach(el => {
                const ref = { el, parentNode: el.parentNode, nextSibling: el.nextSibling };
                el.parentNode.removeChild(el);
                removidos.push(ref);
            });
            return removidos;
        }

        function restaurarElementos(removidos) {
            removidos.slice().reverse().forEach(({ el, parentNode, nextSibling }) => {
                parentNode.insertBefore(el, nextSibling);
            });
        }

        async function downloadPDF() {
            const btnDownload = document.getElementById("btn-download");
            btnDownload.innerHTML = "⏳ Gerando...";
            btnDownload.disabled = true;
            const colunasRemovidas = [];
            [
                { valor: ".check-valor-12m", seletor: ".grupo-12m" },
                { valor: ".check-valor-18m", seletor: ".grupo-18m" },
                { valor: ".check-valor-24m", seletor: ".grupo-24m" },
            ].forEach(({ valor, seletor }) => { if (isGroupEmpty(valor)) colunasRemovidas.push(...removerElementos(seletor)); });
            const colunaBtnRemovida = removerElementos("table .no-print");
            const noPrintEls = document.querySelectorAll(".no-print");
            noPrintEls.forEach(el => el.style.visibility = "hidden");
            const element = document.querySelector(".container");
            const opt = { margin:[0.4,0.3], image:{type:"jpeg",quality:0.98}, html2canvas:{scale:2,useCORS:true,scrollY:0,logging:false}, jsPDF:{unit:"in",format:"a4",orientation:"portrait"}, pagebreak:{mode:["css","legacy"]} };
            const restaurar = () => {
                restaurarElementos(colunasRemovidas); restaurarElementos(colunaBtnRemovida);
                noPrintEls.forEach(el => el.style.visibility = "");
                btnDownload.innerHTML = "⬇️ Baixar PDF"; btnDownload.disabled = false;
            };
            try {
                const pdf = await html2pdf().set(opt).from(element).toPdf().get('pdf');
                const cliente = element.querySelector('.document-main section span[contenteditable="true"]')?.textContent?.trim() || '';
                const nomeArquivo = 'Proposta_Benali.pdf';
                // Salva conteúdo editável + PDF no mesmo backend já usado pelo Robô/CRLV.
                try {
                    if (window.JRS_API && window.APP_CONFIG) {
                        const resposta = await window.JRS_API.postJsonPublic('/api/registry/proposal', {
                            client: cliente,
                            snapshot: element.innerHTML,
                            pdf: pdf.output('datauristring')
                        });
                        const nomeFinal=(resposta.title || 'Proposta_Benali').replace(/[^a-zA-Z0-9_-]/g,'_')+'.pdf';
                        pdf.save(nomeFinal);
                        alert((resposta.title || 'Proposta') + ' salva no histórico.');
                    } else { pdf.save(nomeArquivo); alert('PDF baixado. Histórico indisponível nesta sessão.'); }
                } catch (e) {
                    console.warn('Falha ao salvar proposta no histórico:', e);
                    pdf.save(nomeArquivo);
                    alert('PDF baixado, mas não foi possível salvar no histórico. Verifique a conexão com o servidor.');
                }
            } catch (e) { console.error(e); alert('Não foi possível gerar o PDF: ' + e.message); }
            finally { restaurar(); }
        }

        async function carregarPropostasSalvas() {
            const box=document.getElementById('listaPropostasSalvas'); if(!box || !window.JRS_API) return;
            box.textContent='Carregando...';
            try {
                const q=document.getElementById('buscaPropostas')?.value?.trim()||'';
                const dados=await window.JRS_API.apiJsonPublic('/api/registry/documents?kind=proposta&q='+encodeURIComponent(q));
                box.innerHTML=''; const docs=dados.documents||[];
                if(!docs.length){box.textContent='Nenhuma proposta salva encontrada.';return;}
                docs.forEach(d=>{
                    const row=document.createElement('div');row.className='proposal-history-row';
                    const info=document.createElement('div');const strong=document.createElement('strong');strong.textContent=d.title;
                    const small=document.createElement('small');small.textContent=[d.person_name||'Cliente não informado',new Date(d.created_at).toLocaleString('pt-BR')].join(' · ');info.append(strong,small);
                    const actions=document.createElement('div');actions.className='proposal-history-buttons';
                    const edit=document.createElement('button');edit.type='button';edit.textContent='Abrir / duplicar';edit.addEventListener('click',async()=>{
                        try{const item=await window.JRS_API.apiJsonPublic('/api/registry/documents/'+d.id);if(item.document?.data?.snapshot){document.querySelector('.container').innerHTML=item.document.data.snapshot;window.scrollTo({top:0,behavior:'smooth'});alert('Proposta carregada. Edite os campos e gere um novo PDF para salvar outra versão.');}}
                        catch(e){alert('Não foi possível abrir esta proposta.');}
                    });
                    actions.append(edit);
                    if(d.file_name){const down=document.createElement('button');down.type='button';down.textContent='Baixar PDF';down.addEventListener('click',async()=>{try{const r=await window.JRS_API.apiFetchPublic('/api/registry/documents/'+d.id+'/download');const blob=await r.blob();const u=URL.createObjectURL(blob);const a=document.createElement('a');a.href=u;a.download=d.file_name;a.click();URL.revokeObjectURL(u);}catch(e){alert('Falha ao baixar PDF.');}});actions.append(down);}
                    row.append(info,actions);box.append(row);
                });
            } catch(e){box.textContent='Não foi possível consultar o histórico. Verifique a conexão com o servidor.';}
        }
        document.addEventListener('DOMContentLoaded',()=>{
            document.getElementById('btnAtualizarPropostas')?.addEventListener('click',carregarPropostasSalvas);
            document.getElementById('btnBuscarPropostas')?.addEventListener('click',carregarPropostasSalvas);
            document.getElementById('buscaPropostas')?.addEventListener('keydown',e=>{if(e.key==='Enter')carregarPropostasSalvas();});
            carregarPropostasSalvas();
        });
