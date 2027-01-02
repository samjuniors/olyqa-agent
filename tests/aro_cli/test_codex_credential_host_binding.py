"""A Codex credential is only ever sent to the host it belongs to (#121486).

Adversarial regressions for the catalog picker, the context probe and the auxiliary Codex client behind a custom Codex gateway. Every case records each outbound request and
asserts that no ``Authorization`` header reaches a host other than the credential's own route —
including the ``model.base_url``-only gateway shape (``HERMES_CODEX_BASE_URL`` unset), an env/route
mismatch, opaque and JWT-shaped gateway keys, a pool-selected credential, and the direct OpenAI
positive control.
"""

import base64
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

GW = "https://codex-gw.example/backend-api/codex"
OTHER_GW = "https://other-gw.example/backend-api/codex"
OPENAI = "https://api.openai.com/v1"
OPAQUE = "dummy-gateway-pool-key"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _jwt(account: str = "acct") -> str:
    claims = {"sub": account, "https://api.openai.com/auth": {"chatgpt_account_id": account}}
    header = _b64(json.dumps({"alg": "RS256"}).encode())
    return f"{header}.{_b64(json.dumps(claims).encode())}.sig"


JWT = _jwt()
_REPO = Path(__file__).resolve().parents[2]


def _home(monkeypatch) -> Path:
    import os
    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.delenv("HERMES_CODEX_BASE_URL", raising=False)
    return home


def _write_config(home: Path, *, base_url: str = "") -> None:
    model = {"provider": "openai-codex", "default": "gpt-5.5"}
    if base_url:
        model["base_url"] = base_url
    import aro_yaml as yaml
    (home / "config.yaml").write_text(yaml.safe_dump({"model": model}))  # load cache keys on stat


def _write_pool(home: Path, key: str, *, row_base: str = OPENAI) -> None:
    """A pool-only setup: the gateway key lives in ``credential_pool.openai-codex`` (no singleton)."""
    (home / "auth.json").write_text(json.dumps({
        "version": 1, "providers": {},
        "credential_pool": {"openai-codex": [{
            "id": "gw", "label": "gateway", "auth_type": "api_key", "priority": 0,
            "source": "manual", "access_token": key, "base_url": row_base,
        }]},
    }))


def _write_singleton(home: Path, token: str) -> None:
    (home / "auth.json").write_text(json.dumps({
        "version": 1, "active_provider": "openai-codex",
        "providers": {"openai-codex": {
            "tokens": {"access_token": token, "refresh_token": "rt"},
            "last_refresh": "2026-09-24T00:00:00Z", "auth_mode": "chatgpt"}},
    }))


def _authorized_hosts(seen) -> set:
    return {urlparse(url).hostname for url, auth in seen if auth}


def _catalog_recorder(seen):
    def get(url, headers=None, **_kw):
        seen.append((url, (headers or {}).get("Authorization", "")))
        return SimpleNamespace(status_code=200, json=lambda: {"models": [
            {"slug": "gpt-5.5", "visibility": "list", "priority": 1, "context_window": 272000}]})
    return get


@pytest.fixture
def picker_http(monkeypatch):
    seen = []
    monkeypatch.setitem(sys.modules, "httpx", SimpleNamespace(get=_catalog_recorder(seen)))
    return seen


# ── /model picker ──────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("key", [OPAQUE, JWT], ids=["opaque", "jwt"])
def test_picker_model_base_url_only_gateway_keeps_pool_key_on_gateway(monkeypatch, picker_http, key):
    """``model.base_url`` gateway, env unset, pool-only key: the picker asks the gateway (the host
    the chat route uses for that key), never api.openai.com."""
    home = _home(monkeypatch)
    _write_config(home, base_url=GW)
    _write_pool(home, key)
    from aro_cli.models import _codex_catalog

    _codex_catalog("openai-codex", force_refresh=True)

    assert _authorized_hosts(picker_http) == {"codex-gw.example"}


def test_picker_pool_row_with_its_own_gateway_url(monkeypatch, picker_http):
    """A pool row that carries its gateway URL is authoritative for its own key."""
    home = _home(monkeypatch)
    _write_config(home)
    _write_pool(home, JWT, row_base=OTHER_GW)
    from aro_cli.models import _codex_catalog

    _codex_catalog("openai-codex", force_refresh=True)

    assert _authorized_hosts(picker_http) == {"other-gw.example"}


def test_picker_uses_the_route_base_not_a_mismatched_env(monkeypatch, picker_http):
    """env/route mismatch: the caller's resolved route wins over a stale process env — the
    credential is composed with the base it was resolved with, not an ambient re-read."""
    monkeypatch.setenv("HERMES_CODEX_BASE_URL", OTHER_GW)
    from aro_cli.codex_models import get_codex_model_ids

    get_codex_model_ids(access_token=JWT, base_url=GW)

    assert _authorized_hosts(picker_http) == {"codex-gw.example"}


def test_setup_flow_status_carries_the_pool_entry_route(monkeypatch):
    """``hermes model`` → Codex reads the token from the auth status; the status must carry the
    host that token routes to (model.base_url gateway), not leave the caller to assume chatgpt.com."""
    home = _home(monkeypatch)
    _write_config(home, base_url=GW)
    _write_pool(home, OPAQUE)
    from aro_cli.auth import get_codex_auth_status

    status = get_codex_auth_status()

    assert status["api_key"] == OPAQUE
    assert status["base_url"] == GW


def test_setup_flow_status_carries_a_pool_row_own_gateway_url(monkeypatch):
    home = _home(monkeypatch)
    _write_config(home)
    _write_pool(home, OPAQUE, row_base=OTHER_GW)
    from aro_cli.auth import get_codex_auth_status

    assert get_codex_auth_status()["base_url"] == OTHER_GW


def test_model_setup_flow_catalog_goes_to_the_pool_entry_gateway(monkeypatch, picker_http):
    """``hermes model`` → OpenAI Codex with a pooled gateway key: the model list is fetched from
    the gateway that key routes to, not chatgpt.com."""
    home = _home(monkeypatch)
    _write_config(home, base_url=GW)
    _write_pool(home, OPAQUE)
    monkeypatch.setattr("builtins.input", lambda prompt="": "1")  # reuse existing credentials
    confirm = {}
    monkeypatch.setattr("aro_cli.auth._prompt_model_selection", lambda *a, **kw: confirm.update(kw))
    from aro_cli.model_setup_flows import _model_flow_openai_codex

    _model_flow_openai_codex({}, current_model="gpt-5.5")

    assert _authorized_hosts(picker_http) == {"codex-gw.example"}
    # The confirm guards see the key together with its own route, not the chatgpt.com default.
    assert (confirm["confirm_api_key"], confirm["confirm_base_url"]) == (OPAQUE, GW)


def test_cli_default_model_swap_asks_the_session_route(monkeypatch, picker_http):
    """The CLI's untouched-default swap queries the catalog with the session's own
    ``(api_key, base_url)`` route, even when the process env names another gateway."""
    from types import MethodType

    from aro_cli.cli_model_switch_mixin import CLIModelSwitchMixin

    monkeypatch.setenv("HERMES_CODEX_BASE_URL", OTHER_GW)
    cli = SimpleNamespace(model="", api_key=JWT, base_url=GW, _model_is_default=True,
                          _console_print=lambda *a, **kw: None)
    cli._normalize_model_for_provider = MethodType(CLIModelSwitchMixin._normalize_model_for_provider, cli)

    cli._normalize_model_for_provider("openai-codex")

    assert _authorized_hosts(picker_http) == {"codex-gw.example"}


def test_picker_direct_openai_positive_control(monkeypatch, picker_http):
    """No gateway anywhere: a ChatGPT OAuth JWT is still sent to api.openai.com (allowed)."""
    home = _home(monkeypatch)
    _write_config(home)
    _write_singleton(home, JWT)
    from aro_cli.models import _codex_catalog

    _codex_catalog("openai-codex", force_refresh=True)

    assert _authorized_hosts(picker_http) == {"api.openai.com"}


@pytest.mark.parametrize("suffix", ["", "/"])
def test_full_picker_discovers_codex_models_with_pinned_canonical_url(monkeypatch, suffix):
    """A saved canonical URL must not bypass account discovery via the relay-only API-key path."""
    import httpx

    from aro_cli.inventory import build_model_options_payload, load_picker_context

    home = _home(monkeypatch)
    _write_config(home, base_url=OPENAI + suffix)
    _write_singleton(home, JWT)
    tokens_before = json.loads((home / "auth.json").read_bytes())["providers"]["openai-codex"]["tokens"]
    config_before = (home / "config.yaml").read_bytes()
    discovered = "gpt-6-astra"
    seen = []

    def catalog_get(url, headers=None, **kwargs):
        seen.append((url, headers))
        return SimpleNamespace(status_code=200, json=lambda: {
            "models": [{"slug": discovered, "visibility": "list", "priority": 0}],
        })

    monkeypatch.setattr(httpx, "get", catalog_get)
    # Unrelated metadata sources stay offline; config, auth, discovery, cache and picker are real.
    monkeypatch.setattr("agent.models_dev.fetch_models_dev", lambda: {})
    monkeypatch.setattr("aro_cli.models.get_curated_nous_model_ids", lambda: [])
    monkeypatch.setattr("aro_cli.models.fetch_ollama_cloud_models", lambda **kw: [])
    monkeypatch.setattr("aro_cli.models_pricing.get_pricing_for_provider", lambda *a, **kw: {})

    payload = build_model_options_payload(load_picker_context(), refresh=True)
    row = next(p for p in payload["providers"] if p["slug"] == "openai-codex")
    assert discovered in row["models"]
    assert seen
    assert all(urlparse(url).hostname == "api.openai.com" for url, _ in seen)
    assert all(headers["Authorization"] == f"Bearer {JWT}" for _, headers in seen)
    assert json.loads((home / "auth.json").read_bytes())["providers"]["openai-codex"]["tokens"] == tokens_before
    assert (home / "config.yaml").read_bytes() == config_before


def test_picker_refuses_opaque_key_aimed_at_openai(picker_http):
    """Defense in depth: a non-JWT key composed with api.openai.com is never sent there."""
    from aro_cli.codex_models import get_codex_model_ids

    get_codex_model_ids(access_token=OPAQUE, base_url=OPENAI)

    assert picker_http == []


# ── context probe (every chat turn without model.context_length) ───────────────────────────


@pytest.fixture
def probe_http(monkeypatch):
    from agent import model_metadata as mm
    seen = []
    monkeypatch.setattr(mm.model_metadata_http, "get", _catalog_recorder(seen))
    monkeypatch.setattr(mm, "_codex_oauth_context_cache", {})
    return seen


@pytest.mark.parametrize("key", [OPAQUE, JWT], ids=["opaque", "jwt"])
def test_context_probe_asks_the_gateway_with_its_own_key(probe_http, key):
    """The route's base is bound to its key: a gateway key (opaque or JWT) probes that gateway's
    catalog, never api.openai.com."""
    from agent import model_metadata as mm

    live, fresh = mm._fetch_codex_oauth_context_lengths_with_source(key, base_url=GW)

    assert _authorized_hosts(probe_http) == {"codex-gw.example"}
    assert fresh and live.get("gpt-5.5") == 272000


def test_context_probe_refuses_opaque_key_on_the_openai_default(probe_http):
    from agent import model_metadata as mm

    assert mm._fetch_codex_oauth_context_lengths_with_source(OPAQUE, base_url="") == ({}, False)
    assert probe_http == []


def test_context_probe_direct_openai_positive_control(probe_http):
    from agent import model_metadata as mm

    mm._fetch_codex_oauth_context_lengths_with_source(JWT, base_url=OPENAI)

    assert _authorized_hosts(probe_http) == {"api.openai.com"}


# ── auxiliary Codex client (pool-selected credential) ───────────────────────


def test_aux_codex_client_binds_pool_key_to_model_base_url_gateway(monkeypatch):
    home = _home(monkeypatch)
    _write_config(home, base_url=GW)
    _write_pool(home, OPAQUE)
    from agent import auxiliary_client as aux

    token, base_url = aux._resolve_codex_credential_and_base()

    assert (token, base_url) == (OPAQUE, GW)


def test_aux_codex_client_singleton_positive_control(monkeypatch):
    home = _home(monkeypatch)
    _write_config(home)
    _write_singleton(home, JWT)
    from agent import auxiliary_client as aux

    assert aux._resolve_codex_credential_and_base() == (JWT, OPENAI)


def test_route_fallback_reads_the_profile_scoped_override_not_a_sibling_process_env(monkeypatch):
    """If route resolution itself fails, the fallback still honours only the routed profile's
    ``HERMES_CODEX_BASE_URL`` — never a multiplexed sibling's process env."""
    from agent import secret_scope
    from agent.secret_scope import reset_secret_scope, set_secret_scope
    from aro_cli import runtime_provider
    from aro_cli.auth_codex import _codex_pool_route_base_url

    def _boom(*_a, **_kw):
        raise RuntimeError("route resolution failed")

    monkeypatch.setattr(runtime_provider, "_pool_entry_mode_and_url", _boom)
    monkeypatch.setattr(secret_scope, "_MULTIPLEX_ACTIVE", True)
    monkeypatch.setenv("HERMES_CODEX_BASE_URL", OTHER_GW)
    for scope, expected in [({}, GW), ({"HERMES_CODEX_BASE_URL": OTHER_GW + "/"}, OTHER_GW)]:
        token = set_secret_scope(scope)
        try:
            assert _codex_pool_route_base_url(GW) == expected
        finally:
            reset_secret_scope(token)
