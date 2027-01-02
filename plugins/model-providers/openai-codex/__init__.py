"""ChatGPT plan (Responses API) provider profile."""

from providers import register_provider
from providers.base import ProviderProfile

# https://developers.openai.com/siwc/token-sharing-open-source/errors-and-recovery
_NOT_ALLOWED_CODES = ("subscription_sharing_user_not_eligible", "subscription_sharing_route_not_supported")


def _classify(_error, *, status_code=None, error_code="", message="", body=None, model=""):
    code = (error_code or "").lower()
    if code == "subscription_sharing_usage_limit_exceeded":
        # The plan's own limit: waiting a few seconds cannot lift it, another sign-in or model can.
        return {"reason": "rate_limit", "retryable": False, "should_rotate_credential": True, "should_fallback": True}
    if code in _NOT_ALLOWED_CODES or code.startswith("chatpass_v2_"):
        # Signing in again cannot change what this account may do.
        return {"reason": "auth_permanent", "should_rotate_credential": True, "should_fallback": True}
    if code in ("subscription_sharing_usage_unavailable", "subscription_sharing_user_unavailable"):
        return {"reason": "overloaded", "retryable": True}
    return None


register_provider(ProviderProfile(
    name="openai-codex", aliases=("codex", "openai_codex"), api_mode="codex_responses",
    env_vars=(),  # OAuth external — no API key
    base_url="https://api.openai.com/v1", auth_type="oauth_external",
    classify_api_error=_classify,
))
