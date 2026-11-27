// Login, sessão e saída no frontend (ADR-031), sem servidor: npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";

import { installDom } from "./dom.mjs";

const STATIC = new URL("../../static/", import.meta.url);
let env;
let requests;
let visited;
let replies;

/** fetch simulado: responde pelo caminho e guarda método, cabeçalhos e corpo de cada chamada. */
function mockFetch(input, init = {}) {
    const url = new URL(input, "http://localhost");
    requests.push({ path: url.pathname + url.search, method: init.method || "GET", headers: init.headers || {},
                    credentials: init.credentials, body: init.body ? JSON.parse(init.body) : null });
    const reply = replies[`${init.method || "GET"} ${url.pathname}`] || { status: 404, body: { detail: "Não encontrado" } };
    const { status, body } = typeof reply === "function" ? reply(init) : reply;
    return Promise.resolve(new Response(status === 204 ? null : JSON.stringify(body ?? {}), { status }));
}

function page(path = "/app/painel?aba=1", html = '<!doctype html><body><nav id="app-nav"></nav></body>') {
    env = installDom(html, { url: `http://localhost${path}` });
    globalThis.fetch = env.window.fetch = mockFetch;
}

beforeEach(() => {
    requests = [];
    visited = [];
    replies = {};
    page();
});

installDom();
globalThis.fetch = () => Promise.reject(new Error("offline"));
const api = await import("../../static/js/core/api.js");
const { homeFor, profileFromSession, safeNext } = await import("../../static/js/core/session.js");
api.browser.go = url => visited.push(url);
let instance = 0;
const fresh = module => import(`../../static/js/${module}?instance=${instance++}`);
const until = async (condition, ms = 2000) => {
    for (const start = Date.now(); !condition(); ) {
        if (Date.now() - start > ms) throw new Error("tempo esgotado");
        await new Promise(resolve => setTimeout(resolve, 10));
    }
};

const ME = {
    MEDICO: { user_id: "u1", full_name: "Conta Médico", role: "MEDICO", professional_id: "p1", patient_id: null, sector: null, is_demo: true },
    ENFERMAGEM: { user_id: "u2", full_name: "Conta Enfermagem", role: "ENFERMAGEM", professional_id: "p2", patient_id: null, sector: "ENFERMAGEM", is_demo: true },
    PROFISSIONAL_SAUDE: { user_id: "u3", full_name: "Conta Profissional", role: "PROFISSIONAL_SAUDE", professional_id: "p3", patient_id: null, sector: null, is_demo: true },
    FARMACIA: { user_id: "u4", full_name: "Conta Farmácia", role: "FARMACIA", professional_id: "p4", patient_id: null, sector: "FARMACIA", is_demo: true },
    LABORATORIO: { user_id: "u5", full_name: "Conta Laboratório", role: "LABORATORIO", professional_id: null, patient_id: null, sector: "LABORATORIO", is_demo: true },
    PACIENTE: { user_id: "u6", full_name: "Conta Paciente", role: "PACIENTE", professional_id: null, patient_id: "pa1", sector: null, is_demo: true },
    ADMIN_SISTEMA: { user_id: "u7", full_name: "Conta Admin", role: "ADMIN_SISTEMA", professional_id: null, patient_id: null, sector: null, is_demo: false },
};

test("toda requisição envia o cabeçalho CSRF e o cookie da própria origem", async () => {
    replies["GET /api/v1/exam-types"] = { status: 200, body: [] };
    replies["POST /api/v1/appointments"] = { status: 201, body: { id: "1" } };
    await api.apiCall("/exam-types");
    await api.apiCall("/appointments", "POST", { a: 1 });
    for (const request of requests) {
        assert.equal(request.headers["X-HealthOS-Request"], "1");
        assert.equal(request.credentials, "same-origin");
    }
});

test("401 (sessão ausente ou expirada) leva ao login guardando a página atual", async () => {
    replies["GET /api/v1/patients"] = { status: 401, body: { detail: "Sessão ausente ou expirada. Faça login." } };
    await assert.rejects(api.apiCall("/patients"), error => error.status === 401 && /Faça login/.test(error.message));
    assert.deepEqual(visited, ["/login?next=%2Fapp%2Fpainel%3Faba%3D1"]);
});

test("401 do próprio login (senha errada) não redireciona; outros erros mantêm o status", async () => {
    replies["POST /api/v1/auth/login"] = { status: 401, body: { detail: "E-mail ou senha inválidos." } };
    replies["POST /api/v1/professionals"] = { status: 403, body: { detail: "Demonstração somente leitura: contas de demonstração não alteram dados." } };
    await assert.rejects(api.apiCall("/auth/login", "POST", {}), error => error.status === 401);
    await assert.rejects(api.apiCall("/professionals", "POST", {}), error => error.status === 403 && /somente leitura/.test(error.message));
    assert.deepEqual(visited, []);
});

test("na própria página de login um 401 não gera redirecionamento em laço", async () => {
    page("/login");
    replies["GET /api/v1/auth/me"] = { status: 401, body: {} };
    await assert.rejects(api.apiCall("/auth/me"));
    assert.deepEqual(visited, []);
});

test("next só aceita caminhos internos", () => {
    assert.equal(safeNext("/app/prontuario?p=1#x"), "/app/prontuario?p=1#x");
    assert.equal(safeNext("/"), "/");
    for (const value of [null, "", "https://atacante.example/", "//atacante.example", "/\\atacante.example",
                         "javascript:alert(1)", "/login", "/login?next=/x", "app/painel"]) {
        assert.equal(safeNext(value), null, String(value));
    }
});

test("perfil e página inicial vêm da sessão, por papel", async () => {
    replies["GET /api/v1/professionals/p3"] = { status: 200, body: { id: "p3", professional_type: "PSICOLOGO" } };
    const doctor = await profileFromSession(ME.MEDICO);
    assert.deepEqual([doctor.audience, doctor.recipient_id, doctor.professional_type], ["PROFISSIONAL", "p1", "MEDICO"]);
    const nurse = await profileFromSession(ME.ENFERMAGEM);
    assert.equal(nurse.professional_type, "ENFERMEIRO");
    const other = await profileFromSession(ME.PROFISSIONAL_SAUDE);
    assert.equal(other.professional_type, "PSICOLOGO");
    const pharmacy = await profileFromSession(ME.FARMACIA);
    assert.deepEqual([pharmacy.audience, pharmacy.sector], ["SETOR", "FARMACIA"]);
    const patient = await profileFromSession(ME.PACIENTE);
    assert.deepEqual([patient.audience, patient.recipient_id], ["PACIENTE", "pa1"]);
    const admin = await profileFromSession(ME.ADMIN_SISTEMA);
    assert.deepEqual([admin.audience, admin.sector], ["SETOR", "ADMINISTRACAO"]);
    assert.equal(homeFor(doctor), "/app/painel");
    assert.equal(homeFor(nurse), "/");
    assert.equal(homeFor(await profileFromSession(ME.LABORATORIO)), "/app/laboratorio");
    assert.equal(homeFor(patient), "/app/painel");
});

test("ao abrir uma página, o perfil guardado no navegador é substituído pelo da sessão", async () => {
    env.window.localStorage.setItem("healthos.profile", JSON.stringify({ audience: "SETOR", sector: "ADMINISTRACAO", label: "Escolhido à mão" }));
    replies["GET /api/v1/auth/me"] = { status: 200, body: ME.PACIENTE };
    const { getProfile, session } = await fresh("components/profile.js");
    assert.equal(session.role, "PACIENTE");
    assert.deepEqual([getProfile().audience, getProfile().label], ["PACIENTE", "Conta Paciente"]);
});

test("sem sessão, a página não monta: perfil apagado e ida ao login", async () => {
    env.window.localStorage.setItem("healthos.profile", JSON.stringify({ audience: "PACIENTE", recipient_id: "x", label: "Antigo" }));
    replies["GET /api/v1/auth/me"] = { status: 401, body: { detail: "Sessão ausente ou expirada. Faça login." } };
    let mounted = false;
    fresh("components/profile.js").then(() => { mounted = true; });
    await until(() => visited.length === 1);
    assert.deepEqual(visited, ["/login?next=%2Fapp%2Fpainel%3Faba%3D1"]);
    assert.equal(env.window.localStorage.getItem("healthos.profile"), null);
    await new Promise(resolve => setTimeout(resolve, 50));
    assert.equal(mounted, false);
});

test("Sair revoga a sessão no backend (POST com cabeçalho CSRF) e volta ao login", async () => {
    replies["GET /api/v1/auth/me"] = { status: 200, body: ME.MEDICO };
    replies["POST /api/v1/auth/logout"] = { status: 204 };
    const profile = await fresh("components/profile.js");
    profile.mountProfileControls(env.document.getElementById("app-nav"));
    env.document.querySelector("[data-logout]").click();
    await until(() => visited.length === 1);
    const logout = requests.find(r => r.path === "/api/v1/auth/logout");
    assert.equal(logout.method, "POST");
    assert.equal(logout.headers["X-HealthOS-Request"], "1");
    assert.deepEqual(visited, ["/login"]);
    assert.equal(env.window.localStorage.getItem("healthos.profile"), null);
});

const LOGIN_HTML = readFileSync(new URL("login.html", STATIC), "utf-8").replace(/<script[^>]*><\/script>/g, "");

async function loginPage(query = "") {
    page(`/login${query}`, LOGIN_HTML);
    replies["GET /api/v1/auth/me"] = { status: 401, body: {} };
    const module = await fresh("pages/login.js");
    await module.ready;
    return {
        submit(email, password) {
            env.document.getElementById("login-email").value = email;
            env.document.getElementById("login-password").value = password;
            env.document.getElementById("login-form").dispatchEvent(new env.window.Event("submit", { cancelable: true }));
        },
        error: () => env.document.getElementById("login-error").textContent,
    };
}

test("login válido envia as credenciais só ao endpoint de login e abre a página inicial do perfil", async () => {
    const login = await loginPage();
    replies["POST /api/v1/auth/login"] = { status: 200, body: ME.LABORATORIO };
    login.submit("laboratorio.demo@healthos.example", "senha-de-teste-123");
    await until(() => visited.length === 1);
    const sent = requests.find(r => r.path === "/api/v1/auth/login");
    assert.deepEqual(sent.body, { email: "laboratorio.demo@healthos.example", password: "senha-de-teste-123" });
    assert.equal(sent.headers["X-HealthOS-Request"], "1");
    assert.deepEqual(visited, ["/app/laboratorio"]);
    assert.equal(env.document.getElementById("login-password").value, "");
    assert.equal(JSON.parse(env.window.localStorage.getItem("healthos.profile")).sector, "LABORATORIO");
});

test("login válido volta ao next interno; next externo é ignorado", async () => {
    let login = await loginPage("?next=%2Fapp%2Ffarmacia");
    replies["POST /api/v1/auth/login"] = { status: 200, body: ME.FARMACIA };
    login.submit("farmacia.demo@healthos.example", "senha-de-teste-123");
    await until(() => visited.length === 1);
    assert.deepEqual(visited, ["/app/farmacia"]);
    visited.length = 0;
    login = await loginPage("?next=https%3A%2F%2Fatacante.example%2F");
    replies["POST /api/v1/auth/login"] = { status: 200, body: ME.FARMACIA };
    login.submit("farmacia.demo@healthos.example", "senha-de-teste-123");
    await until(() => visited.length === 1);
    assert.deepEqual(visited, ["/app/painel"]);
});

test("login inválido mostra a mensagem genérica, limpa a senha e não navega", async () => {
    const login = await loginPage();
    replies["POST /api/v1/auth/login"] = { status: 401, body: { detail: "E-mail ou senha inválidos." } };
    login.submit("medico.demo@healthos.example", "errada-123456");
    await until(() => login.error() !== "");
    assert.equal(login.error(), "E-mail ou senha inválidos.");
    assert.equal(env.document.getElementById("login-password").value, "");
    assert.equal(env.document.getElementById("login-submit").disabled, false);
    assert.deepEqual(visited, []);
});

test("bloqueio por excesso de tentativas aparece para a pessoa", async () => {
    const login = await loginPage();
    replies["POST /api/v1/auth/login"] = { status: 429, body: { detail: "Muitas tentativas. Aguarde alguns minutos e tente novamente." } };
    login.submit("medico.demo@healthos.example", "errada-123456");
    await until(() => login.error() !== "");
    assert.match(login.error(), /Muitas tentativas/);
});

test("campos vazios não chegam ao backend", async () => {
    const login = await loginPage();
    login.submit("", "");
    assert.equal(login.error(), "Informe o e-mail e a senha.");
    assert.equal(requests.filter(r => r.path === "/api/v1/auth/login").length, 0);
});

test("quem já tem sessão sai da página de login para a página inicial", async () => {
    page("/login", LOGIN_HTML);
    replies["GET /api/v1/auth/me"] = { status: 200, body: ME.MEDICO };
    const module = await fresh("pages/login.js");
    await module.ready;
    assert.deepEqual(visited, ["/app/painel"]);
});
