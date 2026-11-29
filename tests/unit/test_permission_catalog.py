"""Catálogo de perfis e permissões (SPEC autenticação, CA-AC-16, CA-AC-29)."""
import pytest

from app.application.services.permission_catalog import ADMIN_ROLE, LINK_RULES, PERMISSIONS, ROLES

PRODUCTION_ROLES = {"MEDICO", "PROFISSIONAL_SAUDE", "PACIENTE", "ENFERMAGEM", "LABORATORIO", "ADMINISTRATIVO",
                    "FARMACIA", ADMIN_ROLE}


def test_the_eight_production_roles_exist_with_valid_link_rules():
    production = {code: role for code, role in ROLES.items() if code in PRODUCTION_ROLES}
    assert set(production) == PRODUCTION_ROLES
    for role in production.values():
        assert role.link_rule in LINK_RULES and role.permissions <= PERMISSIONS.keys()
        if role.code != ADMIN_ROLE:  # só o ADMIN tem todas as permissões (decisão de 2026-11-27)
            assert role.permissions != frozenset(PERMISSIONS), f"{role.code} não pode ter todas as permissões"
    # Só o perfil dos testes usa a regra "any"; ele não existe fora de tests/conftest.py.
    assert all(ROLES[c].link_rule != "any" for c in PRODUCTION_ROLES)


def test_health_professional_does_not_inherit_doctor_permissions():
    health = ROLES["PROFISSIONAL_SAUDE"].permissions
    forbidden = {"prescription:write", "exam:request", "exam:process", "exam:release", "dispensation:write",
                 "diagnosis:write"}
    assert not health & forbidden
    # O médico tem as permissões clínicas que o profissional de saúde não herda.
    assert {"prescription:write", "exam:request", "diagnosis:write"} <= ROLES["MEDICO"].permissions
    assert {"evolution:write", "procedure:write", "vitals:write", "record:read"} <= health
    assert ROLES["PROFISSIONAL_SAUDE"].professional_types == {"PSICOLOGO", "NUTRICIONISTA", "FISIOTERAPEUTA"}


def test_admin_is_the_only_role_with_full_access():
    assert ROLES[ADMIN_ROLE].permissions == frozenset(PERMISSIONS) and ROLES[ADMIN_ROLE].clinical
    for code in PRODUCTION_ROLES - {ADMIN_ROLE}:
        assert ROLES[code].permissions < frozenset(PERMISSIONS), code
    # Só o administrador administra contas e perfis.
    for code in PRODUCTION_ROLES - {ADMIN_ROLE}:
        assert not ROLES[code].permissions & {"user:write", "role:assign", "system:admin"}, code


@pytest.mark.parametrize("code, holders", [
    # Os cinco códigos acrescentados na implementação (SPEC, "Catálogo de permissões").
    ("allergy:read", {"MEDICO", "PROFISSIONAL_SAUDE", "ENFERMAGEM", "LABORATORIO", "FARMACIA", "PACIENTE"}),
    ("diagnosis:write", {"MEDICO"}),
    ("procedure:write", {"MEDICO", "PROFISSIONAL_SAUDE", "ENFERMAGEM"}),
    ("exam:collect", {"ENFERMAGEM", "LABORATORIO"}),
    ("notification:send", {"ADMINISTRATIVO"}),
])
def test_added_permission_codes_belong_to_the_documented_roles(code, holders):
    # O ADMIN tem todas as permissões; a lista documenta os demais perfis.
    assert {c for c in PRODUCTION_ROLES - {ADMIN_ROLE} if code in ROLES[c].permissions} == holders


@pytest.mark.parametrize("role", sorted(PRODUCTION_ROLES))
def test_only_clinical_roles_are_marked_clinical(role):
    assert ROLES[role].clinical is (role in {"MEDICO", "PROFISSIONAL_SAUDE", "ENFERMAGEM", "LABORATORIO", "FARMACIA",
                                             ADMIN_ROLE})
