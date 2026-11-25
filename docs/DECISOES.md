# Decisões arquiteturais (ADRs)

Registro curto das decisões tomadas durante a expansão didática do HealthOS.
Cada decisão traz o contexto, o que foi decidido e as consequências.

---

## ADR-001 — Expandir de forma incremental, sem reescrever

**Contexto.** O HealthOS já tinha 30 endpoints, um portal web e regras de negócio
no domínio (imutabilidade de notas, conflito de agenda, coparticipação etc.).

**Decisão.** Toda evolução acontece por extensão: novos módulos, novas tabelas e
novas rotas. Endpoints existentes mantêm caminho e formato de resposta. A suíte
`tests/api/test_existing_endpoints.py` trava esse comportamento.

**Consequências.** Antes de cada commit, a regressão precisa estar verde.

---

## ADR-002 — Sem autenticação; perfis apenas simulados

**Contexto.** O sistema é acadêmico e demonstrativo. O `PermissionChecker` já
estava em modo de bypass para a demonstração pública.

**Decisão.** Não criar senhas, JWT, OAuth nem recuperação de conta. Papéis
(paciente, médico, farmacêutico, administrador) são escolhidos na interface só
para demonstrar fluxos. O endpoint legado `POST /api/v1/auth/login` permanece
como estava, para não quebrar compatibilidade, mas não é usado pelo portal.

**Consequências.** Nenhum dado real deve ser cadastrado; todos os geradores
usam dados fictícios (CPFs sintéticos, e-mails `@example.com`).

**Adendo (2026-10-10, modernização da interface).** A decisão foi reafirmada: a
modernização não cria senha, chave, token nem login. O perfil de demonstração
(setor, profissional com seu tipo, ou paciente) faz o papel de "usuário
identificado", é escolhido livremente e pode ser trocado a qualquer momento. O
que o perfil muda na interface é sugestão, não controle de acesso: qualquer
pessoa pode abrir qualquer tela e qualquer prontuário. `PermissionChecker`,
`POST /api/v1/auth/login` e `/api/v1/admin/users` continuam como estão e sem
tela. O navegador guarda só o perfil (id, nome, tipo), nunca dados clínicos.
Ver ADR-027.

---

## ADR-003 — Somente tabelas novas (sem migrações destrutivas)

**Contexto.** As tabelas são criadas por `Base.metadata.create_all` no startup.
Esse mecanismo cria tabelas ausentes, mas **não** adiciona colunas a tabelas
existentes. O banco de produção (Render) não é controlado pelo projeto.

**Decisão.** Novos dados de entidades existentes vão para tabelas novas
relacionadas (ex.: perfil estendido do paciente em tabela 1:1), nunca para
`ALTER TABLE` em tabelas existentes. Nenhum `DROP` é executado.

**Consequências.** A aplicação continua funcionando em bancos já existentes sem
passos manuais. Se o projeto passar a usar PostgreSQL gerenciado, o Alembic
pode ser introduzido com uma revisão base equivalente ao estado atual.

---

## ADR-004 — Frontend em JavaScript modular, sem etapa de build

**Contexto.** O portal era um único `index.html` com script inline e Tailwind
via CDN. Introduzir React/Vite exigiria Node e build no deploy.

**Decisão.** Manter HTML + JavaScript puro, organizado em módulos ES:

```
static/
├── css/app.css            estilos compartilhados
├── js/core/api.js         cliente HTTP único (tratamento de erros da API)
├── js/core/dom.js         escapeHtml, formatadores, toast, estados vazios
├── js/core/layout.js      navegação e faixa de "ambiente didático"
├── js/pages/<pagina>.js   lógica de cada página
└── pages/<pagina>.html    páginas servidas em /app/<pagina>
```

Handlers inline (`onclick`) foram trocados por atributos `data-*` com delegação
de eventos. Todo dado da API que entra em `innerHTML` passa por `escapeHtml`.

**Consequências.** O deploy continua idêntico (FastAPI serve `/static`).

---

## ADR-005 — Observabilidade simples e em memória

**Decisão.** `/health` (liveness), `/status` (versão, uptime, conexão e contagens
do banco) e `/metrics` (requisições por rota, latência e erros). As métricas
usam o *padrão* da rota (`/patients/{patient_id}`) para não criar uma série por
UUID, e são zeradas a cada reinício.

**Consequências.** Sem dependências novas; suficiente para fins didáticos. Em um
sistema real, o caminho natural seria Prometheus/OpenTelemetry.

---

## ADR-006 — Consultas em tabelas próprias, sem alterar a agenda legada

**Contexto.** A tabela `schedules` guarda horários livres que o portal reserva
(`AVAILABLE → BOOKED`). Ela referencia `users.id` como médico e não comporta
especialidade, tipo de consulta, confirmação, atendimento nem histórico.

**Decisão.** O módulo de consultas usa tabelas novas (`appointments` e
`appointment_status_history`) e o cadastro novo de profissionais
(`professionals`, `professional_working_hours`, `departments`, `specialties`).
A disponibilidade é calculada a partir do expediente, sem pré-criar horários.
A agenda legada continua funcionando exatamente como antes, para o portal.

**Consequências.** Existem dois fluxos de agendamento durante a transição; a
documentação deixa claro qual é o legado. As regras de estado ficam na
entidade `Appointment` e são testadas sem banco; o relógio é injetado no caso
de uso para testar regras dependentes de horário.

---

## ADR-007 — Exceções de domínio tipadas para os módulos novos

**Decisão.** `EntityNotFoundError` (404), `BusinessRuleViolation` (400),
`ConflictError` e `InvalidTransitionError` (409), traduzidas por handlers
globais registrados em `app/presentation/api/error_handlers.py`. Os routers
novos não precisam de `try/except`. Os routers legados não foram alterados.

---

## ADR-008 — Timestamps gerados no Python nas tabelas novas

**Contexto.** Colunas com `server_default`/`onupdate=func.now()` ficam
*expiradas* após o flush; ler o valor depois exige I/O implícito, o que gera
`MissingGreenlet` em sessões assíncronas.

**Decisão.** Nas tabelas novas, `created_at`/`updated_at` usam
`default=datetime.now` / `onupdate=datetime.now` (valor conhecido pelo Python).

---

## ADR-009 — Linha do tempo agregada na leitura

**Contexto.** Os eventos clínicos vivem em tabelas de módulos diferentes (inclusive
legadas). Manter uma tabela de eventos exigiria gravar em dois lugares a cada mudança.

**Decisão.** A linha do tempo é montada na leitura: o repositório consulta só as
fontes pedidas, converte cada registro em `TimelineEvent` e o caso de uso ordena e
pagina em memória.

**Consequências.** Nenhuma escrita duplicada e nenhuma alteração em tabelas
legadas. O custo cresce com o volume de registros *de um paciente*, o que é
adequado ao escopo didático; com volumes grandes, a evolução natural seria uma
tabela de eventos alimentada pela auditoria (prevista em ciclo posterior).

---

## ADR-010 — Busca de pacientes em rota nova

**Decisão.** A busca paginada fica em `GET /api/v1/patients`, em vez de alterar
`GET /api/v1/admin/patients/` (que retorna uma lista simples, sem filtro). O
contrato legado permanece idêntico; as telas novas usam a rota nova.

---

## ADR-011 — Faixa de referência como conceito único de domínio

**Decisão.** `ReferenceRange` (limites plausíveis, normais e críticos + `classify()`) é usado
tanto por sinais vitais quanto por analitos de exames. A classificação (`ResultFlag`) é a
mesma em todo o sistema, o que permite que alertas e indicadores futuros tratem os dois
módulos de forma uniforme.

---

## ADR-012 — Catálogo de exames como dado de referência; resultados com cópia da referência

**Decisão.** O catálogo é garantido no startup (idempotente, por código), independentemente
dos dados de demonstração. Ao registrar um resultado, unidade e texto da referência são
copiados para `exam_results`, de modo que laudos antigos não mudem se o catálogo mudar.

---

## ADR-013 — Gráficos em SVG próprio, sem biblioteca

**Contexto.** O frontend não tem etapa de build (ADR-004) e os gráficos são séries temporais
simples (uma métrica por gráfico).

**Decisão.** Componente `static/js/components/line-chart.js` em SVG puro: um eixo por gráfico
(nunca eixo duplo), linha de 2px, pontos com anel, faixa de referência recessiva, rótulo
direto só no último ponto, legenda apenas com 2+ séries, tooltip com cruz de leitura também
via teclado. Paleta validada (azul `#2a78d6` / laranja `#eb6834`: CVD ΔE 24,7, contraste ≥ 3:1).
Classificações sempre com **ícone + texto**, nunca só cor. A tabela de histórico é a visão
tabular equivalente aos gráficos.

---

## ADR-014 — Lotes como detalhe do estoque legado, com reconciliação

**Contexto.** `inventory_items` guarda um total por medicamento e local, alterado pelos
endpoints legados (`/pharmacy/inventory`, `/pharmacy/dispense`), sem lote nem validade por lote.

**Decisão.** O total legado continua sendo a fonte da verdade. Lotes (`stock_lots`) detalham parte
desse total; a diferença é "estoque sem lote". Toda operação do módulo novo começa reconciliando:
se a soma dos lotes passar do total (porque houve saída legada), o excesso é baixado dos lotes por
FEFO e registrado como movimentação `AJUSTE`. Saídas novas usam FEFO e nunca lotes vencidos.

**Consequências.** Os endpoints e o formato legado não mudam; o estoque nunca fica inconsistente;
a trilha de movimentações explica cada diferença. Custo: saídas legadas só se refletem nos lotes
na próxima operação nova (documentado e coberto por teste).

---

## ADR-015 — Regras de segurança clínica didáticas na prescrição

**Decisão.** Papéis verificados pelo tipo do profissional (médico prescreve, farmacêutico
dispensa — sem autenticação, conforme ADR-002); bloqueio por alergia ativa com correspondência
textual simples e possibilidade de prosseguir mediante justificativa registrada; limite para
substâncias controladas; validade de 30 dias. As regras são deliberadamente simples e
documentadas como didáticas — não substituem um sistema real de apoio à decisão.

---

## ADR-016 — Eventos de domínio com publicador em processo

**Contexto.** Auditoria e notificações precisam reagir a operações de vários módulos.
Chamar esses serviços dentro de cada caso de uso acoplaria todos os módulos entre si.

**Decisão.** Os casos de uso publicam `DomainEvent`s em um `EventPublisher` injetado (padrão
`NullPublisher`, o que mantém os testes de unidade e o código legado intactos). Em cada requisição,
o publicador entrega os eventos, de forma síncrona, à trilha de auditoria e à política de
notificações, usando a **mesma sessão** — se a operação falhar, nada é gravado; se um manipulador
falhar, a operação é desfeita. Não há fila/broker: não há volume nem requisito que justifique.

**Consequências.** Novos interessados (ex.: indicadores) entram registrando um manipulador.
Eventos não são reprocessáveis — aceitável no escopo didático.

---

## ADR-017 — Auditoria e caixa de notificações em tabelas novas

**Contexto.** O `AuditInterceptor` legado nunca foi ativado e, se fosse, falharia: grava um
`user_id` aleatório em `audit_logs.user_id`, que tem chave estrangeira obrigatória para `users`.
A tabela legada `notifications` mistura valores de status (`READ` e `LIDA`) e não tem "arquivada".

**Decisão.** `audit_events` e `inbox_notifications` são novas; o legado não é alterado (as rotas
`/notifications/...` continuam funcionando como antes) e fica documentado como tal.

---

## ADR-018 — Alertas por regra com deduplicação e resolução automática

**Decisão.** Regras declaradas na aplicação (`alert_rules.py`) e consultas no detector de
infraestrutura. Cada condição tem `dedup_key`; reavaliações atualizam, agravam ou resolvem
automaticamente. A avaliação periódica usa uma tarefa asyncio no próprio processo — em várias
instâncias, ela deveria virar um job externo para não executar em duplicidade.

---

## ADR-019 — Health Score como função pura e painéis por composição

**Decisão.** O Health Score é uma função de domínio sem I/O, que recebe fatos agregados e devolve
componentes explicados; componentes sem dados são "não aplicáveis" (não puxam a média para baixo).
É apresentado sempre como **indicador demonstrativo de acompanhamento**. Os painéis compõem os
casos de uso existentes (consultas, laboratório, farmácia, alertas) e usam um repositório de
agregações apenas para contagens e séries; os agrupamentos por dia/mês são feitos em Python para
funcionar igual em SQLite e PostgreSQL.

**Gráficos.** Paleta de três séries validada (azul, laranja, verde-água; CVD ΔE ≥ 9,2 entre todos os
pares). O verde-água tem contraste 2,8:1, abaixo de 3:1 — por isso o gráfico diário traz rótulos
diretos e uma visão em tabela. Medidores usam a cor de status sempre acompanhada de ícone e texto.

---

## ADR-020 — Testes de frontend em DOM simulado

**Contexto.** As páginas eram verificadas apenas por análise estática.

**Decisão.** `tests/frontend` usa `jsdom` (dependência só de desenvolvimento, fora do deploy):
`npm test` testa os componentes de gráfico sem servidor; `npm run smoke` executa todas as páginas,
as abas do prontuário e as visões do painel contra a API real e falha em qualquer erro de execução.
`static/js/package.json` marca os scripts como módulos ES para o Node; o navegador o ignora.

**Limite.** O DOM simulado não calcula layout: não detecta sobreposição visual, cortes de texto ou
problemas de responsividade — isso ainda exige olhar a página em um navegador.

---

## ADR-021 — Camada de IA desacoplada, com modo demonstração

**Contexto.** O assistente precisa funcionar em sala de aula sem chave de API e sem rede, e não
pode transformar o sistema em ferramenta de diagnóstico.

**Decisão.** A aplicação depende da interface `AIService`; a fábrica escolhe a implementação por
`AI_PROVIDER`:
- `DemoAIService` (padrão): regras determinísticas sobre o contexto do paciente — mesmas entradas,
  mesma resposta, o que também torna os testes estáveis;
- `ClaudeAIService`: SDK oficial `anthropic` (dependência opcional em `requirements-ai.txt`,
  importada só quando usada), com prompt de sistema que proíbe diagnóstico e prescrição, recusa
  tratada como resposta educada e erros do SDK convertidos em `ServiceUnavailableError` (503).

**Contexto mínimo.** `PatientContextBuilder` monta o contexto a partir dos casos de uso existentes
e envia apenas primeiro nome, idade e fatos clínicos; nenhum identificador direto sai do sistema.

**Segurança da resposta.** Sinais de alerta nos sintomas ou no chat (dor no peito, desmaio, falta de
ar...) são detectados pelo caso de uso antes de chamar qualquer provedor (`app/domain/services/red_flags.py`):
a resposta é sempre a orientação de urgência (SAMU 192), marcada como urgente, e a IA nem é chamada.
O prompt do provedor `anthropic` repete a instrução como segunda camada. Toda resposta carrega o aviso educacional. A auditoria registra o uso, não o
conteúdo. O histórico do chat fica em tabelas novas, somente por acréscimo.

**Consequência.** Trocar de provedor é configuração, não código; o modo demonstração não usa um
modelo de linguagem, e a interface deixa isso visível com o selo "Modo demonstração".

---

## ADR-022 — Financeiro ampliado em tabelas novas, com "em atraso" derivado

**Contexto.** O faturamento original não registrava pagamentos, não listava faturas e tinha um
status `ATRASADO` que nada aplicava. O banco de produção não pode receber `ALTER TABLE`.

**Decisão.**
- Pagamentos, cancelamentos, origem dos itens e preços ficam em tabelas novas que apenas
  referenciam `invoices`/`billing_items`. As rotas antigas continuam iguais e usam as mesmas regras.
- "Em atraso" é calculado a partir do vencimento na leitura (inclusive no filtro SQL), em vez de
  depender de um processo que atualize o status gravado.
- Para não faturar duas vezes, cada item guarda o atendimento de origem. A restrição "no máximo uma
  fatura não cancelada por atendimento" é verificada no caso de uso, e não por índice único,
  porque o cancelamento deve devolver o atendimento para faturamento sem apagar o histórico.
- Valores em `Decimal` com duas casas; a API serializa como texto ("15.00") para não perder precisão.

**Limite.** Não há estorno nem conciliação bancária: são conceitos fora do escopo didático.

---

## ADR-023 — Relatórios por catálogo, com formatação na infraestrutura

**Decisão.** Os relatórios seguem o mesmo desenho das regras de alerta: um catálogo na aplicação
(título, colunas com tipo, filtros aceitos) e uma fonte de dados na infraestrutura com uma consulta
por relatório. O caso de uso valida período, situação e limite de linhas e devolve uma tabela neutra;
CSV e PDF são apenas formas de apresentá-la. Acrescentar um relatório = uma entrada no catálogo e
um método na fonte (um teste garante que nenhum fica sem consulta).

**PDF com fpdf2.** Biblioteca em Python puro, sem dependências do sistema operacional, o que
mantém o deploy simples. As fontes padrão do PDF cobrem Latin-1; caracteres fora dela (travessão,
"≤") são trocados por equivalentes.

**Privacidade e rastreabilidade.** Os relatórios não incluem identificadores diretos (CPF, contato)
e toda exportação é auditada (o quê, em que formato, quantas linhas), não o conteúdo.

---

## ADR-024 — Busca global com consultas simples e resultados mínimos

**Decisão.** Uma consulta `LIKE` por tipo de entidade, limitada por grupo, em vez de um índice de
busca dedicado (FTS/Elasticsearch): o volume é pequeno e o comportamento fica igual em SQLite e
PostgreSQL. O termo é escapado (`%`, `_`) e sempre enviado como parâmetro.

**Privacidade.** Os resultados mostram só o necessário para reconhecer o registro; o CPF vai
mascarado. O link leva à página que já tem as regras de exibição completas.

**Limite.** No SQLite, `ILIKE` só ignora maiúsculas/minúsculas em letras sem acento ("álvaro" não
encontra "Álvaro"); no PostgreSQL a comparação é completa. Os relatórios, que estão em memória,
são comparados sem acentos.

---

## ADR-025 — Navegação agrupada e revisão em navegador real

**Contexto.** Com 16 páginas, a barra de links soltos não cabia: em telas largas metade dos itens
ficava escondida em uma rolagem horizontal pouco perceptível, e no celular os links desapareciam.
Os testes em DOM simulado não mediam layout, então nada disso aparecia nos testes.

**Decisão.**
- Navegação em três entradas: Painel e os grupos "Atendimento" e "Gestão" (padrão *disclosure* da
  WAI-ARIA: botão com `aria-expanded`, fecha com Esc, clique fora ou foco saindo). No celular, um
  botão de menu abre um painel com a busca e todas as páginas. O logo leva ao portal; notificações
  ficam no sino.
- `npm run a11y` (em `tests/frontend`) abre cada página no Edge/Chrome instalado (puppeteer-core,
  sem baixar navegador), em 1440, 1024, 768 e 375 px, e falha com rolagem horizontal, erro no
  console ou na tela, ou violação WCAG 2.1 AA apontada pelo axe-core. Também testa por teclado os
  menus, o seletor de paciente e o modal aberto.

**Correções que a revisão trouxe.** Seletor de paciente utilizável só com teclado (setas, Enter, Esc,
`aria-activedescendant`); gráficos com papéis ARIA válidos; textos e botões de fechar com contraste
mínimo de 4,5:1; rótulos de valor dos gráficos com espaço calculado pelo conteúdo; favicon.

**Limite.** A ferramenta automática encontra cerca de metade dos problemas de acessibilidade; leitura
com leitor de tela real (NVDA) continua recomendada.

---

## ADR-026 — Ambiente reproduzível entre Windows e Linux/Render

**Contexto.** O `requirements.txt` original era uma cópia do Python global do Windows (Anaconda,
Django, `pywin32`, `pywinpty`), que quebrou o deploy; depois foi reduzido a nomes sem versão. Com
isso o Render instalava sempre as versões mais novas — diferentes das testadas — e, como serviços
criados a partir de 2026-02 usam Python 3.14 por padrão, o build passou a depender de pacotes que
nem existem para as versões testadas (`pydantic-core 2.20.1` não tem pacote para 3.14). Além disso,
os horários da aplicação são locais e sem fuso, mas o Linux do Render roda em UTC.

**Decisão.**
- Python 3.13 em `.python-version`, igual à `PYTHON_VERSION=3.13.4` já definida no painel (que tem
  prioridade). A suíte passa em 3.12 e 3.13; 3.14 não tem pacotes para as versões fixadas.
- `requirements.txt` com versões exatas, diretas e transitivas, conferidas em instalação limpa e
  com pacotes Linux (manylinux) baixados para 3.12 e 3.13 sem compilação.
- `APP_TIMEZONE` (padrão `America/Belem`) aplicado ao processo em Linux; no Windows vale o fuso
  da máquina.
- URLs `postgres://`/`postgresql://` convertidas para o driver assíncrono (asyncpg).
- `render.yaml` e `Dockerfile` documentam o mesmo comando de start
  (`uvicorn main:app --host 0.0.0.0 --port $PORT`).

**O que não precisou mudar.** Imports e nomes de arquivos já batiam em maiúsculas/minúsculas;
caminhos usam `os.path.join` a partir do próprio arquivo; não há scripts `.bat`/PowerShell, URLs de
`localhost` no frontend nem bibliotecas que dependam do Windows; leituras de arquivo de texto
indicam a codificação.

**Verificação.** Esta máquina não tem Docker nem WSL; a compatibilidade foi conferida pelos pacotes
Linux e pela execução em Windows com as mesmas versões. O deploy de 06/10/2026 no Render (Linux,
Python 3.13.4, PostgreSQL) subiu a versão 1.10.1 sem erros. A imagem Docker não foi testada.

---

## ADR-027 — Navegação orientada por perfil, sem bloqueio

**Contexto.** O menu era igual para todos e o perfil de demonstração só escolhia a caixa de
notificações. Médicos, enfermagem, farmácia e administração precisavam procurar suas telas entre
quinze páginas. O ADR-002 proíbe senha e controle de acesso.

**Decisão.**
- Um menu "Para você" sugere as telas típicas do perfil escolhido (tabela em
  `SPEC/2026-10-10-modernizacao-visao-geral.md`). Os menus "Atendimento" e "Gestão" continuam com
  todas as telas, para qualquer perfil; nenhuma URL é bloqueada.
- O perfil de profissional passa a guardar o tipo (`professional_type`), que define as sugestões.
- A barra completa aparece a partir de 1024 px; abaixo disso, o menu móvel mostra "Para você"
  primeiro.

**Consequências.** As sugestões são orientação de uso, não segurança: o próprio menu informa isso.
Um setor "Enfermagem" na caixa de notificações exigiria alterar `Sector` no back-end e ficou fora.

---

## ADR-028 — Organização da AP2 sobre o projeto herdado

**Contexto.** Na AP2, outra equipe assume a manutenção e a evolução do HealthOS, a partir do
estado final da AP1 (versão 1.14.0, commit `83623a9`). A equipe da AP2 não é autora do código
herdado, e a avaliação precisa distinguir o que veio da AP1 do que for produzido na AP2. O
repositório não tinha orientações para agentes de IA nem convenção para registrar sessões, custos
e diário; o único registro de sessão (`prompts/sessoes/conversar-inteira.md`) cobre o início da AP1.

**Decisão.**
- O trabalho acontece no fork `necita/dsai-ap2--HealthOS-`; o repositório original não é alterado.
- A tag anotada `ap1-base` marca `83623a9` como estado final da AP1 e não é movida.
- Herança da AP1: código, testes, specs e ADRs existentes em `ap1-base`, histórico até `83623a9` e
  `CHANGELOG.md` até a versão 1.14.0. Evolução da AP2: specs datadas a partir de 2026-11, ADRs a
  partir deste, versões a partir da 1.15.0, e issues, branches, commits e pull requests do fork.
- `AGENTS.md` reúne as regras de trabalho para pessoas e agentes de IA.
- Sessões em `prompts/sessoes/AAAA-MM-DD-HHMM-tema.md` (objetivo e prompt, agente e modelo,
  duração, tokens ou custo, arquivos alterados, verificações, resultado e pendências) e diário em
  `diario/AAAA-MM-DD.md`. `conversar-inteira.md` permanece intacto; todo arquivo de sessão datado a
  partir de novembro de 2026 é registro da AP2.
- Cada integrante commita com identidade Git local e o e-mail pessoal da sua conta GitHub; autores
  e datas dos commits herdados não são alterados.
- Mudanças funcionais seguem spec com critérios de aceitação e testes; tarefas administrativas de
  organização, como esta, são registradas em ADR, sem spec individual.
- Nenhuma execução local usa o `app.db` versionado: testes e aplicação rodam sobre banco descartável.

**Consequências.** A autoria de cada parte fica verificável pelo histórico, pela tag e pelas datas
dos registros. Este ADR é acrescentado ao final do arquivo, sem alterar os ADRs 001 a 027. A
integração na `main` do fork passa a acontecer por pull request.

---

## ADR-029 — Redesign visual com identidade própria, sem mudar a arquitetura do frontend

**Contexto.** O frontend herdado (ADR-004: HTML com módulos ES, Tailwind Play CDN, sem build e um
único `static/css/app.css`) funciona, mas tem identidade genérica: logotipo feito com ícone do
Font Awesome, favicon sem relação com ele, portal sem apresentação e a classe global `.glass-card`
em 67 pontos de 27 arquivos. A equipe da AP2 quer uma identidade moderna, elegante e tecnológica
sem perder o que a AP1 entregou: comportamento, testes em DOM simulado (ADR-020), navegação por
perfil (ADR-027) e conformidade WCAG 2.2 AA. Detalhes em `SPEC/2026-11-17-redesign-visual.md`.

**Decisão.**
- O nome HealthOS e a marcação textual "Health" + "OS" são mantidos; não há marca nova.
- Símbolo próprio em SVG, inline na barra de navegação e reaproveitado no `favicon.svg`. Inline
  porque `navigation.test.mjs` proíbe `img` em `#app-nav` e porque dispensa requisição extra.
- Banner hero com imagem hospitalar no portal: WebP de até 200 KB, sem pacientes identificáveis,
  com fonte e licença registradas em `static/img/CREDITOS.md`.
- Paleta em custom properties `--hos-*` sobre fundos claros: azul profundo, azul médio, teal e
  fundos claros. Teal claro só em fundos e detalhes, nunca em texto.
- Classes novas com prefixo `hos-`, convivendo com as atuais. A regra global `.glass-card` não é
  alterada: mudá-la reestilizaria de uma vez todas as páginas, fora do escopo e sem teste visual.
- IDs (`page-title`, `page-subtitle`, `btn-view-*`, `grid-*` e os demais usados pelos scripts e
  testes) e atributos `data-*` são preservados. No JavaScript só mudam as constantes de classe
  das abas (`ACTIVE_TAB`/`INACTIVE_TAB`) e a marcação da barra e do aviso em `layout.js`.
- Continua valendo o ADR-004: sem build, sem configuração do Tailwind, sem dependências novas.
  APIs, rotas, backend e banco não mudam.
- Meta de acessibilidade: WCAG 2.2 AA nas seis larguras de `a11y.review.mjs`. As violações
  existentes são registradas numa linha de base antes do redesign; não se admite violação nova;
  as herdadas no portal, na barra e no aviso de demonstração são corrigidas ou documentadas com
  motivo; as do conteúdo interno das demais páginas ficam documentadas para spec futura.
- Implementação em etapas, cada uma autorizada e commitada separadamente, na branch
  `feature/redesign-visual`. O commit da spec e deste ADR é a referência das comparações Git que
  separam alterações de implementação das documentais (CA-RV-09 da spec).

**Consequências.**
- Durante a transição há dois estilos de cartão: `hos-*` no portal e `.glass-card` nas demais
  páginas. A barra de navegação e o aviso de demonstração mudam em todas as páginas, porque são
  gerados por `layout.js`. Uniformizar as outras páginas exige spec própria.
- O CSS cresce com as classes novas; remover `.glass-card` no futuro exige migrar as 67
  ocorrências.
- A imagem do banner é o primeiro binário de interface do repositório e traz obrigação de manter
  os créditos e a licença.
- Como o Tailwind segue sem configuração, os tokens de cor ficam em CSS próprio, não em classes
  utilitárias do Tailwind.
- A preservação de IDs e `data-*` mantém válidos os testes herdados e permite comparar o antes e o
  depois pela mesma suíte.

---

## ADR-030 — Privacidade do resumo do paciente em PDF

**Contexto.** A AP2 vai oferecer um resumo de um único paciente em PDF, com dados cadastrais,
consultas, evoluções, exames e sinais vitais de um período
(`SPEC/2026-11-25-resumo-paciente-pdf.md`). Os relatórios herdados (ADR-023) excluem
identificadores diretos por princípio. Um resumo por paciente precisa identificar o paciente. O
sistema será publicado como demonstração pública, sem autenticação (ADR-002), e qualquer visitante
poderá gerar o documento.

**Decisão.**
- O resumo é uma exceção controlada ao ADR-023, só nesta rota. Os relatórios gerenciais continuam
  sem identificadores.
- Entram: nome, data de nascimento, idade, sexo, nome do convênio e **CPF mascarado** (só os dígitos
  centrais, por exemplo `***.444.777-**`). A máscara é aplicada no caso de uso, antes do gerador. O
  CPF completo nunca chega ao documento.
- Não entram: telefone, e-mail, endereço, número da carteirinha do convênio e contatos de emergência.
- Todas as páginas trazem "DADOS FICTÍCIOS — DEMONSTRAÇÃO", a paginação e o aviso didático. O período
  aparece no cabeçalho.
- O nome do arquivo não contém nome nem CPF (`resumo-paciente-AAAAMMDD-AAAAMMDD.pdf`). A resposta
  usa `Cache-Control: no-store`.
- Cada geração publica o evento `RESUMO_PACIENTE_EXPORTADO` na auditoria (ADR-017), com o id do
  paciente, o período e a quantidade de linhas por seção. Não guarda nome, CPF nem conteúdo clínico.
- Período de no máximo 366 dias e no máximo 200 linhas por seção.
- Só dados fictícios: os geradores de demonstração continuam a única origem dos dados do ambiente
  público. Testes automatizados verificam a ausência de CPF completo e de contatos no PDF.

**Consequências.**
- O documento pode ser mostrado em aula e na demonstração pública sem expor dados de contato, nem
  mesmo os fictícios.
- Sem autenticação, qualquer visitante gera o resumo de qualquer paciente fictício. Isso é aceitável
  só porque os dados são fictícios. Com dados reais, a rota exigiria autenticação e autorização por
  vínculo de cuidado, o que fica fora do escopo da AP2.
- Uma máscara de CPF passa a existir na aplicação (`mask_cpf`) e pode ser reutilizada em outras telas
  por spec própria.
- Incluir outras seções (alergias, prescrições) ou outros dados cadastrais exige revisar este ADR.

---

## ADR-031 — Autenticação obrigatória e controle de acesso por perfil

**Contexto.** O HealthOS herdado não tem autenticação efetiva (ADR-002): as 149 rotas são públicas,
o `PermissionChecker` sempre libera, as senhas ficam em texto puro e o perfil é escolhido
livremente no navegador (ADR-027). A AP2 quer login obrigatório num endereço único e acesso
conforme o perfil (médico, paciente, enfermagem, laboratório, administrativo, farmácia e
administrador do sistema), com publicação no Render e no Supabase. O sistema também atende
psicólogos, nutricionistas e fisioterapeutas, que não cabem nesses sete perfis. Em 2026-11-25 a
equipe fez desta entrega a prioridade máxima da AP2 e adiou o resumo em PDF e o controle de
retornos. Auditoria e requisitos em `SPEC/2026-11-25-autenticacao-e-controle-de-acesso.md`.

**Decisão.**
- Este ADR **substitui o ADR-002** quanto ao controle de acesso e torna o ADR-027 uma camada só de
  apresentação. Os textos dos ADRs 002 e 027 não são alterados.
- **Sessão no servidor com cookie**, em vez de JWT sem estado: token aleatório opaco, guardado só
  como hash em `auth_sessions`, num cookie `HttpOnly` e `SameSite=Strict` (`Secure` em HTTPS).
  Expira com 30 min de inatividade e 8 h no total. Logout e troca de senha revogam a sessão. Motivo:
  o logout e a revogação são reais, nenhum token fica acessível ao JavaScript, e o frontend sem
  build (ADR-004) não precisa guardar credenciais. O login JWT legado é substituído.
- **Hash `scrypt` da biblioteca padrão** (`hashlib.scrypt`, sal aleatório, comparação em tempo
  constante). Argon2 e bcrypt foram descartados para não acrescentar dependência com binários.
  Senha fora do formato `scrypt$` nunca é aceita.
- **Proteção contra CSRF** com `SameSite=Strict`, conferência de `Origin` e cabeçalho próprio
  obrigatório nas requisições que alteram dados. CORS restrito à própria origem.
- **Autorização em duas camadas.** Na apresentação, cada rota declara uma permissão `modulo:acao`.
  Um teste garante que nenhuma rota fica sem permissão. Na aplicação, uma `AccessPolicy` decide o
  escopo do dado do paciente: próprio, vínculo assistencial, setor ou dados mínimos. Isso vale
  também para listas, buscas, linha do tempo, relatórios e assistente de IA.
- **Perfis e permissões como catálogo no código**, sincronizado de forma idempotente com as tabelas
  existentes `roles`, `permissions` e `role_permissions` (como o ADR-012). Não há edição pela API.
  Um perfil por usuário.
- **Oito perfis:** os sete pedidos e `PROFISSIONAL_SAUDE` (psicologia, nutrição, fisioterapia).
  Este último tem permissões próprias e não herda as do médico: não prescreve, não pede nem processa
  exames, não dispensa e não registra diagnóstico. O tipo do profissional ligado à conta precisa
  corresponder ao perfil.
- **Menor privilégio:** o administrador do sistema administra contas e auditoria, mas não acessa
  conteúdo clínico. Só ele atribui perfis. Ninguém altera o próprio perfil, o último administrador
  não pode ser removido e contas de demonstração não são promovidas.
- **Identidade vinda da sessão:** autor, destinatário de notificações e paciente logado são lidos
  da sessão, nunca aceitos do cliente sem conferência.
- **Só tabelas novas** (ADR-003): `user_access_profiles` (vínculo com profissional, paciente ou
  setor), `auth_sessions`, `auth_login_attempts` e `audit_event_actors` (autor de cada evento de
  auditoria, 1:1).
- **Contas de demonstração** fictícias, uma por perfil, criadas só quando `DEMO_ACCOUNTS_PASSWORD`
  existir no ambiente. A senha do administrador fica numa variável própria e não é divulgada.
  Nenhuma senha no repositório.
- Limite de tentativas de login por conta e por IP, guardando só hashes. Eventos de acesso
  auditados. Documentação da API e métricas restritas em produção. Servidor MCP não publicável.
- Implementação em três fases (núcleo, dados do paciente, administração), cada uma autorizada e
  commitada separadamente.
- **Regra de publicação:** a fase 1 isolada não autoriza publicar prontuários. A fase 2
  (autorização por paciente e por setor) precisa estar concluída e testada antes de expor dados
  clínicos. Até lá, qualquer demonstração pública só usa dados fictícios e mantém bloqueadas as
  operações ainda não protegidas (`PATIENT_SCOPE_ENFORCED` desligada bloqueia as rotas de conteúdo
  clínico).

**Consequências.**
- Todos os routers, cerca de 30 casos de uso, o cliente `api.js`, a navegação e todos os testes de
  API e de fluxo mudam. É a mudança mais ampla desde a AP1. Por isso o resumo em PDF e o controle
  de retornos foram adiados, e sinais vitais e linha do tempo só seguem se não atrasarem esta
  entrega.
- A demonstração pública passa a exigir credenciais. As contas de demonstração e o procedimento de
  recriação do banco tornam-se parte da operação.
- O autocadastro de pacientes pelo portal deixa de existir: o cadastro passa ao perfil
  administrativo.
- O Render precisa de `--proxy-headers` no comando de start e de variáveis novas, mudanças de
  configuração que dependem de autorização na etapa de deploy.
- Sem a fase 2, um usuário autenticado ainda alcança qualquer paciente. Daí a regra de publicação
  acima. Dados reais ficam fora do escopo da AP2 mesmo com a fase 2.
- A parte de frontend da fase 1 altera `layout.js`, arquivo do redesign (ADR-029). Os commits do
  redesign precisam vir antes, para as entregas não se misturarem.
- Profissionais do tipo `OUTRO` continuam sem conta até decisão específica.
