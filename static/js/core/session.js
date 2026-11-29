// Identidade da sessão (ADR-031): o perfil exibido vem de GET /api/v1/auth/me, nunca de uma escolha
// feita no navegador. O backend continua decidindo o acesso; aqui só se monta a navegação.
import { apiCall } from './api.js';
import { pagesForProfile } from './role-nav.js';

export const PROFILE_STORAGE_KEY = 'healthos.profile';

const ROLE_LABELS = {
    MEDICO: 'Médico(a)', PROFISSIONAL_SAUDE: 'Profissional de saúde', ENFERMAGEM: 'Enfermagem',
    LABORATORIO: 'Laboratório', FARMACIA: 'Farmácia', ADMINISTRATIVO: 'Administrativo',
    PACIENTE: 'Paciente', ADMIN_SISTEMA: 'Administrador',
};
// Perfis cujo tipo profissional é fixo; os demais consultam o cadastro do profissional vinculado.
const ROLE_PROFESSIONAL_TYPE = { MEDICO: 'MEDICO', ENFERMAGEM: 'ENFERMEIRO' };
// Perfis que trabalham pela caixa do setor, mesmo quando têm um profissional vinculado.
const SECTOR_ROLES = new Set(['LABORATORIO', 'FARMACIA', 'ADMINISTRATIVO', 'ADMIN_SISTEMA']);

export function roleLabel(role) {
    return ROLE_LABELS[role] || 'Perfil';
}

/** Perfil de navegação (caixa de entrada, sugestões do menu) a partir da identidade da sessão. */
export async function profileFromSession(me) {
    const base = { user_id: me.user_id, role: me.role, label: me.full_name, is_demo: Boolean(me.is_demo),
                   permissions: Array.isArray(me.permissions) ? me.permissions : [] };
    if (me.role === 'PACIENTE') return { ...base, audience: 'PACIENTE', recipient_id: me.patient_id };
    if (me.professional_id && !SECTOR_ROLES.has(me.role)) {
        let type = ROLE_PROFESSIONAL_TYPE[me.role];
        if (!type) {
            try { type = (await apiCall(`/professionals/${me.professional_id}`)).professional_type; } catch { type = 'OUTRO'; }
        }
        return { ...base, audience: 'PROFISSIONAL', recipient_id: me.professional_id, professional_type: type || 'OUTRO' };
    }
    return { ...base, audience: 'SETOR', sector: me.sector || 'ADMINISTRACAO' };
}

export function storeProfile(profile) {
    try {
        if (profile) localStorage.setItem(PROFILE_STORAGE_KEY, JSON.stringify(profile));
        else localStorage.removeItem(PROFILE_STORAGE_KEY);
    } catch { /* armazenamento indisponível: a página usa o perfil padrão */ }
}

/** O perfil tem a permissão? Só decide o que a tela mostra; o backend confere de novo em toda chamada. */
export function can(profile, permission) {
    return Array.isArray(profile?.permissions) && profile.permissions.includes(permission);
}

/** Filtro da própria agenda: sem autorização explícita (agenda:all), o profissional consulta só a dele. */
export function ownAgendaFilter(profile) {
    if (can(profile, 'agenda:all') || profile?.audience !== 'PROFISSIONAL' || !profile.recipient_id) return {};
    return { professional_id: profile.recipient_id };
}

/** Perfis com escopo assistencial (só pacientes vinculados): listas gerais pedem um paciente. */
export function isCareScoped(profile) {
    return ['PROFISSIONAL_SAUDE', 'ENFERMAGEM'].includes(profile?.role);
}

/** Página inicial do perfil: a primeira tela da lista do papel. */
export function homeFor(profile) {
    const first = pagesForProfile(profile)[0];
    return !first || first === 'portal' ? '/' : `/app/${first}`;
}

/** Destino pedido em ?next=: só caminhos internos do próprio site (nunca outro domínio nem /login). */
export function safeNext(value) {
    if (!value || !value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\')) return null;
    try {
        const url = new URL(value, window.location.origin);
        if (url.origin !== window.location.origin || url.pathname === '/login') return null;
        return `${url.pathname}${url.search}${url.hash}`;
    } catch {
        return null;
    }
}
