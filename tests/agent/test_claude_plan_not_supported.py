"""A Claude plan (Pro, Max) login never powers OLYQA: Anthropic only allows those in its own apps.

Covers every way one can still turn up: an env slot, an explicit key, ``olyqa auth add``, and the
sign-in an older version saved.
"""

import json
from types import SimpleNamespace

import pytest

from agent.anthropic_credentials import ClaudePlanTokenError, resolve_anthropic_token

PLAN_TOKEN = "sk-ant-oat01-made-up-plan-token"
API_KEY = "sk-ant-api03-made-up-key"


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    return home


def test_plan_tokens_in_the_environment_are_skipped_for_an_api_key(home, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_TOKEN", PLAN_TOKEN)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", PLAN_TOKEN)
    assert resolve_anthropic_token() is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", API_KEY)
    assert resolve_anthropic_token() == API_KEY


@pytest.mark.parametrize("credential", [PLAN_TOKEN, lambda: PLAN_TOKEN])
def test_client_refuses_a_plan_token_bound_for_anthropic(credential):
    from agent.anthropic_adapter import build_anthropic_client
    with pytest.raises(ClaudePlanTokenError, match="API key"):
        build_anthropic_client(credential, "https://api.anthropic.com")


def test_saved_plan_sign_in_is_deleted_and_the_api_key_kept(home, tmp_path, monkeypatch):
    claude_code = tmp_path / ".claude" / ".credentials.json"
    claude_code.parent.mkdir()
    claude_code.write_text(json.dumps({"claudeAiOauth": {"accessToken": PLAN_TOKEN}}))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude_code.parent))
    (home / ".anthropic_oauth.json").write_text(json.dumps({"accessToken": PLAN_TOKEN}))
    key_row = {"id": "key", "label": "k", "auth_type": "api_key", "priority": 1, "source": "manual", "access_token": API_KEY}
    mislabelled = {**key_row, "id": "mislabelled", "auth_type": "oauth", "priority": 2, "access_token": API_KEY + "-2"}
    (home / "auth.json").write_text(json.dumps({"version": 1, "providers": {}, "credential_pool": {"anthropic": [
        {"id": "plan", "label": "p", "auth_type": "oauth", "priority": 0, "source": "manual:hermes_pkce",
         "access_token": PLAN_TOKEN, "refresh_token": "made-up-refresh"},
        key_row, mislabelled,
    ]}}))

    from agent.credential_pool import load_pool
    assert [entry.id for entry in load_pool("anthropic").entries()] == ["key", "mislabelled"]
    assert PLAN_TOKEN not in (home / "auth.json").read_text()
    assert not (home / ".anthropic_oauth.json").exists()
    assert claude_code.exists()


@pytest.mark.parametrize("args", [{"auth_type": "oauth"}, {"auth_type": "api_key", "api_key": PLAN_TOKEN}])
def test_auth_add_refuses_a_plan(home, args):
    from aro_cli.auth_commands import auth_add_command
    with pytest.raises(SystemExit, match="Claude plan"):
        auth_add_command(SimpleNamespace(provider="anthropic", **args))


def test_no_claude_row_in_the_account_sign_ins():
    from aro_cli.web_routers.oauth import _build_oauth_catalog
    assert not {"anthropic", "claude-code"} & {row["id"] for row in _build_oauth_catalog()}
