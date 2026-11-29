# Separação dos perfis e escopo assistencial (2026-11-27)

Spec da AP2. Adendo a `SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md` (ADR-031), depois da
auditoria funcional dos oito perfis. Aprovação da equipe: pendente.

## O quê e por quê

A auditoria mostrou que a segurança estava no backend, mas a interface mostrava a todos os perfis
todas as telas, abas e ações, e que alguns perfis liam mais do que a função pede (auditoria geral para
médico e profissional, lista completa de pacientes para o laboratório, painel administrativo para a
farmácia, painel e atividade de outros profissionais). Esta spec separa os perfis no backend e na
interface, sempre com o backend decidindo.

## Regras (backend)

Aplicadas por `authorize` em `app/presentation/api/care_scope.py`, depois da permissão do perfil e do
bloqueio da Fase 1. O paciente-alvo vem do caminho, da query string, do corpo ou do dono do recurso
(conferido no banco). Toda recusa grava `ACESSO_NEGADO` com a rota modelo e o motivo, sem
identificadores.

- **Vínculo assistencial**: consulta não cancelada do paciente com o profissional da sessão. É a única
  relação registrada no sistema; **não há cadastro de equipes** (pendência).
- **Médico**: lê dados de qualquer paciente; a busca de pacientes mostra os vinculados primeiro.
  Escrita clínica (evolução, diagnóstico, prescrição, procedimento, sinais vitais, alergias, condições,
  exames, alertas, notas) só com vínculo. Resumo e análise por IA e conversas do assistente contam
  como leitura.
- **Profissional de saúde e Enfermagem**: leitura e escrita só de pacientes vinculados, inclusive por
  identificador de recurso. Listas de pacientes, exames, prescrições e alertas chegam filtradas aos
  vinculados; dispensações e conversas exigem um paciente vinculado; busca global e lista legada de
  pacientes ficam fechadas (sem `search:use`). Agendamento só para paciente vinculado.
- **Agenda e painéis**: sem paciente, `/appointments` só com o próprio `professional_id`; agenda,
  painel e atividade de outro profissional só com a permissão `agenda:all` (Administrativo).
- **Laboratório**: lista fechada de rotas do fluxo de exames; alergias e histórico de analitos só de
  pacientes com exame não cancelado; sem lista de pacientes, cadastro, busca ou prontuário (sem
  `patient:read` e `search:use`).
- **Farmácia**: sem `report:read` (sem painel administrativo e relatórios gerenciais); relatório de
  estoque pela nova permissão `report:stock` (Farmácia, Administrativo e Administrador do sistema, que
  já o tinham).
- **Auditoria**: `audit:read` só no Administrador do sistema (eventos, contagens e relatório).
- **Regras de alerta** (`/alerts/rules`): exigem `alert:read`.
- **Catálogo de relatórios** (`/reports`): cada perfil recebe só os que pode gerar; nenhum: 403.
- **Diretório de profissionais para o Paciente**: só ativos, sem e-mail, telefone, horários e
  identificadores de setor e especialidade.

## Regras (interface)

- `static/js/core/role-nav.js`: lista fechada de telas por papel (`ROLE_PAGES`). O menu lateral mostra
  só essas telas; abrir outra leva à página inicial do perfil (antes de a página montar).
- Painel: só a visão do perfil, sem abas de outros perfis e sem seletor de outro paciente ou
  profissional; sem a tabela de IDs técnicos ("Copiar ID"); indicadores financeiros só com
  `finance:read`; atalhos só para telas do perfil.
- Portal: uma visão fixa pelo papel (médico, enfermagem ou psicologia), sem abas; os demais perfis não
  usam o portal.
- Consultas: sem `agenda:all`, o filtro é "Minha agenda"; Enfermagem usa a própria agenda em
  "Pacientes do dia".
- Ações com `data-requires="permissão"` somem sem a permissão (nova consulta, novo profissional,
  avaliar alertas).
- Sino de notificações só para perfis com caixa de entrada (não aparece para o Administrador).
- Assistente: perfis com escopo listam conversas de um paciente vinculado.

## Telas por perfil

| Perfil | Telas |
|---|---|
| Paciente | Painel, Notificações, Profissionais (diretório reduzido) |
| Médico | Painel, Portal, Prontuário, Consultas, Laboratório, Alertas, Assistente, Busca, Notificações, Profissionais |
| Profissional de saúde | Painel, Prontuário, Consultas, Alertas, Assistente, Notificações, Profissionais (+ Portal para Psicologia) |
| Enfermagem | Portal, Painel, Prontuário, Consultas, Laboratório, Alertas, Assistente, Notificações, Profissionais |
| Laboratório | Laboratório, Notificações |
| Farmácia | Painel, Farmácia, Alertas (estoque e medicação), Relatórios (estoque), Notificações |
| Administrativo | Painel, Consultas, Financeiro, Relatórios, Busca, Profissionais, Notificações |
| ADMIN (ADMIN_SISTEMA) | Todas as telas: Painel (todas as visões), Usuários e acessos, Prontuário, Consultas, Laboratório, Farmácia, Financeiro, Relatórios, Alertas, Assistente, Busca, Auditoria, Profissionais, Status (+ documentação da API) |

## Pendências e decisões em aberto

- Equipes assistenciais: não existem no modelo; o vínculo é só a consulta. Enfermagem de plantão
  sem consulta própria não vê pacientes da unidade.
- O médico pode criar consulta para qualquer paciente e, com ela, passa a ter vínculo (agendamento
  continua com `appointment:write`).
- Conversas do assistente não têm dono (são do sistema); o médico lista todas.
- A interface não sabe de antemão se há vínculo: o botão de registro aparece e o backend recusa com
  mensagem clara.

## Testes

`tests/api/test_profile_separation.py` (vínculo, agenda, painéis, laboratório, farmácia, relatórios,
alertas, auditoria, diretório), `tests/api/test_access_matrix.py` (ajustado),
`tests/frontend/navigation.test.mjs` (telas por perfil, menu, gates por permissão).
