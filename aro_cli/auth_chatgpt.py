"""Sign in with ChatGPT under OLYQA's own registration, for ChatGPT plan usage.

OpenAI's flow for open-source apps (https://developers.openai.com/siwc/token-sharing-open-source/):
the first browser sign-in on a machine registers OLYQA as a client of that ChatGPT account and
returns an issued client ID; later sign-ins reuse it. Authorization code + PKCE on a 127.0.0.1
listener, ID token verified against OpenAI's published keys. Tokens, codes and the PKCE verifier
are never logged or printed. Storage, refresh and runtime resolution live in ``auth_codex.py``.
"""

from __future__ import annotations

import hmac
import logging
import secrets
import time
import uuid
import webbrowser
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlencode

from aro_cli.auth_constants import (
    CODEX_RATE_LIMITED_CODE, DEFAULT_CODEX_BASE_URL, OPENAI_ISSUER, OPENAI_OAUTH_TOKEN_URL,
    _codex_err, _decode_jwt_claims, httpx)
from aro_cli.auth_device_flow import (
    _bind_loopback_callback_server, _can_open_graphical_browser, _make_loopback_callback_handler,
    _pkce_code_challenge, _pkce_code_verifier, _print_loopback_ssh_hint, _serve_loopback_callback)

logger = logging.getLogger("aro_cli.auth")

AUTHORIZE_URL = f"{OPENAI_ISSUER}/api/accounts/authorize"
DISCOVERY_URL = f"{OPENAI_ISSUER}/.well-known/openid-configuration"
FIRST_SIGN_IN_CLIENT_ID = "dynamic_agent_client"  # OpenAI answers with the issued ID
PLAN_SCOPE = "chatgpt.tokens.use.direct"
SCOPE = f"openid profile email offline_access resource.invoke {PLAN_SCOPE}"
CALLBACK_PATH = "/auth/callback"
SIGN_IN_TIMEOUT_SECONDS = 900.0
CANCELLED_CODE = "chatgpt_sign_in_cancelled"
# auth.json key: {"host_id", "client_id", "sub", "email"}. Not a credential; survives sign-out so the
# same account does not collect one "OLYQA" entry per sign-in in its ChatGPT settings.
_STORE_KEY = "chatgpt_client"


@dataclass
class ChatGPTSignIn:
    """One attempt: the listener is already bound, so ``url`` can be opened at once."""
    url: str
    redirect_uri: str
    server: Any
    callback: Dict[str, Any]
    state: str
    nonce: str
    code_verifier: str
    saved: Dict[str, Any]  # the registration being reused, or {}


def _edit_registration(**changes: Any) -> Dict[str, Any]:
    """Apply *changes* (None deletes) to this machine's registration and return it. Profiles share one:
    a host ID names the machine, so it lives in the root auth.json."""
    from aro_cli.auth import _auth_file_path, _auth_store_lock, _global_auth_file_path, _load_auth_store, _save_auth_store
    path = _global_auth_file_path() or _auth_file_path()
    with _auth_store_lock(target_path=path):
        store = _load_auth_store(path)
        saved = store.get(_STORE_KEY)
        before = dict(saved) if isinstance(saved, dict) else {}
        after = {k: v for k, v in {"host_id": f"urn:uuid:{uuid.uuid4()}", **before, **changes}.items() if v}
        if after != before:
            store[_STORE_KEY] = after
            _save_auth_store(store, target_path=path)
    return after


def begin_chatgpt_sign_in(*, another_account: bool = False) -> ChatGPTSignIn:
    """Bind the listener and build the authorize URL. ``another_account`` registers anew instead of
    reusing the saved client, which OpenAI ties to one account."""
    saved = _edit_registration()
    # Out of the store until this attempt succeeds: a registration the user disconnected in ChatGPT
    # never redirects back here, and must not block every later attempt.
    _edit_registration(client_id=None, sub=None, email=None)
    reuse = {} if another_account or not saved.get("client_id") else saved
    handler, callback = _make_loopback_callback_handler(CALLBACK_PATH, display_name="ChatGPT")
    callback.update(client_id=None, scope=None)
    server = _bind_loopback_callback_server(
        "127.0.0.1", 0, handler, err=_codex_err, bind_failed_code="chatgpt_sign_in_no_port")
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}{CALLBACK_PATH}"
    attempt = ChatGPTSignIn(
        "", redirect_uri, server, callback, secrets.token_urlsafe(32), secrets.token_urlsafe(32),
        _pkce_code_verifier(), reuse)
    who = ({"client_id": reuse["client_id"], **({"login_hint": reuse["email"]} if reuse.get("email") else {})}
           if reuse else {"client_id": FIRST_SIGN_IN_CLIENT_ID, "agent_name_hint": "OLYQA"})
    attempt.url = f"{AUTHORIZE_URL}?" + urlencode({
        **who, "ext_agent_host_id": saved["host_id"], "response_type": "code", "redirect_uri": redirect_uri,
        "scope": SCOPE, "resource": DEFAULT_CODEX_BASE_URL, "state": attempt.state, "nonce": attempt.nonce,
        "code_challenge": _pkce_code_challenge(attempt.code_verifier), "code_challenge_method": "S256"})
    return attempt


def finish_chatgpt_sign_in(
    attempt: ChatGPTSignIn, *, timeout_seconds: Optional[float] = None,
    cancelled: Callable[[], bool] = lambda: False) -> Dict[str, Any]:
    """Wait for the browser, swap the code for tokens, verify who signed in; returns the creds dict."""
    from aro_cli.auth import _utc_now_z
    answer = _serve_loopback_callback(
        attempt.server, attempt.callback, timeout_seconds=float(timeout_seconds or SIGN_IN_TIMEOUT_SECONDS),
        err=_codex_err, timeout_code="chatgpt_sign_in_timeout", cancelled=cancelled)
    if cancelled():
        raise _codex_err("ChatGPT sign-in was cancelled.", CANCELLED_CODE)
    if not hmac.compare_digest(str(answer["state"] or "").encode(), attempt.state.encode()):
        raise _codex_err("The answer did not belong to this sign-in. Try again.", "chatgpt_sign_in_state_mismatch")
    if answer["error"] == "access_denied":
        raise _codex_err("ChatGPT sign-in was cancelled in the browser. Try again to sign in.", CANCELLED_CODE)
    if answer["error"] or not answer["code"]:
        detail = answer["error_description"] or answer["error"] or "no code came back"
        raise _codex_err(f"ChatGPT sign-in failed: {detail}", "chatgpt_sign_in_failed")
    client_id = answer["client_id"] or attempt.saved.get("client_id")
    if not client_id or client_id == FIRST_SIGN_IN_CLIENT_ID or client_id != attempt.saved.get("client_id", client_id):
        raise _codex_err("ChatGPT did not confirm OLYQA's registration. Try again.", "chatgpt_sign_in_no_client")

    tokens = _exchange_code(attempt, answer["code"], client_id)
    claims = _verified_id_token(tokens.get("id_token"), client_id=client_id, nonce=attempt.nonce)
    if claims["sub"] != attempt.saved.get("sub", claims["sub"]):
        raise _codex_err("A different ChatGPT account answered. Try again.", "chatgpt_sign_in_other_account")
    if PLAN_SCOPE not in str(tokens.get("scope") or answer["scope"] or "").split():
        raise _codex_err(
            "ChatGPT signed you in but did not allow OLYQA to use your plan. Try again and allow it, or use an "
            "OpenAI API key.", "chatgpt_sign_in_no_plan_access")
    _edit_registration(client_id=client_id, sub=claims["sub"], email=claims.get("email"))
    return {
        "tokens": {"access_token": tokens["access_token"], "refresh_token": tokens["refresh_token"]},
        "base_url": DEFAULT_CODEX_BASE_URL, "last_refresh": _utc_now_z(), "auth_mode": "chatgpt",
        "label": claims.get("email"), "source": "chatgpt"}


def _exchange_code(attempt: ChatGPTSignIn, code: str, client_id: str) -> Dict[str, Any]:
    from aro_cli.auth_codex import _codex_login_post
    response = _codex_login_post(
        OPENAI_OAUTH_TOKEN_URL, failure=("ChatGPT sign-in could not be completed", "chatgpt_token_exchange_failed"),
        data={"grant_type": "authorization_code", "client_id": client_id, "code": code,
              "code_verifier": attempt.code_verifier, "redirect_uri": attempt.redirect_uri,
              "resource": DEFAULT_CODEX_BASE_URL})
    if response.status_code == 429:
        raise _codex_err("OpenAI is limiting sign-ins right now. Wait a minute and try again.", CODEX_RATE_LIMITED_CODE)
    tokens = response.json() if response.status_code == 200 else None
    if not (isinstance(tokens, dict) and tokens.get("access_token") and tokens.get("refresh_token")):
        raise _codex_err(
            f"ChatGPT sign-in could not be completed (HTTP {response.status_code}). Try again.",
            "chatgpt_token_exchange_failed")
    return tokens


def _openid_configuration(client: "httpx.Client") -> Dict[str, Any]:
    response = client.get(DISCOVERY_URL)
    response.raise_for_status()
    return response.json()


def _verified_id_token(id_token: Any, *, client_id: str, nonce: str) -> Dict[str, Any]:
    """Claims of an ID token OpenAI signed for this client and this attempt; raises otherwise."""
    import jwt
    from aro_cli.auth_codex import _codex_http_client
    try:
        with _codex_http_client(timeout=httpx.Timeout(15.0)) as client:
            keys = client.get(_openid_configuration(client)["jwks_uri"])
            keys.raise_for_status()
        key = jwt.PyJWKSet.from_dict(keys.json())[jwt.get_unverified_header(id_token)["kid"]]
        claims = jwt.decode(
            id_token, key.key, algorithms=["RS256", "ES256"], audience=client_id, issuer=OPENAI_ISSUER, leeway=60,
            options={"require": ["exp", "iss", "aud", "sub"]})
        if not hmac.compare_digest(str(claims.get("nonce") or "").encode(), nonce.encode()):
            raise ValueError("nonce mismatch")
    except Exception as exc:
        raise _codex_err(
            f"Could not verify who signed in to ChatGPT ({type(exc).__name__}). Try again.",
            "chatgpt_id_token_invalid") from exc
    return claims


def chatgpt_client_id(access_token: Any) -> str:
    """The issued client ID an access token belongs to; a refresh must name the same one."""
    return str(_decode_jwt_claims(access_token).get("client_id") or "").strip() or str(
        _edit_registration().get("client_id") or "")


def revoke_chatgpt_sign_in(access_token: Any, refresh_token: Any) -> bool:
    """End the session at OpenAI on sign-out. Best effort: local tokens are cleared either way."""
    from aro_cli.auth_codex import _codex_http_client
    if not refresh_token or not _decode_jwt_claims(access_token).get("client_id"):
        return False
    with suppress(Exception), _codex_http_client(timeout=httpx.Timeout(10.0)) as client:
        endpoint = _openid_configuration(client)["revocation_endpoint"]
        for attempt in range(2):
            status = client.post(endpoint, data={
                "token": refresh_token, "token_type_hint": "refresh_token",
                "client_id": chatgpt_client_id(access_token)}).status_code
            if status == 200:
                return True
            if status < 500:
                break
            time.sleep(attempt + 1)
    logger.warning("OpenAI did not confirm the sign-out. You can disconnect OLYQA in ChatGPT's settings.")
    return False


def chatgpt_login(args: Any = None, *, another_account: bool = False) -> Dict[str, Any]:
    """Interactive terminal sign-in."""
    attempt = begin_chatgpt_sign_in(another_account=another_account)
    print("\nContinue with ChatGPT\n")
    print(f"Open this link and allow OLYQA to use your ChatGPT plan:\n  {attempt.url}\n")
    _print_loopback_ssh_hint(attempt.redirect_uri)
    if not getattr(args, "no_browser", False) and _can_open_graphical_browser():
        with suppress(Exception):
            webbrowser.open(attempt.url)
    print("Waiting for your browser... (Ctrl+C to cancel)")
    try:
        return finish_chatgpt_sign_in(attempt, timeout_seconds=getattr(args, "timeout", None))
    except KeyboardInterrupt:
        print("\nSign-in cancelled.")
        raise SystemExit(130) from None
