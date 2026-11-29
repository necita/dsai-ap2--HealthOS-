// Usuários e acessos (ADMIN): contas individuais, perfil e vínculo, ativação e desativação.
// Só usa rotas de /admin (user:read, user:write, role:assign). Não há cadastro público.
import { apiCall } from '../core/api.js';
import { closeModal, enableModalDismiss, escapeHtml, openModal, renderEmpty, renderLoading, showResult, toast }
    from '../core/dom.js';
import { renderNav, renderDemoBanner } from '../core/layout.js';
import { fillSelect } from '../core/labels.js';
import { roleLabel } from '../core/session.js';
import { SECTORS } from '../components/profile.js';

const $ = id => document.getElementById(id);
const ROLES = ['MEDICO', 'PROFISSIONAL_SAUDE', 'ENFERMAGEM', 'LABORATORIO', 'FARMACIA', 'ADMINISTRATIVO', 'PACIENTE',
               'ADMIN_SISTEMA'];
// Vínculo pedido por perfil (mesma regra do backend, LINK_RULES): o servidor confere de novo.
const LINKS = {
    MEDICO: { professional: ['MEDICO'] },
    PROFISSIONAL_SAUDE: { professional: ['PSICOLOGO', 'NUTRICIONISTA', 'FISIOTERAPEUTA'] },
    ENFERMAGEM: { professional: ['ENFERMEIRO'], sector: ['ENFERMAGEM'] },
    FARMACIA: { professional: ['FARMACEUTICO'], sector: ['FARMACIA'] },
    LABORATORIO: { sector: ['LABORATORIO'] },
    ADMINISTRATIVO: { sector: ['ADMINISTRACAO', 'RECEPCAO'] },
    PACIENTE: { patient: true },
    ADMIN_SISTEMA: {},
};
const state = { users: [], professionals: [], editing: null };

function linkText(user) {
    if (user.patient_id) return 'Cadastro de paciente';
    const professional = state.professionals.find(p => p.id === user.professional_id);
    if (professional) return professional.full_name;
    if (user.sector) return SECTORS[user.sector] || user.sector;
    return '—';
}

function renderUsers() {
    const body = $('users');
    const role = $('f-role').value;
    const rows = state.users.filter(u => !role || u.role === role);
    if (!rows.length) {
        body.innerHTML = '<tr><td colspan="6"></td></tr>';
        return renderEmpty(body.querySelector('td'), 'Nenhuma conta para o filtro escolhido.');
    }
    body.innerHTML = rows.map(u => `<tr class="border-b last:border-0">
        <td class="py-2 pr-3">${escapeHtml(u.full_name)}</td>
        <td class="py-2 pr-3 break-all">${escapeHtml(u.email)}</td>
        <td class="py-2 pr-3">${escapeHtml(u.role ? roleLabel(u.role) : 'Sem perfil (pendente)')}</td>
        <td class="py-2 pr-3">${escapeHtml(linkText(u))}</td>
        <td class="py-2 pr-3">${u.is_active
            ? '<span class="flag flag-normal"><i class="fas fa-circle-check" aria-hidden="true"></i>Ativa</span>'
            : '<span class="flag flag-attention"><i class="fas fa-circle-pause" aria-hidden="true"></i>Inativa</span>'}</td>
        <td class="py-2 pr-3"><div class="flex flex-wrap gap-2">
            <button type="button" data-act="role" data-id="${escapeHtml(u.id)}" class="text-xs font-semibold text-blue-700 hover:underline">Perfil e vínculo<span class="sr-only"> de ${escapeHtml(u.full_name)}</span></button>
            <button type="button" data-act="${u.is_active ? 'deactivate' : 'activate'}" data-id="${escapeHtml(u.id)}"
                class="text-xs font-semibold ${u.is_active ? 'text-red-700' : 'text-green-700'} hover:underline">${u.is_active ? 'Desativar' : 'Reativar'}<span class="sr-only"> ${escapeHtml(u.full_name)}</span></button>
        </div></td></tr>`).join('');
}

async function loadUsers() {
    const body = $('users');
    body.innerHTML = '<tr><td colspan="6"></td></tr>';
    renderLoading(body.querySelector('td'));
    try {
        state.users = await apiCall('/admin/users/');
        renderUsers();
    } catch (err) {
        body.innerHTML = '<tr><td colspan="6"></td></tr>';
        renderEmpty(body.querySelector('td'), `Erro: ${err.message}`);
    }
}

function professionalOptions(types) {
    return '<option value="">Selecione</option>' + state.professionals.filter(p => types.includes(p.professional_type))
        .map(p => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.full_name)} · ${escapeHtml(p.registry_number)}</option>`).join('');
}

/** Mostra só os campos de vínculo do perfil escolhido. */
function syncLinkFields(form, prefix) {
    const rule = LINKS[$(`${prefix}-role`).value] || {};
    form.querySelectorAll('[data-link]').forEach(field => { field.hidden = !rule[field.dataset.link]; });
    if (rule.professional) $(`${prefix}-professional`).innerHTML = professionalOptions(rule.professional);
    if (rule.sector) fillSelect($(`${prefix}-sector`), Object.fromEntries(rule.sector.map(s => [s, SECTORS[s] || s])));
}

function linkBody(prefix) {
    const rule = LINKS[$(`${prefix}-role`).value] || {};
    return {
        role: $(`${prefix}-role`).value,
        professional_id: rule.professional ? ($(`${prefix}-professional`).value || null) : null,
        sector: rule.sector ? $(`${prefix}-sector`).value : null,
        patient_id: rule.patient ? ($(`${prefix}-patient`).value.trim() || null) : null,
    };
}

function openRole(id) {
    const user = state.users.find(u => u.id === id);
    if (!user) return;
    state.editing = user;
    $('role-user').textContent = `${user.full_name} · ${user.email}`;
    $('r-role').value = user.role || 'ADMINISTRATIVO';
    syncLinkFields($('form-role'), 'r');
    if (user.professional_id) $('r-professional').value = user.professional_id;
    if (user.sector && [...$('r-sector').options].some(o => o.value === user.sector)) $('r-sector').value = user.sector;
    $('r-patient').value = user.patient_id || '';
    $('role-feedback').classList.add('hidden');
    openModal('modal-role');
}

async function setActive(id, active) {
    try {
        if (active) await apiCall(`/admin/users/${id}`, 'PATCH', { is_active: true });
        else await apiCall(`/admin/users/${id}`, 'DELETE');
        toast(active ? 'Conta reativada.' : 'Conta desativada.', 'success');
        loadUsers();
    } catch (err) {
        toast(err.message, 'error');
    }
}

async function init() {
    renderNav('usuarios');
    renderDemoBanner();
    enableModalDismiss();
    const roleOptions = Object.fromEntries(ROLES.map(r => [r, roleLabel(r)]));
    fillSelect($('f-role'), roleOptions, 'Todos');
    fillSelect($('r-role'), roleOptions);
    fillSelect($('n-role'), roleOptions);
    try {
        state.professionals = (await apiCall('/professionals?status=ATIVO&limit=100')).items;
    } catch { state.professionals = []; }

    $('f-role').addEventListener('change', renderUsers);
    $('r-role').addEventListener('change', () => syncLinkFields($('form-role'), 'r'));
    $('n-role').addEventListener('change', () => syncLinkFields($('form-new'), 'n'));
    $('btn-new')?.addEventListener('click', () => {
        $('form-new').reset();
        $('n-role').value = 'ADMINISTRATIVO';
        syncLinkFields($('form-new'), 'n');
        $('new-feedback').classList.add('hidden');
        openModal('modal-new');
    });
    $('form-role').addEventListener('submit', async event => {
        event.preventDefault();
        try {
            await apiCall(`/admin/users/${state.editing.id}/role`, 'PUT', linkBody('r'));
            closeModal('modal-role');
            toast('Perfil atualizado.', 'success');
            loadUsers();
        } catch (err) {
            showResult($('role-feedback'), err.message, false);
        }
    });
    $('form-new').addEventListener('submit', async event => {
        event.preventDefault();
        try {
            await apiCall('/admin/users/', 'POST', {
                full_name: $('n-name').value.trim(), email: $('n-email').value.trim(),
                cpf: $('n-cpf').value.replace(/\D/g, ''), password: $('n-password').value, ...linkBody('n'),
            });
            closeModal('modal-new');
            toast('Conta criada.', 'success');
            loadUsers();
        } catch (err) {
            showResult($('new-feedback'), err.message, false);
        }
    });
    document.addEventListener('click', event => {
        const act = event.target.closest('[data-act]');
        if (act?.dataset.act === 'role') openRole(act.dataset.id);
        if (act?.dataset.act === 'deactivate') setActive(act.dataset.id, false);
        if (act?.dataset.act === 'activate') setActive(act.dataset.id, true);
    });
    await loadUsers();
}

init().catch(err => toast(err.message, 'error'));
