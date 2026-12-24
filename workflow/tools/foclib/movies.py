"""
foclib.movies - the mod's movies: no Fallout 2 movie plays, and the mod's intro plays on New Game (owner, 2026-11-25 for
the demo, 2026-12-02 for the game).

The engine plays its movies from art\\cuts (main.cc): Interplay's logo, the intro and the credits at start (not when
fallout2.cfg [ui] skip_opening_movies=1), the intro and credits on the main menu's Intro button, the intro when the
menu sits idle, and elder.mve on New Game after the character screen. A movie whose file is not there is skipped
(game_movie.cc), so:
  strip_movies   writes a copy of master.dat without Fallout 2's movies (tools/ce_install.py for the game folder,
                 tools/make_demo.py for the demo)
  INTRO_MVE      the mod's intro, the film cut from the game's own scenes and read in Arren's voice, its end in
                 Callum's (docs/INTRO_MOVIE_SCRIPT.md, tools/intro_arren.py), made by
                 python tools/mve_write.py build/movies/intro_arren.mp4 --out build/movies/foc_intro.mve
                 and put in as art\\cuts\\elder.mve (tools/deploy.py)
  srt_to_sve     its narration as text\\english\\cuts\\elder.sve, for players with subtitles on
  intro_cfg      art\\cuts\\elder.cfg: the movie's fades (game_movie.cc movieEffectsLoad reads <movie>.cfg). Fallout 2's
                 own elder.cfg in master.dat faded its Elder movie out at frame 1118, which turned the mod's intro black
                 75 seconds in with the sound still going (owner, 2026-12-04); the mod's fades in at the start and out at
                 its own end
  intro_subpal   art\\cuts\\eldersub.pal: the palette the subtitles are drawn with. The engine draws them in the slot
                 that palette's colour table gives white; Fallout 2's gives 191, which the mod's intro leaves black (its
                 palette fills 159 slots), so the subtitles were black on black. The mod's is the intro's own palette, so
                 white is its brightest colour
"""

from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

from .dat2 import Dat2

ROOT = Path(__file__).resolve().parents[2]
INTRO_MVE = ROOT / "build" / "movies" / "foc_intro.mve"        # mve_write.py's, from build/movies/intro_arren.mp4
INTRO_SRT = ROOT / "build" / "movies" / "intro_arren.srt"      # tools/intro_arren.py's, the same film's lines
MVE_FPS = 1_000_000 / 66732                                     # the game's movies: a frame every 66732 microseconds


def strip_movies(src: Path, dst: Path) -> tuple[int, int]:
    """A copy of a DAT2 archive without its movies (art\\cuts\\*.mve): every other file's packed bytes are copied
    as they are, in the same order. Returns (movies left out, bytes saved). Read back and compared before it is kept."""
    dat = Dat2(src)
    entries = list(dat._entries.values())
    keep = [e for e in entries if not e.name.lower().endswith(".mve")]
    tree = bytearray(struct.pack("<I", len(keep)))
    with src.open("rb") as fin, dst.open("wb") as fout:
        for e in keep:
            fin.seek(e.offset)
            off = fout.tell()
            left = e.packed_size
            while left:
                chunk = fin.read(min(left, 1 << 20))
                if not chunk:
                    sys.exit(f"{src.name}: {e.name} is cut short")
                fout.write(chunk)
                left -= len(chunk)
            name = e.name.encode("cp1252")
            tree += struct.pack("<I", len(name)) + name + struct.pack("<BIII", 1 if e.compressed else 0, e.real_size, e.packed_size, off)
        fout.write(tree)
        fout.write(struct.pack("<II", len(tree), fout.tell() + 8))
    new = Dat2(dst)
    if [e.name for e in keep] != new.names():
        sys.exit(f"{dst.name}: the names do not read back as written")
    for e in keep:
        if dat.read(e.name) != new.read(e.name):
            sys.exit(f"{dst.name}: {e.name} does not read back the same")
    return len(entries) - len(keep), src.stat().st_size - dst.stat().st_size


def srt_to_sve(srt: str) -> str:
    """Subtitles as the engine reads them (movie.cc): "frame:text" a line, each shown until the next; a line with no
    text clears the screen where the narrator pauses."""
    cues = []
    for block in re.split(r"\n\s*\n", srt.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        m = next((re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", ln) for ln in lines if "-->" in ln), None)
        if not m:
            continue
        g = [int(v) for v in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text = " ".join(ln for ln in lines if "-->" not in ln and not ln.isdigit())
        text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("—", ", ").replace("–", ", ")
        cues.append((start, end, text.encode("ascii", "replace").decode("ascii")))
    out = []
    for i, (start, end, text) in enumerate(cues):
        out.append(f"{round(start * MVE_FPS)}:{text}")
        if i + 1 == len(cues) or cues[i + 1][0] - end > 0.6:
            out.append(f"{round(end * MVE_FPS)}:")
    return "\r\n".join(out) + "\r\n"


def intro_sve() -> bytes:
    """elder.sve's bytes, from INTRO_SRT"""
    return srt_to_sve(INTRO_SRT.read_text(encoding="utf-8", errors="replace")).encode("ascii")


def mve_facts(path: Path) -> tuple[int, dict[int, tuple[int, int, int]]]:
    """(frames shown, first palette {slot: six-bit rgb}) of an MVE: op 0x07 shows a frame, op 0x0C sets palette
    slots (movie_lib.cc). Kept beside the movie, keyed by its size and time, as reading it takes a moment."""
    meta = path.with_suffix(".facts.json")
    key = f"{path.stat().st_size} {path.stat().st_mtime_ns}"
    if meta.exists():
        data = json.loads(meta.read_text(encoding="utf-8"))
        if data.get("key") == key:
            return data["frames"], {int(k): tuple(v) for k, v in data["palette"].items()}
    frames, palette = 0, {}
    with path.open("rb") as f:
        if f.read(26)[:20] != b"Interplay MVE File\x1a\x00":
            sys.exit(f"{path.name}: not an MVE")
        while True:
            head = f.read(4)
            if len(head) < 4:
                break
            length, _kind = struct.unpack("<HH", head)
            body = f.read(length)
            i = 0
            while i + 4 <= len(body):
                size, op, _version = struct.unpack_from("<HBB", body, i)
                if op == 0x07:
                    frames += 1
                elif op == 0x0C and not palette:
                    start, count = struct.unpack_from("<HH", body, i + 4)
                    rgb = body[i + 8:i + 8 + 3 * count]
                    palette = {start + k: tuple(rgb[3 * k:3 * k + 3]) for k in range(count)}
                i += 4 + size
    meta.write_text(json.dumps({"key": key, "frames": frames, "palette": {str(k): v for k, v in palette.items()}}),
                    encoding="utf-8")
    return frames, palette


def intro_cfg() -> bytes:
    """elder.cfg for the mod's intro: a fade in over the first two seconds and out over the last two"""
    frames, _ = mve_facts(INTRO_MVE)
    end = max(frames - 30, 31)
    text = ("; the mod's intro (tools/foclib/movies.py intro_cfg): fades in at the start and out at its own end\r\n"
            "[info]\r\ntotal_effects=2\r\n"
            f"effect_frames=0,{end}\r\n\r\n"
            "[0]\r\nfade_type=in\r\nfade_color=0,0,0\r\nfade_steps=30\r\n\r\n"
            f"[{end}]\r\nfade_type=out\r\nfade_color=0,0,0\r\nfade_steps=30\r\n")
    return text.encode("ascii")


def intro_subpal() -> bytes:
    """eldersub.pal for the mod's intro (color.cc colorPaletteLoad): 256 six-bit colours, then the colour table, a slot for
    every 15-bit colour: the nearest of the intro's own colours, so white is its brightest. The engine works out the
    rest of its tables from the palette."""
    _, pal = mve_facts(INTRO_MVE)
    slots = sorted(k for k, v in pal.items() if 1 <= k <= 254 and v != (0, 0, 0))
    if not slots:
        sys.exit(f"{INTRO_MVE.name}: no palette")
    black = min((k for k in pal if 1 <= k <= 254 and pal[k] == (0, 0, 0)), default=0)
    colours = bytearray(768)
    for k, v in pal.items():
        if 0 <= k <= 255:
            colours[3 * k:3 * k + 3] = bytes(v)
    import numpy as np
    have = [black] + slots
    rgb = np.array([pal.get(k, (0, 0, 0)) for k in have], dtype=np.int32)          # (n, 3) six-bit
    c = np.arange(32768, dtype=np.int32)
    want = np.stack([((c >> 10) & 31) * 63 // 31, ((c >> 5) & 31) * 63 // 31, (c & 31) * 63 // 31], axis=1)
    d = ((want[:, None, :] - rgb[None, :, :]) ** 2).sum(axis=2)
    table = np.array(have, dtype=np.uint8)[d.argmin(axis=1)]
    return bytes(colours) + table.tobytes()
