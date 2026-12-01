# Agendamento de consulta pelo próprio paciente (2026-12-01)

Spec da AP2. Altera, só no ponto "agendamento", a lista do que fica fechado ao perfil Paciente em
`SPEC/2026-11-27-escopo-do-proprio-paciente.md`. Decisão registrada no ADR-033
(`docs/ADR-033-agendamento-pelo-paciente.md`). Referência funcional: o portal da AP1 (`index.html`,
`static/js/pages/portal.js`, rotas de profissionais e de consultas), adaptado à autenticação da AP2.

## O quê e por quê

Na AP1 o portal permitia escolher o médico, ver os horários livres e reservar. Na AP2, com a
separação dos perfis e o escopo do próprio paciente, o papel PACIENTE ficou só com leituras: a
reserva usa `POST /api/v1/appointments`, que recebe `patient_id` no corpo e por isso continua
fechada ao paciente (403). O paciente perdeu a capacidade de agendar.

A funcionalidade volta por uma **rota própria de autoatendimento**, em que o paciente nunca informa
de quem é a consulta: ele vem sempre da sessão.

## Modelo de dados (resumo)

Sem tabelas ou colunas novas. Usa `professionals`, `professional_working_hours` e `appointments`.
Nova permissão no catálogo: `appointment:self_book` ("Agendar consulta para si"), dada ao PACIENTE
(o ADMIN_SISTEMA recebe todas as permissões, mas a rota exige conta de paciente vinculada).

## Rotas

| Método e caminho | Permissão | Uso pelo paciente |
|---|---|---|
| `GET /api/v1/specialties` | sessão autenticada | já existente; catálogo de especialidades |
| `GET /api/v1/professionals?professional_type=MEDICO&status=ATIVO` | `professional:read` | já existente; para o paciente, só ativos e sem dados internos |
| `GET /api/v1/professionals/{id}/availability?date_from=&days=` | `appointment:read` | já existente; expediente menos consultas ativas e horários passados |
| `GET /api/v1/appointments?patient_id=<o próprio>` | `appointment:read` | já existente; escopo `query` do paciente |
| `POST /api/v1/me/appointments` | `appointment:self_book` | **nova**; reserva para o paciente da sessão |

Corpo de `POST /api/v1/me/appointments`: `professional_id`, `start_time`, `reason` (opcional, até 500
caracteres) e, opcionalmente, `patient_id`, aceito só se for o da sessão. Outros campos são recusados
(422): o paciente não escolhe duração nem tipo da consulta.

## Regras

- **Paciente da sessão**: só conta com papel PACIENTE e `patient_id` no perfil de acesso. Outro papel
  ou conta sem vínculo: 403. `patient_id` diferente do da sessão: 403, com `ACESSO_NEGADO` na
  auditoria (motivo `outro_paciente`, sem identificadores).
- **Só médicos ativos**: profissional de outro tipo ou não ativo é recusado (400, regra de negócio).
- **Revalidação na confirmação**: o horário precisa estar, no momento da reserva, entre os horários
  livres calculados pela mesma regra da disponibilidade (grade de trabalho, duração padrão, sem
  consultas ativas sobrepostas, no futuro). Fora disso: 409 "Este horário não está mais disponível".
  Médico sem grade de trabalho não tem horários.
- **Sem conflitos**: o paciente não pode ter outra consulta ativa sobreposta (409).
- **Reservas simultâneas**: a reserva de um mesmo profissional é serializada (trava por profissional
  no processo e `SELECT ... FOR UPDATE` na linha do profissional no PostgreSQL), com a gravação
  confirmada antes de liberar a trava. Das reservas concorrentes do mesmo horário, só uma é gravada;
  as outras recebem 409.
- A consulta é criada com status `AGENDADA` e gera o evento `CONSULTA_AGENDADA` (auditoria e caixa de
  notificações), como as demais.
- `POST /api/v1/appointments` continua fechado ao Paciente.

## Interface

- Tela `/app/agendar` ("Agendar consulta"), no menu só do perfil Paciente; botão em destaque no topo
  do painel do paciente.
- Identificação do paciente da sessão (só leitura); não há campo para escolher outro paciente.
- Especialidades vêm de `GET /specialties`; a escolhida filtra os médicos pelo nome da especialidade
  (o paciente não recebe identificadores internos). Especialidade sem médico ativo: mensagem própria.
- Passos: especialidade (filtro, quando houver), médico, data (dias com horários livres nos próximos
  14 dias), horário livre, motivo e "Confirmar agendamento".
- Horários em que o próprio paciente já tem consulta não são oferecidos.
- Confirmação com data, horário e médico; a disponibilidade e a lista "Minhas consultas" são
  recarregadas. Em 409, a mensagem do servidor é mostrada e os horários são recarregados.
- Mensagens claras para: nenhum médico disponível; médico sem horários livres; data sem horários.
- Layout responsivo (uma coluna no celular), no padrão visual das demais telas.

## Critérios de aceitação

- CA-AG-01: o paciente lista os médicos ativos; inativos não aparecem.
- CA-AG-02: médico sem grade de trabalho retorna lista vazia de horários.
- CA-AG-03: a disponibilidade de uma data respeita a grade e exclui consultas ativas.
- CA-AG-04: reserva válida responde 201, vinculada ao paciente da sessão, com o motivo informado.
- CA-AG-05: reservar de novo o mesmo horário responde 409; o horário some da disponibilidade.
- CA-AG-06: duas reservas simultâneas do mesmo horário gravam uma só consulta.
- CA-AG-07: `patient_id` de outro paciente responde 403 e não grava; a recusa é auditada.
- CA-AG-08: sem sessão, 401; perfis sem a permissão (ex.: Administrativo, Farmácia), 403; ADMIN ou
  conta de paciente sem vínculo, 403.
- CA-AG-09: horário fora da grade, desalinhado da grade ou no passado responde 409 e não grava.
- CA-AG-10: profissional que não é médico, ou médico inativo, responde 400.
- CA-AG-11: depois da reserva, a consulta aparece em `GET /appointments?patient_id=<o próprio>`.
- CA-AG-13: o paciente lista as especialidades e vê a especialidade de cada médico; depois da reserva,
  a consulta aparece nas próximas consultas do painel (`/dashboards/patient/{próprio}`); o painel e as
  consultas de outro paciente respondem 403.
- CA-AG-12: a tela mostra médicos, datas e horários, envia a reserva sem `patient_id` e recarrega a
  lista "Minhas consultas"; sem médicos, mostra a mensagem de ausência.

## Testes esperados

- `tests/api/test_patient_self_booking.py`: CA-AG-01 a CA-AG-11 e CA-AG-13.
- `tests/frontend/dashboard-patient.test.mjs`: botão "Agendar consulta" no painel do próprio paciente.
- `tests/unit/test_route_permissions.py` e `tests/unit/test_permission_catalog.py` continuam válidos.
- `tests/frontend/patient-booking.test.mjs` (jsdom): CA-AG-12.
- `tests/frontend/navigation.test.mjs`: menu do Paciente com a nova tela.

## Fora do escopo

- Cancelamento e remarcação pelo paciente.
- Escolha da duração ou do tipo de consulta pelo paciente.
- Dados de produção: nenhuma conta, médico, grade ou consulta é criada por esta mudança.
