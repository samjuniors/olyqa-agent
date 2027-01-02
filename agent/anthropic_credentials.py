"""Anthropic credential resolution: API keys only.

Anthropic doesn't permit other apps to offer a Claude plan (Free, Pro, Max) login, to store one, or to
route requests through it (https://code.claude.com/docs/en/legal-and-compliance). Plan tokens are
therefore never resolved here, and ``build_anthropic_client`` refuses one that arrives another way.
"""

import logging
from typing import Any, Optional
from urllib.parse import urlparse

from agent.secret_scope import get_secret as _get_secret

logger = logging.getLogger(__name__)

CLAUDE_PLAN_NOT_SUPPORTED = (
    "OLYQA can't use a Claude plan sign-in (Pro or Max): Anthropic only allows those in its own apps. "
    "Add an Anthropic API key instead: run `olyqa auth add anthropic`, or get one at "
    "https://platform.claude.com/settings/keys"
)


class ClaudePlanTokenError(ValueError):
    """A Claude plan token reached a route to Anthropic."""

    def __init__(self) -> None:
        super().__init__(CLAUDE_PLAN_NOT_SUPPORTED)


def is_claude_plan_token(key: Any) -> bool:
    """True for Claude plan access and setup tokens (sk-ant-oat) and refresh tokens (sk-ant-ort)."""
    return isinstance(key, str) and key.startswith(("sk-ant-oat", "sk-ant-ort"))


def route_uses_claude_plan(base_url: Any, credential: Any) -> bool:
    """True when *credential* is a plan token bound for Anthropic itself (an empty base_url is the native
    default). Third-party Anthropic-protocol hosts have their own key shapes, so they never match.
    A callable credential (``key_cmd``) is materialized once; it caches, and a mint failure is left to
    the request itself."""
    text = str(base_url or "").strip()
    if text and (urlparse(text).hostname or "").lower().rstrip(".") != "api.anthropic.com":
        return False
    if callable(credential) and not isinstance(credential, str):
        try:
            credential = credential()
        except Exception:  # noqa: BLE001 — classification must never raise
            return False
    return is_claude_plan_token(credential)


def _available_anthropic_token(token: str, model: Optional[str]) -> Optional[str]:
    """Return *token* unless the pool holds an active cooldown for it on *model*.

    Only model-aware callers (the API-call paths) are gated: diagnostics that
    resolve a token without a model (model discovery) keep it.
    """
    if not model:
        return token
    try:
        from agent.credential_pool import load_pool
        if load_pool("anthropic").token_is_blocked(token, model=model):
            return None
    except Exception:
        # Credential discovery must remain available when the pool store is
        # unavailable or malformed.
        logger.debug("Failed to check Anthropic model cooldown", exc_info=True)
    return token


def resolve_anthropic_token(*, model: Optional[str] = None) -> Optional[str]:
    """The API key from ``ANTHROPIC_TOKEN`` or ``ANTHROPIC_API_KEY`` (profile-scoped), else None.

    With *model*, a key the credential pool has benched for that model resolves to ``None``
    instead of being handed straight back to the caller that just saw it rate-limited."""
    for name in ("ANTHROPIC_TOKEN", "ANTHROPIC_API_KEY"):
        key = (_get_secret(name, "") or "").strip()
        if key and not is_claude_plan_token(key):
            return _available_anthropic_token(key, model)
    return None
