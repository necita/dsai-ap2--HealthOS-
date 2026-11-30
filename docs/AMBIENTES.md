# Ambientes do HealthOS: AP1 e AP2

Documento de referência para identificar cada versão do HealthOS, onde ela está publicada e como os
ambientes ficam isolados. Estado conferido em 30/11/2026.

## O que é o HealthOS

Sistema didático de gestão de serviços de saúde (FastAPI, SQLAlchemy assíncrono e frontend em
JavaScript modular), desenvolvido na disciplina Desenvolvimento de Software Apoiado por IA. Todos os
dados são fictícios; nada no sistema substitui a avaliação de um profissional de saúde.

## Como AP1 e AP2 se relacionam

| | AP1 | AP2 |
|---|---|---|
| Autoria | Equipe original | Equipe da AP2 (manutenção e evolução) |
| Repositório | [`Mylena1408/dsai-ap1--HealthOS-`](https://github.com/Mylena1408/dsai-ap1--HealthOS-) | [`necita/dsai-ap2--HealthOS-`](https://github.com/necita/dsai-ap2--HealthOS-) (fork do AP1) |
| Código | `main` em `83623a9` (versão 1.14.0) | `main` em `83623a9`, marcada pela tag `ap1-base`; a evolução está na branch `feature/autenticacao-controle-acesso` |
| Autenticação | Não tem (perfis simulados no navegador, ADR-002) | Obrigatória, com sessão no servidor e 8 perfis (ADR-031) |

A AP2 parte do commit `83623a9` do AP1. O que é herança e o que é evolução está em
[`AGENTS.md`](../AGENTS.md); as diferenças funcionais estão em [`FUNCIONALIDADES.md`](FUNCIONALIDADES.md).

## Ambientes publicados

| | AP1 (publicação independente) | AP2 |
|---|---|---|
| Serviço no Render | `dsai-ap1-healthos` | `dsai-ap2-healthos` |
| Endereço | https://mylena1408-dsai-ap1-healthos.onrender.com | https://dsai-ap2-healthos.onrender.com |
| Workspace do Render | `HealthOS AP1` (exclusivo) | `My Workspace` |
| Código publicado | Repositório do AP1, `main` (`83623a9`) | Repositório do AP2, `feature/autenticacao-controle-acesso` |
| Banco de dados | PostgreSQL 18 do Render (`dsai-ap1-db`, plano Free), no mesmo workspace e região | PostgreSQL 17 no Supabase (session pooler, SSL obrigatório) |
| Região | Oregon (US West), serviço e banco | Banco no Supabase em `us-west-2`; região do serviço web não registrada aqui |
| Plano do serviço web | Free | Free |
| API | `https://mylena1408-dsai-ap1-healthos.onrender.com/api/v1`, sem login | `https://dsai-ap2-healthos.onrender.com/api/v1`, com sessão de login |
| Swagger | [`/docs`](https://mylena1408-dsai-ap1-healthos.onrender.com/docs), público | [`/docs`](https://dsai-ap2-healthos.onrender.com/docs), ver abaixo |
| OpenAPI | [`/openapi.json`](https://mylena1408-dsai-ap1-healthos.onrender.com/openapi.json), público | [`/openapi.json`](https://dsai-ap2-healthos.onrender.com/openapi.json), ver abaixo |
| ReDoc | [`/redoc`](https://mylena1408-dsai-ap1-healthos.onrender.com/redoc): página em branco (ver abaixo) | [`/redoc`](https://dsai-ap2-healthos.onrender.com/redoc), ver abaixo |
| Saúde | `/health` e `/status` públicos; `/status` mostra banco e contagens | `/health` e `/status` públicos; o detalhe do banco só para o administrador |

**Documentação da API da AP2.** Na versão publicada em 30/11/2026 (`c5edfe2`), `/docs`, `/redoc` e
`/openapi.json` respondem 404, porque `ENVIRONMENT=production` os desliga (RS-14). A correção
`3ffc904` (branch `fix/documentacao-api-producao`, ADR-032) libera os três em produção **só para o
perfil Administrador**. Sem login, `/docs` e `/redoc` levam ao `/login` e `/openapi.json` responde
401; outros perfis recebem 403. Ela entra em produção quando for integrada à
`feature/autenticacao-controle-acesso` e publicada.

**ReDoc.** O FastAPI 0.115 carrega `redoc@next`, que hoje aponta para a versão 3.0. Essa versão deixa
a página em branco (`Cannot use 'import.meta' outside a module`). A correção da AP2 fixa
`redoc@2.5.0`. O AP1 continua com o problema: use o Swagger.

Observações:

- O endereço `https://dsai-ap1-healthos.onrender.com`, citado no README do AP1, pertence a outro
  serviço, da equipe original. Ele **não** é a publicação independente descrita aqui, e em
  30/11/2026 não respondia (o Render mantinha a página "Application loading").
- O endereço da publicação independente do AP1 recebeu o prefixo `mylena1408-`, gerado pelo
  Render. O motivo (nome já em uso ou escolha na criação) não foi confirmado.

## Contas fictícias de demonstração

Contas definidas no código, todas no domínio reservado `healthos.example`. As senhas **não** são
publicadas: elas existem apenas nas variáveis do painel do Render (`DEMO_ACCOUNTS_PASSWORD` e
`DEMO_ADMIN_PASSWORD`) e são repassadas pela equipe a quem precisar avaliar o sistema.

**AP2** (`app/infrastructure/seed/access_catalog.py`):

| E-mail | Perfil | Vínculo da conta |
|---|---|---|
| `admin.demo@healthos.example` | Administrador do sistema (`ADMIN_SISTEMA`) | — |
| `medico.demo@healthos.example` | `MEDICO` | Profissional do tipo médico |
| `profissional.demo@healthos.example` | `PROFISSIONAL_SAUDE` | Psicólogo, nutricionista ou fisioterapeuta |
| `enfermagem.demo@healthos.example` | `ENFERMAGEM` | Enfermeiro, setor Enfermagem |
| `laboratorio.demo@healthos.example` | `LABORATORIO` | Setor Laboratório |
| `farmacia.demo@healthos.example` | `FARMACIA` | Farmacêutico, setor Farmácia |
| `administrativo.demo@healthos.example` | `ADMINISTRATIVO` | Setor Administração |
| `paciente.demo@healthos.example` | `PACIENTE` | Ficha de paciente fictícia |

Em produção (`ENVIRONMENT=production`), a inicialização cria somente a conta de administrador, e
só quando não há administrador ativo; as outras contas não são criadas nem têm a senha regravada.
Quais delas existem no banco de produção não foi conferido neste documento, porque isso exigiria
login ou acesso ao banco.

**AP1:** não há login. O perfil é escolhido no próprio navegador. A inicialização cria apenas o
usuário interno `medico.demo@healthos.local`, dono da agenda de demonstração.

## Regras de isolamento

1. Cada ambiente usa somente o próprio banco. O `DATABASE_URL` do AP1 aponta para o
   `dsai-ap1-db` do workspace `HealthOS AP1`; o do AP2, para o Supabase do AP2. Nunca copiar
   variáveis de um serviço para o outro nem usar Environment Group compartilhado.
2. O AP1 foi publicado num workspace separado para que credenciais e chaves de API daquele
   workspace não alcancem o serviço nem os dados do AP2.
3. A Internal Database URL do Render só funciona entre serviços do mesmo workspace e da mesma
   região, o que impede o serviço do AP1 de usar um banco de outro workspace.
4. Nenhum segredo (senha, token, `SECRET_KEY`, `DATABASE_URL`, chave de API) fica no repositório,
   em documentos ou em registros de sessão. Os valores existem apenas no painel do Render.
5. O repositório original do AP1 não é alterado pela equipe da AP2 sem acordo com a equipe dona do
   repositório (`AGENTS.md`, princípio 2).

## Como conferir cada ambiente

Requisições públicas, sem login, que não alteram dados:

```bash
curl -s https://mylena1408-dsai-ap1-healthos.onrender.com/status   # AP1: versão, banco e contagens
curl -s https://dsai-ap2-healthos.onrender.com/status              # AP2: apenas status e versão
curl -sI https://dsai-ap2-healthos.onrender.com/                   # AP2: 303 para /login sem sessão
curl -s https://mylena1408-dsai-ap1-healthos.onrender.com/health   # AP1: {"status":"ok"}
curl -s https://dsai-ap2-healthos.onrender.com/health              # AP2: {"status":"ok"}
curl -s -o /dev/null -w "%{http_code}\n" https://mylena1408-dsai-ap1-healthos.onrender.com/openapi.json  # AP1: 200
curl -s -o /dev/null -w "%{http_code}\n" https://dsai-ap2-healthos.onrender.com/openapi.json             # AP2: 404 hoje; 401 sem login depois da correção
```

Para a AP2, `"status":"ok"` em `/status` significa que a consulta de teste ao banco (`SELECT 1`)
funcionou. Se ela falhar, a resposta é `"degraded"`, com HTTP 503. As contagens e o tipo de banco
aparecem só para o administrador logado.

No plano Free o serviço hiberna após 15 minutos sem tráfego; a primeira requisição depois disso
pode levar cerca de um minuto. Detalhes de publicação e diagnóstico em
[`DEPLOY_RENDER.md`](DEPLOY_RENDER.md).

## Documentos relacionados

- [`DEPLOY_RENDER.md`](DEPLOY_RENDER.md): configuração, variáveis, deploy e diagnóstico.
- [`BANCO_DE_DADOS.md`](BANCO_DE_DADOS.md): conexão, tabelas e efeitos da inicialização.
- [`SEGURANCA.md`](SEGURANCA.md): autenticação, autorização e limitações.
- [`FUNCIONALIDADES.md`](FUNCIONALIDADES.md): o que cada versão entrega.
- [`HISTORICO_TECNICO.md`](HISTORICO_TECNICO.md): evolução e problemas resolvidos.
