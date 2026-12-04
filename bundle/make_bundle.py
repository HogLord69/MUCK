#!/usr/bin/env python3
"""
make_bundle.py - the private all-in-one gecko: gecko with its stamps and the map workflow, a
Python of its own, a ready working copy of Fallout 2 + RPU, and every other game's data, in one
folder that works wherever it is unzipped. FOR YOUR OWN USE: the bundle carries the games' data,
so it goes only to a private repository, never anywhere public. The folders named below are mine:
set them to where your games are.

    python bundle/make_bundle.py stage    # builds  <out>/HogLord Gecko
    python bundle/make_bundle.py zip      # cuts it into zips under 2 GiB (GitHub's limit per file)

Run with the Python whose copy goes in the bundle (3.10+, with Pillow, NumPy, SciPy and OpenCV
installed in it). The games are only read.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]                 # the gecko checkout
OUT = Path(r"F:\FOCMod\build\private_bundle")
STAGE = OUT / "HogLord Gecko"
ZIPS = OUT / "zips"
RELEASES = Path(r"F:\FOCMod\build")                        # gecko_release_<date>\gecko, newest wins
FALLOUT2 = Path(r"F:\GOG Games\Fallout 2")                 # with RPU: the working copy is made from it
PACKAGES = Path(sys.base_prefix) / "Lib" / "site-packages"   # Pillow, NumPy, SciPy, OpenCV of this Python
# config key -> (folder under games\, the install it is copied from)
GAMES = {
    "fo1": ("Fallout 1", r"F:\GOG Games\Fallout"),
    "sonora": ("Fallout Sonora", r"C:\Fallout Sonora (Extended Release)"),
    "nevada": ("Fallout Nevada", r"C:\Fallout Nevada (Expansion Version)"),
    "nevada_extended": ("Nevada Mod (Extended)", r"C:\Nevada Mod (Extended)"),
    "olympus": ("Olympus 2207", r"C:\Olympus 2207 (FE)"),
    "resurrection": ("Fallout Resurrection", r"C:\Fallout Resurrection (FE)"),
    "sotj": ("Story of the Jackal", r"C:\Fallout-SotJ"),
}
# what gecko and the map tools never read: sound, music, movies and programs
SKIP_DIRS = {"sound", "movies"}
SKIP_EXT = (".exe", ".dll", ".mve", ".acm", ".avi", ".mp3", ".ogg", ".wav", ".mp4", ".bik")
PY_SKIP = {"site-packages", "__pycache__", "test", "tests", "idlelib", "tkinter", "turtledemo",
           "Doc", "include", "libs", "Scripts", "tcl", "Tools", "ensurepip", "lib2to3"}
PART_LIMIT = 1_900 * 2**20                                 # under GitHub's 2 GiB per file


def say(m: str) -> None:
    print(m, flush=True)


UNREADABLE: list[str] = []   # files Windows wouldn't read, if an install has any


def copy_tree(src: Path, dst: Path, keep) -> int:
    """Copy the files of src that keep(relative path) allows; the bytes copied. A file already
    there with the same size and time is left (so a stopped run picks up where it was), and one
    that can't be read is listed in UNREADABLE and left out."""
    n = 0
    for root, dirs, files in os.walk(src):
        rel_root = Path(root).relative_to(src)
        dirs[:] = [d for d in dirs if keep(rel_root / d, True)]
        for f in files:
            rel = rel_root / f
            if not keep(rel, False):
                continue
            frm, to = Path(root) / f, dst / rel
            try:
                st = frm.stat()
                if not (to.is_file() and to.stat().st_size == st.st_size
                        and int(to.stat().st_mtime) == int(st.st_mtime)):
                    to.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(frm, to)
            except OSError as e:
                to.unlink(missing_ok=True)
                UNREADABLE.append(f"{frm}: {e.strerror or e}")
                continue
            n += to.stat().st_size
    return n


def game_files(rel: Path, is_dir: bool) -> bool:
    parts = [p.lower() for p in rel.parts]
    if any(p in SKIP_DIRS for p in parts) or parts[-2:] == ["art", "cuts"]:
        return False
    return is_dir or not rel.name.lower().endswith(SKIP_EXT)


def python_files(rel: Path, is_dir: bool) -> bool:
    return not any(p in PY_SKIP for p in rel.parts)


def package_files(rel: Path, is_dir: bool) -> bool:
    top = rel.parts[0].lower()
    if not (top in ("numpy", "numpy.libs", "scipy", "scipy.libs", "pil", "pillow.libs", "cv2")
            or top.startswith(("numpy-", "scipy-", "pillow-", "opencv_python_headless-"))):
        return False
    return not any(p in ("__pycache__", "tests") for p in rel.parts)


def stage() -> int:
    release = sorted(p for p in RELEASES.glob("gecko_release_*") if (p / "gecko" / "gecko.exe").is_file())[-1] / "gecko"
    say(f"gecko, stamps, workflow: {release}")
    shutil.copytree(release, STAGE, dirs_exist_ok=True)
    # this branch's workflow and the bundle's own files over the release's
    tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", "workflow"], capture_output=True,
                             check=True).stdout.decode("utf-8").split("\0")
    for rel in filter(None, tracked):
        to = STAGE / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, to)
    for name in ("Start gecko.bat", "Map workflow.bat", "README.txt"):
        shutil.copy2(REPO / "bundle" / name, STAGE / name)

    py_home = Path(sys.base_prefix)
    say(f"python: {py_home} + Pillow, NumPy, SciPy, OpenCV from {PACKAGES}")
    shutil.rmtree(STAGE / "python", ignore_errors=True)        # no older package versions mixed in
    n = copy_tree(py_home, STAGE / "python", python_files)
    n += copy_tree(PACKAGES, STAGE / "python" / "Lib" / "site-packages", package_files)
    say(f"  {n / 2**20:.0f} MiB")

    if (STAGE / "workflow" / "base" / "master.dat").is_file():
        say("working copy: already made")
    else:
        say(f"working copy: {FALLOUT2} -> workflow\\base")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(STAGE / "workflow" / "tools" / "make-base.ps1"), "-Src", str(FALLOUT2),
                        "-Dst", str(STAGE / "workflow" / "base")], check=True)

    games = {}
    for key, (folder, src) in GAMES.items():
        n = copy_tree(Path(src), STAGE / "games" / folder, game_files)
        games[key] = f"../games/{folder}"
        say(f"  {folder}: {n / 2**30:.2f} GiB from {src}")
    cfg = {"fallout2": "base", "gecko": "../gecko.exe", "games": games}
    (STAGE / "workflow" / "config.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    say("workflow\\config.json: every game set up, relative to workflow\\")
    if UNREADABLE:
        say(f"\n{len(UNREADABLE)} file(s) Windows wouldn't read, left out:")
        for line in UNREADABLE:
            say("  " + line)
    return 0


def zip_parts() -> int:
    """One zip per piece (gecko, the working copy, each game), split where a piece passes the
    limit; each holds paths under "HogLord Gecko/", so they all unzip into one folder."""
    if ZIPS.exists():
        shutil.rmtree(ZIPS)
    ZIPS.mkdir(parents=True)
    pieces: dict[str, list[Path]] = {}
    for p in sorted(STAGE.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(STAGE)
        if rel.parts[0] == "games":
            piece = rel.parts[1]
        elif rel.parts[:2] == ("workflow", "base"):
            piece = "Fallout 2 working copy"
        else:
            piece = "gecko, workflow and Python"
        pieces.setdefault(piece, []).append(p)
    order = ["gecko, workflow and Python", "Fallout 2 working copy"] + [f for f, _ in GAMES.values()]
    for i, piece in enumerate(order, 1):
        files = pieces.get(piece, [])
        parts: list[list[Path]] = [[]]
        size = 0
        for p in files:
            s = p.stat().st_size
            if parts[-1] and size + s > PART_LIMIT:
                parts.append([])
                size = 0
            parts[-1].append(p)
            size += s
        for j, part in enumerate(parts, 1):
            label = piece if len(parts) == 1 else f"{piece} part {j} of {len(parts)}"
            # letters, digits and dashes only: GitHub renames an asset with spaces or commas, and
            # Unpack.bat finds the zips by name
            slug = "-".join(w for w in "".join(c if c.isalnum() else " " for c in label).split())
            out = ZIPS / f"HogLord-Gecko-{i:02d}-{slug}.zip"
            with zipfile.ZipFile(out, "w", allowZip64=True) as z:
                for p in part:
                    packed = p.suffix.lower() in (".dat", ".frm", ".png", ".zip", ".pyd") or p.stat().st_size > 50 * 2**20
                    z.write(p, "HogLord Gecko/" + p.relative_to(STAGE).as_posix(),
                            compress_type=zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED)
            say(f"  {out.name}: {out.stat().st_size / 2**30:.2f} GiB")
            assert out.stat().st_size < 2**31, out
    for name in ("Unpack.bat", "README.txt"):
        shutil.copy2(REPO / "bundle" / name, ZIPS / name)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", choices=["stage", "zip"])
    return stage() if ap.parse_args().step == "stage" else zip_parts()


if __name__ == "__main__":
    raise SystemExit(main())
