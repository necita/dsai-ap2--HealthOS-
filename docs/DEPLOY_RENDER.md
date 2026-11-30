# Publicação independente no Render

Configuração usada em 30/11/2026 para publicar o código deste repositório num serviço e num banco
exclusivos, sem nenhuma alteração de código. A configuração do serviço original está no README
(seção "Deploy no Render") e em [`render.yaml`](../render.yaml).

## Serviço web `dsai-ap1-healthos`

Criado pelo formulário do Render (New → Web Service → Public Git Repository), no workspace
`HealthOS AP1`.

| Item | Valor |
|---|---|
| Repositório | `https://github.com/Mylena1408/dsai-ap1--HealthOS-`, branch `main` |
| Runtime / plano / região | Python 3, Free, Oregon (US West) |
| Build | `pip install -r requirements.txt` |
| Start | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health check | `/health` (não consulta o banco) |
| Auto-Deploy | Off (deploys manuais) |
| Endereço | https://mylena1408-dsai-ap1-healthos.onrender.com |

## Variáveis de ambiente

| Variável | Valor | Finalidade |
|---|---|---|
| `DATABASE_URL` | Internal Database URL do banco `dsai-ap1-db` (somente no painel) | Banco exclusivo; obrigatória |
| `SECRET_KEY` | Gerada pelo Render (somente no painel) | Obrigatória (`config/settings.py`) |
| `PYTHON_VERSION` | `3.13.4` | Evita o Python 3.14, sem pacotes para as versões fixadas |
| `SEED_DEMO_DATA` | `False` | Não cria o conjunto completo de dados fictícios |
| `APP_TIMEZONE` | `America/Belem` | Fuso dos horários (o servidor roda em UTC) |
| `AI_PROVIDER` | `demo` | Assistente sem rede e sem chave |
| `ALERT_EVALUATION_INTERVAL_MINUTES` | `0` | Sem avaliação periódica de alertas |

## Banco `dsai-ap1-db`

- PostgreSQL 18 do Render, plano Free, mesma região e mesmo workspace do serviço. A Internal
  Database URL só funciona dentro do mesmo workspace e da mesma região.
- O nome do banco recebeu um sufixo gerado pelo Render (`healthos_ap1_hucy`).
- O plano Free expira 30 dias depois da criação, com 14 dias de carência para upgrade; depois o
  banco e os dados são apagados.

## O que a inicialização grava no banco

Não há migrações. A cada inicialização (`main.py`, `initialize_database`):

1. `Base.metadata.create_all` cria as tabelas ausentes, sem alterar as existentes;
2. cria o usuário `medico.demo@healthos.local`, se não existir;
3. cria horários livres da agenda nos próximos 14 dias úteis, sem duplicar;
4. cadastra o catálogo de exames e laboratórios e a tabela de preços, só o que faltar;
5. com `SEED_DEMO_DATA=True`, gera os dados fictícios completos (desligado nesta publicação).

Verificação em 30/11/2026: `GET /status` respondeu banco `postgresql` ok, 1 usuário e 60 horários,
exatamente os registros dos itens 2 e 3.

## Publicar e verificar

1. **Manual Deploy → Deploy latest commit** (o Auto-Deploy está desligado).
2. Nos logs, conferir `Application startup complete` e `Uvicorn running on`.
3. `GET /health` → 200; `GET /status` → `"status": "ok"` e `database.status: ok`.

No plano Free o serviço hiberna após 15 minutos sem tráfego. Enquanto acorda, o Render mostra a
página "Application loading" (resposta 503 com `x-render-routing: hibernate-pending-wake`); se ela
persistir por vários minutos, consultar **Events** e **Logs** do serviço em busca de erro na
inicialização.
