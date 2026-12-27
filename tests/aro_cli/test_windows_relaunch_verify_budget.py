"""Post-update gateway relaunch verification: watcher identity and liveness budget (#107002).

Two invariants, both host-independent (the platform enters as DATA, never by faking ``sys.platform``):

1. The detached restart watcher ``hermes_cli.gateway._spawn_gateway_restart_watcher`` actually
   spawns must not be classified as a running gateway. Its argv carries the gateway command it
   will spawn LATER, so an argv-substring identity read vouches for the watcher itself.
2. ``hermes update``'s post-relaunch liveness poll must not expire before the watchers it is
   verifying are even scheduled to respawn.
"""

from __future__ import annotations

import os
import sys
import time

import pytest

from gateway.status import (
    _gateway_command_subcommand, looks_like_gateway_command_line, looks_like_gateway_runtime_command_line,
)
from hermes_cli import _subprocess_compat, gateway as gateway_mod
from hermes_cli.gateway import GATEWAY_RESTART_WATCHER_TIMEOUT_S
from hermes_cli.update_cmd_windows import (
    _hermes_holder_subcommand, _pending_relaunch_pids, _relaunch_paused_gateways, _relaunch_verify_timeout_s,
)


def _spawned_watcher_cmdline(monkeypatch) -> str:
    """The real watcher command line, captured from a stubbed ``Popen`` (nothing is started)."""
    captured: list[list[str]] = []

    def fake_popen(argv, **_kwargs):
        captured.append(list(argv))
        return object()

    monkeypatch.setattr(gateway_mod.subprocess, "Popen", fake_popen)
    assert gateway_mod.launch_detached_gateway_restart_by_cmdline(
        14980, ["python", "-m", "hermes_cli.main", "gateway", "run"]
    )
    return " ".join(captured[-1])  # the POSIX liveness check may run ``ps`` first


def test_spawned_restart_watcher_is_not_identified_as_a_gateway(monkeypatch):
    cmdline = _spawned_watcher_cmdline(monkeypatch)
    # The watcher really does carry the gateway argv — that is what made this bite.
    assert "hermes_cli.main gateway run" in cmdline
    # No Hermes subcommand at all may be read off it — not even a wrong one (the watcher source
    # text tokenizes into whatever words it happens to contain).
    assert _gateway_command_subcommand(cmdline) is None
    assert looks_like_gateway_command_line(cmdline) is False
    assert looks_like_gateway_runtime_command_line(cmdline) is False
    assert _hermes_holder_subcommand(cmdline) is None


@pytest.mark.parametrize(
    "profiles, unmapped, alive, expected",
    [
        ({}, [], set(), []),
        ({"default": 14980}, [], set(), []),
        ({"default": 14980}, [], {14980}, [14980]),
        # An unmapped entry without captured argv was never handed to a watcher.
        ({}, [{"pid": 4242, "argv": None}], {4242}, []),
        ({"default": 14980}, [{"pid": 4242, "argv": ["python"]}], {14980, 4242}, [4242, 14980]),
    ],
)
def test_pending_relaunch_pids(profiles, unmapped, alive, expected):
    assert _pending_relaunch_pids(profiles, unmapped, alive.__contains__) == expected


def test_verify_budget_covers_the_watchers_own_wait_when_the_old_pid_is_still_alive():
    profiles = {"default": 14980}
    settled = _relaunch_verify_timeout_s(profiles, [], lambda _pid: False)
    pending = _relaunch_verify_timeout_s(profiles, [], lambda _pid: True)
    # A watcher only respawns once its PID is gone: verifying for less than its own deadline
    # reports "no stable gateway process appeared" before the relaunch could have happened.
    assert pending > GATEWAY_RESTART_WATCHER_TIMEOUT_S
    assert settled < pending


def test_watcher_does_not_wait_on_a_reused_pid(tmp_path, monkeypatch):
    """The old gateway is gone when the watcher is launched, then its PID belongs to a live process
    (here: this one). The relaunch must not sit out the watcher timeout waiting for that process."""
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(_subprocess_compat, "pid_exists_stdlib", lambda _pid: False)
    marker = tmp_path / "respawned"
    assert gateway_mod._spawn_gateway_restart_watcher(
        os.getpid(), [sys.executable, "-c", f"open({str(marker)!r}, 'w').close()"], host=False)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not marker.exists():
        time.sleep(0.1)
    assert marker.exists()


@pytest.mark.parametrize("live_pid, relaunches", [(6096, []), (14980, ["default"]), (None, ["default"])])
def test_recovery_keeps_a_gateway_that_came_up_late(monkeypatch, live_pid, relaunches):
    """A second pass over the same token relaunches (``--replace``) only what is still down."""
    launched = []
    rows = [] if live_pid is None else [
        gateway_mod.ProfileGatewayProcess(profile="default", path=None, pid=live_pid, create_time=0.0)]
    monkeypatch.setattr(gateway_mod, "find_profile_gateway_processes", lambda: rows)
    monkeypatch.setattr(gateway_mod, "launch_detached_profile_gateway_restart",
                        lambda profile, _old: launched.append(profile) or True)
    token = {"relaunched_profiles": ["default"]}
    assert _relaunch_paused_gateways(token, {"default": 14980}, []) == (["default"], 0)
    assert launched == relaunches
    assert token["relaunched_profiles"] == ["default"]
