# Segurança

Visão consolidada da autenticação, da autorização e das limitações de segurança das duas versões do
HealthOS. Os detalhes de configuração do AP2 (proxy, limites de tentativas, cadastro, recuperação de
senha e escopo do paciente) estão no [`README`](../README.md); as decisões, no ADR-031 de
[`DECISOES.md`](DECISOES.md).

> Aplicação didática com dados fictícios. Não usar com dados reais de pacientes.

## AP1: sem autenticação

Situação do código herdado (`ap1-base`, versão 1.14.0), conferida no repositório do AP1:

- **A API não exige login.** O perfil é escolhido no navegador e guardado no `localStorage`
  (ADR-002: "Sem autenticação; perfis apenas simulados").
- O endpoint legado `POST /api/v1/auth/login` compara a senha recebida com o valor gravado em
  `users.password_hash` sem hash (`authenticate_user_use_case.py`). O usuário criado na
  inicialização tem nesse campo um valor fixo definido no código.
- CORS liberado para qualquer origem (`allow_origins=["*"]`, com credenciais).
- `/docs`, `/redoc` e `/openapi.json` ficam públicos.
- `ARCHITECTURE.md` e `SPECIFICATIONS.md` descrevem RBAC e auditoria automática que o código
  herdado não aplica (o `PermissionChecker` não restringe acesso). Em caso de dúvida, vale o código.

**Consequência para a publicação independente do AP1:** qualquer pessoa com o endereço pode ler e
gravar dados pela API. O banco do AP1 deve conter somente dados fictícios.

## AP2: autenticação obrigatória e controle de acesso

Implementado na branch `feature/autenticacao-controle-acesso` (spec
[`SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md`](../SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md)
e adendos de 27/11/2026).

| Mecanismo | Implementação |
|---|---|
| Senhas | `scrypt` da biblioteca padrão (`passwords.py`), comparação em tempo constante; senhas herdadas em outro formato nunca autenticam |
| Sessão | Cookie `hos_session` (HttpOnly, SameSite=Strict, Secure em produção), token aleatório de 256 bits; o banco guarda só o SHA-256; expira por inatividade (30 min) e por tempo absoluto (8 h); logout revoga |
| Autorização | `authorize` (`app/presentation/api/security.py`) em todos os routers de `/api/v1`: rota sem regra declarada é negada (403); sem sessão válida, 401; permissão do perfil conferida em cada rota (`route_permissions.py`) |
| Escopo de dados | O perfil Paciente lê só os próprios dados, identificados pela sessão (`patient_scope.py`); os demais perfis têm escopo assistencial e de função (`care_scope.py`) |
| Autoria | O autor informado no corpo da requisição precisa ser o usuário ou profissional da sessão |
| CSRF | Métodos que alteram dados exigem o cabeçalho `X-HealthOS-Request: 1` e conferem `Origin` com `ALLOWED_ORIGINS` |
| Tentativas de login | 5 falhas em 15 minutos por conta; dispositivo conhecido (`hos_device`) com limite próprio; limite por IP desligado em produção |
| Página inicial | `GET /` valida a sessão no servidor e responde 303 para `/login` sem sessão válida |
| Cabeçalhos | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`; `Cache-Control: no-store` na API e nas páginas, `no-cache` em `/static` |
| CORS | Desligado por padrão; só origens explícitas de `ALLOWED_ORIGINS`, nunca `*` com credenciais |
| Produção | `ENVIRONMENT=production` recusa configuração insegura (ver [`DEPLOY_RENDER.md`](DEPLOY_RENDER.md#verificações-de-produção-a-aplicação-não-inicia-se-alguma-falhar)) e restringe a documentação da API (próxima linha) |
| Documentação da API | Versão publicada (`c5edfe2`): `/docs`, `/redoc` e `/openapi.json` desligados em produção. Correção `3ffc904` (ADR-032), ainda não publicada: só para sessão com `system:admin`; sem sessão, redireciona para `/login` (páginas) ou responde 401 (schema); outros perfis recebem 403 |

Perfis: administrador do sistema (código `ADMIN_SISTEMA`), `MEDICO`, `PROFISSIONAL_SAUDE`, `ENFERMAGEM`, `LABORATORIO`, `FARMACIA`,
`ADMINISTRATIVO` e `PACIENTE`. O catálogo de permissões fica no código
(`app/application/services/permission_catalog.py`) e é gravado nas tabelas `roles` e `permissions`
na inicialização.

## Limitações conhecidas do AP2

- **Sem limite por IP em produção.** O Render não oferece IP de cliente comprovado. Tentativas de
  senha comum em muitas contas (*password spraying*) só são contidas pelo limite de cada conta.
- **Bloqueio temporário por terceiros.** Quem conhece um e-mail pode bloquear o login dessa conta
  por 15 minutos para navegadores desconhecidos.
- **E-mail só de teste.** A recuperação de senha envia apenas para a caixa de testes do Mailtrap e
  para domínios de teste; está desligada no `render.yaml` (`MAIL_PROVIDER=disabled`).
- **Cadastro público desligado** (`PUBLIC_SIGNUP_ENABLED=false`), aguardando decisão da equipe.
- **Specs com aprovação pendente.** Parte das specs de 27/11/2026 implementadas registra
  "Aprovação da equipe: pendente" (ver [`FUNCIONALIDADES.md`](FUNCIONALIDADES.md)).
- **Documentação herdada divergente.** `ARCHITECTURE.md` e `SPECIFICATIONS.md` não foram
  reescritos e descrevem um modelo de segurança diferente do implementado.

## Segredos

- Nenhum segredo é versionado: `.env` está no `.gitignore` e os valores de produção ficam no
  painel do Render (`sync: false` ou `generateValue: true` no `render.yaml`).
- As senhas das contas de demonstração não são publicadas em documentos, testes nem registros.
- Ao colar uma URL de banco no painel, usar o botão de copiar do Render e não salvar o valor em
  arquivos, conversas ou capturas de tela.
