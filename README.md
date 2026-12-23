# JR Sistemas

Sistema de gestão operacional e automações corporativas para frotas e locação de veículos.

---

## 🚀 Funcionalidades

- **📄 Gestão Contratual & Propostas**: Geração dinâmica de propostas comerciais, contratos de locação, compra e venda de veículos (com garantia, repasse/lojista e aditivo de sinistro) em PDF.
- **🛞 Manutenção & Calculadora de Pneus**: Cálculo automático de desgaste, vida útil e ressarcimento proporcional por quilometragem.
- **📑 Emissão Automática de CRLV-e**: Integração automatizada com o Detran-PR para emissão e download direto de CRLV-e pessoa jurídica.
- **🤖 Automação Logística (TotalTrac & VEX)**: Robô de sincronização inteligente de vistorias e processamento de placas em lote via Selenium RPA.
- **🚗 Cadastro de Veículos no USES**: lê NF (DANFE) + CRLV-e em PDF, você confere os dados e o robô (Playwright) cadastra o veículo no sistema legado USES.
- **🧾 Ordem de Serviço no USES**: lê orçamento, sugere códigos do catálogo ativo de peças e serviços e grava depois da conferência; sem correspondência segura, deixa o item para revisão manual.
- **⚡ Fila de Execução (Task Queue)**: Gerenciamento assíncrono com SQLite WAL e workers dedicados para controle de concorrência e estabilidade.

---

## 🛠️ Tecnologias

- **Frontend**: Vanilla JavaScript (ES6+), HTML5, CSS3 moderno com tema responsivo.
- **Backend**: Python 3, Flask, SQLite3, Selenium WebDriver.
- **Deploy**: Hospedagem estática (Netlify) + Túnel seguro / Servidor local (Ngrok / LAN).

---

## 📁 Estrutura do Projeto

```txt
jrsistemas/
├── index.html                  # Interface principal (SPA com navegação dinâmica)
├── src/
│   ├── css/                    # Estilização global e modular
│   ├── js/                     # Lógica da aplicação e roteamento
│   └── modules/                # Módulos (Proposta, Locação, Compra e Venda, Anexo, Robô, CRLV, Pneus)
└── backend/
    ├── app.py                  # API REST Flask
    ├── task_manager.py         # Gerenciador de fila e workers
    ├── requirements.txt        # Dependências Python
    └── services/               # Serviços de automação (TotalTrac, VEX, CRLV, USES)
```

---

## ⚙️ Instalação e Execução

### 1. Pré-requisitos
- Python 3.10 ou superior
- Google Chrome instalado

### 2. Configurando o Backend
```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium   # só uma vez (robô do USES)
python app.py
```

No `backend/.env`, para o robô do USES:

```env
USES_ORG=sua_organizacao
USES_LOGIN=seu_login
USES_SENHA=sua_senha
# USES_HEADLESS=true   # navegador invisível (deixe false enquanto estiver validando)
```

---

## 🔒 Segurança e Privacidade
- Arquivos de configuração sensíveis (`.env`), certificados digitais (`.pfx`), bancos locais, logs, catálogos exportados do USES e exemplos de orçamentos são mantidos apenas neste computador.

### Módulo Compra e Venda de Veículos
Acesse **Contratos → Compra e Venda de Veículos** no menu. O módulo permite gerar PDF para:
- Compra e venda com garantia contratual adicional de 90 dias para motor e câmbio;
- Repasse/lojista, com declaração da condição conhecida do veículo e sem garantia contratual adicional;
- Aditivo de veículo batido/sinistrado, com descrição de avarias, referência ao contrato principal, terceiro interveniente e situação de CSV/inspeção.

O PDF é gerado no navegador e não exige nova rota ou migração no backend. Os campos são preenchidos manualmente nesta primeira versão. Revise os dados e as cláusulas antes de colher assinaturas; a aplicação não substitui análise jurídica do caso concreto.

### Testes locais
Com o ambiente virtual instalado, rode os scripts de teste em `backend`:

```powershell
cd backend
.\venv\Scripts\python.exe test_security.py
.\venv\Scripts\python.exe test_task_queue.py
.\venv\Scripts\python.exe test_uses_catalog.py
```

Os testes de segurança e fila usam diretórios temporários. Os testes do catálogo também criam um CSV temporário e não alteram a exportação USES real.
