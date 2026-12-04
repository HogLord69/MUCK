#!/usr/bin/env python3
"""
make_bundle.py - the all-in-one gecko: gecko with its stamps and the map workflow, a Python of
its own, a working copy of Fallout 2 + RPU, and every other game's data, in one folder that works
wherever it is unzipped. The folders named below are mine: set them to where your games are.

The zips "zip" makes carry the original games whole, so they are for your own use only. The ones
to publish are "public"'s Fallout 2 and Fallout 1, which nobody can play, with "zip"'s other seven.
Nothing of the player's own goes in either: no saves, crash dumps or installer records.

    python bundle/make_bundle.py stage    # builds  <out>/HogLord Gecko
    python bundle/make_bundle.py zip      # cuts it into zips under 2 GiB (GitHub's limit per file)
    python bundle/make_bundle.py public   # Fallout 2 and Fallout 1 as assets only, in <out>/zips_public

The public step leaves out of the original games everything that plays them: every script (the
game's logic), the dialogue and cutscene text, sound and speech, the movies, the premade
characters, and every program (fallout2.exe, sfall, the resolution patch), with the music, saves
and manuals. Art, protos, maps, tiles, palettes, fonts, the item and interface text and the list of
scripts' names stay, so gecko and the map tools read the games as before and nobody can play them
from these files. The archives are rewritten by copying each kept file's stored bytes as they are.

Run with any Python 3.10+: the bundle's own Python is the release's (with Pillow, NumPy, SciPy,
OpenCV and tkinter). The games are only read.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]                 # the gecko checkout
OUT = Path(r"F:\FOCMod\build\private_bundle")
STAGE = OUT / "HogLord Gecko"
ZIPS = OUT / "zips"
RELEASES = Path(r"F:\FOCMod\build")                        # gecko_release_<date>\gecko, newest wins
FALLOUT2 = Path(r"F:\GOG Games\Fallout 2")                 # with RPU: the working copy is made from it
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


def players_own(rel: Path) -> bool:
    """A file of the person whose install it was, not of the game: a save, a crash dump (it holds
    memory and paths), the installer's record or a shortcut."""
    parts = [p.lower() for p in rel.parts]
    name = parts[-1]
    return ("savegame" in parts or name.endswith((".dmp", ".lnk", ".hashdb"))
            or name.startswith(("unins", "goggame")) or name == "webcache.zip")


def game_files(rel: Path, is_dir: bool) -> bool:
    parts = [p.lower() for p in rel.parts]
    if any(p in SKIP_DIRS for p in parts) or parts[-2:] == ["art", "cuts"] or players_own(rel):
        return False
    return is_dir or not rel.name.lower().endswith(SKIP_EXT)


def stage() -> int:
    release = sorted(p for p in RELEASES.glob("gecko_release_*") if (p / "gecko" / "gecko.exe").is_file())[-1] / "gecko"
    say(f"gecko, stamps, workflow, Python: {release}")
    # everything but the games and the working copy comes fresh from the release, so nothing of an
    # older build stays behind
    STAGE.mkdir(parents=True, exist_ok=True)
    for old in STAGE.iterdir():
        if old.name == "games":
            continue
        if old.name == "workflow":
            for inner in old.iterdir():
                if inner.name != "base":
                    shutil.rmtree(inner) if inner.is_dir() else inner.unlink()
            continue
        shutil.rmtree(old) if old.is_dir() else old.unlink()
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

    assert (STAGE / "python" / "python.exe").is_file() and (STAGE / "python" / "Lib" / "tkinter").is_dir(), \
        "the release has no Python of its own (with tkinter, for the Map Maker)"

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
        if rel.parts[0] in ("games", "workflow") and players_own(rel):
            continue                                          # left from a stage made before the rule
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


# --- the original games as assets only -------------------------------------------------------

ZIPS_PUBLIC = OUT / "zips_public"
CUT_WORK = OUT / "public_cut"                                # the rewritten archives, before zipping
CUT_PREFIXES = ("scripts\\", "sound\\", "art\\cuts\\", "premade\\")
KEEP = ("scripts\\scripts.lst",)        # the scripts' names: gecko names a map's scripts with it, and a
                                        # mod's scripts are numbered after its lines
CUT_TEXT = ("dialog", "cuts", "cuts_female")                 # text\<language>\<these>\
CUT_EXT = (".int", ".ssl", ".acm", ".mve", ".wav", ".sve", ".lip")


def plays(name: str) -> bool:
    """Whether an archive entry or a loose data file (path under data\\, any case) is part of
    playing the game rather than of its assets."""
    n = name.replace("/", "\\").lower()
    parts = n.split("\\")
    if n in KEEP:
        return False
    return (n.startswith(CUT_PREFIXES) or n.endswith(CUT_EXT)
            or (len(parts) > 3 and parts[0] == "text" and parts[2] in CUT_TEXT))


def dat2_cut(src: Path, dst: Path) -> tuple[int, int]:
    """src without the entries plays() names, as a DAT2 in the same order (the engine searches it
    sorted), each kept entry's stored bytes copied unchanged. (kept, cut)."""
    import struct
    size = src.stat().st_size
    with src.open("rb") as f:
        f.seek(size - 8)
        tree_size, total = struct.unpack("<II", f.read(8))
        assert total == size, f"{src}: not a DAT2"
        f.seek(size - 8 - tree_size)
        blob = f.read(tree_size)
        (count,) = struct.unpack_from("<I", blob, 0)
        p, entries = 4, []
        for _ in range(count):
            (nlen,) = struct.unpack_from("<I", blob, p)
            raw = blob[p + 4:p + 4 + nlen]
            comp, real, packed, off = struct.unpack_from("<BIII", blob, p + 4 + nlen)
            p += 4 + nlen + 13
            entries.append((raw, comp, real, packed, off))
        kept = [e for e in entries if not plays(e[0].decode("cp1252", "replace"))]
        dst.parent.mkdir(parents=True, exist_ok=True)
        tree = bytearray(struct.pack("<I", len(kept)))
        with dst.open("wb") as out:
            for raw, comp, real, packed, off in kept:
                f.seek(off)
                data = f.read(packed)
                assert len(data) == packed, f"{src}: {raw!r} runs past the end"
                tree += struct.pack("<I", len(raw)) + raw + struct.pack("<BIII", comp, real, packed, out.tell())
                out.write(data)
            out.write(tree)
            out.write(struct.pack("<II", len(tree), out.tell() + 8))
    return len(kept), count - len(kept)


def dat1_cut(src: Path, dst: Path) -> tuple[int, int]:
    """The same for Fallout 1's DAT1 (big-endian, a directory list then each directory's files,
    offsets from the start of the file). A directory left with no files is dropped; the header's
    and each directory's other fields are kept as they were."""
    import struct
    with src.open("rb") as f:
        head = struct.unpack(">IIII", f.read(16))
        dirs = []
        for _ in range(head[0]):
            ln = f.read(1)[0]
            dirs.append(f.read(ln))
        listing, total = [], 0
        for d in dirs:
            dh = struct.unpack(">IIII", f.read(16))
            files = []
            for _ in range(dh[0]):
                ln = f.read(1)[0]
                name = f.read(ln)
                files.append((name, *struct.unpack(">IIII", f.read(16))))
            total += len(files)
            full = lambda n, d=d: n.decode("cp1252") if d == b"." else (d + b"\\" + n).decode("cp1252")
            files = [e for e in files if not plays(full(e[0]))]
            if files:
                listing.append((d, dh, files))
        # the new directory's size, then the data after it
        dir_size = 16 + sum(1 + len(d) for d, _, _ in listing)
        dir_size += sum(16 + sum(1 + len(e[0]) + 16 for e in files) for _, _, files in listing)
        out_dir = bytearray(struct.pack(">IIII", len(listing), *head[1:]))
        for d, _, _ in listing:
            out_dir += bytes([len(d)]) + d
        chunks, at = [], dir_size
        for d, dh, files in listing:
            out_dir += struct.pack(">IIII", len(files), *dh[1:])
            for name, flags, off, size, packed in files:
                length = packed if flags & 0x40 else size
                out_dir += bytes([len(name)]) + name + struct.pack(">IIII", flags, at, size, packed)
                chunks.append((off, length))
                at += length
        assert len(out_dir) == dir_size
        dst.parent.mkdir(parents=True, exist_ok=True)
        with dst.open("wb") as out:
            out.write(out_dir)
            for off, length in chunks:
                f.seek(off)
                data = f.read(length)
                assert len(data) == length, f"{src}: an entry at {off} runs past the end"
                out.write(data)
    kept = sum(len(files) for _, _, files in listing)
    return kept, total - kept


def public() -> int:
    """Zips 02 and 03 again, as the original games' assets only (see the top of this file)."""
    pieces = [  # (zip, folder in the bundle, what of it is kept: rel path -> "dat" / "file" / None)
        ("HogLord-Gecko-02-Fallout-2-assets.zip", STAGE / "workflow" / "base", base_keeps),
        ("HogLord-Gecko-03-Fallout-1-assets.zip", STAGE / "games" / GAMES["fo1"][0], fo1_keeps),
    ]
    shutil.rmtree(CUT_WORK, ignore_errors=True)
    ZIPS_PUBLIC.mkdir(parents=True, exist_ok=True)
    for zip_name, root, keeps in pieces:
        out = ZIPS_PUBLIC / zip_name
        say(f"{zip_name}: from {root}")
        with zipfile.ZipFile(out, "w", allowZip64=True) as z:
            for p in sorted(root.rglob("*")):
                if not p.is_file():
                    continue
                rel = p.relative_to(root)
                how = keeps(rel)
                arc = "HogLord Gecko/" + p.relative_to(STAGE).as_posix()
                if how == "dat":
                    cut = CUT_WORK / p.relative_to(STAGE)
                    kept, gone = (dat1_cut if is_dat1(p) else dat2_cut)(p, cut)
                    say(f"  {rel}: {kept} kept, {gone} left out")
                    if kept:
                        z.write(cut, arc, compress_type=zipfile.ZIP_STORED)
                elif how == "file":
                    z.write(p, arc, compress_type=zipfile.ZIP_DEFLATED)
        say(f"  {out.stat().st_size / 2**30:.2f} GiB")
        assert out.stat().st_size < 2**31, out
    shutil.rmtree(CUT_WORK, ignore_errors=True)
    return 0


def is_dat1(p: Path) -> bool:
    import struct
    size = p.stat().st_size
    with p.open("rb") as f:
        f.seek(size - 8)
        return struct.unpack("<II", f.read(8))[1] != size


def base_keeps(rel: Path) -> str | None:
    """The working copy of Fallout 2: its archives (the Restoration Project's in mods\\ too) and
    the text files that say how they load; no programs, no sound or music, no saves."""
    parts = [x.lower() for x in rel.parts]
    if parts[-1].endswith(".dat") and (len(parts) == 1 or parts[0] == "mods") and len(parts) <= 2:
        return "dat"
    if parts[0] == "mods" and len(parts) == 2 and parts[1].endswith((".ini", ".txt")):
        return "file"
    if parts == ["fallout2.cfg"]:
        return "file"
    return None


def fo1_keeps(rel: Path) -> str | None:
    """Fallout 1: its two archives and its loose data, less what plays() names; none of the
    manuals, programs, installer files or extras."""
    parts = [x.lower() for x in rel.parts]
    if len(parts) == 1 and parts[0] in ("master.dat", "critter.dat"):
        return "dat"
    if parts[0] == "data" and len(parts) > 1:
        return None if plays("\\".join(parts[1:])) else "file"
    if parts == ["fallout.cfg"]:
        return "file"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", choices=["stage", "zip", "public"])
    step = ap.parse_args().step
    return stage() if step == "stage" else zip_parts() if step == "zip" else public()


if __name__ == "__main__":
    raise SystemExit(main())
