# Sessão 2026-11-17 — Redesign visual: spec (Etapa 0) e linha de base (Etapa 1)

## Identificação

- Data: 2026-11-17, das 10h10 às 16h50 (-03:00), aproximadamente. Continua a sessão do teste
  local (`2026-11-17-0746-teste-local.md`), que termina às 10h10.
- Agente: Claude Code (extensão do VS Code).
- Modelo: Claude Opus 5.5 (`claude-opus-5-5`).
- Responsável pelas autorizações: Necy Trindade.
- Tokens ou custo: não disponíveis no momento deste registro. Consultar o comando `/cost` do
  Claude Code na mesma sessão e complementar aqui.

## Objetivo

Preparar o redesign visual do HealthOS: escrever e aprovar a spec e o ADR-029 (Etapa 0) e medir a
linha de base funcional e visual antes de qualquer alteração de interface (Etapa 1).

## Prompts utilizados (resumo fiel)

1. Abrir o HealthOS no Edge visível para exploração pela equipe, sem gravar dados pelo agente e
   sem encerrar o servidor (porta 8000, banco `dev.db`).
2. Inspeção técnica do frontend para o redesign, somente leitura (enviada duas vezes).
3. Etapa 0: criar a branch `feature/redesign-visual`, a spec e o ADR-029, com as decisões
   aprovadas (nome HealthOS, símbolo SVG próprio, banner com imagem hospitalar, paleta azul e
   teal, classes próprias, preservação de IDs e `data-*`, WCAG AA, sem mudar APIs e rotas).
   Antes, commitar os registros do teste local na `chore/organizacao-ap2` (opção A).
4. Cinco rodadas de revisão da spec: linha de base com `npm run smoke`; critério de
   acessibilidade com linha de base; caminhos permitidos e comparação Git do CA-RV-09; capturas
   ampliadas; CSS só em `app.css`; altura de 73 px fixa; arquivos de `static/img/` nomeados;
   `git status --short --untracked-files=all` na conferência. Alguns pedidos foram reenviados sem
   mudança; o agente apenas conferiu o estado.
5. Autorização do commit da spec e do ADR-029.
6. Etapa 1: linha de base funcional (`pytest`, `npm test`, `npm run smoke`, `npm run flow`,
   `npm run a11y`) com `npm ci` e segunda instância isolada na porta 8001. A mensagem chegou
   cortada; o agente executou a parte legível e parou antes das capturas.
7. Conclusão da Etapa 1: registros (este arquivo e o diário) e capturas visuais na porta 8001,
   sem investigar a falha do `portal.flow`.

## Atividades realizadas

### Commits

| Commit | Branch | Conteúdo |
|---|---|---|
| `03d9cf6` | `chore/organizacao-ap2` | `docs: registrar teste local do HealthOS` (diário e sessão do teste local) |
| `00e0283` | `feature/redesign-visual` | `spec: redesign visual do HealthOS` (spec e ADR-029) |

- A primeira tentativa do commit `03d9cf6` falhou por erro de sintaxe do PowerShell ao passar a
  mensagem; a branch nova chegou a ser criada vazia no mesmo comando. O agente voltou à
  `chore/organizacao-ap2`, removeu a branch vazia (mesmo commit `1344a0d`, nada perdido), fez o
  commit e recriou a `feature/redesign-visual`.
- `00e0283` é o "commit da spec", referência das comparações do CA-RV-09.

### Etapa 0 — spec e ADR-029

- `SPEC/2026-11-17-redesign-visual.md`: contexto, objetivos, escopo, paleta `--hos-*`, logotipo,
  banner, organização do portal, preservação de IDs e JavaScript, responsividade,
  acessibilidade, critérios CA-RV-01 a CA-RV-14, estratégia de testes e etapas 0 a 7.
- `docs/DECISOES.md`: ADR-029 acrescentado ao final, sem alterar os ADRs 001 a 028.

### Etapa 1 — ambiente e isolamento

| Item | Valor |
|---|---|
| Node / npm | v24.21.0 / 11.19.0 |
| Python | 3.13.14 (`venv`) |
| Navegador das revisões | Microsoft Edge, modo headless, perfil temporário do puppeteer |
| Servidor de exploração | porta 8000, PIDs 90424 (lançador) e 92992, banco `%TEMP%\healthos-ap2\dev.db` |
| Servidor da linha de base | porta 8001, PIDs 93420 (lançador) e 39632, banco `%TEMP%\healthos-ap2\baseline-redesign-2026-11-17.db` |
| Variáveis da porta 8001 (só no processo) | `DATABASE_URL` da cópia, `SEED_DEMO_DATA=False`, `ALERT_EVALUATION_INTERVAL_MINUTES=0`, `AI_PROVIDER=demo`, `SECRET_KEY` fictícia, `PYTHONDONTWRITEBYTECODE=1` |
| URL dos testes | `HEALTHOS_URL=http://127.0.0.1:8001`, conferida dentro do Node antes de cada execução (o padrão dos scripts é a porta 8000) |

- Banco da porta 8000 confirmado como `dev.db`: contagens lidas no arquivo (somente leitura)
  iguais às do `/status`, e horário de modificação igual ao da última escrita no log.
- Durante a exploração no navegador (10h08 e 10h40) foram criados 2 pacientes e 2 agendamentos
  no `dev.db` (5.148 → 5.162 registros). Não foram feitos pelos testes.
- Cópia criada pela API de backup do SQLite, com a origem aberta somente para leitura:
  `integrity_check` ok, 53 tabelas, 5.162 registros.
- `npm ci` em `tests/frontend`: 142 pacotes, saída 0; `package.json` e `package-lock.json` com o
  mesmo SHA-256 antes e depois. Aviso de pacote obsoleto (`whatwg-encoding@3.1.1`), sem efeito.

### Etapa 1 — linha de base funcional

| Comando | Diretório | Saída | Resultado |
|---|---|---|---|
| `pytest -q -p no:cacheprovider` | raiz | 0 | 231 aprovados, 0 reprovados, 0 ignorados (40,9 s); banco temporário próprio |
| `npm test` | `tests/frontend` | 0 | 15 aprovados, 0 reprovados, 0 ignorados |
| `npm run smoke` | `tests/frontend` | 0 | 38 verificações OK, "todas as páginas e interações OK" |
| `npm run flow` | `tests/frontend` | 1 | evolução OK; farmácia OK; portal com 13 falhas e 13 OK; enfermagem e psicologia não executado pelo encadeamento `&&` |
| `node portal.flow.mjs` (repetição) | `tests/frontend` | 1 | mesmas 13 falhas e 13 OK |
| `node care.flow.mjs` (isolado) | `tests/frontend` | 0 | 20 OK, 0 falhas |
| `npm run a11y` | `tests/frontend` | 0 | nenhuma violação: 15 páginas × 6 larguras (90) e 40 verificações de estados e teclado |

Linha de base de acessibilidade (CA-RV-12): nenhuma violação herdada registrada pelo axe.

### Falha preexistente do `portal.flow`

- 13 falhas determinísticas, repetidas de forma idêntica.
- Uma falha de origem: no DOM simulado, o seletor de paciente não apresenta a opção após digitar
  o nome ("portal › paciente escolhido pelo nome"). As outras 12 falhas dependem dela (formulários
  sem paciente: "Escolha o paciente pelo nome ou CPF").
- A API responde corretamente: `GET /api/v1/patients?q=Ana Ribeiro Costa` retorna o paciente.
- O seletor funciona no navegador real: o `npm run a11y` registrou "Enter escolhe o paciente sem
  fechar o modal: Ana Ribeiro Costa".
- O código herdado permanece inalterado (`index.html`, `portal.js` e `patient-picker.js` iguais ao
  `ap1-base`).
- Causa ainda não confirmada. Não foi investigada nem corrigida nesta etapa, por decisão da
  equipe. É pendência preexistente e não é atribuída ao redesign.

### Etapa 1 — linha de base visual

- Script de captura fora do repositório (pasta de rascunho do Claude Code), com puppeteer-core já
  instalado em `tests/frontend`. Recusa qualquer endereço diferente da porta 8001 e bloqueia
  requisições para a porta 8000. Navegador sem perfil salvo: a interface usa o perfil de
  demonstração padrão (Administração).
- Pasta: `%TEMP%\healthos-ap2\linha-de-base-visual-2026-11-17\` (57 imagens PNG, 4,4 MB):
  - `01-portal/`: portal em página inteira nas seis larguras;
  - `02-pagina-interna-painel/`: Painel em página inteira nas seis larguras;
  - `03-navegacao/`: 15 páginas em 1440 px e em 390 px com o menu móvel fechado e aberto;
  - `relatorio-navegacao.json` e `arquivos.txt`.
- Verificação da navegação compartilhada (30 combinações, todas OK): barra presente com
  "HealthOS" e sem `img`; aviso de demonstração visível e abaixo da barra; sem rolagem
  horizontal; sem erros na tela ou no console; em 1440 px, Painel, Para você, Atendimento e
  Gestão visíveis e sem botão de menu; em 390 px, botão de menu visível, menu abre
  (`aria-expanded="true"`, 19 links) e fecha (`aria-expanded="false"`, painel oculto).
- Nenhuma escrita pela interface durante as capturas e nenhuma linha nova no log da porta 8000.

### Constatações para o redesign

- A barra mede 69 px em tempo de execução. O `h-[73px]` das páginas só reserva o espaço antes do
  JavaScript: `renderNav` substitui as classes da barra.
- O texto "HealthOS" da barra fica oculto abaixo de 640 px e entre 1024 e 1279 px (classes
  `hidden sm:inline lg:hidden xl:inline`); nessas larguras só o ícone aparece. Ponto a avaliar
  frente ao CA-RV-01.

### Evidências de isolamento

| Verificação | Resultado |
|---|---|
| `dev.db` (porta 8000) depois dos testes e das capturas | 5.162 registros, modificado às 10h41min19s, inalterado |
| Cópia da linha de base (porta 8001) | 5.162 → 5.196 registros, com as gravações dos testes |
| Log da porta 8000 durante cada teste e as capturas | 0 linhas novas |
| `app.db` | intacto (`git diff --quiet -- app.db`, saída 0) |
| Repositório | nenhum arquivo de código, teste ou dependência alterado |

## Comandos relevantes

```bash
git switch chore/organizacao-ap2; git commit -F <mensagem>; git switch -c feature/redesign-visual
git diff --check; git diff --cached --check; git status --short --untracked-files=all
cd tests/frontend && npm ci
HEALTHOS_URL=http://127.0.0.1:8001 npm run smoke | npm run flow | npm run a11y
python -B -m pytest -q -p no:cacheprovider
HEALTHOS_URL=http://127.0.0.1:8001 node capture_baseline.mjs <pasta da linha de base visual>
```

```powershell
$env:DATABASE_URL = "sqlite:///" + ("$env:TEMP\healthos-ap2\baseline-redesign-2026-11-17.db" -replace '\\','/')
$env:SECRET_KEY = "<valor fictício autorizado>"
Start-Process venv\Scripts\python.exe -ArgumentList '-B','-m','uvicorn','main:app','--host','127.0.0.1','--port','8001'
```

## Arquivos criados ou alterados

| Arquivo | Situação |
|---|---|
| `SPEC/2026-11-17-redesign-visual.md` | Novo (commit `00e0283`) |
| `docs/DECISOES.md` | ADR-029 acrescentado (commit `00e0283`) |
| `prompts/sessoes/2026-11-17-1010-redesign-visual-etapas-0-e-1.md` | Novo (este arquivo), sem commit |
| `diario/2026-11-17.md` | Seção da tarde acrescentada, sem commit |

## Localização dos artefatos (fora do repositório)

- Banco da linha de base: `C:\Users\necy.trindade\AppData\Local\Temp\healthos-ap2\baseline-redesign-2026-11-17.db`.
- Capturas: `C:\Users\necy.trindade\AppData\Local\Temp\healthos-ap2\linha-de-base-visual-2026-11-17\`.
- Logs dos testes, log da porta 8001 e scripts de apoio: pasta de rascunho do Claude Code da sessão.
- `tests/frontend/node_modules/` (ignorado pelo Git).

## Resultado

Spec e ADR-029 aprovados e commitados. Linha de base funcional medida: tudo verde, exceto a falha
preexistente do `portal.flow`. Acessibilidade sem violações herdadas. Linha de base visual
capturada e navegação compartilhada verificada nas 15 páginas. Servidores das portas 8000 e
8001 ativos.

## Pendências

- Avaliação visual do portal pela equipe antes da Etapa 2.
- Decidir o tratamento da falha preexistente do `portal.flow` (registrar causa e decisão antes
  da integração, CA-RV-13).
- Avaliar o texto "HealthOS" oculto em algumas larguras frente ao CA-RV-01.
- Commit deste registro e da atualização do diário, quando autorizado.
- Push das branches e pull request.
- Complementar tokens ou custo desta sessão.
