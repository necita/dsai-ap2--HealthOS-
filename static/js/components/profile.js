// Perfil da sessão e sino de notificações (ADR-031).
// O perfil vem da sessão validada no backend (GET /auth/me): não há escolha de perfil no navegador.
// Ele define a caixa de entrada exibida (paciente, profissional ou setor) e as sugestões do menu
// "Para você" (ADR-027). O que cada conta pode ler ou alterar continua decidido só pelo backend.
import { apiCall, browser } from '../core/api.js';
import { PROFESSIONAL_TYPES } from '../core/labels.js';
import { canOpen, pageIdFromPath } from '../core/role-nav.js';
import { PROFILE_STORAGE_KEY, homeFor, profileFromSession, roleLabel, storeProfile } from '../core/session.js';

export const SECTORS = {
    RECEPCAO: 'Recepção', LABORATORIO: 'Laboratório', FARMACIA: 'Farmácia',
    ENFERMAGEM: 'Enfermagem', COORDENACAO_CLINICA: 'Coordenação clínica', ADMINISTRACAO: 'Administração',
};
const DEFAULT_PROFILE = { audience: 'SETOR', sector: 'ADMINISTRACAO', label: 'Administração' };

export function getProfile() {
    try {
        return JSON.parse(localStorage.getItem(PROFILE_STORAGE_KEY)) || DEFAULT_PROFILE;
    } catch {
        return DEFAULT_PROFILE;
    }
}

/** Atualiza o perfil exibido. Só a sessão (abaixo) chama em uso normal; os testes também usam. */
export function setProfile(profile) {
    storeProfile(profile);
    window.dispatchEvent(new CustomEvent('healthos:profile', { detail: profile }));
}

/**
 * Antes de qualquer página montar, confirma a sessão no backend e regrava o perfil a partir dela
 * (o que estiver guardado no navegador é sobrescrito). Sem sessão, a API responde 401 e o cliente
 * leva ao /login; a página não continua. Sem conexão, a página segue e mostra os próprios erros.
 */
async function loadSession() {
    if (window.location.pathname === '/login') return null;
    try {
        const me = await apiCall('/auth/me');
        if (!me?.user_id || !me?.role) return null;
        const profile = await profileFromSession(me);
        storeProfile(profile);
        // Tela fora das telas do perfil: vai para a página inicial dele (separação dos perfis).
        const page = pageIdFromPath(window.location.pathname);
        if (page && !canOpen(profile, page)) {
            browser.replace(homeFor(profile));
            return new Promise(() => {}); // a página não continua montando
        }
        return me;
    } catch (error) {
        if (error.status === 401) {
            storeProfile(null);
            return new Promise(() => {}); // a navegação para /login já começou
        }
        return null;
    }
}

export const session = await loadSession();

/** Encerra a sessão no backend (revoga o token) e volta ao login. */
export async function logout() {
    try { await apiCall('/auth/logout', 'POST'); } catch { /* sessão já encerrada ou API fora do ar */ }
    storeProfile(null);
    browser.go('/login');
}

/** Parâmetros de consulta da caixa de entrada do perfil atual. */
export function inboxParams(profile = getProfile()) {
    const params = new URLSearchParams({ audience: profile.audience });
    if (profile.audience === 'SETOR') params.set('sector', profile.sector);
    else params.set('recipient_id', profile.recipient_id);
    return params;
}

async function refreshBell(button) {
    try {
        const counts = await apiCall(`/inbox/counts?${inboxParams()}`);
        const badge = button.querySelector('[data-unread]');
        badge.textContent = counts.unread > 99 ? '99+' : String(counts.unread);
        badge.classList.toggle('hidden', counts.unread === 0);
        button.setAttribute('aria-label', `Notificações: ${badge.textContent} não lida(s)`);
    } catch { /* o sino é auxiliar; falhas não bloqueiam a página */ }
}

function describe(profile) {
    const type = PROFESSIONAL_TYPES[profile.professional_type];
    const role = profile.role ? roleLabel(profile.role) : null;
    const detail = type || role || '';
    return `Conectado como ${profile.label}${detail ? ` (${detail})` : ''}`;
}

/** Acrescenta a identidade da sessão, o sino e o botão Sair à barra de navegação. */
export function mountProfileControls(container) {
    const wrapper = document.createElement('div');
    wrapper.className = 'flex items-center gap-1 shrink-0';
    wrapper.innerHTML = `
        <p data-profile class="px-2 py-2 text-xs sm:text-sm text-slate-600 flex items-center gap-1 max-w-[12rem]">
            <i class="fas fa-user-circle" aria-hidden="true"></i>
            <span class="hidden sm:inline md:hidden xl:inline truncate" data-profile-label aria-hidden="true"></span>
            <span class="sr-only" data-profile-description></span></p>
        <a href="/app/notificacoes" data-bell aria-label="Notificações" class="relative px-2 py-2 rounded-md text-slate-600 hover:bg-slate-100${canOpen(getProfile(), 'notificacoes') ? '' : ' hidden'}">
            <i class="fas fa-bell" aria-hidden="true"></i>
            <span data-unread class="hidden absolute -top-0.5 -right-0.5 bg-red-600 text-white text-[10px] font-bold rounded-full px-1.5 leading-4"></span></a>
        <button type="button" data-logout class="px-2 py-2 rounded-md text-xs sm:text-sm text-slate-700 hover:bg-slate-100 flex items-center gap-1">
            <i class="fas fa-right-from-bracket" aria-hidden="true"></i><span>Sair</span></button>`;
    container.prepend(wrapper);
    const label = wrapper.querySelector('[data-profile-label]');
    const description = wrapper.querySelector('[data-profile-description]');
    const bell = wrapper.querySelector('[data-bell]');
    const update = () => {
        const profile = getProfile();
        label.textContent = profile.label;
        description.textContent = describe(profile);
        wrapper.querySelector('[data-profile]').title = describe(profile);
        // Perfil sem caixa de notificações (ex.: administrador do sistema): sem sino e sem chamada.
        const hasInbox = canOpen(profile, 'notificacoes');
        bell.classList.toggle('hidden', !hasInbox);
        if (hasInbox) refreshBell(bell);
    };
    const exit = wrapper.querySelector('[data-logout]');
    exit.addEventListener('click', async () => {
        exit.disabled = true;
        await logout();
    });
    window.addEventListener('healthos:profile', update);
    window.addEventListener('healthos:inbox-changed', () => refreshBell(bell));
    update();
}
