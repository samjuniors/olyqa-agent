"""Saved ChatGPT sign-in (provider ``openai-codex``): token store, refresh, runtime resolution.

The sign-in itself is ``auth_chatgpt.py``. Tokens live in ~/.olyqa/auth.json; the Codex CLI's own
login in ~/.codex is never read, refreshed or changed.

Split out of ``hermes_cli/auth.py``; origin helpers are imported lazily inside each function
so ``aro_cli.auth.<name>`` patches still intercept (and no import cycle).
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Dict, Iterator, List, Optional, Tuple
from aro_cli.auth_constants import (
    _decode_jwt_claims, AUTH_LOCK_TIMEOUT_SECONDS, AuthError,
    CODEX_ACCESS_TOKEN_REFRESH_SKEW_SECONDS, CODEX_CLI_CLIENT_ID, CODEX_RATE_LIMITED_CODE,
    DEFAULT_CODEX_BASE_URL, OPENAI_OAUTH_TOKEN_URL, OPENAI_OAUTH_USER_AGENT, _codex_err, httpx)
from utils import base_url_host_matches, env_float

if TYPE_CHECKING:  # annotation-only; the runtime import would be a cycle
    from aro_cli.auth import ProviderConfig

# Log-record parity with the origin module (caplog tests pin "aro_cli.auth").
logger = logging.getLogger("aro_cli.auth")

# ``{relogin}`` is filled at raise time with the profile-aware sign-in command: a bare
# ``olyqa auth`` from a named profile re-signs the ROOT store (93889b770da, #114012).
_MISSING_ACCESS_TOKEN_MSG = "The saved ChatGPT sign-in is missing access_token. Run `{relogin}` to re-authenticate."
_MISSING_REFRESH_TOKEN_MSG = "The saved ChatGPT sign-in is missing refresh_token. Run `{relogin}` to re-authenticate."
_NO_CREDENTIALS_MSG = "No ChatGPT sign-in saved. Run `{relogin}` to authenticate."


def _codex_relogin_command() -> str:
    from agent.turn_failure_copy import oauth_relogin_command

    return oauth_relogin_command("openai-codex")


def _parse_retry_after_seconds(headers: Any) -> Optional[int]:
    """Best-effort parse of a ``Retry-After`` header into whole seconds."""
    from agent.retry_utils import parse_retry_after_seconds
    seconds = parse_retry_after_seconds(headers)
    return None if seconds is None else int(seconds)


def _stripped(value: Any) -> str:
    return str(value or "").strip()


def _clear_pool_entry_status(entry: Dict[str, Any]) -> None:
    """Reset a pool entry's cooldown / last-error metadata to healthy."""
    from aro_cli.auth import _POOL_STATUS_FIELDS
    for status_field in _POOL_STATUS_FIELDS:
        entry[status_field] = None


def _codex_access_token_is_expiring(access_token: Any, skew_seconds: int) -> bool:
    exp = _decode_jwt_claims(access_token).get("exp")
    return isinstance(exp, (int, float)) and float(exp) <= (time.time() + max(0, int(skew_seconds)))


def is_codex_cli_client_token(access_token: Any) -> bool:
    """A sign-in older versions made with the Codex CLI's client ID. OpenAI allows other apps only
    under their own registration, so these are dropped and the user signs in again."""
    return _decode_jwt_claims(access_token).get("client_id") == CODEX_CLI_CLIENT_ID


def chatgpt_plan_base_url(base_url: Any) -> str:
    """*base_url*, with ChatGPT's private backend (which older versions saved in config.yaml and in
    sessions) replaced by the public API, the only server plan usage is allowed on."""
    base = _stripped(base_url).rstrip("/")
    return DEFAULT_CODEX_BASE_URL if base_url_host_matches(base, "chatgpt.com") else base


def _codex_base_url() -> str:
    return os.getenv("HERMES_CODEX_BASE_URL", "").strip().rstrip("/") or DEFAULT_CODEX_BASE_URL


def _codex_pool_route_base_url(entry_base_url: Optional[str] = "") -> str:
    """Base URL the chat route sends a pooled Codex credential to — the same rule
    ``runtime_provider._pool_entry_mode_and_url`` applies (``HERMES_CODEX_BASE_URL`` > ``model.base_url``
    while the row still carries the canonical URL > the row's own URL). A pooled gateway key belongs to
    that host only; composing it with the ambient default sends it to OpenAI (#121486)."""
    base = _stripped(entry_base_url).rstrip("/")
    try:
        from aro_cli.config import load_config_readonly
        from aro_cli.runtime_provider import _pool_entry_mode_and_url
        model_cfg = load_config_readonly().get("model")
        return _pool_entry_mode_and_url(
            "openai-codex", None, model_cfg if isinstance(model_cfg, dict) else {}, "", base)[1]
    except Exception:
        logger.debug("Codex pool route base resolution failed", exc_info=True)
        # Profile-scoped override only (never the raw process env: a multiplexed sibling's gateway).
        with suppress(Exception):
            from agent.secret_scope import get_secret_str
            base = _stripped(get_secret_str("HERMES_CODEX_BASE_URL", "")).rstrip("/") or base
        return chatgpt_plan_base_url(base) or DEFAULT_CODEX_BASE_URL


def _codex_runtime_result(
    api_key: str, *, source: str, last_refresh: Optional[str], base_url: Optional[str] = None) -> Dict[str, Any]:
    return {
        "provider": "openai-codex", "base_url": base_url or _codex_base_url(), "api_key": api_key,
        "source": source, "last_refresh": last_refresh, "auth_mode": "chatgpt"}


def _load_auth_store_maybe_locked(lock: bool) -> Dict[str, Any]:
    """Load the auth store, taking the cross-process lock unless the caller already holds it."""
    from aro_cli.auth import _auth_store_lock, _load_auth_store
    if lock:
        with _auth_store_lock():
            return _load_auth_store()
    return _load_auth_store()


def _read_codex_tokens(*, _lock: bool = True) -> Dict[str, Any]:
    """Read Codex OAuth tokens from OLYQA auth store (~/.hermes/auth.json)."""
    from aro_cli.auth import _load_provider_state, _nonempty_str
    auth_store = _load_auth_store_maybe_locked(_lock)
    state = _load_provider_state(auth_store, "openai-codex")
    if not state:
        raise _codex_err(_NO_CREDENTIALS_MSG.format(relogin=_codex_relogin_command()),
                         "codex_auth_missing", relogin=True)
    tokens = state.get("tokens")
    if not isinstance(tokens, dict):
        raise _codex_err(
            f"The saved ChatGPT sign-in is missing its tokens. Run `{_codex_relogin_command()}` to re-authenticate.",
            "codex_auth_invalid_shape", relogin=True)
    if not _nonempty_str(tokens.get("access_token")):
        raise _codex_err(_MISSING_ACCESS_TOKEN_MSG.format(relogin=_codex_relogin_command()),
                         "codex_auth_missing_access_token", relogin=True)
    if not _nonempty_str(tokens.get("refresh_token")):
        raise _codex_err(_MISSING_REFRESH_TOKEN_MSG.format(relogin=_codex_relogin_command()),
                         "codex_auth_missing_refresh_token", relogin=True)
    return {"tokens": tokens, "last_refresh": state.get("last_refresh")}


def _sync_codex_pool_entries(
    auth_store: Dict[str, Any], tokens: Dict[str, str], last_refresh: Optional[str],
    previous_singleton_tokens: Optional[Dict[str, str]] = None) -> None:
    """Mirror a fresh Codex re-auth into the credential_pool OAuth entries.

    ``device_code`` (the singleton-seeded entry from ``olyqa setup`` / the model picker) is always
    synced. ``manual:device_code`` (``olyqa auth add openai-codex``) is synced only when its
    access_token equals the PREVIOUS singleton token — a legacy alias of the singleton; an entry
    with its own token material is an independent account and must be left alone. ``manual:api_key``
    and any other source are independent credentials and are never overwritten by a re-auth.

    See #33000, #39236.
    The original #33538 fix refreshed every ``manual:device_code`` entry unconditionally. That worked when
    ``manual:device_code`` only meant "legacy alias of the singleton", but the same source string is now
    also produced by independent-account additions, and the broad sync silently clobbered distinct accounts
    with the latest-authenticated token pair. The access_token-match check distinguishes the two cases
    without changing the source-string contract.
    """
    access_token = tokens.get("access_token")
    if not access_token:
        return
    refresh_token = tokens.get("refresh_token")
    entries = _pool_entries(auth_store, "openai-codex")
    if entries is None:
        return
    # None/empty prev_at → no manual entry can be an alias (right default for a first-ever save).
    prev_at = (previous_singleton_tokens or {}).get("access_token") or None
    for entry in _codex_pool_dicts(entries):
        source = entry.get("source")
        is_alias = source == "manual:device_code" and bool(
            prev_at and entry.get("access_token") == prev_at)
        if not (source == "device_code" or is_alias):
            continue
        entry["access_token"] = access_token
        if refresh_token:
            entry["refresh_token"] = refresh_token
        if last_refresh:
            entry["last_refresh"] = last_refresh
        _clear_pool_entry_status(entry)


def _save_codex_tokens(
    tokens: Dict[str, str], last_refresh: str = None, label: str = None, *,
    set_active: bool = True, write_through: bool = False,
) -> None:
    """Save Codex OAuth tokens to the auth store the grant was resolved FROM.

    Codex refresh tokens are single-use with rotation-family reuse detection. A profile without its
    own ``providers.openai-codex`` block reads root's grant via the fallback, so a refresh under that
    profile must rotate ROOT's chain — singleton AND ``credential_pool`` entries — or root keeps the
    consumed refresh token, the next process replays it and OpenAI revokes the whole family
    (#87503). Root-only write-back: a profile copy would shadow root and disable the write-through
    on the next refresh (#74339). Mirrors the xAI source-aware save.

    Only a token REFRESH passes ``write_through=True``: a fresh login or import under a profile
    is the profile's own grant and must not overwrite the root account it was borrowing.
    ``set_active=False`` stores credentials for a side tool (image gen) without making Codex the
    active inference provider.
    """
    from aro_cli.auth import (
        _auth_file_path, _load_auth_store, _provider_state_transaction, _same_path,
        _save_auth_store, _store_provider_state, _utc_now_z)
    if last_refresh is None:
        last_refresh = _utc_now_z()
    with _provider_state_transaction("openai-codex") as (auth_store, state, source_path):
        state = dict(state) if state else {}
        # Capture the previous singleton tokens BEFORE overwriting: the pool sync uses them to
        # tell legacy singleton-aliases (refresh) from independent ``auth add`` accounts (keep).
        previous_singleton_tokens = (
            state.get("tokens") if isinstance(state.get("tokens"), dict) else None)
        state.update(tokens=tokens, last_refresh=last_refresh, auth_mode="chatgpt")
        if label and str(label).strip():
            state["label"] = str(label).strip()
        target_store, target_path = auth_store, None
        if write_through and source_path is not None and not _same_path(source_path, _auth_file_path()):
            # Root-borrowed grant: the transaction already holds root's lock, so write the rotated
            # chain into ROOT's store (never set_active — a refresh is not a provider choice).
            target_store, target_path, set_active = _load_auth_store(source_path), source_path, False
        _store_provider_state(target_store, "openai-codex", state, set_active=set_active)
        _sync_codex_pool_entries(
            target_store, tokens, last_refresh, previous_singleton_tokens=previous_singleton_tokens)
        _save_auth_store(target_store, target_path=target_path)


def _refresh_payload_access_token(
    response: "httpx.Response", *, provider: str, invalid_json: Tuple[str, str],
    invalid_response: Optional[Tuple[str, str]], missing_access: Tuple[str, str],
    relogin_required: bool = True, invalid_json_relogin: Optional[bool] = None,
    strict_str: bool = True) -> Tuple[Dict[str, Any], str]:
    """Parse a 200 token-refresh response; return ``(payload, stripped access_token)``.

    Each ``(message, code)`` pair keeps the provider's historical wording; ``{exc}`` in
    *invalid_json*'s message is formatted with the JSON error. *strict_str* rejects non-string
    access tokens; otherwise they are ``str()``-coerced.
    """
    def _err(message: str, code: str, relogin: bool = relogin_required) -> AuthError:
        return AuthError(message, provider=provider, code=code, relogin_required=relogin)

    try:
        payload = response.json()
    except Exception as exc:
        relogin = relogin_required if invalid_json_relogin is None else invalid_json_relogin
        raise _err(invalid_json[0].format(exc=exc), invalid_json[1], relogin) from exc
    if not isinstance(payload, dict):
        if invalid_response is not None:
            raise _err(*invalid_response)
        payload = {}
    access = payload.get("access_token")
    if strict_str:
        access = access.strip() if isinstance(access, str) else ""
    else:
        access = _stripped(access)
    if not access:
        raise _err(*missing_access)
    return payload, access


_SSL_TROUBLE_MARKERS = ("[SSL:", "_ssl.c", "UNEXPECTED_EOF")


def _ssl_interop_hint(exc: BaseException) -> str:
    """Actionable hint for sign-in transport errors that look like TLS middlebox interference.

    OpenSSL 3.5+ advertises post-quantum hybrid groups (e.g. X25519MLKEM768) by default, and some
    intercepting middleboxes reject the resulting larger TLS 1.3 ClientHello — while curl, using a
    different TLS stack, still works, so the failure masquerades as a Codex outage (#106384).
    httpx wraps the ``ssl.SSLError`` in a ``ConnectError``/``ConnectTimeout`` whose text usually
    repeats the OpenSSL message; the cause chain is checked too in case it doesn't.
    """
    import ssl

    chain = (exc, exc.__cause__, exc.__context__)
    if not any(
        isinstance(err, ssl.SSLError) or any(marker in str(err) for marker in _SSL_TROUBLE_MARKERS)
        for err in chain if err is not None
    ):
        return ""
    return (
        " This looks like a TLS handshake failure rather than an OpenAI outage: some networks reject"
        " the larger TLS 1.3 ClientHello that OpenSSL 3.5+ sends by default (post-quantum hybrid"
        " groups). Workaround: point OPENSSL_CONF at a config restricting Groups to classic curves"
        " (x25519:secp256r1:secp384r1:x448), or test with TLS 1.2 — see the ChatGPT note in"
        " https://github.com/samjuniors/olyqa-agent/blob/OLYQA/website/docs/integrations/providers.md"
    )


def _is_transient_transport_error(exc: BaseException) -> bool:
    """True when *exc* is transport-level (connection/TLS/socket) and safe to retry.

    httpx raises ``httpx.TransportError`` subclasses wrapping the original ``ssl``/``socket``
    error as ``__cause__``, so both spellings count. Anything else (decode errors, bugs) is
    not a network blip and must surface immediately.
    """
    err: Optional[BaseException] = exc
    seen: set[int] = set()
    while err is not None and id(err) not in seen:
        if isinstance(err, (httpx.TransportError, OSError)):
            return True
        seen.add(id(err))
        err = err.__cause__
    return False


def _codex_login_post(url: str, *, failure: Tuple[str, str], **kwargs: Any) -> "httpx.Response":
    """One 15s POST for the sign-in; transport errors become ``_codex_err(*failure)``.

    A transient transport blip (a dropped connection mid-flow) is retried twice with a small
    linear backoff before failing: losing the token exchange to a single SSL EOF wastes an
    approval the user already completed in the browser (#114610).
    """
    attempt, attempts = 1, 3
    while True:
        try:
            with _codex_http_client(timeout=httpx.Timeout(15.0)) as client:
                return client.post(url, **kwargs)
        except Exception as exc:
            if attempt == attempts or not _is_transient_transport_error(exc):
                raise _codex_err(
                    f"{failure[0]}: {exc}{_ssl_interop_hint(exc)}", failure[1]) from exc
            time.sleep(attempt)
            attempt += 1


_CODEX_AUTH_BODY_MAX_BYTES = 1024 * 1024  # real OAuth/device-auth payloads are a few hundred bytes


def _capped_byte_stream_class() -> type:
    """Build the capped stream subclass on first use.

    The base class is ``httpx.SyncByteStream``; naming it at module scope would resolve the
    lazy ``httpx`` proxy at import time and put httpx back on the interactive-CLI startup path
    (see ``auth_constants``).
    """
    cached = getattr(_capped_byte_stream_class, "cls", None)
    if cached is not None:
        return cached

    class _CappedByteStream(httpx.SyncByteStream):
        """Body stream that raises once more than ``_CODEX_AUTH_BODY_MAX_BYTES`` came off the wire.

        httpx type-checks ``response.stream`` against ``SyncByteStream``, so the cap has to be a
        stream subclass rather than a bare generator.
        """

        def __init__(self, response: "httpx.Response") -> None:
            self._response, self._raw = response, response.stream

        def __iter__(self) -> Iterator[bytes]:
            total = 0
            for chunk in self._raw:  # type: ignore[union-attr]  # sync client only
                total += len(chunk)
                if total > _CODEX_AUTH_BODY_MAX_BYTES:
                    self.close()
                    raise _codex_err(
                        f"Codex auth response from {self._response.url.host} exceeded "
                        f"{_CODEX_AUTH_BODY_MAX_BYTES // 1024} KiB; refusing to parse it.",
                        "codex_auth_response_too_large", relogin=False)
                yield chunk

        def close(self) -> None:
            self._raw.close()  # type: ignore[union-attr]

    _capped_byte_stream_class.cls = _CappedByteStream  # type: ignore[attr-defined]
    return _CappedByteStream


def _cap_codex_response_body(response: "httpx.Response") -> None:
    """httpx response hook: refuse to buffer an auth body above ``_CODEX_AUTH_BODY_MAX_BYTES``.

    Runs before ``client.post()`` reads the body, so a hostile or broken endpoint/proxy answering
    200 with megabytes of "JSON" is cut off at the cap instead of being fully buffered and parsed
    (#55253). Same cap for every status: error bodies are small diagnostics too.
    """
    response.stream = _capped_byte_stream_class()(response)


def _codex_http_client(**kwargs: Any) -> "httpx.Client":
    """Build an ``httpx.Client`` for OpenAI's sign-in endpoints with Happy-Eyeballs racing and a
    1 MiB response-body cap (``_cap_codex_response_body``).

    A host advertising AAAA records but blackholing IPv6 makes each serial connect eat the full
    timeout before IPv4 is tried (same failure mode as the chat transport). Best-effort: if the
    racing backend can't be installed (mocked client in tests), serial connect behavior remains.

    Same broken-IPv6 failure mode as the chat transport (#13834): a host that advertises AAAA records but
    blackholes IPv6 makes each serial connect attempt eat the full connect timeout before IPv4 is tried, so
    token refresh and sign-in time out.
    """
    client = httpx.Client(event_hooks={"response": [_cap_codex_response_body]}, **kwargs)
    with suppress(Exception):
        from agent.process_bootstrap import enable_happy_eyeballs_on_client
        enable_happy_eyeballs_on_client(client)
    return client


def _codex_quota_exhausted_error(retry_after: Optional[int]) -> AuthError:
    message = (
        f"ChatGPT plan limit reached (429); retry after {retry_after}s. "
        "Credentials are still valid."
        if retry_after is not None else
        "ChatGPT plan limit reached (429). Credentials are still valid; "
        "retry after the usage limit resets.")
    return _codex_err(message, CODEX_RATE_LIMITED_CODE, relogin=False)


# OpenAI's "sign in again" refresh errors; anything else may pass on its own.
CHATGPT_DEAD_REFRESH_CODES = frozenset({
    "invalid_grant", "invalid_token", "invalid_refresh_token", "token_expired", "refresh_token_expired",
    "refresh_token_invalidated", "refresh_token_reused"})


def _codex_refresh_failure_error(response: "httpx.Response") -> AuthError:
    """Decode a non-200 Codex token-refresh response into a shaped AuthError."""
    from aro_cli.auth import _nonempty_str
    code = "codex_refresh_failed"
    message = f"ChatGPT sign-in refresh failed with status {response.status_code}."
    try:
        err = response.json()
        if isinstance(err, dict):
            err_obj = err.get("error")
            # OpenAI shape: {"error": {"code": "...", "message": "...", "type": "..."}}
            if isinstance(err_obj, dict):
                nested_code = err_obj.get("code") or err_obj.get("type")
                if _nonempty_str(nested_code):
                    code = nested_code.strip()
                nested_msg = err_obj.get("message")
                if _nonempty_str(nested_msg):
                    message = f"ChatGPT sign-in refresh failed: {nested_msg.strip()}"
            # OAuth spec shape: {"error": "code_str", "error_description": "..."}
            elif _nonempty_str(err_obj):
                code = err_obj.strip()
                err_desc = err.get("error_description") or err.get("message")
                if _nonempty_str(err_desc):
                    message = f"ChatGPT sign-in refresh failed: {err_desc.strip()}"
    except Exception:
        pass
    if code == "refresh_token_reused":
        message = (
            "The saved ChatGPT sign-in was already renewed by another process. "
            f"Run `{_codex_relogin_command()}` to sign in again.")
    # A 401/403 from the token endpoint always means the refresh token is invalid/expired —
    # force relogin even if the body error code wasn't one of the known strings.
    relogin_required = (
        code in CHATGPT_DEAD_REFRESH_CODES or code == "invalid_request"
        or response.status_code in {401, 403})
    return _codex_err(message, code, relogin=relogin_required)


def refresh_codex_oauth_pure(
    access_token: str, refresh_token: str, *, timeout_seconds: float = 20.0) -> Dict[str, Any]:
    """Refresh a ChatGPT sign-in's tokens without mutating OLYQA auth state."""
    from aro_cli.auth import _nonempty_str, _utc_now_z
    from aro_cli.auth_chatgpt import chatgpt_client_id
    if not _nonempty_str(refresh_token):
        raise _codex_err(_MISSING_REFRESH_TOKEN_MSG.format(relogin=_codex_relogin_command()),
                         "codex_auth_missing_refresh_token", relogin=True)
    with _codex_http_client(
        timeout=httpx.Timeout(max(5.0, float(timeout_seconds))),
        headers={"Accept": "application/json", "User-Agent": OPENAI_OAUTH_USER_AGENT}) as client:
        response = client.post(
            OPENAI_OAUTH_TOKEN_URL, headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": "refresh_token", "refresh_token": refresh_token,
                "client_id": chatgpt_client_id(access_token), "resource": DEFAULT_CODEX_BASE_URL})
    if response.status_code == 429:
        # Quota exhaustion on the token endpoint: the refresh token is still valid and re-auth
        # cannot lift a quota cap, so classify distinctly from auth failures ("retry later").
        raise _codex_quota_exhausted_error(
            _parse_retry_after_seconds(getattr(response, "headers", None)))
    if response.status_code != 200:
        raise _codex_refresh_failure_error(response)
    refresh_payload, refreshed_access = _refresh_payload_access_token(
        response, provider="openai-codex", invalid_response=None,
        invalid_json=("ChatGPT sign-in refresh returned invalid JSON.", "codex_refresh_invalid_json"),
        # A 200 with a non-JSON body is an edge/proxy misfire, not a revoked grant: never relogin.
        invalid_json_relogin=False,
        missing_access=(
            "ChatGPT sign-in refresh response was missing access_token.",
            "codex_refresh_missing_access_token"))
    updated = {
        "access_token": refreshed_access, "refresh_token": refresh_token.strip(),
        "last_refresh": _utc_now_z()}
    next_refresh = refresh_payload.get("refresh_token")
    if _nonempty_str(next_refresh):
        updated["refresh_token"] = next_refresh.strip()
    return updated


def _refresh_codex_auth_tokens(tokens: Dict[str, str], timeout_seconds: float) -> Dict[str, str]:
    """Refresh Codex access token using the refresh token.

    The whole re-read -> endpoint POST -> write-back runs inside the SOURCE store's transaction:
    two profiles borrowing the same root grant otherwise both submit the same single-use refresh
    token (each holds only its own profile lock) and OpenAI revokes the family. A waiter that
    finds root already rotated by its peer adopts the stored pair instead of replaying the
    consumed token. Both locks wait out a full endpoint timeout so the waiter adopts, not times out.
    """
    from aro_cli.auth import _provider_state_transaction, _save_codex_tokens, refresh_codex_oauth_pure
    lock_timeout = max(float(AUTH_LOCK_TIMEOUT_SECONDS), float(timeout_seconds) + 5.0)
    with _provider_state_transaction("openai-codex", lock_timeout) as (_store, state, _source):
        stored = (state or {}).get("tokens")
        stored = stored if isinstance(stored, dict) else {}
        stored_at, stored_rt = _stripped(stored.get("access_token")), _stripped(stored.get("refresh_token"))
        if stored_at and stored_rt and stored_rt != _stripped(tokens.get("refresh_token")):
            logger.info("Codex refresh token already rotated by a peer — adopting the stored pair.")
            return {**tokens, "access_token": stored_at, "refresh_token": stored_rt}
        refreshed = refresh_codex_oauth_pure(
            str(tokens.get("access_token", "") or ""), str(tokens.get("refresh_token", "") or ""),
            timeout_seconds=timeout_seconds)
        updated_tokens = {
            **tokens, "access_token": refreshed["access_token"],
            "refresh_token": refreshed["refresh_token"]}
        # Nested transaction: the per-path lock is reentrant, and it re-reads under the held locks.
        _save_codex_tokens(updated_tokens, write_through=True)
    return updated_tokens


def resolve_codex_runtime_credentials(
    *, force_refresh: bool = False, refresh_if_expiring: bool = True,
    refresh_skew_seconds: int = CODEX_ACCESS_TOKEN_REFRESH_SKEW_SECONDS,
    read_only: bool = False) -> Dict[str, Any]:
    """Resolve runtime credentials from OLYQA's own Codex token store.

    ``read_only=True`` (status / doctor / pickers) reports the stored state as-is: no token refresh,
    no auth-store write — and it wins over ``force_refresh``. A diagnostic that spends a single-use
    refresh token is a mutation the user never asked for (#68004).

    Falls back to the credential pool when the singleton (``providers.openai-codex.tokens``) has no
    usable access_token but the pool (``credential_pool.openai-codex``) does.

    This closes the divergence between the chat path (singleton-only via this function) and the auxiliary
    path (pool-first via ``auxiliary_client._resolve_codex_credential_and_base``). Without this fallback, a user whose tokens live only
    in the pool — for example after a manual pool seed, a partial re-auth, or pool-only restoration from a
    backup — gets a bare HTTP 401 ``Missing Authentication header`` from the wire instead of a usable
    credential. See issue #32992.
    """
    from aro_cli.auth import (
        _auth_store_lock, _codex_access_token_is_expiring, _read_codex_tokens)
    read_error: Optional[AuthError] = None
    data = None
    try:
        # A read-only report takes no store lock: ``_save_auth_store`` replaces auth.json atomically,
        # and materialising ``auth.lock`` is itself a write a diagnostic must not make.
        data = _read_codex_tokens(_lock=not read_only)
    except AuthError as exc:
        read_error = exc
    if data is None:
        pool_token, pool_base = _pool_codex_credential()
        if pool_token and force_refresh and not read_only:
            # Pool-only setup: a forced refresh must rotate the pool entry, not resend its token.
            from agent.credential_pool import load_pool
            refreshed = load_pool("openai-codex").try_refresh_matching(api_key_hint=pool_token)
            pool_token = refreshed.runtime_api_key if refreshed is not None else ""
        if pool_token:
            # Report the host this row routes to, not the ambient default: a pooled gateway key
            # paired with the default host leaks to every consumer of this result (#121486).
            return _codex_runtime_result(pool_token, source="credential_pool", last_refresh=None,
                                         base_url=_codex_pool_route_base_url(pool_base))
        pool_rate_limit = _codex_pool_rate_limit_status()
        if pool_rate_limit:
            reset_at = pool_rate_limit.get("reset_at")
            in_future = isinstance(reset_at, (int, float)) and reset_at > time.time()
            raise _codex_quota_exhausted_error(int(reset_at - time.time()) if in_future else None)
        if read_error is not None:
            raise read_error
        raise _codex_err(_NO_CREDENTIALS_MSG.format(relogin=_codex_relogin_command()),
                         "codex_auth_missing", relogin=True)
    tokens = dict(data["tokens"])
    access_token = _stripped(tokens.get("access_token"))
    refresh_timeout_seconds = env_float("HERMES_CODEX_REFRESH_TIMEOUT_SECONDS", 20)

    def _should_refresh(token: str) -> bool:
        if read_only:
            return False
        return bool(force_refresh) or (
            refresh_if_expiring and _codex_access_token_is_expiring(token, refresh_skew_seconds))

    if _should_refresh(access_token):
        # Re-read under lock to avoid racing with other Hermes processes
        lock_timeout = max(float(AUTH_LOCK_TIMEOUT_SECONDS), refresh_timeout_seconds + 5.0)
        with _auth_store_lock(timeout_seconds=lock_timeout):
            data = _read_codex_tokens(_lock=False)
            tokens = dict(data["tokens"])
            if _should_refresh(_stripped(tokens.get("access_token"))):
                tokens = _refresh_codex_auth_tokens(tokens, refresh_timeout_seconds)
            access_token = _stripped(tokens.get("access_token"))
    return _codex_runtime_result(
        access_token, source="hermes-auth-store", last_refresh=data.get("last_refresh"))


def _is_codex_rate_limit_shaped(code: Any, reason: Any, message: Any) -> bool:
    """True when persisted pool-entry error metadata describes a 429/quota stop."""
    reason_l, message_l = str(reason or "").lower(), str(message or "").lower()
    return (
        code == 429
        or any(k in reason_l for k in ("rate_limit", "usage_limit", "quota"))
        or any(k in message_l for k in ("rate limit", "usage limit", "quota")))


def _entry_is_rate_limit_exhausted(entry: Dict[str, Any]) -> bool:
    """Pool entry frozen by a 429/quota stop (as opposed to an auth failure)."""
    return entry.get("last_status") == "exhausted" and _is_codex_rate_limit_shaped(
        entry.get("last_error_code"), entry.get("last_error_reason"),
        entry.get("last_error_message"))


def _codex_pool_dicts(entries: Optional[List[Any]]) -> Iterator[Dict[str, Any]]:
    for entry in entries or ():
        if isinstance(entry, dict):
            yield entry


def _codex_pool_rate_limit_status() -> Optional[Dict[str, Any]]:
    """Return metadata for a pool-only Codex credential in quota cooldown.

    Reads through ``read_credential_pool`` so a named profile with no Codex rows of its own sees
    the global-root pool (the per-provider fallback every other pool read uses)."""
    from aro_cli.auth import _nonempty_str, read_credential_pool
    from agent.credential_pool import _parse_absolute_timestamp
    try:
        now = time.time()
        for entry in _codex_pool_dicts(read_credential_pool("openai-codex")):
            token = entry.get("access_token")
            if not _nonempty_str(token) or not _entry_is_rate_limit_exhausted(entry):
                continue
            reset_at = _parse_absolute_timestamp(entry.get("last_error_reset_at"))
            if reset_at is None or reset_at > now:
                return {
                    "label": entry.get("label"), "last_refresh": entry.get("last_refresh"),
                    "reset_at": reset_at, "reason": entry.get("last_error_reason"),
                    "message": entry.get("last_error_message"), "access_token": token.strip(),
                    "refresh_token": entry.get("refresh_token"), "id": entry.get("id"),
                    "base_url": entry.get("base_url")}
    except Exception:
        logger.debug("Codex pool rate-limit lookup failed", exc_info=True)
    return None


def _pool_entries(auth_store: Dict[str, Any], provider_id: str) -> Optional[List[Any]]:
    """``auth_store["credential_pool"][provider_id]`` when it is a list, else None."""
    pool = auth_store.get("credential_pool")
    entries = pool.get(provider_id) if isinstance(pool, dict) else None
    return entries if isinstance(entries, list) else None


def _pool_codex_credential() -> Tuple[str, str]:
    """``(access_token, row base_url)`` of the first pool entry with a non-empty access_token that is
    not in an exhaustion cooldown window, so the caller routes the token to the host that row belongs
    to; ``("", "")`` when none is usable.

    Fallback for ``resolve_codex_runtime_credentials`` when the singleton has no creds; reads
    through ``read_credential_pool`` so a profile inherits the global-root pool (#34143)."""
    from agent.credential_pool import _parse_absolute_timestamp
    from aro_cli.auth import _nonempty_str, read_credential_pool
    try:
        for entry in _codex_pool_dicts(read_credential_pool("openai-codex")):
            token = entry.get("access_token")
            # Same normaliser as ``_codex_pool_rate_limit_status``: a millisecond epoch compared
            # raw reads as far-future here and as elapsed there, hiding a usable entry (#103349).
            reset_at = _parse_absolute_timestamp(entry.get("last_error_reset_at"))
            in_cooldown = reset_at is not None and reset_at > time.time()
            if _nonempty_str(token) and not in_cooldown:
                return token.strip(), _stripped(entry.get("base_url"))
    except Exception:
        logger.debug("Codex pool fallback lookup failed", exc_info=True)
    return "", ""


def _login_openai_codex(args, pconfig: ProviderConfig, *, force_new_login: bool = False) -> None:
    """Sign in with ChatGPT and make it the active provider."""
    from aro_cli.auth import (
        _codex_access_token_is_expiring, _offer_existing_oauth_credentials, _print_login_success,
        _save_codex_tokens, _update_config_for_provider, resolve_codex_runtime_credentials)
    from aro_cli.auth_chatgpt import chatgpt_login
    del pconfig  # kept for parity with other provider login helpers
    if not force_new_login:
        if _offer_existing_oauth_credentials(
            "openai-codex", resolve=resolve_codex_runtime_credentials,
            is_expiring=_codex_access_token_is_expiring, display_name="ChatGPT",
            default_base_url=DEFAULT_CODEX_BASE_URL,
            expired_notice="The saved ChatGPT sign-in has expired. Starting a new one..."):
            return

    creds = chatgpt_login(args)
    _save_codex_tokens(creds["tokens"], creds.get("last_refresh"), creds.get("label"))
    config_path = _update_config_for_provider(
        "openai-codex", creds.get("base_url", DEFAULT_CODEX_BASE_URL))
    _print_login_success("openai-codex", config_path, show_auth_state=True)
