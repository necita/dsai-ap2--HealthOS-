# Banco de dados

Configuração da conexão, criação das tabelas, efeitos da inicialização e cuidados de operação dos
bancos do HealthOS. Nenhum dado de conexão ou credencial aparece neste documento.

## Conexão

- A URL vem da variável obrigatória `DATABASE_URL` (`config/settings.py`). Sem ela a aplicação não
  inicia.
- `app/infrastructure/persistence/database.py` adapta a URL ao driver assíncrono:
  - `sqlite://...` → `sqlite+aiosqlite://...`
  - `postgres://` ou `postgresql://` → `postgresql+asyncpg://...`
  - `sslmode=` → `ssl=` (o `asyncpg` não aceita `sslmode`)
- Bibliotecas: SQLAlchemy 2.0.32 (assíncrono), `aiosqlite` 0.22.1 e `asyncpg` 0.31.0.

| Ambiente | Banco |
|---|---|
| AP2 em produção | PostgreSQL 17 no Supabase, pelo session pooler, com SSL obrigatório |
| AP1 independente | PostgreSQL 18 do Render (`dsai-ap1-db`), pela Internal Database URL |
| Desenvolvimento local | SQLite descartável fora do repositório (ver abaixo) |
| Testes | SQLite temporário criado por `tests/conftest.py` |

## Banco local descartável

O `app.db` versionado é herança do AP1 e não deve ser usado nem alterado. Para executar localmente,
apontar `DATABASE_URL` para um arquivo em `%TEMP%\healthos-ap2\`, só na sessão atual do terminal,
conforme [`AGENTS.md`](../AGENTS.md#banco-de-dados-e-execução):

```powershell
$env:DATABASE_URL = "sqlite:///" + ("$env:TEMP\healthos-ap2\dev.db" -replace '\\','/')
```

## Criação das tabelas (sem migrações)

Não há Alembic nem scripts de migração. A cada inicialização, `Base.metadata.create_all` cria as
tabelas que faltam e não altera as existentes (ADR-003: somente tabelas novas, sem migrações
destrutivas). Mudanças em colunas de tabelas já criadas exigem operação manual planejada.

## Efeitos da inicialização

| Ação no startup | AP1 | AP2 fora de produção | AP2 em produção |
|---|---|---|---|
| `create_all` | Sim | Sim | Sim |
| Usuário `medico.demo@healthos.local` e horários livres da agenda legada (14 dias úteis) | Sim | Sim (senha inutilizável, não faz login) | **Não** |
| Catálogo de exames e laboratórios; tabela de preços | Sim | Sim | Sim |
| Catálogo de perfis e permissões | Não existe | Sim | Sim |
| Seed completo (`SEED_DEMO_DATA=True`) | Opcional | Opcional | Proibido |
| Contas de demonstração | Não existe | Uma por perfil, se houver senha configurada | Só o primeiro ADMIN, se não houver nenhum ativo |
| Avaliação periódica de alertas | Se intervalo > 0 | Se intervalo > 0 | Se intervalo > 0 |

Todas as ações são idempotentes: não duplicam registros que já existem.

## Tabelas

O AP1 tem 51 tabelas; o AP2 tem 60: as 51 herdadas e 9 criadas na AP2. Lista extraída de
`__tablename__` em `app/infrastructure/persistence/models/`.

| Módulo (arquivo de modelos) | Tabelas |
|---|---|
| Usuários (`user_model.py`) | `users` |
| Perfis e permissões (`role_models.py`) | `roles`, `permissions` |
| **Autenticação, AP2** (`auth_model.py`) | `user_access_profiles`, `auth_sessions`, `auth_trusted_devices`, `auth_login_attempts`, `auth_request_events`, `account_requests`, `password_reset_tokens`, `audit_event_actors` |
| Pacientes (`patient_model.py`) | `patients` |
| Prontuário (`medical_record_model.py`) | `patient_profiles`, `patient_emergency_contacts`, `patient_allergies`, `patient_conditions`, `patient_diagnoses`, `patient_procedures`, `clinical_evolutions` |
| Notas clínicas (`clinical_model.py`) | `clinical_notes` |
| Triagem (`triage_model.py`) | `triages` |
| Alertas do paciente (`alert_model.py`) | `patient_alerts` |
| Profissionais (`professional_model.py`) | `departments`, `specialties`, `professionals`, `professional_working_hours` |
| Agenda legada (`schedule_model.py`) | `schedules` |
| Consultas (`appointment_model.py`) | `appointments`, `appointment_status_history` |
| Sinais vitais e laboratório (`clinical_monitoring_model.py`) | `vital_signs`, `laboratories`, `exam_types`, `exam_analytes`, `exam_requests`, `exam_results`, `exam_request_status_history` |
| Medicamentos e estoque legado (`medication_model.py`) | `medications`, `inventory_items` |
| Farmácia (`pharmacy_model.py`) | `medication_categories`, `medication_details`, `stock_lots`, `inventory_movements`, `prescriptions`, `prescription_items`, `dispensations`, `dispensation_lines` |
| Faturamento (`billing_model.py`) | `invoices`, `billing_items` |
| Financeiro (`finance_model.py`) | `invoice_payments`, `invoice_cancellations`, `billing_item_sources`, `service_prices` |
| Notificações legadas (`notification_model.py`) | `notifications` |
| Eventos, caixa e alertas por regra (`engagement_model.py`) | `audit_events`, `inbox_notifications`, `system_alerts` |
| Auditoria legada (`audit_model.py`) | `audit_logs` |
| Assistente (`assistant_model.py`) | `assistant_conversations`, `assistant_messages`, `assistant_conversation_owners` (AP2) |

As regras de cada módulo e as relações entre as tabelas estão em [`MODULOS.md`](MODULOS.md).

## Backup do banco do AP2

Antes da primeira publicação do AP2 com autenticação (29/11/2026), foi feito um backup verificado do
banco de produção. Procedimento seguido, para repetir quando necessário:

1. Conexão só de leitura pelo session pooler, com SSL obrigatório e credencial num arquivo
   temporário de senha, apagado ao final, mesmo em caso de falha. A senha nunca aparece em
   comandos, registros ou na tela.
2. `pg_dump` 18 em formato custom, apenas do schema `public`, gravado fora do repositório, com
   hash SHA-256 ao lado.
3. Assinaturas de conferência, também fora do repositório: contagem e `md5` dos dados de cada
   tabela e lista dos objetos da estrutura.
4. Restauração de teste numa instância PostgreSQL local e temporária (porta exclusiva, encerrada
   ao final), com comparação de dados e estrutura.

Diferenças conhecidas ao restaurar um dump do Supabase num PostgreSQL comum:

- O parâmetro de coluna `pg_attver` do Supabase não é reconhecido pelo PostgreSQL padrão. A
  restauração de teste usou um script SQL derivado do dump, sem essas linhas.
- O PostgreSQL 18 registra `NOT NULL` como restrições em `pg_constraint`. Isso gera itens a mais
  na comparação de estrutura com um banco 17, sem diferença nos dados.

## Cuidados

- Nunca apontar um ambiente para o banco do outro (ver [`AMBIENTES.md`](AMBIENTES.md)).
- O banco Free do AP1 expira 30 dias depois da criação (ver [`DEPLOY_RENDER.md`](DEPLOY_RENDER.md#manutenção)).
- Testes automatizados e os fluxos `npm run flow` e `npm run a11y` gravam dados: usar apenas com
  banco descartável.
