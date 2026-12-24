#!/usr/bin/env python3
"""
make_bundle.py - everything a release of M.U.C.K. gives besides the program: the assets of Fallout 2 (with the Restoration
Project Unofficial), Fallout 1 and six total conversions, and the list its installer downloads by. Every release carries all
of them, so whoever downloads it has every game in M.U.C.K. with nothing to set up.

    python bundle/make_bundle.py stage                    # copies the games from their installs into <out>/HogLord Gecko
    python bundle/make_bundle.py games                    # <out>/part2/MUCK-part-2-games.zip, all eight games in one file
    python bundle/make_bundle.py list TAG VERSION PART1   # <out>/release/MUCK-parts.json and Install-MUCK.bat
    python bundle/make_bundle.py zip                      # the games whole, for the owner's own use only

A release is two parts and the installer. MUCK-part-1-program.zip is the program, whole by itself with a Fallout 2 of one's own:
unzip it and open MUCK.exe. MUCK-part-2-games.zip is the games. "Install MUCK.bat" downloads both by MUCK-parts.json (their
sizes and SHA-256), checks them, puts them into one MUCK folder and updates it later by the part that changed; a part that lies
beside it is used instead of downloaded. The games change only when a game or this file does: the same part 2 goes into release
after release, and who has it is not asked to download it again. It brings workflow/config.full.json, by which M.U.C.K. finds
the games beside it the first time it is opened (src/ui/assets/BundledSetup.h).

GitHub takes no file of 2 GiB or more, and most of the games are mods of Fallout 2 that carry its art again. So part 2 holds
every picture once: games.bin is the different pieces one after another, games.json says which make up each file, and
join_games.py, in the zip too, writes the files from them (the installer runs it with part 1's Python). An archive (.dat) is
taken apart into its files for this and put together again with the same files in the same order.

The assets leave out of the original games everything that plays them: every script (the game's logic), the dialogue and
cutscene text, sound and speech, the movies, the premade characters, and every program (fallout2.exe, sfall, the resolution
patch), with the music, saves and manuals. Art, protos, maps, tiles, palettes, fonts, the item and interface text and the list
of scripts' names stay, so M.U.C.K. and the map tools read the games as before and nobody can play them from these files. The
total conversions are their data without sound, music, movies, manuals (.pdf) or programs, and without the backup copies their
installs have beside the real files. Nothing of the player's own goes in: no saves, crash dumps or installer records.

The folders named below are mine: set them to where your games are. Run with any Python 3.10+; the games are only read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mmap
import os
import shutil
import struct
import subprocess
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]                 # the gecko checkout
OUT = Path(r"F:\FOCMod\build\private_bundle")
STAGE = OUT / "HogLord Gecko"
ZIPS = OUT / "zips"
RELEASES = Path(r"F:\FOCMod\build")                        # muck_release_<date>\MUCK, newest wins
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
SOUND_EXT = (".mve", ".acm", ".avi", ".mp3", ".ogg", ".wav", ".mp4", ".bik")
SKIP_EXT = (".exe", ".dll", *SOUND_EXT)
# what a mod's install has beside the game: backup copies, manuals, and the folder its English translation was made in
LEFTOVER_EXT = (".orig", ".backup", ".pdf")
LEFTOVER_DIRS = {"_english_port"}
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
    release = sorted(p for p in RELEASES.glob("muck_release_*") if (p / "MUCK" / "MUCK.exe").is_file())[-1] / "MUCK"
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
    shutil.copy2(REPO / "bundle" / "Map workflow.bat", STAGE / "Map workflow.bat")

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
    cfg = {"bundle": True, "fallout2": "base", "base": "base", "gecko": "../MUCK.exe", "games": games}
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
    shutil.copy2(REPO / "bundle" / "Unpack.bat", ZIPS / "Unpack.bat")
    return 0


# --- the original games as assets only -------------------------------------------------------

PART2 = OUT / "part2"
RELEASE = OUT / "release"
# what the installer calls each game, its folder in the bundle
GAME_FOLDERS = [
    ("Fallout 2 and the Restoration Project", "workflow/base"),
    ("Fallout 1", "games/Fallout 1"),
    ("Fallout: Sonora", "games/Fallout Sonora"),
    ("Fallout: Nevada", "games/Fallout Nevada"),
    ("Nevada Mod (Extended)", "games/Nevada Mod (Extended)"),
    ("Olympus 2207", "games/Olympus 2207"),
    ("Fallout 1.5: Resurrection", "games/Fallout Resurrection"),
    ("Fallout: Story of the Jackal", "games/Story of the Jackal"),
]
PROGRAM = "MUCK-part-1-program.zip"
GAMES_ZIP = "MUCK-part-2-games.zip"
# the parts of the releases up to muck-2026-12-19, a zip a game. An install that has all eight has the games: it is not
# asked for part 2.
BEFORE = {
    "MUCK-assets-Fallout-2.zip": "A3AA03A9722E8FB83C1F0425E593C4AEC2320B781998C44D35BF0DC0A06A7A33",
    "MUCK-assets-Fallout-1.zip": "853E26BFC41AFEA94084956D05B4DC26C7A003501399EFADA58E120B265831DC",
    "MUCK-assets-Sonora.zip": "F01D11E2B5408B861CB47E3843B604ADEB31DBFE503BE6354C68ABC24847A7E2",
    "MUCK-assets-Nevada.zip": "7B47CA680E128EBA29AB3301BA96DC10D58B467FB0150248FCA425E908844357",
    "MUCK-assets-Nevada-Extended.zip": "242F6298A3484092CAA9E5C03716D6191E4143891519A9EE9E7668D31D5D1195",
    "MUCK-assets-Olympus-2207.zip": "26357E9B6FEA26D7A3477DC48A01A1C0629497853D354E28FA8665B0AC559837",
    "MUCK-assets-Resurrection.zip": "3485975061FA38D9B4876BC19E8EB80082F292503C8D178C8BF8D6D01C5BB322",
    "MUCK-assets-Story-of-the-Jackal.zip": "9F20AAD3350068042D33D6C8C61465B93896E054AE325E773D899412053BBE2C",
}
ADDRESS = "https://github.com/HogLord69/MUCK/releases/download"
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


def leftover(rel: Path) -> bool:
    parts = [p.lower() for p in rel.parts]
    return any(p in LEFTOVER_DIRS for p in parts[:-1]) or parts[-1].endswith(LEFTOVER_EXT)


def dat2_entries(blob) -> list[tuple[bytes, int, int, int, int]] | None:
    """(name, packed?, size, packed size, where) of every file in a DAT2, in its order; None when it is not one"""
    size = len(blob)
    if size < 12:
        return None
    tree_size, total = struct.unpack_from("<II", blob, size - 8)
    if total != size or not 4 <= tree_size <= size - 8:
        return None
    p = size - 8 - tree_size
    (count,) = struct.unpack_from("<I", blob, p)
    p, entries = p + 4, []
    for _ in range(count):
        (nlen,) = struct.unpack_from("<I", blob, p)
        raw = bytes(blob[p + 4:p + 4 + nlen])
        entries.append((raw, *struct.unpack_from("<BIII", blob, p + 4 + nlen)))
        p += 4 + nlen + 13
    assert p == size - 8, "a DAT2 whose list has the wrong length"
    return entries


class Store:
    """games.bin as it is written: every different content once. A content is known by the hash of its bytes unpacked, so the
    same picture is found again however an archive's maker packed it."""

    def __init__(self, out):
        self.out, self.at = out, 0
        self.packed: dict[bytes, tuple[int, int]] = {}      # zlib's stream of a content
        self.plain: dict[bytes, tuple[int, int]] = {}       # a content as it is, where packing saves nothing

    def add(self, data) -> tuple[int, int]:
        where = (self.at, len(data))
        self.out.write(data)
        self.at += len(data)
        return where

    def stream(self, key: bytes, stream: bytes) -> tuple[tuple[int, int], bytes]:
        """the zlib stream of a content for an archive, which holds it packed: STREAM, or the one that is here. (where, it)"""
        if key not in self.packed:
            self.packed[key] = self.add(stream)
            return self.packed[key], stream
        return self.packed[key], self.read(self.packed[key])

    def content(self, key: bytes, data) -> list[int]:
        """the run that gives a content unpacked"""
        if key not in self.packed and key not in self.plain:
            stream = zlib.compress(data, 9)
            if len(stream) < len(data) * 0.97:
                self.packed[key] = self.add(stream)
            else:
                self.plain[key] = self.add(data)
        if key in self.packed:
            return [*self.packed[key], len(data)]
        return list(self.plain[key])


def key_of(data) -> bytes:
    return hashlib.blake2b(data, digest_size=20).digest()


def merged(runs: list[list[int]]) -> list[list[int]]:
    out: list[list[int]] = []
    for r in runs:
        if not r[1]:
            continue
        if out and len(r) == 2 and len(out[-1]) == 2 and out[-1][0] + out[-1][1] == r[0]:
            out[-1][1] += r[1]
        else:
            out.append(list(r))
    return out


def take_dat2(blob, entries, gone, store: Store, pool) -> tuple[list[list[int]], int, str, int]:
    """An archive as runs of the store: the entries GONE does not name, in their order (the engine searches it sorted), and
    the list of them that ends it. (runs, its size, its SHA-256, how many files were left out)"""
    kept = [e for e in entries if not gone(e[0].decode("cp1252", "replace"))]

    def look(e):
        _raw, comp, real, packed, off = e
        data = bytes(blob[off:off + packed])
        assert len(data) == packed, f"{e[0]!r} runs past the end"
        if not comp:
            assert real == packed, e[0]
            return key_of(data), data, None
        whole = zlib.decompress(data)
        assert len(whole) == real, f"{e[0]!r} unpacks to another size"
        return key_of(whole), None, data

    runs, at, digest, tree = [], 0, hashlib.sha256(), bytearray(struct.pack("<I", len(kept)))
    for i in range(0, len(kept), 2048):                     # some at a time: an archive unpacked is over a gigabyte
        part = kept[i:i + 2048]
        for (raw, comp, real, _packed, _off), (key, data, stream) in zip(part, pool.map(look, part)):
            if comp:
                where, stream = store.stream(key, stream)
                run, length = list(where), len(stream)
                digest.update(stream)
            elif not real:
                run, length = [0, 0], 0
            else:
                run, length = store.content(key, data), real
                digest.update(data)
            tree += struct.pack("<I", len(raw)) + raw + struct.pack("<BIII", comp, real, length, at)
            runs.append(run)
            at += length
    end = bytes(tree) + struct.pack("<II", len(tree), at + len(tree) + 8)
    digest.update(end)
    runs.append(store.content(key_of(end), end))
    return merged(runs), at + len(end), digest.hexdigest(), len(entries) - len(kept)


def dat1_cut(src: Path, dst: Path) -> tuple[int, int]:
    """src without the entries plays() names, for Fallout 1's DAT1 (big-endian, a directory list then each directory's files,
    offsets from the start of the file). A directory left with no files is dropped; the header's
    and each directory's other fields are kept as they were."""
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


READ_ME = """This is part 2 of M.U.C.K., the games' maps and art, packed so that every picture is in it once.
Unzipping it by hand does not give the games.

Put this zip beside Install-MUCK.bat, unopened, and double-click Install-MUCK.bat. It uses the zip instead
of downloading it, and puts everything in place. Part 1 (the program) can lie beside it too.
https://github.com/HogLord69/MUCK/releases/latest
"""


def games_part() -> int:
    """Part 2: the original games as assets only (see the top of this file), the total conversions as stage() took them, less
    sound, movies, manuals and backup copies. Times are fixed, so the same games give the same zip, byte for byte."""
    shutil.rmtree(CUT_WORK, ignore_errors=True)
    PART2.mkdir(parents=True, exist_ok=True)
    out = PART2 / GAMES_ZIP
    half = out.with_suffix(".making")
    files, held = [], 0

    def info(name: str, how: int) -> zipfile.ZipInfo:
        i = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
        i.compress_type, i.external_attr = how, 0o644 << 16
        return i

    with half.open("w+b") as raw, zipfile.ZipFile(raw, "w", allowZip64=True) as z, ThreadPoolExecutor(4) as pool:
        z.writestr(info("READ ME FIRST.txt", zipfile.ZIP_DEFLATED), READ_ME.replace("\n", "\r\n"))
        z.writestr(info("join_games.py", zipfile.ZIP_DEFLATED), (REPO / "bundle" / "join_games.py").read_bytes().replace(b"\r\n", b"\n"))
        with z.open(info("games.bin", zipfile.ZIP_STORED), "w", force_zip64=True) as t:
            store = Store(t)
            store.read = Reader(raw, raw.tell())
            for what, folder in GAME_FOLDERS:
                root = STAGE / folder
                assert root.is_dir(), f"{root} is not there: run stage first"
                original = {"workflow/base": base_keeps, "games/Fallout 1": fo1_keeps}.get(folder)
                before, n, cut_files, size = store.at, 0, 0, 0
                for p in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
                    if not p.is_file():
                        continue
                    rel = p.relative_to(root)
                    if original:
                        how = original(rel)
                    else:
                        how = None if players_own(rel) or leftover(rel) or rel.name.lower().endswith(SKIP_EXT) else "file"
                    if not how:
                        cut_files += 1
                        continue
                    arc = f"{folder}/{rel.as_posix()}"
                    if how == "dat" and is_dat1(p):
                        dat1_cut(p, CUT_WORK / folder / rel)
                        p = CUT_WORK / folder / rel
                    if p.stat().st_size == 0:
                        files.append([arc, 0, hashlib.sha256().hexdigest(), []])
                        continue
                    with p.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as blob:
                        entries = dat2_entries(blob) if rel.name.lower().endswith(".dat") else None
                        assert entries is not None or how != "dat" or original is fo1_keeps, f"{p} is not an archive"
                        if entries is not None:
                            gone = plays if original else (lambda name: name.lower().endswith(SOUND_EXT))
                            runs, length, digest, less = take_dat2(blob, entries, gone, store, pool)
                            if less == len(entries) and original:
                                continue
                            cut_files += less
                        else:
                            data = bytes(blob)
                            runs, length, digest = [store.content(key_of(data), data)], len(data), hashlib.sha256(data).hexdigest()
                    files.append([arc, length, digest, runs])
                    n += 1
                    size += length
                held += size
                say(f"  {what}: {n} files, {size / 2**20:.0f} MB, of which {(store.at - before) / 2**20:.0f} are new; {cut_files} left out")
            # what is beside the program, for M.U.C.K. to set itself up by: the last file, so it is there when all are
            games = {key: f"../games/{name}" for key, (name, _src) in GAMES.items()}
            cfg = json.dumps({"bundle": True, "fallout2": "base", "base": "base", "gecko": "../MUCK.exe", "games": games}, indent=2) + "\n"
            data = cfg.encode()
            files.append(["workflow/config.full.json", len(data), hashlib.sha256(data).hexdigest(), [store.content(key_of(data), data)]])
        z.writestr(info("games.json", zipfile.ZIP_DEFLATED), json.dumps({"format": 1, "files": files}, separators=(",", ":"), ensure_ascii=False))
    shutil.rmtree(CUT_WORK, ignore_errors=True)
    names = [f[0].lower() for f in files]
    assert len(set(names)) == len(names), "a file twice"
    size = half.stat().st_size
    say(f"{GAMES_ZIP}: {size / 2**30:.2f} GiB, {len(files)} files, {held / 2**30:.2f} GiB when put in place")
    assert size < 2**31, "GitHub takes no file of 2 GiB or more"
    half.replace(out)
    return 0


class Reader:
    """what is in games.bin already, read back while it is being written"""

    def __init__(self, raw, start: int):
        self.raw, self.start = raw, start

    def __call__(self, run) -> bytes:
        self.raw.flush()
        at = self.raw.tell()
        self.raw.seek(self.start + run[0])
        data = self.raw.read(run[1])
        self.raw.seek(at)
        assert len(data) == run[1]
        return data


def parts_list(tag: str, version: str, program: Path) -> int:
    """What the installer downloads by: release TAG's two parts, their sizes, their sizes in place and their SHA-256.

    The updaters of installs up to muck-2026-12-19 read "parts" only and unzip each whole, so that is the program alone: their
    games stay as they are, and they get today's installer with it. "games" is for that one."""
    def part(path: Path, name: str, what: str, replaces: list[str]) -> dict:
        assert path.is_file(), f"{path} is not there. Every release carries both parts."
        digest = hashlib.sha256()
        with path.open("rb") as f:
            while block := f.read(1 << 22):
                digest.update(block)
        size = path.stat().st_size
        assert size < 2**31, f"{path}: GitHub takes no file of 2 GiB or more"
        return {"name": name, "what": what, "size": size, "unpacked": 0, "sha256": digest.hexdigest().upper(), "replaces": replaces}

    one = part(program, PROGRAM, "M.U.C.K. itself (if it has no games yet, run Update MUCK.bat in its folder once)", ["MUCK-windows-x64.zip"])
    one["label"] = "M.U.C.K. itself, its Python, its Blender and the map workflow"
    with zipfile.ZipFile(program) as z:
        assert all(n.startswith("MUCK/") for n in z.namelist()), f"{program} does not unpack into MUCK/"
        assert "MUCK/python/python.exe" in z.namelist(), "part 2 is put in place with part 1's Python"
        one["unpacked"] = sum(i.file_size for i in z.infolist())
    two = part(PART2 / GAMES_ZIP, GAMES_ZIP, "the maps and art of " + ", ".join(what for what, _ in GAME_FOLDERS), list(BEFORE))
    two["label"], two["join"], two["same"] = "the maps and art of eight games", "join_games.py", BEFORE
    with zipfile.ZipFile(PART2 / GAMES_ZIP) as z:
        two["unpacked"] = sum(f[1] for f in json.loads(z.read("games.json"))["files"])
        assert z.read("join_games.py") == (REPO / "bundle" / "join_games.py").read_bytes().replace(b"\r\n", b"\n"), "part 2 has an older join_games.py"
    RELEASE.mkdir(parents=True, exist_ok=True)
    (RELEASE / "MUCK-parts.json").write_text(json.dumps(
        {"version": version, "tag": tag, "address": f"{ADDRESS}/{tag}", "parts": [one], "games": two}, indent=1) + "\n", encoding="utf-8")
    shutil.copy2(REPO / "bundle" / "Install MUCK.bat", RELEASE / "Install-MUCK.bat")     # GitHub gives a space in a name a dot
    for p in (one, two):
        say(f"  {p['name']}: {p['size'] / 2**20:.0f} MB, {p['unpacked'] / 2**20:.0f} in place")
    say(f"{(one['size'] + two['size']) / 2**30:.2f} GiB to download, {(one['unpacked'] + two['unpacked']) / 2**30:.2f} in place -> {RELEASE}")
    return 0


def is_dat1(p: Path) -> bool:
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
    ap.add_argument("step", choices=["stage", "zip", "games", "list"])
    ap.add_argument("rest", nargs="*", help="for list: the release's tag, its version's name, and part 1")
    a = ap.parse_args()
    if a.step == "list":
        if len(a.rest) != 3:
            ap.error("list needs TAG VERSION PART1")
        return parts_list(a.rest[0], a.rest[1], Path(a.rest[2]))
    return {"stage": stage, "zip": zip_parts, "games": games_part}[a.step]()


if __name__ == "__main__":
    raise SystemExit(main())
