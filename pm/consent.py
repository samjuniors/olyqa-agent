"""Ask before an on-demand download, on a surface that can show the question.

A surface registers one callback. It answers True (install), False (the user said not now) or
None (nobody to ask: a background job, a messaging gateway, a closed window). None keeps the
``security.allow_lazy_installs`` policy as the only gate, so nothing unattended ever waits.
"""
from __future__ import annotations

from typing import Callable, Optional

from pm.package import InstallError

# Below this the question costs the user more than the download does.
ASK_FROM_MEGABYTES = 5

_LABELS = {
    "agent-browser": "The browser", "chromium": "The browser", "cua-driver": "Computer use",
    "ffmpeg": "Audio and video conversion", "stt-whisper": "Voice input", "voice": "Voice input",
    "audio-io": "The microphone and speakers", "bedrock": "Amazon Bedrock", "google-meet": "Google Meet",
    "mem0": "Mem0 memory", "piper": "The Piper voice", "feishu": "Feishu", "google-chat": "Google Chat",
}

_ask: Optional[Callable[[str, Optional[int]], Optional[bool]]] = None


class Declined(InstallError):
    """The user answered "Not now". Not a failure to retry around."""

    def __init__(self, package: str):
        super().__init__(package, "the user chose not to install it now",
                         "continue without it; try again only if the user asks for it")


def set_install_prompt(callback: Optional[Callable[[str, Optional[int]], Optional[bool]]]) -> None:
    global _ask
    _ask = callback


def confirm(name: str, megabytes: Callable[[], Optional[int]]) -> None:
    """Raise :class:`Declined` when a user is there to ask and says no."""
    if _ask is None:
        return
    size = megabytes()
    if size is not None and size < ASK_FROM_MEGABYTES:
        return
    if _ask(_LABELS.get(name, name), size) is False:
        raise Declined(name)


def tool_megabytes(names: list[str]) -> Optional[int]:
    """Download size of pinned tools, asked of the servers that hold them. None when unknown."""
    import urllib.request

    from pm.install import _lockfile
    from pm.store import current_target

    total = 0
    try:
        for name in names:
            for artifact in _lockfile().artifacts(name, current_target()):
                request = urllib.request.Request(artifact["url"], method="HEAD")
                with urllib.request.urlopen(request, timeout=5) as response:
                    total += int(response.headers["Content-Length"])
    except (OSError, TypeError, ValueError):
        return None
    return round(total / 1e6)


def extra_megabytes(extra: str) -> Optional[int]:
    """Wheels ``extra`` adds to this environment, read from uv.lock. None when unknown."""
    import tomllib
    from importlib import metadata

    from pm.features import read_features
    from pm.install import enabled_extras, sealed
    from pm.paths import repo_root

    try:
        from packaging.markers import Marker
        from packaging.tags import sys_tags
        from packaging.utils import parse_wheel_filename

        packages = {p["name"]: p for p in tomllib.loads(
            (repo_root() / "uv.lock").read_text(encoding="utf-8"))["package"]}
        project = tomllib.loads((repo_root() / "pyproject.toml").read_text(encoding="utf-8"))["project"]["name"]
        root = packages[project]
        # A sealed payload ships no wheel cache, so its first added extra rebuilds the whole environment.
        rebuild = sealed()
        wanted = [extra, *((enabled_extras() or read_features() or []) if rebuild else [])]
        pending = [dep for name in wanted for dep in root["optional-dependencies"].get(name, [])]
        pending += root["dependencies"] if rebuild else []
        tags = frozenset(sys_tags())
        seen: set[tuple[str, str]] = set()
        total = 0
        while pending:
            dep = pending.pop()
            if "marker" in dep and not Marker(dep["marker"]).evaluate({"extra": ""}):
                continue
            package = packages[dep["name"]]
            for name in ("", *dep.get("extra", ())):
                if (dep["name"], name) in seen:
                    continue
                seen.add((dep["name"], name))
                pending += package.get("optional-dependencies", {}).get(name, []) if name else package.get("dependencies", [])
                if name or package is root:
                    continue
                if not rebuild:
                    try:
                        if metadata.version(dep["name"]) == package.get("version"):
                            continue
                    except metadata.PackageNotFoundError:
                        pass
                sizes = [w.get("size", 0) for w in package.get("wheels", [])
                         if parse_wheel_filename(w["url"].rsplit("/", 1)[-1])[3] & tags]
                total += min(sizes, default=package.get("sdist", {}).get("size", 0))
    except (ImportError, OSError, KeyError, ValueError):
        return None
    return round(total / 1e6)
