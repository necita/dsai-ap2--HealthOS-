# Sessão 2026-11-25 — Auditorias, specs das funcionalidades da AP2 e organização dos commits

## Identificação

- Data: 2026-11-25, a partir das 8h30 (-03:00), aproximadamente. Registro parcial, a completar no
  fim da sessão.
- Agente: Claude Code (extensão do VS Code).
- Modelo: Claude Opus 5.5 (`claude-opus-5-5`).
- Responsável pelas autorizações: Necy Trindade.
- Tokens ou custo: não disponíveis no momento deste registro. Consultar o comando `/cost` do
  Claude Code na mesma sessão e complementar aqui.

## Objetivo

Preparar a entrega da AP2 até 30/11/2026:
- avaliar a publicação (Supabase e Render);
- comparar a AP1 com a AP2;
- avaliar e especificar quatro funcionalidades;
- organizar os commits pendentes.

## Prompts utilizados (resumo fiel)

1. Auditoria técnica somente leitura para publicar uma demonstração pública (Supabase/PostgreSQL,
   Render, HTTPS, dados fictícios).
2. Comparativo técnico e funcional somente leitura entre a AP1 (`ap1-base`) e a AP2.
3. Auditoria somente leitura de quatro funcionalidades: linha do tempo, controle de retornos,
   evolução dos sinais vitais e resumo do paciente em PDF.
4. Autorização das specs das quatro funcionalidades e do ADR de privacidade do PDF, só
   documentação.
5. Pedido da proposta de separação dos commits, sem mexer no índice Git.
6. Autorização parcial: C1, uso temporário da porta 8001 para testes e preparação dos registros.
   C2 e C3 aguardam a avaliação visual. A mesma autorização foi reenviada; o agente só conferiu o
   estado, sem repetir o C1.
7. Auditoria e especificação de autenticação obrigatória e RBAC, com sete perfis, sem implementar
   código.
8. Decisão de prioridade (opção c):
   - autenticação e autorização como prioridade máxima;
   - PDF e retornos adiados;
   - sinais vitais e linha do tempo só sem prejuízo da segurança;
   - perfil `PROFISSIONAL_SAUDE` com permissões próprias;
   - ADR-030 e ADR-031 em commits separados;
   - commit documental próprio para a spec de autenticação e o ADR-031;
   - registro da sessão separado;
   - regra de publicação: Fase 2 antes de expor dados clínicos.
9. "opção A": criar a branch `feature/autenticacao-controle-acesso` e executar os commits
   documentais D1 a D4.

## Atividades realizadas

### Auditoria de publicação (somente leitura)

- O código não precisa de mudança obrigatória:
  - a URL `postgres://` já é convertida para o asyncpg;
  - as dependências têm versões fixadas;
  - o `render.yaml` já existe.
- Verificação offline (script na pasta de rascunho, sem conexão com banco):
  - as 53 tabelas compilam no dialeto PostgreSQL;
  - as chaves estrangeiras têm os mesmos tipos das colunas referenciadas;
  - a cópia do banco não tem texto maior que a coluna, tipo divergente nem referência órfã.
- Bloqueios: versão a publicar (redesign sem commit), Supabase só pelo pooler em modo sessão (porta
  5432, porque o Render não usa IPv6), desligar a Data API do Supabase e usar a mesma região.

### Comparativo AP1 × AP2 (somente leitura)

- Até esta data, a AP2 não tem funcionalidade nova:
  - os 4 commits da AP2 são documentação e governança;
  - o redesign visual do portal ainda não tem commit.
- Backend, banco, rotas, testes e `static/pages/` estão iguais aos de `ap1-base`.

### Auditoria das quatro funcionalidades (somente leitura)

- Linha do tempo: já existe na AP1 (ADR-009). Faltam período, ordem e paginação na tela.
- Sinais vitais: já existem gráficos e histórico (ADR-013). Faltam período e indicador.
- Resumo em PDF: a base existe (fpdf2, ADR-023), mas não há relatório por paciente.
- Controle de retornos: existe só o tipo de consulta `RETORNO`. Exige tabela nova.

### Specs e ADR (só documentação)

| Arquivo | Classificação | Critérios |
|---|---|---|
| `SPEC/2026-11-25-evolucao-sinais-vitais.md` | aprimoramento | CA-SV-01 a 13 |
| `SPEC/2026-11-25-linha-do-tempo.md` | aprimoramento | CA-LT-01 a 10 |
| `SPEC/2026-11-25-resumo-paciente-pdf.md` | nova | CA-PDF-01 a 12 |
| `SPEC/2026-11-25-controle-de-retornos.md` | nova (escopo mínimo) | CA-RT-01 a 13 |
| `docs/DECISOES.md` | ADR-030, privacidade do PDF | — |

Correção em relação à auditoria: erro de regra de negócio devolve 400 no projeto
(`BusinessRuleViolation`), não 422. As specs seguem o código.

### Organização dos commits

- Proposta C1 a C10 aprovada: registros da Etapa 1, redesign em dois commits por grupo de
  arquivos, registros da implementação, um commit por spec, ADR-030 separado e estes registros.
  Nenhum commit precisa de separação por trechos.
- C1 executado: `b5c8052` (`docs: registrar etapas 0 e 1 do redesign visual`), com
  `diario/2026-11-17.md` e `prompts/sessoes/2026-11-17-1010-redesign-visual-etapas-0-e-1.md`. Os
  demais arquivos pendentes foram conferidos por SHA-256 antes e depois.

### Testes do redesign (porta 8001, banco descartável)

- Banco: cópia nova do `dev.db` pela API de backup (origem só leitura) em
  `%TEMP%\healthos-ap2\testes-redesign-2026-11-25.db`. O `dev.db` original ficou com o mesmo hash e
  a mesma data.
- Resultados:

| Verificação | Resultado |
|---|---|
| `pytest` | 231 aprovados |
| `npm test` | 15 de 15 aprovados |
| `npm run smoke` | todas as páginas e interações OK |
| `npm run a11y` | nenhuma violação |
| fluxos | evolução (17 OK), farmácia (11 OK), enfermagem/psicologia (22 OK). `portal.flow` com as mesmas 13 falhas da linha de base, comparadas item a item |
| Marca e barra | marca visível e barra de 65 px em 15 páginas × 13 larguras. Rolagem horizontal em 320 px em Financeiro, Busca e, agora, Painel |

- A rolagem do Painel em 320 px vem de uma tabela dentro do `main` (348 px de largura), ou seja, do
  conteúdo da página. Está fora do escopo do redesign e depende dos dados: não aparecia com o banco
  de 17/11.
- A instância 8001 foi encerrada depois dos testes. O servidor 8000 de avaliação ficou ativo.

### Auditoria de autenticação e controle de acesso (somente leitura)

- Usuários:
  - tabela `users` com cadastro aberto ao público;
  - senha em texto puro no campo `password_hash`, comparada com `!=`;
  - senha `demo-only` no código.
- Papéis e permissões: tabelas `roles`, `permissions`, `user_roles` e `role_permissions` vazias. O
  `PermissionChecker` aparece em cerca de 25 rotas, mas sempre devolve `True`.
- Login: JWT legado sem logout nem revogação. Nenhuma das 149 rotas exige autenticação.
- Frontend: perfil escolhido no `localStorage`. A caixa de notificações aceita qualquer
  `recipient_id`.
- Auditoria sem autor; `AuditInterceptor` não registrado. CORS `*` com credenciais. O servidor MCP
  contorna a API.
- Contagens lidas da cópia descartável de testes, só para leitura: 1 usuário (com senha fora de
  formato de hash), 0 papéis, 0 permissões, 506 eventos de auditoria. O `app.db` não foi usado.

### Spec e ADR de autenticação (só documentação)

- `SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md`:
  - auditoria, 9 requisitos funcionais e 17 de segurança;
  - quatro tabelas novas;
  - 8 perfis, com `PROFISSIONAL_SAUDE` sem as permissões de prescrição e de pedido de exames;
  - matriz de 26 funcionalidades × 8 perfis e catálogo de permissões;
  - contas de demonstração sem senha no repositório;
  - critérios CA-AC-01 a 30, testes e riscos;
  - restrições de publicação e fases.
- `docs/DECISOES.md`: ADR-031, que substitui o ADR-002 no controle de acesso, sem alterar o texto
  dos ADRs 002 e 027.
- Estimativa revisada: Fase 1 de 3,5 a 4,5 dias, Fase 2 de 2,5 a 3,5 dias, Fase 3 de 1,5 a 2 dias.
  A Fase 2 só cabe até 30/11 no melhor cenário.
- Commits documentais (opção A). O commit da spec de autenticação não pode ficar na
  `feature/redesign-visual`, porque o CA-RV-09 só admite ali a spec do redesign. Por isso foi
  criada a branch `feature/autenticacao-controle-acesso` a partir de `b5c8052`:

| Commit | Mensagem | Conteúdo |
|---|---|---|
| `bc3083e` (D1) | `spec: resumo do paciente em PDF` | spec do PDF, sem alteração (funcionalidade adiada) |
| `c435d60` (D2) | `docs: ADR-030 privacidade do resumo em PDF` | só o bloco do ADR-030, staged por `git hash-object` e `git update-index` a partir de uma cópia preparada fora do repositório |
| `257cbdf` (D3) | `spec: autenticação obrigatória e controle de acesso por perfil` | spec de autenticação e só o bloco do ADR-031 |
| D4 | `docs: registrar sessão de 25/11 (auditorias, specs e prioridades)` | este registro e o diário de 25/11 |

- No D2, o primeiro staging foi recusado pelo `git diff --cached --check`: havia uma linha em branco
  no fim, resto do recorte num arquivo com CRLF. O arquivo preparado foi corrigido e o staging,
  refeito antes do commit.
- Os arquivos do redesign e as specs dos sinais vitais, da linha do tempo e dos retornos continuam
  sem commit e com o mesmo SHA-256. Eles acompanham a troca de branch sem alteração.

## Arquivos criados ou alterados

- Criados: as cinco specs de 25/11 (quatro funcionalidades e autenticação), este registro,
  `diario/2026-11-25.md`, `prompts/sessoes/2026-11-17-1650-redesign-visual-etapas-2-a-6.md` e
  `diario/2026-11-18.md`.
- Alterado: `docs/DECISOES.md` (ADR-030 e ADR-031, ainda sem commit).
- Commits: `b5c8052` (C1, `feature/redesign-visual`); `bc3083e`, `c435d60`, `257cbdf` e o D4
  (`feature/autenticacao-controle-acesso`).

## Pendências

- Avaliação visual do redesign e autorização do C2 e do C3. Elas são pré-requisito para o frontend
  da Fase 1, que altera `layout.js`.
- Confirmação da licença da imagem do banner.
- Merge dos commits C2 a C4 do redesign na `feature/autenticacao-controle-acesso` antes do frontend
  da Fase 1.
- Implementação da Fase 1 e depois da Fase 2 da autenticação, cada uma com autorização.
- C4 e as demais specs. Sinais vitais e linha do tempo depois da segurança.
- Push, PR e publicação, quando autorizados. Nenhum prontuário público antes da Fase 2.
- Tokens ou custo da sessão.
