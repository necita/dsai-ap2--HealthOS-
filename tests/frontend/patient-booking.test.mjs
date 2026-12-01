// Tela "Agendar consulta" do próprio paciente (SPEC 2026-12-01-agendamento-pelo-paciente, CA-AG-12),
// sem servidor: npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { installDom } from "./dom.mjs";

const PAGE = readFileSync(new URL("../../static/pages/agendar.html", import.meta.url), "utf-8")
    .replace(/<script[^>]*><\/script>/g, "");
const ME = { user_id: "u-pac", full_name: "Conta Paciente", role: "PACIENTE", professional_id: null,
             patient_id: "pa1", sector: null, is_demo: false };
const pad = n => String(n).padStart(2, "0");
const dayFromToday = offset => {
    const d = new Date(Date.now() + offset * 864e5);
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};
const D1 = dayFromToday(2);
const D2 = dayFromToday(3);
const slot = (day, hh, mm) => ({ start_time: `${day}T${hh}:${mm}:00`, end_time: `${day}T${hh}:${pad(Number(mm) + 30)}:00` });
const DOCTORS = [
    { id: "doc1", full_name: "Dra. Fictícia Um", specialty_name: "Clínica Geral" },
    { id: "doc2", full_name: "Dr. Fictício Dois", specialty_name: "Cardiologia" },
    // Vinculados a Farmácia Clínica: nunca oferecidos no agendamento do paciente.
    { id: "doc3", full_name: "Dr. Fictício Farmácia", specialty_name: "Farmácia Clínica" },
    { id: "doc4", full_name: "Dra. Fictícia Farmácia", specialty_name: " farmacia clinica" },
];
const SPECIALTIES = [{ id: "s1", name: "Clínica Geral" }, { id: "s2", name: "Cardiologia" }, { id: "s3", name: "Pediatria" },
                     { id: "s4", name: "Farmácia Clínica" }];
const state = {
    doctors: DOCTORS,
    availability: { doc1: [slot(D1, "08", "00"), slot(D1, "08", "30"), slot(D2, "09", "00")], doc2: [] },
    own: [],
    posts: [],
};
const requests = [];

const env = installDom(PAGE, { url: "http://localhost/app/agendar" });
globalThis.fetch = env.window.fetch = async (input, init = {}) => {
    const url = new URL(input, "http://localhost");
    const method = (init.method || "GET").toUpperCase();
    requests.push(`${method} ${url.pathname}${url.search}`);
    const json = (body, status = 200) => new Response(JSON.stringify(body), { status });
    if (url.pathname === "/api/v1/auth/me") return json(ME);
    if (url.pathname === "/api/v1/inbox/counts") return json({ unread: 0 });
    if (url.pathname === "/api/v1/specialties") return json(SPECIALTIES);
    if (url.pathname === "/api/v1/professionals") return json({ items: state.doctors, total: state.doctors.length });
    const availability = /^\/api\/v1\/professionals\/([^/]+)\/availability$/.exec(url.pathname);
    if (availability) return json(state.availability[availability[1]] || []);
    if (url.pathname === "/api/v1/appointments") return json({ items: state.own, total: state.own.length });
    if (url.pathname === "/api/v1/me/appointments" && method === "POST") {
        const body = JSON.parse(init.body);
        state.posts.push(body);
        if (body.start_time === slot(D1, "08", "30").start_time) {
            return json({ detail: "Este horário não está mais disponível. Escolha outro horário." }, 409);
        }
        const booked = { id: "ap1", patient_id: "pa1", professional_id: body.professional_id, professional_name: "Dra. Fictícia Um",
                         start_time: body.start_time, end_time: body.start_time, status: "AGENDADA", reason: body.reason };
        state.own = [booked];
        state.availability.doc1 = state.availability.doc1.filter(s => s.start_time !== body.start_time);
        return json(booked, 201);
    }
    return json({ detail: "Não encontrado" }, 404);
};
const page = await import("../../static/js/pages/patient-booking.js");
await page.ready;

const $ = id => env.document.getElementById(id);
const until = async (condition, ms = 3000) => {
    for (const start = Date.now(); !condition(); ) {
        if (Date.now() - start > ms) throw new Error("tempo esgotado");
        await new Promise(resolve => setTimeout(resolve, 10));
    }
};
const choose = async doctorId => {
    $("booking-doctor").value = doctorId;
    $("booking-doctor").dispatchEvent(new env.window.Event("change"));
    await until(() => !$("booking-dates").textContent.includes("Carregando"));
};

test("lista só médicos ativos, com especialidade e filtro de especialidade", () => {
    assert.ok(requests.some(r => r.startsWith("GET /api/v1/professionals?") && r.includes("professional_type=MEDICO")
        && r.includes("status=ATIVO")));
    const options = [...$("booking-doctor").options].map(o => o.textContent);
    assert.ok(options.includes("Dra. Fictícia Um — Clínica Geral") && options.includes("Dr. Fictício Dois — Cardiologia"));
    assert.equal($("specialty-field").classList.contains("hidden"), false);
});

test("mostra o paciente da sessão, sem campo para escolher outro paciente", async () => {
    await until(() => $("booking-patient").textContent === "Conta Paciente");
    assert.equal(env.document.querySelectorAll("#booking-form input[type=search], [data-portal-patient]").length, 0);
});

test("especialidades do catálogo; a escolhida filtra os médicos", () => {
    const options = [...$("booking-specialty").options].map(o => o.textContent);
    assert.deepEqual(options, ["Todas as especialidades", "Cardiologia", "Clínica Geral", "Pediatria"]);
    const pick = value => { $("booking-specialty").value = value; $("booking-specialty").dispatchEvent(new env.window.Event("change")); };
    pick("Cardiologia");
    assert.deepEqual([...$("booking-doctor").options].map(o => o.value).filter(Boolean), ["doc2"]);
    pick("Pediatria");
    assert.match($("booking-doctor").textContent, new RegExp(page.NO_DOCTORS_IN_SPECIALTY));
    pick("");
    assert.equal([...$("booking-doctor").options].filter(o => o.value).length, 2);
});

test("Farmácia Clínica não aparece na seleção de especialidade do paciente", () => {
    const options = [...$("booking-specialty").options].map(o => o.textContent);
    assert.ok(!options.some(text => /farm[aá]cia cl[ií]nica/i.test(text)), options.join(", "));
    // Variações de escrita também ficam de fora; as demais especialidades continuam.
    for (const name of ["Farmácia Clínica", "farmacia clinica", "  FARMÁCIA CLÍNICA "]) {
        assert.equal(page.isBookableSpecialty(name), false, name);
    }
    for (const name of ["Cardiologia", "Clínica Geral", "Farmácia", "Pediatria"]) {
        assert.equal(page.isBookableSpecialty(name), true, name);
    }
});

test("médicos de Farmácia Clínica não aparecem em Todas as especialidades", () => {
    const pick = value => { $("booking-specialty").value = value; $("booking-specialty").dispatchEvent(new env.window.Event("change")); };
    pick("");
    const ids = [...$("booking-doctor").options].map(o => o.value).filter(Boolean);
    assert.deepEqual(ids.sort(), ["doc1", "doc2"]);
    assert.doesNotMatch($("booking-doctor").textContent, /Farmácia/);
});

test("com uma especialidade escolhida, só os médicos ativos dela; Farmácia Clínica nunca", () => {
    const pick = value => { $("booking-specialty").value = value; $("booking-specialty").dispatchEvent(new env.window.Event("change")); };
    const offered = () => [...$("booking-doctor").options].map(o => o.value).filter(Boolean);
    pick("Clínica Geral");
    assert.deepEqual(offered(), ["doc1"]);
    pick("Cardiologia");
    assert.deepEqual(offered(), ["doc2"]);
    for (const value of ["Clínica Geral", "Cardiologia", "Pediatria", ""]) {
        pick(value);
        assert.ok(!offered().some(id => id === "doc3" || id === "doc4"), value);
    }
    assert.equal(page.isBookableDoctor({ specialty_name: "Farmácia Clínica" }), false);
    assert.equal(page.isBookableDoctor({ specialty_name: null }), true);  // sem especialidade continua
    pick("");
});

test("o filtro é só da tela do paciente: a tela de profissionais não o usa", () => {
    const admin = readFileSync(new URL("../../static/js/pages/professionals.js", import.meta.url), "utf-8");
    assert.doesNotMatch(admin, /isBookableSpecialty|isBookableDoctor|HIDDEN_SPECIALTIES|patient-booking/);
});

test("médico sem horários mostra mensagem clara", async () => {
    await choose("doc2");
    assert.match($("booking-dates").textContent, new RegExp(page.NO_SLOTS.slice(0, 30)));
    assert.equal($("booking-submit").disabled, true);
});

test("datas com horários livres e horários da data escolhida", async () => {
    await choose("doc1");
    assert.equal(env.document.querySelectorAll("#booking-dates [data-day]").length, 2);
    assert.deepEqual([...env.document.querySelectorAll("#booking-times [data-slot]")].map(b => b.textContent.trim()), ["08:00", "08:30"]);
    env.document.querySelector(`[data-day="${D2}"]`).click();
    assert.deepEqual([...env.document.querySelectorAll("#booking-times [data-slot]")].map(b => b.textContent.trim()), ["09:00"]);
});

test("confirma sem patient_id e atualiza horários e Minhas consultas", async () => {
    env.document.querySelector(`[data-day="${D1}"]`).click();
    env.document.querySelector(`[data-slot="${D1}T08:00:00"]`).click();
    assert.equal($("booking-submit").disabled, false);
    $("booking-reason").value = "Retorno";
    $("booking-form").dispatchEvent(new env.window.Event("submit", { cancelable: true }));
    await until(() => /Consulta agendada/.test($("booking-result").innerText));
    const sent = state.posts.at(-1);
    assert.deepEqual(Object.keys(sent).sort(), ["professional_id", "reason", "start_time"]);
    assert.equal(sent.reason, "Retorno");
    await until(() => env.document.querySelectorAll("#my-appointments [data-appointment]").length === 1);
    assert.match($("my-appointments").textContent, /08:00/);
    await until(() => !env.document.querySelector(`[data-slot="${D1}T08:00:00"]`));
    assert.ok(requests.some(r => r.startsWith("GET /api/v1/appointments?") && r.includes("patient_id=pa1")));
});

test("horário que deixou de estar livre: mostra a mensagem e recarrega", async () => {
    const before = requests.filter(r => r.includes("/availability")).length;
    env.document.querySelector(`[data-slot="${D1}T08:30:00"]`).click();
    $("booking-form").dispatchEvent(new env.window.Event("submit", { cancelable: true }));
    await until(() => /não está mais disponível/.test($("booking-result").innerText));
    await until(() => requests.filter(r => r.includes("/availability")).length > before);
});

test("sem médicos ativos: mensagem de ausência", async () => {
    state.doctors = [];
    await page.loadDoctors();
    assert.match($("booking-doctor").textContent, new RegExp(page.NO_DOCTORS));
    assert.match($("booking-dates").textContent, new RegExp(page.NO_DOCTORS));
});
