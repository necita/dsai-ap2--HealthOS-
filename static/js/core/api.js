// Cliente HTTP único para a API do HealthOS.
export const API_BASE = `${window.location.origin}/api/v1`;

// Cabeçalho exigido pelo backend em POST/PUT/PATCH/DELETE (proteção CSRF, RS-07). Um site de outra
// origem não consegue enviá-lo sem permissão de CORS. Vai em todas as requisições, por simplicidade.
export const CSRF_HEADER = { 'X-HealthOS-Request': '1' };

// Navegação isolada num objeto para os testes observarem o redirecionamento sem um navegador real.
export const browser = { go: url => window.location.assign(url), replace: url => window.location.replace(url) };

function formatErrorDetail(detail) {
    if (Array.isArray(detail)) {
        // Erros de validação do FastAPI: [{loc: ["body", "campo"], msg: "..."}]
        return detail.map(item => {
            const field = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : '';
            return `${field ? `${field}: ` : ''}${item.msg || JSON.stringify(item)}`;
        }).join('; ');
    }
    if (detail && typeof detail === 'object') return JSON.stringify(detail);
    return detail;
}

/** Leva ao login guardando a página atual em ?next= (exceto quando já se está no login). */
export function redirectToLogin() {
    if (window.location.pathname === '/login') return;
    const next = `${window.location.pathname}${window.location.search}`;
    browser.go(`/login?next=${encodeURIComponent(next)}`);
}

/**
 * Faz uma requisição JSON. `endpoint` é relativo a /api/v1, a menos que comece
 * com "/" e `{ root: true }` seja informado (ex.: /status, /metrics).
 * A sessão viaja no cookie HttpOnly `hos_session` (o script não o lê). Resposta 401 fora do
 * próprio login significa sessão ausente ou expirada: vai para /login.
 */
export async function apiCall(endpoint, method = 'GET', body = null, { root = false } = {}) {
    const options = {
        method, credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', ...CSRF_HEADER },
    };
    if (body) options.body = JSON.stringify(body);

    let response;
    try {
        response = await fetch(`${root ? window.location.origin : API_BASE}${endpoint}`, options);
    } catch {
        throw new Error('Não foi possível conectar à API. Verifique sua conexão e tente novamente.');
    }

    if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        if (response.status === 401 && (root || endpoint !== '/auth/login')) redirectToLogin();
        const error = new Error(formatErrorDetail(err.detail) || `Falha na requisição (HTTP ${response.status})`);
        error.status = response.status;
        throw error;
    }
    if (response.status === 204) return null;
    return response.json();
}
