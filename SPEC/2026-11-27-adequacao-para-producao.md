# Adequação para produção (2026-11-27)

Spec da AP2. Complementa `SPEC/2026-11-27-separacao-dos-perfis.md`. Aprovação da equipe: pendente.

## O quê e por quê

O HealthOS AP2 passa a operar como sistema institucional em produção, com dados sintéticos tratados
como dados operacionais. Antes, três mecanismos o mantinham em modo de demonstração:

1. `DEMO_READ_ONLY=true` no Render: as contas provisionadas (flag `is_demo`) não gravavam nada.
2. Bloqueio da "Fase 1": conteúdo clínico só para contas de demonstração de perfis clínicos; uma conta
   comum de médico, enfermagem ou profissional não lia prontuário. `PATIENT_SCOPE_ENFORCED=True`
   impedia a inicialização.
3. Textos e faixas de "ambiente didático", "demonstração somente leitura" e "dados fictícios".

## Ambientes

| Ambiente | Como | Comportamento |
|---|---|---|
| Produção | `ENVIRONMENT=production` | Autorização de cada perfil e escopos sempre ativos; não inicia com `DEMO_READ_ONLY=true` nem `SEED_DEMO_DATA=true`; nada é criado na inicialização além de catálogos de referência (tipos de exame, laboratórios, preços, perfis e permissões) |
| Desenvolvimento | `ENVIRONMENT=development` (padrão) | Igual à produção; pode ligar `SEED_DEMO_DATA` e cria a agenda ilustrativa legada |
| Testes | `tests/conftest.py` | Desenvolvimento com banco temporário e perfil integral só de testes |
| Demonstração (opcional) | `DEMO_READ_ONLY=true`, fora de produção | Contas provisionadas sem escrita (exceto logout) |

## Mudanças

- `clinical_content_allowed`: perfil de saúde da equipe, seja qual for a conta; o escopo de cada um vem
  de `care_scope.py`. `_phase1_gate` virou `_clinical_gate`; `PATIENT_SCOPE_ENFORCED` saiu.
- `DEMO_READ_ONLY` com padrão `False` e recusado em produção; `SEED_DEMO_DATA` recusado em produção;
  cadastro público deixa de depender do modo de demonstração (continua desligado por padrão).
- Inicialização: a agenda ilustrativa legada ("Médico da Demonstração") só fora de produção.
- Contas provisionadas (`is_demo`): continuam com a senha definida no ambiente (sem troca nem
  recuperação pela aplicação, mensagens sem "demonstração"); as novas nascem "Conta Institucional
  <perfil>".
- Paciente sem `ai:use` e sem `appointment:write` (IA e agendamento fechados, como decidido).
- Tela **Usuários e acessos** (`/app/usuarios`, só ADMIN_SISTEMA): contas, perfil e vínculo,
  desativação e reativação, solicitações de cadastro.
- Textos: sem faixa "Ambiente didático", sem "demonstração somente leitura" na identidade, avisos
  clínicos reescritos sem "fictício" ou "didático" (continuam dizendo que não substituem avaliação
  profissional). O cadastro público mantém a exigência de dados sintéticos (proteção de dados).

## Dependências de configuração e de banco (não aplicadas)

- Render: `DEMO_READ_ONLY=false` (com `true` a aplicação não inicia em produção) e `SEED_DEMO_DATA=False`.
- Supabase: nomes "Conta Demonstração …" das contas existentes, flag `is_demo` e o vínculo da conta
  Farmácia; ver o relatório da etapa.
