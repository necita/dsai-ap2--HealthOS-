# ADR-032 — Documentação da API em produção restrita ao administrador

> Registro em arquivo próprio porque `docs/DECISOES.md` tem alterações locais ainda não publicadas.
> Ao publicá-las, mover este texto para o fim de `docs/DECISOES.md`, mantendo a numeração, e apagar
> este arquivo.

**Contexto.** O ADR-031 e o requisito RS-14 (`SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md`)
desligaram `/docs`, `/redoc` e `/openapi.json` com `ENVIRONMENT=production`. O RS-14 também admite
deixá-los "só para `system:admin`". A avaliação da AP2 precisa consultar a documentação no serviço
publicado (`https://dsai-ap2-healthos.onrender.com/docs`), que respondia 404. Além disso, o `/redoc`
padrão do FastAPI 0.115 carrega `redoc@next`. Essa tag passou a apontar para a versão 3.0, um módulo ES
que a página carrega como script comum, e a página fica em branco.

**Decisão.**
- Desligar as rotas padrão do FastAPI (`docs_url`, `redoc_url` e `openapi_url` iguais a `None`) e
  registrar rotas próprias para `/docs`, `/redoc` e `/openapi.json`. Nenhuma delas entra no schema.
- Fora de produção, as três continuam abertas, como antes.
- Em produção, exigem sessão válida com a permissão `system:admin`, a mesma usada por `/metrics`:
  - sem sessão, as páginas redirecionam para `/login` (303), como o portal, e `/openapi.json`
    responde 401;
  - com sessão de outro perfil, as três respondem 403.
- A documentação descreve a API, mas não dá acesso a ela: cada rota de `/api/v1` continua com a
  própria autorização (ADR-031). O schema não contém valores de configuração.
- ReDoc fixado em `redoc@2.5.0`.

**Consequências.**
- O administrador consulta Swagger, ReDoc e OpenAPI no serviço publicado. Visitantes anônimos e
  demais perfis continuam sem o mapa da API.
- No Swagger, as chamadas de alteração feitas pelo "Try it out" continuam recusadas sem o cabeçalho
  `X-HealthOS-Request` (proteção contra CSRF do ADR-031). As consultas usam o cookie da sessão.
- A atualização do ReDoc passa a ser manual, por troca da versão fixada.
- Testes: `tests/api/test_production_deploy.py`, que cobre anônimo, perfis sem permissão,
  administrador, ausência de segredos e desenvolvimento, e `tests/api/test_auth_api.py`.
