# AGENTS.md — HealthOS (AP2)

Orientações para pessoas e agentes de IA que trabalham na evolução do HealthOS durante a AP2 da
disciplina Desenvolvimento de Software Apoiado por IA.

## Contexto e autoria

- O HealthOS foi desenvolvido por outra equipe na AP1. A equipe da AP2 atua na manutenção e
  evolução do sistema; não é autora do código herdado.
- Repositório original (AP1): https://github.com/Mylena1408/dsai-ap1--HealthOS-
- Fork de trabalho (AP2): https://github.com/necita/dsai-ap2--HealthOS-
- Commit-base: `83623a9`, marcado pela tag anotada `ap1-base`. A versão 1.14.0 é o estado herdado.
- Decisões de organização da AP2: ADR-028 em [`docs/DECISOES.md`](docs/DECISOES.md).

## Herança da AP1 × evolução da AP2

| Herança da AP1 (não atribuir à AP2) | Evolução da AP2 |
|---|---|
| Código, funcionalidades e testes existentes em `ap1-base` | Specs, correções, funcionalidades e testes novos ou ampliados |
| `SPEC/` até 2026-10-19 e ADR-001 a ADR-027 | Specs datadas a partir de 2026-11 e ADRs a partir do ADR-028 |
| `prompts/sessoes/conversar-inteira.md` | Arquivos de sessão datados a partir de 2026-11 |
| Histórico de commits até `83623a9` | Issues, branches, commits e pull requests do fork |
| `CHANGELOG.md` até a versão 1.14.0 | `CHANGELOG.md` a partir da versão 1.15.0 |

Produção herdada não é contabilizada como produção da equipe da AP2.

## Princípios obrigatórios

1. Preservar o histórico original: não reescrever commits, autores, datas nem a tag `ap1-base`.
2. Não modificar o repositório original; trabalhar apenas no fork da AP2.
3. Preservar a arquitetura em camadas e as tecnologias existentes, salvo justificativa técnica e
   autorização.
4. Toda funcionalidade, correção ou refatoração tem justificativa, spec com critérios de aceitação
   verificáveis e testes correspondentes. Tarefas administrativas de organização são registradas em
   ADR, sem spec individual.
5. Não criar funcionalidades apenas para aumentar o tamanho ou os pontos de função do projeto.
6. Não executar alterações sem autorização expressa da equipe. Cada autorização vale somente para
   o escopo descrito; ao concluir, apresentar evidências e aguardar.
7. Não afirmar que algo foi testado quando não foi; não ocultar falhas de teste ou build.
8. Não versionar senhas, tokens, chaves ou outros segredos. O `.env` não entra no repositório.
9. Não modificar dependências sem necessidade justificada.

## Fontes de verdade

- Especificações: `SPEC/AAAA-MM-DD-<parte>.md`, com as seções "O quê e por quê", "Modelo de dados
  (resumo)", "Rotas", "Critérios de aceitação", "Testes esperados" e "Fora do escopo". A spec entra
  em commit anterior ao código que ela descreve.
- Decisões: `docs/DECISOES.md`, no formato Contexto / Decisão / Consequências, numeração contínua.
- Versões: `CHANGELOG.md`.
- A documentação herdada diverge do código em alguns pontos (por exemplo, autenticação, RBAC e
  auditoria em `ARCHITECTURE.md` e `SPECIFICATIONS.md`). Em caso de conflito, verificar o código e
  registrar a divergência; não assumir que o README está atualizado.

## Processo por mudança

1. Consultar ou escrever a spec e identificar os critérios de aceitação.
2. Planejar e obter autorização.
3. Implementar em branch própria (`feature/...`, `fix/...`, `docs/...` ou `chore/...`) a partir da
   `main`.
4. Executar os testes relacionados; corrigir e executar novamente.
5. Revisar `git status` e `git diff`, confirmar que não há segredos e que a mudança corresponde à
   spec.
6. Registrar a sessão, o diário e, quando houver decisão relevante, um ADR.
7. Commit com mensagem clara; integração na `main` somente por pull request.

## Banco de dados e execução

- O `DATABASE_URL` padrão aponta para `app.db`, que está versionado e é herança da AP1. Nenhuma
  execução local deve usar esse arquivo.
- Antes de iniciar a aplicação ou executar testes, configurar e validar um banco descartável fora
  do repositório, em `%TEMP%\healthos-ap2\`. Bancos dentro da pasta do projeto não são cobertos
  pelo `.gitignore` e podem ser versionados por engano.
- Formato da URL: `sqlite:///` seguido do caminho absoluto com barras normais (o mesmo usado em
  `tests/conftest.py`), por exemplo `sqlite:///C:/Users/<usuario>/AppData/Local/Temp/healthos-ap2/dev.db`.
  O SQLAlchemy não expande `%TEMP%`; o caminho deve ser montado pelo shell. No PowerShell, apenas
  na sessão atual e sem criar `.env`:

  ```powershell
  $env:DATABASE_URL = "sqlite:///" + ("$env:TEMP\healthos-ap2\dev.db" -replace '\\','/')
  ```

  Conferir o valor antes de iniciar:
  `python -c "from config.settings import settings; print(settings.DATABASE_URL)"`.
- Não acessar, modificar ou remover dados do `app.db` sem autorização expressa.
- `npm run flow` e `npm run a11y` gravam dados: usar apenas com servidor apontando para banco
  descartável.

Comandos documentados no README (executar somente quando autorizado):

```bash
py -3.13 -m venv venv && venv\Scripts\Activate.ps1   # Windows
pip install -r requirements.txt
pip install -r requirements-dev.txt
pytest
cd tests/frontend && npm install && npm test
uvicorn main:app --reload
```

## Registros da AP2

- Sessões: `prompts/sessoes/AAAA-MM-DD-HHMM-tema.md`, um arquivo por sessão, contendo:
  objetivo e prompt utilizado; agente e modelo; duração; tokens ou custo, quando disponíveis;
  arquivos alterados; testes e verificações; resultado e pendências.
- Diário: `diario/AAAA-MM-DD.md`, com o resumo do dia, decisões e pendências.
- `prompts/sessoes/conversar-inteira.md` é registro da AP1 e permanece intacto.
- Todo arquivo de sessão datado a partir de novembro de 2026 é registro da AP2.

## Git

- Identidade configurada localmente no repositório (nunca global), com o e-mail pessoal da conta
  GitHub de quem efetivamente faz o commit.
- Não usar `--force`, rebase de commits publicados ou qualquer comando que altere o histórico sem
  solicitação explícita.
- A tag `ap1-base` é referência imutável e não é usada como branch de trabalho.
