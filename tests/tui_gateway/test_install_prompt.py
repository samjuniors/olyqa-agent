"""The desktop/TUI question before a large on-demand download."""
import pytest

from tests.tui_gateway.test_secret_capture_session import _gateway


@pytest.fixture
def ask(monkeypatch):
    server, server_requests, _ = _gateway(monkeypatch)
    frames = []

    def run(answer, *, sid="sid-1", owner="sid-1", transport=None):
        monkeypatch.setitem(server._sessions, sid, {"session_key": sid, "transport": transport})

        def write(frame):
            frames.append(frame)
            if frame.get("method") == "clarify":
                question = frame["params"]["questions"][0]
                # A client answers with the label it was sent, decoration included.
                result = {} if answer is None else {
                    "answers": {question["qid"]: question["choices"][answer]}, "outcome": "submitted"}
                assert server_requests.resolve_response({"jsonrpc": "2.0", "id": frame["id"], "result": result})
            return True

        monkeypatch.setattr(server, "write_json", write)
        if owner:
            monkeypatch.setenv("HERMES_UI_SESSION_ID", owner)
        return server._install_prompt("Voice input", 86)

    run.frames, run.server = frames, server
    return run


def _events(frames, kind):
    return [f["params"] for f in frames if (f.get("params") or {}).get("type") == kind]


@pytest.mark.parametrize("answer,expected", [(0, True), (1, False), (None, False)])
def test_only_install_means_yes(ask, answer, expected):
    assert ask(answer) is expected
    question = next(f for f in ask.frames if f.get("method") == "clarify")["params"]["questions"][0]
    assert question["question"] == "Voice input needs an extra download (about 86 MB). Install it now?"
    assert [choice.split(" (")[0] for choice in question["choices"]] == ["Install", "Not now"]
    # The card's transcript row is closed, whatever the answer.
    assert len(_events(ask.frames, "tool.start")) == len(_events(ask.frames, "tool.complete")) == 1


def test_background_work_and_closed_windows_are_never_asked(ask):
    assert ask(0, owner=None) is None
    assert ask(0, owner="gone") is None
    assert ask(0, transport=ask.server._detached_ws_transport) is None
    assert ask.frames == []
