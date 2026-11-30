# HealthOS

Sistema de gerenciamento para serviços de saúde desenvolvido como atividade acadêmica.

## 🚀 Aplicação Online

Os dois ambientes são independentes: cada um tem serviço, banco de dados e configuração próprios no
Render. Detalhes e regras de isolamento em [`docs/AMBIENTES.md`](docs/AMBIENTES.md).

### HealthOS AP1 — Aplicação Online

* **Aplicação:** https://mylena1408-dsai-ap1-healthos.onrender.com
* **Swagger:** https://mylena1408-dsai-ap1-healthos.onrender.com/docs
* **Repositório original:** https://github.com/Mylena1408/dsai-ap1--HealthOS-
* Sem login: o perfil é escolhido no navegador (versão da AP1, sem autenticação).

### HealthOS AP2 — Aplicação Online

* **Aplicação:** https://dsai-ap2-healthos.onrender.com
* **Swagger:** https://dsai-ap2-healthos.onrender.com/docs — **indisponível (404)** até a
  publicação da correção; depois, só com login de administrador (ver "Documentação da API da AP2")
* **Repositório:** https://github.com/necita/dsai-ap2--HealthOS- (branch
  `feature/autenticacao-controle-acesso`, origem da publicação)
* Acesso somente com login: quem não está autenticado é redirecionado para `/login`.

No plano gratuito do Render, os serviços hibernam quando ficam sem uso. O primeiro acesso depois
disso pode levar cerca de um minuto.

## 📖 Documentação

| Documento | Conteúdo |
|---|---|
| [`docs/AMBIENTES.md`](docs/AMBIENTES.md) | AP1 e AP2: repositórios, serviços, bancos e isolamento |
| [`docs/DEPLOY_RENDER.md`](docs/DEPLOY_RENDER.md) | Configuração no Render, variáveis, deploy e diagnóstico |
| [`docs/BANCO_DE_DADOS.md`](docs/BANCO_DE_DADOS.md) | Conexão, tabelas, efeitos da inicialização e backup |
| [`docs/SEGURANCA.md`](docs/SEGURANCA.md) | Autenticação, autorização e limitações |
| [`docs/FUNCIONALIDADES.md`](docs/FUNCIONALIDADES.md) | O que cada versão entrega e o que está planejado |
| [`docs/HISTORICO_TECNICO.md`](docs/HISTORICO_TECNICO.md) | Evolução da AP2 e problemas resolvidos |
| [`docs/MODULOS.md`](docs/MODULOS.md) | Regras de negócio de cada módulo |
| [`docs/DECISOES.md`](docs/DECISOES.md) | Decisões arquiteturais (ADRs) |
| [`AGENTS.md`](AGENTS.md) | Regras de trabalho na AP2 (herança, processo, banco descartável) |

## 📚 Documentação da API

### Documentação da API da AP1

* **Swagger:** https://mylena1408-dsai-ap1-healthos.onrender.com/docs
* **Especificação OpenAPI:** https://mylena1408-dsai-ap1-healthos.onrender.com/openapi.json
* **ReDoc:** https://mylena1408-dsai-ap1-healthos.onrender.com/redoc — no momento a página abre em
  branco: o FastAPI carrega o ReDoc pela tag `redoc@next`, que hoje aponta para uma versão 3.0
  incompatível com a página. Use o Swagger.

### Documentação da API da AP2

* **Swagger:** https://dsai-ap2-healthos.onrender.com/docs
* **Especificação OpenAPI:** https://dsai-ap2-healthos.onrender.com/openapi.json
* **ReDoc:** https://dsai-ap2-healthos.onrender.com/redoc
* **Situação atual (30/11/2026):** os três endereços respondem 404. A versão publicada desliga a
  documentação em produção (requisito RS-14). A correção (commit `3ffc904`, branch
  `fix/documentacao-api-producao`, ADR-032) ainda não foi publicada. Ela libera a documentação em
  produção só para o perfil Administrador (permissão `system:admin`):
  sem login, `/docs` e `/redoc` levam ao `/login` e `/openapi.json` responde 401; outros perfis
  recebem 403. Os endpoints da API continuam com a própria autorização.
* Até a publicação, consulte localmente: execute a AP2 (seção "Executando localmente") e abra
  http://127.0.0.1:8000/docs.

## 🛠️ Tecnologias

* Python 3.12
* FastAPI
* SQLAlchemy 2 (assíncrono)
* SQLite (local) ou PostgreSQL (via `asyncpg`)
* Uvicorn
* Pydantic
* HTML + JavaScript (módulos ES) + Tailwind via CDN
* Render

> ⚠️ **Aplicação didática.** Todos os dados são fictícios e nada aqui substitui avaliação de um
> profissional de saúde.

## ▶️ Executando localmente

Requer **Python 3.13** (a mesma versão do Render, fixada em `.python-version`; 3.12 também passa nos testes).

**Windows (PowerShell)**

```powershell
py -3.13 -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload
```

**Linux / macOS**

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload
```

**Docker** (Linux com Python 3.13 e o mesmo comando de start do Render)

```bash
docker build -t healthos .
docker run --rm -p 8000:8000 -e SECRET_KEY=dev -e SEED_DEMO_DATA=True healthos
```

Acesse `http://127.0.0.1:8000/` (portal), `/app/painel`, `/app/prontuario`, `/app/consultas`, `/app/laboratorio`, `/app/farmacia`, `/app/financeiro`, `/app/relatorios`, `/app/busca`, `/app/alertas`,
`/app/assistente`, `/app/notificacoes`, `/app/auditoria`, `/app/profissionais`, `/app/status` e `/docs` (Swagger).

### Variáveis de ambiente

| Variável | Obrigatória | Padrão / exemplo | Para quê |
|---|---|---|---|
| `DATABASE_URL` | sim | `sqlite:///./app.db` | Banco. `postgres://`/`postgresql://` também funcionam (driver asyncpg) |
| `SECRET_KEY` | sim | valor aleatório longo | Chave HMAC que guarda e-mail e IP das tentativas de login só como hash. No Render é gerada pelo Blueprint (`generateValue: true`); nunca no repositório. Em produção precisa ter 32 caracteres ou mais e não pode ser um valor publicado aqui (`.env.example`, exemplos, testes) |
| `SEED_DEMO_DATA` | não | `False` | `True` cria os dados fictícios na inicialização (idempotente) |
| `APP_TIMEZONE` | não | `America/Belem` | Fuso dos horários; servidores Linux rodam em UTC. Alternativa sem base de fusos: `<-03>3` |
| `ALERT_EVALUATION_INTERVAL_MINUTES` | não | `15` | Avaliação automática de alertas (`0` desliga) |
| `AI_PROVIDER` | não | `demo` | `anthropic` usa o modelo real (requer `requirements-ai.txt` e `ANTHROPIC_API_KEY`) |
| `PORT` | só no Render/Docker | definida pela plataforma | Porta usada no comando de start |
| `ENVIRONMENT` | em produção | `development` | `production` desliga `/docs`, `/redoc` e `/openapi.json`, desliga o limite de login por IP e exige `ALLOWED_ORIGINS`, `COOKIE_SECURE` e `SECRET_KEY` forte |
| `ALLOWED_ORIGINS` | em produção | `https://<servico>.onrender.com` | Origens aceitas nas requisições que alteram dados; em produção só valem as `https://` listadas aqui |
| `COOKIE_SECURE` | em produção | `auto` (local) / `true` (produção) | Marca o cookie de sessão como Secure; atrás do proxy do Render precisa ser `true` |
| `FORWARDED_ALLOW_IPS` | não definir em produção | — | Lida pelo uvicorn. Em produção o `X-Forwarded-For` não é aceito (`--no-proxy-headers`) e, com a variável definida, a aplicação não inicia. O Render injeta `*` em serviços Python; o start a remove com `env -u` |
| `DEMO_ACCOUNTS_PASSWORD`, `DEMO_ADMIN_PASSWORD` | não | — | Fora de produção: contas de uso local, uma por perfil. Em produção a primeira é ignorada (sem contas compartilhadas) e `DEMO_ADMIN_PASSWORD` só cria o primeiro ADMIN quando não há nenhum ativo; nenhuma senha é regravada na inicialização |
| `TRUSTED_PROXY_COUNT` | não | `0` | Proxies confiáveis à frente da aplicação (0 a 3); liga o limite de login por IP em produção (ver "Proxy e limite de tentativas") |
| `DEMO_READ_ONLY` | não | `False` | Modo de demonstração opcional (contas provisionadas sem escrita). **Recusado em produção** |
| `SEED_DEMO_DATA` | não | `False` | Dados sintéticos na inicialização (desenvolvimento). **Recusado em produção** |
| `PUBLIC_SIGNUP_ENABLED` | não | `False` | Cadastro público (Paciente ou Médico, pendente de aprovação do administrador do sistema) |
| `MAIL_PROVIDER` | não | `disabled` | E-mail da recuperação de senha: `disabled`, `memory` (testes/local; recusado em produção) ou `mailtrap_sandbox` |
| `MAILTRAP_API_TOKEN`, `MAILTRAP_INBOX_ID` | com `mailtrap_sandbox` | — | Credenciais do Email Sandbox do Mailtrap. Só no painel ou no ambiente local; nunca no repositório |

### Deploy no Render

O AP2 tem serviço próprio no Render (`dsai-ap2-healthos`, em [`render.yaml`](render.yaml)), criado
como Blueprint novo a partir deste repositório. O serviço do AP1 não é reutilizado nem alterado.

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `env -u FORWARDED_ALLOW_IPS uvicorn main:app --host 0.0.0.0 --port $PORT --no-proxy-headers`
  (o Render define `FORWARDED_ALLOW_IPS=*` em todo serviço Python, fora da lista do painel; o
  `env -u` a remove só para o processo da aplicação)
- **Python:** 3.13 (`.python-version`). Se `PYTHON_VERSION` estiver definida no painel, ela
  prevalece: mantenha-a em 3.13.x — o padrão atual do Render (3.14) não tem pacotes para as versões
  fixadas.
- **Environment:** o Blueprint já define `ENVIRONMENT=production`, `COOKIE_SECURE=true`,
  `SEED_DEMO_DATA=False` e `DEMO_READ_ONLY=false` (produção opera normalmente, com a autorização de
  cada perfil), e gera
  `SECRET_KEY` uma única vez, na criação do serviço (`generateValue: true`; o valor fica só no
  Render e se mantém entre deploys). Ficam para o painel: `ALLOWED_ORIGINS=https://<endereço do
  serviço>`, `DATABASE_URL` e, para as contas institucionais provisionadas, `DEMO_ACCOUNTS_PASSWORD` e
  `DEMO_ADMIN_PASSWORD`.
- **SECRET_KEY em serviço criado sem Blueprint:** cadastre-a no painel com um valor aleatório
  longo, por exemplo o resultado de `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
  Trocar a chave zera o histórico de tentativas de login (os limites recomeçam); as sessões ativas
  não dependem dela.
- **Banco (Supabase):** use a URL do *session pooler* (porta 5432) com `?sslmode=require`. O modo
  *transaction* (porta 6543) não é compatível com a configuração atual do driver asyncpg.

Em produção a aplicação recusa iniciar sem `ALLOWED_ORIGINS` (só `https://`), sem
`COOKIE_SECURE=true`, com `FORWARDED_ALLOW_IPS` definida e com `SECRET_KEY` ausente, vazia, com
menos de 32 caracteres ou igual a um valor publicado no repositório (`.env.example`, exemplos,
testes), com `DEMO_READ_ONLY=true` ou `SEED_DEMO_DATA=true`, com `MAIL_PROVIDER=memory` e com
`MAIL_PROVIDER=mailtrap_sandbox` sem as credenciais. As tabelas novas são criadas na inicialização; as
existentes não são alteradas.

#### Proxy e limite de tentativas

O HTTPS termina no balanceador do Render, e a conexão chega à aplicação a partir de um endereço
interno. O Render não documenta os endereços do balanceador e, pelos relatos da equipe e de
usuários, acrescenta o IP do cliente ao `X-Forwarded-For` sem apagar o que o cliente enviou. Não há,
portanto, forma comprovada de identificar o IP real do visitante. Decisão:

- **O `X-Forwarded-For` não é aceito:** o start usa `--no-proxy-headers`, e com
  `FORWARDED_ALLOW_IPS` definida a aplicação não inicia em produção. O `*` que o Render injeta
  por padrão é removido pelo `env -u FORWARDED_ALLOW_IPS` do start; sem ele, mesmo que o
  `--no-proxy-headers` fosse retirado, o uvicorn confiaria só no loopback. O cliente não escolhe o IP
  visto pela aplicação.
- **Limite por IP (20 falhas em 15 minutos):** ativo em desenvolvimento. Em produção só com
  `TRUSTED_PROXY_COUNT=N` (1 a 3): o IP do cliente passa a ser o N-ésimo endereço a partir do fim do
  `X-Forwarded-For` (o que o proxy confiável acrescenta; o cliente só consegue inventar o começo da
  lista). Com `0` (padrão) o cabeçalho é ignorado e o limite por IP fica desligado, porque todos os
  visitantes dividiriam o endereço do balanceador. Definir o valor só depois de confirmar quantos
  proxies o Render acrescenta.
- **Limite por conta:** 5 falhas em 15 minutos bloqueiam a conta para navegadores desconhecidos
  (resposta 429, mesmo com a senha certa), com a tentativa registrada só como hash. A mensagem é a
  mesma exista ou não o e-mail.
- **Dispositivo conhecido:** o navegador onde a conta já entrou recebe o cookie `hos_device`
  (HttpOnly, SameSite=Strict, 30 dias, só nas rotas de autenticação). Nele o bloqueio por conta não
  vale (quem tenta adivinhar a senha não bloqueia o usuário legítimo), mas há limite próprio de 5
  falhas em 15 minutos.
- O cookie Secure (`COOKIE_SECURE=true`) e a lista de origens (`ALLOWED_ORIGINS`) não dependem de
  `X-Forwarded-Proto`, que também deixa de ser lido.

Risco residual:

- Sem limite por IP, quem tenta uma senha comum em muitas contas diferentes (*password spraying*)
  só é contido pelo limite de cada conta: até 5 tentativas por conta a cada 15 minutos.
- Quem conhece um e-mail pode bloquear o login daquela conta por 15 minutos com senhas erradas
  (já era assim antes; o bloqueio é temporário e não revela se a conta existe).
- O `ip_hash` das tentativas passa a registrar o endereço interno do balanceador; não serve para
  identificar visitantes.
- Para reativar o limite por IP será preciso um IP de cliente comprovado (por exemplo, um proxy
  próprio à frente do Render que substitua o cabeçalho e cuja origem a aplicação possa verificar).

### Cadastro e recuperação de senha

Especificação: [`SPEC/2026-11-27-cadastro-e-recuperacao-de-senha.md`](SPEC/2026-11-27-cadastro-e-recuperacao-de-senha.md).
A tela de login tem **Criar conta** (`/cadastro`) e **Esqueci minha senha** (`/recuperar-senha`).

- **Cadastro** (`PUBLIC_SIGNUP_ENABLED`, desligado por padrão): Paciente ou Médico, só com dados
  fictícios (e-mail de `example.com`, `example.org`, `example.net`, `.example` ou `.test`, e a
  confirmação "os dados são fictícios"). A conta nasce **inativa, sem perfil e sem vínculo**; o login
  responde "Cadastro aguardando aprovação". E-mail ou CPF já cadastrado recebe a mesma resposta.
- **Aprovação** (`/api/v1/admin/account-requests`, só o administrador do sistema): Paciente com
  `patient_id` de uma ficha existente; Médico com `professional_id` de um profissional ativo do tipo
  médico, com especialidade, departamento e registro `CRM-<UF> <número>`. Nunca concede outro perfil.
  A aprovação também é feita pela tela **Usuários e acessos** (`/app/usuarios`), só do administrador
  do sistema.
- **Recuperação**: resposta sempre igual; só contas ativas, com perfil, que não são de demonstração
  nem pendentes recebem o link. Token de 256 bits, guardado só como SHA-256, válido por 30 minutos e
  uma única vez; pedir de novo invalida o anterior; redefinir encerra todas as sessões. Limites por
  e-mail e globais por hora (o limite por IP está desligado em produção).
- **E-mail**: o Render free bloqueia SMTP, então o envio usa a API HTTPS do Email Sandbox do Mailtrap
  (porta 443). As mensagens ficam na caixa de testes e nunca chegam a destinatários reais; além disso
  o sistema só envia para os domínios de teste acima.

**Configurar o Mailtrap (ambiente de demonstração):**
1. Crie uma conta em mailtrap.io e abra **Sandboxes** (Email Testing). Use a caixa padrão ou crie uma.
2. O número no endereço da caixa (`.../inboxes/<id>/messages`) é o `MAILTRAP_INBOX_ID`.
3. Em **Settings → API Tokens**, crie um token com acesso a essa caixa: é o `MAILTRAP_API_TOKEN`.
4. No Render, em **Environment**, preencha `MAILTRAP_API_TOKEN` e `MAILTRAP_INBOX_ID` e mude
   `MAIL_PROVIDER` para `mailtrap_sandbox` (o `render.yaml` publica `disabled`). Sem as duas
   credenciais a aplicação não inicia em produção.

**Testar o envio:** com a configuração acima, peça a recuperação de uma conta operacional cujo e-mail
seja de teste; a mensagem aparece em **Sandboxes → caixa → mensagens** do Mailtrap, com o link
`https://<serviço>/redefinir-senha#token=...`. Localmente, `MAIL_PROVIDER=memory` guarda as mensagens
na memória do processo (testes automatizados). O teste real é opcional:
`HOS_MAILTRAP_LIVE=1 MAILTRAP_API_TOKEN=... MAILTRAP_INBOX_ID=... MAILTRAP_ACCOUNT_ID=... pytest tests/integration/test_mailtrap_live.py`
(o `MAILTRAP_ACCOUNT_ID` é o número da conta, em **Settings → Account**, usado para listar a caixa).

### Acesso do perfil Paciente

Especificação: [`SPEC/2026-11-27-escopo-do-proprio-paciente.md`](SPEC/2026-11-27-escopo-do-proprio-paciente.md).
O perfil Paciente lê **só os próprios dados**, identificados pela sessão (nunca pelo que o navegador
envia): cadastro, prontuário autorizado (resumo, alergias, condições, diagnósticos, procedimentos,
sinais vitais, medicações), exames (resultados só dos liberados), consultas, prescrições, resumo
financeiro e faturas. Evoluções, histórico clínico interno, IA, agendamento e toda escrita continuam
fechados. Tentativa de ver outro paciente: 403 e evento `ACESSO_NEGADO`; leituras de prontuário geram
`PRONTUARIO_CONSULTADO`. Escopos sempre ativos (a variável `PATIENT_SCOPE_ENFORCED` da antiga Fase 2
deixou de existir; ver [`SPEC/2026-11-27-adequacao-para-producao.md`](SPEC/2026-11-27-adequacao-para-producao.md)).

### Separação dos perfis

Especificação: [`SPEC/2026-11-27-separacao-dos-perfis.md`](SPEC/2026-11-27-separacao-dos-perfis.md).
Cada perfil vê só as telas da sua função (menu, Painel e portal) e a API confere o mesmo no servidor:

- **Médico**: lê qualquer paciente (vinculados aparecem primeiro na busca); registro clínico só para
  paciente com vínculo assistencial (consulta com ele).
- **Profissional de saúde e Enfermagem**: só pacientes vinculados, na leitura e na escrita; listas
  chegam filtradas e a busca global fica fechada.
- **Laboratório**: só o fluxo de exames. **Farmácia**: prescrições, dispensação, estoque e lotes;
  alergias e medicações só de quem tem prescrição; sem lista de pacientes, cadastro, prontuário ou busca. **Administrativo**: agenda, cadastro e financeiro, sem prontuário.
- **ADMIN** (código `ADMIN_SISTEMA`): único perfil com acesso total — todos os módulos, pacientes,
  prontuários, painéis de todos os perfis, financeiro, relatórios, auditoria, conversas e gestão de
  usuários (tela **Usuários e acessos**). Toda ação é autenticada e auditada.
- Agenda, painel e atividade de outro profissional: só com `agenda:all` (Administrativo). Auditoria:
  só o administrador do sistema.

### Dados de demonstração

```bash
python -m scripts.seed_demo                  # 50 pacientes, 20 profissionais, 100 consultas, 200 exames, 150 prescrições
python -m scripts.seed_demo --patients 120   # mais pacientes
```

O gerador é determinístico e idempotente: rodar de novo não duplica registros.
Para popular automaticamente no startup, defina `SEED_DEMO_DATA=True` no `.env`.
Ao final, as regras de alerta são avaliadas e geram alertas e notificações para os setores.

O acesso é por login em `/login` (ADR-031). Quem não tem sessão, ou tem a sessão expirada, é
levado ao login. O perfil exibido no canto superior direito vem da sessão (`/api/v1/auth/me`) e não
pode ser trocado no navegador: ele define a caixa de notificações, a visão inicial do Painel e do
portal e as sugestões do menu **"Para você"**. O que cada conta lê ou altera é decidido só pelo
backend; os menus "Atendimento" e "Gestão" mostram todas as telas, e as que o perfil não pode usar
respondem com "Seu perfil não permite esta operação." O botão **Sair** encerra a sessão.

### Relatórios e busca

Relatórios em `/app/relatorios` (JSON na tela, CSV para Excel e PDF). A busca global fica no topo
de todas as páginas (tecla `/`).

### Assistente educacional (IA)

Por padrão (`AI_PROVIDER=demo`) o assistente responde com regras determinísticas, sem rede e sem
chave de API. Para usar um modelo real:

```bash
pip install -r requirements-ai.txt
# no .env: AI_PROVIDER=anthropic e ANTHROPIC_API_KEY=<sua chave>   (nunca versione a chave)
```

As respostas são educacionais, não emitem diagnóstico e só recebem primeiro nome, idade e
registros clínicos do paciente fictício.

Roteiro de apresentação passo a passo: [`docs/DEMONSTRACAO.md`](docs/DEMONSTRACAO.md).
Dados de exemplo (médicos, enfermeiros, medicamentos, pacientes) e onde ver cada histórico:
[`docs/DADOS_DE_EXEMPLO.md`](docs/DADOS_DE_EXEMPLO.md).

## 📐 Especificações

Cada parte do sistema tem uma especificação em [`SPEC/`](SPEC), um arquivo por parte, com a data em que
foi escrita: `AAAA-MM-DD-<parte>.md` (o quê e por quê, modelo de dados, rotas, critérios de aceitação,
testes esperados e fora do escopo). Cada spec entra em um commit **anterior** ao código que ela
descreve, então o histórico do git mostra a ordem: spec, depois código. As specs de 2026-10-06 foram
escritas depois do código daquele dia; a regra vale a partir delas.

## ✅ Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes usam bancos SQLite temporários e nunca alteram o `app.db`.
`tests/api/test_existing_endpoints.py` garante que os endpoints originais continuam funcionando.

Testes do frontend (Node 18+), em `tests/frontend`:

```bash
cd tests/frontend && npm install
npm test                                           # componentes de gráfico, sem servidor
HEALTHOS_URL=http://127.0.0.1:8000 npm run smoke   # todas as páginas contra a API em execução
HEALTHOS_URL=http://127.0.0.1:8000 npm run flow    # fluxos de interface: evolução, farmácia, portal, enfermagem e psicologia
HEALTHOS_URL=http://127.0.0.1:8000 npm run a11y    # navegador real: WCAG 2.2 AA, 6 larguras, perfis, teclado
```

`npm run flow` e `npm run a11y` **gravam dados** (evolução, dispensação, agendamento, alerta): rode-os
com o servidor apontando para um banco descartável, por exemplo
`DATABASE_URL=sqlite:///./teste.db SEED_DEMO_DATA=True uvicorn main:app`.

No PowerShell, defina a variável antes: `$env:HEALTHOS_URL="http://127.0.0.1:8000"; npm run smoke`.
O `npm run a11y` usa o Edge ou o Chrome instalado (ou o caminho em `BROWSER_PATH`).

## 🩺 Observabilidade

| Endpoint   | Descrição                                                        |
|------------|------------------------------------------------------------------|
| `/health`  | Liveness: o processo está respondendo                            |
| `/status`  | Versão, uptime, conexão com o banco e contagem de registros      |
| `/metrics` | Requisições por rota, latência média/máxima e erros desde o boot |

## 🗂️ Estrutura

```
app/domain          entidades e regras de negócio
app/application     casos de uso, interfaces de repositório, DTOs
app/infrastructure  persistência, observabilidade, dados de demonstração
app/presentation    routers da API
static/             frontend modular (core/ e pages/)
tests/              unit/, integration/ e api/
docs/MODULOS.md     módulos, estados, regras e endpoints
docs/DECISOES.md    decisões arquiteturais (ADRs)
```

Mais detalhes em [ARCHITECTURE.md](ARCHITECTURE.md), [docs/MODULOS.md](docs/MODULOS.md) (regras de negócio e endpoints) e [docs/DECISOES.md](docs/DECISOES.md).
Informações técnicas e adições — HealthOS
Levantamento feito em 06/10/2026 sobre a branch feature/revisao-visual-acessibilidade (versão 1.10.0).

Projeto didático: todos os dados são fictícios, não há autenticação real e o sistema não emite diagnóstico médico.

1. Situação atual
Branch: feature/revisao-visual-acessibilidade, com 15 commits à frente da main.
Publicação: nada foi enviado ao GitHub nem publicado. O Render só atualiza quando a main do GitHub muda, então a produção continua na versão anterior.
Testes (todos passando na última execução):
200 testes Python (unidade, integração e API);
8 testes de componentes do frontend;
teste de fumaça de todas as páginas;
revisão de acessibilidade em navegador real (WCAG 2.1 AA, 4 larguras de tela).
Banco de dados: as adições só criam tabelas novas. Isso foi conferido subindo a aplicação sobre uma cópia do app.db: nenhuma linha perdida e nenhuma tabela existente alterada.
2. Linhas de código
Arquivos versionados no Git, sem node_modules, venv e arquivos gerados. "Linhas de código" exclui linhas em branco e comentários.

Parte	Arquivos	Linhas totais	Linhas de código
Python: aplicação (backend)	192	16.752	13.582
JavaScript: frontend	27	3.980	3.513
HTML	15	1.047	959
CSS	1	73	63
Subtotal do sistema	235	21.852	18.117
Python: testes	36	3.602	2.825
JavaScript: testes	4	449	381
Total com testes	275	25.903	21.323
Documentação (Markdown)	16	9.827	—
3. Funcionalidades
Números gerais
Item	Quantidade
Rotas da API documentadas em /docs	139 (62 de consulta e 77 de alteração)
Rotas de sistema (/, /health, /status, /metrics)	4
Páginas da interface	15 (portal + 14 em /app/...)
Tabelas no banco	52
Decisões de arquitetura registradas (docs/DECISOES.md)	25
Módulos
Módulo	O que faz
Pacientes e prontuário	Cadastro, busca, perfil, contatos de emergência, alergias, condições, diagnósticos, procedimentos e linha do tempo
Profissionais e consultas	Profissionais, especialidades, departamentos, horários de atendimento, agenda com situações e histórico de cada consulta
Sinais vitais	Registro com classificação e gráficos de evolução
Laboratório	Catálogo de exames, fluxo completo (solicitado até liberado), resultados com faixa de referência
Farmácia	Prescrição com checagem de alergia, dispensação por lote (vence primeiro, sai primeiro), estoque e validade
Eventos e auditoria	Trilha de auditoria, caixa de notificações por perfil e alertas por regra que se resolvem sozinhos
Painéis	Visões de paciente, profissional, farmácia e administração, e o Health Score demonstrativo
Assistente educacional (IA)	Resumo do prontuário, explicação de exames, orientação de sintomas e chat; funciona em modo demonstração, sem internet
Financeiro	Faturas, pagamentos parciais, "em atraso" pelo vencimento, faturamento de consultas e exames, indicadores
Relatórios	6 relatórios em JSON, CSV e PDF, com cada exportação registrada na auditoria
Busca global	Pacientes, profissionais, medicamentos, exames, faturas e relatórios, com CPF mascarado
Funções originais	Usuários e papéis, triagem, notificações e faturamento antigos, todos mantidos funcionando
Rotas da API por área
Área	Rotas
Prontuário eletrônico	18
Laboratório	14
Consultas	10
Assistente (IA educacional)	10
Profissionais de saúde	9
Financeiro	9
Serviços clínicos	8
Farmácia: estoque e lotes	8
Farmácia: prescrições e dispensações	8
Alertas por regra	6
Painéis e indicadores	5
Administração de usuários	4
Gestão de pacientes	4
Farmácia (original)	4
Faturamento (original)	4
Notificações internas	4
Notificações (original)	3
Sinais vitais	3
Alertas críticos (original)	2
Auditoria didática	2
Relatórios	2
Autenticação (original)	1
Busca	1
Total	139
4. Pontos de função (estimativa)
Não foi feita uma contagem formal. Os números abaixo são uma estimativa pelo método IFPUG, feita a partir das rotas da API e dos grupos de dados, com os pesos de complexidade média.

As 52 tabelas foram agrupadas em 33 grupos de dados. Por exemplo, a fatura com seus itens, pagamentos e cancelamentos conta como um único grupo.

Componente	Quantidade	Peso médio	Pontos
Arquivos internos (grupos de dados mantidos pelo sistema)	33	10	330
Arquivos externos (dados mantidos por outro sistema)	0	7	0
Entradas (cadastrar, alterar, registrar)	~73	4	~292
Saídas com cálculo (painéis, Health Score, relatórios, indicadores, respostas da IA)	~20	5	~100
Consultas (listagens e detalhes)	~50	4	~200
Total não ajustado			≈ 920 PF
Faixa provável: cerca de 680 PF se toda a complexidade fosse baixa e cerca de 1.370 PF se fosse alta.
Precisão: a estimativa tende a contar um pouco a mais, porque algumas rotas antigas repetem funções das novas (notificações, alertas e faturamento antigos convivem com os novos).
Contagem exata: exigiria listar, um a um, os processos que o usuário reconhece e classificar a complexidade de cada um.
5. Adições por ciclo
Cada ciclo foi feito em uma branch própria, criada a partir da anterior. A última branch contém todas as outras.

Versão	Branch	O que foi adicionado
1.0.x	fix/estabilizacao	Correção de erros 500 em endpoints existentes, de XSS no portal e restauração da suíte de testes
1.1.0	feature/base-observabilidade	Observabilidade (/health, /status, /metrics), frontend modular e dados de demonstração
1.2.0	feature/profissionais-consultas	Profissionais de saúde e consultas com controle de situações
1.3.0	feature/prontuario	Prontuário eletrônico com linha do tempo e busca de pacientes
1.4.0	feature/sinais-vitais-laboratorio	Sinais vitais com gráficos e laboratório com o fluxo completo de exames
1.5.0	feature/farmacia-prescricoes	Prescrição, dispensação por lote (vence primeiro, sai primeiro) e estoque por lote
1.6.0	feature/alertas-notificacoes-auditoria	Eventos de domínio, auditoria, notificações internas e alertas por regra
1.7.0	feature/dashboards-health-score	Painéis por perfil, Health Score demonstrativo e testes de frontend
1.8.0	feature/ia-chat	Assistente educacional com IA desacoplada (modo demonstração ou Claude) e chat com histórico
1.9.0	feature/relatorios-financeiro-busca	Financeiro ampliado, relatórios em JSON/CSV/PDF e busca global
1.10.0	feature/revisao-visual-acessibilidade	Navegação reorganizada, acessibilidade WCAG AA, revisão em navegador real e roteiro de demonstração
6. Tecnologias
Backend: Python 3.12, FastAPI, SQLAlchemy 2 (assíncrono), Pydantic 2; SQLite localmente e PostgreSQL como opção.
Frontend: JavaScript puro em módulos (sem framework nem etapa de build), Tailwind via CDN e gráficos SVG próprios.
PDF: fpdf2.
IA (opcional): SDK oficial da Anthropic. Por padrão roda em modo demonstração, sem rede.
Testes: pytest no backend; jsdom, puppeteer-core e axe-core no frontend.
Arquitetura: Clean Architecture, em quatro camadas (domínio, aplicação, infraestrutura e apresentação).
7. Documentos relacionados
README.md: como executar, gerar dados de demonstração e rodar os testes.
CHANGELOG.md: histórico de versões.
docs/MODULOS.md: detalhes de cada módulo e das rotas.
docs/DECISOES.md: decisões de arquitetura (ADR-001 a ADR-025).
docs/DEMONSTRACAO.md: roteiro de apresentação de 15 minutos.
## 🎓 Projeto acadêmico

Projeto desenvolvido para fins acadêmicos na disciplina de Análise e Desenvolvimento de Sistemas.
