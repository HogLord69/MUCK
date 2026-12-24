#!/usr/bin/env python3
"""
dialogue_art.py - what M.U.C.K.'s dialogue editor draws, from the game's own files, as the engine draws it
(fallout2-ce game_dialog.cc): the dialogue screen (alltlk.frm, with di_talk.frm under it at the bottom), the
dialogue font (font1.aaf, font 101) as a sheet of its letters, the text colours, a talking head's files as strips of
frames in the 388 x 200 head window, a backdrop (art/backgrnd), a critter's own picture for one who talks with no
head, and a voiced line (its .acm decoded, its .lip read as the mouth's frames).

    python tools/dialogue_art.py screen OUT_DIR
    python tools/dialogue_art.py head INDEX OUT_DIR
    python tools/dialogue_art.py backdrop INDEX OUT.png
    python tools/dialogue_art.py critter FID OUT.png
"""
from __future__ import annotations

import json
import re
import struct
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from foclib import GameIndex  # noqa: E402
from foclib.frm import load_palette  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MOD_HEADS = ROOT / "mod" / "data" / "art" / "heads"
MOD_SPEECH = ROOT / "mod" / "data" / "sound" / "speech"
HEAD_REG = ROOT / "mod" / "ids" / "art_heads.txt"
HEAD_FILES = ["nf1", "nf2", "nf3", "gf1", "gf2", "gf3", "bf1", "bf2", "bf3", "ng", "gn", "nb", "bn", "np", "gp", "bp"]
HEAD_W, HEAD_H = 388, 200
# the engine's text colours (color.h): its colour table's nearest to these
COLORS = {"text": 0x00FF00, "hover": 0xFFFF5A, "good": 0x0000FF, "good_hover": 0xFF00FF, "bad": 0xFF0000,
          "bad_hover": 0xFF5252}
HEADERS = [ROOT / "scripts_src" / "headers", ROOT / "scripts_src" / "foc"]


@lru_cache(maxsize=1)
def game() -> GameIndex:
    return GameIndex(pristine=False)


@lru_cache(maxsize=1)
def palette() -> np.ndarray:
    return np.clip(np.array(load_palette(game()), float), 0, 255).astype(np.uint8)


def read(name: str) -> bytes:
    return game().vfs.read(name)


def frm_frames(data: bytes, direction: int = 0) -> list[tuple[int, int, int, int, bytes]]:
    """[(width, height, x offset, y offset, pixels)] of one direction of an FRM"""
    n, = struct.unpack_from(">H", data, 8)
    offs = struct.unpack_from(">6I", data, 0x22)
    pos = 62 + offs[direction]
    out = []
    for _ in range(n):
        w, h, size, ox, oy = struct.unpack_from(">HHIhh", data, pos)
        out.append((w, h, ox, oy, data[pos + 12:pos + 12 + size]))
        pos += 12 + size
    return out


def rgba(w: int, h: int, px: bytes) -> Image.Image:
    """an FRM frame's pixels in colour, colour 0 see-through"""
    idx = np.frombuffer(px, np.uint8).reshape(h, w)
    rgb = palette()[idx]
    alpha = np.where(idx == 0, 0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, alpha]), "RGBA")


def nearest(rgb24: int) -> list[int]:
    """the palette colour the engine's colour table gives for an RGB (its 5-bit form, the nearest of the steady colours)"""
    want = np.array([(rgb24 >> 16) & 0xF8, (rgb24 >> 8) & 0xF8, rgb24 & 0xF8], float)
    pal = palette()[1:229].astype(float)
    return [int(c) for c in pal[int(np.argmin(((pal - want) ** 2).sum(1)))]]


# ---------------------------------------------------------------- the screen and the font
def screen(out: Path) -> dict:
    """the dialogue screen as the engine puts it up with no text: alltlk.frm, di_talk.frm along its foot; and the
    dialogue font's letters"""
    out.mkdir(parents=True, exist_ok=True)
    w, h, _, _, px = frm_frames(read("art\\intrface\\alltlk.frm"))[0]
    shot = Image.new("RGBA", (640, 480), (0, 0, 0, 255))
    shot.alpha_composite(rgba(w, h, px).crop((0, 0, 640, 480)))
    tw, th, _, _, tpx = frm_frames(read("art\\intrface\\di_talk.frm"))[0]
    shot.alpha_composite(rgba(tw, th, tpx), (0, 480 - th))
    shot.convert("RGB").save(out / "screen.png")
    font = read("font1.aaf")
    assert font[:4] == b"AAFF"
    max_h, letter, word, line = struct.unpack_from(">hhhh", font, 4)
    glyphs = [struct.unpack_from(">hhi", font, 12 + i * 8) for i in range(256)]
    data = font[12 + 256 * 8:]
    cell_w = max(1, max(g[0] for g in glyphs))
    sheet = np.zeros((16 * max_h, 16 * cell_w, 4), np.uint8)
    sheet[..., :3] = 255
    for ch, (gw, gh, off) in enumerate(glyphs):
        if gw <= 0 or gh <= 0:
            continue
        g = np.frombuffer(data, np.uint8, gw * gh, off).reshape(gh, gw)
        y0, x0 = (ch // 16) * max_h + (max_h - gh), (ch % 16) * cell_w     # bottom-aligned, as the engine draws it
        sheet[y0:y0 + gh, x0:x0 + gw, 3] = (np.minimum(g, 7).astype(int) * 255 // 7).astype(np.uint8)
    Image.fromarray(sheet, "RGBA").save(out / "font.png")
    info = {"screen": str(out / "screen.png"), "panel_height": th,
            "font": {"sheet": str(out / "font.png"), "cell_width": cell_w, "max_height": max_h,
                     "letter_spacing": letter, "word_spacing": word, "line_spacing": line,
                     "widths": [g[0] for g in glyphs]},
            "colors": {k: nearest(v) for k, v in COLORS.items()}}
    (out / "screen.json").write_text(json.dumps(info), encoding="utf-8")
    return info


# ---------------------------------------------------------------- heads, backdrops, critters
@lru_cache(maxsize=1)
def head_names() -> dict[int, str]:
    """the game's heads by number: heads.lst as the game has it (the mod's deployed), then the mod's own registry
    (a head made since the last deploy is in it)"""
    names = {}
    try:
        for i, ln in enumerate(read("art\\heads\\heads.lst").decode("cp1252", "replace").splitlines()):
            if ln.strip():
                names[i] = ln.split(",")[0].strip().lower()
    except Exception:
        pass
    if HEAD_REG.is_file():
        sys.path.insert(0, str(ROOT / "tools"))
        import port
        start = port.FOC_START["art_heads"] - 1
        for i, e in enumerate(port.registry_slots(HEAD_REG)[1]):
            if e:
                names[start + i] = e.split(",")[0].strip().lower()
    return names


@lru_cache(maxsize=1)
def backdrop_names() -> dict[int, str]:
    out = {}
    for i, ln in enumerate(read("art\\backgrnd\\backgrnd.lst").decode("cp1252", "replace").splitlines()):
        name = ln.split(";")[0].strip()
        if name:
            out[i] = Path(name).stem.lower()
    return out


def define(name: str, depth: int = 0) -> int | None:
    """a script define's number (#define NAME (57), or NAME naming another define), from the headers"""
    if re.fullmatch(r"-?\d+", name.strip()):
        return int(name)
    if depth > 4:
        return None
    rx = re.compile(r"^\s*#define\s+" + re.escape(name.strip()) + r"\s+\(?\s*([-\w]+)\s*\)?", re.M)
    for d in HEADERS:
        for h in sorted(d.glob("*.h")):
            m = rx.search(h.read_text(encoding="utf-8", errors="replace"))
            if m:
                return define(m.group(1), depth + 1)
    return None


def head_file(name: str, f: str) -> bytes | None:
    p = MOD_HEADS / f"{name}{f}.frm"
    if p.is_file():
        return p.read_bytes()
    try:
        return read(f"art\\heads\\{name}{f}.frm")
    except Exception:
        return None


def gestures(frms: dict[str, bytes], out: Path) -> dict:
    """what a head does while it speaks ({mood: its <NAME><mood>a.frm}, art/head3d_src/scripts/head_gestures.py), each mood's
    pieces on one picture: {mood: {"png", "size": the whole head's, "pieces": [[x, y, width, height on the picture, and the x,
    y it goes to on the whole head]]}}"""
    out.mkdir(parents=True, exist_ok=True)
    made = {}
    for mood, data in frms.items():
        pieces = frm_frames(data)
        wide = 7 * pieces[0][0]
        x = y = row = 0
        places = []
        for w, h, _ox, _oy, _px in pieces:
            if x + w > wide:
                x, y, row = 0, y + row, 0
            places.append((x, y))
            x, row = x + w, max(row, h)
        sheet = Image.new("RGBA", (wide, y + row), (0, 0, 0, 0))
        for (w, h, _ox, _oy, px), at in zip(pieces, places):
            sheet.paste(rgba(w, h, px), at)
        png = out / f"gestures_{mood}.png"
        sheet.save(png, compress_level=1)
        made[mood] = {"png": str(png), "size": [pieces[0][0], pieces[0][1]],
                      "pieces": [[*at, w, h, ox, oy] for (w, h, ox, oy, _px), at in zip(pieces, places)]}
    return made


def read_steps(path: Path) -> list[list[int]]:
    """a line's .act or .lid: [[milliseconds, what from then on]]"""
    if not path.is_file():
        return []
    return [[int(n) for n in row.split()[:2]] for row in path.read_text(encoding="ascii").splitlines() if len(row.split()) > 1]


def head(index: int, out: Path) -> dict:
    """a head's files as strips of frames, each in the head window as the engine draws it (bottom-aligned and
    centred, colour 0 see-through), and the voiced lines the mod has for it"""
    name = head_names().get(index)
    if not name:
        raise SystemExit(f"There is no head {index}.")
    out.mkdir(parents=True, exist_ok=True)
    strips = {}
    for f in HEAD_FILES:
        data = head_file(name, f)
        if data is None:
            continue
        frames = frm_frames(data)
        strip = Image.new("RGBA", (HEAD_W * len(frames), HEAD_H), (0, 0, 0, 0))
        for k, (w, h, _ox, _oy, px) in enumerate(frames):
            strip.alpha_composite(rgba(w, h, px), (k * HEAD_W + (HEAD_W - w) // 2, HEAD_H - h))
        strip.save(out / f"{name}{f}.png")
        strips[f] = {"png": str(out / f"{name}{f}.png"), "frames": len(frames)}
    if "nf1" not in strips:
        raise SystemExit(f"The head {name} has no files.")
    speech = MOD_SPEECH / name
    voices = sorted(p.stem.lower() for p in speech.glob("*.acm") if (speech / f"{p.stem}.lip").is_file()) \
        if speech.is_dir() else []
    acts = {m: head_file(name, f"{m}a") for m in "ngb"}
    return {"index": index, "name": name, "strips": strips, "voices": voices, "mods_own": f"{name}nf1.frm" in
            {p.name.lower() for p in MOD_HEADS.glob("*.frm")}, "gestures": gestures(acts, out) if all(acts.values()) else {}}


def backdrop(index: int, out: Path) -> str:
    name = backdrop_names().get(index)
    if not name:
        raise SystemExit(f"There is no backdrop {index}.")
    w, h, _, _, px = frm_frames(read(f"art\\backgrnd\\{name}.frm"))[0]
    out.parent.mkdir(parents=True, exist_ok=True)
    rgba(w, h, px).save(out)
    return str(out)


def critter(fid: int, out: Path) -> str:
    """a critter standing as the game shows it, facing the viewer (its sprite's south-east, frame 0), for a talk with
    no head: the engine then shows the speaker on the map"""
    lines = read("art\\critters\\critters.lst").decode("cp1252", "replace").splitlines()
    base = lines[fid & 0xFFF].split(",")[0].strip().lower()
    w, h, _, _, px = frm_frames(read(f"art\\critters\\{base}aa.frm"), direction=2)[0]
    out.parent.mkdir(parents=True, exist_ok=True)
    rgba(w, h, px).save(out)
    return str(out)


def voice(head_name: str, stem: str, out: Path) -> dict:
    """a voiced line as the game has it: its .acm decoded (tools/acm_to_wav.py, the engine's own decoder) and its
    .lip read as the mouth's frame at each moment; several lines joined by "+" one after another, as the game plays a
    reply put together from them"""
    if "+" in stem:
        return joined_voice(head_name, stem.split("+"), out)
    import acm_to_wav
    # Make Talking Head's scripts, for its .lip reader: this project's, or the critter kit's beside MUCK.exe
    for spot in (ROOT / "art" / "head3d_src" / "scripts", ROOT.parent / "critter_kit" / "art" / "head3d_src" / "scripts"):
        if (spot / "talking_head.py").is_file():
            sys.path.insert(0, str(spot))
            break
    speech = MOD_SPEECH / head_name
    acm, lip = speech / f"{stem}.acm", speech / f"{stem}.lip"
    if not (acm.is_file() and lip.is_file()):
        raise SystemExit(f"The head {head_name} has no voiced line {stem}.")
    out.parent.mkdir(parents=True, exist_ok=True)
    import subprocess
    r = subprocess.run([str(acm_to_wav.build()), str(acm), str(out)], capture_output=True, text=True)
    if r.returncode or not out.is_file():
        raise SystemExit(f"{acm.name} could not be decoded: {(r.stderr or r.stdout).strip()[-300:]}")
    import wave
    with wave.open(str(out), "rb") as w:                  # speech is marked two channels holding one: play it as one
        ch, rate, n = w.getnchannels(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if ch == 2:
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(raw)
        n *= 2
    import talking_head
    return {"wav": str(out), "seconds": round(n / rate, 2), "mouths": talking_head.read_lip(lip),
            "act": read_steps(speech / f"{stem}.act"), "lid": read_steps(speech / f"{stem}.lid")}


PAUSE_MS = 350              # between two lines of a reply: kPauseBetweenLines, the engine's game_dialog.cc


def joined_voice(head_name: str, stems: list[str], out: Path) -> dict:
    """a reply's lines in one sound, with the engine's pause between them, and their mouths, gestures and eyes after one
    another; the face is at rest in the pause"""
    import wave
    parts = [voice(head_name, s, out.with_name(f"{s}.wav")) for s in stems]
    sound, at, rate = b"", 0, 22050
    track = {"mouths": [], "act": [], "lid": []}
    for k, part in enumerate(parts):
        with wave.open(part["wav"], "rb") as w:
            rate = w.getframerate()
            sound += w.readframes(w.getnframes())
        for name, steps in track.items():
            mine = [list(s) for s in part[name]] or [[0, 0]]
            steps += [[at + ms, what] for ms, what in mine]
        at = len(sound) * 1000 // (2 * rate)
        if k + 1 < len(parts):
            for steps in track.values():
                steps.append([at, 0])
            sound += bytes(2 * (rate * PAUSE_MS // 1000))
            at = len(sound) * 1000 // (2 * rate)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(sound)
    return {"wav": str(out), "seconds": round(len(sound) / (2 * rate), 2), **track}


def main() -> int:
    cmd = sys.argv[1]
    if cmd == "screen":
        print(json.dumps(screen(Path(sys.argv[2]))))
    elif cmd == "head":
        print(json.dumps(head(int(sys.argv[2]), Path(sys.argv[3]))))
    elif cmd == "backdrop":
        print(backdrop(int(sys.argv[2]), Path(sys.argv[3])))
    elif cmd == "critter":
        print(critter(int(sys.argv[2], 0), Path(sys.argv[3])))
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
