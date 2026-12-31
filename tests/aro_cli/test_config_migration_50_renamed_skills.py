"""Migration 49→50: a built-in skill the user turned off stays off after it was renamed."""

import aro_yaml as yaml


def _run(home, skills):
    from aro_cli.config_migrations import run_migrations

    (home / "config.yaml").write_text(yaml.safe_dump({"_config_version": 49, "skills": skills}), encoding="utf-8")
    run_migrations(49, {"env_added": [], "config_added": [], "warnings": []}, quiet=True)
    return yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))["skills"]


def test_disabled_renamed_skill_stays_disabled_everywhere(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.delenv("ARO_HOME", raising=False)
    skills = _run(tmp_path, {
        "disabled": ["inspecting-hermes-desktop-dom", "other"],
        "platform_disabled": {"telegram": ["hermes-agent-skill-authoring"], "discord": ["other"]}})
    assert set(skills["disabled"]) == {"inspecting-hermes-desktop-dom", "inspecting-olyqa-desktop-dom", "other"}
    assert set(skills["platform_disabled"]["telegram"]) == {
        "hermes-agent-skill-authoring", "olyqa-agent-skill-authoring"}
    assert skills["platform_disabled"]["discord"] == ["other"]


def test_nothing_is_written_without_a_renamed_skill(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.delenv("ARO_HOME", raising=False)
    assert _run(tmp_path, {"disabled": ["other"]}) == {"disabled": ["other"]}
