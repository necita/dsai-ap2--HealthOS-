// Agendamento pelo próprio paciente (SPEC 2026-12-01-agendamento-pelo-paciente, ADR-033).
// O paciente vem da sessão no servidor: a reserva (POST /me/appointments) não envia patient_id.
// Médicos: só ativos. Datas e horários: a disponibilidade real do médico (grade menos consultas
// ativas), sem os horários em que o próprio paciente já tem consulta. O servidor revalida tudo.
import { apiCall } from '../core/api.js';
import { escapeHtml, renderEmpty, renderLoading, showResult } from '../core/dom.js';
import { renderNav, renderDemoBanner } from '../core/layout.js';
import { statusBadge } from '../core/labels.js';
import { getProfile } from '../components/profile.js';
import { freeSlotsForPatient } from './portal-care.js';

export const DAYS_AHEAD = 14;
export const NO_DOCTORS = 'Nenhum médico disponível para agendamento no momento.';
// Especialidades fora do agendamento do paciente: não aparecem na seleção e os médicos vinculados a
// elas não são oferecidos, nem em "Todas as especialidades" (só nesta tela; o cadastro e as telas
// administrativas não mudam). Comparação sem acentos, maiúsculas ou espaços nas pontas.
export const HIDDEN_SPECIALTIES = ['Farmácia Clínica'];
const normalize = name => String(name).normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
const HIDDEN = new Set(HIDDEN_SPECIALTIES.map(normalize));
export const isBookableSpecialty = name => Boolean(name) && !HIDDEN.has(normalize(name));
/** Médico oferecido ao paciente: sem especialidade ou com especialidade agendável. */
export const isBookableDoctor = doctor => !doctor.specialty_name || isBookableSpecialty(doctor.specialty_name);
export const NO_DOCTORS_IN_SPECIALTY = 'Nenhum médico ativo nesta especialidade.';
export const NO_SLOTS =`Este médico não tem horários livres nos próximos ${DAYS_AHEAD} dias. Escolha outro médico.`;

const $ = id => document.getElementById(id);
const state = { doctors: [], slotsByDay: new Map(), day: null, slot: null };

const patientId = () => {
    const profile = getProfile();
    return profile?.role === 'PACIENTE' || profile?.audience === 'PACIENTE' ? profile.recipient_id : null;
};
// Os horários vêm sem fuso ("2026-12-03T08:00:00"), no horário da clínica: lidos como texto.
const dayOf = iso => iso.slice(0, 10);
const hourOf = iso => iso.slice(11, 16);
const dayLabel = day => new Date(`${day}T12:00:00`).toLocaleDateString('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit' });
const longDay = day => new Date(`${day}T12:00:00`).toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: 'long' });
const localToday = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const chip = (selected, extra = '') => `px-3 py-2 rounded-lg border text-sm font-semibold transition-colors ${extra} ${selected
    ? 'bg-blue-600 text-white border-blue-600' : 'bg-white text-slate-700 border-slate-300 hover:border-blue-500'}`;
const hint = (text, wide = false) => `<p class="${wide ? 'col-span-full ' : ''}text-sm text-slate-500">${escapeHtml(text)}</p>`;

function selectedDoctor() {
    return state.doctors.find(d => d.id === $('booking-doctor').value) || null;
}

function updateSummary() {
    const doctor = selectedDoctor();
    const ready = Boolean(doctor && state.slot);
    $('booking-submit').disabled = !ready;
    $('booking-summary').classList.toggle('hidden', !ready);
    $('booking-summary').innerHTML = ready
        ? `Consulta com <strong>${escapeHtml(doctor.full_name)}</strong> em <strong>${escapeHtml(longDay(dayOf(state.slot.start_time)))}</strong>, das ${hourOf(state.slot.start_time)} às ${hourOf(state.slot.end_time)}.`
        : '';
}

// ------------------------------------------------------------------ médicos

function renderDoctorOptions() {
    // Para o perfil Paciente a API não expõe specialty_id: o vínculo é pelo nome da especialidade.
    const specialty = $('booking-specialty').value;
    const doctors = state.doctors.filter(d => !specialty || d.specialty_name === specialty);
    const empty = state.doctors.length ? NO_DOCTORS_IN_SPECIALTY : NO_DOCTORS;
    $('booking-doctor').innerHTML = doctors.length
        ? '<option value="">Selecione o médico</option>' + doctors.map(d => `<option value="${escapeHtml(d.id)}">${escapeHtml(d.full_name)}${d.specialty_name ? ` — ${escapeHtml(d.specialty_name)}` : ''}</option>`).join('')
        : `<option value="">${escapeHtml(empty)}</option>`;
    $('booking-doctor').disabled = !doctors.length;
}

function renderPatient() {
    const profile = getProfile();
    $('booking-patient').textContent = patientId() ? (profile.label || 'Paciente da sessão') : 'Conta sem cadastro de paciente vinculado';
}

export async function loadDoctors() {
    let specialties = [];
    try {
        const [page, catalog] = await Promise.all([
            apiCall('/professionals?professional_type=MEDICO&status=ATIVO&limit=100'),
            apiCall('/specialties').catch(() => []),
        ]);
        state.doctors = page.items.filter(isBookableDoctor);
        specialties = catalog.map(s => s.name);
    } catch (err) {
        state.doctors = [];
        showResult($('booking-result'), `Não foi possível carregar os médicos: ${err.message}`, false);
    }
    // Especialidades do catálogo e as que aparecem nos médicos (sem duplicar), em ordem alfabética.
    specialties = [...new Set([...specialties, ...state.doctors.map(d => d.specialty_name)])]
        .filter(isBookableSpecialty)
        .sort((a, b) => a.localeCompare(b, 'pt-BR'));
    $('booking-specialty').innerHTML = '<option value="">Todas as especialidades</option>'
        + specialties.map(s => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join('');
    renderDoctorOptions();
    if (!state.doctors.length) {
        $('booking-dates').innerHTML = hint(NO_DOCTORS);
        $('booking-times').innerHTML = '';
    }
}

// ------------------------------------------------------------ datas e horários

function renderTimes() {
    const times = $('booking-times');
    const slots = state.day ? state.slotsByDay.get(state.day) || [] : [];
    if (!state.day) { times.innerHTML = hint('Escolha uma data.', true); return; }
    if (!slots.length) { times.innerHTML = hint('Não há horários livres nesta data.', true); return; }
    times.innerHTML = slots.map(slot => `<button type="button" data-slot="${escapeHtml(slot.start_time)}"
        aria-pressed="${state.slot?.start_time === slot.start_time}"
        class="${chip(state.slot?.start_time === slot.start_time, 'tabular-nums')}">${hourOf(slot.start_time)}</button>`).join('');
}

function renderDates() {
    const dates = $('booking-dates');
    const days = [...state.slotsByDay.keys()];
    dates.innerHTML = days.length
        ? days.map(day => `<button type="button" data-day="${day}" aria-pressed="${state.day === day}"
            class="${chip(state.day === day)}">${escapeHtml(dayLabel(day))}</button>`).join('')
        : hint(NO_SLOTS);
    renderTimes();
}

export async function loadSlots() {
    const doctorId = $('booking-doctor').value;
    state.slotsByDay = new Map();
    state.slot = null;
    updateSummary();
    if (!doctorId) {
        state.day = null;
        $('booking-dates').innerHTML = hint(state.doctors.length ? 'Escolha o médico para ver as datas disponíveis.' : NO_DOCTORS);
        $('booking-times').innerHTML = '';
        return;
    }
    renderLoading($('booking-dates'), 'Carregando datas...');
    $('booking-times').innerHTML = '';
    try {
        const params = new URLSearchParams({ date_from: localToday(), days: DAYS_AHEAD });
        const all = await apiCall(`/professionals/${encodeURIComponent(doctorId)}/availability?${params}`);
        const free = await freeSlotsForPatient(all, patientId());
        free.forEach(slot => {
            const day = dayOf(slot.start_time);
            if (!state.slotsByDay.has(day)) state.slotsByDay.set(day, []);
            state.slotsByDay.get(day).push(slot);
        });
        if (!state.slotsByDay.has(state.day)) state.day = state.slotsByDay.keys().next().value || null;
        renderDates();
    } catch (err) {
        renderEmpty($('booking-dates'), `Erro ao carregar horários: ${err.message}`);
    }
}

// --------------------------------------------------------- minhas consultas

export async function loadMyAppointments() {
    const list = $('my-appointments');
    const own = patientId();
    if (!own) return renderEmpty(list, 'Conta sem cadastro de paciente vinculado.');
    renderLoading(list);
    try {
        const params = new URLSearchParams({ patient_id: own, date_from: localToday(), limit: 50 });
        ['AGENDADA', 'CONFIRMADA', 'EM_ANDAMENTO'].forEach(s => params.append('status', s));
        const page = await apiCall(`/appointments?${params}`);
        if (!page.items.length) return renderEmpty(list, 'Nenhuma consulta futura.');
        list.innerHTML = `<ul class="divide-y">${page.items.map(a => `
            <li class="py-2 text-sm" data-appointment="${escapeHtml(a.id)}">
                <div class="flex justify-between items-center gap-2">
                    <strong class="tabular-nums">${escapeHtml(new Date(`${dayOf(a.start_time)}T12:00:00`).toLocaleDateString('pt-BR'))} · ${hourOf(a.start_time)}</strong>${statusBadge(a.status)}
                </div>
                <div class="text-slate-600">${escapeHtml(a.professional_name || '')}${a.reason ? ` · ${escapeHtml(a.reason)}` : ''}</div>
            </li>`).join('')}</ul>`;
    } catch (err) {
        renderEmpty(list, `Erro: ${err.message}`);
    }
}

// ------------------------------------------------------------------ reserva

async function confirmBooking(event) {
    event.preventDefault();
    const doctor = selectedDoctor();
    const result = $('booking-result');
    if (!doctor || !state.slot) {
        showResult(result, 'Escolha o médico, a data e um horário livre.', false);
        return;
    }
    const button = $('booking-submit');
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    try {
        const appointment = await apiCall('/me/appointments', 'POST', {
            professional_id: doctor.id, start_time: state.slot.start_time,
            reason: $('booking-reason').value.trim() || null,
        });
        showResult(result, `Consulta agendada para ${longDay(dayOf(appointment.start_time))}, às ${hourOf(appointment.start_time)}, com ${appointment.professional_name || doctor.full_name}.`, true);
        $('booking-reason').value = '';
        await Promise.all([loadSlots(), loadMyAppointments()]);
    } catch (err) {
        showResult(result, err.message, false);
        // 409: o horário deixou de estar livre; a lista é recarregada para mostrar os atuais.
        if (err.status === 409) await loadSlots();
    } finally {
        button.removeAttribute('aria-busy');
        updateSummary();
    }
}

// ------------------------------------------------------------------ ligação

$('booking-specialty').addEventListener('change', () => { renderDoctorOptions(); loadSlots(); });
$('booking-doctor').addEventListener('change', () => { $('booking-result').classList.add('hidden'); loadSlots(); });
$('booking-dates').addEventListener('click', event => {
    const button = event.target.closest('[data-day]');
    if (!button) return;
    state.day = button.dataset.day;
    state.slot = null;
    renderDates();
    updateSummary();
});
$('booking-times').addEventListener('click', event => {
    const button = event.target.closest('[data-slot]');
    if (!button) return;
    state.slot = (state.slotsByDay.get(state.day) || []).find(s => s.start_time === button.dataset.slot) || null;
    renderTimes();
    updateSummary();
});
$('booking-form').addEventListener('submit', confirmBooking);
window.addEventListener('healthos:profile', () => { renderPatient(); loadMyAppointments(); });

renderNav('agendar');
renderDemoBanner();
renderPatient();
export const ready = Promise.all([loadDoctors(), loadMyAppointments()]);
