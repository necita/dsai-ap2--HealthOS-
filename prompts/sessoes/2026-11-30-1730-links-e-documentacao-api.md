# Sessão 2026-11-30 — Links dos ambientes e documentação da API

## Identificação

- Data: 2026-11-30, a partir das 17h30 (-03:00).
- Agente: Claude Code (extensão do VS Code).
- Modelo: Claude Opus 5.5 (`claude-opus-5-5`).
- Responsável pelas autorizações: Necy Trindade.

## Objetivo

- Separar no README os endereços do AP1 e da AP2.
- Investigar `/docs`, `/redoc` e `/openapi.json` nos dois ambientes e corrigir a documentação da API
  da AP2 sem enfraquecer o controle de acesso.
- Carga oficial de demonstração no AP1, condicionada a um backup prévio.

## Verificações (GET, sem login)

- AP1: `/`, `/status`, `/health`, `/docs`, `/openapi.json` e `/redoc` → 200.
  - Swagger conferido num navegador sem interface, com endpoints e modelos visíveis.
  - OpenAPI 3.1: 127 caminhos, 150 operações, 200 modelos.
  - `/redoc` fica em branco, porque `redoc@next` resolve para 3.0.0-rc.4 e o navegador acusa
    `Cannot use 'import.meta' outside a module`. Com `redoc@2.5.0`, o mesmo schema renderiza.
- AP2:
  - `/` → 303 para `/login`; `/login` → 200; `/status` e `/health` → 200;
  - `/docs`, `/redoc` e `/openapi.json` → 404, desligados por `ENVIRONMENT=production` (RS-14).

## Alterações

- Branch `fix/documentacao-api-producao`, commit `3ffc904`, a partir de `c5edfe2`:
  - `main.py`: a documentação em produção passa a responder só para `system:admin`, e o ReDoc fica
    fixado em 2.5.0;
  - testes;
  - `docs/ADR-032-documentacao-da-api-em-producao.md`. O registro fica em arquivo próprio porque
    `docs/DECISOES.md` tem alterações locais protegidas.
  - `pytest`: 995 aprovados, 1 ignorado.
  - Execução local com banco descartável: `/docs`, `/redoc` e `/openapi.json` → 200, e o ReDoc
    renderiza sem erro.
- Branch `docs/documentacao-ambientes`:
  - README com os dois ambientes e os endereços de Swagger, ReDoc e OpenAPI de cada um;
  - `docs/AMBIENTES.md`, `docs/SEGURANCA.md` e `docs/DEPLOY_RENDER.md` atualizados com APIs,
    documentação, saúde e requisitos de autenticação;
  - este registro e o diário.

## Não realizado

- Integração da correção na `feature/autenticacao-controle-acesso`, que dispararia a publicação:
  o push direto foi bloqueado pela proteção de permissões do agente. Fica para o pull request.
- Carga de demonstração no AP1:
  - o agente não tem acesso ao Render nem ao banco, e o backup prévio exigido não pôde ser feito;
  - a operação foi interrompida antes de qualquer escrita, e `SEED_DEMO_DATA` não foi alterado.
- Os sete documentos protegidos não foram alterados nem incluídos em commits.
