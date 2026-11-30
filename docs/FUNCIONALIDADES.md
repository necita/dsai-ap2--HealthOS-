# Funcionalidades do HealthOS por versão

O que cada versão entrega, separado em implementado, implementado mas desligado em produção, e
planejado. As regras de negócio de cada módulo estão em [`MODULOS.md`](MODULOS.md); este documento
não as repete.

Estado conferido no código em 30/11/2026: AP1 em `83623a9` e AP2 em `c5edfe2`
(`feature/autenticacao-controle-acesso`).

## Herdado do AP1 (versão 1.14.0, presente nas duas versões)

| Módulo | Página | Situação |
|---|---|---|
| Portal (cadastro de pacientes, agenda, consultas, faturamento, histórico, enfermagem, psicologia) | `/` | Implementado |
| Painéis por perfil e Health Score | `/app/painel` | Implementado |
| Prontuário eletrônico e linha do tempo | `/app/prontuario` | Implementado |
| Profissionais de saúde | `/app/profissionais` | Implementado |
| Consultas (máquina de estados, conflitos de horário) | `/app/consultas` | Implementado |
| Sinais vitais e laboratório | `/app/laboratorio` | Implementado |
| Farmácia: prescrição, dispensação e estoque por lote | `/app/farmacia` | Implementado |
| Financeiro e faturamento | `/app/financeiro` | Implementado |
| Relatórios (JSON, CSV e PDF) | `/app/relatorios` | Implementado |
| Busca global | `/app/busca` | Implementado |
| Alertas por regra | `/app/alertas` | Implementado |
| Caixa de notificações | `/app/notificacoes` | Implementado |
| Auditoria de eventos | `/app/auditoria` | Implementado |
| Assistente educacional (modo demonstração; modelo real opcional) e harness de avaliação | `/app/assistente` | Implementado |
| Observabilidade (`/health`, `/status`, `/metrics`) | `/app/status` | Implementado |
| Servidor MCP opcional | `app/presentation/mcp/` | Implementado, instalação opcional (`requirements-mcp.txt`) |

Lacunas herdadas: algumas rotas legadas não estão integradas aos fluxos novos (ver
[`INTEGRACOES.md`](INTEGRACOES.md)). No AP1, nenhum desses módulos exige login (ver
[`SEGURANCA.md`](SEGURANCA.md)).

Na API, o AP1 declara 153 rotas (149 nos routers e 4 em `main.py`); o AP2 declara 168 (160 e 8).

## Evolução da AP2

| Funcionalidade | Spec | Situação |
|---|---|---|
| Login, logout, sessão no servidor e troca de senha (`/login`) | `2026-11-25-autenticacao-e-controle-de-acesso` | Implementado e publicado |
| Controle de acesso por perfil em toda a API, com 8 perfis | idem | Implementado e publicado |
| Separação dos perfis: menu, painel e portal por função; escopo assistencial | `2026-11-27-separacao-dos-perfis` | Implementado e publicado; spec com aprovação marcada como pendente |
| Escopo do próprio paciente (só leitura dos próprios dados) | `2026-11-27-escopo-do-proprio-paciente` | Implementado e publicado |
| Gestão de usuários e solicitações de cadastro (`/app/usuarios`) | `2026-11-27-cadastro-e-recuperacao-de-senha` | Implementado e publicado |
| Adequação para produção (verificações de configuração, cabeçalhos, origem) | `2026-11-27-adequacao-para-producao` | Implementado e publicado; spec com aprovação pendente |
| Correções finais de segurança e permissões | `2026-11-27-correcoes-finais-de-seguranca` | Implementado e publicado; spec com aprovação pendente |
| Identidade visual "azul médico" (classes `hos-` em `app.css`) | `2026-11-27-identidade-visual-azul-medico` | Implementado e publicado; spec com aprovação pendente |
| Redirecionamento de `/` para `/login` sem sessão válida | (correção, commit `c5edfe2`) | Implementado e publicado |
| Cadastro público (`/cadastro`), com aprovação do administrador | `2026-11-27-cadastro-e-recuperacao-de-senha` | Implementado; **desligado** em produção (`PUBLIC_SIGNUP_ENABLED=false`) |
| Recuperação de senha por e-mail (`/recuperar-senha`, `/redefinir-senha`) | idem | Implementado; **desligado** em produção (`MAIL_PROVIDER=disabled`) |
| Modo de demonstração somente leitura (`DEMO_READ_ONLY`) | (commit `fb92625`) | Implementado; **proibido** em produção |
| Resumo do paciente em PDF | `2026-11-25-resumo-paciente-pdf` e ADR-030 | **Planejado**: spec e decisão registradas, sem rota implementada |
| Redesign visual de 17/11 | `2026-11-17-redesign-visual` | **Substituído** pela identidade "azul médico" |

A versão exibida em `/status` continua `1.14.0`: o `CHANGELOG.md` ainda não tem entrada para as
mudanças da AP2.

## Testes

| | AP1 | AP2 |
|---|---|---|
| Arquivos de teste Python | 39 | 59 |
| Testes de frontend (`tests/frontend`, DOM simulado) | 2 arquivos | 5 arquivos |
| Resultado verificado | Não executado nesta revisão | `pytest`: 989 aprovados, 1 ignorado (30/11/2026, banco SQLite temporário) |
