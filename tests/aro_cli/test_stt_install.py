"""Voice input on a fresh install: the speech engine is fetched on first use, never by a probe."""
import asyncio

import pytest
from fastapi import HTTPException

import pm
from hermes_cli.web_routers import audio
from tools import transcription_tools as stt


@pytest.fixture
def fresh(monkeypatch):
    """No local engine, no command, no cloud key: what a new install looks like."""
    installs = []
    monkeypatch.setattr(stt, "_HAS_FASTER_WHISPER", False)
    monkeypatch.setattr(stt, "_load_stt_config", lambda: {"enabled": True, "provider": "local"})
    monkeypatch.setattr(stt, "_get_provider", lambda cfg: "local" if stt._HAS_FASTER_WHISPER else "none")
    monkeypatch.setattr("pm.extras.extra_supported", lambda extra, **k: True)
    monkeypatch.setattr("pm.consent.extra_megabytes", lambda extra: 86)
    monkeypatch.setattr(pm, "lazy_installs_allowed", lambda: True)
    monkeypatch.setattr(pm, "ensure_import", installs.append)
    return installs


def test_the_desktop_can_ask_then_install(fresh):
    assert asyncio.run(audio.get_stt_install()) == {"needed": True, "megabytes": 86}
    assert fresh == []  # asking the backend installs nothing
    assert asyncio.run(audio.install_stt()) == {"ok": True}
    assert fresh == ["stt-whisper"]
    assert asyncio.run(audio.get_stt_install())["needed"] is False


def test_no_question_when_the_policy_forbids_installs(fresh, monkeypatch):
    monkeypatch.setattr(pm, "lazy_installs_allowed", lambda: False)
    assert asyncio.run(audio.get_stt_install())["needed"] is False


@pytest.mark.parametrize("config", [{"enabled": False}, {"enabled": True, "provider": "groq"}])
def test_no_question_when_local_speech_is_not_the_choice(fresh, monkeypatch, config):
    monkeypatch.setattr(stt, "_load_stt_config", lambda: config)
    assert asyncio.run(audio.get_stt_install())["needed"] is False


def test_an_install_failure_reaches_the_user(fresh, monkeypatch):
    def fail(extra):
        raise pm.InstallError("venv", "stt-whisper installed; restart OLYQA to activate it")

    monkeypatch.setattr(pm, "ensure_import", fail)
    with pytest.raises(HTTPException, match="restart OLYQA"):
        asyncio.run(audio.install_stt())
    assert stt._HAS_FASTER_WHISPER is False


def test_a_transcription_installs_the_engine_it_needs(fresh, monkeypatch, tmp_path):
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF" + b"\0" * 64)
    monkeypatch.setattr(stt, "_validate_audio_file", lambda *a, **k: None)
    monkeypatch.setattr(stt, "_try_lazy_install_stt", lambda: fresh.append("stt-whisper") or True)
    monkeypatch.setattr(stt, "_dispatch_stt_provider",
                        lambda path, provider, *a, **k: {"success": True, "provider": provider})
    assert stt._transcribe_prepared_audio(str(clip))["provider"] == "local"
    assert fresh == ["stt-whisper"]


def test_speak_stream_decodes_without_ffmpeg(monkeypatch, tmp_path):
    pytest.importorskip("av")
    import wave

    clip = tmp_path / "tone.wav"
    with wave.open(str(clip), "wb") as out:
        out.setnchannels(2), out.setsampwidth(2), out.setframerate(48000)
        out.writeframes(b"\x10\x10\x10\x10" * 48000)
    monkeypatch.setattr(audio.shutil, "which", lambda name: None)
    pcm, rate = audio._ffmpeg_s16le_mono(str(clip))
    assert rate == 24000
    assert abs(len(pcm) - 48000) < 400  # one second, mono, 16-bit
