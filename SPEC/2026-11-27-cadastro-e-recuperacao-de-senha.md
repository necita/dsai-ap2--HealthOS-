# Cadastro público e recuperação de senha (2026-11-27)

Spec da AP2. Complementa `SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md` (ADR-031).
Plano aprovado pela equipe em 27/11/2026, com três decisões: aprovação demonstrada no ambiente
local e nos testes (no Render público as solicitações ficam pendentes); limites e validade de
30 minutos propostos; e-mail pelo Email Sandbox do Mailtrap, pela API HTTPS.

## O quê e por quê

A tela de login ganha **Criar conta** e **Esqueci minha senha**. O HealthOS AP2 é uma demonstração
acadêmica: todo dado é fictício, nenhuma mensagem chega a endereços reais e nenhuma proteção
existente é afrouxada (`DEMO_READ_ONLY` continua ligada).

## Escopo

1. Cadastro público de **Paciente** ou **Médico**, como solicitação pendente.
2. Aprovação e recusa pelo administrador do sistema (só API nesta etapa).
3. Recuperação de senha por link enviado por e-mail, com token seguro, temporário e de uso único.
4. Backend de e-mail: desligado, em memória (testes) ou Email Sandbox do Mailtrap.

## Fora do escopo

- Tela de aprovação (depende da navegação do redesign, ainda não aprovado).
- Envio de e-mail real; captcha; limite por IP (sem IP de cliente comprovado no Render).
- Alteração da entidade `User` (a validação de CPF dela não confere os dígitos verificadores; o
  cadastro público usa a validação completa de `fake_data.is_valid_cpf`).

## Modelo de dados

Só tabelas novas (ADR-003), criadas pelo `create_all` na inicialização:

| Tabela | Colunas | Uso |
|---|---|---|
| `account_requests` | `id`, `user_id` (único), `requested_role`, `status`, `created_at`, `decided_at`, `decided_by`, `decision_note` | Solicitação PENDENTE, APROVADA ou RECUSADA |
| `password_reset_tokens` | `id`, `user_id`, `token_hash` (único), `created_at`, `expires_at`, `used_at`, `invalidated_at` | Só o SHA-256 do token |
| `auth_request_events` | `id`, `kind`, `key_hash`, `occurred_at` | Contadores dos limites (HMAC do e-mail; vazio no contador global) |

## Rotas

| Rota | Acesso | Resposta |
|---|---|---|
| `GET /api/v1/auth/features` | pública | `{signup_enabled, password_reset_enabled}` |
| `POST /api/v1/auth/register` | pública, CSRF | 202 genérico; 400 validação; 403 desligado; 429 limite |
| `POST /api/v1/auth/password-reset/request` | pública, CSRF | 202 genérico; 403 sem e-mail configurado |
| `POST /api/v1/auth/password-reset/confirm` | pública, CSRF | 204; 400 link inválido/expirado/usado ou senha fora da política; 429 |
| `GET /api/v1/admin/account-requests/` | `user:read` | Solicitações (padrão: pendentes) |
| `POST /api/v1/admin/account-requests/{id}/approve` | `role:assign` | Corpo: `patient_id` ou `professional_id` |
| `POST /api/v1/admin/account-requests/{id}/reject` | `role:assign` | Corpo: `note` opcional |

Os corpos recusam campos extras (`role`, `permissions`, `is_demo`... dão 422).

## Regras

**Cadastro.** Ligado só com `PUBLIC_SIGNUP_ENABLED=true`; em produção, só com `DEMO_READ_ONLY=true`.
Exige a confirmação de dados fictícios, e-mail de domínio reservado (`example.com`, `example.org`,
`example.net`, `*.example`, `*.test`), CPF com dígitos verificadores, telefone com DDD (10 ou 11
dígitos), senhas iguais e a política de senha existente. A senha vai para `hash_password` (scrypt).
E-mail ou CPF já cadastrado: mesma resposta, nada criado (o hash é calculado também nesse caso).
Campo-armadilha preenchido: descartado em silêncio. A conta nasce com `is_active=False`, sem papel
e sem perfil de acesso. Login de conta pendente com a senha certa: 403 "Cadastro aguardando
aprovação"; com a senha errada, a resposta genérica.

**Aprovação.** `AccountService.assign_role` (vínculo e proteção contra ADMIN_SISTEMA) e ativação da
conta. Paciente: `patient_id` de ficha existente. Médico: `professional_id` de profissional ATIVO,
tipo MEDICO, com especialidade, departamento e registro `CRM-<UF> <número>`. Recusa: RECUSADA, a
conta continua inativa. Com `DEMO_READ_ONLY`, a conta demo de administrador não decide (403).

**Recuperação.** Resposta sempre igual. Só recebem e-mail contas ativas, com perfil, não de
demonstração e não pendentes. Token `secrets.token_urlsafe(32)`, SHA-256 no banco, 30 minutos, uso
único, invalidação dos anteriores. Link `https://<origem>/redefinir-senha#token=…` (em produção, a
origem de `ALLOWED_ORIGINS`, nunca o `Host` do cliente). O e-mail sai em tarefa depois da resposta
(o tempo não revela a conta); falha no envio invalida o token e registra só o motivo. Redefinir
revoga todas as sessões (`SENHA_REDEFINIDA`).

**Limites (janela de 1 hora).** Cadastro: 5 por e-mail, 30 no total. Pedido de recuperação: 3 por
e-mail, 50 no total (acima disso a resposta não muda e nada é enviado). Link inválido: 20 no total,
depois 429.

**E-mail.** `MAIL_PROVIDER`: `disabled` (padrão), `memory` (recusado em produção) ou
`mailtrap_sandbox` (`POST https://sandbox.api.mailtrap.io/api/send/{MAILTRAP_INBOX_ID}`, `Authorization:
Bearer`, porta 443; host fixo no código). Destinatário fora dos domínios de teste é recusado antes
de qualquer envio.

## Auditoria

`CADASTRO_SOLICITADO` (resultado: pendente, duplicado ou descartado), `CADASTRO_APROVADO`,
`CADASTRO_RECUSADO`, `RECUPERACAO_SOLICITADA`, `SENHA_REDEFINIDA`. Eventos de sistema (conteúdo
mantido na auditoria). Nunca levam e-mail, CPF, telefone, nome, senha ou token.

## Critérios de aceitação

1. Login com "Criar conta" e "Esqueci minha senha".
2. Cadastro de Paciente e de Médico fictícios; nenhum outro perfil; nunca administrador.
3. Contas novas pendentes até a aprovação; pendentes não entram nem acessam rotas protegidas.
4. Recuperação com token seguro, temporário e de uso único; resposta genérica.
5. Nenhum e-mail para destinatário real; envio comprovado na caixa de testes do Mailtrap.
6. Contas de demonstração não recuperam senha; `DEMO_READ_ONLY` continua ligada.

## Testes

`tests/api/test_account_registration.py`, `tests/api/test_password_reset.py`,
`tests/unit/test_mail_backends.py`, `tests/integration/test_mailtrap_live.py` (desligado sem
`HOS_MAILTRAP_LIVE=1`), `tests/frontend/registration.test.mjs`, e ajustes em
`tests/api/test_login_page.py`, `tests/api/test_demo_read_only.py`, `tests/api/test_auth_api.py` e
`tests/unit/test_route_permissions.py` (listas fechadas de rotas públicas e de escrita).

## Riscos

- Fase 1: paciente aprovado continua sem acesso a dados de paciente; médico aprovado (não demo)
  não vê conteúdo clínico. É a proteção existente.
- Sem captcha nem limite por IP, o teto global pode ser atingido e travar novos pedidos por 1 hora.
- O sistema não tem como saber se um CPF informado é real; a confirmação e o aviso de
  demonstração são a salvaguarda.
