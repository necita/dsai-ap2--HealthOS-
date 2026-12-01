// Painéis por perfil: paciente, profissional, enfermagem, farmácia e administração.
import { apiCall } from '../core/api.js';
import { escapeHtml, formatDate, formatDateTime, formatMoney, renderEmpty, renderLoading, toast } from '../core/dom.js';
import { renderNav, renderDemoBanner } from '../core/layout.js';
import { APPOINTMENT_STATUS, EXAM_STATUS, INVOICE_STATUS, flagBadge, patientAlertList, statusBadge } from '../core/labels.js';
import { renderBarChart } from '../components/bar-chart.js';
import { renderLineChart } from '../components/line-chart.js';
import { createPatientPicker } from '../components/patient-picker.js';
import { getProfile } from '../components/profile.js';
import { canOpen, dashboardViewFor } from '../core/role-nav.js';
import { can } from '../core/session.js';
import { renderNursingBoard } from './dashboard-nursing.js';

const $ = id => document.getElementById(id);
const BANDS = {
    BOM: { label: 'Bom acompanhamento', icon: 'fa-circle-check', meter: 'meter-good' },
    ATENCAO: { label: 'Atenção', icon: 'fa-circle-exclamation', meter: 'meter-attention' },
    INSUFICIENTE: { label: 'Acompanhamento insuficiente', icon: 'fa-triangle-exclamation', meter: 'meter-critical' },
    SEM_DADOS: { label: 'Sem dados', icon: 'fa-circle-question', meter: 'meter-na' },
};
const state = { view: null, patientId: null, professionalId: null, professionals: [] };
// Visões que só o ADMIN alterna (acesso a todos os painéis).
const ADMIN_VIEWS = { admin: 'Administração', professional: 'Profissional', patient: 'Paciente', nursing: 'Enfermagem',
                      pharmacy: 'Farmácia' };
const SHORTCUTS = [['usuarios', 'fa-users-gear', 'Usuários e acessos'], ['consultas', 'fa-calendar-days', 'Consultas'], ['financeiro', 'fa-file-invoice-dollar', 'Financeiro'],
    ['relatorios', 'fa-file-lines', 'Relatórios'], ['profissionais', 'fa-user-doctor', 'Profissionais'],
    ['auditoria', 'fa-clipboard-list', 'Auditoria'], ['status', 'fa-heart-pulse', 'Status do sistema']];
const fmt = value => Number(value).toLocaleString('pt-BR', { maximumFractionDigits: 1 });
const card = (title, body, extra = '') => `<div class="glass-card rounded-2xl p-5 ${extra}"><h3 class="font-bold text-slate-800 mb-3">${title}</h3>${body}</div>`;
const tile = (label, value, hint = '') => `<div class="glass-card rounded-2xl p-4">
    <div class="text-xs text-slate-500">${escapeHtml(label)}</div>
    <div class="text-2xl font-semibold text-slate-900">${escapeHtml(value)}</div>
    ${hint ? `<div class="text-xs text-slate-500 mt-1">${hint}</div>` : ''}</div>`;
const bandOf = score => score == null ? 'SEM_DADOS' : score >= 80 ? 'BOM' : score >= 60 ? 'ATENCAO' : 'INSUFICIENTE';
const meter = score => `<div class="meter ${BANDS[bandOf(score)].meter}" role="meter" aria-valuemin="0" aria-valuemax="100"
    aria-label="Health Score: ${score == null ? 'sem dados' : `${score} de 100`}"
    aria-valuenow="${score ?? 0}"><span style="width:${score ?? 0}%"></span></div>`;
const toItems = counts => Object.entries(counts).map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value);
const labelOf = (dictionary, key) => dictionary[key]?.label || key;

// --------------------------------------------------------------- Health Score

function healthScoreCard(hs) {
    const band = BANDS[hs.band || 'SEM_DADOS'];
    return card('Health Score <span class="text-sm font-normal text-slate-500">(indicador de acompanhamento)</span>', `
        <div class="flex flex-wrap items-center gap-6 mb-4">
            <div class="text-5xl font-semibold text-slate-900">${hs.score ?? '—'}<span class="text-lg text-slate-500">/100</span></div>
            <div class="flex-1 min-w-[12rem]">
                ${meter(hs.score)}
                <div class="text-sm text-slate-700 mt-2"><i class="fas ${band.icon}" aria-hidden="true"></i> ${band.label}</div>
            </div>
        </div>
        <ul class="space-y-3">${hs.components.map(c => `
            <li>
                <div class="flex justify-between text-sm"><span class="font-medium text-slate-700">${escapeHtml(c.label)}</span>
                    <span class="tabular-nums text-slate-600">${c.applicable ? c.score : 'não aplicável'}</span></div>
                ${c.applicable ? meter(c.score) : '<div class="meter meter-na"></div>'}
                <div class="text-xs text-slate-500 mt-1">${escapeHtml(c.explanation)}</div>
            </li>`).join('')}</ul>
        <p class="text-xs text-amber-700 mt-4"><i class="fas fa-circle-info" aria-hidden="true"></i> ${escapeHtml(hs.disclaimer)}</p>`);
}

// ----------------------------------------------------------------- visões

const RENDER = {
    async patient(board) {
        if (!state.patientId) return renderEmpty(board, 'Escolha um paciente para ver o painel.');
        // O próprio paciente vê só o que o escopo dele permite: sem os alertas criados pela equipe
        // (/admin/alerts, permissão alert:read) e sem o atalho para o prontuário completo, que usa
        // evoluções e linha do tempo (restritos aos profissionais).
        const ownPanel = getProfile().role === 'PACIENTE';
        const [d, patientAlerts] = await Promise.all([
            apiCall(`/dashboards/patient/${state.patientId}`),
            // Alertas criados pelo portal (/admin/alerts), fora dos alertas por regra (L5).
            ownPanel ? [] : apiCall(`/admin/alerts/patient/${state.patientId}/active`).catch(() => []),
        ]);
        const upcomingTotal = d.upcoming_appointments_total ?? d.upcoming_appointments.length;
        // Autoatendimento (ADR-033): só no painel do próprio paciente.
        const booking = ownPanel ? `
            <div class="glass-card rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
                <div><div class="font-bold text-slate-800">Precisa de uma consulta?</div>
                    <div class="text-sm text-slate-600">Escolha a especialidade, o médico e um horário livre.</div></div>
                <a href="/app/agendar" data-booking-link class="inline-flex items-center gap-2 bg-blue-600 text-white px-4 py-2 rounded-xl font-bold hover:bg-blue-700">
                    <i class="fas fa-calendar-plus" aria-hidden="true"></i>Agendar consulta</a>
            </div>` : '';
        board.innerHTML = `${booking}
            <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
                ${tile('Paciente', d.patient_name, `${d.age} anos`)}
                ${tile('Próximas consultas', String(upcomingTotal))}
                ${tile('Medicamentos em uso', String(d.medications_in_use.length))}
                ${tile('Notificações não lidas', String(d.unread_notifications))}
            </div>
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                ${healthScoreCard(d.health_score)}
                <div class="space-y-4">
                    ${card('Próximas consultas', (d.upcoming_appointments.length ? `<ul class="divide-y">${d.upcoming_appointments.map(a => `
                        <li class="py-2 flex justify-between gap-2 text-sm"><span>${formatDateTime(a.start_time)} · ${escapeHtml(a.professional_name || '')}</span>${statusBadge(a.status)}</li>`).join('')}</ul>`
                        : '<p class="text-sm text-slate-500">Nenhuma consulta futura.</p>'))}
                    ${card('Medicamentos em uso', d.medications_in_use.length ? `<ul class="space-y-1 text-sm">${d.medications_in_use.map(m => `
                        <li>${escapeHtml(m.medication_name || '')} — ${escapeHtml(m.dose)}, ${escapeHtml(m.frequency)}</li>`).join('')}</ul>`
                        : '<p class="text-sm text-slate-500">Nenhum.</p>')}
                    ${card('Alertas abertos', (d.open_alerts.length ? `<ul class="space-y-1 text-sm">${d.open_alerts.map(a => `
                        <li><i class="fas fa-triangle-exclamation text-slate-500" aria-hidden="true"></i> ${escapeHtml(a.title)}</li>`).join('')}</ul>`
                        : '<p class="text-sm text-slate-500">Nenhum alerta por regra aberto.</p>')
                        + (patientAlerts.length ? `<p class="text-xs font-semibold text-slate-600 mt-3 mb-1">Alertas do paciente</p>${patientAlertList(patientAlerts)}` : ''))}
                </div>
            </div>
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                ${card('Exames recentes', d.recent_exams.length ? `<ul class="divide-y">${d.recent_exams.map(e => `
                    <li class="py-2 text-sm"><div class="flex justify-between gap-2"><strong>${escapeHtml(e.exam_name)}</strong>
                        <span class="text-slate-500">${formatDate(e.released_at)}</span></div>
                        <div class="flex flex-wrap gap-2 mt-1">${e.results.map(r => `<span>${escapeHtml(r.analyte_name)} ${fmt(r.value)} ${escapeHtml(r.unit)} ${flagBadge(r.flag)}</span>`).join('')}</div></li>`).join('')}</ul>`
                    : '<p class="text-sm text-slate-500">Nenhum resultado liberado.</p>')}
                ${card('Sinais vitais (última medida)', d.vitals.length ? `<ul class="grid grid-cols-2 gap-2 text-sm">${d.vitals.filter(v => v.metric !== 'height_cm').map(v => `
                    <li><div class="text-xs text-slate-500">${escapeHtml(v.label)}</div><strong>${fmt(v.latest)}</strong> ${escapeHtml(v.unit)} ${v.flag ? flagBadge(v.flag) : ''}</li>`).join('')}</ul>`
                    : '<p class="text-sm text-slate-500">Sem medições.</p>')}
            </div>
            ${ownPanel ? '' : `<a href="/app/prontuario?patient=${encodeURIComponent(d.patient_id)}" class="inline-block text-sm text-blue-700 font-semibold hover:underline">Abrir prontuário completo</a>`}`;
    },

    async professional(board) {
        if (!state.professionalId) return renderEmpty(board, 'Escolha um profissional para ver o painel.');
        const d = await apiCall(`/dashboards/professional/${state.professionalId}`);
        const rate = d.attendance_rate_30d == null ? '—' : `${Math.round(d.attendance_rate_30d * 100)}%`;
        board.innerHTML = `
            <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
                ${tile('Consultas hoje', String(d.today.length))}
                ${tile('Próximos 7 dias', String(d.next_7_days), 'agendadas ou confirmadas')}
                ${tile('Pacientes atendidos (30 dias)', String(d.patients_seen_30d))}
                ${tile('Comparecimento (30 dias)', rate, 'finalizadas ÷ (finalizadas + faltas)')}
            </div>
            ${card(`Agenda de hoje — ${escapeHtml(d.professional_name)}`, d.today.length ? `<ul class="divide-y">${d.today.map(a => `
                <li class="py-2 flex flex-wrap justify-between items-center gap-2 text-sm"><span>${new Date(a.start_time).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })} · ${escapeHtml(a.patient_name || '')}</span>
                    <span class="flex items-center gap-2">${statusBadge(a.status)}
                        <a href="/app/prontuario?patient=${encodeURIComponent(a.patient_id)}" class="text-xs font-semibold text-blue-700 hover:underline">Abrir prontuário<span class="sr-only"> de ${escapeHtml(a.patient_name || 'paciente')}</span></a></span></li>`).join('')}</ul>`
                : '<p class="text-sm text-slate-500">Nenhuma consulta hoje.</p>')}
            ${dailyCard('Consultas por dia (últimos 30 dias)', d.daily_30d)}
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                ${card('Exames solicitados por situação', '<div id="chart-exams"></div>')}
                ${card('Resultados recentes fora da referência', d.recent_abnormal_exams.length ? `<ul class="divide-y">${d.recent_abnormal_exams.map(e => `
                    <li class="py-2 text-sm"><strong>${escapeHtml(e.patient_name || '')}</strong> · ${escapeHtml(e.exam_name)}
                        <div class="flex flex-wrap gap-2 mt-1">${e.results.filter(r => r.flag !== 'NORMAL').map(r => `<span>${escapeHtml(r.analyte_name)} ${fmt(r.value)} ${flagBadge(r.flag)}</span>`).join('')}</div></li>`).join('')}</ul>`
                    : '<p class="text-sm text-slate-500">Nenhum.</p>')}
            </div>`;
        renderDaily(d.daily_30d);
        renderBarChart($('chart-exams'), toItems(d.exams_requested).map(i => ({ ...i, label: labelOf(EXAM_STATUS, i.label) })),
                       { ariaLabel: 'Exames solicitados por situação' });
    },

    nursing: board => renderNursingBoard(board, { card, tile }),

    async pharmacy(board) {
        const d = await apiCall('/dashboards/pharmacy');
        board.innerHTML = `
            <div class="grid grid-cols-2 md:grid-cols-5 gap-3">
                ${tile('Itens abaixo do mínimo', String(d.items_below_minimum))}
                ${tile('Itens zerados', String(d.zero_stock))}
                ${tile('Lotes vencendo (30 dias)', String(d.lots_expiring_30d))}
                ${tile('Lotes vencidos com saldo', String(d.lots_expired))}
                ${tile('Receitas na fila', String(d.dispensation_queue))}
            </div>
            ${card(`Unidades dispensadas por dia <span class="text-sm font-normal text-slate-500">(${fmt(d.units_dispensed_30d)} em 30 dias)</span>`, '<div id="chart-dispensed"></div>')}
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                ${card('Mais dispensados (30 dias)', '<div id="chart-top"></div>')}
                ${card('Alertas de estoque e validade', d.open_alerts.length ? `<ul class="space-y-1 text-sm">${d.open_alerts.map(a => `
                    <li>${a.level === 'CRITICO' ? '<span class="flag flag-critical"><i class="fas fa-triangle-exclamation" aria-hidden="true"></i>Crítico</span>' : '<span class="flag flag-attention"><i class="fas fa-circle-exclamation" aria-hidden="true"></i>Atenção</span>'} ${escapeHtml(a.title)}</li>`).join('')}</ul>`
                    : '<p class="text-sm text-slate-500">Nenhum alerta aberto.</p>')}
            </div>
            <a href="/app/farmacia" class="inline-block text-sm text-blue-700 font-semibold hover:underline">Ir para a farmácia</a>`;
        renderLineChart($('chart-dispensed'), [{ name: 'Unidades', color: 'var(--series-1)',
            points: d.daily_30d.map(p => ({ t: new Date(`${p.day}T12:00`), v: p.values.unidades })) }],
            { unit: 'un.', ariaLabel: 'Unidades dispensadas por dia' });
        renderBarChart($('chart-top'), d.top_medications_30d, { unit: 'un.', ariaLabel: 'Medicamentos mais dispensados' });
    },

    // Visão operacional e financeira (D6 = a): sem indicadores clínicos, mesmo agregados.
    async admin(board) {
        const showFinance = can(getProfile(), 'finance:read');
        const [d, finance] = await Promise.all([apiCall('/dashboards/admin'),
            showFinance ? apiCall('/billing/summary').catch(() => null) : null]);
        const money = value => (finance ? formatMoney(value) : '—');
        const shortcut = (href, icon, label) => `<a href="${href}" class="glass-card rounded-2xl p-4 flex items-center gap-3
            text-sm font-semibold text-slate-700 hover:border-blue-500"><i class="fas ${icon} text-blue-600" aria-hidden="true"></i>${label}</a>`;
        board.innerHTML = `
            <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
                ${tile('Pacientes', String(d.counts.patients))}
                ${tile('Consultas (30 dias)', String(Object.values(d.appointments_30d).reduce((a, b) => a + b, 0)))}
                ${showFinance ? tile('A receber', money(finance?.receivable), finance ? `${finance.open_count} fatura(s) em aberto` : 'resumo financeiro indisponível') : ''}
                ${showFinance ? tile('Vencido', money(finance?.overdue), finance ? `${finance.overdue_count} fatura(s) em atraso` : 'resumo financeiro indisponível') : ''}
            </div>
            <nav aria-label="Atalhos administrativos" class="grid grid-cols-2 md:grid-cols-4 gap-3">
                ${SHORTCUTS.filter(([page]) => canOpen(getProfile(), page))
                    .map(([page, icon, label]) => shortcut(`/app/${page}`, icon, label)).join('')}
            </nav>
            ${dailyCard('Consultas por dia (últimos 30 dias)', d.daily_appointments_30d)}
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                ${card('Novos pacientes por mês', '<div id="chart-patients"></div>')}
                ${showFinance ? card('Faturas por situação', '<div id="chart-invoices"></div>') : ''}
                ${card('Alertas abertos por categoria', '<div id="chart-alerts"></div>')}
            </div>`;
        renderDaily(d.daily_appointments_30d);
        renderBarChart($('chart-patients'), d.new_patients_monthly, { ariaLabel: 'Novos pacientes por mês' });
        if (!showFinance) {
            // perfil sem finance:read (ex.: administrador do sistema): sem quadro financeiro
        } else if (finance) {
            renderBarChart($('chart-invoices'), toItems(finance.invoices_by_status).map(i => ({ ...i, label: labelOf(INVOICE_STATUS, i.label) })),
                           { ariaLabel: 'Faturas por situação' });
        } else {
            renderEmpty($('chart-invoices'), 'Resumo financeiro indisponível.');
        }
        renderBarChart($('chart-alerts'), toItems(d.alerts_open.by_category), { ariaLabel: 'Alertas abertos por categoria' });
    },
};

// Gráfico diário com 3 séries + visão em tabela (o verde-água tem contraste < 3:1 e exige
// rótulos visíveis ou tabela; ver validação de paleta no ADR-019).
const DAILY_SERIES = [['FINALIZADA', 'var(--series-1)'], ['CANCELADA', 'var(--series-2)'], ['NAO_COMPARECEU', 'var(--series-3)']];

/** Área do médico: médicos ativos com o ID (para formulários que pedem o médico, como o portal). */
function dailyCard(title, points) {
    const rows = points.filter(p => Object.values(p.values).some(v => v > 0)).map(p => `<tr class="border-b last:border-0">
        <td class="py-1 pr-3">${formatDate(`${p.day}T12:00`)}</td>${DAILY_SERIES.map(([key]) => `<td class="py-1 pr-3 text-right tabular-nums">${p.values[key] || 0}</td>`).join('')}</tr>`).join('');
    return card(title, `<div id="chart-daily"></div>
        <details class="mt-3"><summary class="text-sm text-blue-700 cursor-pointer">Ver como tabela</summary>
            <div class="relative overflow-x-auto mt-2" tabindex="0" role="region" aria-label="Consultas por dia (tabela)"><table class="w-full text-sm"><thead><tr class="text-left text-slate-500 border-b"><th class="py-1 pr-3 font-medium">Dia</th>
                ${DAILY_SERIES.map(([key]) => `<th class="py-1 pr-3 font-medium text-right">${labelOf(APPOINTMENT_STATUS, key)}</th>`).join('')}</tr></thead>
            <tbody>${rows || '<tr><td colspan="4" class="py-2 text-slate-500">Sem consultas no período.</td></tr>'}</tbody></table></div></details>`);
}

function renderDaily(points) {
    renderLineChart($('chart-daily'), DAILY_SERIES.map(([key, color]) => ({
        name: labelOf(APPOINTMENT_STATUS, key), color,
        points: points.map(p => ({ t: new Date(`${p.day}T12:00`), v: p.values[key] || 0 })),
    })), { ariaLabel: 'Consultas por dia' });
}

// --------------------------------------------------------- seleção de visão

async function renderSubject() {
    const subject = $('subject');
    // A visão do próprio perfil já sabe de quem é o painel (paciente ou profissional da sessão).
    if ((state.view === 'patient' && state.patientId) || (state.view === 'professional' && state.professionalId)) {
        subject.innerHTML = '';
        return;
    }
    if (state.view === 'patient') {
        subject.innerHTML = '<label class="text-sm text-slate-600 block">Paciente<span class="block"><input id="subject-patient" type="search" placeholder="Buscar por nome ou CPF" class="w-full p-2 border rounded-lg mt-1"></span></label>';
        createPatientPicker($('subject-patient'), { onSelect: p => { state.patientId = p.id; render(); } });
    } else if (state.view === 'professional') {
        const page = await apiCall('/professionals?status=ATIVO&limit=100');
        state.professionals = page.items;
        subject.innerHTML = `<label class="text-sm text-slate-600 block">Profissional<select id="subject-professional" class="w-full p-2 border rounded-lg mt-1">
            <option value="">Selecione</option>${page.items.map(p => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.full_name)}</option>`).join('')}</select></label>`;
        $('subject-professional').value = state.professionalId || '';
        $('subject-professional').addEventListener('change', event => { state.professionalId = event.target.value || null; render(); });
    } else {
        subject.innerHTML = '';
    }
}

async function render() {
    const board = $('board');
    renderLoading(board);
    try {
        await RENDER[state.view](board);
    } catch (err) {
        renderEmpty(board, `Erro: ${err.message}`);
    }
}

async function switchView(view) {
    state.view = view;
    // Separação dos perfis (2026-11-27): uma visão por perfil; só o ADMIN alterna entre todas.
    const isAdmin = getProfile().role === 'ADMIN_SISTEMA';
    $('views').hidden = !isAdmin;
    $('views').innerHTML = isAdmin ? Object.entries(ADMIN_VIEWS).map(([key, label]) => `
        <button type="button" data-view="${key}" role="tab" aria-selected="${key === view}"
            class="px-3 py-2 rounded-lg text-sm font-bold ${key === view ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'}">${label}</button>`).join('') : '';
    await renderSubject();
    render();
}

/** A visão é a do perfil da sessão (paciente ou profissional da própria conta). */
function viewFromProfile() {
    const profile = getProfile();
    if (profile.audience === 'PACIENTE') state.patientId = profile.recipient_id;
    if (profile.audience === 'PROFISSIONAL') state.professionalId = profile.recipient_id;
    return dashboardViewFor(profile);
}

renderNav('painel');
renderDemoBanner();
/** Abre a visão do perfil. O Laboratório não tem visão no Painel (os indicadores pedem report:read,
 * que o perfil não tem): vai para a fila do laboratório, a página inicial dele. */
function openProfileView() {
    const view = viewFromProfile();
    if (view === 'laboratory') {
        window.location.replace('/app/laboratorio');
        return Promise.resolve();
    }
    return switchView(view);
}

window.addEventListener('healthos:profile', () => openProfileView());
document.addEventListener('click', event => {
    const view = event.target.closest('[data-view]');
    if (view && getProfile().role === 'ADMIN_SISTEMA') switchView(view.dataset.view);
});
openProfileView().catch(err => toast(err.message, 'error'));
