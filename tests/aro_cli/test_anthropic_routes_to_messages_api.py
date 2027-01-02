"""Every runtime branch that resolves an Anthropic endpoint must use the native ``/v1/messages``
endpoint, never the OpenAI-compat ``/chat/completions`` shim (#32243).

Host-shape coverage for the URL helper lives in test_detect_api_mode_for_url.py::TestDirectAnthropicHost.
"""

from __future__ import annotations

from aro_cli import runtime_provider as rp


class TestExplicitRuntimeForAnthropic:
    """``_resolve_explicit_runtime`` with provider='anthropic' must
    always return ``api_mode='anthropic_messages'`` regardless of
    base_url shape or stale persisted ``model.api_mode`` values.

    Exercised whenever the user (or a Hermes subcommand) passes an
    explicit ``--api-key`` / ``--base-url`` override to the runtime
    resolver.
    """

    def test_explicit_args_route_to_messages_api(self):
        result = rp._resolve_explicit_runtime(
            provider="anthropic",
            requested_provider="anthropic",
            model_cfg={},
            explicit_api_key="sk-ant-api03-foo",
            explicit_base_url="https://api.anthropic.com",
        )
        assert result is not None
        assert result["api_mode"] == "anthropic_messages"
        assert result["provider"] == "anthropic"
        assert result["base_url"] == "https://api.anthropic.com"


    def test_no_explicit_args_returns_none(self):
        # Guard the gating contract — _resolve_explicit_runtime only
        # fires when an explicit override is present; without one it
        # must return None so the caller falls through to the pool /
        # top-level anthropic branch.
        assert (
            rp._resolve_explicit_runtime(
                provider="anthropic",
                requested_provider="anthropic",
                model_cfg={"provider": "anthropic"},
            )
            is None
        )


class TestPoolEntryForAnthropic:
    """A key added via ``olyqa auth add anthropic`` resolves through the pool branch."""

    def test_pool_entry_routes_to_messages_api(self):
        class _Entry:
            access_token = "sk-ant-api03-pool"
            runtime_api_key = "sk-ant-api03-pool"
            source = "manual"
            base_url = "https://api.anthropic.com"

        resolved = rp._resolve_runtime_from_pool_entry(
            provider="anthropic",
            entry=_Entry(),
            requested_provider="anthropic",
            model_cfg={"provider": "anthropic"},
        )

        assert resolved["provider"] == "anthropic"
        assert resolved["api_mode"] == "anthropic_messages"
        assert resolved["base_url"] == "https://api.anthropic.com"

    def test_stale_chat_completions_api_mode_in_config_is_ignored(self):
        # Same regression as the explicit-runtime test above, but on
        # the pool path: a stale persisted chat_completions api_mode
        # must NOT override the provider-pin.
        class _Entry:
            access_token = "sk-ant-api03-pool"
            runtime_api_key = "sk-ant-api03-pool"
            source = "manual"
            base_url = "https://api.anthropic.com"

        resolved = rp._resolve_runtime_from_pool_entry(
            provider="anthropic",
            entry=_Entry(),
            requested_provider="anthropic",
            model_cfg={
                "provider": "anthropic",
                "api_mode": "chat_completions",
            },
        )

        assert resolved["api_mode"] == "anthropic_messages"


class TestCustomProviderUrlFallback:
    """The detector fix's actual reachable path: a user-defined
    ``providers:`` / ``custom_providers:`` entry whose ``api`` URL
    points at ``api.anthropic.com``, with no explicit ``api_mode`` /
    ``transport`` field.

    Without it the request lands on the OpenAI-compat shim.
    """

    def test_url_fallback_picks_messages_api(self, monkeypatch):
        class _Entry:
            access_token = "sk-ant-api03-custom-pool"
            runtime_api_key = "sk-ant-api03-custom-pool"
            source = "custom-pool"

        class _Pool:
            def has_credentials(self):
                return True

            def select(self, **_kwargs):
                return _Entry()

        monkeypatch.setattr(rp, "custom_provider_pool_key_candidates", lambda *a, **k: ["custom:my-claude"])
        monkeypatch.setattr(rp, "load_pool", lambda key: _Pool())

        resolved = rp._try_resolve_from_custom_pool(
            "https://api.anthropic.com",
            "custom",
        )

        assert resolved is not None
        assert resolved["api_mode"] == "anthropic_messages"

