const MODULE_PATHS = {
    proposta: './src/modules/proposta.html',
    contrato: './src/modules/contrato.html',
    'compra-venda': './src/modules/compra-venda.html',
    anexo: './src/modules/anexo.html',
    robo: './src/modules/robo.html',
    crlv: './src/modules/crlv.html',
    uses: './src/modules/uses.html',
    pneus: './src/modules/pneus.html',
    metricas: './src/modules/metricas.html',
    automacao: './src/modules/automacao.html',
    'orcamento-os': './src/modules/orcamento-os.html',
};

function setGreeting() {
    const greetingElement = document.getElementById('greeting');
    if (!greetingElement) return;

    const hour = new Date().getHours();
    let greeting = 'Olá';

    if (hour >= 5 && hour < 12) greeting = 'Bom dia';
    else if (hour >= 12 && hour < 18) greeting = 'Boa tarde';
    else greeting = 'Boa noite';

    greetingElement.innerText = `${greeting}!`;
}

function clearActiveButtons() {
    document.querySelectorAll('nav button').forEach((button) => {
        button.classList.remove('active');
        button.removeAttribute('aria-current');
    });
}

function setActiveButton(activeButton) {
    clearActiveButtons();
    activeButton.classList.add('active');
    activeButton.setAttribute('aria-current', 'page');
}

function showWelcomeScreen() {
    const welcome = document.getElementById('welcomeScreen');
    const frame = document.getElementById('appFrame');
    const loader = document.getElementById('loader');

    if (loader) loader.style.display = 'none';
    if (frame) {
        frame.style.display = 'none';
        frame.classList.remove('loaded');
        frame.removeAttribute('src');
    }
    if (welcome) welcome.style.display = 'flex';
}

function carregarApp(button, appId) {
    const modulePath = MODULE_PATHS[appId];
    const welcome = document.getElementById('welcomeScreen');
    const frame = document.getElementById('appFrame');
    const loader = document.getElementById('loader');

    if (!modulePath || !frame || !welcome || !loader) {
        console.error('Módulo não encontrado:', appId);
        showWelcomeScreen();
        return;
    }

    setActiveButton(button);
    closeMobileMenu();

    welcome.style.display = 'none';
    frame.style.display = 'block';
    frame.classList.remove('loaded');
    loader.style.display = 'flex';

    frame.src = modulePath;

    // Guarda o módulo na URL (#proposta) para o botão "voltar" e os favoritos funcionarem
    if (location.hash !== `#${appId}`) {
        history.pushState(null, '', `#${appId}`);
    }
}

function abrirPelaUrl() {
    const appId = location.hash.slice(1);
    const button = document.querySelector(`nav button[data-app="${appId}"]`);

    if (button && MODULE_PATHS[appId]) {
        carregarApp(button, appId);
    } else {
        clearActiveButtons();
        showWelcomeScreen();
    }
}

function irParaInicio() {
    clearActiveButtons();
    showWelcomeScreen();
    closeMobileMenu();
    if (location.hash) history.pushState(null, '', location.pathname + location.search);
}

function closeMobileMenu() {
    document.body.classList.remove('menu-open');
    const toggle = document.getElementById('menuToggle');
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
}

function setupMobileMenu() {
    const toggle = document.getElementById('menuToggle');
    const backdrop = document.getElementById('sidebarBackdrop');

    if (!toggle) return;

    toggle.addEventListener('click', () => {
        const isOpen = document.body.classList.toggle('menu-open');
        toggle.setAttribute('aria-expanded', String(isOpen));
    });

    if (backdrop) backdrop.addEventListener('click', closeMobileMenu);

    window.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') closeMobileMenu();
    });
}


function setupSidebarCollapse() {
    const button = document.getElementById('sidebarCollapseToggle');
    if (!button) return;
    const apply = (collapsed) => {
        document.body.classList.toggle('sidebar-collapsed', collapsed);
        button.setAttribute('aria-expanded', String(!collapsed));
        button.setAttribute('aria-label', collapsed ? 'Expandir menu' : 'Recolher menu');
        button.title = collapsed ? 'Expandir menu' : 'Recolher menu';
        const path = button.querySelector('svg path');
        if (path) path.setAttribute('d', collapsed ? 'm9 18 6-6-6-6' : 'm15 18-6-6 6-6');
        try { localStorage.setItem('jr-sidebar-collapsed', collapsed ? '1' : '0'); } catch (e) {}
    };
    let saved = false;
    try { saved = localStorage.getItem('jr-sidebar-collapsed') === '1'; } catch (e) {}
    apply(saved);
    button.addEventListener('click', () => apply(!document.body.classList.contains('sidebar-collapsed')));
    document.querySelectorAll('nav button[data-app]').forEach((item) => {
        const label = item.querySelector('span');
        if (label) item.title = label.textContent.trim();
    });
}

function setupNavigation() {
    document.querySelectorAll('nav button[data-app]').forEach((button) => {
        button.addEventListener('click', () => carregarApp(button, button.dataset.app));
    });

    document.querySelectorAll('[data-quick-app]').forEach((button) => {
        button.addEventListener('click', () => {
            const menuButton = document.querySelector(`nav button[data-app="${button.dataset.quickApp}"]`);
            if (menuButton) menuButton.click();
        });
    });

    const brand = document.querySelector('.brand');
    if (brand) {
        brand.setAttribute('role', 'button');
        brand.setAttribute('tabindex', '0');
        brand.setAttribute('aria-label', 'Voltar ao início');
        brand.style.cursor = 'pointer';
        brand.addEventListener('click', irParaInicio);
        brand.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                irParaInicio();
            }
        });
    }

    window.addEventListener('hashchange', abrirPelaUrl);

    const frame = document.getElementById('appFrame');
    const loader = document.getElementById('loader');

    if (frame && loader) {
        frame.addEventListener('load', () => {
            loader.style.display = 'none';
            frame.classList.add('loaded');
        });
    }
}

setGreeting();
setupNavigation();
setupMobileMenu();
setupSidebarCollapse();
if (location.hash) abrirPelaUrl();
