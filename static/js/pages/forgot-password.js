// "Esqueci minha senha" (/recuperar-senha, SPEC 2026-11-27). A resposta é sempre a mesma: a página
// nunca indica se o e-mail tem conta.
import { apiCall } from '../core/api.js';

const form = document.getElementById('forgot-form');
const email = document.getElementById('forgot-email');
const error = document.getElementById('forgot-error');
const submit = document.getElementById('forgot-submit');
const success = document.getElementById('forgot-success');
const unavailable = document.getElementById('forgot-unavailable');

function disable() {
    form.hidden = true;
    unavailable.hidden = false;
}

form.addEventListener('submit', async event => {
    event.preventDefault();
    error.textContent = '';
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value.trim())) {
        error.textContent = 'Informe um e-mail válido.';
        email.focus();
        return;
    }
    submit.disabled = true;
    try {
        const result = await apiCall('/auth/password-reset/request', 'POST', { email: email.value.trim() });
        form.hidden = true;
        success.textContent = result.detail;
        success.hidden = false;
    } catch (failure) {
        if (failure.status === 403) disable();
        else error.textContent = failure.message;
    } finally {
        submit.disabled = false;
    }
});

export const ready = apiCall('/auth/features')
    .then(features => { if (!features.password_reset_enabled) disable(); })
    .catch(() => null);
