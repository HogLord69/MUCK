#!/usr/bin/env python3
"""
test_install.py - Install MUCK.bat run on small made-up releases from a folder (MUCK_FROM), on Windows: a first install, the
same again, an update that keeps the user's own files and takes away what a part no longer has, a part that comes broken, a
run that was stopped halfway, and a zip that would write outside its folder.

    python bundle/test_install.py
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

BAT = Path(__file__).resolve().parent / "Install MUCK.bat"
failed = []


def check(what: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + what + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failed.append(what)


def release(folder: Path, version: str, parts: dict[str, dict[str, str]]) -> None:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    listed = []
    for name, files in parts.items():
        with zipfile.ZipFile(folder / name, "w", zipfile.ZIP_DEFLATED) as z:
            for rel, text in files.items():
                z.writestr(zipfile.ZipInfo("MUCK/" + rel, (2026, 1, 1, 0, 0, 0)), text)     # the same files, the same zip
        data = (folder / name).read_bytes()
        listed.append({"name": name, "what": name, "size": len(data), "unpacked": sum(map(len, files.values())),
                       "sha256": hashlib.sha256(data).hexdigest().upper()})
    (folder / "MUCK-parts.json").write_text(json.dumps({"version": version, "tag": version, "address": "-", "parts": listed}))


def run(bat: Path, source: Path) -> tuple[int, str]:
    env = {**os.environ, "MUCK_FROM": str(source), "MUCK_QUIET": "1"}
    r = subprocess.run(f'cmd /d /s /c ""{bat}" "', capture_output=True, text=True, env=env, cwd=bat.parent, errors="replace",
                       stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    if sys.platform != "win32":
        print("Windows only")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        at = Path(tmp) / "My Games (new) & more"                       # a folder's name may have anything in it
        at.mkdir()
        bat, src = at / "Install-MUCK.bat", Path(tmp) / "release"
        shutil.copyfile(BAT, bat)
        root = at / "MUCK"
        read = lambda rel: (root / rel).read_text() if (root / rel).is_file() else None
        program = {"gecko.exe": "one", "old.dll": "old", "workflow/mod/ids/maps.txt": "template", "Update MUCK.bat": BAT.read_text(encoding="utf-8"),
                   "workflow/tools/a.py": "a"}
        games = {"workflow/base/master.dat": "dat", "workflow/config.full.json": "{}"}
        release(src, "v1", {"program.zip": program, "games.zip": games})
        code, out = run(bat, src)
        check("a first install unpacks every part", code == 0 and read("gecko.exe") == "one" and read("workflow/base/master.dat") == "dat", out)
        check("...and leaves no download behind", not (root / "_download").exists())
        code, out = run(bat, src)
        check("again, there is nothing to do", code == 0 and "up to date" in out, out)

        # the user's own, then a new release whose program changed
        (root / "workflow/mod/ids/maps.txt").write_text("mine")
        (root / "workflow/config.json").write_text('{"mine": 1}')
        (root / "workflow/base/mods/foc").mkdir(parents=True)
        (root / "workflow/base/mods/foc/art.frm").write_text("mine")
        newer = {k: v for k, v in program.items() if k != "old.dll"} | {"gecko.exe": "two", "new.dll": "new"}
        release(src, "v2", {"program.zip": newer, "games.zip": games})
        (src / "games.zip").unlink()                                   # unchanged: it must not be asked for
        code, out = run(root / "Update MUCK.bat", src)
        check("an update from inside the folder brings what changed, and only that", code == 0 and read("gecko.exe") == "two" and read("new.dll") == "new", out)
        check("...takes away what the part has no more", not (root / "old.dll").exists())
        check("...and leaves the user's own as it was", read("workflow/mod/ids/maps.txt") == "mine" and read("workflow/config.json") == '{"mine": 1}'
              and read("workflow/base/mods/foc/art.frm") == "mine")

        # a part that comes broken, then whole
        release(src, "v3", {"program.zip": newer | {"gecko.exe": "three"}, "games.zip": games})
        whole = (src / "program.zip").read_bytes()
        (src / "program.zip").write_bytes(whole[:-40] + bytes(40))
        code, out = run(bat, src)
        check("a broken part is refused, and what is here stays", code != 0 and "broken" in out and read("gecko.exe") == "two", out)
        (src / "program.zip").write_bytes(whole)
        code, out = run(bat, src)
        check("...and run again it goes on", code == 0 and read("gecko.exe") == "three", out)

        # stopped after the first of two parts
        release(src, "v4", {"program.zip": newer | {"gecko.exe": "four"}, "games.zip": games | {"workflow/base/critter.dat": "dat"}})
        kept = (src / "games.zip").read_bytes()
        (src / "games.zip").unlink()
        code, out = run(bat, src)
        check("stopped halfway, the part that came is in place", code != 0 and read("gecko.exe") == "four" and read("workflow/base/critter.dat") is None, out)
        (src / "games.zip").write_bytes(kept)
        code, out = run(bat, src)
        check("...and only the rest is fetched", code == 0 and "1 part(s)" in out and read("workflow/base/critter.dat") == "dat", out)

        # a zip with a file outside its folder
        release(src, "v5", {"program.zip": {"../../evil.txt": "x"}, "games.zip": games | {"workflow/base/critter.dat": "dat"}})
        code, out = run(bat, src)
        check("a zip that reaches outside its folder is refused", code != 0 and not (at / "evil.txt").exists() and not (at.parent / "evil.txt").exists(), out)
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
