# Correções finais de segurança, permissões e gestão de usuários (2026-11-27)

Spec da AP2. Complementa `SPEC/2026-11-27-separacao-dos-perfis.md` e
`SPEC/2026-11-27-adequacao-para-producao.md`. Aprovação da equipe: pendente.

## Decisões

1. **ADMIN = `ADMIN_SISTEMA`.** Há um único perfil administrativo no código e no banco (`roles.name =
   ADMIN_SISTEMA`); "ADMIN" é o nome de exibição. O código não foi renomeado para não criar um perfil
   novo no Supabase. O ADMIN tem **todas as permissões** e acesso clínico: pacientes, prontuários,
   painéis de todos os perfis, financeiro, relatórios (inclusive clínicos), auditoria completa,
   conversas de todos e gestão de usuários. Registros clínicos com autor continuam exigindo o
   profissional da sessão (o ADMIN não assina como outro profissional).
2. **Agendamento não cria vínculo.** Profissional de saúde (médico, profissional, enfermagem) só marca
   consulta na própria agenda e para paciente já vinculado, e só age sobre consultas da própria agenda.
   O primeiro atendimento é marcado pelo setor administrativo (`agenda:all`); esse é o vínculo legítimo.
3. **Conversas com dono.** Tabela nova `assistant_conversation_owners`. Cada usuário lista e abre só as
   próprias; `conversation:all` (só o ADMIN) vê todas. Conversas antigas, sem dono, só o ADMIN vê.
4. **Farmácia com dados mínimos.** Lista fechada `PHARMACY_ROUTES`: prescrições, dispensações e
   alertas de estoque/medicação; alergias e medicações só de paciente com prescrição; sem lista de
   pacientes, cadastro, prontuário ou busca (sem `patient:read` e `search:use`).
5. **Painel da farmácia** exige `stock:write` (Farmácia e ADMIN). Médico e Enfermagem continuam lendo
   o estoque (`stock:read`) para prescrever e administrar, sem o painel operacional.
6. **Sem cadastro público.** Login só com e-mail, senha e Entrar; "Esqueci minha senha" só quando o
   envio de e-mail está configurado. A tela Usuários e acessos não tem aprovação de cadastros.
7. **Contas individuais.** Em produção a inicialização não cria contas compartilhadas nem regrava
   senhas; `DEMO_ADMIN_PASSWORD` só cria o primeiro ADMIN quando não há nenhum ativo. A conta Farmácia
   provisionada passa a exigir farmacêutico vinculado.
8. **Limite de login.** Limite por IP em produção com `TRUSTED_PROXY_COUNT` (IP tirado do fim do
   `X-Forwarded-For`); dispositivo conhecido (tabela nova `auth_trusted_devices`, cookie `hos_device`)
   livre do bloqueio por conta, com limite próprio; mensagens iguais exista ou não o e-mail.

## Banco de produção (na próxima inicialização, sem migração manual)

- Tabelas novas: `assistant_conversation_owners`, `auth_trusted_devices` (criadas pelo `create_all`).
- Sincronização do catálogo: 3 permissões novas (`agenda:all`, `conversation:all`, `report:stock`),
  descrição do ADMIN_SISTEMA e +40/−12 vínculos perfil-permissão (lista no relatório da etapa).

## Testes

`tests/api/test_final_security.py`, além dos ajustes justificados em `test_access_matrix.py`,
`test_profile_separation.py`, `test_production_operation.py`, `test_permission_catalog.py`,
`test_route_permissions.py`, `test_auth_service.py`, `test_login_page.py` e nos testes de interface.
