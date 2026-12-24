#!/usr/bin/env python3
"""
test_install.py - Install MUCK.bat run on small made-up releases from a folder (MUCK_FROM), on Windows: a first install, the
same again, an update that keeps the user's own files and takes away what a part no longer has, a part that comes broken, a
run that was stopped halfway, a zip that would write outside its folder, an install from before the program was
called MUCK.exe (gecko.exe, up to muck-2026-12-16): updated by its own updater, and by the new one put into its folder; and
the two parts: the games put in place out of part 2, parts that lie beside the file, and an install of muck-2026-12-19, whose
games came a zip a game. make_bundle.py's part 2 itself: made from small games and put together again.

    python bundle/test_install.py
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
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


def listed(path: Path, unpacked: int, **more) -> dict:
    data = path.read_bytes()
    return {"name": path.name, "what": path.name, "size": len(data), "unpacked": unpacked,
            "sha256": hashlib.sha256(data).hexdigest().upper(), **more}


def games_zip(path: Path, files: dict[str, str], wrong: str = "") -> int:
    """a part 2 of FILES, each content in it once; WRONG names a file whose bytes will not be the ones it should have"""
    store, where, index = b"", {}, []
    for rel, text in files.items():
        data = text.encode()
        if data not in where:
            packed = zlib.compress(data) if len(data) > 40 else data
            where[data] = [len(store), len(packed)] + ([len(data)] if len(data) > 40 else [])
            store += packed
        index.append([rel, len(data), hashlib.sha256(b"else" if rel == wrong else data).hexdigest(), [where[data]] if data else []])
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("join_games.py", (2026, 1, 1, 0, 0, 0)), (BAT.parent / "join_games.py").read_text(encoding="utf-8"))
        z.writestr(zipfile.ZipInfo("games.bin", (2026, 1, 1, 0, 0, 0)), store, zipfile.ZIP_STORED)
        z.writestr(zipfile.ZipInfo("games.json", (2026, 1, 1, 0, 0, 0)), json.dumps({"format": 1, "files": index}))
    return sum(f[1] for f in index)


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


def two_parts(tmp: Path) -> None:
    """a release as they are now: the program, and the games in one zip that is put together"""
    at, src, desk = tmp / "two parts (new) & more", tmp / "two parts release", tmp / "desktop two"
    root = at / "MUCK"
    for d in (root, src, desk):
        d.mkdir(parents=True)
    bat = at / "Install-MUCK.bat"
    shutil.copyfile(BAT, bat)
    one, two = src / "MUCK-part-1-program.zip", src / "MUCK-part-2-games.zip"
    old = {f"MUCK-assets-{i}.zip": {f"games/{i}/a.dat": "a" * 100, f"games/{i}/a.dat.orig": "old"} for i in ("One", "Two")}
    program = {"MUCK.exe": "one", "old.dll": "old", "Update MUCK.bat": BAT.read_text(encoding="utf-8")}
    games = {"games/One/a.dat": "a" * 100, "games/Two/a.dat": "a" * 100, "games/Two/Книга.txt": "short", "games/Two/empty.txt": "",
             "workflow/config.full.json": "{}"}
    # part 2 is put in place with part 1's Python: this one, linked in, stands for it
    link = root / "python"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), sys.base_prefix], capture_output=True, check=True)
    links = [link]

    def make(version: str, exe: str, wrong: str = "") -> None:
        with zipfile.ZipFile(one, "w", zipfile.ZIP_DEFLATED) as z:
            for rel, text in ({k: v for k, v in program.items() if exe == "one" or k != "old.dll"} | {"MUCK.exe": exe}).items():
                z.writestr(zipfile.ZipInfo("MUCK/" + rel, (2026, 1, 1, 0, 0, 0)), text)
        unpacked = games_zip(two, games, wrong)
        same = {}
        for name, files in old.items():
            release(tmp / "old parts", "x", {name: files})
            same[name] = hashlib.sha256((tmp / "old parts" / name).read_bytes()).hexdigest().upper()
        (src / "MUCK-parts.json").write_text(json.dumps({"version": version, "tag": version, "address": "-",
            "parts": [listed(one, 100, replaces=["MUCK-windows-x64.zip"])],
            "games": listed(two, unpacked, label="the games", join="join_games.py", replaces=list(old), same=same)}))

    def has(folder: Path, rel: str) -> str | None:
        return (folder / rel).read_text(encoding="utf-8") if (folder / rel).is_file() else None

    try:
        make("t1", "one", wrong="games/Two/a.dat")
        code, out = run(bat, src, desk)
        check("part 2: a file that comes out wrong stops it", code != 0 and "did not come out right" in out and has(root, "games/Two/a.dat") is None
              and not list((root / "games").rglob("*.part")), out)
        make("t1", "one")
        code, out = run(bat, src, desk)
        check("...and run again the games are all in place", code == 0 and all(has(root, k) == v for k, v in games.items()), out)
        check("...with nothing left of the download", not (root / "_download").exists() and not (root / "games.bin").exists())
        code, out = run(bat, src, desk)
        check("...and there is nothing more to do", code == 0 and "up to date" in out, out)
        make("t2", "two")
        kept = two.read_bytes()
        two.unlink()
        code, out = run(root / "Update MUCK.bat", src, desk)
        check("an update brings the program only, not the games again", code == 0 and has(root, "MUCK.exe") == "two" and has(root, "old.dll") is None, out)
        two.write_bytes(kept)

        # both parts and the list lie beside the file, and there is no internet
        hand = tmp / "by hand"
        (hand / "MUCK").mkdir(parents=True)
        links.append(hand / "MUCK" / "python")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(links[-1]), sys.base_prefix], capture_output=True, check=True)
        for f in (bat, one, two, src / "MUCK-parts.json"):
            shutil.copy2(f, hand / f.name)
        code, out = run(hand / "Install-MUCK.bat", tmp / "nowhere", desk)
        check("parts that lie beside the file are used without internet", code == 0 and has(hand / "MUCK", "games/One/a.dat") == "a" * 100
              and has(hand / "MUCK", "MUCK.exe") == "two" and "It is here already" in out, out)
        check("...and stay there", (hand / one.name).is_file() and (hand / two.name).is_file())

        # an install of muck-2026-12-19: nine parts, its own updater
        before = updater_of("muck-2026-12-19")
        if before is None:
            print("skip  an install of 2026-12-19: git or its tag is not here")
            return
        for case in ("whole", "a game short"):
            place = tmp / f"nine parts, {case}"
            place.mkdir()
            (place / "Install-MUCK.bat").write_bytes(before.encode("utf-8"))
            theirs, nine = place / "MUCK", tmp / "nine"
            shown = {"MUCK-windows-x64.zip": {"MUCK.exe": "old", "gone.dll": "gone", "Update MUCK.bat": before}, **old}
            if case != "whole":
                shown = {k: v for k, v in shown.items() if k != "MUCK-assets-Two.zip"}
            release(nine, "nine", shown)
            code, out = run(place / "Install-MUCK.bat", nine, desk)
            assert code == 0, out
            links.append(theirs / "python")
            subprocess.run(["cmd", "/c", "mklink", "/J", str(links[-1]), sys.base_prefix], capture_output=True, check=True)
            code, out = run(theirs / "Update MUCK.bat", src, desk)
            check(f"an install of 2026-12-19 ({case}): its own updater brings the program and leaves the games",
                  code == 0 and has(theirs, "MUCK.exe") == "two" and has(theirs, "games/One/a.dat") == "a" * 100 and not (theirs / "games.bin").exists(), out)
            code, out = run(theirs / "Update MUCK.bat", src, desk)
            if case == "whole":
                check("...then the new one has nothing to fetch", code == 0 and "up to date" in out and has(theirs, "games/One/a.dat.orig") == "old", out)
            else:
                check("...then the new one brings the games, and takes away what only the old parts had", code == 0
                      and all(has(theirs, k) == v for k, v in games.items()) and has(theirs, "games/One/a.dat.orig") is None, out)
            check("...and what the old program had and this has not is gone", has(theirs, "gone.dll") is None
                  and not (theirs / "installed" / "MUCK-windows-x64.zip.txt").exists(), out)
    finally:
        for link in links:
            if link.exists():
                os.rmdir(link)                              # the link, never what it leads to


def dat2(files: list[tuple[str, bytes, int | None]]) -> bytes:
    """an archive: (name, content, the zlib level it is packed with or None)"""
    body, tree = b"", struct.pack("<I", len(files))
    for name, data, level in files:
        held = data if level is None else zlib.compress(data, level)
        tree += struct.pack("<I", len(name)) + name.encode() + struct.pack("<BIII", level is not None, len(data), len(held), len(body))
        body += held
    return body + tree + struct.pack("<II", len(tree), len(body) + len(tree) + 8)


def part_two_itself(tmp: Path) -> None:
    sys.path.insert(0, str(BAT.parent))
    import join_games
    import make_bundle as mb
    stage, mb.PART2, mb.CUT_WORK = tmp / "stage", tmp / "part2", tmp / "cut"
    mb.STAGE, mb.GAME_FOLDERS = stage, [("Two", "workflow/base"), ("A mod", "games/Mod"), ("Another", "games/Other")]
    art, noise = b"art " * 500, hashlib.sha256(b"n").digest() * 3 + os.urandom(900)
    game = {"workflow/base/master.dat": dat2([("art\\a.frm", art, 9), ("scripts\\a.int", b"code" * 20, 9), ("text\\english\\game\\pro.msg", b"hi", None)]),
            "workflow/base/fallout2.exe": b"program",
            "games/Mod/master.dat": dat2([("art\\a.frm", art, 1), ("art\\b.frm", art, None), ("empty.txt", b"", 9), ("none.txt", b"", None),
                                          ("scripts\\m.int", b"code" * 20, 9), ("sound\\x.acm", b"noise" * 9, 9)]),
            "games/Mod/master.dat.backup": b"old", "games/Mod/book.PDF": b"book", "games/Mod/_english_port/notes.md": b"notes",
            "games/Mod/data/a.frm": art, "games/Mod/data/noise.bin": noise, "games/Mod/SAVEGAME/slot01/x.sav": b"save",
            "games/Other/data/worldmap.dat": b"not an archive at all", "games/Other/master.dat": dat2([("art\\n.frm", noise, None), ("art\\a.frm", art, 6)])}
    for rel, data in game.items():
        (stage / rel).parent.mkdir(parents=True, exist_ok=True)
        (stage / rel).write_bytes(data)
    mb.say = lambda m: None
    mb.games_part()
    first = (mb.PART2 / mb.GAMES_ZIP).read_bytes()
    mb.games_part()
    check("part 2 is the same, byte for byte, made again", (mb.PART2 / mb.GAMES_ZIP).read_bytes() == first)
    out = tmp / "joined"
    names = join_games.join(mb.PART2 / mb.GAMES_ZIP, out, say=lambda *a, **k: None)
    check("part 2 holds the games less programs, sound, backups, manuals and saves", sorted(names) == sorted([
        "workflow/base/master.dat", "games/Mod/master.dat", "games/Mod/data/a.frm", "games/Mod/data/noise.bin", "games/Other/data/worldmap.dat",
        "games/Other/master.dat", "workflow/config.full.json"]), str(names))

    def inside(rel: str) -> dict:
        blob = (out / rel).read_bytes()
        return {e[0].decode(): zlib.decompress(blob[e[4]:e[4] + e[3]]) if e[1] else blob[e[4]:e[4] + e[3]] for e in mb.dat2_entries(blob)}

    check("an archive of an original game comes back without its scripts", inside("workflow/base/master.dat") ==
          {"art\\a.frm": art, "text\\english\\game\\pro.msg": b"hi"})
    check("...a mod's without its sound, in its order", list(inside("games/Mod/master.dat").items()) ==
          [("art\\a.frm", art), ("art\\b.frm", art), ("empty.txt", b""), ("none.txt", b""), ("scripts\\m.int", b"code" * 20)])
    check("...and loose files as they were", (out / "games/Mod/data/a.frm").read_bytes() == art and (out / "games/Mod/data/noise.bin").read_bytes() == noise
          and (out / "games/Other/data/worldmap.dat").read_bytes() == b"not an archive at all" and inside("games/Other/master.dat") == {"art\\n.frm": noise, "art\\a.frm": art})
    with zipfile.ZipFile(mb.PART2 / mb.GAMES_ZIP) as z:
        held = z.read("games.bin")
    check("the same picture is in it once, however it was packed", held.count(noise) == 1 and len(held) < len(noise) + 600, str(len(held)))
    try:
        join_games.on_disk(str(out), "../evil.txt")
        check("a name that leads outside is refused", False)
    except join_games.Stopped:
        check("a name that leads outside is refused", True)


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
        two_parts(Path(tmp))
        part_two_itself(Path(tmp))
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
