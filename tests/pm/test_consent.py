"""An on-demand download asks when someone is there to ask, and never otherwise."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

import pm
from pm import client, consent, extras


@pytest.fixture
def lazy(monkeypatch):
    monkeypatch.setattr("pm.install.lazy_installs_allowed", lambda: True)
    monkeypatch.setattr(consent, "_ask", None)
    monkeypatch.setattr(client, "_find_failed", {})


@pytest.fixture
def missing_tool(lazy, monkeypatch, tmp_path):
    """``ffmpeg`` is absent until the worker "installs" it into a store dir off PATH."""
    store = tmp_path / "store"
    requests = []

    def install(operation, arguments, **_):
        requests.append(arguments["name"])
        store.mkdir(exist_ok=True)
        binary = store / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        binary.write_text("", encoding="utf-8")
        binary.chmod(0o755)

    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr("pm.install.is_installed", lambda name: store.exists())
    monkeypatch.setattr("pm.install.env_for", lambda *a, **k: {})
    monkeypatch.setattr("pm.install._store_path_dirs", lambda: [str(store)])
    monkeypatch.setattr(client, "is_runtime", lambda: False)
    monkeypatch.setattr(client, "_request", install)
    monkeypatch.setattr(consent, "tool_megabytes", lambda names: 169)
    return requests


def test_find_tool_installs_once_and_makes_the_tool_reachable(missing_tool):
    found = pm.find_tool("ffmpeg")
    assert found and Path(found).stem == "ffmpeg"
    assert pm.find_tool("ffmpeg") == found
    assert missing_tool == ["ffmpeg"]


def test_not_now_installs_nothing_and_the_next_use_asks_again(missing_tool):
    asked = []
    pm.set_install_prompt(lambda label, megabytes: asked.append((label, megabytes)) or False)
    assert pm.find_tool("ffmpeg") is None
    assert pm.find_tool("ffmpeg") is None
    assert missing_tool == []
    assert asked == [("Audio and video conversion", 169)] * 2


def test_nobody_to_ask_follows_the_policy(missing_tool):
    pm.set_install_prompt(lambda label, megabytes: None)
    assert pm.find_tool("ffmpeg")
    assert missing_tool == ["ffmpeg"]


def test_a_failed_download_is_not_repeated_on_every_call(missing_tool, monkeypatch):
    calls = []

    def fail(*args, **kwargs):
        calls.append(args)
        raise OSError("offline")

    monkeypatch.setattr(client, "_request", fail)
    assert pm.find_tool("ffmpeg") is None and pm.find_tool("ffmpeg") is None
    assert len(calls) == 1


@pytest.mark.parametrize("megabytes,asks", [(1, False), (86, True), (None, True)])
def test_extras_ask_only_when_the_download_is_worth_a_question(lazy, monkeypatch, megabytes, asks):
    asked = []
    monkeypatch.setattr(extras, "available", lambda extra: False)
    monkeypatch.setattr(extras, "extra_supported", lambda extra, **k: True)
    monkeypatch.setattr(consent, "extra_megabytes", lambda extra: megabytes)
    synced = []
    monkeypatch.setattr(client, "sync_venv", lambda names: synced.append(names))
    monkeypatch.setattr("pm.paths.runtime_facts_path", lambda: Path("absent"))
    pm.set_install_prompt(lambda *question: asked.append(question) or False)
    if asks:
        with pytest.raises(consent.Declined, match="chose not to install"):
            pm.ensure_import("stt-whisper")
        assert asked == [("Voice input", megabytes)] and synced == []
    else:
        pm.ensure_import("stt-whisper")
        assert asked == [] and synced == [["stt-whisper"]]


def test_extra_size_counts_only_what_is_missing(monkeypatch):
    """Against the real lock: a sealed payload rebuilds everything, so it reports more."""
    monkeypatch.setattr("pm.install.enabled_extras", lambda: ["all"])
    monkeypatch.setattr("pm.install.sealed", lambda: False)
    added = consent.extra_megabytes("google-meet")
    monkeypatch.setattr("pm.install.sealed", lambda: True)
    rebuilt = consent.extra_megabytes("google-meet")
    assert added is not None and rebuilt is not None and 0 <= added < rebuilt
    assert consent.extra_megabytes("web") < rebuilt
