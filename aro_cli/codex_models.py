"""Models a ChatGPT plan sign-in may use: asked from OpenAI, with a built-in list as fallback."""

from __future__ import annotations

import logging
from typing import List, Optional

from aro_cli.route_identity import normalize_route_base_url

logger = logging.getLogger(__name__)


# Shown until OpenAI answers with the account's own list (first run, offline). Account-gated models
# (Astra) are left out: only the live list may offer them.
DEFAULT_CODEX_MODELS: List[str] = [
    "gpt-6-sol", "gpt-6-luna", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.5", "gpt-5.4-mini", "gpt-5.4"]


def _dedupe(model_ids) -> List[str]:
    """Order-preserving dedupe."""
    return list(dict.fromkeys(model_ids))


def _add_context_variants(model_ids: List[str]) -> List[str]:
    """Insert ``<slug>-900k`` large-context picker variants after eligible base slugs.

    Base slugs keep the cheaper advertised 272K limit; the variant opts into the large window.
    The suffix is Hermes-side only — stripped before the id hits the wire (agent/transports/codex.py,
    agent/auxiliary_client.py).
    """
    from agent.model_metadata import CODEX_CONTEXT_VARIANT_SUFFIX, has_codex_context_variant

    out: List[str] = []
    present = set(model_ids)
    for model_id in model_ids:
        out.append(model_id)
        variant = model_id + CODEX_CONTEXT_VARIANT_SUFFIX
        if variant in present or variant in out:
            continue
        if has_codex_context_variant(model_id):
            out.append(variant)
    return out


def codex_catalog_credential_identity() -> str:
    """Identity of the credential live discovery would use right now, for the catalog cache key.

    Access/refresh tokens rotate in place while the account-scoped catalog stays authoritative for
    the same ChatGPT principal and route, so the key includes the principal and resolved base URL,
    not the rotating token. An expired token is its own state (per route): ``_codex_catalog`` serves
    the static fallback for it, and that fallback must not outlive the refresh under the healthy
    principal's key. Opaque non-JWT tokens
    fall back to the token itself (the caller hashes every part before anything is persisted).
    """
    from aro_cli.auth import _codex_access_token_is_expiring, resolve_codex_runtime_credentials

    try:
        creds = resolve_codex_runtime_credentials(read_only=True)
        token = str(creds.get("api_key") or "")
        route = normalize_route_base_url(str(creds.get("base_url") or "").strip())
    except Exception:  # AuthError (no/exhausted creds) or the pytest seat belt: no live catalog either way
        token = ""
    if not token:
        return "missing"
    if _codex_access_token_is_expiring(token, 0):
        return "expired\n" + route
    from agent.credential_pool import _codex_principal_identity

    principal = _codex_principal_identity(token)
    return ("/".join(principal) if principal else token) + "\n" + route


def _listed_slugs(entries: object) -> List[str]:
    """Slugs OpenAI wants listed for this account, in its order."""
    return _dedupe(
        item["slug"].strip() for item in entries
        if isinstance(item, dict) and isinstance(item.get("slug"), str) and item["slug"].strip()
        and item.get("visibility", "list") == "list")


def _fetch_models_from_api(access_token: str, base_url: Optional[str] = None) -> List[str]:
    """The account's models from OpenAI, or [] when it gives no answer.

    ``base_url`` is the host the credential is routed to (resolved together with it); the
    catalog is fetched there, never from a host the credential does not belong to (#121486).
    """
    try:
        from agent.model_metadata import _codex_catalog_probe_allowed
        from aro_cli.auth_codex import _codex_base_url
        catalog_base = (base_url or "").strip().rstrip("/") or _codex_base_url()
        if not _codex_catalog_probe_allowed(access_token, catalog_base):
            return []
        import httpx
        headers = {"Authorization": f"Bearer {access_token}"}
        from agent.model_metadata import fetch_codex_catalog_entries
        entries, _status = fetch_codex_catalog_entries(
            lambda url: httpx.get(url, headers=headers, timeout=10), base_url=catalog_base)
    except Exception as exc:
        logger.debug("Failed to fetch Codex models from API: %s", exc)
        return []

    return _add_context_variants(_listed_slugs(entries))


def get_codex_model_ids(access_token: Optional[str] = None, base_url: Optional[str] = None) -> List[str]:
    """Available model IDs: live answer (if token), else the built-in list.

    Pass the ``base_url`` resolved together with ``access_token`` (runtime/pool route) so live
    discovery asks the credential's own host. Without a live answer the result is
    ``CuratedFallbackModels``: a cache placeholder that never replaces a verified catalog, since
    account-gated models are absent from it."""
    if access_token:
        api_models = _fetch_models_from_api(access_token, base_url=base_url)
        if api_models:
            return api_models
    # Late: models_catalog_static builds its codex table from this module at import time.
    from aro_cli.models_catalog_static import CuratedFallbackModels

    return CuratedFallbackModels(_add_context_variants(DEFAULT_CODEX_MODELS))
