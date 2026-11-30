# Histórico técnico

Evolução da AP2 sobre o código herdado, com as decisões e os problemas resolvidos na publicação. O
histórico de versões do AP1 está em [`CHANGELOG.md`](../CHANGELOG.md) (até 1.14.0); as decisões
formais, nos ADRs de [`DECISOES.md`](DECISOES.md); o registro detalhado de cada sessão de trabalho,
em `prompts/sessoes/` e `diario/`.

## Linha do tempo da AP2

| Data | Commit | O que aconteceu |
|---|---|---|
| 06/11/2026 | `14f6cab` | Organização inicial da AP2: `AGENTS.md`, tag `ap1-base` em `83623a9` (ADR-028) |
| 09/11/2026 | `1344a0d` | Orientação de banco descartável para execução local |
| 17/11/2026 | `00e0283`, `03d9cf6` | Teste local do sistema herdado e spec do redesign visual (ADR-029) |
| 25/11/2026 | `b5c8052` a `4ee3de8` | Auditorias e specs: resumo em PDF (ADR-030) e autenticação obrigatória com controle de acesso (ADR-031) |
| 26/11/2026 | `8ac37aa`, `f82713a` | Núcleo de autenticação, sessões e autorização por perfil |
| 27/11/2026 | `5d73f01` a `43d768d` | Preparação para o Render, modo somente leitura, ajustes de proxy e `SECRET_KEY`, página de login, cadastro público e recuperação de senha |
| 28/11/2026 | `b46c3bb` | Conclusão da autenticação, do controle de acesso e da interface de produção |
| 29/11/2026 | — | Backup verificado do banco de produção do AP2 antes da publicação |
| 29/11/2026 | `b46c3bb` publicado | Primeira publicação do AP2 com autenticação |
| 29/11/2026 | `c5edfe2` | Correção: `/` exige sessão válida no servidor; arquivos estáticos revalidados |
| 30/11/2026 | — | Publicação independente do código do AP1 no workspace `HealthOS AP1` |

## Problemas resolvidos

### Backup do banco do AP2 antes da publicação (29/11/2026)

- **Contexto:** a publicação da autenticação cria tabelas novas no banco de produção. Era preciso
  um backup verificado antes.
- **O que foi feito:**
  - `pg_dump` em formato custom, com hash SHA-256;
  - assinaturas de dados e de estrutura;
  - restauração de teste numa instância local temporária.
- **Problemas encontrados:**
  - o parâmetro `pg_attver` do Supabase impediu o `pg_restore` direto; a restauração usou um script
    SQL derivado do dump, sem essas linhas;
  - o PostgreSQL 18 registrou itens de `NOT NULL` a mais na comparação de estrutura, por diferença de
    catálogo entre as versões, sem diferença nos dados.
- **Resultado:** backup classificado como apto. O procedimento está em
  [`BANCO_DE_DADOS.md`](BANCO_DE_DADOS.md#backup-do-banco-do-ap2).

### Portal exibido sem login após a publicação (29/11/2026)

- **Sintoma:** depois do deploy de `b46c3bb`, abrir o endereço público mostrava o portal ("Portal do
  Paciente") em vez da tela de login.
- **Causa:** a rota `/` entregava o HTML do portal a qualquer visitante e dependia do JavaScript
  (`profile.js` → `/auth/me` → 401 → redirecionamento) para levar ao login. Além disso, os módulos
  JavaScript podiam ser reaproveitados do cache do navegador depois do deploy.
- **Correção (`c5edfe2`):**
  - `GET /` valida a sessão no servidor (`AuthService.authenticate`) e responde 303 com `Location`
    relativo `/login`, para não haver troca de protocolo atrás do proxy;
  - arquivos de `/static` passaram a usar `Cache-Control: no-cache` (com ETag e Last-Modified), e a
    API e as páginas continuam com `no-store`.
- **Testes:** sem cookie, cookie adulterado, sessão revogada, sessão expirada, sessão válida e
  revalidação dos estáticos.
- **Verificação em produção (29/11/2026, 15:20 UTC):**
  - `GET /` sem sessão → 303 para `/login`;
  - `GET /login` → 200;
  - estáticos com `no-cache` e revalidação 304.

### "Not Found" em `/login` relatado (29/11/2026)

O erro não se reproduziu em `/login`. Só caminhos diferentes respondem 404, por exemplo `/Login`,
`/auth/login`, `/api/login` e `/index.html`.

### Publicação independente do AP1 (30/11/2026)

- **Decisão:** publicar o AP1 num **workspace exclusivo** do Render (`HealthOS AP1`), com banco
  próprio.
  - Uma chave de API ou o acesso de uma automação no workspace do AP2 alcançaria também o serviço de
    produção do AP2, porque as permissões das chaves do Render valem para o workspace inteiro.
  - O banco foi criado de novo no workspace novo. O Render não documenta a transferência de bancos
    entre workspaces, e o banco criado antes no workspace do AP2 estava vazio.
- **Limitações encontradas:**
  - a criação de serviço web pelo Render MCP não aceita o plano Free nem o health check, então o
    serviço foi criado pelo formulário do Render;
  - o Render acrescentou um sufixo ao nome do banco (`healthos_ap1_hucy`).
- **Diagnóstico equivocado evitado:** o endereço `dsai-ap1-healthos.onrender.com` pertence a outro
  serviço, que não respondia. A publicação independente responde em
  `mylena1408-dsai-ap1-healthos.onrender.com`.
- **Verificação (`/status`):**
  - versão 1.14.0, Python 3.13.4, banco `postgresql` ok;
  - 1 usuário e 60 horários, os registros esperados da inicialização do AP1.

## Pendências registradas

- Entrada da AP2 no `CHANGELOG.md` (a versão exibida ainda é 1.14.0).
- Aprovação formal das specs de 27/11/2026 marcadas como pendentes.
- Integração da `feature/autenticacao-controle-acesso` na `main` por pull request.
- Implementação do resumo do paciente em PDF (spec e ADR-030 registrados).
- Atualização de `ARCHITECTURE.md` e `SPECIFICATIONS.md`, que divergem do código.
- Decisão sobre o banco Free do AP1 antes do vencimento de 30 dias.
- Banco `dsai-ap1-db` antigo, vazio, no workspace do AP2: excluir quando não for mais necessário.
