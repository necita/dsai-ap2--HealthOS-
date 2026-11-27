// Página de cadastro público (/cadastro, SPEC 2026-11-27). Envia só para POST /api/v1/auth/register;
// a conta fica pendente até a aprovação. As validações aqui só ajudam: o backend decide.
import { apiCall } from '../core/api.js';
import { signupErrors } from '../core/validation.js';

const form = document.getElementById('signup-form');
const error = document.getElementById('signup-error');
const submit = document.getElementById('signup-submit');
const success = document.getElementById('signup-success');
const unavailable = document.getElementById('signup-unavailable');

function values() {
    const field = name => form.querySelector(`[name="${name}"]`)?.value || '';
    return {
        full_name: field('full_name').trim(),
        email: field('email').trim(),
        cpf: field('cpf'),
        phone: field('phone'),
        account_type: form.querySelector('[name="account_type"]:checked')?.value || '',
        password: field('password'),
        password_confirmation: field('password_confirmation'),
        fictitious_data: Boolean(form.querySelector('[name="fictitious_data"]')?.checked),
        website: field('website'),
    };
}

function showErrors(errors) {
    form.querySelectorAll('[data-error]').forEach(slot => { slot.textContent = errors[slot.dataset.error] || ''; });
    form.querySelectorAll('input[name]').forEach(input => {
        if (input.type !== 'radio') input.setAttribute('aria-invalid', String(Boolean(errors[input.name])));
    });
    const first = Object.keys(errors)[0];
    if (first) form.querySelector(`[name="${first}"]`)?.focus();
}

function disable(message) {
    form.hidden = true;
    unavailable.hidden = false;
    if (message) unavailable.firstChild.textContent = `${message} `;
}

form.addEventListener('submit', async event => {
    event.preventDefault();
    error.textContent = '';
    const body = values();
    const errors = signupErrors(body);
    showErrors(errors);
    if (Object.keys(errors).length) return;
    submit.disabled = true;
    try {
        const result = await apiCall('/auth/register', 'POST', body);
        form.reset();
        form.hidden = true;
        success.textContent = result.detail;
        success.hidden = false;
        success.focus?.();
    } catch (failure) {
        if (failure.status === 403) disable(failure.message);
        else error.textContent = failure.message;
    } finally {
        submit.disabled = false;
        form.querySelectorAll('input[type="password"]').forEach(input => { input.value = ''; });
    }
});

// O backend também recusa quando desligado; aqui só se evita preencher um formulário inútil.
export const ready = apiCall('/auth/features')
    .then(features => { if (!features.signup_enabled) disable(); })
    .catch(() => null);
