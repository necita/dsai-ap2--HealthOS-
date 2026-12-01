# ADR-033 — Agendamento de consulta pelo próprio paciente

> Registrado em arquivo próprio porque `docs/DECISOES.md` tem alterações locais protegidas ainda sem
> commit. Mover para `docs/DECISOES.md` quando elas forem integradas (mesmo caso do ADR-032).

- **Data:** 2026-12-01
- **Spec:** `SPEC/2026-12-01-agendamento-pelo-paciente.md`

## Contexto

A spec do escopo do próprio paciente (2026-11-27) deixou o papel PACIENTE só com leituras; o
agendamento ficou fechado. A rota de reserva da equipe (`POST /api/v1/appointments`) recebe o
`patient_id` no corpo, e abri-la ao paciente exigiria conferir o corpo em toda escrita. Na AP1 o
paciente agendava pelo portal. A conferência de horário livre seguida da gravação não era atômica:
duas reservas simultâneas do mesmo horário podiam ser gravadas.

## Decisão

- Rota própria `POST /api/v1/me/appointments`, permissão nova `appointment:self_book` (só PACIENTE;
  o ADMIN a recebe por ter todas, mas a rota exige conta PACIENTE vinculada). O paciente vem da
  sessão; `patient_id` no corpo só é aceito se for o da sessão (senão 403 auditado). Campos extras,
  como duração e tipo, são recusados.
- Só médicos ativos. O horário é revalidado no momento da reserva contra os horários livres
  calculados pela regra da disponibilidade (grade, duração padrão, consultas ativas, futuro).
- Reservas do mesmo profissional são serializadas: trava por profissional no processo (sem bloquear
  o loop) e `SELECT ... FOR UPDATE` no PostgreSQL, com commit dentro da trava.
- Tela `/app/agendar`, só no menu do Paciente, com atalho no painel do paciente.
- `POST /api/v1/appointments` continua fechado ao Paciente.

## Consequências

- O paciente volta a agendar sem poder agir em nome de outro paciente.
- 90 rotas de escrita no catálogo (era 89); o modo somente leitura da demonstração também bloqueia
  a nova rota.
- Com mais de uma instância em SQLite a trava não valeria entre processos; em produção o banco é
  PostgreSQL, coberto pelo `FOR UPDATE`.
- A funcionalidade só é usável em produção quando houver médicos ativos com grade e contas PACIENTE
  vinculadas; nenhum dado é criado por esta mudança.
