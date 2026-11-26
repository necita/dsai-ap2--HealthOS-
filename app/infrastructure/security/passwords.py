"""Hash de senhas com scrypt da biblioteca padrão (ADR-031, RS-01 e RS-02).

Formato gravado em `users.password_hash`: ``scrypt$N$r$p$<sal base64>$<hash base64>``.
Qualquer valor fora desse formato (texto puro herdado, ``!`` de conta sem login) nunca é aceito.
"""
import base64
import hashlib
import hmac
import secrets

SCHEME = "scrypt"
N, R, P = 2 ** 14, 8, 1
SALT_BYTES = 16
KEY_BYTES = 32
# Hash inutilizável: conta que existe (ex.: dona da agenda legada), mas não pode fazer login.
UNUSABLE_PASSWORD = "!"

MIN_LENGTH = 10
MAX_LENGTH = 128
_COMMON = frozenset({
    "1234567890", "0123456789", "12345678910", "senha12345", "senhasenha", "password12", "qwertyuiop",
    "healthos123", "healthos2026", "admin12345", "administrador", "abcdefghij", "1111111111", "aaaaaaaaaa",
})


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=KEY_BYTES,
                          maxmem=128 * n * r * p + 1024 * 1024)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    return f"{SCHEME}${N}${R}${P}${_b64(salt)}${_b64(_derive(password, salt, N, R, P))}"


def is_password_hash(value: str | None) -> bool:
    return bool(value) and value.startswith(SCHEME + "$") and value.count("$") == 5


def verify_password(password: str, stored: str | None) -> bool:
    """Compara em tempo constante. Valor que não é um hash scrypt devolve False."""
    if not is_password_hash(stored):
        return False
    try:
        _, n, r, p, salt, expected = stored.split("$")
        n, r, p = int(n), int(r), int(p)
        if not (2 ** 10 <= n <= 2 ** 20 and 1 <= r <= 32 and 1 <= p <= 16):
            return False
        actual = _derive(password, base64.b64decode(salt), n, r, p)
        return hmac.compare_digest(actual, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False


# Hash de referência para equalizar o tempo de resposta quando o e-mail não existe.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def burn_verification_time(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def password_policy_errors(password: str, email: str | None = None) -> list[str]:
    """Regras do RS-02. Lista vazia quando a senha é aceita."""
    errors = []
    if len(password) < MIN_LENGTH:
        errors.append(f"A senha deve ter pelo menos {MIN_LENGTH} caracteres.")
    if len(password) > MAX_LENGTH:
        errors.append(f"A senha deve ter no máximo {MAX_LENGTH} caracteres.")
    lowered = password.lower()
    if email and lowered in {email.lower(), email.split("@")[0].lower()}:
        errors.append("A senha não pode ser igual ao e-mail.")
    if lowered in _COMMON or len(set(password)) <= 2:
        errors.append("A senha é muito comum ou repetitiva.")
    return errors
