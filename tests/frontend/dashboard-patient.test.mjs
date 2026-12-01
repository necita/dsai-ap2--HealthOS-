// Painel do próprio paciente (escopo do paciente, 2026-11-27), sem servidor: npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { installDom } from "./dom.mjs";

const PAGE = readFileSync(new URL("../../static/pages/painel.html", import.meta.url), "utf-8")
    .replace(/<script[^>]*><\/script>/g, "");
const requests = [];
const ME = { user_id: "u-pac", full_name: "Conta Paciente", role: "PACIENTE", professional_id: null,
             patient_id: "pa1", sector: null, is_demo: true };
const BOARD = {
    patient_id: "pa1", patient_name: "Paciente Fictício", age: 40,
    health_score: { score: 70, band: "BOM", components: [], disclaimer: "Indicador demonstrativo." },
    upcoming_appointments: [], upcoming_appointments_total: 7, medications_in_use: [], recent_exams: [],
    vitals: [], open_alerts: [], unread_notifications: 0,
};
const replies = {
    "/api/v1/auth/me": ME,
    "/api/v1/dashboards/patient/pa1": BOARD,
    "/api/v1/inbox/counts": { unread: 0 },
};

const env = installDom(PAGE, { url: "http://localhost/app/painel" });
globalThis.fetch = env.window.fetch = (input, init = {}) => {
    const url = new URL(input, "http://localhost");
    requests.push(url.pathname);
    const body = replies[url.pathname];
    return Promise.resolve(new Response(JSON.stringify(body ?? { detail: "Não encontrado" }), { status: body ? 200 : 404 }));
};
await import("../../static/js/pages/dashboard.js");

const until = async (condition, ms = 3000) => {
    for (const start = Date.now(); !condition(); ) {
        if (Date.now() - start > ms) throw new Error("tempo esgotado");
        await new Promise(resolve => setTimeout(resolve, 10));
    }
};

test("painel do próprio paciente: só rotas do escopo do paciente", async () => {
    await until(() => /Próximas consultas/.test(env.document.getElementById("board").textContent));
    assert.ok(requests.includes("/api/v1/dashboards/patient/pa1"));
    assert.equal(requests.filter(path => path.startsWith("/api/v1/admin/")).length, 0);  // sem /admin/alerts
});

test("próximas consultas mostram o total, não o tamanho da lista", () => {
    const tiles = [...env.document.querySelectorAll("#board *")].map(e => e.textContent.replace(/\s+/g, " ").trim());
    assert.ok(tiles.some(text => /^Próximas consultas\s*7$/.test(text)), "quadro com o total 7");
});

test("sem atalho para o prontuário completo (evoluções e linha do tempo são dos profissionais)", () => {
    assert.doesNotMatch(env.document.getElementById("board").textContent, /Abrir prontuário completo/);
    assert.equal([...env.document.querySelectorAll("#board a")].filter(a => a.href.includes("/app/prontuario")).length, 0);
});

test("atalho em destaque para agendar consulta no painel do próprio paciente", () => {
    const link = env.document.querySelector("#board [data-booking-link]");
    assert.ok(link, "botão Agendar consulta");
    assert.equal(link.getAttribute("href"), "/app/agendar");
    assert.match(link.textContent, /Agendar consulta/);
});
