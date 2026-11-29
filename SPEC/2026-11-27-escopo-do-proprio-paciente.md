# Escopo do próprio paciente (2026-11-27)

Spec da AP2. Adendo a `SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md` (ADR-031): parte da
Fase 2 restrita ao perfil Paciente (CA-AC-13 para o paciente). Aprovada pela equipe em 27/11/2026.

## O quê e por quê

Na Fase 1, o papel PACIENTE recebia 403 em todo dado de paciente, inclusive os próprios ("Disponível
para pacientes só depois da ativação do escopo por paciente (Fase 2)"). O paciente passa a **ler só os
próprios dados**. O restante da Fase 2 (vínculo do médico, dados mínimos para laboratório e farmácia,
autoria; CA-AC-14 a 18 e 29) continua pendente, e `PATIENT_SCOPE_ENFORCED` continua desligada (ligada,
a aplicação não inicia).

## Regras

- O paciente vem **só da sessão**: `patient_id` do perfil de acesso, gravado no banco. Identificador
  enviado pelo cliente só é aceito se for igual a ele.
- Lista fechada `PATIENT_SELF_ROUTES` (`app/presentation/api/route_permissions.py`), só leituras:
  - `path`: o `{patient_id}` da URL precisa ser o da sessão;
  - `query`: `?patient_id=` obrigatório, uma única vez, igual ao da sessão;
  - `resource`: consulta, exame, prescrição ou fatura pedida pelo identificador tem o dono conferido
    no banco antes da resposta. Recurso de outro paciente ou inexistente: 403 (não revela existência).
- Liberado: dados cadastrais; resumo do prontuário, alergias, condições, diagnósticos, procedimentos,
  sinais vitais, Health Score, medicações e histórico de analitos (só resultados liberados); painel
  do paciente; consultas; exames; prescrições e dispensações; resumo financeiro e faturas.
- Fechado: evoluções, histórico clínico interno, linha do tempo (contém evoluções), alertas, IA,
  conversas, auditoria, buscas, atendimentos não faturados, agendamento e **toda escrita**.
- Exames não liberados: sem `results`, sinalizações, laudo (`result_notes`) e dados de validação; sem
  transições permitidas.
- Mesma política para toda conta PACIENTE (de demonstração ou aprovada pelo cadastro público).
- `DEMO_READ_ONLY` continua ligada; os outros sete perfis não mudam.

## Painel do paciente

- O painel do próprio paciente não chama `/admin/alerts/patient/{id}/active` (alertas criados pela
  equipe, permissão `alert:read`, que o Paciente não tem) e não mostra o atalho "Abrir prontuário
  completo", que leva a evoluções e à linha do tempo. Mostra os alertas por regra que já vêm no
  próprio painel. Os demais perfis continuam vendo os dois.
- "Próximas consultas" mostra o total de consultas futuras ativas (`upcoming_appointments_total`),
  e não o tamanho da lista, que traz só as 5 mais próximas. Canceladas e passadas não contam.

## Auditoria

- `ACESSO_NEGADO` em toda recusa do escopo (evento de sistema): rota (modelo, sem identificadores) e
  motivo (`outro_paciente`, `sem_patient_id`, `recurso_de_outro_paciente`, `sem_vinculo`,
  `rota_nao_disponivel`). Gravado mesmo com a resposta de erro.
- `PRONTUARIO_CONSULTADO` nas leituras de conteúdo clínico, com o `patient_id` do próprio paciente e a
  rota. Para quem não acessa conteúdo clínico, sai generalizado, como os demais eventos ligados a
  pacientes.
- Nunca nome, CPF ou conteúdo clínico nos eventos.

## Arquivos

`app/presentation/api/patient_scope.py` (novo), `route_permissions.py` (lista fechada), `security.py`
(desvio do papel PACIENTE no `authorize`), router de exames (omissão de resultados), `events.py` e
`audit_redaction.py` (eventos).

## Testes

`tests/api/test_patient_isolation.py`: A lê os próprios dados em todas as rotas da lista; B é recusado
pela URL, pela query string (ausente, repetida, inválida) e pelo identificador do recurso; paciente
sem vínculo; exames não liberados; rotas fora da lista; escritas; auditoria sem dados pessoais; conta
operacional. `tests/api/test_access_matrix.py` ajustado para a regra nova. A matriz dos outros sete
perfis (todas as rotas da API) foi comparada antes e depois da mudança: 1.085 pares, nenhuma diferença.
