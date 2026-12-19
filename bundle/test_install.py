#!/usr/bin/env python3
"""
test_install.py - Install MUCK.bat run on small made-up releases from a folder (MUCK_FROM), on Windows: a first install, the
same again, an update that keeps the user's own files and takes away what a part no longer has, a part that comes broken, a
run that was stopped halfway, a zip that would write outside its folder, and an install from before the program was
called MUCK.exe (gecko.exe, up to muck-2026-12-16): updated by its own updater, and by the new one put into its folder.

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


def run(bat: Path, source: Path, desktop: Path) -> tuple[int, str]:
    env = {**os.environ, "MUCK_FROM": str(source), "MUCK_QUIET": "1", "MUCK_DESKTOP": str(desktop)}
    r = subprocess.run(f'cmd /d /s /c ""{bat}" "', capture_output=True, text=True, env=env, cwd=bat.parent, errors="replace",
                       stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def powershell(command: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True).stdout.strip()


def shortcut(link: Path, target: Path) -> None:
    powershell(f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{link}'); $s.TargetPath = '{target}'; $s.Save()")


def shortcut_target(link: Path) -> str:
    return powershell(f"(New-Object -ComObject WScript.Shell).CreateShortcut('{link}').TargetPath")


def updater_of(tag: str) -> str | None:
    """Install MUCK.bat as a release had it, with the line ends it is shipped with; None without git or the tag."""
    try:
        r = subprocess.run(["git", "-C", str(BAT.parent), "show", f"{tag}:bundle/Install MUCK.bat"], capture_output=True)
    except OSError:
        return None
    return r.stdout.decode("utf-8").replace("\r\n", "\n").replace("\n", "\r\n") if r.returncode == 0 and r.stdout else None


def before_the_rename(tmp: Path, src: Path, games: dict[str, str]) -> None:
    old = updater_of("muck-2026-12-16")
    if old is None:
        print("skip  an install from before MUCK.exe: git or the tag muck-2026-12-16 is not here")
        return
    new = BAT.read_text(encoding="utf-8")
    before = {"gecko.exe": "old", "Update MUCK.bat": old, "workflow/tools/a.py": "a"}
    after = {"MUCK.exe": "new", "Update MUCK.bat": new, "workflow/tools/a.py": "a"}
    for case, how in (("own", "its own updater, then the new one it brought"), ("dropped", "the new updater put into its folder")):
        at, desk = tmp / f"old install {case}", tmp / f"desktop {case}"
        desk.mkdir()
        at.mkdir()
        (at / "Install-MUCK.bat").write_bytes(old.encode("utf-8"))
        root = at / "MUCK"
        release(src, "w1", {"program.zip": before, "games.zip": games})
        code, out = run(at / "Install-MUCK.bat", src, desk)
        ok = code == 0 and (root / "gecko.exe").read_text() == "old"
        check(f"an install of 2026-12-16 ({case})", ok, out)
        if not ok:
            continue
        link = desk / "M.U.C.K.lnk"
        shortcut(link, root / "gecko.exe")
        release(src, "w2", {"program.zip": after, "games.zip": games})
        if case == "own":
            code, out = run(root / "Update MUCK.bat", src, desk)
            check("...its own updater brings MUCK.exe and takes gecko.exe away",
                  code == 0 and (root / "MUCK.exe").is_file() and not (root / "gecko.exe").exists(), out)
            bat = root / "Update MUCK.bat"                 # the new one now
        else:
            bat = root / "Install-MUCK.bat"
            bat.write_bytes(new.replace("\n", "\r\n").encode("utf-8"))
        code, out = run(bat, src, desk)
        check(f"...{how}: updates it in its folder", code == 0 and (root / "MUCK.exe").read_text() == "new"
              and not (root / "gecko.exe").exists() and not (root / "MUCK").exists(), out)
        check("...and the desktop shortcut opens MUCK.exe", shortcut_target(link).lower() == str(root / "MUCK.exe").lower(),
              shortcut_target(link))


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
        desk = Path(tmp) / "desktop"
        desk.mkdir()
        read = lambda rel: (root / rel).read_text() if (root / rel).is_file() else None
        program = {"MUCK.exe": "one", "old.dll": "old", "workflow/mod/ids/maps.txt": "template", "Update MUCK.bat": BAT.read_text(encoding="utf-8"),
                   "workflow/tools/a.py": "a"}
        games = {"workflow/base/master.dat": "dat", "workflow/config.full.json": "{}"}
        release(src, "v1", {"program.zip": program, "games.zip": games})
        code, out = run(bat, src, desk)
        check("a first install unpacks every part", code == 0 and read("MUCK.exe") == "one" and read("workflow/base/master.dat") == "dat", out)
        check("...and leaves no download behind", not (root / "_download").exists())
        code, out = run(bat, src, desk)
        check("again, there is nothing to do", code == 0 and "up to date" in out, out)

        # the user's own, then a new release whose program changed
        (root / "workflow/mod/ids/maps.txt").write_text("mine")
        (root / "workflow/config.json").write_text('{"mine": 1}')
        (root / "workflow/base/mods/foc").mkdir(parents=True)
        (root / "workflow/base/mods/foc/art.frm").write_text("mine")
        newer = {k: v for k, v in program.items() if k != "old.dll"} | {"MUCK.exe": "two", "new.dll": "new"}
        release(src, "v2", {"program.zip": newer, "games.zip": games})
        (src / "games.zip").unlink()                                   # unchanged: it must not be asked for
        code, out = run(root / "Update MUCK.bat", src, desk)
        check("an update from inside the folder brings what changed, and only that", code == 0 and read("MUCK.exe") == "two" and read("new.dll") == "new", out)
        check("...takes away what the part has no more", not (root / "old.dll").exists())
        check("...and leaves the user's own as it was", read("workflow/mod/ids/maps.txt") == "mine" and read("workflow/config.json") == '{"mine": 1}'
              and read("workflow/base/mods/foc/art.frm") == "mine")

        # a part that comes broken, then whole
        release(src, "v3", {"program.zip": newer | {"MUCK.exe": "three"}, "games.zip": games})
        whole = (src / "program.zip").read_bytes()
        (src / "program.zip").write_bytes(whole[:-40] + bytes(40))
        code, out = run(bat, src, desk)
        check("a broken part is refused, and what is here stays", code != 0 and "broken" in out and read("MUCK.exe") == "two", out)
        (src / "program.zip").write_bytes(whole)
        code, out = run(bat, src, desk)
        check("...and run again it goes on", code == 0 and read("MUCK.exe") == "three", out)

        # stopped after the first of two parts
        release(src, "v4", {"program.zip": newer | {"MUCK.exe": "four"}, "games.zip": games | {"workflow/base/critter.dat": "dat"}})
        kept = (src / "games.zip").read_bytes()
        (src / "games.zip").unlink()
        code, out = run(bat, src, desk)
        check("stopped halfway, the part that came is in place", code != 0 and read("MUCK.exe") == "four" and read("workflow/base/critter.dat") is None, out)
        (src / "games.zip").write_bytes(kept)
        code, out = run(bat, src, desk)
        check("...and only the rest is fetched", code == 0 and "1 part(s)" in out and read("workflow/base/critter.dat") == "dat", out)

        # a zip with a file outside its folder
        release(src, "v5", {"program.zip": {"../../evil.txt": "x"}, "games.zip": games | {"workflow/base/critter.dat": "dat"}})
        code, out = run(bat, src, desk)
        check("a zip that reaches outside its folder is refused", code != 0 and not (at / "evil.txt").exists() and not (at.parent / "evil.txt").exists(), out)

        before_the_rename(Path(tmp), src, games)
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
