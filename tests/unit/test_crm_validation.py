"""Registro do médico na aprovação do cadastro: exatamente "CRM-<UF> <número>" (revisão de 27/11)."""
import pytest

from app.infrastructure.security.registration_service import UFS, is_valid_crm


@pytest.mark.parametrize("registry", ["CRM-PA 12345", "CRM-SP 1", "CRM-DF 0012345678", *[f"CRM-{uf} 987" for uf in UFS]])
def test_valid_crm(registry):
    assert is_valid_crm(registry)


@pytest.mark.parametrize("registry", ["CRM-XX 12345", "CRM-BR 12345", "CRM-pa 12345", "CRM-P 12345", "CRM-PAR 12345"])
def test_invalid_uf(registry):
    assert not is_valid_crm(registry)


@pytest.mark.parametrize("registry", ["CRM-PA", "CRM-PA ", "CRM-PA  ", "CRM-"])
def test_missing_number(registry):
    assert not is_valid_crm(registry)


@pytest.mark.parametrize("registry", [
    "CRM-PA 12345 (fictício)", "CRM-PA 12345abc", "CRM-PA 12345-6", "CRM-PA 12345/PA", "CRM-PA 12345\n",
    "CRM-PA 12345.", "CRM-PA 12345678901",  # mais de 10 dígitos
])
def test_extra_characters_after_the_number(registry):
    assert not is_valid_crm(registry)


@pytest.mark.parametrize("registry", [
    " CRM-PA 12345", "CRM-PA 12345 ", "CRM-PA  12345", "CRM-PA12345", "CRM PA 12345", "CRM-PA-12345",
    "crm-PA 12345", "CRM–PA 12345", "CRM-PA\t12345", "COREN-PA 12345", "", None,
])
def test_wrong_spacing_or_format(registry):
    assert not is_valid_crm(registry)
