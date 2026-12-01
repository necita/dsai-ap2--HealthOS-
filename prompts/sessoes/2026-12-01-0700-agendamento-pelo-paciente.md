# Sessão 2026-12-01 07:00 — Agendamento pelo paciente

- **Objetivo:** diagnosticar a ausência de médicos e horários no portal da AP1 (somente leitura) e
  implementar na AP2 o agendamento pelo perfil do paciente.
- **Prompt:** "HEALTHOS — RECUPERAR AGENDAMENTO NA AP1 E IMPLEMENTAR NA AP2" (partes 1 a 4).
- **Agente e modelo:** Claude Code, Claude Opus 5.5.
- **Duração:** cerca de 1 h. Tokens e custo: não disponíveis.

## AP1 (somente leitura, nada alterado)

- Produção (`/status` e API pública): 0 profissionais, 0 especialidades, 0 departamentos,
  0 consultas; `users` 1 e `schedules` 66 (agenda legada do "Médico da Demonstração", criada na
  inicialização e não usada pelo portal novo). `app.db` versionado (cópia imutável): o mesmo.
- Filtros, serviço e frontend conferidos; 38 testes de agenda e seed da AP1 aprovados (banco temporário).

## AP2

- Branch `feature/agendamento-paciente` a partir de `feature/autenticacao-controle-acesso` (`c5edfe2`).
- Spec `SPEC/2026-12-01-agendamento-pelo-paciente.md`, ADR-033 em `docs/ADR-033-agendamento-pelo-paciente.md`.
- Arquivos: permissão `appointment:self_book`, rota `POST /api/v1/me/appointments`,
  `AppointmentUseCase.book_for_patient`, `booking_guard.py`, tela `/app/agendar`, atalho no painel,
  menu do Paciente; testes `tests/api/test_patient_self_booking.py` (23) e
  `tests/frontend/patient-booking.test.mjs` (6); contagens de `test_demo_read_only.py` e menu do
  Paciente em `navigation.test.mjs` atualizados.

## Testes e verificações

- `pytest`: 1014 aprovados, 1 ignorado. `app.db` com o mesmo hash antes e depois.
- `npm test` (frontend): 57 aprovados.
- Teste de concorrência: com a trava desligada temporariamente falhou 3 de 3 (reserva dupla);
  com a trava, aprovado.
- Conferência visual local (banco descartável em `%TEMP%\healthos-ap2\`, apagado ao final, dados
  fictícios criados pela API, sem seed): fluxo completo, 409 no horário repetido, sem rolagem
  horizontal a 390 px.

## Segunda solicitação (mesma sessão)

- Pedido "Implementar agendamento de consultas no Portal do Paciente": acrescentados a identificação
  do paciente da sessão na tela, a seleção de especialidade pelo catálogo (`GET /specialties`), o botão
  em destaque no painel e testes de especialidades, das próximas consultas do painel e do bloqueio do
  painel de outro paciente.
- `pytest`: 1017 aprovados, 1 ignorado; frontend: 60 aprovados; `app.db` intacto.
- Conferência visual local repetida (banco descartável apagado ao final).

## Resultado e pendências

- Sem commit, push, merge ou deploy (aguardando autorização).
- Produção AP2 sem contas PACIENTE e sem médicos com grade conhecidos: a tela mostrará "Nenhum médico
  disponível" até haver cadastro real.
