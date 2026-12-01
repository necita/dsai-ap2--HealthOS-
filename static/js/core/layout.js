// Navegação compartilhada: menu lateral (fixo em telas largas, gaveta nas estreitas) e cabeçalho com
// busca, sino e sessão. O menu mostra só as telas do perfil da sessão (role-nav.js, SPEC de separação
// dos perfis, 2026-11-27); cada novo módulo com página própria entra em NAV_GROUPS e em ROLE_PAGES.
import { getProfile, mountProfileControls } from '../components/profile.js';
import { escapeHtml } from './dom.js';
import { canOpen } from './role-nav.js';
import { can } from './session.js';

const NAV_GROUPS = [
    { id: 'inicio', label: 'Início', items: [
        { id: 'portal', label: 'Portal', href: '/', icon: 'fa-house-medical' },
        { id: 'painel', label: 'Painel', href: '/app/painel', icon: 'fa-chart-line' },
        { id: 'notificacoes', label: 'Notificações', href: '/app/notificacoes', icon: 'fa-bell' },
        { id: 'busca', label: 'Busca', href: '/app/busca', icon: 'fa-magnifying-glass' },
    ] },
    { id: 'atendimento', label: 'Atendimento', items: [
        { id: 'agendar', label: 'Agendar consulta', href: '/app/agendar', icon: 'fa-calendar-plus' },
        { id: 'prontuario', label: 'Prontuário', href: '/app/prontuario', icon: 'fa-notes-medical' },
        { id: 'consultas', label: 'Consultas', href: '/app/consultas', icon: 'fa-calendar-days' },
        { id: 'laboratorio', label: 'Laboratório', href: '/app/laboratorio', icon: 'fa-flask' },
        { id: 'farmacia', label: 'Farmácia', href: '/app/farmacia', icon: 'fa-prescription-bottle-medical' },
        { id: 'alertas', label: 'Alertas', href: '/app/alertas', icon: 'fa-triangle-exclamation' },
        { id: 'assistente', label: 'Assistente educacional', href: '/app/assistente', icon: 'fa-robot' },
    ] },
    { id: 'gestao', label: 'Gestão', items: [
        { id: 'usuarios', label: 'Usuários e acessos', href: '/app/usuarios', icon: 'fa-users-gear' },
        { id: 'financeiro', label: 'Financeiro', href: '/app/financeiro', icon: 'fa-file-invoice-dollar' },
        { id: 'relatorios', label: 'Relatórios', href: '/app/relatorios', icon: 'fa-file-lines' },
        { id: 'profissionais', label: 'Profissionais', href: '/app/profissionais', icon: 'fa-user-doctor' },
        { id: 'auditoria', label: 'Auditoria', href: '/app/auditoria', icon: 'fa-clipboard-list' },
        { id: 'status', label: 'Status do sistema', href: '/app/status', icon: 'fa-heart-pulse' },
        // Documentação técnica da API: só para quem administra o sistema.
        { id: 'docs', label: 'Documentação da API', href: '/docs', icon: 'fa-book-open', external: true, requires: 'system:admin' },
    ] },
];

/** Itens do grupo que o perfil pode abrir. */
function visibleItems(group, profile) {
    return group.items.filter(item => (item.requires ? can(profile, item.requires) : canOpen(profile, item.id)));
}

// Símbolo do HealthOS: cruz em azul médico com pulso em verde saúde (o mesmo de static/favicon.svg).
// Decorativo: o nome acessível vem do link que o contém.
export const LOGO_MARK = `<svg class="hos-brand-mark" viewBox="0 0 40 40" aria-hidden="true" focusable="false">
    <rect width="40" height="40" rx="11" fill="#1479B8"/>
    <rect x="15.5" y="7" width="9" height="26" rx="2.5" fill="#FFFFFF"/>
    <rect x="7" y="15.5" width="26" height="9" rx="2.5" fill="#FFFFFF"/>
    <polyline points="9.5,20 15,20 17.3,16.6 20.6,23.4 22.9,20 30.5,20" fill="none" stroke="#16A085"
        stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

const BRAND = `${LOGO_MARK}<span class="hos-brand-text">Health<span>OS</span></span>`;

function itemLink(item, activeId) {
    const active = item.id === activeId;
    const external = item.external ? ' target="_blank" rel="noopener"' : '';
    return `<a href="${item.href}" class="hos-nav-link" ${active ? 'aria-current="page"' : ''}${external}>
               <i class="fas ${item.icon}" aria-hidden="true"></i><span>${item.label}${item.external
                   ? '<span class="sr-only"> (abre em nova aba)</span>' : ''}</span></a>`;
}

// Seção do menu lateral (padrão "disclosure"): começa aberta e pode ser recolhida.
function section(group, content) {
    return `<div class="hos-nav-section" data-nav-group>
            <button type="button" class="hos-nav-section-toggle" aria-expanded="true" aria-controls="nav-menu-${group.id}">
                <span>${group.label}</span><i class="fas fa-chevron-down text-[10px]" aria-hidden="true"></i></button>
            <div id="nav-menu-${group.id}" class="mt-1 space-y-0.5">${content}</div>
        </div>`;
}

function sidebar(activeId) {
    const profile = getProfile();
    let visible = NAV_GROUPS.map(group => [group, visibleItems(group, profile)]).filter(([, items]) => items.length);
    // Paciente: poucas telas, todas dele; uma única seção (sem "Gestão" ou "Atendimento" da equipe).
    if (profile.role === 'PACIENTE') visible = [[NAV_GROUPS[0], visible.flatMap(([, items]) => items)]];
    const groups = visible
        .map(([group, items]) => section(group, items.map(item => itemLink(item, activeId)).join(''))).join('');
    const search = canOpen(profile, 'busca') ? `
            <form action="/app/busca" role="search" class="md:hidden mb-3">
                <label for="nav-mobile-search" class="sr-only">Buscar no sistema</label>
                <input id="nav-mobile-search" name="q" type="search" minlength="2" maxlength="80"
                    placeholder="Buscar pacientes, faturas..." class="w-full px-3 py-2 rounded-lg text-sm">
            </form>` : '';
    return `
        <div class="hos-sidebar-head">
            <a href="/" class="hos-brand" aria-label="HealthOS: página inicial">${BRAND}</a>
            <button type="button" class="hos-sidebar-close" data-nav-close>
                <i class="fas fa-xmark" aria-hidden="true"></i><span class="sr-only">Fechar menu</span></button>
        </div>
        <div class="hos-sidebar-body">${search}${groups}</div>
        <p class="hos-sidebar-foot"><i class="fas fa-shield-heart mr-1" aria-hidden="true"></i>
            <span data-nav-profile>${escapeHtml(profile.label || '')}</span>: telas do seu perfil.
            O acesso é conferido pelo servidor.</p>`;
}

function topbar() {
    const search = canOpen(getProfile(), 'busca') ? `
            <form id="nav-search" action="/app/busca" role="search" class="hidden md:flex items-center relative">
                <label for="nav-search-input" class="sr-only">Buscar no sistema</label>
                <i class="fas fa-magnifying-glass absolute left-3 text-slate-500 text-xs" aria-hidden="true"></i>
                <input id="nav-search-input" name="q" type="search" minlength="2" maxlength="80" placeholder="Buscar ( / )"
                    class="w-40 xl:w-64 pl-8 pr-3 py-2 border rounded-lg text-sm bg-slate-50">
            </form>` : '';
    return `
        <div class="flex items-center gap-2 min-w-0">
            <button type="button" id="nav-toggle" aria-expanded="false" aria-controls="app-nav"
                class="hos-icon-button hos-mobile-only">
                <i class="fas fa-bars" aria-hidden="true"></i><span class="sr-only">Abrir menu</span></button>
            <a href="/" class="hos-brand hos-mobile-only" aria-label="HealthOS: página inicial">${BRAND}</a>
            <span class="hos-topbar-title hidden lg:inline" data-page-title>${escapeHtml(pageTitle())}</span>
        </div>
        <div class="flex items-center gap-2 shrink-0">${search}
            <div id="nav-profile"></div>
        </div>`;
}

/** Título da página atual (do <title>, sem o prefixo "HealthOS | "). */
function pageTitle() {
    return (document.title || '').replace(/^HealthOS\s*\|\s*/, '');
}

/** Esconde o que pede uma permissão que a sessão não tem (`data-requires="permissão"`). */
export function applyPermissionGates(root = document) {
    const profile = getProfile();
    root.querySelectorAll('[data-requires]').forEach(element => {
        const allowed = element.dataset.requires.split(' ').every(permission => can(profile, permission));
        if (!allowed) element.remove();
    });
}

export function renderNav(activeId) {
    const nav = document.getElementById('app-nav');
    if (!nav) return;

    document.body.classList.add('hos-shell');
    nav.className = 'hos-sidebar';
    nav.setAttribute('aria-label', 'Navegação principal');
    nav.dataset.open = 'false';
    nav.innerHTML = sidebar(activeId);
    applyPermissionGates();

    document.getElementById('app-topbar')?.remove();
    const bar = document.createElement('div');
    bar.id = 'app-topbar';
    bar.className = 'hos-topbar';
    bar.innerHTML = topbar();
    nav.after(bar);

    addSkipLink();
    mountProfileControls(document.getElementById('nav-profile'));
    window.addEventListener('healthos:profile', () => { nav.innerHTML = sidebar(activeId); enableSections(nav); });
    enableSections(nav);
    enableDrawer(nav);
    enableSearchShortcut();
}

/** Link "Pular para o conteúdo" (primeiro item focável da página). */
function addSkipLink() {
    const main = document.querySelector('main');
    if (!main || document.querySelector('.hos-skip')) return;
    if (!main.id) main.id = 'conteudo';
    const skip = document.createElement('a');
    skip.className = 'hos-skip';
    skip.href = `#${main.id}`;
    skip.textContent = 'Pular para o conteúdo';
    document.body.prepend(skip);
}

/** Seções do menu lateral: o botão recolhe e expande a lista. */
function enableSections(nav) {
    nav.querySelectorAll('.hos-nav-section-toggle').forEach(button => button.addEventListener('click', () => {
        const open = button.getAttribute('aria-expanded') !== 'true';
        button.setAttribute('aria-expanded', String(open));
        document.getElementById(button.getAttribute('aria-controls')).hidden = !open;
    }));
}

/** Gaveta do menu em telas estreitas: botão do cabeçalho, botão fechar, clique no fundo ou Esc. */
function enableDrawer(nav) {
    const toggle = document.getElementById('nav-toggle');
    let backdrop = null;
    const setOpen = open => {
        nav.dataset.open = String(open);
        toggle.setAttribute('aria-expanded', String(open));
        backdrop?.remove();
        backdrop = null;
        if (open) {
            backdrop = document.createElement('div');
            backdrop.className = 'hos-backdrop';
            backdrop.addEventListener('click', () => { setOpen(false); toggle.focus(); });
            nav.before(backdrop);
            nav.querySelector('a, button, input')?.focus();
        }
    };
    toggle.addEventListener('click', () => setOpen(nav.dataset.open !== 'true'));
    nav.querySelector('[data-nav-close]').addEventListener('click', () => { setOpen(false); toggle.focus(); });
    document.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || nav.dataset.open !== 'true' || event.defaultPrevented) return;
        setOpen(false);
        toggle.focus();
    });
}

let searchShortcutEnabled = false;

/** Tecla "/" leva ao campo de busca (exceto quando já se está digitando em um campo). */
function enableSearchShortcut() {
    if (searchShortcutEnabled) return;
    searchShortcutEnabled = true;
    document.addEventListener('keydown', event => {
        const typing = event.target.closest?.('input, textarea, select, [contenteditable="true"]');
        const input = document.getElementById('nav-search-input');
        if (event.key !== '/' || typing || !input || input.offsetParent === null) return;
        event.preventDefault();
        input.focus();
    });
}

/** Mantida por compatibilidade com as páginas: o sistema opera em produção, sem faixa de demonstração. */
export function renderDemoBanner() {
    document.getElementById('demo-banner')?.remove();
}
