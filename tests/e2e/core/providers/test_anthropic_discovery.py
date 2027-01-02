"""Anthropic model discovery endpoint: with a custom Anthropic-protocol endpoint configured (``ANTHROPIC_BASE_URL``
or ``model.base_url``), the picker catalog (``provider_model_ids``, behind ``hermes model``,
``/model``, the dashboard and Desktop pickers) must come from THAT endpoint's
``/v1/models`` — asserted by the fake seeing the GET and its relay-only id in the result.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.e2e.core._pending_fixes import known_gate
from tests.e2e.core.providers._anthropic_helpers import Rig, start_rig
from tests.fakes.providers.anthropic_messages import AnthropicMessagesServer

pytestmark = [pytest.mark.skipif(not sys.platform.startswith("linux"), reason="process-tree cleanup uses /proc"),
              pytest.mark.live_system_guard_bypass]

class DiscoveryIgnoredEndpoint(AssertionError):
    """#120844's signature: raised ONLY when the configured endpoint's catalog is not what the picker
    serves; the type ``known_gate`` accepts for the discovery cells."""


# Red on main for a tracked, open bug: key -> (the bug's own failure-message pattern, reason). Each
# gate accepts only its dedicated exception, so harness failures in a KNOWN cell stay failures.
KNOWN: dict[str, tuple[str, str]] = {
    "discovery_env": (r"configured endpoint probed=False \(native host saw \d+ GETs\); relay catalog served=False",
                      "#120844 Anthropic model discovery ignores ANTHROPIC_BASE_URL"),
}
RELAY_ONLY_MODEL = "claude-e2e-relay-only-7"


@pytest.fixture
def rig(tmp_path: Path):
    made: list[Rig] = []

    def make(script, **kw) -> Rig:
        r = start_rig(tmp_path / f"r{len(made)}", script, **kw)
        made.append(r)
        return r

    yield make
    for r in made:
        r.stop()


# The CLI's own startup sequence (load ~/.hermes/.env), then the picker entry point.
_DISCOVERY_PROBE = (
    "import json; from aro_cli.env_loader import load_hermes_dotenv; load_hermes_dotenv(); "
    "from aro_cli.models import provider_model_ids; "
    "print('IDS=' + json.dumps(list(provider_model_ids('anthropic', force_refresh=True))))"
)


def _discover(r: Rig, relay: AnthropicMessagesServer | None, *, via: str) -> list[str]:
    if relay is None:
        extra: dict[str, str] = {}
    elif via == "config":
        r.update_config(lambda c: c["model"].__setitem__("base_url", relay.base_url))
        extra = {}
    else:
        extra = {"ANTHROPIC_BASE_URL": relay.base_url.removesuffix("/anthropic")}
    proc = subprocess.run([sys.executable, "-c", _DISCOVERY_PROBE], cwd=r.project, env=r.env(extra),
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert proc.returncode == 0, proc.stderr[-2000:]
    line = next(ln for ln in proc.stdout.splitlines() if ln.startswith("IDS="))
    return json.loads(line[4:])


def test_model_discovery_serves_the_live_native_catalog(rig) -> None:
    """Control for the override cases: with no custom endpoint the picker probes the native
    host's /v1/models (the intercepted fake) and serves its live ids, not the static table."""
    r = rig([])
    r.srv.models = [RELAY_ONLY_MODEL, "claude-e2e-native-other"]
    ids = _discover(r, None, via="native")
    assert [g for g in r.srv.gets if "/v1/models" in g["path"]], "discovery never probed the native endpoint"
    assert RELAY_ONLY_MODEL in ids, f"live catalog not served: {ids[:15]}"


@pytest.mark.parametrize("via", ["env", "config"])
def test_model_discovery_probes_the_configured_anthropic_endpoint(rig, via: str) -> None:
    relay = AnthropicMessagesServer([], models=[RELAY_ONLY_MODEL, "claude-e2e-relay-other"]).start()
    try:
        r = rig([])
        ids = _discover(r, relay, via=via)
        probed = [g["path"] for g in relay.gets if "/v1/models" in g["path"]]
        with known_gate(KNOWN, f"discovery_{via}", raises=DiscoveryIgnoredEndpoint):
            if not probed or RELAY_ONLY_MODEL not in ids:
                raise DiscoveryIgnoredEndpoint(
                    f"configured endpoint probed={bool(probed)} (native host saw {len(r.srv.gets)} GETs); "
                    f"relay catalog served={RELAY_ONLY_MODEL in ids}: {ids[:15]}")
    finally:
        relay.stop()
