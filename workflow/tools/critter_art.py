#!/usr/bin/env python3
"""
critter_art.py - a critter's sounds, its picture in the aimed shot window, and its sprite as sprite sheets: what
M.U.C.K.'s "Sounds, Aimed Shot and Sprite Sheets" window runs, for any critter the game has.

    python tools/critter_art.py open SPRITE                        # its animations, its sounds, its aimed shot picture
    python tools/critter_art.py sheet SPRITE FOLDER [--by facing] [--codes AA,AB] [--scale 2] [--moving]
    python tools/critter_art.py sounds-like SPRITE OTHER [--all]   # every sound OTHER has, for SPRITE too
    python tools/critter_art.py sound SPRITE CODE FILE             # a recording for one moment (.wav, .mp3, .ogg, .acm)
    python tools/critter_art.py silence SPRITE CODE                # the mod's own sound for it taken away again
    python tools/critter_art.py play SPRITE CODE OUT.wav           # what the game plays then
    python tools/critter_art.py aimed SPRITE [--fallout2 [OTHER] | --spots JSON | --picture FILE | --remove]

SOUNDS. The game plays sound\\sfx\\<sprite><code>.ACM: the sprite's name and the code of what it is doing, so a sprite
with a new name is silent until it has files of its own (game_sound.cc sfxBuildCharName). People are the exception: a name
beginning with H or N and then M or F falls back to HMXXXX or HFXXXX, Fallout 2's man and woman. MOMENTS lists the codes.
They go into mod/data/sound/sfx, 22050 Hz, one channel, as Fallout 2's own. M.U.C.K.'s full download brings Fallout 2 without
its sounds; there they are read from the user's own Fallout 2 (own_fallout2), the one Play starts or where GOG or Steam put it.

SPRITE SHEETS are .png files with a clear background, one for each animation: a row for each facing and a column for each
frame, every cell one size and the critter's own spot on the ground at the same point of each. Beside each is a .json with the
cell's size, that point, the frames a second, and how far the game moves the critter with each frame. --by facing makes six
sheets instead, one for each facing with an animation to a row, each row with its own cell size and its top (y) in the .json.
A walk is drawn in place unless --moving.

THE AIMED SHOT PICTURE is <sprite>NA.FRM (art/critter_maker_src/scripts/aimed_shot.py). People, power armour and super
mutants have Fallout 2's own picture of a man (--fallout2; with a sprite's name, that sprite's own picture). With no option
one is drawn from the critter's standing sprite, for a creature; one made from a 3D model has got it from the model already.

Fallout 2 and every mod's files are only read. What is written goes into the mod's folder, and `python tools/deploy.py`
(M.U.C.K.'s Apply New Art) puts it in the game.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from foclib import GameIndex  # noqa: E402
from foclib.vfs import GameVFS  # noqa: E402
from foclib.frm import load_palette, read_frm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "mod" / "data" / "art" / "critters"
SFX = ROOT / "mod" / "data" / "sound" / "sfx"
WORK = Path(os.environ.get("FOC_GECKO_ASSETS_WORK") or ROOT / "build" / "gecko_assets") / "critter_art"
RATE = 22050
FACINGS = ("NE", "E", "SE", "SW", "W", "NW")

NAMES = {
    "AA": "stand", "AB": "walk", "AE": "climb a ladder", "AK": "pick up", "AL": "use", "AN": "dodge",
    "AO": "hit from the front", "AP": "hit from behind", "AQ": "punch", "AR": "kick", "AS": "throw", "AT": "run",
    "BA": "fall on the back", "BB": "fall on the face", "CH": "get up from the face", "CJ": "get up from the back",
    "BD": "death: big hole", "BE": "death: charred", "BF": "death: chunks", "BG": "death: riddled",
    "BH": "death: electrified", "BI": "death: cut in half", "BJ": "death: burned away", "BK": "death: electrified away",
    "BL": "death: blown apart", "BM": "death: melted", "BN": "death: burning", "BO": "bleed on the back",
    "BP": "bleed on the face", "NA": "aimed shot picture",
}
ACT = {"A": "stand", "B": "walk", "C": "draw", "D": "put away", "E": "dodge", "F": "thrust", "G": "swing", "H": "aim",
       "I": "lower", "J": "single shot", "K": "burst", "L": "flame", "M": "throw"}
WEAPON = {"D": "knife", "E": "club", "F": "hammer", "G": "spear", "H": "pistol", "I": "SMG", "J": "rifle",
          "K": "big gun", "L": "minigun", "M": "rocket launcher"}
WALKS = {"AB", "AE", "AT"} | {w + "B" for w in WEAPON}

# the moments a critter makes a sound at: (code, what it is, the animation it needs)
MOMENTS = [
    ("AA", "Standing about, now and then", "AA"), ("AQ", "Its first attack", "AQ"), ("AR", "Its second attack", "AR"),
    ("AS", "Its third attack, or a throw", "AS"), ("ZQ", "Its first attack hits", "AQ"),
    ("ZR", "Its second attack hits", "AR"), ("AN", "Dodging", "AN"), ("AO", "Hit from the front", "AO"),
    ("AP", "Hit from behind", "AP"), ("YA", "Knocked out, falling on its back", "BA"),
    ("YB", "Knocked out, falling on its face", "BB"), ("ZA", "Dying, falling on its back", "BA"),
    ("ZB", "Dying, falling on its face", "BB"), ("BA", "Knocked down on its back", "BA"),
    ("BB", "Knocked down on its face", "BB"), ("CJ", "Getting up from its back", "CJ"),
    ("CH", "Getting up from its face", "CH"), ("BD", "Death: a big hole", "BD"), ("BE", "Death: charred", "BE"),
    ("BF", "Death: chunks", "BF"), ("BG", "Death: riddled", "BG"), ("BH", "Death: electrified", "BH"),
    ("BI", "Death: cut in half", "BI"), ("BJ", "Death: burned away", "BJ"), ("BK", "Death: electrified away", "BK"),
    ("BL", "Death: blown apart", "BL"), ("BM", "Death: melted", "BM"), ("BN", "Death: burning", "BN"),
]


class Refused(Exception):
    pass


def label(code: str) -> str:
    if code in NAMES:
        return NAMES[code]
    if code[0] == "R":
        return "body: " + NAMES.get("B" + code[1], code).replace("death: ", "")
    return f"{WEAPON.get(code[0], code[0])}: {ACT.get(code[1], code[1])}"


def game() -> GameIndex:
    """the game as it is with the mod on it; what was made since the last deploy is read from the mod's own folder"""
    return GameIndex(pristine=False)


def sprites(gi) -> list[str]:
    """every critter sprite's name in the art list, the mod's own list first where it is newer than the deployed one"""
    out = []
    for ln in gi.vfs.read("art\\critters\\critters.lst").decode("cp1252", "replace").splitlines():
        out.append(ln.split(",")[0].strip().lower())
    own = ROOT / "mod" / "ids" / "art_critters.txt"
    if own.is_file():
        for ln in own.read_text(encoding="utf-8", errors="replace").splitlines():
            name = ln.split(",")[0].strip().lower()
            if name and not name.startswith("#") and name not in out:
                out.append(name)
    return out


def check(sprite: str) -> str:
    sprite = sprite.strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,7}", sprite):
        raise Refused(f"{sprite!r} is not a sprite's name.")
    return sprite


def palette(np, gi):
    """the game's 256 colours; the slots color.pal leaves unused say 255 where 63 is the most, so they are held to white"""
    return np.clip(np.array(load_palette(gi)), 0, 255).astype(np.uint8)


def art(gi, name: str) -> bytes | None:
    """a sprite file: the mod's own, else the game's"""
    own = ART / name
    if own.is_file():
        return own.read_bytes()
    try:
        return gi.vfs.read(f"art\\critters\\{name}")
    except Exception:  # noqa: BLE001 - not there
        return None


def animation(gi, sprite: str, code: str) -> dict | None:
    """{facing: (frames, shift)}, the frames a second and the action frame, from one .frm or its .fr0 to .fr5"""
    data = art(gi, f"{sprite}{code.lower()}.frm")
    if data:
        f = read_frm(data)
        return {"fps": f.fps or 10, "action": f.action_frame, "count": f.frames_per_dir,
                "facings": {d: (f.frames(d), (f.shift_x[d], f.shift_y[d])) for d in range(6)}}
    out = {"facings": {}}
    for d in range(6):
        data = art(gi, f"{sprite}{code.lower()}.fr{d}")
        if data:
            f = read_frm(data)
            out.update(fps=f.fps or 10, action=f.action_frame, count=f.frames_per_dir)
            out["facings"][d] = (f.frames(0), (f.shift_x[0], f.shift_y[0]))
    return out if out["facings"] else None


def codes(gi, sprite: str) -> list[str]:
    """the animations a sprite has, in the order the game's own files are named"""
    have = set()
    rx = re.compile(re.escape(sprite) + r"([a-z]{2})\.fr[m0]$")
    if ART.is_dir():
        for p in ART.glob(f"{sprite}*"):
            m = rx.match(p.name.lower())
            if m:
                have.add(m[1].upper())
    start = f"art\\critters\\{sprite}"
    for n in gi.vfs.names():
        n = n.lower().replace("/", "\\")
        if n.startswith(start):
            m = rx.match(n.rsplit("\\", 1)[1])
            if m:
                have.add(m[1].upper())
    return sorted(have)


# ---------------------------------------------------------------------------------------------------- sprite sheets
def places(frames, shift, code: str, moving: bool):
    """where each frame's left top corner lies from the critter's spot on the ground, and how far it has moved"""
    x, y = shift
    at, moves = [], []
    for f in frames:
        x, y = x + f.x, y + f.y
        at.append([x, y])
        moves.append([f.x, f.y])
    if code in WALKS and not moving and len(frames) > 1:
        # the walk carries it over the ground: that taken out, a step the same for every frame, it walks in place
        n = len(frames)
        t = [i - (n - 1) / 2 for i in range(n)]
        for k in (0, 1):
            mean = sum(a[k] for a in at) / n
            step = sum(ti * (a[k] - mean) for ti, a in zip(t, at)) / sum(ti * ti for ti in t)
            for i in range(n):
                at[i][k] = at[i][k] - step * (i - 0)
    out = []
    for (px, py), f in zip(at, frames):
        out.append((round(px) - f.width // 2, round(py) - f.height + 1))
    return out, moves


def cell_picture(np, frame, pal):
    a = np.frombuffer(frame.pixels, np.uint8).reshape(frame.height, frame.width)
    out = np.zeros((frame.height, frame.width, 4), np.uint8)
    out[..., :3] = pal[a]
    out[..., 3] = np.where(a > 0, 255, 0)
    out[a == 0] = 0
    return out


def sheet_of(np, rows, pal, scale: int):
    """rows: [[(frame, left, top), ...]], every cell one size -> (picture, the cell, the ground point in it)"""
    from PIL import Image
    cells = [c for r in rows for c in r if c]
    x0, y0 = min(c[1] for c in cells), min(c[2] for c in cells)
    x1 = max(c[1] + c[0].width for c in cells)
    y1 = max(c[2] + c[0].height for c in cells)
    x0, y0, x1, y1 = min(x0, 0) - 1, min(y0, 0) - 1, max(x1, 1) + 1, max(y1, 1) + 1
    w, h = x1 - x0, y1 - y0
    wide = max(len(r) for r in rows)
    out = np.zeros((h * len(rows), w * wide, 4), np.uint8)
    for j, r in enumerate(rows):
        for i, c in enumerate(r):
            if not c or not c[0].width:
                continue
            f, left, top = c
            y, x = j * h + top - y0, i * w + left - x0
            out[y:y + f.height, x:x + f.width] = cell_picture(np, f, pal)
    im = Image.fromarray(out)
    if scale > 1:
        im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    return im, [w * scale, h * scale], [-x0 * scale, -y0 * scale]


def sheets(sprite: str, folder: Path, by: str = "animation", only=None, scale: int = 1, moving: bool = False) -> dict:
    """a critter's sprite as .png sheets with a clear background, and a .json beside each"""
    import numpy as np
    from PIL import Image
    gi = game()
    sprite = check(sprite)
    have = [c for c in codes(gi, sprite) if c != "NA"]
    if only:
        lacking = [c for c in only if c not in have]
        if lacking:
            raise Refused(f"{sprite} has no {', '.join(lacking)}.")
        have = [c for c in have if c in only]
    if not have:
        raise Refused(f"The game has no sprite called {sprite}.")
    if not 1 <= scale <= 8:
        raise Refused("A sheet is made 1 to 8 times the game's size.")
    pal = palette(np, gi)
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    made, largest = [], 0

    def write(name: str, im, about: dict) -> None:
        nonlocal largest
        im.save(folder / f"{name}.png")
        (folder / f"{name}.json").write_text(json.dumps(about, indent=1), encoding="utf-8")
        made.append(f"{name}.png")
        largest = max(largest, *im.size)

    loaded = {c: animation(gi, sprite, c) for c in have}
    loaded = {c: a for c, a in loaded.items() if a}
    if by == "facing":
        for d, facing in enumerate(FACINGS):
            rows, about = [], []
            for c, a in loaded.items():
                if d not in a["facings"]:
                    continue
                frames, shift = a["facings"][d]
                at, moves = places(frames, shift, c, moving)
                about.append({"row": len(rows), "code": c, "animation": label(c), "frames": len(frames), "fps": a["fps"],
                              "action_frame": a["action"], "moves": moves})
                rows.append([(f, x, y) for f, (x, y) in zip(frames, at)])
            if rows:
                # each animation's cells their own size: a death thrown far apart would make every cell as wide
                strips = [sheet_of(np, [r], pal, scale) for r in rows]
                im = Image.new("RGBA", (max(s[0].width for s in strips), sum(s[0].height for s in strips)))
                y = 0
                for (strip, cell, ground), says in zip(strips, about):
                    im.paste(strip, (0, y))
                    says.update(y=y, cell=cell, ground=ground)
                    y += strip.height
                write(f"{sprite}_{facing}", im, {"sprite": sprite, "facing": facing, "scale": scale,
                                                 "in_place": not moving, "rows": about})
    else:
        for c, a in loaded.items():
            rows, moves = [], {}
            for d in range(6):
                if d in a["facings"]:
                    frames, shift = a["facings"][d]
                    at, moves[FACINGS[d]] = places(frames, shift, c, moving)
                    rows.append([(f, x, y) for f, (x, y) in zip(frames, at)])
            im, cell, ground = sheet_of(np, rows, pal, scale)
            write(f"{sprite}_{c}_{re.sub(r'[^a-z0-9]+', '_', label(c).lower()).strip('_')}", im,
                  {"sprite": sprite, "code": c, "animation": label(c), "cell": cell, "ground": ground,
                   "frames": a["count"], "facings": list(moves), "fps": a["fps"], "action_frame": a["action"],
                   "scale": scale, "in_place": not moving, "moves": moves})
    return {"folder": str(folder), "files": made, "count": len(made), "largest": largest}


# ----------------------------------------------------------------------------------------------------------- sounds
def own_fallout2():
    """the folders on this computer that may be the user's own Fallout 2: Play's game first (M.U.C.K.'s settings), then where
    GOG and Steam put it, then where the map workflow's setup.py finds games"""
    try:
        from foclib import config                          # only the map workflow kit has one
        settings = config.gecko_settings_dir()
    except ImportError:
        settings = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "gecko" / "gecko"
    try:
        play = json.loads((settings / "settings.json").read_text(encoding="utf-8")).get("gameLocation") or {}
    except (OSError, ValueError):
        play = {}
    for key in ("dataDirectory", "executablePath"):
        if play.get(key):
            p = Path(play[key])
            yield p.parent if p.suffix.lower() == ".exe" else p
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\GOG.com\Games") as games:
            for i in range(winreg.QueryInfoKey(games)[0]):
                with winreg.OpenKey(games, winreg.EnumKey(games, i)) as g:
                    try:
                        if re.match(r"fallout 2\b", winreg.QueryValueEx(g, "gameName")[0], re.I):
                            yield Path(winreg.QueryValueEx(g, "path")[0])
                    except OSError:
                        continue
    except (ImportError, OSError):
        pass
    if (ROOT / "setup.py").is_file():                      # the kit's
        sys.path.insert(0, str(ROOT))
        import setup
        found = setup.find_fallout2(setup.folders())
        if found:
            yield found


NO_SOUNDS = ("This copy of Fallout 2 comes without its sounds, and no Fallout 2 of your own was found to read them from. "
             "Name its folder in File > Preferences > Game Location.")
_sounds: dict = {}


def has_sounds(vfs) -> bool:
    return any(n.lower().replace("/", "\\").startswith("sound\\sfx\\") and n.lower().endswith(".acm") for n in vfs.names())


def game_sounds(gi):
    """What the game's own sounds are read from: the copy of the game the tools work with, or, where that has none, the user's
    own Fallout 2, which is only read. None when there is neither."""
    if "vfs" not in _sounds:
        _sounds["vfs"] = None
        if has_sounds(gi.vfs):
            _sounds["vfs"] = gi.vfs
        else:
            for folder in own_fallout2():
                if (folder / "master.dat").is_file():
                    vfs = GameVFS(folder)
                    if has_sounds(vfs):
                        _sounds["vfs"] = vfs
                        break
    return _sounds["vfs"]


def human(sprite: str) -> str | None:
    """the stand-in the game falls back to for a person's sound"""
    m = re.match(r"[hn]([mf])", sprite)
    return None if not m else ("hfxxxx" if m[1] == "f" else "hmxxxx")


def sound_file(gi, sprite: str, code: str):
    """(where it comes from: "mod", "game", "person" or None, its bytes) of the sound the game plays then"""
    own = SFX / f"{sprite}{code}.ACM".upper()
    if own.is_file():
        return "mod", own.read_bytes()
    tries = [("game", sprite)]
    who = human(sprite)
    if who:
        tries += [("person", who)] + ([("person", "hmxxxx")] if who == "hfxxxx" else [])
    for where, name in tries:
        try:
            return where, game_sounds(gi).read(f"sound\\sfx\\{name}{code}.acm")
        except Exception:  # noqa: BLE001 - not there
            continue
    return None, b""


def seconds(data: bytes) -> float:
    if len(data) < 14:
        return 0.0
    _magic, samples, channels, rate, _ = struct.unpack("<IIHHH", data[:14])
    return round(samples / max(1, channels) / max(rate, 1), 2)


def moments(gi, sprite: str, have) -> list[dict]:
    out = []
    for code, what, needs in MOMENTS:
        if needs not in have:
            continue
        where, data = sound_file(gi, sprite, code)
        out.append({"code": code, "label": what, "from": where, "seconds": seconds(data)})
    return out


def with_sounds(gi) -> dict:
    """{sprite: how many sounds it has} of the critters in the game"""
    out = {}
    known = set(sprites(gi)) | {"hmxxxx", "hfxxxx"}
    vfs = game_sounds(gi)
    files = [n.lower().replace("/", "\\").rsplit("\\", 1)[1] for n in (vfs.names() if vfs else ())
             if n.lower().replace("/", "\\").startswith("sound\\sfx\\")]
    if SFX.is_dir():
        files += [p.name.lower() for p in SFX.iterdir() if p.name.lower() not in files]
    for f in files:
        if len(f) == 12 and f.endswith(".acm") and f[:6] in known:
            out[f[:6]] = out.get(f[:6], 0) + 1
    return out


def sounds_like(sprite: str, other: str, everything: bool = False) -> dict:
    """every sound another critter has, under this one's name; one the mod has made for it is kept unless `everything`"""
    gi = game()
    sprite, other = check(sprite), check(other)
    if sprite == other:
        raise Refused("That is the same critter.")
    if len(sprite) != 6:
        raise Refused(f"The game finds a sound by a sprite's first six letters; {sprite} has {len(sprite)}.")
    made, kept = [], []
    for code, _what, _needs in MOMENTS:
        own = SFX / f"{sprite}{code}.ACM".upper()
        try:
            data = (SFX / f"{other}{code}.ACM".upper()).read_bytes() if (SFX / f"{other}{code}.ACM".upper()).is_file() \
                else game_sounds(gi).read(f"sound\\sfx\\{other}{code}.acm")
        except Exception:  # noqa: BLE001 - it has none for this
            continue
        if own.is_file() and not everything:
            kept.append(code)
            continue
        SFX.mkdir(parents=True, exist_ok=True)
        own.write_bytes(data)
        made.append(code)
    if not made and not kept:
        raise Refused(NO_SOUNDS if game_sounds(gi) is None else f"{other} has no sounds of its own.")
    return {"made": made, "kept": kept}


def kit() -> Path:
    """where the kit's tools are: critter_kit beside MUCK.exe, else the project"""
    for k in (ROOT.parent / "critter_kit", ROOT / "reference" / "gecko" / "build" / "critter_kit"):
        if (k / "reference" / "snd2acm").is_dir():
            return k
    return ROOT


def samples(path: Path):
    """a recording as numbers between -1 and 1, one channel, and its rate"""
    import numpy as np
    if path.suffix.lower() != ".wav":
        tmp = WORK / "in.wav"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.unlink(missing_ok=True)
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            r = subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(path), "-ac", "1", "-ar", str(RATE),
                                "-sample_fmt", "s16", str(tmp)], capture_output=True, text=True)
        else:
            # Blender reads every common sound file, and the kit has Blender
            blender = next((b for b in (kit() / "blender" / "blender.exe",
                                        Path(os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation"
                                                                       r"\Blender 4.4\blender.exe"))) if b.is_file()), None)
            if blender is None:
                raise Refused(f"{path.name}: only .wav and .acm files can be read here. Save it as a .wav first.")
            say = (f"import aud; aud.Sound({str(path)!r}).write({str(tmp)!r}, {RATE}, 1, aud.FORMAT_S16, "
                   "aud.CONTAINER_WAV, aud.CODEC_PCM)")
            r = subprocess.run([str(blender), "-b", "--factory-startup", "--python-expr", say],
                               capture_output=True, text=True)
        if not tmp.is_file() or tmp.stat().st_size < 100:
            raise Refused(f"{path.name} could not be read: {(r.stderr or r.stdout).strip()[-300:]}")
        path = tmp
    try:
        with wave.open(str(path), "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError) as e:
        raise Refused(f"{path.name} is not a sound file that can be read ({e}).")
    if width == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float64) - 128) / 128
    elif width == 2:
        x = np.frombuffer(raw, "<i2").astype(np.float64) / 32768
    elif width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        x = ((b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)) << 8 >> 8).astype(np.float64) / 8388608
    elif width == 4:
        x = np.frombuffer(raw, "<i4").astype(np.float64) / 2147483648
    else:
        raise Refused(f"{path.name}: {8 * width}-bit sound is not read.")
    return x[:len(x) // ch * ch].reshape(-1, ch).mean(1), rate


def to_acm(path: Path, out: Path) -> float:
    """a recording made the game's sound file: 22050 Hz, one channel, the silence before it cut, its peak at 0.89"""
    import numpy as np
    x, rate = samples(path)
    if not len(x) or float(np.abs(x).max()) < 1e-4:
        raise Refused(f"{path.name} is silent.")
    if rate != RATE:
        try:
            from math import gcd
            from scipy.signal import resample_poly
            g = gcd(RATE, rate)
            x = resample_poly(x, RATE // g, rate // g)
        except ImportError:
            t = np.arange(int(len(x) * RATE / rate)) * rate / RATE
            x = np.interp(t, np.arange(len(x)), x)
    loud = np.nonzero(np.abs(x) > 0.02 * np.abs(x).max())[0]
    x = x[max(0, loud[0] - RATE // 100):min(len(x), loud[-1] + RATE // 20)]
    if len(x) > 15 * RATE:
        raise Refused(f"{path.name} is {len(x) / RATE:.0f} seconds long: a critter's sound is at most 15.")
    x = x * (0.89 / float(np.abs(x).max()))
    snd2acm = kit() / "reference" / "snd2acm" / "snd2acm1.0b" / "SND2ACM.EXE"
    if not snd2acm.is_file():
        raise Refused("The kit's sound maker (snd2acm) isn't there.")
    WORK.mkdir(parents=True, exist_ok=True)
    raw = WORK / "SOUND.PCM"
    acm = WORK / "SOUND.ACM"
    acm.unlink(missing_ok=True)
    raw.write_bytes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    r = subprocess.run([str(snd2acm), "-16", raw.name, acm.name, "-q0"], cwd=WORK, capture_output=True, text=True)
    raw.unlink(missing_ok=True)
    if r.returncode or not acm.is_file():
        raise Refused("The game's sound file (.acm) was not made:\n" + (r.stdout + r.stderr).strip()[-600:])
    data = bytearray(acm.read_bytes())
    struct.pack_into("<H", data, 8, 1)                 # it says two channels; there is one, as in Fallout 2's own
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(bytes(data))
    return round(len(x) / RATE, 2)


def set_sound(sprite: str, code: str, path: Path) -> dict:
    sprite, code = check(sprite), code.strip().upper()
    if code not in {c for c, _w, _n in MOMENTS}:
        raise Refused(f"{code} is not one of a critter's moments.")
    if len(sprite) != 6:
        raise Refused(f"The game finds a sound by a sprite's first six letters; {sprite} has {len(sprite)}.")
    path = path.resolve()
    if not path.is_file():
        raise Refused(f"There is no file {path}.")
    out = SFX / f"{sprite}{code}.ACM".upper()
    if path.suffix.lower() == ".acm":
        data = path.read_bytes()
        if data[:4] != b"\x97\x28\x03\x01":
            raise Refused(f"{path.name} is not an .acm sound.")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return {"file": str(out), "seconds": seconds(data)}
    return {"file": str(out), "seconds": to_acm(path, out)}


def silence(sprite: str, code: str) -> dict:
    own = SFX / f"{check(sprite)}{code}.ACM".upper()
    there = own.is_file()
    if there:
        own.unlink()
    return {"removed": there}


def play(sprite: str, code: str, out: Path) -> dict:
    import acm_to_wav
    where, data = sound_file(game(), check(sprite), code.upper())
    if not where:
        raise Refused("There is no sound for this.")
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    acm = out.with_suffix(".acm")
    acm.write_bytes(data)
    r = subprocess.run([str(acm_to_wav.build()), str(acm), str(out)], capture_output=True, text=True)
    acm.unlink(missing_ok=True)
    if r.returncode or not out.is_file():
        raise Refused(f"The sound could not be decoded: {(r.stderr or r.stdout).strip()[-300:]}")
    return {"wav": str(out), "from": where, "seconds": seconds(data)}


# ----------------------------------------------------------------------------------------------- the aimed shot picture
def drawer():
    for k in (ROOT, kit()):
        d = k / "art" / "critter_maker_src" / "scripts"
        if (d / "aimed_shot.py").is_file():
            sys.path.insert(0, str(d))
            import aimed_shot
            return aimed_shot
    raise Refused("The aimed shot picture maker isn't in this kit.")


def picture_png(gi, sprite: str, out: Path) -> dict:
    """the picture the game shows for this critter, twice its size, and whether it is its own"""
    import numpy as np
    from PIL import Image
    data = art(gi, f"{sprite}na.frm")
    own = bool(data) and struct.unpack(">HH", data[62:66]) == (170, 225)
    if not own:
        data = gi.vfs.read("art\\critters\\hmjmpsna.frm")
    f = read_frm(data).frames(0)[0]
    pal = palette(np, gi)
    out.parent.mkdir(parents=True, exist_ok=True)
    a = np.frombuffer(f.pixels, np.uint8).reshape(f.height, f.width)
    Image.fromarray(pal[a]).resize((f.width * 2, f.height * 2), Image.NEAREST).save(out)
    return {"picture": str(out), "own": own, "mods": (ART / f"{sprite}na.frm").is_file()}


def aimed(sprite: str, spots: dict | None = None, picture: Path | None = None, remove: bool = False,
          fallout2: str = "") -> dict:
    """the critter's own picture into the mod: Fallout 2's own of a sprite (fallout2), one made of a picture file, or one
    drawn from its standing sprite (spots: where each part's line ends)"""
    import numpy as np
    A = drawer()
    gi = game()
    sprite = check(sprite)
    out = ART / f"{sprite}na.frm"
    said = {}
    if remove:
        if out.is_file():
            out.unlink()
    elif fallout2:
        other = check(fallout2)
        data = gi.vfs.read(f"art\\critters\\{other}na.frm") if gi.vfs.exists(f"art\\critters\\{other}na.frm") else None
        if not data or struct.unpack(">HH", data[62:66]) != (170, 225):
            raise Refused(f"{other} has no picture of its own for the aimed shot window.")
        ART.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    elif picture:
        px = A.from_picture(str(picture))
        ART.mkdir(parents=True, exist_ok=True)
        A.save(px, str(out))
    else:
        data = art(gi, f"{sprite}aa.frm") or art(gi, f"{sprite}aa.fr3")
        if not data:
            raise Refused(f"The game has no standing sprite for {sprite}.")
        WORK.mkdir(parents=True, exist_ok=True)
        stand = WORK / "stand.frm"
        stand.write_bytes(data)
        px, at = A.sprite_picture(str(stand), palette(np, gi), spots=spots)
        ART.mkdir(parents=True, exist_ok=True)
        A.save(px, str(out))
        said = {"spots": {k: [int(v[0]), int(v[1])] for k, v in at.items() if v}}
    return {**picture_png(gi, sprite, WORK / f"aimed_{sprite}_{os.getpid()}.png"), **said}


# ------------------------------------------------------------------------------------------------------ all of one critter
def open_critter(sprite: str) -> dict:
    gi = game()
    sprite = check(sprite)
    have = codes(gi, sprite)
    if not have:
        raise Refused(f"The game has no sprite called {sprite}.")
    counts = with_sounds(gi)
    names = sprites(gi)
    said = {}
    for n in ("hmxxxx", "hfxxxx"):
        if n in counts:
            said[n] = {"hmxxxx": "Fallout 2's men", "hfxxxx": "Fallout 2's women"}[n]
    return {"sprite": sprite, "animations": [{"code": c, "label": label(c)} for c in have if c != "NA"],
            "moments": moments(gi, sprite, have), "person": human(sprite),
            "sounds_note": "" if game_sounds(gi) else NO_SOUNDS, "with_sounds": [{"sprite": n, "sounds": k, "label": said.get(n, "")} for n, k in sorted(counts.items())
                            if k >= 4 and n != sprite],
            "sprites": sorted(n for n in names if n and n != "reserv"),
            "aimed": picture_png(gi, sprite, WORK / f"aimed_{sprite}_{os.getpid()}.png")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("open")
    p.add_argument("sprite")
    p = sub.add_parser("sheet")
    p.add_argument("sprite")
    p.add_argument("folder", type=Path)
    p.add_argument("--by", choices=("animation", "facing"), default="animation")
    p.add_argument("--codes", default="")
    p.add_argument("--scale", type=int, default=1)
    p.add_argument("--moving", action="store_true")
    p = sub.add_parser("sounds-like")
    p.add_argument("sprite")
    p.add_argument("other")
    p.add_argument("--all", action="store_true")
    p = sub.add_parser("sound")
    p.add_argument("sprite")
    p.add_argument("code")
    p.add_argument("file", type=Path)
    p = sub.add_parser("silence")
    p.add_argument("sprite")
    p.add_argument("code")
    p = sub.add_parser("play")
    p.add_argument("sprite")
    p.add_argument("code")
    p.add_argument("out", type=Path)
    p = sub.add_parser("aimed")
    p.add_argument("sprite")
    p.add_argument("--spots", default="")
    p.add_argument("--picture", type=Path)
    p.add_argument("--fallout2", nargs="?", const="hmjmps", default="", metavar="SPRITE")
    p.add_argument("--remove", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "open":
            out = open_critter(a.sprite)
        elif a.cmd == "sheet":
            out = sheets(a.sprite, a.folder, a.by, [c for c in a.codes.upper().split(",") if c], a.scale, a.moving)
        elif a.cmd == "sounds-like":
            out = sounds_like(a.sprite, a.other, a.all)
        elif a.cmd == "sound":
            out = set_sound(a.sprite, a.code, a.file)
        elif a.cmd == "silence":
            out = silence(a.sprite, a.code)
        elif a.cmd == "play":
            out = play(a.sprite, a.code, a.out)
        else:
            out = aimed(a.sprite, json.loads(a.spots) if a.spots else None, a.picture, a.remove, a.fallout2)
    except Refused as e:
        print(e)
        return 1
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
