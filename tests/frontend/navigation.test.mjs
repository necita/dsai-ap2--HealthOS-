// Testes da navegação por perfil (rodam sem servidor): npm test
// Separação dos perfis (SPEC 2026-11-27): o menu mostra só as telas do papel da sessão.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { installDom } from "./dom.mjs";

let env;
beforeEach(() => {
    env = installDom('<!doctype html><body><nav id="app-nav"></nav></body>');
    // Sem servidor: o sino de notificações falha em silêncio, como no site.
    globalThis.fetch = () => Promise.reject(new Error("offline"));
});

// core/api.js lê window.location ao ser importado: o DOM precisa existir antes dos imports.
installDom();
const { ROLE_PAGES, canOpen, dashboardViewFor, pageIdFromPath, pagesForProfile, portalViewFor } =
    await import("../../static/js/core/role-nav.js");
const { renderNav } = await import("../../static/js/core/layout.js");
const { setProfile } = await import("../../static/js/components/profile.js");
const { fillAuthorSelect } = await import("../../static/js/components/author-select.js");
const { homeFor } = await import("../../static/js/core/session.js");

const doctor = { role: "MEDICO", audience: "PROFISSIONAL", recipient_id: "1", label: "Ana Lima", professional_type: "MEDICO",
                 permissions: ["record:read", "appointment:write", "search:use"] };
const nurse = { role: "ENFERMAGEM", audience: "PROFISSIONAL", recipient_id: "2", label: "Rui Costa", professional_type: "ENFERMEIRO",
                permissions: ["record:read"] };
const patient = { role: "PACIENTE", audience: "PACIENTE", recipient_id: "3", label: "Bia Souza", permissions: ["record:read"] };
const admin = { role: "ADMIN_SISTEMA", audience: "SETOR", sector: "ADMINISTRACAO", label: "Admin", permissions: ["system:admin"] };
const save = profile => env.window.localStorage.setItem("healthos.profile", JSON.stringify(profile));
const menuHrefs = () => [...env.document.querySelectorAll("#app-nav a.hos-nav-link")].map(a => a.getAttribute("href"));

test("cada papel tem uma lista fechada de telas; a primeira é a página inicial", () => {
    assert.deepEqual(pagesForProfile(patient), ["painel", "agendar", "notificacoes", "profissionais"]);
    assert.deepEqual(pagesForProfile({ role: "LABORATORIO" }), ["laboratorio", "notificacoes"]);
    assert.equal(homeFor({ role: "LABORATORIO" }), "/app/laboratorio");
    assert.equal(homeFor(nurse), "/");
    assert.equal(homeFor(doctor), "/app/painel");
    assert.equal(homeFor(patient), "/app/painel");
    // Psicologia usa o portal; os demais profissionais de saúde não.
    assert.equal(pagesForProfile({ role: "PROFISSIONAL_SAUDE", professional_type: "PSICOLOGO" })[0], "portal");
    assert.ok(!canOpen({ role: "PROFISSIONAL_SAUDE", professional_type: "FISIOTERAPEUTA" }, "portal"));
    // Perfil sem papel conhecido: nenhuma tela.
    assert.deepEqual(pagesForProfile(null), []);
    assert.deepEqual(pagesForProfile({ role: "DESCONHECIDO" }), []);
});

test("nenhum perfil vê telas de outra função", () => {
    // Paciente: nada de equipe, auditoria, relatórios, busca ou assistente.
    for (const page of ["prontuario", "consultas", "laboratorio", "farmacia", "financeiro", "relatorios", "busca",
                        "alertas", "assistente", "auditoria", "status", "portal"]) {
        assert.ok(!canOpen(patient, page), page);
    }
    // Auditoria e status só para o administrador do sistema.
    for (const [role, pages] of Object.entries(ROLE_PAGES)) {
        if (role !== "ADMIN_SISTEMA") assert.ok(!pages.includes("auditoria") && !pages.includes("status"), role);
    }
    // Agendar consulta (ADR-033): autoatendimento só do paciente.
    for (const [role, pages] of Object.entries(ROLE_PAGES)) {
        assert.equal(pages.includes("agendar"), role === "PACIENTE", role);
    }
    // Laboratório: só o fluxo de exames; Farmácia: sem financeiro e sem prontuário.
    assert.ok(!canOpen({ role: "LABORATORIO" }, "busca") && !canOpen({ role: "LABORATORIO" }, "painel"));
    assert.ok(!canOpen({ role: "FARMACIA" }, "financeiro") && !canOpen({ role: "FARMACIA" }, "prontuario"));
    // ADMIN (2026-11-27): acesso total, inclusive telas clínicas e financeiras; sem caixa de setor e sem
    // o portal de atendimento dos profissionais.
    for (const page of ["prontuario", "consultas", "laboratorio", "farmacia", "financeiro", "busca", "usuarios"]) {
        assert.ok(canOpen(admin, page), page);
    }
    assert.ok(!canOpen(admin, "notificacoes") && !canOpen(admin, "portal"));
    // Farmácia sem busca global (dados mínimos do fluxo farmacêutico).
    assert.ok(!canOpen({ role: "FARMACIA" }, "busca"));
});

test("gestão de usuários é tela só do administrador do sistema", () => {
    assert.ok(canOpen(admin, "usuarios"));
    for (const role of Object.keys(ROLE_PAGES).filter(r => r !== "ADMIN_SISTEMA")) {
        assert.ok(!canOpen({ role }, "usuarios"), role);
    }
});

test("caminho da página vira o id da tela", () => {
    assert.equal(pageIdFromPath("/"), "portal");
    assert.equal(pageIdFromPath("/app/prontuario"), "prontuario");
    assert.equal(pageIdFromPath("/login"), null);
    assert.equal(pageIdFromPath("/app/prontuario/x"), null);
});

test("menu lateral mostra só as telas do perfil, com a página atual marcada uma vez", () => {
    save(doctor);
    renderNav("prontuario");
    const hrefs = menuHrefs();
    assert.deepEqual(hrefs.sort(), ["/", "/app/alertas", "/app/assistente", "/app/busca", "/app/consultas",
        "/app/laboratorio", "/app/notificacoes", "/app/painel", "/app/profissionais", "/app/prontuario"].sort());
    assert.equal(env.document.querySelectorAll('[aria-current="page"]').length, 1);
    // As seções começam abertas e o botão recolhe e expande a lista.
    const toggle = env.document.querySelector('button[aria-controls="nav-menu-atendimento"]');
    assert.equal(toggle.getAttribute("aria-expanded"), "true");
    toggle.click();
    assert.equal(toggle.getAttribute("aria-expanded"), "false");
    assert.equal(env.document.getElementById("nav-menu-atendimento").hidden, true);
    toggle.click();
    assert.equal(env.document.getElementById("nav-menu-atendimento").hidden, false);
});

test("paciente: menu sem telas da equipe, sem busca e sem seção Gestão de equipe", () => {
    save(patient);
    renderNav("painel");
    assert.deepEqual(menuHrefs().sort(), ["/app/agendar", "/app/notificacoes", "/app/painel", "/app/profissionais"]);
    assert.equal(env.document.getElementById("nav-menu-atendimento"), null);  // seção vazia não aparece
    assert.equal(env.document.getElementById("nav-search-input"), null);
    assert.equal(env.document.getElementById("nav-mobile-search"), null);
});

test("administrador do sistema: sem sino de notificações e com a documentação da API", () => {
    save(admin);
    renderNav("painel");
    const bell = env.document.querySelector("[data-bell]");
    assert.ok(bell.classList.contains("hidden"));
    assert.ok(menuHrefs().includes("/docs"));
    save(doctor);
    env = installDom('<!doctype html><body><nav id="app-nav"></nav></body>');
    renderNav("painel");
    assert.ok(!menuHrefs().includes("/docs"));
});

test("elementos com data-requires somem sem a permissão", () => {
    env = installDom('<!doctype html><body><nav id="app-nav"></nav><main><button id="a" data-requires="appointment:write">Nova</button>'
        + '<button id="b" data-requires="finance:write">Fatura</button></main></body>');
    save(doctor);
    renderNav("consultas");
    assert.ok(env.document.getElementById("a"));
    assert.equal(env.document.getElementById("b"), null);
});

test("gaveta do menu: o botão do cabeçalho abre, Esc fecha e devolve o foco; há link para pular ao conteúdo", () => {
    env = installDom('<!doctype html><body><nav id="app-nav"></nav><main><p>conteúdo</p></main></body>');
    save(doctor);
    renderNav("painel");
    const nav = env.document.getElementById("app-nav");
    const toggle = env.document.getElementById("nav-toggle");
    assert.equal(nav.getAttribute("aria-label"), "Navegação principal");
    assert.equal(toggle.getAttribute("aria-controls"), "app-nav");
    assert.equal(toggle.getAttribute("aria-expanded"), "false");
    toggle.click();
    assert.equal(nav.dataset.open, "true");
    assert.equal(toggle.getAttribute("aria-expanded"), "true");
    assert.ok(env.document.querySelector(".hos-backdrop"));
    env.document.dispatchEvent(new env.window.KeyboardEvent("keydown", { key: "Escape" }));
    assert.equal(nav.dataset.open, "false");
    assert.equal(env.document.activeElement, toggle);
    assert.equal(env.document.querySelector(".hos-backdrop"), null);
    const skip = env.document.querySelector(".hos-skip");
    assert.equal(skip.getAttribute("href"), `#${env.document.querySelector("main").id}`);
    assert.equal(env.document.body.firstElementChild, skip);
});

test("trocar de perfil refaz o menu sem recarregar; a identidade é só exibida", () => {
    save(doctor);
    renderNav("painel");
    setProfile(nurse);
    assert.ok(menuHrefs().includes("/"));
    assert.ok(!menuHrefs().includes("/app/busca"));  // enfermagem não tem a busca global
    assert.equal(env.document.querySelector("[data-nav-profile]").textContent, "Rui Costa");
    const identity = env.document.querySelector("[data-profile]");
    assert.equal(identity.tagName, "P");
    assert.equal(env.document.querySelector("[data-profile-description]").textContent,
        "Conectado como Rui Costa (Enfermeiro(a))");
    identity.click();
    assert.equal(env.document.getElementById("profile-picker"), null);
    assert.equal(env.document.querySelectorAll("[data-sector], [data-patient-search]").length, 0);
});

test("rótulo do perfil é escapado", () => {
    save({ ...doctor, label: '<img src=x onerror="alert(1)">' });
    renderNav("painel");
    assert.equal(env.document.querySelectorAll("#app-nav img").length, 0);
    assert.match(env.document.querySelector("[data-nav-profile]").textContent, /<img src=x/);
});

test("autor do registro é sugerido pelo perfil profissional e agrupado por tipo", () => {
    const professionals = [
        { id: "1", full_name: "Ana Lima", professional_type: "MEDICO" },
        { id: "2", full_name: "Rui Costa", professional_type: "ENFERMEIRO" },
    ];
    const select = () => env.document.body.appendChild(env.document.createElement("select"));
    save(nurse);
    const forNurse = select();
    fillAuthorSelect(forNurse, professionals);
    assert.equal(forNurse.value, "2");
    assert.deepEqual([...forNurse.querySelectorAll("optgroup")].map(g => g.label), ["Médico(a)", "Enfermeiro(a)"]);
    save(patient);
    const forPatient = select();
    fillAuthorSelect(forPatient, professionals, { placeholder: "Selecione" });
    assert.equal(forPatient.value, "");
    assert.equal(forPatient.options[0].textContent, "Selecione");
});

test("visão do Painel e do portal acompanham o papel", () => {
    assert.equal(dashboardViewFor(patient), "patient");
    assert.equal(dashboardViewFor(doctor), "professional");
    assert.equal(dashboardViewFor(nurse), "nursing");
    assert.equal(dashboardViewFor({ role: "PROFISSIONAL_SAUDE" }), "professional");
    assert.equal(dashboardViewFor({ role: "FARMACIA" }), "pharmacy");
    assert.equal(dashboardViewFor({ role: "LABORATORIO" }), "laboratory");
    assert.equal(dashboardViewFor({ role: "ADMINISTRATIVO" }), "admin");
    assert.equal(dashboardViewFor(admin), "admin");
    // Perfil antigo sem papel: pelo público e setor.
    assert.equal(dashboardViewFor({ audience: "SETOR", sector: "LABORATORIO" }), "laboratory");
    assert.equal(dashboardViewFor(null), "admin");
    assert.equal(portalViewFor(doctor), "doctor");
    assert.equal(portalViewFor(nurse), "nursing");
    assert.equal(portalViewFor({ role: "PROFISSIONAL_SAUDE", professional_type: "PSICOLOGO" }), "psychology");
    for (const profile of [patient, admin, { role: "FARMACIA" }, { role: "LABORATORIO" }, { role: "ADMINISTRATIVO" }]) {
        assert.equal(portalViewFor(profile), null, profile.role);
    }
});
