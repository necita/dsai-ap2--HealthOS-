# Publicação no Render

Como os dois serviços do HealthOS estão configurados no Render, como publicar uma nova versão e como
diagnosticar falhas. Valores de segredos não aparecem aqui: eles existem apenas no painel do Render.
Identificação dos ambientes em [`AMBIENTES.md`](AMBIENTES.md).

## AP2: `dsai-ap2-healthos`

A configuração está em [`render.yaml`](../render.yaml) (Blueprint), cujos comentários explicam cada
variável. Resumo:

| Item | Valor |
|---|---|
| Runtime | Python (versão em `.python-version`: 3.13; se `PYTHON_VERSION` existir no painel, deve ficar em 3.13.x) |
| Build | `pip install -r requirements.txt` |
| Start | `env -u FORWARDED_ALLOW_IPS uvicorn main:app --host 0.0.0.0 --port $PORT --no-proxy-headers` |
| Health check | `/health` (não consulta o banco) |
| Plano | Free |
| Branch publicada | `feature/autenticacao-controle-acesso` |

### Variáveis de ambiente do AP2

| Variável | Origem do valor | Finalidade |
|---|---|---|
| `ENVIRONMENT` | `production` (render.yaml) | Liga as verificações de produção e restringe `/docs`, `/redoc` e `/openapi.json`: desligados em `c5edfe2`; só para o administrador a partir de `3ffc904` (ADR-032) |
| `ALLOWED_ORIGINS` | Painel (`sync: false`) | Endereço público `https://` do serviço; única origem aceita em requisições que alteram dados |
| `COOKIE_SECURE` | `true` (render.yaml) | Cookie de sessão marcado como Secure |
| `DATABASE_URL` | Painel (`sync: false`) | PostgreSQL do Supabase do AP2 |
| `SECRET_KEY` | Gerada pelo Render (`generateValue: true`) | Chave HMAC; em produção precisa ter 32 caracteres ou mais |
| `SEED_DEMO_DATA` | `False` | Dados fictícios na inicialização (proibido em produção) |
| `DEMO_ACCOUNTS_PASSWORD`, `DEMO_ADMIN_PASSWORD` | Painel (`sync: false`) | Contas de demonstração; em produção só o primeiro ADMIN é criado, e apenas quando não há nenhum ativo |
| `DEMO_READ_ONLY` | `false` | Modo somente leitura de demonstração (proibido em produção) |
| `PUBLIC_SIGNUP_ENABLED` | `false` | Cadastro público |
| `MAIL_PROVIDER` | `disabled` | E-mail da recuperação de senha (`disabled` ou `mailtrap_sandbox`) |
| `MAILTRAP_API_TOKEN`, `MAILTRAP_INBOX_ID` | Painel (`sync: false`) | Obrigatórias só com `MAIL_PROVIDER=mailtrap_sandbox` |
| `APP_TIMEZONE` | `America/Belem` | Fuso dos horários (o servidor roda em UTC) |
| `ALERT_EVALUATION_INTERVAL_MINUTES` | `15` | Avaliação periódica de alertas (`0` desliga) |
| `AI_PROVIDER` | `demo` | Assistente sem rede e sem chave |

Variáveis com valor padrão no código e fora do `render.yaml`: `TRUSTED_PROXY_COUNT` (0),
`SESSION_IDLE_MINUTES` (30), `SESSION_ABSOLUTE_HOURS` (8), `PASSWORD_RESET_MINUTES` (30) e as do
token legado (`ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`).

### Verificações de produção (a aplicação não inicia se alguma falhar)

Com `ENVIRONMENT=production`, `production_config_problems` (`app/presentation/api/security.py`)
recusa a inicialização quando:

- a `SECRET_KEY` é vazia, curta ou um valor publicado no repositório;
- `TRUSTED_PROXY_COUNT` está fora de 0 a 3;
- `FORWARDED_ALLOW_IPS` está definida (o start a remove com `env -u`);
- `ALLOWED_ORIGINS` está vazia ou contém origem sem `https://`;
- `COOKIE_SECURE` não é `true`;
- `DEMO_READ_ONLY` ou `SEED_DEMO_DATA` estão ligados;
- `MAIL_PROVIDER` é `memory`, ou é `mailtrap_sandbox` sem token e caixa numérica.

## AP1: `dsai-ap1-healthos` (publicação independente)

Serviço criado pelo formulário do Render (não pelo Blueprint), no workspace `HealthOS AP1`, a
partir do repositório do AP1 sem nenhuma alteração de código.

| Item | Valor |
|---|---|
| Repositório | `https://github.com/Mylena1408/dsai-ap1--HealthOS-` (Public Git Repository), branch `main` |
| Runtime / plano / região | Python 3, Free, Oregon (US West) |
| Build | `pip install -r requirements.txt` |
| Start | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health check | `/health` |
| Auto-Deploy | Off |

| Variável | Valor | Finalidade |
|---|---|---|
| `PYTHON_VERSION` | `3.13.4` | Evita o Python 3.14, sem pacotes para as versões fixadas |
| `DATABASE_URL` | Internal Database URL do `dsai-ap1-db` (painel) | Banco exclusivo do AP1 |
| `SECRET_KEY` | Gerada pelo Render | Obrigatória no AP1 (usada pelo login legado) |
| `SEED_DEMO_DATA` | `False` | Sem dados fictícios completos |
| `APP_TIMEZONE` | `America/Belem` | Fuso dos horários |
| `AI_PROVIDER` | `demo` | Assistente sem rede e sem chave |
| `ALERT_EVALUATION_INTERVAL_MINUTES` | `0` | Sem escrita periódica de alertas |

O AP1 não tem as variáveis de segurança do AP2 (`ENVIRONMENT`, `ALLOWED_ORIGINS`, `COOKIE_SECURE`,
contas de demonstração). Sem `DATABASE_URL` ou `SECRET_KEY`, a aplicação não inicia.

Estado verificado em 30/11/2026 pelo `/status`: banco `postgresql` respondendo, 1 usuário e 60
horários de agenda, que são os registros criados pela inicialização do AP1 (ver
[`BANCO_DE_DADOS.md`](BANCO_DE_DADOS.md)).

O Render MCP não foi usado: a ferramenta de criação de serviço web do MCP não aceita o plano Free
nem o health check, e uma chave de API do `My Workspace` alcançaria também o serviço do AP2.

## Publicar uma nova versão

1. Confirmar que o commit desejado está no GitHub, na branch configurada do serviço.
2. AP1 está com Auto-Deploy desligado: publicar por **Manual Deploy → Deploy latest commit**.
   No AP2, conferir a configuração de Auto-Deploy no painel antes do push.
3. Acompanhar em **Logs**: build com `pip install`, depois `Application startup complete` e
   `Uvicorn running on`.
4. Conferir de fora:
   - `GET /health` → 200;
   - `GET /status` → `"status": "ok"`;
   - AP2: `GET /` sem sessão → 303 para `/login`; `GET /login` → 200.
5. No AP2, nunca executar Manual Sync do Blueprint sem revisar as variáveis com `sync: false`.

## Diagnóstico

| Sintoma | Causa provável | O que verificar |
|---|---|---|
| Página "Application loading" do Render; resposta 503 com `x-render-routing: hibernate-pending-wake` | O serviço Free está acordando ou a instância não conclui a inicialização | Aguardar cerca de 1 minuto; se persistir, ver **Events** e **Logs** (traceback na inicialização) |
| `/health` sem resposta | O uvicorn só responde depois do evento de startup, que depende do banco | Logs: erro de conexão do `asyncpg`, `ValidationError` de variável ausente |
| AP2 não inicia logo após o deploy | Verificação de produção recusou a configuração | Logs: mensagem de `production_config_problems` com a variável |
| `/status` com `database.status: error` | Banco indisponível ou URL errada | `DATABASE_URL` do próprio ambiente; status do banco no painel |

Antes de diagnosticar, confirmar o **endereço**: o AP1 independente responde em
`mylena1408-dsai-ap1-healthos.onrender.com`, não em `dsai-ap1-healthos.onrender.com`.

## Manutenção

- **Banco Free do AP1:** expira 30 dias depois da criação, com 14 dias de carência para upgrade;
  depois o Render apaga o banco e os dados. Registrar a data de criação e decidir entre upgrade e
  recriação antes do prazo.
- **Horas Free:** 750 horas por workspace por mês. AP1 e AP2 estão em workspaces diferentes e não
  dividem esse limite.
- **Backups do AP2:** procedimento em [`BANCO_DE_DADOS.md`](BANCO_DE_DADOS.md#backup-do-banco-do-ap2).
- **Segredos:** no AP2, a `SECRET_KEY` é a chave HMAC dos hashes de e-mail e IP das tentativas de
  login; trocá-la faz os registros anteriores deixarem de corresponder (as sessões guardam SHA-256
  do token, sem a chave). Trocar a senha do banco exige atualizar o `DATABASE_URL` somente no painel
  do serviço correspondente.
