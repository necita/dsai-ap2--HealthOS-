"""Hash de senhas (SPEC autenticação, RS-01, RS-02, CA-AC-04)."""
import pytest

from app.infrastructure.security.passwords import (
    UNUSABLE_PASSWORD, hash_password, is_password_hash, password_policy_errors, verify_password,
)


def test_hash_has_scrypt_format_and_random_salt():
    first, second = hash_password("senha-forte-2026"), hash_password("senha-forte-2026")
    assert first.startswith("scrypt$16384$8$1$") and first.count("$") == 5
    assert first != second  # sal aleatório
    assert "senha-forte-2026" not in first


def test_verify_accepts_right_password_and_rejects_wrong_one():
    stored = hash_password("senha-forte-2026")
    assert verify_password("senha-forte-2026", stored)
    assert not verify_password("senha-forte-2027", stored)
    assert not verify_password("", stored)


@pytest.mark.parametrize("stored", ["demo-only", "senha-forte-2026", UNUSABLE_PASSWORD, "", None,
                                    "bcrypt$1$2$3$4$5"])
def test_values_outside_the_scheme_are_never_accepted(stored):
    # Texto puro herdado (inclusive "demo-only") nunca autentica, nem com a própria "senha".
    assert not is_password_hash(stored)
    assert not verify_password(stored or "qualquer", stored)


@pytest.mark.parametrize("stored", ["scrypt$x$8$1$abc$def", "scrypt$16384$8$1$!!!$???"])
def test_malformed_hashes_are_rejected_without_error(stored):
    assert not verify_password("qualquer", stored)


def test_tampered_parameters_are_rejected():
    stored = hash_password("senha-forte-2026")
    _, n, r, p, salt, key = stored.split("$")
    assert not verify_password("senha-forte-2026", f"scrypt$2$1$1${salt}${key}")  # custo fora do limite


@pytest.mark.parametrize("password, email, accepted", [
    ("curta", None, False),
    ("1234567890", None, False),
    ("aaaaaaaaaaaa", None, False),
    ("maria.silva", "maria.silva@example.com", False),
    ("Cuidado-Conectado-2026", "maria@example.com", True),
])
def test_password_policy(password, email, accepted):
    assert (password_policy_errors(password, email) == []) is accepted
