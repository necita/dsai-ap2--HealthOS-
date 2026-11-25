# Autenticação obrigatória e controle de acesso por perfil (2026-11-25)

Spec da AP2. **Funcionalidade nova** e mudança de arquitetura: substitui a decisão de "sem
autenticação" (ADR-002) e o caráter só sugestivo da navegação por perfil (ADR-027). Decisões
registradas no ADR-031 (`docs/DECISOES.md`). Esta spec só documenta. A implementação depende de
autorização.

**Prioridade (decisão da equipe em 2026-11-25).** Autenticação e autorização são a prioridade
máxima da AP2. O resumo em PDF e o controle de retornos ficam adiados para depois desta entrega.
Sinais vitais e linha do tempo continuam no planejamento, desde que não comprometam esta entrega
até 30/11/2026.

## O quê e por quê

Todos os usuários acessam o mesmo endereço, fazem login e só veem e usam o que o seu perfil
permite. O controle vale no **servidor**, para páginas e para a API. Menus escondidos não são
segurança.

## Auditoria da situação atual (`feature/redesign-visual`, base `ap1-base`)

Verificação feita no código e, para as contagens, numa cópia descartável do banco em modo
somente leitura.

| # | Tema | Situação encontrada | Evidência |
|---|---|---|---|
| 1 | Cadastro e armazenamento de usuários | Tabela `users` com e-mail, CPF, nome, telefone, `is_active` e `password_hash`. Criação por `POST /api/v1/admin/users`, aberta ao público. A única conta existente é o "Médico da Demonstração", recriada a cada inicialização | `models/user_model.py`, `use_cases/create_user_use_case.py`, `main.py` (startup) |
| 2 | Senhas | **Gravadas em texto puro** no campo `password_hash`. O login compara com `!=` (comparação não constante). A conta de demonstração tem a senha `demo-only`, que está no código | `create_user_use_case.py` ("salva em texto puro"), `authenticate_user_use_case.py`, `main.py` |
| 3 | Papéis e permissões | As tabelas `roles`, `permissions`, `user_roles` e `role_permissions` existem, mas estão **vazias**. Entidades `Role` e `Permission` (padrão `modulo:acao`). `AssignRoleUseCase` sem rota | `models/role_models.py`, `domain/entities/role.py`, `permission.py` |
| 4 | Login e sessão | `POST /api/v1/auth/login` devolve JWT HS256 (acesso de 30 min, renovação de 7 dias). Não há rota de renovação, logout nem revogação. O portal não usa o login | `auth/router.py`, `security/jwt_handler.py` |
| 5 | Endpoints que exigem autenticação | **Nenhum.** `get_current_user` existe, mas não é usado em nenhuma rota. As 149 rotas (68 GET, 68 POST, 8 PATCH, 3 PUT, 2 DELETE) são públicas, inclusive `/docs`, `/openapi.json`, `/metrics` e `/status` | `security/auth_middleware.py`, `main.py` |
| 6 | Autorização no backend | `PermissionChecker` aparece em cerca de 25 rotas antigas, mas **sempre devolve `True`** ("Bypass ... para demonstração pública"). Não há verificação por recurso, ou seja, nenhum vínculo entre profissional e paciente | `security/permission_checker.py` |
| 7 | Perfil no frontend | O perfil (setor, profissional ou paciente) é escolhido livremente num diálogo e guardado no `localStorage` (`healthos.profile`). `role-nav.js` só monta sugestões no menu "Para você". Todas as telas ficam acessíveis, e a API recebe o destinatário da caixa de notificações (`recipient_id`) vindo do cliente | `components/profile.js`, `core/role-nav.js`, `engagement/router.py` (`/inbox`) |
| 8 | Usuários fictícios | Só o médico de demonstração (`medico.demo@healthos.local`). O seed cria profissionais e pacientes fictícios, mas nenhuma conta de acesso. Profissionais e pacientes **não têm ligação** com `users` | `main.py`, `seed/*.py`, `models/professional_model.py` |
| 9 | Auditoria | `audit_events` (ADR-017) registra eventos de domínio, sem o **autor da ação**. `AuditInterceptor` existe, mas não está registrado e grava `user_id` aleatório | `models/engagement_model.py`, `security/audit_interceptor.py` |
| 10 | Outros pontos | CORS com `allow_origins=["*"]` e `allow_credentials=True`; o portal cadastra pacientes sem identificação; o servidor MCP opcional chama os casos de uso direto, sem a API | `main.py`, `static/js/pages/portal.js`, `app/presentation/mcp/server.py` |

### Vulnerabilidades e limitações

1. Qualquer visitante lê, cria e altera qualquer dado, inclusive prontuários, usuários e auditoria.
2. Senhas em texto puro e senha de demonstração no código-fonte.
3. Login legado que emite tokens sem que nenhuma rota os exija. A ausência de logout e revogação
   tornaria os tokens irrevogáveis se passassem a valer.
4. Perfil decidido pelo cliente, o que permite trocar de identidade sem limite.
5. A caixa de notificações aceita qualquer `recipient_id`, o que deixa ler as notificações de
   outra pessoa.
6. CORS aberto com credenciais. Inofensivo hoje, perigoso assim que houver cookie de sessão.
7. Documentação da API, métricas e contagens públicas.
8. Sem limite de tentativas de login e sem registro de falhas.
9. Auditoria sem autor, o que impede responsabilizar alguém por uma ação.
10. O servidor MCP contorna qualquer controle feito na API. Não pode ser publicado.

### O que pode ser aproveitado com segurança

- A tabela `users` e as colunas existentes: `password_hash` (String 255) comporta o novo formato
  de hash.
- As tabelas `roles`, `permissions`, `user_roles` e `role_permissions`, e as entidades `Role` e
  `Permission`, incluindo o padrão `modulo:acao`.
- O publicador de eventos e a auditoria (ADR-016, ADR-017) para registrar eventos de acesso.
- A estrutura em camadas: a verificação entra como dependência do FastAPI e como política na camada
  de aplicação, sem mudar a arquitetura.
- `PROFILE_PAGES` (`role-nav.js`) como ponto de partida do mapa entre página e perfil, só para
  montar o menu.

Não devem ser aproveitados:
- `PermissionChecker` atual;
- `AuthenticateUserUseCase` (texto puro);
- emissão de JWT sem revogação;
- `AuditInterceptor`;
- a escolha de perfil no `localStorage` como identidade.

## Escopo

1. Login obrigatório com e-mail e senha. Logout. Sessão com expiração por inatividade e
   expiração absoluta.
2. Senhas com hash seguro e verificação em tempo constante. Nenhuma senha em texto puro aceita.
3. Proteção das páginas (`/`, `/app/{page}`) e de toda a API `/api/v1`, exceto login e saúde.
4. Autorização por permissão, agrupada em 8 perfis: os 7 pedidos e `PROFISSIONAL_SAUDE`.
5. Restrição de acesso aos dados de pacientes: próprio paciente, vínculo assistencial, setor e
   dados mínimos.
6. Administração de usuários e perfis só pelo administrador do sistema, com proteção contra
   elevação de privilégio.
7. Auditoria de eventos de acesso e registro do autor de cada ação.
8. Contas fictícias de demonstração, uma por perfil, com senhas fora do repositório.
9. Ajustes de segurança da aplicação: CORS restrito, cabeçalhos de segurança, documentação e
   métricas restritas.

## Fora do escopo

- Login social, SSO, OAuth, autenticação em dois fatores, recuperação de senha por e-mail.
- Cadastro público de pacientes (autocadastro). O cadastro passa a ser feito pelo perfil
  administrativo.
- Edição de papéis e permissões em tempo de execução. O catálogo fica no código.
- Servidor MCP (continua opcional, local e não publicável).
- Política de conteúdo (CSP) estrita. O Tailwind Play CDN exige exceções; isso fica para spec
  futura.

## Requisitos funcionais

| Código | Requisito |
|---|---|
| RF-01 | Página de login única (`/login`). Quem não está autenticado e acessa `/` ou `/app/*` vai para `/login?next=<caminho>`. O `next` só aceita caminhos internos |
| RF-02 | Login com e-mail e senha. Sucesso cria a sessão e leva à página inicial do perfil (ou ao `next`, se permitido) |
| RF-03 | Logout encerra a sessão no servidor e no navegador |
| RF-04 | `GET /api/v1/auth/me` devolve nome, perfil, permissões e vínculos (profissional, paciente, setor). O frontend monta menus e telas a partir disso |
| RF-05 | Troca da própria senha com a senha atual. Contas de demonstração não trocam senha |
| RF-06 | Administrador do sistema: criar, desativar e reativar usuários, definir o perfil, ligar a um profissional ou paciente, redefinir senha (com troca obrigatória no próximo acesso) |
| RF-07 | Página proibida para o perfil mostra 403 com explicação e link para a página inicial do perfil. A API devolve 403 sem detalhe sensível |
| RF-08 | Paciente vê só os próprios dados: prontuário, consultas, exames liberados, sinais vitais, notificações |
| RF-09 | Listas e buscas mostram só os registros que o perfil pode ver |

## Requisitos de segurança

| Código | Requisito |
|---|---|
| RS-01 | Hash `scrypt` da biblioteca padrão (`hashlib.scrypt`, N=2^14, r=8, p=1, sal aleatório de 16 bytes), no formato `scrypt$N$r$p$sal$hash`. Comparação com `hmac.compare_digest`. Hash que não está nesse formato nunca é aceito |
| RS-02 | Senha com no mínimo 10 caracteres, diferente do e-mail, fora de uma lista curta de senhas comuns |
| RS-03 | Sessão no servidor: token aleatório (`secrets.token_urlsafe(32)`), guardado só como SHA-256 na tabela `auth_sessions`. Cookie `hos_session` com `HttpOnly`, `SameSite=Strict`, `Path=/` e `Secure` quando servido por HTTPS |
| RS-04 | Expiração: 30 min de inatividade e 8 h no total. A atividade renova só a inatividade |
| RS-05 | Logout, troca ou redefinição de senha e desativação do usuário revogam as sessões |
| RS-06 | Novo token de sessão a cada login (sem fixação de sessão) |
| RS-07 | Requisições que alteram dados (POST, PUT, PATCH, DELETE) exigem o cabeçalho `X-HealthOS-Request: 1` e um `Origin` igual ao do próprio sistema, quando houver. Somado ao `SameSite=Strict`, isso impede CSRF |
| RS-08 | CORS sem `*`: só a própria origem, ou lista explícita por variável de ambiente |
| RS-09 | Limite de tentativas: 5 falhas por conta em 15 min bloqueiam a conta por 15 min; 20 falhas por IP em 15 min bloqueiam o IP. Guardar só hash do e-mail e do IP. A mensagem de erro é sempre genérica ("E-mail ou senha inválidos") |
| RS-10 | Toda rota de `/api/v1` declara a permissão exigida. Um teste percorre `app.routes` e falha se alguma rota não declarar, exceto login, `/health` e arquivos estáticos |
| RS-11 | A verificação de acesso ao paciente fica na camada de aplicação (`AccessPolicy`), não só no router, para valer também em listas, buscas, linha do tempo, relatórios e assistente de IA |
| RS-12 | Elevação de privilégio: só `system:admin` atribui perfis. Ninguém altera o próprio perfil nem desativa a si mesmo. O último administrador ativo não pode ser removido. Perfis e permissões não são editáveis pela API |
| RS-13 | A identidade vem só da sessão. Parâmetros como `recipient_id`, `professional_id` do autor e `patient_id` do paciente logado são conferidos com a sessão ou preenchidos por ela |
| RS-14 | `/docs`, `/redoc` e `/openapi.json` desligados em produção (`ENVIRONMENT=production`) ou só para `system:admin`. `/metrics` e o detalhe de `/status` só para `system:admin`. `/health` continua público |
| RS-15 | Cabeçalhos: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin` e `Cache-Control: no-store` nas respostas da API e das páginas autenticadas |
| RS-16 | Respostas de erro de autenticação não revelam se o e-mail existe |
| RS-17 | O servidor MCP não pode ser publicado. Isso fica documentado no README e no ADR-031 |

## Modelo de dados

Respeita o ADR-003: **só tabelas novas**, sem `ALTER`, criadas pelo `create_all` também no
PostgreSQL do deploy. As tabelas existentes de papéis passam a ser preenchidas.

| Tabela | Situação | Colunas principais |
|---|---|---|
| `users` | existente, sem mudança de estrutura | `password_hash` passa a guardar `scrypt$...` |
| `roles`, `permissions`, `role_permissions` | existentes, hoje vazias | preenchidas na inicialização, de forma idempotente, a partir do catálogo no código (como o catálogo de exames, ADR-012) |
| `user_roles` | existente | um perfil por usuário no escopo desta spec (regra no caso de uso) |
| `user_access_profiles` | **nova**, 1:1 com `users` | `user_id` (PK, FK), `professional_id` (FK, único, opcional), `patient_id` (FK, único, opcional), `sector` (opcional), `is_demo`, `must_change_password`, `locked_until`, `created_at`, `updated_at` |
| `auth_sessions` | **nova** | `id`, `user_id` (FK), `token_hash` (único), `created_at`, `last_seen_at`, `idle_expires_at`, `absolute_expires_at`, `revoked_at`, `revoked_reason`, `user_agent` (até 200 caracteres) |
| `auth_login_attempts` | **nova** | `id`, `email_hash`, `ip_hash`, `succeeded`, `attempted_at` (índices por `email_hash` e por `ip_hash` com a data) |
| `audit_event_actors` | **nova**, 1:1 com `audit_events` | `audit_event_id` (PK, FK), `user_id`, `role` |

As contas existentes com senha fora do formato `scrypt$` ficam sem acesso até o administrador
redefinir a senha. A conta "Médico da Demonstração" criada na inicialização passa a ter hash
inutilizável (`!`): continua servindo de dono da agenda legada, sem poder fazer login.

## Perfis e permissões

### Perfis e vínculos

| Perfil | Código | Vínculo obrigatório |
|---|---|---|
| Médico | `MEDICO` | profissional do tipo `MEDICO` |
| Paciente | `PACIENTE` | paciente |
| Enfermagem | `ENFERMAGEM` | profissional do tipo `ENFERMEIRO` |
| Laboratório | `LABORATORIO` | setor `LABORATORIO` (profissional opcional) |
| Administrativo | `ADMINISTRATIVO` | setor `RECEPCAO` ou `ADMINISTRACAO` |
| Farmácia | `FARMACIA` | profissional do tipo `FARMACEUTICO` ou setor `FARMACIA` |
| Administrador do sistema | `ADMIN_SISTEMA` | nenhum |
| Profissional de saúde | `PROFISSIONAL_SAUDE` | profissional do tipo `PSICOLOGO`, `NUTRICIONISTA` ou `FISIOTERAPEUTA` |

`PROFISSIONAL_SAUDE` (decisão da equipe em 2026-11-25) tem **permissões próprias**, listadas no
catálogo. Não herda as permissões do médico: não prescreve (`prescription:write`), não pede exames
(`exam:request`) e não altera diagnósticos. Profissionais do tipo `OUTRO` continuam sem conta até
uma decisão específica.

Na validação do vínculo, a conta precisa corresponder ao tipo do profissional. Uma conta
`PROFISSIONAL_SAUDE` ligada a um médico, ou uma conta `MEDICO` ligada a um psicólogo, é recusada.

### Escopo do acesso a pacientes (`AccessPolicy`)

| Escopo | Regra |
|---|---|
| Próprio (P) | `patient_id` da sessão |
| Vínculo (V) | O profissional (médico ou profissional de saúde) tem consulta com o paciente nos últimos 365 dias ou agendada; ou é autor de evolução, prescrição ou pedido de exame do paciente; ou registrou sinais vitais dele |
| Setor (S) | Todos os pacientes, só para os dados da função do setor |
| Mínimo (M) | Só identificação: nome, idade, data de nascimento, CPF mascarado (ADR-030). Sem contato nem conteúdo clínico |
| Todos (T) | Todos os registros do módulo |

Acesso de emergência (registrar o motivo e liberar o prontuário fora do vínculo por 1 h, sempre
auditado) fica na Fase 3.

### Matriz de acesso

Legenda: **C** consultar, **Cr** criar, **A** alterar, **E** excluir ou desativar, **Adm**
administrar. Entre parênteses, o escopo (P, V, S, M, T). Um traço indica sem acesso.

| Funcionalidade | Médico | Prof. de saúde | Paciente | Enfermagem | Laboratório | Administrativo | Farmácia | Admin. do sistema |
|---|---|---|---|---|---|---|---|---|
| Cadastro do paciente (dados pessoais) | C (V) | C (V) | C (P) | C (S) | C (M) | C, Cr, A (T) | C (M) | — |
| Perfil estendido e contatos de emergência | C (V) | C (V) | C, A (P) | C (S) | — | C, Cr, A, E (T) | — | — |
| Prontuário: resumo, alergias, condições | C, Cr, A (V) | C (V) | C (P) | C, Cr (S) | C (M) + alergias | — | C (M) + alergias | — |
| Diagnósticos | C, Cr, A (V) | C (V) | C (P, confirmados) | C (S) | — | — | — | — |
| Procedimentos | C, Cr, A (V) | C, Cr (V) | C (P) | C (S), Cr | — | — | — | — |
| Evoluções clínicas | C, Cr, A, assinar (V; altera só as próprias em rascunho) | C, Cr, A, assinar (V; só as próprias) | C (P, só assinadas) | C (S), Cr, A, assinar (próprias) | — | — | — | — |
| Linha do tempo | C (V) | C (V) | C (P) | C (S) | — | — | — | — |
| Sinais vitais | C, Cr (V) | C, Cr (V) | C (P) | C, Cr (S) | — | — | — | — |
| Exames: pedido | C, Cr, cancelar (V) | C (V, só liberados) | C (P, só liberados) | C (S) | C (S) | — | — | — |
| Exames: coleta, processamento, resultado, validação, liberação | C (V) | — | — | C, coleta (S) | C, Cr, A (S) | — | — | — |
| Prescrições | C, Cr, A, cancelar (V) | C (V) | C (P) | C (S) | — | — | C (S) | — |
| Dispensação | C (V) | — | C (P) | C (S) | — | — | C, Cr (S) | — |
| Estoque, lotes e medicamentos | C | — | — | C | — | C | C, Cr, A, Adm (T) | — |
| Consultas e agenda | C, A estado das próprias (T de agenda; dados do paciente V) | C, A estado das próprias (idem) | C (P), Cr e cancelar as próprias | C (T) | — | C, Cr, A, cancelar (T) | — | — |
| Profissionais e escalas | C | C | C (só nome e especialidade) | C | C | C, Cr, A (T) | C | C |
| Alertas clínicos | C, A reconhecer/resolver (V) | C (V) | — | C, A (S) | — | — | C (estoque) | — |
| Caixa de notificações | C, A (própria) | C, A (própria) | C, A (própria) | C, A (própria e do setor) | C, A (setor) | C, A (setor) | C, A (setor) | C, A (própria) |
| Painéis | clínico (V) | clínico (V) | do paciente (P) | enfermagem (S) | laboratório (S) | gestão (T, agregados) | farmácia (S) | sistema |
| Assistente de IA | C, Cr (V) | C, Cr (V) | C, Cr (P) | C, Cr (S) | — | — | — | — |
| Financeiro e faturamento | — | — | C (P, próprias faturas) | — | — | C, Cr, A, Adm (T) | — | — |
| Relatórios gerenciais | — | — | — | — | — | C (T) | C (estoque) | C (sistema) |
| Resumo do paciente em PDF (spec própria, adiada) | C (V) | C (V) | C (P) | — | — | — | — | — |
| Busca global | C (filtrada por escopo) | C (filtrada por escopo) | — | C (filtrada) | C (exames) | C (cadastro e agenda) | C (medicamentos) | C (usuários) |
| Auditoria | C (eventos dos pacientes V) | C (eventos dos pacientes V) | C (acessos ao próprio prontuário) | — | — | — | — | C, Adm (T) |
| Usuários e perfis | — | — | — | — | — | — | — | C, Cr, A, E, Adm |
| Sistema (`/status` detalhado, `/metrics`, documentação da API) | — | — | — | — | — | — | — | C |

O administrador do sistema **não acessa conteúdo clínico** (menor privilégio). Ele administra
contas e auditoria. Excluir significa desativar ou cancelar: o sistema não apaga registros
clínicos.

**Permissões do `PROFISSIONAL_SAUDE`** (conjunto próprio, sem herança do médico):
`patient:read`, `record:read`, `record:write` (só procedimentos), `evolution:write`,
`evolution:sign`, `vitals:read`, `vitals:write`, `exam:read`, `prescription:read`,
`appointment:read`, `appointment:write` (só o estado das próprias consultas), `professional:read`,
`alert:read`, `inbox:read`, `dashboard:read`, `ai:use`, `search:use`, `audit:read` (pacientes com
vínculo), `summary:export` (quando o PDF existir). **Fora do conjunto:** `prescription:write`,
`exam:request`, `exam:process`, `exam:release`, `dispensation:write`, `stock:write`,
`finance:*`, `user:*`, `role:assign`, `system:*`. Escrever diagnóstico também fica fora.

### Catálogo de permissões (no código)

Formato `modulo:acao`, compatível com a entidade `Permission`:
- `patient:read`, `patient:write`, `patient_profile:write`;
- `record:read`, `record:write`;
- `evolution:write`, `evolution:sign`;
- `vitals:read`, `vitals:write`;
- `exam:read`, `exam:request`, `exam:process`, `exam:release`;
- `prescription:read`, `prescription:write`;
- `dispensation:write`;
- `stock:read`, `stock:write`;
- `appointment:read`, `appointment:write`;
- `professional:read`, `professional:write`;
- `alert:read`, `alert:write`;
- `inbox:read`;
- `dashboard:read`;
- `ai:use`;
- `finance:read`, `finance:write`;
- `report:read`;
- `summary:export`;
- `search:use`;
- `audit:read`;
- `user:read`, `user:write`, `role:assign`;
- `system:monitor`, `system:admin`.

Cada rota declara uma permissão. O escopo (P, V, S, M) é decidido pela `AccessPolicy`.

### Páginas por perfil (servidor)

| Página | Perfis |
|---|---|
| `/` (portal) | todos, com a visão do perfil (paciente, médico, enfermagem; psicólogo na visão de psicologia; os demais vão para a página inicial do perfil) |
| `painel` | todos |
| `prontuario` | Médico, Profissional de saúde, Enfermagem, Paciente (só o próprio) |
| `consultas` | Médico, Profissional de saúde, Enfermagem, Administrativo, Paciente |
| `laboratorio` | Médico, Enfermagem, Laboratório |
| `farmacia` | Farmácia, Médico (consulta), Enfermagem (consulta) |
| `financeiro` | Administrativo, Paciente (próprias faturas) |
| `relatorios` | Administrativo, Farmácia, Admin. do sistema |
| `busca` | todos, exceto Paciente |
| `assistente` | Médico, Profissional de saúde, Enfermagem, Paciente |
| `alertas` | Médico, Profissional de saúde, Enfermagem, Farmácia |
| `notificacoes` | todos |
| `auditoria` | Admin. do sistema, Médico, Profissional de saúde e Paciente (filtrada) |
| `profissionais` | todos, exceto Paciente |
| `status` | Admin. do sistema |
| `usuarios` (nova) | Admin. do sistema |
| `login` (nova) | pública |

## Contas de demonstração

- O seed cria 8 contas fictícias (`<perfil>.demo@healthos.example`), uma por perfil, ligadas a
  profissionais, pacientes e setores fictícios já existentes. A conta `PROFISSIONAL_SAUDE` fica ligada
  a um psicólogo fictício. A criação é idempotente.
- A senha vem da variável de ambiente `DEMO_ACCOUNTS_PASSWORD`, definida só no painel do Render ou
  no ambiente local. **Nunca** no repositório. Sem a variável, as contas de demonstração não são
  criadas.
- A conta de administrador do sistema usa outra variável (`DEMO_ADMIN_PASSWORD`). A credencial não
  é divulgada publicamente: vai só para o professor e os avaliadores.
- Contas `is_demo` não trocam a própria senha, não são promovidas e não podem ser usadas para
  atribuir o perfil de administrador.
- Procedimento de recriação do banco de demonstração documentado no README, por exemplo depois da
  apresentação ou se alguém gravar conteúdo impróprio.

## Auditoria

- Eventos novos:
  - `LOGIN_REALIZADO`, `LOGIN_RECUSADO`, `LOGIN_BLOQUEADO`, `LOGOUT`, `SESSAO_EXPIRADA`;
  - `SENHA_ALTERADA`, `SENHA_REDEFINIDA`;
  - `USUARIO_CRIADO`, `USUARIO_DESATIVADO`, `PERFIL_ATRIBUIDO`;
  - `ACESSO_NEGADO` (403 em dado de paciente);
  - `ACESSO_EMERGENCIAL` (Fase 3).
- Todo evento de domínio passa a gravar o autor (usuário e perfil) em `audit_event_actors`, a
  partir do contexto da requisição (`ContextVar`).
- Falhas com e-mail inexistente usam `entity_id = uuid5(hash do e-mail)` e não gravam o e-mail.
- O paciente consulta quem acessou o próprio prontuário, uma transparência de inspiração na LGPD.

## Compatibilidade

- **Arquitetura:** dependências do FastAPI (`require_session`, `require_permission`) na camada de
  apresentação. `AccessPolicy` e `AccessContext` na camada de aplicação. Repositórios de sessão e
  de usuário na infraestrutura. Frontend sem build (ADR-004). `api.js` envia o cabeçalho RS-07 e
  trata 401 (vai para o login) e 403.
- **Dependências:** **nenhuma nova.** `hashlib.scrypt`, `secrets` e `hmac` são da biblioteca
  padrão. O PyJWT deixa de ser necessário para o login e pode sair num passo posterior.
- **Banco:** só tabelas novas (ADR-003), compatíveis com SQLite e PostgreSQL. As sessões ficam no
  banco e sobrevivem à hibernação do Render.
- **Render:** o cookie `Secure` exige reconhecer o HTTPS atrás do proxy. Será preciso mudar o
  comando de start (`--proxy-headers --forwarded-allow-ips='*'`) e criar as variáveis
  `ENVIRONMENT`, `DEMO_ACCOUNTS_PASSWORD`, `DEMO_ADMIN_PASSWORD` e `PATIENT_SCOPE_ENFORCED`. Fica para a etapa de deploy, com
  autorização.
- **Supabase:** a aplicação conecta como dona das tabelas, então a RLS não interfere. A Data API
  continua desligada.

## Critérios de aceitação

1. CA-AC-01: sem sessão, `/` e `/app/*` redirecionam para `/login?next=...`. `next` externo é
   ignorado.
2. CA-AC-02: sem sessão, toda rota de `/api/v1` devolve 401, exceto `POST /auth/login`. `/health`
   continua 200.
3. CA-AC-03: o teste de catálogo de rotas falha se alguma rota da API não declarar permissão.
4. CA-AC-04: senhas novas ficam no formato `scrypt$`. Nenhuma senha em texto puro existe nem é
   aceita, inclusive a antiga `demo-only`.
5. CA-AC-05: o login com sucesso cria o cookie `hos_session` com `HttpOnly` e `SameSite=Strict`
   (e `Secure` em HTTPS) e grava só o hash do token.
6. CA-AC-06: a mensagem de erro de login é a mesma para e-mail inexistente e senha errada.
7. CA-AC-07: a 6ª falha em 15 min bloqueia a conta por 15 min. O bloqueio por IP funciona.
   Ambos são auditados.
8. CA-AC-08: a sessão expira depois de 30 min sem uso e depois de 8 h no total. Logout revoga e o
   cookie antigo passa a devolver 401.
9. CA-AC-09: troca de senha, redefinição e desativação revogam todas as sessões do usuário.
10. CA-AC-10: requisição que altera dados sem `X-HealthOS-Request` ou com `Origin` diferente
    devolve 403.
11. CA-AC-11: CORS não devolve `Access-Control-Allow-Origin: *`.
12. CA-AC-12: para cada linha da matriz, cada perfil recebe 200 ou 403 conforme a matriz, em teste
    parametrizado a partir do catálogo.
13. CA-AC-13: o paciente A recebe 403 (e evento `ACESSO_NEGADO`) ao pedir prontuário, exames,
    sinais vitais, linha do tempo, PDF ou conversa do paciente B. As listas não mostram B.
14. CA-AC-14: o médico sem vínculo recebe 403 no prontuário de um paciente. Com consulta
    agendada, recebe 200.
15. CA-AC-15: laboratório e farmácia veem só os dados mínimos do paciente (com alergias, no caso
    da farmácia). Nunca veem contatos nem evoluções.
16. CA-AC-16: o administrador do sistema recebe 403 em conteúdo clínico.
17. CA-AC-17: a caixa de notificações ignora `recipient_id` e setor enviados pelo cliente e usa
    os da sessão.
18. CA-AC-18: o autor das evoluções, sinais vitais e prescrições vem da sessão. Um
    `professional_id` diferente é recusado.
19. CA-AC-19: só `system:admin` atribui perfis. Atribuir a si mesmo, remover o último
    administrador ou promover uma conta de demonstração devolve 403 ou 409.
20. CA-AC-20: login, logout, falhas, bloqueios, troca de senha, criação, desativação e atribuição
    de perfil geram eventos de auditoria com o autor. Nenhum evento grava senha, token ou e-mail
    de tentativa desconhecida.
21. CA-AC-21: todos os eventos de domínio já existentes passam a ter autor em
    `audit_event_actors`.
22. CA-AC-22: em produção, `/docs`, `/redoc` e `/openapi.json` respondem 404 (ou 403 sem
    administrador). `/metrics` responde 403 sem administrador.
23. CA-AC-23: os cabeçalhos de segurança RS-15 estão presentes.
24. CA-AC-24: sem `DEMO_ACCOUNTS_PASSWORD`, nenhuma conta de demonstração é criada. Com a
    variável, as 8 contas existem, são idempotentes e fazem login.
25. CA-AC-25: o menu e as telas refletem `GET /auth/me`. Páginas proibidas mostram 403 também
    pelo servidor, não só pelo menu.
26. CA-AC-26: o seletor livre de perfil (`profile.js`) deixa de definir a identidade. O perfil
    exibido é o da sessão.
27. CA-AC-27: pytest, `npm test`, `smoke`, `flow` e `a11y` passam com login (os testes herdados
    foram adaptados). A página de login não tem violações de acessibilidade.
28. CA-AC-28: nenhuma dependência nova. A AP1 e a tag `ap1-base` ficam inalteradas.
29. CA-AC-29: `PROFISSIONAL_SAUDE` recebe 403 ao criar prescrição, pedir exame, processar ou
    liberar exame, dispensar e registrar diagnóstico. Com vínculo, recebe 200 ao ler o prontuário e
    ao registrar evolução, procedimento e sinais vitais. Sem vínculo, recebe 403. Uma conta ligada a
    um profissional de tipo incompatível é recusada.
30. CA-AC-30: a regra de publicação (seção "Restrições de publicação") está no README. O deploy
    público só acontece com os critérios da Fase 2 aprovados (CA-AC-13 a 18 e 29), ou dentro da
    exceção ali descrita.

## Testes necessários

| Nível | Arquivo (novo, salvo indicação) | Cobertura |
|---|---|---|
| Unidade | `tests/unit/test_password_hashing.py` | formato, sal, tempo constante, rejeição de texto puro e da política de senha (CA-AC-04) |
| Unidade | `tests/unit/test_access_policy.py` | escopos P, V, S, M e T, todos os perfis (CA-AC-13 a 16) |
| Unidade | `tests/unit/test_permission_catalog.py` | todas as rotas declaram permissão; perfis e permissões coerentes com a matriz (CA-AC-03) |
| Integração | `tests/integration/test_sessions.py` | criação, inatividade, expiração absoluta, revogação, hash do token (CA-AC-05, 08, 09) |
| Integração | `tests/integration/test_login_throttling.py` | bloqueio por conta e por IP, auditoria (CA-AC-07, 20) |
| API | `tests/api/test_auth_api.py` | login, logout, `me`, 401, cookie, CSRF, CORS, cabeçalhos, documentação (CA-AC-01, 02, 06, 10, 11, 22, 23) |
| API | `tests/api/test_access_matrix.py` | matriz parametrizada pelos 8 perfis e pelas rotas (CA-AC-12, 29) |
| API | `tests/api/test_patient_isolation.py` | paciente A × B, médico e profissional de saúde com e sem vínculo, setores, notificações, autoria (CA-AC-13 a 18, 29) |
| API | `tests/api/test_user_admin_api.py` | administração e elevação de privilégio (CA-AC-19) |
| Integração | `tests/integration/test_demo_accounts.py` | contas de demonstração com e sem variável (CA-AC-24) |
| Existentes | `tests/conftest.py` (alterar) | o cliente de teste passa a autenticar com um perfil de teste definido só nos fixtures |
| Frontend | `tests/frontend/auth.test.mjs`, adaptar `smoke`, `flow`, `a11y` | login, 401 e 403, menu por `me` (CA-AC-25 a 27) |

Os testes usam só banco descartável e contas criadas pelos fixtures. Nenhum teste usa `app.db`.

## Arquivos afetados (previsão)

- **Novos:**
  - domínio e aplicação: `app/domain/entities/session.py`, `app/application/services/access_policy.py`,
    `app/application/services/permission_catalog.py`, `app/application/use_cases/auth_use_case.py`,
    `app/application/use_cases/user_admin_use_case.py`;
  - infraestrutura: `app/infrastructure/security/passwords.py`, `app/infrastructure/security/sessions.py`;
  - modelos e repositórios das 4 tabelas novas;
  - router `app/presentation/api/v1/auth/` (substitui o atual);
  - páginas `static/pages/login.html`, `static/pages/usuarios.html`, `static/js/pages/login.js`,
    `static/js/pages/users.js`;
  - os testes da tabela acima.
- **Alterados:**
  - `main.py` (dependências globais, CORS, cabeçalhos, páginas, documentação, conta de
    demonstração legada);
  - **todos os routers** de `app/presentation/api/v1/` (declaração de permissão);
  - os casos de uso que leem dados de paciente (`AccessPolicy`) e a publicação de eventos (autor);
  - `static/js/core/api.js`, `layout.js`, `role-nav.js`, `components/profile.js` e as páginas que
    usam o perfil;
  - seed;
  - `README.md`, `CHANGELOG.md` e os registros da AP2.
- **Removidos ou substituídos:** `security/permission_checker.py` (bypass),
  `authenticate_user_use_case.py` (texto puro), `security/audit_interceptor.py` (não usado).

## Riscos

| Risco | Impacto | Mitigação |
|---|---|---|
| Alcance: 149 rotas, cerca de 30 casos de uso e 15 páginas | alto | fases, teste que obriga cada rota a declarar permissão, matriz como dado testado |
| Regressão nos 231 testes e nos fluxos de frontend, que supõem a API aberta | alto | autenticação no fixture do cliente; adaptar os testes primeiro, sem mudar o que verificam |
| Prazo de 30/11 | alto | ver "Prazo e fases": não cabe junto com as quatro funcionalidades |
| Escopo por vínculo mal definido bloqueia o fluxo clínico da demonstração | médio | regra simples (consulta ou autoria), seed com vínculos, acesso de emergência na Fase 3 |
| Credenciais de demonstração públicas permitem vandalismo | médio | contas sem privilégio administrativo, administrador não divulgado, recriação do banco |
| Cookie `Secure` atrás do proxy do Render | médio | `--proxy-headers` e teste no deploy |
| Tailwind Play CDN impede CSP estrita | baixo | cabeçalhos básicos agora, CSP em spec futura |
| Servidor MCP fora do controle de acesso | médio | não publicar; documentar |
| Contas existentes com senha em texto puro | baixo | ficam sem acesso até a redefinição pelo administrador |

## Restrições de publicação

- **A Fase 1 isolada não autoriza a publicação pública de prontuários.** Ela fecha o acesso
  anônimo, mas qualquer usuário autenticado ainda alcança qualquer paciente.
- A Fase 2 (autorização por paciente e por setor, CA-AC-13 a 18 e 29) precisa estar concluída e
  testada antes de qualquer exposição de dados clínicos.
- Até lá, qualquer demonstração pública só pode usar dados fictícios e precisa restringir as
  operações ainda não protegidas. Uma variável `PATIENT_SCOPE_ENFORCED`, desligada até a Fase 2,
  faz as rotas de conteúdo clínico (prontuário, evoluções, linha do tempo, sinais vitais, exames,
  prescrições, assistente de IA, PDF) devolverem 403 a todos os perfis, exceto contas de
  demonstração clínicas ligadas aos pacientes fictícios do seed. A lista final de rotas restritas é
  registrada no deploy e aprovada pela equipe.
- Dados reais continuam fora do escopo da AP2, mesmo com a Fase 2.

## Prazo e fases

Estimativa revisada em 2026-11-25, com `PROFISSIONAL_SAUDE` e a adaptação dos testes: **7,5 a
10 dias de trabalho** nas três fases. **Fase 1 e Fase 2 somam de 6 a 8 dias.**

| Fase | Conteúdo | Esforço |
|---|---|---|
| 1. Núcleo | hash, sessões, login, logout, `me`, bloqueio de tentativas, páginas protegidas, 401 em toda a API, catálogo dos 8 perfis com permissão declarada em todas as rotas, CORS, cabeçalhos, documentação restrita, contas de demonstração, auditoria de acesso, restrição provisória de publicação, testes adaptados | 3,5 a 4,5 dias |
| 2. Dados do paciente | `AccessPolicy` (P, V, S, M) nos casos de uso, listas, buscas, notificações, IA e autoria vinda da sessão, incluindo as regras do profissional de saúde | 2,5 a 3,5 dias |
| 3. Administração | tela de usuários, atribuição de perfil com proteções, redefinição de senha, acesso de emergência, transparência para o paciente | 1,5 a 2 dias |

Do dia 26 ao dia 30/11 (quinta a segunda) há de 4 a 5 dias de trabalho, contando o fim de semana e
a manhã de segunda. A Fase 1 cabe com folga pequena. A Fase 2 só cabe se a Fase 1 terminar no limite inferior
e se não houver outras frentes. Sinais vitais e linha do tempo ficam para depois da Fase 2, salvo
sobra real de prazo.

Dependência: a parte de frontend da Fase 1 altera `static/js/core/layout.js` (botão de sair, nome
e perfil na barra), arquivo do redesign que ainda não tem commit. Os commits C2 e C3 do redesign
precisam ser feitos antes, ou essa parte do frontend precisa esperar, para não misturar as
entregas.

## Etapas

1. Commit desta spec e do ADR-031, com autorização. A prioridade e o perfil `PROFISSIONAL_SAUDE`
   foram decididos em 2026-11-25.
2. Fase 1, em commits separados: senhas e sessões; dependências e catálogo; páginas e frontend;
   contas de demonstração; adaptação dos testes.
3. Fase 2.
4. Fase 3.
5. Revisão de segurança (`/security-review`), testes completos, deploy de validação e registros.
