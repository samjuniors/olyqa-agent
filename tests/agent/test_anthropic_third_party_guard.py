"""Third-party Anthropic-compatible providers must never be given the user's Anthropic credential."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from run_agent import AIAgent

_ANTHROPIC_KEY = "sk-ant-api03-example-1234567890abcdef"

@pytest.fixture
def agent():
    """Minimal AIAgent construction, skipping tool discovery."""
    with (
        patch("model_tools.get_tool_definitions", return_value=[]),
        patch("model_tools.check_toolset_requirements", return_value={}),
        patch("agent.process_bootstrap.OpenAI"),
    ):
        a = AIAgent(
            api_key="test-key-1234567890",
            base_url="https://openrouter.ai/api/v1",
            quiet_mode=True,
            skip_context_files=True,
            skip_memory=True,
        )
        a.client = MagicMock()
        return a

class TestCredentialRefresh:
    def test_third_party_provider_refresh_is_noop(self, agent):
        """Refresh is skipped when provider != anthropic."""
        agent.api_mode = "anthropic_messages"
        agent.provider = "minimax"          # ← third-party
        agent._anthropic_api_key = "***"
        agent._anthropic_client = MagicMock()

        with (
            patch("agent.anthropic_credentials.resolve_anthropic_token",
                  return_value=_ANTHROPIC_KEY),
            patch("agent.anthropic_adapter.build_anthropic_client",
                  return_value=MagicMock()),
        ):
            result = agent._try_refresh_anthropic_client_credentials()

        # The function short-circuits on non-anthropic providers.
        assert result is False

    @pytest.mark.parametrize("base_url", [
        "https://llmbox.bytedance.net",
        "http://127.0.0.1:8080/anthropic.com",  # substring spoof: the host is still foreign
        "https://llmbox.bytedance.net/anthropic",  # accepted proxy shape, but holds a custom key
    ])
    def test_third_party_endpoint_skips_refresh(self, agent, base_url):
        """provider == 'anthropic' on a third-party endpoint must not refresh: the refresh
        would swap in native Anthropic credentials the endpoint was never given."""
        agent.api_mode = "anthropic_messages"
        agent.provider = "anthropic"
        agent._anthropic_api_key = "custom-api-key"
        agent._anthropic_base_url = base_url
        agent._anthropic_client = MagicMock()

        with (
            patch("agent.anthropic_credentials.resolve_anthropic_token",
                  return_value=_ANTHROPIC_KEY),
            patch("agent.anthropic_adapter.build_anthropic_client",
                  return_value=MagicMock()),
        ):
            result = agent._try_refresh_anthropic_client_credentials()

        assert result is False
        assert agent._anthropic_api_key == "custom-api-key"

    @pytest.mark.parametrize("base_url", [
        "https://api.claude.com",
        "https://llm.corp.example/anthropic",
    ])
    def test_accepted_native_proxy_picks_up_a_replaced_key(self, agent, base_url):
        """Hosts the resolver accepts as native Anthropic already hold the Anthropic key, so a
        key the user just replaced must be picked up (401 with no recovery otherwise)."""
        old, new = "sk-ant-api03-old-token-aaaaaaaa", "sk-ant-api03-new-token-bbbbbbbb"
        agent.api_mode = "anthropic_messages"
        agent.provider = "anthropic"
        agent._anthropic_api_key = old
        agent._anthropic_base_url = base_url
        agent._anthropic_client = MagicMock()

        with (
            patch("agent.anthropic_credentials.resolve_anthropic_token", return_value=new),
            patch("agent.anthropic_adapter.build_anthropic_client", return_value=MagicMock()),
        ):
            result = agent._try_refresh_anthropic_client_credentials()

        assert result is True
        assert agent._anthropic_api_key == new

class TestConstruction:
    def test_minimax_init_ignores_the_anthropic_credential(self):
        with (
            patch("model_tools.get_tool_definitions", return_value=[]),
            patch("model_tools.check_toolset_requirements", return_value={}),
            patch("agent.anthropic_adapter.build_anthropic_client",
                  return_value=MagicMock()),
            # Simulate a stale ANTHROPIC_TOKEN in the env — the init code
            # MUST NOT fall back to it when provider != anthropic.
            patch("agent.anthropic_credentials.resolve_anthropic_token",
                  return_value=_ANTHROPIC_KEY),
        ):
            agent = AIAgent(
                api_key="minimax-key-1234",
                base_url="https://api.minimax.io/anthropic",
                provider="minimax",
                api_mode="anthropic_messages",
                model="claude-sonnet-4-6",
                quiet_mode=True,
                skip_context_files=True,
                skip_memory=True,
            )

        # The effective key should be the explicit minimax-key, not the
        # stale Anthropic credential.
        assert agent._anthropic_api_key == "minimax-key-1234"
