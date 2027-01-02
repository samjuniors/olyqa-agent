import base64
import json
from unittest.mock import patch

from aro_cli.codex_models import get_codex_model_ids


def _codex_jwt(subject: str) -> str:
    """JWT-shaped test stand-in: the live catalog path gates on the token parsing as a JWT
    (a custom base's gateway key must stay off OpenAI, #121486)."""
    enc = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    header = enc(b'{"alg":"RS256"}')
    payload = enc(json.dumps({"sub": subject}).encode())
    return f"{header}.{payload}.test-signature"


# dummy fixture value (not a real credential): a gateway pool key is opaque, never a JWT
_GATEWAY_POOL_KEY = "dummy-gateway-pool-key"


def test_picker_synthesizes_900k_variants_for_verified_slugs():
    """Every live-verified large-context slug gets an explicit ``-900k``
    picker variant directly after its base entry; slugs that genuinely
    enforce 272K (gpt-5.5, gpt-5.4-mini) never get one. Base slugs stay
    in the list as the cheaper 272K default."""
    model_ids = get_codex_model_ids()  # offline curated path

    for base in ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.4"):
        assert base in model_ids
        assert f"{base}-900k" in model_ids
        assert model_ids.index(f"{base}-900k") == model_ids.index(base) + 1

    assert "gpt-5.5-900k" not in model_ids
    assert "gpt-5.4-mini-900k" not in model_ids
    assert "gpt-5.3-codex-900k" not in model_ids


def test_picker_never_synthesizes_900k_for_pro_or_unknown_slugs():
    """Eligibility is an exact predicate, not a family-prefix match:
    ``-pro`` slugs are not routable on Codex OAuth (backend 400s them) and
    unknown future descendants were never probed — neither may gain a
    synthetic ``-900k`` entry (#92797 review)."""
    from aro_cli.codex_models import _add_context_variants

    out = _add_context_variants(["gpt-5.6-sol-pro", "gpt-5.6-nova"])
    assert "gpt-5.6-sol-pro-900k" not in out
    assert "gpt-5.6-nova-900k" not in out


def test_catalog_identity_stays_stable_for_rotation_but_changes_with_route(monkeypatch):
    from aro_cli import auth, codex_models
    import agent.credential_pool as pool

    credentials = {"api_key": "first-token", "base_url": "https://first.example/codex/"}
    monkeypatch.setattr(auth, "resolve_codex_runtime_credentials", lambda **_: dict(credentials))
    monkeypatch.setattr(auth, "_codex_access_token_is_expiring", lambda *_: False)
    monkeypatch.setattr(pool, "_codex_principal_identity", lambda _: ("account", "subject"))
    first = codex_models.codex_catalog_credential_identity()
    credentials["api_key"] = "rotated-token"
    credentials["base_url"] = "https://first.example/codex"
    assert codex_models.codex_catalog_credential_identity() == first
    credentials["base_url"] = "https://second.example/codex"
    assert codex_models.codex_catalog_credential_identity() != first










def test_model_command_prompts_to_reuse_or_reauthenticate_codex_session(monkeypatch, capsys):
    from aro_cli.model_setup_flows import _model_flow_openai_codex

    captured = {"login_calls": 0}
    choices = iter(["2"])

    monkeypatch.setattr("builtins.input", lambda prompt="": next(choices))
    monkeypatch.setattr(
        "aro_cli.auth.get_codex_auth_status",
        lambda: {"logged_in": True, "source": "hermes-auth-store"},
    )
    monkeypatch.setattr(
        "aro_cli.auth.resolve_codex_runtime_credentials",
        lambda *args, **kwargs: {"api_key": "fresh-codex-token"},
    )

    def _fake_login(*args, force_new_login=False, **kwargs):
        captured["login_calls"] += 1
        captured["force_new_login"] = force_new_login

    monkeypatch.setattr("aro_cli.auth._login_openai_codex", _fake_login)
    monkeypatch.setattr(
        "aro_cli.codex_models.get_codex_model_ids",
        lambda access_token=None, **_kw: ["gpt-5.4", "gpt-5.5"],
    )
    monkeypatch.setattr(
        "aro_cli.auth._prompt_model_selection",
        lambda model_ids, current_model="", **_kwargs: None,
    )

    _model_flow_openai_codex({}, current_model="gpt-5.4")

    assert captured["login_calls"] == 1
    assert captured["force_new_login"] is True


# ── Tests for _normalize_model_for_provider ──────────────────────────


def _make_cli(model="anthropic/claude-opus-4.6", **kwargs):
    """Create a HermesCLI with minimal mocking."""
    import cli as _cli_mod
    from cli import HermesCLI

    _clean_config = {
        "model": {
            "default": "anthropic/claude-opus-4.6",
            "base_url": "https://openrouter.ai/api/v1",
            "provider": "auto",
        },
        "display": {"compact": False, "tool_progress": "all", "resume_display": "full"},
        "agent": {},
        "terminal": {"env_type": "local"},
    }
    clean_env = {"LLM_MODEL": "", "HERMES_MAX_ITERATIONS": ""}
    with (
        patch("cli.get_tool_definitions", return_value=[]),
        patch.dict("os.environ", clean_env, clear=False),
        patch.dict(_cli_mod.__dict__, {"CLI_CONFIG": _clean_config}),
    ):
        cli = HermesCLI(model=model, **kwargs)
    return cli


class TestNormalizeModelForProvider:
    """_normalize_model_for_provider() trusts user-selected models.

    Only two things happen:
    1. Provider prefixes are stripped (API needs bare slugs)
    2. The *untouched default* model is swapped for a Codex model
    Everything else passes through — the API is the judge.
    """

    def test_non_codex_provider_is_noop(self):
        cli = _make_cli(model="gpt-5.4")
        changed = cli._normalize_model_for_provider("openrouter")
        assert changed is False
        assert cli.model == "gpt-5.4"


    def test_opencode_zen_claude_sets_messages_mode(self):
        cli = _make_cli(model="opencode-zen/claude-sonnet-4-6")
        cli.api_mode = "chat_completions"
        changed = cli._normalize_model_for_provider("opencode-zen")
        assert changed is True
        assert cli.model == "claude-sonnet-4-6"
        assert cli.api_mode == "anthropic_messages"

    def test_default_model_replaced(self):
        """No model configured (empty default) gets swapped for codex."""
        import cli as _cli_mod
        _clean_config = {
            "model": {
                "default": "",
                "base_url": "",
                "provider": "auto",
            },
            "display": {"compact": False, "tool_progress": "all", "resume_display": "full"},
            "agent": {},
            "terminal": {"env_type": "local"},
        }
        # Don't pass model= so _model_is_default is True
        with (
            patch("cli.get_tool_definitions", return_value=[]),
            patch.dict("os.environ", {"LLM_MODEL": "", "HERMES_MAX_ITERATIONS": ""}, clear=False),
            patch.dict(_cli_mod.__dict__, {"CLI_CONFIG": _clean_config}),
        ):
            from cli import HermesCLI
            cli = HermesCLI()

        assert cli._model_is_default is True
        with patch(
            "aro_cli.codex_models.get_codex_model_ids",
            return_value=["gpt-5.5", "gpt-5.4"],
        ):
            changed = cli._normalize_model_for_provider("openai-codex")
        assert changed is True
        # Uses first from available list
        assert cli.model == "gpt-5.5"


def _catalog(seen_urls):
    """What GET /v1/models answers a ChatGPT plan sign-in; ``visibility`` other than ``list`` is not offered."""

    class _Resp:
        status_code = 200

        def json(self):
            return {"models": [
                {"slug": "gpt-6-sol", "display_name": "GPT-6 Sol", "visibility": "list", "context_window": 272000},
                {"slug": "gpt-5.5", "display_name": "GPT-5.5", "visibility": "list", "context_window": 272000},
                {"slug": "gpt-internal", "display_name": "Internal", "visibility": "hide"}]}

    def get(url, headers=None, timeout=None, verify=None):
        seen_urls.append(url)
        return _Resp()

    return get


def test_live_catalog_is_offered_as_openai_lists_it(monkeypatch):
    """The picker and the context probe ask the public API once each, and offer exactly the listed
    models in OpenAI's order: nothing is invented that this account may not use."""
    import sys

    from agent import model_metadata
    from aro_cli import codex_models

    seen_urls = []
    get = _catalog(seen_urls)
    monkeypatch.setitem(sys.modules, "httpx", type("_FakeHttpx", (), {"get": staticmethod(get)}))
    assert get_codex_model_ids(access_token=_codex_jwt("acct")) == ["gpt-6-sol", "gpt-6-sol-900k", "gpt-5.5"]
    monkeypatch.setattr(model_metadata.model_metadata_http, "get", get)
    monkeypatch.setattr(model_metadata, "_codex_oauth_context_cache", {})
    live, fresh = model_metadata._fetch_codex_oauth_context_lengths_with_source(_codex_jwt("acct"))
    assert fresh and live["gpt-6-sol"] == 272000
    assert seen_urls == ["https://api.openai.com/v1/models"] * 2

    monkeypatch.setattr(codex_models, "_fetch_models_from_api", lambda _token, **_kw: [])
    assert "gpt-6-astra" not in get_codex_model_ids(access_token="stale-token")  # account-gated: live list only


def test_gateway_key_is_never_sent_to_the_direct_catalog(monkeypatch):
    """A ``HERMES_CODEX_BASE_URL`` gateway's key is not a ChatGPT token; the picker must not
    send it to OpenAI (a service it does not belong to, #121486). Discovery declines
    and falls back to the offline sources instead of firing a doomed request."""
    import sys
    from aro_cli import codex_models

    calls = {"n": 0}

    def _count(_url, **_kwargs):
        calls["n"] += 1
        raise RuntimeError("a gateway key must not reach any catalog endpoint")

    monkeypatch.setitem(sys.modules, "httpx", type("_FakeHttpx", (), {"get": staticmethod(_count)}))
    assert codex_models._fetch_models_from_api(access_token=_GATEWAY_POOL_KEY) == []
    assert calls["n"] == 0


def test_picker_catalog_honours_the_custom_codex_base(monkeypatch):
    """With ``HERMES_CODEX_BASE_URL`` set, the picker's live discovery probes the gateway's
    own ``/models``, not the built-in OpenAI host (#121486)."""
    import sys
    from urllib.parse import urlparse

    from aro_cli import codex_models

    seen_urls = []
    get = _catalog(seen_urls)
    monkeypatch.setitem(sys.modules, "httpx", type("_FakeHttpx", (), {"get": staticmethod(get)}))
    monkeypatch.setenv("HERMES_CODEX_BASE_URL", "https://codex-gw.example/v1")

    assert "gpt-6-sol" in codex_models._fetch_models_from_api(access_token=_codex_jwt("acct"))
    assert seen_urls, "discovery must still run for a JWT credential"
    for url in seen_urls:
        parsed = urlparse(url)
        assert parsed.netloc == "codex-gw.example" and parsed.path == "/v1/models"
