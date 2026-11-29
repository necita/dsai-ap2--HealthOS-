// Cadastro público e recuperação de senha no frontend (SPEC 2026-11-27), sem servidor: npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";

import { installDom } from "./dom.mjs";

const STATIC = new URL("../../static/", import.meta.url);
const html = name => readFileSync(new URL(name, STATIC), "utf-8").replace(/<script[^>]*><\/script>/g, "");
let env;
let requests;
let replies;

function mockFetch(input, init = {}) {
    const url = new URL(input, "http://localhost");
    requests.push({ path: url.pathname, method: init.method || "GET", headers: init.headers || {},
                    body: init.body ? JSON.parse(init.body) : null });
    const reply = replies[`${init.method || "GET"} ${url.pathname}`] || { status: 404, body: { detail: "Não encontrado" } };
    return Promise.resolve(new Response(reply.status === 204 ? null : JSON.stringify(reply.body ?? {}), { status: reply.status }));
}

function page(path, file) {
    env = installDom(html(file), { url: `http://localhost${path}` });
    globalThis.fetch = env.window.fetch = mockFetch;
    return env.document;
}

beforeEach(() => {
    requests = [];
    replies = { "GET /api/v1/auth/features": { status: 200, body: { signup_enabled: true, password_reset_enabled: true } } };
});

installDom();
globalThis.fetch = () => Promise.reject(new Error("offline"));
const validation = await import("../../static/js/core/validation.js");
let instance = 0;
const fresh = module => import(`../../static/js/${module}?instance=${instance++}`);
const until = async (condition, ms = 2000) => {
    for (const start = Date.now(); !condition(); ) {
        if (Date.now() - start > ms) throw new Error("tempo esgotado");
        await new Promise(resolve => setTimeout(resolve, 10));
    }
};
const submitForm = (doc, id) => doc.getElementById(id).dispatchEvent(new env.window.Event("submit", { cancelable: true }));

// ---------------------------------------------------------------- validações

test("e-mail só de domínios reservados para testes", () => {
    for (const ok of ["a@example.com", "a@example.org", "a@example.net", "a@hospital.example", "a@clinica.test"]) {
        assert.equal(validation.isTestEmail(ok), true, ok);
    }
    for (const bad of ["a@gmail.com", "a@example.com.br", "a@.test", "sem-arroba", "a@healthos.local"]) {
        assert.equal(validation.isTestEmail(bad), false, bad);
    }
});

test("CPF com dígitos verificadores, telefone com DDD", () => {
    assert.equal(validation.isValidCpf("529.982.247-25"), true);
    assert.equal(validation.isValidCpf("529.982.247-24"), false);
    assert.equal(validation.isValidCpf("111.111.111-11"), false);
    assert.equal(validation.isValidPhone("(91) 98888-7777"), true);
    assert.equal(validation.isValidPhone("(91) 3333-4444"), true);
    assert.equal(validation.isValidPhone("(01) 98888-7777"), false);
    assert.equal(validation.isValidPhone("1234"), false);
});

const VALID = {
    full_name: "Pessoa Fictícia", email: "pessoa@clinica.test", cpf: "529.982.247-25", phone: "(91) 98888-7777",
    account_type: "PACIENTE", password: "Senha-Ficticia-2026", password_confirmation: "Senha-Ficticia-2026",
    fictitious_data: true,
};

test("erros do cadastro por campo", () => {
    assert.deepEqual(validation.signupErrors(VALID), {});
    const errors = validation.signupErrors({ ...VALID, email: "x@gmail.com", account_type: "ADMIN_SISTEMA",
        password_confirmation: "outra", fictitious_data: false, password: "curta" });
    assert.deepEqual(Object.keys(errors).sort(),
        ["account_type", "email", "fictitious_data", "password", "password_confirmation"]);
});

// ---------------------------------------------------------------- tela de login

test("tela de login: só e-mail, senha e Entrar; recuperação oculta até o servidor confirmar o e-mail", () => {
    // Decisão de 2026-11-27: sem cadastro público na tela de login.
    const doc = page("/login", "login.html");
    assert.equal(doc.getElementById("link-signup"), null);
    assert.equal(doc.querySelectorAll('a[href="/cadastro"]').length, 0);
    assert.equal(doc.getElementById("link-forgot").getAttribute("href"), "/recuperar-senha");
    assert.equal(doc.getElementById("forgot-area").hidden, true);
});

// ---------------------------------------------------------------- cadastro

function fill(doc, values) {
    const set = (name, value) => { doc.querySelector(`[name="${name}"]`).value = value; };
    for (const name of ["full_name", "email", "cpf", "phone", "password", "password_confirmation"]) set(name, values[name]);
    doc.querySelector(`[name="account_type"][value="${values.account_type}"]`).checked = true;
    doc.getElementById("signup-fictitious").checked = values.fictitious_data;
}

test("cadastro: aviso permanente de demonstração e campos pedidos", () => {
    const doc = page("/cadastro", "cadastro.html");
    assert.match(doc.getElementById("demo-notice").textContent, /dados\s+fictícios/);
    const names = [...doc.querySelectorAll("#signup-form [name]")].map(e => e.name);
    for (const name of ["full_name", "email", "cpf", "phone", "account_type", "password", "password_confirmation", "fictitious_data"]) {
        assert.ok(names.includes(name), name);
    }
    const types = [...doc.querySelectorAll('[name="account_type"]')].map(e => e.value);
    assert.deepEqual(types, ["PACIENTE", "MEDICO"]);  // nenhum outro perfil no formulário
    assert.match(doc.querySelector('meta[name="viewport"]').content, /width=device-width/);
});

test("cadastro inválido mostra os erros e não chama o backend", async () => {
    const doc = page("/cadastro", "cadastro.html");
    await (await fresh("pages/register.js")).ready;
    fill(doc, { ...VALID, cpf: "123", password_confirmation: "diferente", fictitious_data: false });
    submitForm(doc, "signup-form");
    assert.match(doc.querySelector('[data-error="cpf"]').textContent, /CPF inválido/);
    assert.match(doc.querySelector('[data-error="password_confirmation"]').textContent, /não conferem/);
    assert.match(doc.querySelector('[data-error="fictitious_data"]').textContent, /fictícios/);
    assert.equal(doc.querySelector('[name="cpf"]').getAttribute("aria-invalid"), "true");
    assert.equal(requests.filter(r => r.path === "/api/v1/auth/register").length, 0);
});

test("cadastro válido envia só os campos do formulário, com o cabeçalho CSRF, e mostra a pendência", async () => {
    const doc = page("/cadastro", "cadastro.html");
    await (await fresh("pages/register.js")).ready;
    replies["POST /api/v1/auth/register"] = { status: 202, body: { detail: "Solicitação recebida. Aguarde a aprovação." } };
    fill(doc, { ...VALID, account_type: "MEDICO" });
    submitForm(doc, "signup-form");
    await until(() => !doc.getElementById("signup-success").hidden);
    const sent = requests.find(r => r.path === "/api/v1/auth/register");
    assert.equal(sent.headers["X-HealthOS-Request"], "1");
    assert.deepEqual(Object.keys(sent.body).sort(), ["account_type", "cpf", "email", "fictitious_data", "full_name",
        "password", "password_confirmation", "phone", "website"]);
    assert.equal(sent.body.account_type, "MEDICO");
    assert.equal(sent.body.website, "");
    assert.match(doc.getElementById("signup-success").textContent, /Aguarde a aprovação/);
    assert.equal(doc.getElementById("signup-form").hidden, true);
});

test("erro do backend aparece; cadastro desligado esconde o formulário", async () => {
    let doc = page("/cadastro", "cadastro.html");
    await (await fresh("pages/register.js")).ready;
    replies["POST /api/v1/auth/register"] = { status: 429, body: { detail: "Muitas solicitações de cadastro." } };
    fill(doc, VALID);
    submitForm(doc, "signup-form");
    await until(() => doc.getElementById("signup-error").textContent !== "");
    assert.match(doc.getElementById("signup-error").textContent, /Muitas solicitações/);
    assert.equal(doc.querySelector('[name="password"]').value, "");  // senha nunca fica na tela

    replies["GET /api/v1/auth/features"] = { status: 200, body: { signup_enabled: false, password_reset_enabled: false } };
    doc = page("/cadastro", "cadastro.html");
    await (await fresh("pages/register.js")).ready;
    assert.equal(doc.getElementById("signup-form").hidden, true);
    assert.equal(doc.getElementById("signup-unavailable").hidden, false);
});

// ---------------------------------------------------------------- recuperação

test("esqueci minha senha: mensagem genérica e nenhuma pista sobre a conta", async () => {
    const doc = page("/recuperar-senha", "recuperar-senha.html");
    await (await fresh("pages/forgot-password.js")).ready;
    replies["POST /api/v1/auth/password-reset/request"] = { status: 202, body: { detail: "Se houver uma conta elegível, enviaremos um link." } };
    doc.getElementById("forgot-email").value = "qualquer@clinica.test";
    submitForm(doc, "forgot-form");
    await until(() => !doc.getElementById("forgot-success").hidden);
    const sent = requests.find(r => r.path === "/api/v1/auth/password-reset/request");
    assert.deepEqual(sent.body, { email: "qualquer@clinica.test" });
    assert.equal(sent.headers["X-HealthOS-Request"], "1");
    assert.match(doc.getElementById("forgot-success").textContent, /Se houver uma conta/);
});

test("esqueci minha senha: e-mail mal formado não chega ao backend; recuperação desligada", async () => {
    let doc = page("/recuperar-senha", "recuperar-senha.html");
    await (await fresh("pages/forgot-password.js")).ready;
    doc.getElementById("forgot-email").value = "sem-arroba";
    submitForm(doc, "forgot-form");
    assert.match(doc.getElementById("forgot-error").textContent, /e-mail válido/);
    assert.equal(requests.filter(r => r.method === "POST").length, 0);

    replies["GET /api/v1/auth/features"] = { status: 200, body: { signup_enabled: false, password_reset_enabled: false } };
    doc = page("/recuperar-senha", "recuperar-senha.html");
    await (await fresh("pages/forgot-password.js")).ready;
    assert.equal(doc.getElementById("forgot-form").hidden, true);
});

const TOKEN = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-abcd";

test("redefinir senha: o token vem do # e some do endereço; envio e sucesso", async () => {
    const doc = page(`/redefinir-senha#token=${TOKEN}`, "redefinir-senha.html");
    await fresh("pages/reset-password.js");
    assert.equal(env.window.location.hash, "");  // o token não fica no endereço nem no histórico
    replies["POST /api/v1/auth/password-reset/confirm"] = { status: 204 };
    doc.getElementById("reset-password").value = "Nova-Senha-Ficticia-1";
    doc.getElementById("reset-password-confirmation").value = "Nova-Senha-Ficticia-1";
    submitForm(doc, "reset-form");
    await until(() => !doc.getElementById("reset-done").hidden);
    const sent = requests.find(r => r.path === "/api/v1/auth/password-reset/confirm");
    assert.deepEqual(sent.body, { token: TOKEN, new_password: "Nova-Senha-Ficticia-1" });
    assert.equal(sent.headers["X-HealthOS-Request"], "1");
    assert.equal(doc.querySelector('meta[name="referrer"]').content, "no-referrer");
});

test("redefinir senha: senhas diferentes, link sem token e link expirado", async () => {
    let doc = page(`/redefinir-senha#token=${TOKEN}`, "redefinir-senha.html");
    await fresh("pages/reset-password.js");
    doc.getElementById("reset-password").value = "Nova-Senha-Ficticia-1";
    doc.getElementById("reset-password-confirmation").value = "Outra-Senha-Ficticia-2";
    submitForm(doc, "reset-form");
    assert.match(doc.getElementById("reset-error").textContent, /não conferem/);
    assert.equal(requests.filter(r => r.method === "POST").length, 0);

    doc = page("/redefinir-senha", "redefinir-senha.html");
    await fresh("pages/reset-password.js");
    assert.match(doc.getElementById("reset-error").textContent, /Link inválido/);

    doc = page(`/redefinir-senha#token=${TOKEN}`, "redefinir-senha.html");
    await fresh("pages/reset-password.js");
    replies["POST /api/v1/auth/password-reset/confirm"] = { status: 400, body: { detail: "Link de recuperação inválido ou expirado. Solicite um novo." } };
    doc.getElementById("reset-password").value = "Nova-Senha-Ficticia-1";
    doc.getElementById("reset-password-confirmation").value = "Nova-Senha-Ficticia-1";
    submitForm(doc, "reset-form");
    await until(() => doc.getElementById("reset-error").textContent !== "");
    assert.match(doc.getElementById("reset-error").textContent, /inválido ou expirado/);
    assert.equal(doc.getElementById("reset-password").value, "");
});
