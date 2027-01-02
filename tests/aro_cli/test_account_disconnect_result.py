"""Disconnecting an account must report what really happened."""

from aro_cli.web_server import _SESSION_TOKEN, app
from fastapi.testclient import TestClient

client = TestClient(app)
HEADERS = {"X-Hermes-Session-Token": _SESSION_TOKEN}


def test_disconnect_is_not_success_when_nothing_was_cleared(monkeypatch):
    """A no-op clear must not be a 200 the client can toast as removed."""
    from aro_cli import auth as auth_mod

    monkeypatch.setattr(auth_mod, "clear_provider_auth", lambda _provider: False)

    resp = client.delete("/api/providers/oauth/nous", headers=HEADERS)

    assert resp.status_code == 409, resp.text
    assert resp.json().get("ok") is not True


def test_disconnect_failure_does_not_echo_the_store_error(monkeypatch):
    from aro_cli import auth as auth_mod

    secret = "auth store is read-only: /secret/hermes-home"

    def fail_clear(_provider):
        raise OSError(secret)

    monkeypatch.setattr(auth_mod, "clear_provider_auth", fail_clear)

    resp = client.delete("/api/providers/oauth/nous", headers=HEADERS)

    assert resp.status_code == 500, resp.text
    assert secret not in resp.text
