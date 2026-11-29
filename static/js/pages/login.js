// Página de login (/login). A senha vai só para POST /api/v1/auth/login; a sessão volta num cookie
// HttpOnly que o script não lê. O perfil exibido depois vem da resposta do backend.
import { apiCall, browser } from '../core/api.js';
import { homeFor, profileFromSession, safeNext, storeProfile } from '../core/session.js';

const form = document.getElementById('login-form');
const email = document.getElementById('login-email');
const password = document.getElementById('login-password');
const error = document.getElementById('login-error');
const submit = document.getElementById('login-submit');
const next = safeNext(new URLSearchParams(window.location.search).get('next'));

// Recuperação de senha só aparece quando o envio de e-mail está configurado no servidor.
fetch('/api/v1/auth/features', { credentials: 'same-origin' })
    .then(response => (response.ok ? response.json() : null))
    .then(features => { if (features?.password_reset_enabled) document.getElementById('forgot-area').hidden = false; })
    .catch(() => { /* sem resposta: o link continua oculto */ });

async function enter(me) {
    const profile = await profileFromSession(me);
    storeProfile(profile);
    browser.go(next || homeFor(profile));
}

form.addEventListener('submit', async event => {
    event.preventDefault();
    error.textContent = '';
    if (!email.value.trim() || !password.value) {
        error.textContent = 'Informe o e-mail e a senha.';
        (email.value.trim() ? password : email).focus();
        return;
    }
    submit.disabled = true;
    try {
        const me = await apiCall('/auth/login', 'POST', { email: email.value.trim(), password: password.value });
        password.value = '';
        await enter(me);
    } catch (failure) {
        password.value = '';
        error.textContent = failure.message;
        password.focus();
        submit.disabled = false;
    }
});

// Quem já tem sessão válida não precisa entrar de novo.
export const ready = apiCall('/auth/me').then(me => (me?.user_id ? enter(me) : null)).catch(() => null);
email.focus();
