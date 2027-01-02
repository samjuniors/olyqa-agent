"""Billing guidance for an Anthropic API key points at Anthropic's own billing page."""
from __future__ import annotations

from agent.conversation_loop import _billing_or_entitlement_message


def test_anthropic_api_key_guidance_never_mentions_a_claude_subscription():
    msg = _billing_or_entitlement_message(
        capability="model access",
        provider="anthropic",
        base_url="https://api.anthropic.com",
        model="claude-opus-4-7",
    )
    assert "claude.ai" not in msg and "subscription" not in msg.lower()
    assert "console.anthropic.com" in msg or "platform.claude.com" in msg
    assert "/model" in msg
