"""Padrão de DEMO_READ_ONLY e valor publicado no render.yaml.

`tests/conftest.py` força DEMO_READ_ONLY=False no processo dos testes (o modo de demonstração é
opcional e nunca vale em produção). Por isso as configurações são
lidas aqui num processo separado, com ambiente montado do zero e diretório de trabalho vazio (sem
nenhum `.env`), e o render.yaml é lido como texto, sem depender de `settings`.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
_READ_SETTINGS = (
    "import json, sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from config.settings import Settings\n"
    "print(json.dumps(Settings().DEMO_READ_ONLY))\n"
)


def _demo_read_only_in_fresh_process(tmp_path, value=None):
    """Valor de DEMO_READ_ONLY lido por um processo novo. `value=None`: variável ausente."""
    env = {k: v for k, v in os.environ.items() if k.upper() != "DEMO_READ_ONLY"}
    env.update({"SECRET_KEY": "chave-ficticia-somente-testes-0000000000",
                "DATABASE_URL": "sqlite:///" + (tmp_path / "nao-usado.db").as_posix(),
                "PYTHONIOENCODING": "utf-8"})
    if value is not None:
        env["DEMO_READ_ONLY"] = value
    result = subprocess.run([sys.executable, "-c", _READ_SETTINGS, str(ROOT)], cwd=tmp_path, env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "nao-usado.db").exists()
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_conftest_really_forces_false_in_this_process():
    """Pré-condição: confirma por que os testes abaixo precisam de outro processo."""
    from config.settings import settings
    assert os.environ.get("DEMO_READ_ONLY") == "False" and settings.DEMO_READ_ONLY is False


def test_default_is_false_when_the_variable_is_absent(tmp_path):
    """Adequação para produção (2026-11-27): o modo de demonstração é opcional e começa desligado."""
    assert not (tmp_path / ".env").exists()
    assert _demo_read_only_in_fresh_process(tmp_path) is False


@pytest.mark.parametrize("value, expected", [("false", False), ("False", False), ("0", False),
                                             ("true", True), ("True", True)])
def test_explicit_values(tmp_path, value, expected):
    assert _demo_read_only_in_fresh_process(tmp_path, value) is expected


def _render_env_vars(text: str) -> dict[str, dict[str, str]]:
    """Lê a lista `envVars` do render.yaml (sem PyYAML): {chave: {campo: valor}}."""
    entries, current, inside = {}, None, False
    for raw in text.splitlines():
        line = raw.split(" #")[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        if line.strip() == "envVars:":
            inside = True
            continue
        if not inside:
            continue
        match = re.match(r"^\s*-\s*key:\s*(\S+)\s*$", line)
        if match:
            assert match.group(1) not in entries, f"chave repetida no render.yaml: {match.group(1)}"
            current = entries.setdefault(match.group(1), {})
            continue
        field = re.match(r"^\s+(\w+):\s*(.*)$", line)
        if field and current is not None:
            current[field.group(1)] = field.group(2).strip()
        else:
            inside = False  # saiu da lista de variáveis
    return entries


def test_render_publishes_production_without_demo_mode():
    env_vars = _render_env_vars((ROOT / "render.yaml").read_text(encoding="utf-8"))
    assert "DEMO_READ_ONLY" in env_vars
    entry = env_vars["DEMO_READ_ONLY"]
    assert entry.get("value") == '"false"' and "sync" not in entry  # valor fixo, não deixado ao painel
    assert env_vars["SEED_DEMO_DATA"]["value"] == '"False"'
    # Conferência cruzada do leitor com outras variáveis do mesmo arquivo.
    assert env_vars["ENVIRONMENT"]["value"] == "production"
    assert env_vars["DATABASE_URL"] == {"sync": "false"}
