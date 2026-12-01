// Telas de cada perfil (SPEC/2026-11-27-separacao-dos-perfis.md). Lista FECHADA por papel da sessão:
// o menu mostra só estas telas e uma tela fora da lista leva à página inicial do perfil. É a camada
// visual; quem decide o acesso continua sendo o backend (ADR-031, care_scope.py, patient_scope.py).

export const ROLE_PAGES = {
    // Agendar: autoatendimento do paciente (SPEC 2026-12-01-agendamento-pelo-paciente, ADR-033).
    PACIENTE: ['painel', 'agendar', 'notificacoes', 'profissionais'],
    MEDICO: ['painel', 'portal', 'prontuario', 'consultas', 'laboratorio', 'alertas', 'assistente', 'busca',
             'notificacoes', 'profissionais'],
    PROFISSIONAL_SAUDE: ['painel', 'prontuario', 'consultas', 'alertas', 'assistente', 'notificacoes', 'profissionais'],
    ENFERMAGEM: ['portal', 'painel', 'prontuario', 'consultas', 'laboratorio', 'alertas', 'assistente', 'notificacoes',
                 'profissionais'],
    LABORATORIO: ['laboratorio', 'notificacoes'],
    FARMACIA: ['painel', 'farmacia', 'alertas', 'relatorios', 'notificacoes'],
    ADMINISTRATIVO: ['painel', 'consultas', 'financeiro', 'relatorios', 'busca', 'profissionais', 'notificacoes'],
    // ADMIN: acesso total (o portal é a tela de atendimento dos profissionais; não tem caixa de setor).
    ADMIN_SISTEMA: ['painel', 'usuarios', 'prontuario', 'consultas', 'laboratorio', 'farmacia', 'financeiro',
                    'relatorios', 'alertas', 'assistente', 'busca', 'auditoria', 'profissionais', 'status'],
};

/** Telas do perfil, na ordem do menu; a primeira é a página inicial. Perfil sem papel: nenhuma. */
export function pagesForProfile(profile) {
    const pages = ROLE_PAGES[profile?.role] || [];
    // Psicologia tem visão própria no portal; os demais profissionais de saúde não usam o portal.
    if (profile?.role === 'PROFISSIONAL_SAUDE' && profile.professional_type === 'PSICOLOGO') return ['portal', ...pages];
    return pages;
}

export function canOpen(profile, pageId) {
    return pagesForProfile(profile).includes(pageId);
}

/** Id da tela a partir do caminho: "/" é o portal; "/app/<id>" é a tela; o resto não é tela do menu. */
export function pageIdFromPath(pathname) {
    if (pathname === '/' || pathname === '/index.html') return 'portal';
    const match = /^\/app\/([a-z]+)\/?$/.exec(pathname);
    return match ? match[1] : null;
}

/** Visão do Painel do perfil. 'laboratory' não é uma visão: o Painel leva à fila do laboratório. */
export function dashboardViewFor(profile) {
    const byRole = {
        PACIENTE: 'patient', LABORATORIO: 'laboratory', MEDICO: 'professional', PROFISSIONAL_SAUDE: 'professional',
        ENFERMAGEM: 'nursing', FARMACIA: 'pharmacy', ADMINISTRATIVO: 'admin', ADMIN_SISTEMA: 'admin',
    }[profile?.role];
    if (byRole) return byRole;
    // Perfil sem papel (guardado por versões anteriores): pelo público e setor.
    if (profile?.audience === 'PACIENTE') return 'patient';
    if (profile?.sector === 'LABORATORIO') return 'laboratory';
    if (profile?.audience === 'PROFISSIONAL') return profile.professional_type === 'ENFERMEIRO' ? 'nursing' : 'professional';
    return { FARMACIA: 'pharmacy', ENFERMAGEM: 'nursing' }[profile?.sector] || 'admin';
}

/** Visão do portal ("/") do perfil, ou null quando o perfil não usa o portal. */
export function portalViewFor(profile) {
    if (!canOpen(profile, 'portal')) return null;
    if (profile.role === 'ENFERMAGEM') return 'nursing';
    if (profile.role === 'PROFISSIONAL_SAUDE') return 'psychology';
    return 'doctor';
}
