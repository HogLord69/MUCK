"""
running.py - is the mod's own game open?

A deploy, an engine install or a demo must not change files under a running game. Another mod's game can be
open on the same computer with an exe of the same name, and it reads nothing of this one's, so a game counts
only when its exe is inside this project's folder (or, in the workflow kit, the game folder its config names).
One whose path Windows won't give counts too.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAMES = ("fallout2.exe", "fallout2HR.exe", "fallout2-ce.exe")


def homes() -> list[str]:
    out = [ROOT]
    try:
        from . import config            # only the workflow kit has one
        out.append(Path(config.base_dir()).resolve())
    except ImportError:
        pass
    return [str(h).lower().rstrip("\\") + "\\" for h in out]


def foc_running(names: tuple[str, ...] = GAMES) -> list[str]:
    """The exes of `names` running out of this project's folder."""
    try:
        listed = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout.lower()
    except OSError:
        return []
    live = [n for n in names if f'"{n.lower()}"' in listed]
    if not live:
        return []
    query = "Get-CimInstance Win32_Process | ForEach-Object { $_.Name + '|' + $_.ExecutablePath }"
    out = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True).stdout
    paths: dict[str, list[str]] = {}
    for line in out.splitlines():
        name, sep, path = line.strip().partition("|")
        if sep:
            paths.setdefault(name.lower(), []).append(path.strip())
    ours = tuple(homes())
    # no answer, or no path: count it as ours rather than write under an open game
    return [n for n in live if any(not p or p.lower().startswith(ours) for p in (paths.get(n.lower()) or [""]))]
