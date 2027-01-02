"""Sign in with ChatGPT under OLYQA's own registration, against a fake OpenAI.

Rules checked: https://developers.openai.com/siwc/token-sharing-open-source/sign-in
"""

import base64
import json
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from aro_cli import auth, auth_chatgpt, auth_codex
from aro_cli.auth_constants import CODEX_CLI_CLIENT_ID, AuthError

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeOpenAI:
    """Token, JWKS, discovery and revocation endpoints; records what the client sent."""

    def __init__(self):
        fake = self
        self.posts: list[tuple[str, dict]] = []
        self.id_claims: dict = {}
        self.token_answer: dict = {}
        self.signing_key = _KEY

        class Handler(BaseHTTPRequestHandler):
            def _send(self, payload, status=200):
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/config":
                    return self._send({"jwks_uri": f"{fake.url}/jwks", "revocation_endpoint": f"{fake.url}/revoke"})
                key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(_KEY.public_key()))
                self._send({"keys": [{**key, "kid": "k1", "alg": "RS256", "use": "sig"}]})

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                form = {k: v[0] for k, v in parse_qs(body).items()}
                fake.posts.append((self.path, form))
                self._send({} if self.path == "/revoke" else fake.tokens(form))

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def tokens(self, form):
        id_token = jwt.encode(
            {"iss": "https://auth.openai.com", "aud": form["client_id"], "sub": "user-1", "email": "me@example.com",
             "exp": int(time.time()) + 600, "nonce": self.nonce, **self.id_claims},
            self.signing_key, algorithm="RS256", headers={"kid": "k1"})
        return {"access_token": access_token(form["client_id"]), "refresh_token": "refresh-2", "id_token": id_token,
                "scope": auth_chatgpt.SCOPE, **self.token_answer}

    def approve(self, attempt, **answer):
        """What the browser does after the user pressed Allow."""
        sent = {k: v[0] for k, v in parse_qs(urlparse(attempt.url).query).items()}
        self.nonce = sent["nonce"]
        back = {"code": "code-1", "state": sent["state"], "client_id": "issued-1", **answer}
        query = urlencode({k: v for k, v in back.items() if v is not None})
        browser = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # served once finish() runs
        threading.Thread(
            target=lambda: browser.open(f"{sent['redirect_uri']}?{query}", timeout=5).read(), daemon=True).start()
        return sent


def access_token(client_id, **claims):
    body = base64.urlsafe_b64encode(json.dumps({"client_id": client_id, **claims}).encode()).decode().rstrip("=")
    return f"e30.{body}.sig"


@pytest.fixture
def openai(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    fake = FakeOpenAI()
    monkeypatch.setattr(auth_chatgpt, "DISCOVERY_URL", f"{fake.url}/config")
    monkeypatch.setattr(auth_chatgpt, "OPENAI_OAUTH_TOKEN_URL", f"{fake.url}/token")
    monkeypatch.setattr(auth_codex, "OPENAI_OAUTH_TOKEN_URL", f"{fake.url}/token")
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


def sign_in(fake, *, another_account=False, **answer):
    attempt = auth_chatgpt.begin_chatgpt_sign_in(another_account=another_account)
    sent = fake.approve(attempt, **answer)
    return sent, auth_chatgpt.finish_chatgpt_sign_in(attempt, timeout_seconds=5)


def test_first_sign_in_registers_olyqa_and_the_next_one_reuses_it(openai):
    sent, creds = sign_in(openai)
    assert sent["client_id"] == "dynamic_agent_client"
    assert sent["agent_name_hint"] == "OLYQA"
    assert sent["resource"] == "https://api.openai.com/v1"
    assert "chatgpt.tokens.use.direct" in sent["scope"].split()
    assert sent["code_challenge_method"] == "S256"
    assert urlparse(sent["redirect_uri"]).hostname == "127.0.0.1"
    assert urlparse(sent["redirect_uri"]).path == "/auth/callback"
    form = openai.posts[-1][1]
    assert (form["client_id"], form["grant_type"], form["resource"]) == (
        "issued-1", "authorization_code", "https://api.openai.com/v1")
    assert form["redirect_uri"] == sent["redirect_uri"]
    assert creds["label"] == "me@example.com"
    assert creds["base_url"] == "https://api.openai.com/v1"

    again, _ = sign_in(openai, client_id=None)
    assert again["client_id"] == "issued-1"
    assert again["login_hint"] == "me@example.com"
    assert "agent_name_hint" not in again
    assert again["ext_agent_host_id"] == sent["ext_agent_host_id"]

    other, _ = sign_in(openai, another_account=True)
    assert other["client_id"] == "dynamic_agent_client"
    assert other["ext_agent_host_id"] == sent["ext_agent_host_id"]


@pytest.mark.parametrize("answer,code", [
    ({"state": "someone-else"}, "chatgpt_sign_in_state_mismatch"),
    ({"code": None, "error": "access_denied"}, "chatgpt_sign_in_cancelled"),
    ({"client_id": None}, "chatgpt_sign_in_no_client"),
    ({"client_id": "dynamic_agent_client"}, "chatgpt_sign_in_no_client"),
])
def test_a_wrong_answer_from_the_browser_buys_no_tokens(openai, answer, code):
    with pytest.raises(AuthError) as err:
        sign_in(openai, **answer)
    assert err.value.code == code
    assert openai.posts == []


@pytest.mark.parametrize("id_claims", [
    {"aud": "other-app"}, {"iss": "https://evil.example"}, {"nonce": "replayed"}, {"exp": 1}])
def test_an_id_token_not_meant_for_this_sign_in_is_refused(openai, id_claims):
    openai.id_claims = id_claims
    with pytest.raises(AuthError) as err:
        sign_in(openai)
    assert err.value.code == "chatgpt_id_token_invalid"


def test_an_id_token_openai_did_not_sign_is_refused(openai):
    openai.signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(AuthError) as err:
        sign_in(openai)
    assert err.value.code == "chatgpt_id_token_invalid"


def test_plan_use_not_allowed_is_reported(openai):
    openai.token_answer = {"scope": "openid profile email"}
    with pytest.raises(AuthError) as err:
        sign_in(openai)
    assert err.value.code == "chatgpt_sign_in_no_plan_access"


def test_a_failed_reuse_registers_anew_next_time(openai):
    """A user who disconnected OLYQA in ChatGPT, or wants another account, is never stuck on the old registration."""
    sign_in(openai)
    with pytest.raises(AuthError):
        sign_in(openai, code=None, error="access_denied")
    sent, _ = sign_in(openai)
    assert sent["client_id"] == "dynamic_agent_client"


def test_another_account_on_a_reused_registration_is_refused(openai):
    sign_in(openai)
    openai.id_claims = {"sub": "user-2"}
    with pytest.raises(AuthError) as err:
        sign_in(openai)
    assert err.value.code == "chatgpt_sign_in_other_account"


def test_cancelling_closes_the_listener(openai):
    attempt = auth_chatgpt.begin_chatgpt_sign_in()
    with pytest.raises(AuthError) as err:
        auth_chatgpt.finish_chatgpt_sign_in(attempt, cancelled=lambda: True)
    assert err.value.code == auth_chatgpt.CANCELLED_CODE
    assert attempt.server.socket.fileno() == -1


def test_refresh_names_the_client_that_owns_the_token(openai):
    openai.nonce = "unused"
    auth_codex.refresh_codex_oauth_pure(access_token("issued-7"), "refresh-1")
    path, form = openai.posts[-1]
    assert form == {"grant_type": "refresh_token", "client_id": "issued-7", "refresh_token": "refresh-1",
                    "resource": "https://api.openai.com/v1"}


def test_sign_out_revokes_and_keeps_the_registration(openai):
    _, creds = sign_in(openai)
    auth._save_codex_tokens(creds["tokens"], creds["last_refresh"], creds["label"])
    assert auth.clear_provider_auth("openai-codex") is True
    path, form = openai.posts[-1]
    assert (path, form["token"], form["client_id"]) == ("/revoke", "refresh-2", "issued-1")
    assert auth_chatgpt.begin_chatgpt_sign_in().saved["client_id"] == "issued-1"


def test_a_sign_in_made_with_codex_client_is_dropped_everywhere(openai):
    from agent.credential_pool import load_pool
    old = {"access_token": access_token(CODEX_CLI_CLIENT_ID), "refresh_token": "r"}
    store = auth._load_auth_store()
    store["active_provider"] = "openai-codex"
    store["providers"] = {"openai-codex": {"tokens": old}}
    store["credential_pool"] = {"openai-codex": [
        {"id": "old", "auth_type": "oauth", "source": "manual:device_code", **old},
        {"id": "key", "auth_type": "api_key", "source": "manual", "access_token": "gateway-key"}]}
    auth._save_auth_store(store)

    assert auth.get_codex_auth_status().get("api_key") != old["access_token"]
    assert [entry.id for entry in load_pool("openai-codex").entries()] == ["key"]
    saved = auth._load_auth_store()
    assert "openai-codex" not in saved["providers"]
    assert [row["id"] for row in saved["credential_pool"]["openai-codex"]] == ["key"]
    with pytest.raises(AuthError) as err:
        auth._read_codex_tokens()
    assert err.value.relogin_required


def test_the_private_backend_an_older_version_saved_is_never_called(openai):
    from aro_cli.runtime_provider import _pool_entry_mode_and_url, is_foreign_provider_endpoint
    old = "https://chatgpt.com/backend-api/codex"
    assert _pool_entry_mode_and_url(
        "openai-codex", None, {"provider": "openai-codex", "base_url": old}, "", old)[1] == "https://api.openai.com/v1"
    assert is_foreign_provider_endpoint("openai-codex", old)
    assert _pool_entry_mode_and_url(
        "openai-codex", None, {"provider": "openai-codex", "base_url": "https://gateway.example/v1"}, "", "")[1] == (
        "https://gateway.example/v1")


@pytest.mark.parametrize("code,status,reason,retryable", [
    ("subscription_sharing_usage_limit_exceeded", 429, "rate_limit", False),
    ("subscription_sharing_user_not_eligible", 403, "auth_permanent", False),
    ("chatpass_v2_disabled", 403, "auth_permanent", False),
    ("subscription_sharing_usage_unavailable", 503, "overloaded", True),
])
def test_plan_errors_are_not_answered_with_pointless_retries(code, status, reason, retryable):
    from agent.error_classifier import classify_api_error
    error = type("APIStatusError", (Exception,), {})("refused")
    error.status_code, error.body = status, {"error": {"code": code, "message": "refused"}}
    verdict = classify_api_error(error, provider="openai-codex", model="gpt-5.5")
    assert (verdict.reason.value, verdict.retryable) == (reason, retryable)


def test_terminal_login_prints_the_link_and_returns_tokens(openai, monkeypatch, capsys):
    begin = auth_chatgpt.begin_chatgpt_sign_in

    def begin_and_approve(**kwargs):
        attempt = begin(**kwargs)
        openai.approve(attempt)
        return attempt

    monkeypatch.setattr(auth_chatgpt, "begin_chatgpt_sign_in", begin_and_approve)
    creds = auth_chatgpt.chatgpt_login(SimpleNamespace(no_browser=True, timeout=5))
    assert creds["tokens"]["refresh_token"] == "refresh-2"
    out = capsys.readouterr().out
    assert "https://auth.openai.com/api/accounts/authorize?" in out
    assert "refresh-2" not in out
