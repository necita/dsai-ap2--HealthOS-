"""Catálogo de permissões e perfis (ADR-031, SPEC 2026-11-25-autenticacao-e-controle-de-acesso).

Fonte da verdade no código: a inicialização sincroniza este catálogo com as tabelas `roles`,
`permissions` e `role_permissions`, e a autorização consulta este catálogo (não o banco). Perfis e
permissões não são editáveis pela API.
"""
from dataclasses import dataclass

PERMISSIONS: dict[str, str] = {
    "patient:read": "Consultar o cadastro de pacientes",
    "patient:write": "Cadastrar e alterar pacientes",
    "patient_profile:write": "Alterar perfil estendido e contatos de emergência",
    "record:read": "Consultar o prontuário",
    "record:write": "Registrar alergias e condições",
    "allergy:read": "Consultar alergias (segurança de exames e dispensação)",
    "diagnosis:write": "Registrar, confirmar e descartar diagnósticos",
    "procedure:write": "Registrar procedimentos",
    "evolution:write": "Registrar e alterar evoluções clínicas",
    "evolution:sign": "Assinar evoluções clínicas",
    "vitals:read": "Consultar sinais vitais",
    "vitals:write": "Registrar sinais vitais",
    "exam:read": "Consultar exames",
    "exam:request": "Pedir e cancelar exames",
    "exam:collect": "Agendar e registrar coleta",
    "exam:process": "Processar exames e registrar resultados",
    "exam:release": "Validar, devolver e liberar resultados",
    "prescription:read": "Consultar prescrições e dispensações",
    "prescription:write": "Prescrever e cancelar prescrições",
    "dispensation:write": "Dispensar medicamentos",
    "stock:read": "Consultar estoque",
    "stock:write": "Administrar estoque, lotes e medicamentos",
    "appointment:read": "Consultar agenda e consultas",
    "appointment:write": "Agendar e alterar consultas",
    # Autoatendimento do paciente (SPEC 2026-12-01-agendamento-pelo-paciente, ADR-033): o paciente
    # vem sempre da sessão; a rota exige conta PACIENTE vinculada.
    "appointment:self_book": "Agendar consulta para si (autoatendimento do paciente)",
    "professional:read": "Consultar profissionais",
    "professional:write": "Cadastrar profissionais, setores, especialidades e escalas",
    "alert:read": "Consultar alertas",
    "alert:write": "Reconhecer, resolver e avaliar alertas",
    "inbox:read": "Usar a própria caixa de notificações",
    "notification:send": "Enviar notificações (módulo legado)",
    "dashboard:read": "Consultar painéis",
    "ai:use": "Usar o assistente de IA",
    "finance:read": "Consultar financeiro",
    "finance:write": "Operar faturamento",
    "report:read": "Consultar relatórios gerenciais",
    "report:stock": "Consultar o relatório de estoque (sem dados de pacientes)",
    "agenda:all": "Consultar a agenda, o painel e a atividade de qualquer profissional",
    "conversation:all": "Consultar conversas do assistente de qualquer usuário",
    # Relatórios com pacientes e dados clínicos (consultas, exames, dispensações). Nenhum perfil
    # recebe esta permissão na Fase 1: a matriz só prevê relatórios por perfil com o escopo da Fase 2.
    "report:clinical": "Consultar relatórios com dados clínicos de pacientes",
    "summary:export": "Exportar o resumo do paciente",
    "search:use": "Usar a busca global",
    "audit:read": "Consultar a auditoria",
    "user:read": "Consultar usuários",
    "user:write": "Criar, alterar e desativar usuários",
    "role:assign": "Atribuir perfis",
    "system:monitor": "Consultar métricas e estado detalhado",
    "system:admin": "Administrar o sistema",
}


@dataclass(frozen=True)
class RoleDefinition:
    code: str
    label: str
    permissions: frozenset[str]
    # Perfis de saúde: acessam conteúdo clínico, sempre dentro do escopo assistencial e de função
    # (app/presentation/api/care_scope.py).
    clinical: bool = False
    # Regra de vínculo da conta (ver LINK_RULES): "professional", "pharmacy", "laboratory",
    # "administrative", "patient" ou "none".
    link_rule: str = "none"
    # Tipos de profissional aceitos no vínculo (valores de ProfessionalType).
    professional_types: frozenset[str] = frozenset()


def _role(code, label, permissions, **kwargs) -> RoleDefinition:
    unknown = set(permissions) - PERMISSIONS.keys()
    assert not unknown, f"permissões desconhecidas em {code}: {unknown}"
    return RoleDefinition(code, label, frozenset(permissions), **kwargs)


_CLINICAL_COMMON = {
    "patient:read", "record:read", "allergy:read", "vitals:read", "vitals:write", "exam:read",
    "prescription:read", "appointment:read", "professional:read", "alert:read", "inbox:read",
    "dashboard:read", "ai:use", "search:use",
}

ROLES: dict[str, RoleDefinition] = {r.code: r for r in [
    _role("MEDICO", "Médico", _CLINICAL_COMMON | {
        "record:write", "diagnosis:write", "procedure:write", "evolution:write", "evolution:sign",
        "exam:request", "prescription:write", "stock:read", "appointment:write", "alert:write",
        "summary:export",
    }, clinical=True, link_rule="professional", professional_types=frozenset({"MEDICO"})),
    # Permissões próprias, sem herança do médico: não prescreve, não pede nem processa exames,
    # não dispensa e não registra diagnóstico.
    _role("PROFISSIONAL_SAUDE", "Profissional de saúde", (_CLINICAL_COMMON - {"search:use"}) | {
        "procedure:write", "evolution:write", "evolution:sign", "appointment:write", "summary:export",
    }, clinical=True, link_rule="professional",
        professional_types=frozenset({"PSICOLOGO", "NUTRICIONISTA", "FISIOTERAPEUTA"})),
    _role("ENFERMAGEM", "Enfermagem", (_CLINICAL_COMMON - {"search:use"}) | {
        "record:write", "procedure:write", "evolution:write", "evolution:sign", "exam:collect",
        "stock:read", "alert:write",
    }, clinical=True, link_rule="professional", professional_types=frozenset({"ENFERMEIRO"})),
    # Dados mínimos do fluxo de exames (care_scope.LAB_ROUTES): sem lista de pacientes, busca ou cadastro.
    _role("LABORATORIO", "Laboratório", {
        "allergy:read", "exam:read", "exam:collect", "exam:process", "exam:release",
        "professional:read", "inbox:read", "dashboard:read",
    }, clinical=True, link_rule="laboratory"),
    _role("FARMACIA", "Farmácia", {
        # Dados mínimos do fluxo farmacêutico (care_scope.PHARMACY_ROUTES): sem lista de pacientes,
        # cadastro completo, prontuário ou busca global.
        "allergy:read", "prescription:read", "dispensation:write", "stock:read",
        "stock:write", "professional:read", "alert:read", "inbox:read", "dashboard:read", "report:stock",
    }, clinical=True, link_rule="pharmacy", professional_types=frozenset({"FARMACEUTICO"})),
    _role("ADMINISTRATIVO", "Administrativo", {
        "patient:read", "patient:write", "patient_profile:write", "stock:read", "appointment:read",
        "appointment:write", "professional:read", "professional:write", "inbox:read", "notification:send",
        "dashboard:read", "finance:read", "finance:write", "report:read", "report:stock", "search:use",
        "agenda:all",
    }, link_rule="administrative"),
    _role("PACIENTE", "Paciente", {
        # Sem IA (decisão do escopo do paciente): leitura dos próprios dados e, desde o ADR-033, o
        # agendamento para si em /me/appointments (o paciente vem da sessão, nunca do cliente).
        "patient:read", "record:read", "allergy:read", "vitals:read", "exam:read", "prescription:read",
        "appointment:read", "professional:read", "inbox:read", "dashboard:read", "finance:read", "summary:export",
        "appointment:self_book",
    }, link_rule="patient"),
    # ADMIN (código ADMIN_SISTEMA, o único perfil administrativo): acesso total, inclusive clínico,
    # financeiro, auditoria e gestão de usuários (decisão da equipe, 2026-11-27). Toda ação continua
    # autenticada e auditada; registros clínicos com autor exigem o profissional da sessão.
    _role("ADMIN_SISTEMA", "Administrador", set(PERMISSIONS), clinical=True),
]}

ADMIN_ROLE = "ADMIN_SISTEMA"
PATIENT_ROLE = "PACIENTE"

# Vínculo exigido por regra: (profissional obrigatório, setores aceitos, setor padrão, paciente obrigatório).
# Setores são valores de Sector (domain/entities/inbox.py).
LINK_RULES: dict[str, tuple[bool, frozenset[str], str | None, bool]] = {
    "professional": (True, frozenset(), None, False),
    "pharmacy": (False, frozenset({"FARMACIA"}), "FARMACIA", False),
    "laboratory": (False, frozenset({"LABORATORIO"}), "LABORATORIO", False),
    "administrative": (False, frozenset({"RECEPCAO", "ADMINISTRACAO"}), "ADMINISTRACAO", False),
    "patient": (False, frozenset(), None, True),
    "none": (False, frozenset(), None, False),
}
# Setor da caixa de notificações das contas de enfermagem.
ROLE_DEFAULT_SECTOR = {"ENFERMAGEM": "ENFERMAGEM"}


def permissions_for(role: str | None) -> frozenset[str]:
    definition = ROLES.get(role or "")
    return definition.permissions if definition else frozenset()
