// Redefinição de senha pelo link recebido (/redefinir-senha#token=..., SPEC 2026-11-27).
// O token vem depois do "#": o navegador não o envia ao servidor ao abrir a página. Ele é tirado do
// endereço assim que lido e só vai no corpo de POST /api/v1/auth/password-reset/confirm.
import { apiCall } from '../core/api.js';
import { passwordError } from '../core/validation.js';

const form = document.getElementById('reset-form');
const password = document.getElementById('reset-password');
const confirmation = document.getElementById('reset-password-confirmation');
const error = document.getElementById('reset-error');
const submit = document.getElementById('reset-submit');
const done = document.getElementById('reset-done');

export function readToken(hash = window.location.hash) {
    const value = new URLSearchParams(String(hash || '').replace(/^#/, '')).get('token') || '';
    return /^[A-Za-z0-9_-]{20,200}$/.test(value) ? value : '';
}

const token = readToken();
try { window.history.replaceState(null, '', window.location.pathname); } catch { /* sem histórico */ }
if (!token) error.textContent = 'Link inválido ou incompleto. Peça um novo link de recuperação.';

form.addEventListener('submit', async event => {
    event.preventDefault();
    error.textContent = '';
    if (!token) {
        error.textContent = 'Link inválido ou incompleto. Peça um novo link de recuperação.';
        return;
    }
    const problem = passwordError(password.value) || (password.value !== confirmation.value ? 'As senhas não conferem.' : '');
    if (problem) {
        error.textContent = problem;
        password.focus();
        return;
    }
    submit.disabled = true;
    try {
        await apiCall('/auth/password-reset/confirm', 'POST', { token, new_password: password.value });
        form.hidden = true;
        done.hidden = false;
    } catch (failure) {
        error.textContent = failure.message;
    } finally {
        submit.disabled = false;
        password.value = '';
        confirmation.value = '';
    }
});
