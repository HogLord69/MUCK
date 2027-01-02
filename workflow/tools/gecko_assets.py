#!/usr/bin/env python3
"""
gecko_assets.py - what gecko's Tools menu runs to make new art: scenery from a
picture, mirrored and resized copies, names and examine text, and Apply New Art
(close gecko, deploy, reopen it on the same map).

    python tools/gecko_assets.py info
    python tools/gecko_assets.py preview PICTURE --name NAME --height PX [options] --out PREVIEW.png
    python tools/gecko_assets.py create  PICTURE --name NAME --height PX [options] --title NAME --text TEXT
    python tools/gecko_assets.py mirror  PID --name NAME
    python tools/gecko_assets.py resize  PID --name NAME --scale 2 [--pixel]
    python tools/gecko_assets.py text    PID [--title NAME --text TEXT]    (without --title: show it)
    python tools/gecko_assets.py suggest-name [WORD] [--pid PID] [--suffix S]
    python tools/gecko_assets.py pending
    python tools/gecko_assets.py building-preview PICTURE --height PX [--line X,Y X,Y ...] --out PREVIEW.png
    python tools/gecko_assets.py building-create  PICTURE --height PX [--line ...] --prefix NAME --stamp STAMP
    python tools/gecko_assets.py tiles-preview PICTURE --block N [--roof] [--repeat-edges] ... --out PREVIEW.png
    python tools/gecko_assets.py tiles-create  PICTURE --block N [--roof] [...] --prefix NAME [--stamp STAMP]
    python tools/gecko_assets.py apply --wait-pid N --gecko MUCK.EXE [--map MAP] [--dry-run]
    python tools/gecko_assets.py sources                 (the games gecko's object palette can show)
    python tools/gecko_assets.py source NAME [--new]     (one game's data paths, as gecko mounts them;
                                                          --new: and the pieces Fallout 2 doesn't have)
    python tools/gecko_assets.py port SOURCE PID         (bring one of its pieces into the mod)
    python tools/gecko_assets.py stamp-games             (which of gecko's stamp folders is which game's)
    python tools/gecko_assets.py stamp-convert SOURCE STAMP.json
                                                         (a copy in Custom/From <game>, converted)

Every command but apply prints one JSON line last, {"ok": true, ...} or
{"ok": false, "error": "..."}: that line is what gecko reads. apply runs in its
own console window, because gecko has closed by then.

The art is made by image_scenery.py, mirror_scenery.py and scale_scenery.py, so
it is the same art those make from the command line; this file only adds what
gecko needs around them:

  * --kind picks the proto the new piece copies, which decides how it behaves:
      prop     the Pep Gas sign (GASSIGN1, 0x020004DE): stands on its hex and blocks it
      vehicle  CAR1 (0x020000E0): blocks its hex, stands on its middle
      flat     the Pep Gas sign's shadow (GASSIGN2, 0x020004DF): flat on the ground,
               walked and shot over, drawn under everything standing
  * a name check stronger than the tools' own: 8 letters, lower case, and not
    the name of ANY scenery art the game can see. A mod file named like a
    vanilla one (car1.frm) would replace the vanilla picture everywhere.
  * the preview: the piece standing on its hex, on a hex grid, beside the
    vanilla player (HMJMPSAA) for scale, drawn the way the engine places a
    sprite (object.cc objectGetRect: left = hex x + 16 - w/2 + x offset,
    top = hex y + 8 - h + 1 + y offset).
  * names and examine text go into mod/ids/proto_text.tsv (or the row the proto
    already has in scenery_text.tsv), applied by scenery_text.py. Pieces with the
    same name share one message, so one examine text (port.allocate is keyed by
    name): a different text for a name already in use is refused here, before
    scenery_text.py would refuse the whole table at Apply.
  * build/gecko_assets/pending.json lists what was made since the last Apply.

Apply runs, after gecko has exited:
    gen_ids.py, deploy.py, scenery_text.py --no-deploy, deploy.py, repack_art.py, validate.py
deploy comes first because scenery_text.py finds a proto through the deployed
lists, which a brand-new proto is not in yet; repack_art.py moves the new art
below the engine's 4096 cap (image_scenery.py lists it in keep_protos.txt).
It refuses while the game runs, while gecko is still open, and while gecko is
open on another game (tools/gecko_browse), and it reopens gecko either way, on
the map gecko had open.

The window shows the steps ("Step 5 of 6"), then FINISHED and closes itself after
5 seconds, or FAILED and stays open to be read. The steps themselves run in a
worker with no window (apply-worker), followed through build/gecko_assets/apply.log
and apply_status.json, so closing the window early stops nothing: the worker
finishes and opens gecko again. (A window closed half way through repack_art.py
once cut it off between swapping the registry and rewriting a stamp.)
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import datetime
import hashlib
import json
import os
import re
import string
import subprocess
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from foclib import GameIndex, parse_lst, parse_msg  # noqa: E402
from ids import ENGINE_ART_NAME_MAX  # noqa: E402

# The art modules (OpenCV, SciPy) take over a second to load: only the commands
# that draw import them, so a name lookup or Apply stays quick.


def art_modules():
    import numpy as np
    import image_scenery as isc
    from replace_pc_from_ref import decode_frm, load_8bit_palette
    from scale_critter import Quant
    return np, isc, decode_frm, load_8bit_palette, Quant


def games_running() -> list[str]:
    from deploy import games_running as running
    return running()

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
IDS = ROOT / "mod" / "ids"
ART = ROOT / "mod" / "data" / "art" / "scenery"
from foclib import config as _config  # noqa: E402
DEPLOYED = _config.base_dir() / "mods" / "foc"
WORK = Path(os.environ.get("FOC_GECKO_ASSETS_WORK") or ROOT / "build" / "gecko_assets")   # the self-test points it away
PENDING = WORK / "pending.json"
APPLY_LOG = WORK / "apply.log"
STATUS = WORK / "apply_status.json"
TEXT_TABLES = [IDS / "scenery_text.tsv", IDS / "proto_text.tsv"]
NEW_TEXT_TABLE = IDS / "proto_text.tsv"
GECKO_SETTINGS = _config.gecko_settings_dir()
BROWSE_MARKER = GECKO_SETTINGS / "settings.json.foc-live"   # tools/gecko_browse/_swap_and_launch.ps1

KINDS = {
    "prop": {"proto": 0x020004DE, "stand": "foot", "ao": 0.30,
             "label": "Sign or prop: stands on its hex and blocks it"},
    "vehicle": {"proto": 0x020000E0, "stand": "centre", "ao": 0.30,
                "label": "Vehicle: blocks its hex, stands on its middle"},
    "flat": {"proto": 0x020004DF, "stand": "centre", "ao": 0.0,
             "label": "Flat on the ground: walked over, drawn under everything"},
}
SHADOW_PROTO = 0x020004DF
COLOUR_REFS = {
    "signs": ["GASSIGN1.FRM", "GASSIGN3.FRM"],
    "vehicles": ["CAR1.FRM", "CAR2.FRM", "CAR4.FRM", "SCAR401.FRM"],
}
PLAYER_FRM = "art\\critters\\hmjmpsaa.frm"
PLAYER_DIR = 2                       # facing south-east, toward the viewer
GROUND = (60, 52, 40)
GRID = (88, 78, 60)
STAND_HEX = (225, 200, 90)
PLAYER_HEX = (150, 150, 150)
TYPE_DIR = {0: "items", 1: "critters", 2: "scenery"}
MSG_FILE = {"items": "pro_item.msg", "critters": "pro_crit.msg", "scenery": "pro_scen.msg"}
GAME_STEPS = [
    ("gen_ids.py", []),
    ("deploy.py", []),
    ("scenery_text.py", ["--no-deploy"]),
    ("deploy.py", []),
    ("repack_art.py", []),
    ("validate.py", []),
]
STEP_NOTES = {"repack_art.py": "the slow one: it reads every map, about a minute"}


class Refused(Exception):
    """A request gecko should show as a plain message, not a crash."""


# ------------------------------------------------------------------------------ names

def scenery_names_taken(gi: GameIndex) -> set[str]:
    """Every scenery art file name the game sees, plus the mod's registered and written ones."""
    taken = {n.lower() for n in parse_lst(gi.vfs.read("art\\scenery\\scenery.lst"))}
    reg = IDS / "art_scenery.txt"                    # a new mod has none yet
    taken |= {l.strip().lower() for l in (reg.read_text() if reg.is_file() else "").splitlines()
              if l.strip() and not l.startswith("#")}
    if ART.is_dir():
        taken |= {p.name.lower() for p in ART.iterdir()}
    return taken


def normalise_name(raw: str) -> str:
    name = raw.strip().lower()
    return name if name.endswith(".frm") else name + ".frm"


def name_problem(name: str, taken: set[str]) -> str | None:
    stem = name[:-4]
    if not stem:
        return "Give the piece a file name."
    if len(name) > ENGINE_ART_NAME_MAX or not re.fullmatch(r"[a-z0-9_]{1,8}", stem):
        return (f"'{stem}' can't be used: a file name is 1 to 8 letters, digits or _ "
                "(the game cuts longer names and then can't find the picture).")
    if name in taken:
        return f"'{stem}' is already the name of a picture in the game. Pick another."
    return None


def free_name(word: str, taken: set[str], suffix: str = "") -> str:
    stem = re.sub(r"[^a-z0-9_]", "", word.lower()) or "piece"
    room = 8 - len(suffix)
    cand = f"{stem[:room]}{suffix}.frm"
    if cand not in taken:
        return cand
    digits = string.digits + string.ascii_lowercase
    for width in (1, 2, 3):
        for k in range(len(digits) ** width):
            tag, n = "", k
            for _ in range(width):
                n, r = divmod(n, len(digits))
                tag = digits[r] + tag
            cand = f"{stem[:room - width]}{tag}{suffix}.frm"
            if cand not in taken:
                return cand
    raise Refused(f"no free name starting with '{stem}'")


# ------------------------------------------------------------------------------ text

def read_text_rows() -> list[tuple[Path, int, int, str, str]]:
    """(table, line number, pid, name, text) for every row of the text tables."""
    rows = []
    for table in TEXT_TABLES:
        if not table.is_file():
            continue
        for n, line in enumerate(table.read_text(encoding="utf-8").splitlines()):
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 3:
                rows.append((table, n, int(parts[0], 0), parts[1].strip(), parts[2].strip()))
    return rows


def known_text_for(type_dir: str, name: str, rows) -> str | None:
    """The examine text a name already has within a type: from the tables, else from
    the mod's description registry (port.msg_desc_path)."""
    want = name.strip().lower()
    for _, _, pid, n, t in rows:
        if TYPE_DIR.get(pid >> 24) == type_dir and n.lower() == want:
            return t
    p = IDS / f"msg_{type_dir}_desc.txt"
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "\t" in line and not line.startswith("#"):
                n, t = line.split("\t", 1)
                if n.strip().lower() == want:
                    return t.strip()
    return None


def clean_text(s: str, what: str) -> str:
    s = " ".join(s.split())
    if not s:
        raise Refused(f"The {what} is empty.")
    if any(c in s for c in "{}\t"):
        raise Refused(f"The {what} can't contain braces or tabs.")
    return s


def set_text(pid: int, title: str, text: str, art_name: str = "", note: str = "gecko") -> None:
    type_dir = TYPE_DIR.get(pid >> 24)
    if type_dir is None:
        raise Refused(f"0x{pid:08X} is not an item, critter or scenery proto.")
    title, text = clean_text(title, "name"), clean_text(text, "examine text")
    rows = read_text_rows()
    others = [r for r in rows if r[2] != pid]
    have = known_text_for(type_dir, title, others)
    if have is not None and have != text:
        raise Refused(f"Other pieces are already called '{title}', and pieces with the same name share "
                      f"one examine text:\n\n{have}\n\nUse that text, or a different name.")
    row = f"0x{pid:08X}\t{title}\t{text}\t{art_name}\t{note}"
    mine = [r for r in rows if r[2] == pid]
    if mine:
        table, n = mine[0][0], mine[0][1]
        lines = table.read_text(encoding="utf-8").splitlines()
        old = lines[n].split("\t")
        if len(old) > 3:                 # keep the row's own trailing notes
            row = "\t".join([f"0x{pid:08X}", title, text] + old[3:])
        lines[n] = row
        table.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        body = NEW_TEXT_TABLE.read_text(encoding="utf-8") if NEW_TEXT_TABLE.is_file() else ""
        if body and not body.endswith("\n"):
            body += "\n"
        NEW_TEXT_TABLE.write_text(body + row + "\n", encoding="utf-8")


def current_text(pid: int) -> dict:
    """The name and examine text a proto has: its table row, else what the game shows."""
    for _, _, p, n, t in read_text_rows():
        if p == pid:
            return {"title": n, "text": t, "source": "table"}
    type_dir = TYPE_DIR.get(pid >> 24)
    if type_dir is None:
        raise Refused(f"0x{pid:08X} is not an item, critter or scenery proto.")
    gi = GameIndex(pristine=False)
    pr = gi.proto(pid)
    if pr is None:
        raise Refused(f"0x{pid:08X} isn't in the game yet. Apply New Art first.")
    try:
        msg = parse_msg(gi.vfs.read(f"text\\english\\game\\{MSG_FILE[type_dir]}"))
    except FileNotFoundError:
        msg = {}
    return {"title": msg.get(pr.message_id, ""), "text": msg.get(pr.message_id + 1, ""), "source": "game"}


# ------------------------------------------------------------------------------ pending

def read_pending() -> list[dict]:
    try:
        return json.loads(PENDING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def add_pending(entry: dict) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    items = read_pending()
    items.append(entry)
    PENDING.write_text(json.dumps(items, indent=1), encoding="utf-8")


def waiting() -> list[dict]:
    """What Apply New Art has to do: what was made since the last one, and the critters an earlier build gave the
    next critter's art number, which its deploy puts right (new_critter.repair)."""
    items = read_pending()
    try:
        import new_critter as nc
        items += [{"pid": f"critter {c['base']}", "name": c["name"],
                   "what": "drew the next critter's sprite: gets its own"} for c in nc.wrong_numbers()]
    except Exception:                                  # noqa: BLE001 - a list that can't be read is validate's to tell
        pass
    return items


# ------------------------------------------------------------------------------ picture -> piece

def make_piece(args, gi: GameIndex, pal) -> dict:
    """Build the art (and shadow) for a picture the way image_scenery.py does."""
    from PIL import Image
    np, isc, _, _, Quant = art_modules()
    kind = KINDS[args.kind]
    picture = Image.open(args.picture)
    ref = None
    if args.colour != "none":
        names = set(n.lower() for n in parse_lst(gi.vfs.read("art\\scenery\\scenery.lst")))
        have = [n for n in COLOUR_REFS[args.colour] if n.lower() in names]
        if not have:
            raise Refused(f"none of the {args.colour} reference pictures are in the game")
        ref = isc.ref_lab(gi, np.array(pal, np.float32), have)
    if args.scale is None and not args.height:
        raise Refused("Give a height in game pixels, or a scale.")
    idx = isc.build(picture, args.height, ref, pal, Quant(pal), args.white, args.sat, args.grain,
                    args.rim, args.seed, args.radius, args.falloff, kind["ao"] if args.ao is None else args.ao,
                    args.match_amount, None, args.scale)
    stand = args.stand or kind["stand"]
    if stand == "foot":
        xo, yo = isc.anchor(idx)
    elif stand == "centre":
        xo, yo = isc.anchor_centre(idx)
    else:
        x, y = (float(v) for v in stand.split(","))
        if not (0 <= x < picture.width and 0 <= y < picture.height):
            raise Refused("The stand point is outside the picture.")
        xo, yo = isc.anchor_at(idx, x, y)
    sh = None
    if args.shadow:
        dark = min(range(1, 229), key=lambda j: sum(pal[j]))
        sh = isc.shadow(idx, dark)
    return {"idx": idx, "xo": xo, "yo": yo, "shadow": sh, "crop": dict(isc.CROP)}


def to_rgba(idx, pal):
    import numpy as np
    from PIL import Image
    rgb = pal[idx]
    alpha = np.where(idx > 0, 255, 0).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, alpha]), "RGBA")


def hexagon(cx: int, cy: int) -> list[tuple[int, int]]:
    return [(cx, cy - 8), (cx + 16, cy - 4), (cx + 16, cy + 4), (cx, cy + 8), (cx - 16, cy + 4), (cx - 16, cy - 4)]


def render_preview(gi: GameIndex, pal, piece: dict, out: Path) -> dict:
    from PIL import Image, ImageDraw
    np, isc, decode_frm, _, _ = art_modules()
    pal = np.array(pal, np.uint8)
    sprites = []                                  # (image, left, top) relative to the stand hex at (0, 0)
    idx, xo, yo = piece["idx"], piece["xo"], piece["yo"]
    h, w = idx.shape
    piece_left, piece_top = xo - w // 2, yo - (h - 1)
    if piece["shadow"]:
        sidx, sxo, syo = piece["shadow"]
        sh_, sw_ = sidx.shape
        dx, dy = isc.SHADOW_HEX
        sprites.append((to_rgba(sidx, pal), dx + sxo - sw_ // 2, dy + syo - (sh_ - 1)))
    sprites.append((to_rgba(idx, pal), piece_left, piece_top))

    player_hex = None
    try:
        meta = decode_frm(gi.vfs.read(PLAYER_FRM))
        f = meta["frames"][PLAYER_DIR][0]
        pidx = np.frombuffer(f.px, np.uint8).reshape(f.h, f.w)
        pxo, pyo = meta["xo"][PLAYER_DIR], meta["yo"][PLAYER_DIR]
        k = -1                                    # whole hexes to the west until the player clears the piece
        while k * 32 + pxo - f.w // 2 + f.w + 10 > piece_left:
            k -= 1
        player_hex = (k * 32, 0)
        sprites.append((to_rgba(pidx, pal), k * 32 + pxo - f.w // 2, pyo - (f.h - 1)))
    except (FileNotFoundError, KeyError, IndexError):
        pass

    left = min(s[1] for s in sprites) - 40
    top = min(s[2] for s in sprites) - 30
    right = max(s[1] + s[0].width for s in sprites) + 40
    bottom = max(max(s[2] + s[0].height for s in sprites), 8) + 50
    W, H = right - left, bottom - top
    canvas = Image.new("RGBA", (W, H), GROUND + (255,))
    draw = ImageDraw.Draw(canvas)
    ox, oy = -left, -top                          # the stand hex's centre on the canvas
    for j in range((-oy) // 12 - 2, (H - oy) // 12 + 3):
        for i in range((-ox - 16 * j) // 32 - 2, (W - ox - 16 * j) // 32 + 3):
            cx, cy = ox + 32 * i + 16 * j, oy + 12 * j
            draw.polygon(hexagon(cx, cy), outline=GRID)
    if player_hex:
        draw.polygon(hexagon(ox + player_hex[0], oy + player_hex[1]), outline=PLAYER_HEX)
    draw.polygon(hexagon(ox, oy), outline=STAND_HEX)
    for im, l, t in sprites:
        canvas.alpha_composite(im, (l + ox, t + oy))
    # the hex's centre again on top: a piece standing on its middle hides its hex
    draw = ImageDraw.Draw(canvas)
    draw.line([(ox - 3, oy), (ox + 3, oy)], fill=STAND_HEX)
    draw.line([(ox, oy - 3), (ox, oy + 3)], fill=STAND_HEX)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return {"preview": str(out), "stand_hex": [ox, oy]}


# ------------------------------------------------------------------------------ commands

# What the tools need besides Python itself (setup.py installs them). An answer that lists them under
# "missing", with "python_path", lets gecko offer to install them with that same Python.
PACKAGES = {"PIL": "pillow", "numpy": "numpy", "scipy": "scipy", "cv2": "opencv-python-headless"}


def missing_packages() -> list[str]:
    import importlib.util
    return [pkg for mod, pkg in PACKAGES.items() if importlib.util.find_spec(mod) is None]


# The working copy of Fallout 2 the tools read the game from and deploy into (the deployed layer's
# game folder). The map workflow kit makes it with setup.py --build-base; without it most commands
# can't run, and the answer says so (needs_base) so gecko can offer to make it.
NO_BASE_NEEDED = {"info", "sources", "stamp-games", "pending", "own-pieces", "map-maker-info"}


def working_copy() -> Path:
    return DEPLOYED.parent.parent


def configured_fallout2() -> str:
    """The Fallout 2 folder the map workflow kit was given (its config.json), if it holds a game."""
    try:
        from foclib import config   # the kit's: where this computer keeps its games
    except ImportError:
        return ""
    p = config.fallout2_dir()
    return str(p) if p and (p / "master.dat").exists() else ""


def missing_working_copy() -> dict | None:
    base = working_copy()
    if (base / "master.dat").exists():
        return None
    setup = ROOT / "setup.py"
    return {"ok": False, "needs_base": True, "base": str(base), "fallout2": configured_fallout2(),
            "setup": str(setup) if setup.is_file() else "",
            "error": f"The map tools have no working copy of Fallout 2 yet ({base}): they read the game from it "
                     f"and put new pieces into it. Make it once with: python setup.py --build-base (in "
                     f"{ROOT}), giving it your Fallout 2 folder (the Restoration Project Unofficial in it, if "
                     f"you have it)."}


def cmd_info(_args) -> dict:
    return {
        "root": str(ROOT),
        "deployed": str(DEPLOYED),
        "python": sys.version.split()[0],
        "python_path": sys.executable,
        "missing": missing_packages(),
        "base_ready": missing_working_copy() is None,
        "games_running": games_running(),
        "browse_session": BROWSE_MARKER.exists(),
        "pending": len(waiting()),
        "kinds": {k: v["label"] for k, v in KINDS.items()},
        "colours": list(COLOUR_REFS),
    }


def cmd_suggest_name(args) -> dict:
    gi = GameIndex(pristine=False)
    word = args.word
    if args.pid is not None:                     # start from the proto's own art name
        pr = gi.proto(args.pid)
        if pr is not None and args.pid >> 24 == 2:
            lst = parse_lst(gi.vfs.read("art\\scenery\\scenery.lst"))
            if (pr.fid & 0xFFFFFF) < len(lst):
                word = lst[pr.fid & 0xFFFFFF].rsplit(".", 1)[0]
    return {"name": free_name(word or "piece", scenery_names_taken(gi), args.suffix)[:-4]}


def cmd_preview(args) -> dict:
    gi = GameIndex(pristine=False)
    pal = art_modules()[3](gi)
    piece = make_piece(args, gi, pal)
    result = render_preview(gi, pal, piece, args.out)
    h, w = piece["idx"].shape
    name = normalise_name(args.name) if args.name else ""
    result.update({
        "width": w, "height": h, "offsets": [piece["xo"], piece["yo"]],
        "hexes_wide": round(w / 32, 1),
        "name_problem": name_problem(name, scenery_names_taken(gi)) if name else None,
    })
    return result


def cmd_create(args) -> dict:
    gi = GameIndex(pristine=False)
    taken = scenery_names_taken(gi)
    name = normalise_name(args.name)
    problem = name_problem(name, taken)
    if problem:
        raise Refused(problem)
    shadow_name = None
    if args.shadow:
        shadow_name = normalise_name(args.shadow_name) if args.shadow_name else free_name(name[:-4], taken | {name}, "s")
        problem = name_problem(shadow_name, taken | {name})
        if problem:
            raise Refused("Shadow: " + problem)
    title = clean_text(args.title, "name")
    text = clean_text(args.text, "examine text")
    have = known_text_for("scenery", title, read_text_rows())
    if have is not None and have != text:
        raise Refused(f"Other pieces are already called '{title}', and pieces with the same name share "
                      f"one examine text:\n\n{have}\n\nUse that text, or a different name.")
    _, isc, _, load_8bit_palette, _ = art_modules()
    pal = load_8bit_palette(gi)
    piece = make_piece(args, gi, pal)
    note = f"from {args.picture.name} (gecko)"
    pid = isc.write_piece(name, piece["idx"], piece["xo"], piece["yo"], KINDS[args.kind]["proto"], gi, note)
    set_text(pid, title, text, name[:-4])
    add_pending({"pid": f"0x{pid:08X}", "name": name, "what": f"new {args.kind} from {args.picture.name}"})
    out = {"pid": f"0x{pid:08X}", "name": name[:-4]}
    if piece["shadow"]:
        sidx, sxo, syo = piece["shadow"]
        spid = isc.write_piece(shadow_name, sidx, sxo, syo, SHADOW_PROTO, gi, f"shadow of {name}")
        add_pending({"pid": f"0x{spid:08X}", "name": shadow_name, "what": f"shadow of {name}"})
        out["shadow"] = {"pid": f"0x{spid:08X}", "name": shadow_name[:-4]}
    return out


def run_copy_tool(tool: str, pid: int, name: str, extra: list[str]) -> int:
    r = subprocess.run([sys.executable, str(TOOLS / tool), f"0x{pid:08X}", name, "--write", *extra],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise Refused((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip()
                      else f"{tool} failed")
    m = re.search(r"-> 0x([0-9A-Fa-f]{8}) ", r.stdout)
    if not m:
        raise Refused(f"{tool} wrote nothing I could read:\n{r.stdout}")
    return int(m.group(1), 16)


def check_copy_source(pid: int, gi: GameIndex) -> None:
    if pid >> 24 != 2:
        raise Refused("Only scenery can be copied this way.")
    if gi.proto(pid) is None:
        raise Refused(f"0x{pid:08X} isn't in the game yet. Apply New Art first, then copy it.")


def cmd_mirror(args) -> dict:
    gi = GameIndex(pristine=False)
    check_copy_source(args.pid, gi)
    name = normalise_name(args.name)
    problem = name_problem(name, scenery_names_taken(gi))
    if problem:
        raise Refused(problem)
    new = run_copy_tool("mirror_scenery.py", args.pid, name, [])
    add_pending({"pid": f"0x{new:08X}", "name": name, "what": f"mirrored copy of 0x{args.pid:08X}"})
    return {"pid": f"0x{new:08X}", "name": name[:-4]}


def cmd_resize(args) -> dict:
    gi = GameIndex(pristine=False)
    check_copy_source(args.pid, gi)
    if not 0.1 <= args.scale <= 8:
        raise Refused("The size has to be between 10% and 800%.")
    name = normalise_name(args.name)
    problem = name_problem(name, scenery_names_taken(gi))
    if problem:
        raise Refused(problem)
    new = run_copy_tool("scale_scenery.py", args.pid, name,
                        ["--scale", f"{args.scale:g}"] + (["--pixel"] if args.pixel else []))
    add_pending({"pid": f"0x{new:08X}", "name": name, "what": f"x{args.scale:g} copy of 0x{args.pid:08X}"})
    return {"pid": f"0x{new:08X}", "name": name[:-4]}


def cmd_text(args) -> dict:
    if args.title is None:
        return current_text(args.pid)
    set_text(args.pid, args.title, args.text or "")
    add_pending({"pid": f"0x{args.pid:08X}", "name": "", "what": f"name '{args.title}'"})
    return {"pid": f"0x{args.pid:08X}"}


def cmd_pending(_args) -> dict:
    return {"items": waiting()}


def cmd_own_pieces(_args) -> dict:
    """The mod's own pieces, for the Custom entry of gecko's Game list: per proto folder, the 1-based
    .lst lines its registry gives out (mod/ids/proto_*.txt, from the mod's start in each list, as
    lists.proto_lst places them). A retired (blank) line is left out, and so are the base game's
    pieces the mod only changed. A line past the end of the list gecko reads is a piece not in the
    game yet: Apply New Art puts it there."""
    from foclib import TYPE_NAME
    from gen_ids import read_registry
    from ids import FOC_START, PROTO_KEY
    pieces: dict[str, list[int]] = {}
    for t, key in PROTO_KEY.items():
        name = TYPE_NAME[t]
        if name == "tiles":
            continue
        start = FOC_START[key]
        pieces[name] = [start + n for n, entry in enumerate(read_registry(IDS / f"{key}.txt")) if entry]
    return {"pieces": pieces}


# ------------------------------------------------------------------------------ other games

# gecko's object palette can show another game's pieces (its Game picker). Each game is loaded in
# gecko on its own, from the layers `source` lists, and never mixed into the mod's data: a piece is
# a position in its game's lists, so two games' lists cannot be mounted together. Placing one runs
# `port`, which brings it into the mod with port.py (new numbers, recorded in mod/assets.csv) and
# writes the overlay: the lists deploy.py would write, plus the new files, for gecko to mount on top
# of the mod for the rest of the session, so the piece shows at once. Apply New Art deploys it for
# real and clears the overlay.

OVERLAY = WORK / "overlay"
NO_SCRIPT = 0xFFFFFFFF
IMPORTABLE_TYPES = {0: "items", 1: "critters", 2: "scenery", 3: "walls", 5: "misc"}
IMPORTABLE_ITEM_TYPES = {1: "container", 5: "misc item", 6: "key"}
ITEM_TYPE_NAMES = {0: "armor", 1: "container", 2: "drug", 3: "weapon", 4: "ammo", 5: "misc item", 6: "key"}
PROTO_SID_OFFSET = 28        # pid, message id, fid, light distance, light intensity, flags, extended flags
ITEM_TYPE_OFFSET = 32        # (fallout2-ce proto.cc protoRead)
ITEM_INVENTORY_FID_OFFSET = 52
# a critter's (fallout2-ce proto.cc protoRead, critter.cc protoCritterDataRead): script 28, talking head, AI packet,
# team, then its own flags, 35 base and 35 bonus stats, 18 skills, body type, experience, kill type
CRITTER_HEAD_OFFSET = 32
CRITTER_AI_OFFSET = 36
CRITTER_KILL_TYPE_OFFSET = 408
KILL_TYPES = 19              # KILL_TYPE_COUNT: man, woman, child ... big bad boss
AI_FALLBACK = "Tough Citizen"   # for a packet the game has none of by that name: fights back, doesn't run


def ai_packets(vfs) -> dict[int, str]:
    """{packet_num: name} of a game's data/ai.txt"""
    try:
        text = vfs.read("data\\ai.txt").decode("cp1252", "replace")
    except (FileNotFoundError, OSError):
        return {}
    out, name = {}, None
    for line in text.splitlines():
        m = re.match(r"\s*\[(.+?)\]", line)
        if m:
            name = m.group(1).strip()
            continue
        m = re.match(r"\s*packet_num\s*=\s*(-?\d+)", line)
        if m and name is not None:
            out[int(m.group(1))] = name
    return out


def critter_across(data: bytearray, label: str, src_vfs, gi) -> list[str]:
    """What another game's numbers in a critter proto mean here: its script and talking head are that game's, so they
    are left behind; its AI packet is matched by name; a kill type this game has no name for is a man's. Changes
    `data` and says what it did."""
    notes = []
    sid = int.from_bytes(data[PROTO_SID_OFFSET:PROTO_SID_OFFSET + 4], "big")
    if sid != NO_SCRIPT:
        data[PROTO_SID_OFFSET:PROTO_SID_OFFSET + 4] = NO_SCRIPT.to_bytes(4, "big")
        notes.append(f"Its script ({sid & 0xFFFFFF} in {label}'s scripts.lst) was left behind: that number means "
                     f"another script here, so it stands, walks and fights but says nothing until you give it one.")
    head = int.from_bytes(data[CRITTER_HEAD_OFFSET:CRITTER_HEAD_OFFSET + 4], "big")
    if head != NO_SCRIPT:
        data[CRITTER_HEAD_OFFSET:CRITTER_HEAD_OFFSET + 4] = NO_SCRIPT.to_bytes(4, "big")
        notes.append(f"Its talking head was left behind ({label}'s head art).")
    theirs, ours = ai_packets(src_vfs), ai_packets(gi.vfs)
    num = int.from_bytes(data[CRITTER_AI_OFFSET:CRITTER_AI_OFFSET + 4], "big", signed=True)
    name = theirs.get(num)
    by_name = {n.lower(): k for k, n in ours.items()}
    if ours and name is not None and name.lower() in by_name:
        new = by_name[name.lower()]
        if new != num:
            notes.append(f"Its AI ({name}) is number {new} here, {num} in {label}.")
    elif ours:
        new = by_name.get(AI_FALLBACK.lower(), min(ours))
        notes.append(f"Its AI, {name or f'packet {num}'}, has no match here: it fights as {ours[new]} (set another "
                     f"in its proto).")
    else:
        new = num
    data[CRITTER_AI_OFFSET:CRITTER_AI_OFFSET + 4] = new.to_bytes(4, "big", signed=True)
    if len(data) >= CRITTER_KILL_TYPE_OFFSET + 4:
        kill = int.from_bytes(data[CRITTER_KILL_TYPE_OFFSET:CRITTER_KILL_TYPE_OFFSET + 4], "big", signed=True)
        if not 0 <= kill < KILL_TYPES:
            data[CRITTER_KILL_TYPE_OFFSET:CRITTER_KILL_TYPE_OFFSET + 4] = (0).to_bytes(4, "big")
            notes.append(f"Its kill type ({kill}) is one of {label}'s own: it counts as a man here.")
    return notes


def source_label(entry: dict, name: str) -> str:
    if entry.get("label"):
        return entry["label"]
    project = entry.get("project") or name
    return re.split(r" \(|,| \+ ", project)[0].strip() or name


def source_path(entry: dict) -> Path:
    path = Path(entry["path"])
    return path if path.is_absolute() else ROOT / path


def left_out(entry: dict) -> str | None:
    """Why a source is not offered in gecko's Game picker, or None when it is."""
    if entry.get("palette") is False:
        return entry.get("palette_note") or "left out of gecko's Game picker in tools/sources.json"
    path = source_path(entry)
    if not path.is_dir():
        return f"not on this computer ({path})"
    if not ((path / "master.dat").is_file() or any(path.glob("*.dat")) or (path / "data").is_dir()
            or (path / "mods").is_dir()):
        return "not a game: no .dat archives and no data folder"
    return None


def game_layers(gi: GameIndex) -> list[str]:
    """A game's layers in gecko's data-path order: lowest priority first (GameVFS lists highest first)."""
    out = []
    for prov in reversed(gi.vfs.providers):
        out.append(str(prov.root if prov.kind == "dir" else prov.dat.path))
    return out


def cmd_sources(_args) -> dict:
    from port import load_sources
    games, skipped = [], []
    for name, entry in load_sources().items():
        why = left_out(entry)
        if why:
            skipped.append({"id": name, "label": source_label(entry, name), "why": why})
        else:
            games.append({"id": name, "label": source_label(entry, name)})
    games.sort(key=lambda g: g["label"].lower())
    out = {"games": games, "left_out": skipped}
    if not games:
        try:
            from foclib import config  # noqa: F401 - only the gecko repo's workflow kit has it
            out["note"] = ("No other games are set up yet: run python setup.py in the workflow folder "
                           "and give it the folders of the other games you have")
        except ImportError:
            out["note"] = "None of the games in tools/sources.json is on this computer"
    return out


def cmd_source(args) -> dict:
    from port import ADD_ON_OF, load_sources, open_game
    entry = load_sources().get(args.name)
    if entry is None:
        raise Refused(f"No game called '{args.name}' in tools/sources.json.")
    why = left_out(entry)
    if why:
        raise Refused(f"{source_label(entry, args.name)}: {why}")
    if args.name in ADD_ON_OF:
        under = load_sources()[ADD_ON_OF[args.name]]
        if why := left_out(under):
            raise Refused(f"{source_label(entry, args.name)} is an add-on for {source_label(under, ADD_ON_OF[args.name])}, "
                          f"and can't be read without it: {why}")
    paths = game_layers(open_game(args.name, source_path(entry)))
    if entry.get("overlay") == "foc":           # a derived tree laid over the mod (fonline2)
        paths = game_layers(GameIndex(pristine=False)) + paths
    out = {"id": args.name, "label": source_label(entry, args.name), "paths": paths}
    if args.new:
        out["new"] = new_pieces(args.name, entry)
    return out


# Which of a game's pieces Fallout 2 doesn't have, so the Game list can leave out the vanilla pieces
# every total conversion carries. A piece is judged by its picture: the first frame's fingerprint
# from art_index.py (size and colours, so a renamed or repacked copy still counts as the same), or
# the md5 of the standing animation for a critter. "Fallout 2" is the base the mod is built on
# (Fallout 2 + RPU, GameIndex() pristine), which does not change with what the mod adds. Both sides
# are cached in build/gecko_assets/new_pieces/ and redone when an archive or data folder changes.

PIECE_DIRS = {0: "items", 1: "critters", 2: "scenery", 3: "walls", 5: "misc"}
NEW_PIECES = WORK / "new_pieces"


def art_file_name(entry: str, art_dir: str) -> str:
    return f"{entry.split(',', 1)[0].strip()}aa.frm" if art_dir == "critters" else entry


def fingerprint(data: bytes, art_dir: str, pal6) -> str | None:
    import hashlib
    import art_index
    if art_dir == "critters":
        return hashlib.md5(data).hexdigest()
    try:
        for _d, _f, w, h, idx in art_index.frm_frames(data):
            return art_index.frame_hash(w, h, idx, pal6).hex()
    except Exception:                                   # noqa: BLE001 - a broken FRM is just not matched
        return None
    return None


def cached(name: str, sig) -> dict | None:
    f = NEW_PIECES / f"{name}.json"
    try:
        got = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return got["data"] if got.get("sig") == json.loads(json.dumps(sig)) else None


def store(name: str, sig, data) -> None:
    NEW_PIECES.mkdir(parents=True, exist_ok=True)
    (NEW_PIECES / f"{name}.json").write_text(json.dumps({"sig": sig, "data": data}), encoding="utf-8")


def base_signature() -> list:
    import art_index
    base = _config.base_dir()
    return [art_index.VERSION, art_index._dat_sig(base), art_index._dat_sig(base / "mods"),
            art_index._walk_sig(base / "data")]


def base_fingerprints() -> dict[str, set[str]]:
    import art_index
    sig = base_signature()
    data = cached("_fallout2", sig)
    if data is None:
        gi = GameIndex()                                # pristine: Fallout 2 + RPU, not the mod
        pal6 = art_index.palette6(gi.vfs.read("color.pal"))
        data = {}
        for art_dir in PIECE_DIRS.values():
            prints = set()
            try:
                names = parse_lst(gi.vfs.read(f"art\\{art_dir}\\{art_dir}.lst"))
            except FileNotFoundError:
                names = []
            for entry in dict.fromkeys(n for n in names if n):
                try:
                    fp = fingerprint(gi.vfs.read(f"art\\{art_dir}\\{art_file_name(entry, art_dir)}"), art_dir, pal6)
                except OSError:                         # missing, or a file Windows won't let us read
                    continue
                if fp:
                    prints.add(fp)
            data[art_dir] = sorted(prints)
        store("_fallout2", sig, data)
    return {k: set(v) for k, v in data.items()}


def new_pieces(name: str, entry: dict) -> dict[str, list[int]]:
    """{proto folder: [1-based .lst lines]} of the pieces whose picture Fallout 2 doesn't have."""
    import art_index
    path = source_path(entry)
    from port import ADD_ON_OF, load_sources, open_game
    sig = [art_index.source_signature(name, path), base_signature()]
    if name in ADD_ON_OF:                               # it changes with the game under it too
        under = load_sources()[ADD_ON_OF[name]]
        sig.append(art_index.source_signature(ADD_ON_OF[name], source_path(under)))
    data = cached(name, sig)
    if data is not None:
        return data
    base = base_fingerprints()
    gi = open_game(name, path)
    try:
        pal6 = art_index.palette6(gi.vfs.read("color.pal"))
    except FileNotFoundError:                           # an overlay ships no palette of its own
        pal6 = art_index.palette6(GameIndex().vfs.read("color.pal"))
    data = {}
    for t, art_dir in PIECE_DIRS.items():
        keep = []
        try:
            protos = parse_lst(gi.vfs.read(f"proto\\{art_dir}\\{art_dir}.lst"))
            art = parse_lst(gi.vfs.read(f"art\\{art_dir}\\{art_dir}.lst"))
        except FileNotFoundError:
            data[art_dir] = keep
            continue
        mask = 0xFFF if art_dir == "critters" else 0xFFFFFF
        for line, pro_name in enumerate(protos, 1):
            try:
                pro = gi.vfs.read(f"proto\\{art_dir}\\{pro_name}")
                index = int.from_bytes(pro[8:12], "big") & mask
                if index >= len(art) or not art[index]:
                    continue
                picture = gi.vfs.read(f"art\\{art_dir}\\{art_file_name(art[index], art_dir)}")
            except (OSError, ValueError):               # missing, or a file Windows won't let us read
                continue
            fp = fingerprint(picture, art_dir, pal6)
            if fp and fp not in base[art_dir]:
                keep.append(line)
        data[art_dir] = keep
    store(name, sig, data)
    return data


def ported_row(source: str, pid: int) -> dict | None:
    from port import read_ledger
    return next((r for r in read_ledger()
                 if r["source"] == source and r["kind"] == "proto"
                 and r["source_id"].lower() == f"0x{pid:08x}"), None)


def importable(pid: int, data: bytes, label: str) -> None:
    """Refuse what other games' numbers reach further into than the proto and its picture."""
    t = pid >> 24
    if t not in IMPORTABLE_TYPES:
        raise Refused(f"Only critters, scenery, walls, misc pieces and some items can be brought in (this is type {t}).")
    if t == 0:
        item_type = int.from_bytes(data[ITEM_TYPE_OFFSET:ITEM_TYPE_OFFSET + 4], "big")
        if item_type not in IMPORTABLE_ITEM_TYPES:
            raise Refused(f"This is a {ITEM_TYPE_NAMES.get(item_type, 'special item')}: its game rules point at "
                          f"{label}'s other items and art. Only containers, misc items and keys come across.")
        inventory_fid = int.from_bytes(data[ITEM_INVENTORY_FID_OFFSET:ITEM_INVENTORY_FID_OFFSET + 4], "big")
        if inventory_fid != NO_SCRIPT:
            raise Refused("This item has an inventory picture, and the mod's lists have no room set aside for "
                          "inventory pictures. Items that can't be picked up (desks, lockers) come across.")


def deployed(pid: int) -> bool:
    """Whether the game's deployed layer already holds this piece's proto, as the mod has it."""
    from foclib import TYPE_NAME
    from port import MOD
    folder = TYPE_NAME.get(pid >> 24)
    if not folder:
        return False
    name = f"{pid & 0xFFFFFF:08d}.pro"
    live, mine = DEPLOYED / "proto" / folder / name, MOD / "data" / "proto" / folder / name
    return live.is_file() and mine.is_file() and live.read_bytes() == mine.read_bytes()


def merged_names(fname: str) -> bytes | None:
    """The deployed name file plus any names the mod has allocated since, or None when nothing is new."""
    from port import MOD
    mine = MOD / "data" / "text" / "english" / "game" / fname
    if not mine.is_file():
        return None
    live = DEPLOYED / "text" / "english" / "game" / fname
    try:
        live_bytes = live.read_bytes() if live.is_file() else GameIndex(pristine=False).vfs.read(f"text\\english\\game\\{fname}")
    except FileNotFoundError:
        live_bytes = b""
    have = parse_msg(live_bytes)
    extra = [f"{{{mid}}}{{}}{{{text}}}" for mid, text in sorted(parse_msg(mine.read_bytes()).items()) if mid not in have]
    if not extra:
        return None
    return live_bytes.rstrip(b"\r\n") + b"\n" + "\n".join(extra).encode("cp1252", "replace") + b"\n"


def build_overlay() -> list[str]:
    """Write the overlay for the pieces brought in since the last Apply; returns its game paths."""
    import shutil
    import lists
    from foclib import TYPE_NAME
    from gen_ids import read_registry
    from ids import ART_KEY, PROTO_KEY
    from port import MOD, MSG_FILE_FOR_TYPE

    files = [f for item in read_pending() for f in item.get("files", [])]
    # gecko has this folder mounted while it is rebuilt: a file it holds open stays, to be
    # overwritten below, rather than failing a piece that is already in the registry.
    shutil.rmtree(OVERLAY, ignore_errors=True)
    if not files:
        return []
    written: list[str] = []

    def put(game_path: str, data: bytes) -> None:
        dst = OVERLAY / game_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        written.append(game_path)

    from port import base_index
    gi = base_index()                    # pristine, as deploy.py builds the lists
    for t, key in PROTO_KEY.items():
        if read_registry(lists.IDS / f"{key}.txt"):
            name = TYPE_NAME[t]
            put(f"proto/{name}/{name}.lst", lists.render_lst(lists.proto_lst(gi, t)))
    for art_dir, art_key in ART_KEY.items():
        if read_registry(lists.IDS / f"{art_key}.txt") or (art_dir == "tiles" and lists.tile_slots()):
            put(f"art/{art_dir}/{art_dir}.lst", lists.render_lst(lists.art_lst(gi, art_dir)))
    for game_path in dict.fromkeys(files):
        src = MOD / "data" / game_path
        if src.is_file():
            put(game_path, src.read_bytes())
    for folder in sorted({f.split("/")[1] for f in files if f.startswith("proto/")}):
        fname = MSG_FILE_FOR_TYPE.get(folder)
        names = merged_names(fname) if fname else None
        if names:
            put(f"text/english/game/{fname}", names)
    return written


# Stamps that come with gecko (its stamps folder, "Came with gecko" in the Pattern Library). A stamp
# holds its game's numbers, so the folders cut from another game draw the wrong pieces in this one.
# gecko draws those folders with the game's own data (stamp-games says which game) and, when one is
# picked, stamp-convert copies it into the user's own stamps (Custom/From <game>/...) and converts the
# copy with port_stamp.py: pieces and tiles matched to the mod's or brought in. The files that brought
# in go into the overlay, as for port, so the converted stamp draws right at once.

# gecko's stamps folder, one top folder per game (tools/organize_stamps.py)
STAMP_FOLDERS = {"Fallout 1": "fo1", "Nevada": "nevada", "Olympus": "olympus", "Resurrection": "resurrection",
                 "Sonora": "sonora"}
NATIVE_STAMP_FOLDERS = ["Fallout 2", "HogLord Props"]           # in Fallout 2's own numbers already


def cmd_stamp_games(_args) -> dict:
    from port import load_sources
    srcs = load_sources()
    folders = {}
    for folder, sid in STAMP_FOLDERS.items():
        entry = srcs.get(sid)
        label = source_label(entry, sid) if entry else folder
        why = left_out(entry) if entry else ("not set up here: run python setup.py in the workflow folder and "
                                             "give it this game's folder")
        folders[folder] = {"id": sid, "label": label, "available": why is None, "why": why or ""}
    return {"folders": folders, "native": NATIVE_STAMP_FOLDERS}


def mod_data_files() -> dict[str, tuple[int, int]]:
    """game path -> (size, time) of every file in mod/data, from the directory listings alone."""
    from port import MOD
    out = {}
    folders = [(str(MOD / "data"), "")]
    while folders:
        folder, rel = folders.pop()
        try:
            with os.scandir(folder) as it:
                for e in it:
                    if e.is_dir():
                        folders.append((e.path, f"{rel}{e.name}/"))
                    elif e.is_file():
                        st = e.stat()
                        out[rel + e.name] = (st.st_size, st.st_mtime_ns)
        except FileNotFoundError:
            continue
    return out


def cmd_stamp_convert(args) -> dict:
    import contextlib
    import shutil
    import port as portmod
    import port_stamp

    entry = portmod.load_sources().get(args.source)
    if entry is None:
        raise Refused(f"{args.source} isn't set up here: run python setup.py in the workflow folder and give it "
                      f"that game's folder.")
    label = source_label(entry, args.source)
    why = left_out(entry)
    if why:
        raise Refused(f"{label}: {why}")
    src = Path(args.stamp)
    if not src.is_file():
        raise Refused(f"No stamp at {src}.")
    # Custom/From <game>/<the folders below the game's own folder>/<name>.json
    parts = src.parts
    below = [i for i, p in enumerate(parts) if p in STAMP_FOLDERS or p.removesuffix(" Stamps") in STAMP_FOLDERS]
    rel = Path(*parts[below[-1] + 1:]) if below else Path(src.name)
    folder = "From " + re.sub(r'[<>:"/\\|?*]', "", label).strip()
    dest = port_stamp.CUSTOM / folder / rel
    notes: list[str] = []
    there = dest.is_file()
    fresh = not there or not json.loads(dest.read_text(encoding="utf-8")).get("focConverted")
    if fresh:
        before = mod_data_files()
        if not there:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        old_argv = sys.argv
        sys.argv = ["port_stamp.py", str(dest), "--source", args.source]
        try:
            with contextlib.redirect_stdout(sys.stderr):      # its report; the JSON line stays last
                port_stamp.main()
        except BaseException:
            if not there:
                dest.unlink(missing_ok=True)                  # no half-made stamp left behind
            raise
        finally:
            sys.argv = old_argv
        after = mod_data_files()
        files = sorted(f for f, sig in after.items() if before.get(f) != sig)
        if files:
            add_pending({"pid": "stamp", "name": dest.stem, "what": f"stamp from {label}", "files": files})
    done = json.loads(dest.read_text(encoding="utf-8")).get("focConverted") or {}
    if fresh and not done:
        notes.append("It already matched your game, so nothing needed bringing in.")
    if done.get("tilesSwapped"):
        notes.append(f"{done['tilesSwapped']} floor tile(s) your game didn't have became the closest-looking ones.")
    if done.get("objectsDropped"):
        notes.append(f"{done['objectsDropped']} piece(s) couldn't be brought in and were left out.")
    overlay = build_overlay()
    return {"stamp": str(dest), "new": fresh, "label": label,
            "overlay": str(OVERLAY) if overlay else "", "changed": overlay, "notes": notes}


def cmd_map_copy(args) -> dict:
    """A Fallout 1 map into the mod as a Fallout 2 map (copy_map.py), with what it brought in put into the overlay."""
    import contextlib
    import copy_map

    before = mod_data_files()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            done = copy_map.copy(args.map, args.name, args.file)
    except copy_map.Refused as e:
        raise Refused(str(e))
    finally:                                                  # what a copy that stopped half way brought in is in the lists too
        after = mod_data_files()
        files = sorted(f for f, sig in after.items() if before.get(f) != sig and not f.startswith("maps/"))
        if files:
            add_pending({"pid": "map", "name": args.name or args.map, "what": f"map {args.map} from Fallout 1", "files": files})
    overlay = build_overlay()
    return {**done, "overlay": str(OVERLAY) if overlay else "", "changed": overlay}


def cmd_port(args) -> dict:
    import contextlib
    import port as portmod

    entry = portmod.load_sources().get(args.source)
    if entry is None:
        raise Refused(f"No game called '{args.source}' in tools/sources.json.")
    label = source_label(entry, args.source)
    why = left_out(entry)
    if why:
        raise Refused(f"{label}: {why}")
    pid = args.pid
    notes: list[str] = []
    row = ported_row(args.source, pid)
    fresh = row is None
    if fresh:
        src = portmod.open_source(args.source)
        game_path = src.proto_path(pid)
        if game_path is None or not src.vfs.exists(game_path):
            raise Refused(f"{label} has no proto 0x{pid:08X}.")
        importable(pid, src.vfs.read(game_path), label)
        with contextlib.redirect_stdout(sys.stderr):      # port.py's report; the JSON line stays last
            portmod.cmd_proto(argparse.Namespace(source=args.source, pids=[f"0x{pid:08X}"],
                                                 notes="brought in from gecko"))
        row = ported_row(args.source, pid)
        if row is None:
            raise Refused(f"port.py did not bring 0x{pid:08X} in from {label}; its report is in gecko's log.")
        proto_file = portmod.ROOT / row["dest_path"]
        data = bytearray(proto_file.read_bytes())
        if pid >> 24 == 1:
            notes += critter_across(data, label, src.vfs, GameIndex(pristine=False))
            proto_file.write_bytes(bytes(data))
        elif pid >> 24 in (0, 2, 3):
            sid = int.from_bytes(data[PROTO_SID_OFFSET:PROTO_SID_OFFSET + 4], "big")
            if sid != NO_SCRIPT:
                data[PROTO_SID_OFFSET:PROTO_SID_OFFSET + 4] = NO_SCRIPT.to_bytes(4, "big")
                proto_file.write_bytes(bytes(data))
                notes.append(f"Its script ({sid & 0xFFFFFF} in {label}'s scripts.lst) was left behind: "
                             f"that number means another script here.")
        mod_data = (portmod.MOD / "data").resolve()
        art = [r for r in portmod.read_ledger()
               if r["source"] == args.source and r["kind"] == "art"
               and r["notes"] == f"pulled in by proto 0x{pid:08X}"]
        files = [proto_file.resolve().relative_to(mod_data).as_posix()]
        files += [(portmod.ROOT / r["dest_path"]).resolve().relative_to(mod_data).as_posix() for r in art]
        new_pid = int(row["dest_id"], 16)
        add_pending({"pid": f"0x{new_pid:08X}", "name": Path(files[-1]).stem,
                     "what": f"from {label} (0x{pid:08X})", "files": files})
    new_pid = int(row["dest_id"], 16)
    overlay = [] if deployed(new_pid) else build_overlay()
    return {"pid": f"0x{new_pid:08X}", "source_pid": f"0x{pid:08X}", "new": fresh, "label": label,
            "overlay": str(OVERLAY) if overlay else "", "changed": overlay, "notes": notes}


def building(args):
    """slice_building.run with its refusals turned into ours."""
    import slice_building as sb
    try:
        return sb, *sb.run(args.picture, args.height, args.scale, args.line, args.colour, args.rim, args.wall_top)
    except sb.Refused as e:
        raise Refused(str(e))


def cmd_building_preview(args) -> dict:
    sb, gi, pal, pieces, roof, summary = building(args)
    result = {**summary, **sb.preview(gi, pal, pieces, roof, args.out)}
    prefix = args.prefix.strip().lower()
    result["name_problem"] = sb.prefix_problem(prefix, len(pieces), sb.wall_names_taken(gi), len(roof),
                                               sb.tile_names_taken(gi) if roof else set()) if prefix else None
    result["roof_problem"] = None
    if roof:
        spare = len(sb.ts.spare_slots())
        result["spare_tile_slots"] = spare
        if len(roof) > spare:
            result["roof_problem"] = (f"The roof needs {len(roof)} roof tiles but only {spare} spare tile slots are left: "
                                      f"make the building smaller, or keep the roof in the walls.")
    result["stamp_problem"] = None
    if args.stamp.strip():
        try:
            if sb.stamp_path(args.stamp).exists():
                result["stamp_problem"] = f"There is already a stamp called '{args.stamp.strip()}'."
        except sb.Refused as e:
            result["stamp_problem"] = str(e)
    return result


def cmd_building_create(args) -> dict:
    sb, gi, pal, pieces, roof, summary = building(args)
    try:
        out = sb.write(gi, pieces, roof, args.prefix.strip().lower(), args.stamp.strip() or args.prefix.strip(),
                       f"from {args.picture.name} (gecko)")
    except sb.Refused as e:
        raise Refused(str(e))
    roof_text = f" and {len(out['roof_made'])} roof tiles" if out["roof_made"] else ""
    add_pending({"pid": out["made"][0]["pid"], "name": f"{out['made'][0]['name']}..{out['made'][-1]['name']}",
                 "what": f"building '{Path(out['stamp']).stem}': {len(out['made'])} wall pieces{roof_text} "
                         f"from {args.picture.name}"})
    return {**summary, **out}


def tiles(args):
    """image_tiles.run with its refusals turned into ours: (it, gi, pal, tiles)."""
    import image_tiles as it
    try:
        return it, *it.run(args.picture, args.block, args.roof, args.rotate, args.repeat_edges, args.own_colours,
                           args.even_light)
    except it.Refused as e:
        raise Refused(str(e))


def cmd_tiles_preview(args) -> dict:
    it, gi, pal, made = tiles(args)
    result = it.preview(gi, pal, made, args.block, args.roof, args.out)
    spare = len(it.ts.spare_slots())
    prefix = args.prefix.strip().lower()
    result.update(tiles=len(made), spare_tile_slots=spare, slots_problem=None, stamp_problem=None,
                  name_problem=it.name_problem(prefix, len(made), it.sb.tile_names_taken(gi)) if prefix else None)
    if len(made) > spare:
        result["slots_problem"] = (f"The block needs {len(made)} tiles but only {spare} spare tile slots are left: "
                                   f"make the block smaller.")
    if args.stamp.strip():
        try:
            if it.stamp_path(args.stamp).exists():
                result["stamp_problem"] = f"There is already a stamp called '{args.stamp.strip()}'."
        except it.Refused as e:
            result["stamp_problem"] = str(e)
    return result


def cmd_tiles_create(args) -> dict:
    it, gi, pal, made = tiles(args)
    try:
        out = it.write(gi, made, args.block, args.roof, args.prefix.strip().lower(), args.stamp.strip(),
                       f"from {args.picture.name} (gecko)")
    except it.Refused as e:
        raise Refused(str(e))
    first, last = out["made"][0], out["made"][-1]
    names = first["name"] if first is last else f"{first['name']}..{last['name']}"
    add_pending({"pid": f"tile {first['tile']}", "name": names,
                 "what": f"{len(out['made'])} {'roof' if args.roof else 'floor'} tile(s) from {args.picture.name}"})
    return out


# ------------------------------------------------------------------------------ critters from a 3D model
# Tools > Make Critter from 3D Model: art/critter_maker_src/scripts/critter.py reads the model and puts it on New
# Vegas's skeleton, the Hog rigging (art/hog_rigging_src/build_critter.sh) makes every sprite, tools/new_critter.py
# puts it into the mod. A mod folder without those (the map workflow kit) says so instead.

CRITTER_WORK = WORK / "critters"
CRITTER_BLENDER = os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation\Blender 4.4\blender.exe")


def critter_home() -> Path:
    """Where the critter pipeline is: gecko's own kit (a critter_kit folder beside MUCK.exe, made by
    tools/critter_kit.py, with its own Blender and everything a build reads) when there is one, else this folder."""
    spots = [ROOT.parent / "critter_kit", ROOT / "reference" / "gecko" / "build" / "critter_kit"]
    if os.environ.get("GECKO_DIR"):
        spots.insert(0, Path(os.environ["GECKO_DIR"]) / "critter_kit")
    for kit in spots:
        if (kit / "kit.json").is_file() and (kit / "art" / "critter_maker_src" / "scripts" / "critter.py").is_file():
            return kit
    return ROOT


def critter_maker() -> Path:
    return critter_home() / "art" / "critter_maker_src" / "scripts" / "critter.py"


def critter_env() -> dict:
    """What the pipeline is told of this mod: Fallout 2's own files (the working copy's) and where the critter goes."""
    env = dict(os.environ)
    base = working_copy()
    if (base / "master.dat").is_file() and (base / "critter.dat").is_file():
        env["FALLOUT2_DIR"] = str(base)
    flamer = base / "mods" / "rpu_extended_flamer.dat"
    # the Restoration Project's longer flame where it is installed; empty: Fallout 2's own (orig.py)
    env["FLAMER_DAT"] = str(flamer) if flamer.is_file() else ""
    env["CRITTER_MOD_ROOT"] = str(ROOT)
    return env


def critter_problem() -> str | None:
    home = critter_home()
    if not critter_maker().exists() or not (home / "art" / "hog_rigging_src" / "scripts").is_dir():
        return ("Make Critter needs the 3D critter kit (a critter_kit folder beside MUCK.exe), "
                "which this gecko doesn't have.")
    if not (home / "blender" / "blender.exe").exists() and not Path(CRITTER_BLENDER).exists():
        return f"Make Critter needs Blender 4.4, which isn't in the critter kit or at {CRITTER_BLENDER}."
    # Fallout 2's own sprites are what a new critter is timed, coloured and (its burnt deaths) finished from
    base = working_copy()
    lacking = [f for f in ("master.dat", "critter.dat") if not (base / f).is_file()]
    if lacking:
        return (f"Make Critter reads Fallout 2's own sprites from the working copy of the game ({base}), which "
                f"lacks {', '.join(lacking)}.")
    return None


def run_critter(args: list[str]) -> str:
    problem = critter_problem()
    if problem:
        raise Refused(problem)
    r = subprocess.run([sys.executable, "-I", str(critter_maker())] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=critter_home(), env=critter_env())
    if r.returncode != 0:
        lines = (r.stderr.strip() or r.stdout.strip() or "it stopped with no message").splitlines()
        raise Refused("\n".join(lines[-12:]))
    return r.stdout


PEOPLE = ("man", "woman", "power", "mutant")


def creatures() -> dict:
    """The creatures Make Critter knows (art/monster_src/scripts/monster_kinds.py), {} in a kit from before them."""
    path = critter_home() / "art" / "monster_src" / "scripts"
    if not (path / "monster_kinds.py").is_file():
        return {}
    sys.path.append(str(path))
    import monster_kinds
    return monster_kinds.KINDS


def critter_kind(kind: str | None) -> list[str]:
    """--kind for critter.py, checked"""
    if not kind:
        return []
    if kind not in PEOPLE and kind not in creatures():
        raise Refused(f"This critter kit can't make a {kind}.")
    return ["--kind", kind]


def cmd_critter_info(_args) -> dict:
    problem = critter_problem()
    home = critter_home()
    beasts = []
    rigs = home / "art" / "monster_src" / "rigs"
    for kind, spec in creatures().items():
        if (rigs / f"{kind}.npz").is_file():
            import numpy as np
            with np.load(rigs / f"{kind}.npz") as rig:
                tall = round(float(rig["tall"]))
            beasts.append({"kind": kind, "label": spec["label"], "group": spec["group"], "like": spec["like"].lower(),
                           "height": tall})
    return {"available": problem is None, "problem": problem, "home": str(home), "kit": home != ROOT,
            "creatures": beasts}


def cmd_critter_load(args) -> dict:
    model = Path(args.model).resolve()
    if not model.is_file():
        raise Refused(f"There is no file {model}.")
    if model.suffix.lower() not in (".glb", ".gltf", ".fbx", ".obj", ".dae", ".blend"):
        raise Refused("Make Critter reads .glb, .gltf, .fbx, .obj, .dae and .blend models.")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", model.stem)[:40].strip("_") or "model"
    work = CRITTER_WORK / stem
    out = run_critter(["load", str(model), str(work)]
                      + (critter_kind(args.kind) + ["--turn", str(args.turn)] if args.kind in creatures() else []))
    j = json.loads((work / "joints.json").read_text(encoding="utf-8"))
    return {"work": str(work), "rigged": j["rigged"], "pose": j["pose"], "notes": j["notes"],
            "marks": str(work / "marks.png"), "front": str(work / "view_front.png"),
            "side": str(work / "view_side.png"),
            "view": json.loads((work / "view.json").read_text(encoding="utf-8")),
            "joints": j["joints"], "bones": j["bones"], "labels": j["labels"], "kind": j.get("kind"),
            "log": out.strip().splitlines()[-4:]}


def take_joints(work: Path, edited: Path) -> None:
    """The joints as the dialog's dots were left (a file {joint: [x, y, z]}) written into the work folder's
    joints.json, for `body` to fit the skeleton to."""
    try:
        moved = json.loads(edited.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"The joints could not be read: {e}")
    path = work / "joints.json"
    j = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(moved, dict) or set(moved) != set(j["joints"]):
        raise Refused("The joints sent are not this model's.")
    for name, p in moved.items():
        if not (isinstance(p, list) and len(p) == 3 and all(isinstance(c, (int, float)) and c == c for c in p)):
            raise Refused(f"The joint {name} has no place.")
        j["joints"][name] = [float(c) for c in p]
    for a, b in (("Neck", "Head"), ("L Foot", "L Thigh"), ("R Foot", "R Thigh")):
        if j.get("kind"):                                 # a creature: its head may well hang below its neck
            break
        if j["joints"][b][2] <= j["joints"][a][2]:
            la, lb = j["labels"][a], j["labels"][b]
            raise Refused(f"The {lb} has to be above the {la}.")
    path.write_text(json.dumps(j, indent=1), encoding="utf-8")


def cmd_critter_preview(args) -> dict:
    work = Path(args.work).resolve()                 # the pipeline runs from its own folder
    if not (work / "fit.npz").exists():
        raise Refused("Load the model first.")
    if args.joints:
        take_joints(work, Path(args.joints))
    kind = critter_kind(args.kind)
    shape = [x for k in ("chest", "waist", "belly", "arms", "head") for x in ("--" + k, str(getattr(args, k)))]
    body = run_critter(["body", str(work), "--shoulders", str(args.shoulders), "--width", str(args.width),
                        "--sex", args.sex, "--skin", args.skin, "--build", args.build] + shape + kind)
    tall = ["--height", str(args.height)] if args.height else []
    out = run_critter(["preview", str(work), "--sex", args.sex,
                       "--strength", str(args.strength), "--tone", str(args.tone)] + tall + kind)
    shown = {"sheet": str(work / "preview" / "sheet.png"), "walk": str(work / "preview" / "walk.gif")}
    for line in out.splitlines():
        if line.startswith("preview-files: "):               # this run's own names (critter.py cmd_preview)
            shown = json.loads(line[len("preview-files: "):])
    if not Path(shown["sheet"]).is_file():
        raise Refused("The preview made no picture:\n" + "\n".join(out.strip().splitlines()[-6:]))
    return {"sheet": shown["sheet"], "walk": shown["walk"],
            "log": (body.strip().splitlines() + [ln for ln in out.strip().splitlines()
                                                 if not ln.startswith("preview-files: ")])[-8:]}


def cmd_critter_shape(args) -> dict:
    """The body at rest for the dialog's Shape view (critter.py shape): its points, colours and triangles, and how
    each setting moves its points, in WORK/shape_view.bin; a few seconds, bone heat kept from the last time."""
    work = Path(args.work).resolve()
    if not (work / "fit.npz").exists():
        raise Refused("Load the model first.")
    if args.joints:
        take_joints(work, Path(args.joints))
    kind = critter_kind(args.kind)
    out = run_critter(["shape", str(work), "--sex", args.sex, "--skin", args.skin, "--build", args.build] + kind)
    for line in out.splitlines():
        if line.startswith("shape-view: "):
            return json.loads(line[len("shape-view: "):])
    raise Refused("The body's shape was not made:\n" + "\n".join(out.strip().splitlines()[-6:]))


# ---------------------------------------------------------------- Make Talking Head
HEAD_WORK = WORK / "heads"


def head_maker() -> Path:
    return critter_home() / "art" / "head3d_src" / "scripts" / "talking_head.py"


def run_head(args: list[str], answer: str) -> dict:
    """talking_head.py (the kit's when gecko has one) run, and its answer line ("head-load: {...}") read"""
    problem = critter_problem()
    if problem:
        raise Refused(problem.replace("Make Critter", "Make Talking Head"))
    if not head_maker().exists():
        raise Refused("Make Talking Head needs a newer 3D kit (critter_kit beside MUCK.exe): this one has no "
                      "talking heads.")
    r = subprocess.run([sys.executable, "-I", str(head_maker())] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=critter_home(), env=critter_env())
    if r.returncode != 0:
        lines = (r.stderr.strip() or r.stdout.strip() or "it stopped with no message").splitlines()
        raise Refused("\n".join(lines[-12:]))
    for line in r.stdout.splitlines():
        if line.startswith(answer + ": "):
            out = json.loads(line[len(answer) + 2:])
            out["log"] = [ln for ln in r.stdout.strip().splitlines() if not ln.startswith(answer + ": ")][-6:]
            return out
    raise Refused("It gave no answer:\n" + "\n".join(r.stdout.strip().splitlines()[-6:]))


def cmd_head_load(args) -> dict:
    model = Path(args.model).resolve()
    if not model.is_file():
        raise Refused(f"There is no file {model}.")
    if model.suffix.lower() not in (".glb", ".gltf", ".fbx", ".obj", ".dae", ".blend"):
        raise Refused("Make Talking Head reads .glb, .gltf, .fbx, .obj, .dae and .blend models.")
    return run_head(["load", str(model), str(HEAD_WORK / head_work_name(model)), "--turn", str(args.turn)], "head-load")


def cmd_head_test(args) -> dict:
    work = Path(args.work).resolve()
    if not (work / "face.json").exists():
        raise Refused("Load the model first.")
    extra = (["--points", args.points] if args.points else []) + (["--no-teeth"] if args.no_teeth else []) \
        + ([f"--framing={args.framing}"] if args.framing else []) + ([f"--teeth={args.teeth}"] if args.teeth else []) \
        + look_args(args.clay, args.eyes) + move_args(args) + (["--gestures"] if args.gestures else [])
    out = run_head(["test", str(work), args.name.lower()] + extra, "head-test")
    return {**out, "gestures": test_gestures(work, out["name"])}


def test_gestures(work: Path, name: str) -> dict:
    """what the last Test's head does while it speaks, for the dialog to play: {} where it was made without"""
    frms = {m: work / "test" / "frm" / f"{name}{m}a.frm" for m in "ngb"}
    if not all(p.is_file() for p in frms.values()):
        return {}
    import dialogue_art
    return dialogue_art.gestures({m: p.read_bytes() for m, p in frms.items()}, work / "test")


def look_args(clay: str, eyes: str) -> list[str]:
    """a head's clay and its eyes' colour as talking_head.py takes them, nothing where it looks as its model does"""
    return ([f"--clay={clay}"] if clay and float(clay) > 0 else []) + ([f"--eyes={eyes}"] if eyes and eyes != "own" else [])


def move_args(args, last: dict | None = None) -> list[str]:
    """how a head moves as talking_head.py takes it: its glasses held still, its eye under a patch, its eyes turning as
    balls, how far its mouth opens; what is not said as it was LAST rendered, or the tool's own"""
    last = last or {}
    glasses = args.glasses == "yes" if args.glasses else bool(last.get("glasses"))
    covered = args.covered or last.get("covered") or "none"
    balls = args.eyeballs == "yes" if args.eyeballs else bool(last.get("balls", True))
    wide = args.open or str(last.get("open") or "")
    return (["--glasses"] if glasses else []) + ([f"--covered={covered}"] if covered != "none" else []) \
        + ([] if balls else ["--plain-eyes"]) + ([f"--open={wide}"] if wide else [])


def cmd_head_move(args) -> dict:
    """how a head moves, in pictures, with its glasses or its patch held still: some twenty seconds, before a Test"""
    work = Path(args.work).resolve()
    if not (work / "face.json").exists():
        raise Refused("Load the model first.")
    return run_head(["move", str(work)] + (["--points", args.points] if args.points else []) + move_args(args), "head-move")


def cmd_head_look(args) -> dict:
    """a head at rest with its skin so much clay and its eyes that colour: some ten seconds, before a Test"""
    work = Path(args.work).resolve()
    if not (work / "face.json").exists():
        raise Refused("Load the model first.")
    return run_head(["look", str(work)] + (["--points", args.points] if args.points else [])
                    + ([f"--framing={args.framing}"] if args.framing else []) + look_args(args.clay, args.eyes)
                    + move_args(args), "head-look")


def cmd_head_mouth(args) -> dict:
    """a head's mouth close to, closed and open, with its teeth set so: some ten seconds, before a Test"""
    work = Path(args.work).resolve()
    if not (work / "face.json").exists():
        raise Refused("Load the model first.")
    return run_head(["mouth", str(work), f"--teeth={args.teeth}"] + (["--points", args.points] if args.points else [])
                    + move_args(args), "head-mouth")


def cmd_head_screen(args) -> dict:
    """the dialogue screen a head is sized in: the game's own art, its backdrops, and one of them"""
    import dialogue_art
    names = {}
    for i, n in sorted(dialogue_art.backdrop_names().items()):
        try:                                         # the engine copies 388 x 200 pixels of one: a few in the game are less
            if i > 0 and dialogue_art.frm_frames(dialogue_art.read(f"art\\backgrnd\\{n}.frm"))[0][:2] == (388, 200):
                names[i] = n
        except Exception:
            continue
    bg = args.bg if args.bg in names else next(iter(names), -1)
    return {"screen": dialogue_art.screen(DIALOGUE_WORK / "screen")["screen"],
            "backdrops": [{"index": i, "name": n} for i, n in names.items()], "bg": bg,
            "backdrop": dialogue_art.backdrop(bg, DIALOGUE_WORK / "backdrops" / f"{bg}.png") if bg > 0 else None}


def model_mark(work: Path) -> str:
    """which model a head's working folder holds (another of the same file name takes the folder over)"""
    return hashlib.sha1((work / "model.npz").read_bytes()).hexdigest()


def head_work_name(model: Path) -> str:
    """the working folder's name of a model's file"""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", model.stem)[:40].strip("_") or "head"


def head_made_in(name: str) -> Path:
    """the working folder a head of the mod's was made in: the one whose last Test is the mod's files byte for byte; for a
    head whose folder was tested otherwise since, the one that says so (made.json), or the folder of the model the ledger
    (mod/assets.csv) says it was made from, where that folder has made a head of this name. A folder of the same model that
    never made this head is not it: it would open as another head (Arren's as the plain one a first try made, with none of
    his clay), and rendering that would put it in his place."""
    import new_head as nh
    works = sorted((d for d in HEAD_WORK.glob("*") if (d / "face.json").is_file() and (d / "model.npz").is_file()),
                   key=lambda d: d.stat().st_mtime, reverse=True) if HEAD_WORK.is_dir() else []
    mine = {p.name.lower(): p for p in nh.HEADS.glob("*") if p.name.lower().startswith(name) and p.suffix.lower() == ".frm"}
    looks = [mine[f"{name}{f}.frm"].read_bytes() for f in ("nf1", "np") if f"{name}{f}.frm" in mine]
    for d in works:
        frm = d / "test" / "frm"
        for first in frm.glob("*nf1.frm") if len(looks) == 2 else ():
            mouths = first.with_name(first.name[:-7] + "np.frm")
            if first.read_bytes() == looks[0] and mouths.is_file() and mouths.read_bytes() == looks[1]:
                return d
    for d in works:
        if (d / "made.json").is_file():
            made = json.loads((d / "made.json").read_text(encoding="utf-8"))
            if name in made.get("names", []) and made.get("model") == model_mark(d):
                return d
    if mine and nh.ASSETS.is_file():
        with open(nh.ASSETS, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.reader(f) if len(r) > 5 and r[5] == f"mod/data/art/heads/{name}*.frm" and r[3]]
        if rows:
            folder = head_work_name(Path(rows[-1][3]))
            for d in works:
                if d.name == folder and (d / "test" / "frm" / f"{name}nf1.frm").is_file():
                    return d
    raise Refused(f"{name} can't be adjusted here: the model it was made from is not in this mod's working folder "
                  f"(build/gecko_assets/heads). " + NOT_HERE.get(name, "Only a head made with Make Talking Head can be, or one "
                  "rigged by hand and put there with head-by-hand. To adjust it, make it again from its 3D model."))


# heads of the mod's made in another way, and how
NOT_HERE = {
    "rwcah": "It is Callum in his helmet, made from two models by art/head3d_src/scripts/helmet_head.py, and the size of the "
             "helmet, his bare head (rwcal) and his taking it off (rwcar) have to change together.",
    "rwcar": "It is Callum taking his helmet off, made from his two heads by art/head3d_src/scripts/helmet_head.py, and the "
             "size of the helmet (rwcah), his bare head (rwcal) and this one have to change together.",
    **dict.fromkeys(("rwhog", "rwhgs", "rwhgr"), "It is one of the three heads of the hog in the deer's skull, made together by "
                    "art/head3d_src/scripts/hog_head.py: his own face (rwhog), the skull on (rwhgs) and his taking it off (rwhgr)."),
}


def note_made(work: Path, name: str) -> None:
    path, mark = work / "made.json", model_mark(work)
    made = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    names = made.get("names", []) if made.get("model") == mark else []
    path.write_text(json.dumps({"model": mark, "names": sorted(set(names) | {name})}), encoding="utf-8")


def cmd_head_by_hand(args) -> dict:
    """a head of the mod's that was rigged by hand (art/head3d_src/rigs) given a working folder, so M.U.C.K.'s Adjust Head
    opens it as it is: its rig, the folder it was rendered in, and the level its clay stands at"""
    name = args.name.strip().lower()
    work = HEAD_WORK / f"{name}_by_hand"
    out = run_head(["hand", str(work), str(Path(args.rig).resolve()), str(Path(args.built).resolve()), name, "--clay", args.clay],
                   "head-hand")
    if head_made_in(name) != work:
        raise Refused(f"{args.built} has not made the {name} the mod has now: its files are others.")
    note_made(work, name)
    return out


def cmd_head_open(args) -> dict:
    """a head the mod has, to be sized: where it was made, the picture it is shown by and its size now"""
    import new_head as nh
    name = args.name.strip().lower()
    work = head_made_in(name)
    return {"name": name, **run_head(["still", str(work)], "head-still"),
            "gestures": any(p.name.lower() == f"{name}na.frm" for p in nh.HEADS.glob("*a.frm"))}


def cmd_head_resize(args) -> dict:
    """a head the mod has rendered again at another size, with other teeth, another look or other moves, and put back in its
    place, its old files kept"""
    import new_head as nh
    name = args.name.strip().lower()
    work = head_made_in(name)
    face = json.loads((work / "face.json").read_text(encoding="utf-8"))
    teeth = face.get("teeth")
    if teeth is None:                                # tested before the teeth were kept: its last rig says
        rigs = [p for p in (work / "test").glob("*.json") if p.name not in ("head.json", "still.json")]
        teeth = not rigs or "teeth" in json.loads(rigs[0].read_text(encoding="utf-8"))
    if args.teeth:
        teeth = args.teeth != "none" and args.teeth
    elif isinstance(teeth, dict):
        teeth = f"{teeth['back']},{teeth['show']}"
    how = ["--no-teeth"] if not teeth else [f"--teeth={teeth}"] if isinstance(teeth, str) else []
    look = face.get("look") or {}                    # as it was last rendered, where nothing else is asked for
    clay = args.clay or str(look.get("clay") or 0)
    eyes = args.eyes or ",".join(str(round(255 * p)) for p in look.get("eyes") or [])
    acts = [p.name.lower() for p in nh.HEADS.glob("*a.frm")]
    gestures = args.gestures == "yes" if args.gestures else f"{name}na.frm" in acts      # as it has them now
    note_made(work, name)                            # before the render clears the Test it was found by
    out = run_head(["test", str(work), name, f"--framing={args.framing}"] + how + look_args(clay, eyes)
                   + move_args(args, face.get("move")) + (["--gestures"] if gestures else []), "head-test")
    try:
        put = nh.replace(work / "test" / "frm", name, name, work / "before" / datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    except nh.Refused as e:
        raise Refused(str(e))
    return {**put, "still": out["still"], "framing": out["framing"], "teeth": out["teeth"], "look": out.get("look"),
            "move": out.get("move"), "eyes_lost": out.get("eyes_lost", []), "rest": out["rest"], "preview": out["preview"]}


def cmd_head_voice(args) -> dict:
    work = Path(args.work).resolve()
    if not (work / "face.json").exists():
        raise Refused("Load the model first.")
    return run_head(["voice", str(work), args.stem.lower(), str(Path(args.sound).resolve()), "--words", args.words],
                    "head-voice")


def cmd_head_gestures(args) -> dict:
    """a voiced line's gestures as the user chose them, timed to its recording again"""
    work = Path(args.work).resolve()
    return run_head(["gestures", str(work), args.stem.lower(), args.cues], "head-gestures")


def cmd_dialogue_add_voice(args) -> dict:
    """a recording made a voiced line of a head the mod has, its lip-sync and its gestures with it, and put in the mod"""
    import new_head as nh
    name = args.head.strip().lower()
    sound = Path(args.sound).resolve()
    if not sound.is_file():
        raise Refused(f"There is no file {sound}.")
    work = DIALOGUE_WORK / "new_lines" / name
    work.mkdir(parents=True, exist_ok=True)
    try:
        stem = args.stem.strip().lower() or nh.free_stem(name)
        out = run_head(["voice", str(work), stem, str(sound), "--words", args.words], "head-voice")
        return {**nh.add_line(name, stem, work / "voice"), "seconds": out["seconds"], "cues": out["cues"]}
    except nh.Refused as e:
        raise Refused(str(e))


def cmd_head_name(args) -> dict:
    import new_head as nh
    name = args.name.strip().lower() or nh.suggest(args.words)
    return {"name": name, "problem": nh.name_problem(name)}


def cmd_head_make(args) -> dict:
    import new_head as nh
    work = Path(args.work).resolve()
    try:
        out = nh.install(work / "test" / "frm", args.test_name.lower(), args.name.lower(), work / "voice",
                         [s.lower() for s in args.lines], args.source, False)
    except nh.Refused as e:
        raise Refused(str(e))
    note_made(work, args.name.lower())
    return out


# ---------------------------------------------------------------- the dialogue editor (right-click a critter)
DIALOGUE_WORK = WORK / "dialogue"
DLG_SRC = ROOT / "mod" / "dialog_src"


def dialogue_problem() -> str | None:
    for need, what in ((ROOT / "tools" / "dlg.py", "the dialogue compiler (tools/dlg.py)"),
                       (ROOT / "tools" / "sslc" / "compile.exe", "the script compiler (tools/sslc)"),
                       (ROOT / "scripts_src" / "foc" / "foc_dlg.h", "the dialogue headers (scripts_src/foc)")):
        if not need.exists():
            return f"The dialogue editor needs {what}, which this mod's tools lack."
    return None


def cmd_dialogue_info(_args) -> dict:
    problem = dialogue_problem()
    return {"available": problem is None, "problem": problem}


def script_taken(name: str) -> bool:
    entries = {e.split("#")[0].strip().lower() for e in (ROOT / "mod" / "ids" / "scripts.txt").read_text(
        encoding="utf-8").splitlines()}
    return f"{name}.int" in entries or (DLG_SRC / f"{name}.dlg").exists() or \
        (ROOT / "scripts_src" / "foc" / f"{name}.ssl").exists()


def new_script_name(words: str) -> str:
    stem = re.sub(r"[^a-z0-9]", "", words.lower()) or "talk"
    stem = (stem if stem[0].isalpha() else "t" + stem)[:8]
    if not script_taken(stem):
        return stem
    for n in range(1, 1000):
        cand = stem[:8 - len(str(n))] + str(n)
        if not script_taken(cand):
            return cand
    raise Refused("No free script name is left for it.")


def given_script(args) -> str | None:
    """the script the mod's global script gives this person on this map (ssl_dialogue.script_for), if it has one"""
    if not (ROOT / "scripts_src" / "foc" / "gl_foc.ssl").exists():
        return None
    try:
        import ssl_dialogue
        return ssl_dialogue.script_for(args.map or "", int(args.pid, 0), args.tile, args.elev)
    except Exception:
        return None                                     # as before: a new conversation


def hand_written(script: str, args) -> dict:
    """a conversation written in SSL, read for the window to show (ssl_dialogue.model); it can't be saved from it"""
    if not (ROOT / "scripts_src" / "foc" / f"{script}.ssl").exists():
        raise Refused(f"This critter's script, {script}, is not one of this mod's: its conversation can't be read.")
    try:
        import ssl_dialogue
        return ssl_dialogue.model(script, int(args.pid, 0) if args.pid else -1, args.map or "", args.tile, args.elev)
    except Exception as e:
        raise Refused(f"This critter's script, {script}, is written by hand (scripts_src/foc/{script}.ssl) and could "
                      f"not be read: {type(e).__name__}: {e}")


def cmd_dialogue_open(args) -> dict:
    import dialogue_art
    import dlg_edit
    problem = dialogue_problem()
    if problem:
        raise Refused(problem)
    script = args.script.strip().lower()
    if script.endswith(".int"):
        script = script[:-4]
    by_proto = False
    if not script and args.pid:
        # nobody on the map has a script of their own here: the game gives each one as the player arrives
        # (gl_foc.ssl), by proto, map and hex
        given = given_script(args)
        if given:
            script, by_proto = given, True
    new = not script
    if new:
        script = new_script_name(args.name or "talk")
        tmp = DIALOGUE_WORK / "new" / f"{script}.dlg"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(dlg_edit.new_file(script, args.name or script).encode("utf-8"))
        model = dlg_edit.model(dlg_edit.read(tmp))
        model["file"] = str(DLG_SRC / f"{script}.dlg")
    else:
        path = DLG_SRC / f"{script}.dlg"
        if path.exists():
            try:
                model = dlg_edit.model(dlg_edit.read(path))
            except Exception as e:
                raise Refused(f"{path.name} could not be read: {e}")
        else:
            model = hand_written(script, args)
    art = dialogue_art.screen(DIALOGUE_WORK / "screen")
    out = {"new": new, "script": script, "model": model, "art": art, "read_only": bool(model.get("read_only")),
           "by_proto": by_proto,
           "heads": [{"index": i, "name": n} for i, n in sorted(dialogue_art.head_names().items())],
           "backdrops": [{"index": i, "name": n} for i, n in sorted(dialogue_art.backdrop_names().items()) if i > 0]}
    if args.fid:
        try:
            out["critter"] = dialogue_art.critter(int(args.fid, 0), DIALOGUE_WORK / f"critter_{script}.png")
        except Exception:
            out["critter"] = None
    return out


def cmd_dialogue_head(args) -> dict:
    import dialogue_art
    head = dialogue_art.define(args.head) if args.head else -1
    bg = dialogue_art.define(args.bg) if args.bg else -1
    out = {"head": None, "backdrop": None, "head_index": head if head is not None else -1,
           "bg_index": bg if bg is not None else -1}
    if head is None or (args.head and head < 0 and args.head.strip() != "-1"):
        raise Refused(f"The head {args.head} is not a number or a define the scripts' headers have.")
    try:
        if head >= 0:
            out["head"] = dialogue_art.head(head, DIALOGUE_WORK / "heads" / str(head))
        if bg is not None and bg > 0:
            out["backdrop"] = dialogue_art.backdrop(bg, DIALOGUE_WORK / "backdrops" / f"{bg}.png")
    except SystemExit as e:
        raise Refused(str(e))
    return out


def cmd_dialogue_voice(args) -> dict:
    import dialogue_art
    try:
        return dialogue_art.voice(args.head.lower(), args.stem.lower(),
                                  DIALOGUE_WORK / "voices" / args.head.lower() / f"{args.stem.lower()}.wav")
    except SystemExit as e:
        raise Refused(str(e))


def cmd_dialogue_save(args) -> dict:
    """the editor's conversation into its .dlg (a new one begun first), then the script made from it: dlg.py,
    gen_ids.py, build.py on that one script. The answer gives the script's number for the map (scripts.lst's line,
    from 0, as a map stores it)."""
    import dlg
    import dlg_edit
    model = json.loads(Path(args.model).read_text(encoding="utf-8"))
    path = Path(model["file"])
    script = model["script"].lower()
    if path.suffix.lower() == ".ssl":
        raise Refused(f"This conversation is written by hand in scripts_src/foc/{path.name}. It can be read here, but "
                      "not saved from here.")
    if path.parent.resolve() != DLG_SRC.resolve() or path.stem.lower() != script:
        raise Refused("A dialogue is saved only into the mod's dialogue folder, under its script's name.")
    if not path.exists():
        if script_taken(script):
            raise Refused(f"The script name {script} has been taken since the editor opened: open it again.")
        path.parent.mkdir(parents=True, exist_ok=True)       # a new mod's first dialogue
        path.write_bytes(dlg_edit.new_file(script, args.name or script).encode("utf-8"))
        made = True
    else:
        made = False
    backup = path.read_bytes()
    try:
        dlg_edit.save(path, model)
    except dlg.DlgError as e:
        if made:
            path.unlink()
        else:
            path.write_bytes(backup)
        raise Refused(f"Not saved: {e}")
    steps = [[sys.executable, "-I", str(ROOT / "tools" / "dlg.py"), script],
             [sys.executable, "-I", str(ROOT / "tools" / "gen_ids.py")],
             [sys.executable, "-I", str(ROOT / "tools" / "build.py"), "--file",
              str(ROOT / "scripts_src" / "foc" / f"{script}.ssl")]]
    for cmd in steps:
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise Refused(f"Saved, but {Path(cmd[2]).name} stopped:\n"
                          + "\n".join((r.stdout + r.stderr).strip().splitlines()[-10:]))
    ids = (ROOT / "scripts_src" / "foc" / "foc_ids.h").read_text(encoding="utf-8")
    m = re.search(r"#define SCRIPT_" + re.escape(script.upper()) + r"\s+\((\d+)\)", ids)
    if not m:
        raise Refused(f"Saved, but {script} has no number in foc_ids.h.")
    return {"script": script, "file": str(path), "line": int(m.group(1)), "index": int(m.group(1)) - 1,
            "new_file": made}


def cmd_critter_name(args) -> dict:
    import new_critter as nc
    base = args.base.strip().lower()
    if not base:
        word = re.sub(r"[^a-z0-9]", "", args.name.lower()) or "crit"
        # Fallout 2's own creatures all begin with ma; h or n and then m or f would have it sound like a person
        prefix = {"man": "hm", "woman": "hf", "power": "hp", "mutant": "ma"}.get(
            args.kind or "", "ma" if args.kind in creatures() else "")
        stem = (prefix or ("hf" if args.sex == "f" else "hm")) + (word * 4)[:4]     # six letters, as Fallout's own: bob, hmbobb
        base = stem
        n = 1
        while nc.base_problem(base) and n < 100:
            base = stem[:6 - len(str(n))] + str(n)
            n += 1
    taken = args.name.strip() in port_names() if args.name.strip() else False
    return {"base": base, "problem": nc.base_problem(base),
            "name_problem": f"There is already a critter named {args.name.strip()!r}." if taken else None}


def port_names() -> list[str]:
    import port
    return port.registry_entries(port.IDS / "msg_critters.txt")


def cmd_critter_make(args) -> int:
    """The window gecko opens for the whole build: the Hog rigging's sprites (about half an hour), the recolour,
    then into the mod. Closing the window stops it."""
    set_title(f"Make Critter: {args.name} - closing this window stops it")
    say = Tee(CRITTER_WORK / "make.log")
    say(f"Make Critter: {args.name} ({args.base})")
    say("=" * 44)
    problem = critter_problem()
    if problem:
        banner(say, "NOT DONE", problem)
        input("Press Enter to close this window.")
        return 1
    cmd = [sys.executable, "-I", str(critter_maker()), "make", str(Path(args.work).resolve()), args.base, args.name,
           "--sex", args.sex, "--strength", str(args.strength), "--tone", str(args.tone), "--desc", args.desc]
    if args.height:
        cmd += ["--height", str(args.height)]
    if args.kind:
        cmd += ["--kind", args.kind]
    if args.weapons:
        cmd += ["--weapons", args.weapons]
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", cwd=critter_home(), env=critter_env())
    for line in pr.stdout:
        say(line.rstrip())
    pr.wait()
    if pr.returncode != 0:
        banner(say, "FAILED", "The build stopped; the lines above say where.")
        input("Press Enter to close this window.")
        return 1
    add_pending({"pid": f"critter {args.base}", "name": args.name, "what": "a critter made from a 3D model"})
    banner(say, "FINISHED", "Tools > Apply New Art puts it in the game and in gecko's critter list.")
    say.close()
    input("Press Enter to close this window.")
    return 0


# ------------------------------------------------------------------------------ a critter's sounds, picture and sheets
def cmd_art_open(args) -> dict:
    """All the window shows of a critter: by its sprite's name, or by the art number (--fid) of the one clicked on."""
    import critter_art as ca
    sprite = args.sprite.strip().lower()
    if not sprite and args.fid:
        at = int(args.fid, 0) & 0xFFF
        names = ca.sprites(ca.game())
        if at >= len(names) or not names[at]:
            raise Refused(f"The art list has no critter {at}.")
        sprite = names[at]
    try:
        return ca.open_critter(sprite or "hmjmps")
    except ca.Refused as e:
        raise Refused(str(e))


def cmd_art(args) -> dict:
    """One thing done for a critter (critter_art.py); what was changed waits for Apply New Art."""
    import critter_art as ca
    sprite, what = args.sprite, None
    try:
        if args.cmd == "art-sheet":
            out = ca.sheets(sprite, args.folder, args.by, [c for c in args.codes.upper().split(",") if c], args.scale,
                            args.moving)
        elif args.cmd == "art-play":
            ca.WORK.mkdir(parents=True, exist_ok=True)
            out = ca.play(sprite, args.code, ca.WORK / f"{sprite}{args.code}.wav")
        elif args.cmd == "art-like":
            out, what = ca.sounds_like(sprite, args.other, args.all), f"the sounds of {args.other}"
        elif args.cmd == "art-sound":
            out, what = ca.set_sound(sprite, args.code, args.file), "a sound of its own"
        elif args.cmd == "art-silence":
            out, what = ca.silence(sprite, args.code), "a sound taken away"
        else:
            out = ca.aimed(sprite, json.loads(args.spots) if args.spots else None, args.picture, args.remove,
                           args.fallout2)
            what = "its aimed shot picture"
    except ca.Refused as e:
        raise Refused(str(e))
    if what:
        entry = {"pid": f"critter {sprite}", "name": sprite, "what": what}
        if entry not in read_pending():
            add_pending(entry)
    return out


# ------------------------------------------------------------------------------ the Map Maker

MAP_MAKER = TOOLS / "map_maker.py"


def map_maker_problem() -> str | None:
    if not MAP_MAKER.is_file():
        return "These map tools have no Map Maker (tools/map_maker.py)."
    try:
        import tkinter  # noqa: F401
    except ImportError:
        return (f"The Map Maker's window needs tkinter, which the Python running the map tools ({sys.executable}) "
                "doesn't have.")
    return None


def cmd_map_maker_info(_args) -> dict:
    problem = map_maker_problem()
    return {"available": problem is None, "problem": problem}


def map_maker_folders() -> dict:
    """The game folders the Map Maker opens with: this mod's working copy of Fallout 2 and its Sonora
    (tools/sources.json), then whatever the Map Maker itself finds and remembers, which wins."""
    import map_maker as mm
    out = {}
    base = working_copy()
    if (base / "master.dat").is_file():
        out["fallout2"] = str(base)
    try:
        from port import load_sources
        sonora = load_sources().get("sonora", {}).get("path")
        if sonora and Path(sonora).is_dir():
            out["sonora"] = str(sonora)
    except Exception:                                           # noqa: BLE001 - no games list: the Map Maker's own
        pass
    out.update(mm.found_folders())
    return out


def cmd_map_maker(args) -> int:
    """The Fallout Map Maker's own window (tools/map_maker.py), opened by gecko with no console: what goes wrong is
    written to build/gecko_assets/map_maker.log and shown. --check: the window is made unseen and closed again, and
    the answer says what it opened with."""
    try:
        import tkinter as tk
        import map_maker as mm
        f = map_maker_folders()
        root = tk.Tk()
        if args.check:
            root.withdraw()
        game = mm.Game(f.get("fallout2"), f.get("sonora"))
        mm.App(root, hidden=args.check, game=game)
        if args.check:
            root.update()
            root.destroy()
            print(json.dumps({"ok": True, "fallout2": game.fallout2, "sonora": game.sonora,
                              "colours": game.pal is not None, "circles": game.circles is not None}))
            return 0
        root.mainloop()
        return 0
    except Exception:                                           # noqa: BLE001 - there is no console to read it in
        said = traceback.format_exc()
        try:
            WORK.mkdir(parents=True, exist_ok=True)
            (WORK / "map_maker.log").write_text(said, encoding="utf-8")
            from tkinter import messagebox
            messagebox.showerror("Fallout Map Maker", "The Map Maker stopped:\n\n" + said[-900:])
        except Exception:                                       # noqa: BLE001
            pass
        return 1


# ------------------------------------------------------------------------------ apply

def process_alive(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    k32 = ctypes.windll.kernel32
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.WaitForSingleObject.restype = ctypes.c_uint32
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k32.OpenProcess(0x00100000, False, pid)          # SYNCHRONIZE
    if not h:
        return False
    try:
        return k32.WaitForSingleObject(h, 0) == 0x102    # WAIT_TIMEOUT: still running
    finally:
        k32.CloseHandle(h)


def geckos_running() -> int:
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout.lower()
    except OSError:
        return 0
    return out.count('"muck.exe"') + out.count('"gecko.exe"')     # gecko.exe: an install from before 2026-12-17


class Tee:
    """Lines to the log and, unless quiet, to the window."""

    def __init__(self, path: Path, mode: str = "w", quiet: bool = False):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = path.open(mode, encoding="utf-8")
        self.quiet = quiet

    def __call__(self, text: str = "") -> None:
        if not self.quiet:
            print(text, flush=True)
        self.f.write(text + "\n")
        self.f.flush()

    def close(self) -> None:
        self.f.close()


def set_title(text: str) -> None:
    if os.name == "nt":
        try:
            ctypes.windll.kernel32.SetConsoleTitleW(text)
        except (AttributeError, OSError):
            pass


def read_status() -> dict:
    try:
        return json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_status(**fields) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = STATUS.with_suffix(".tmp")
    tmp.write_text(json.dumps(fields), encoding="utf-8")
    for tries in range(250):                               # Windows refuses it while the window is reading the file
        try:
            os.replace(tmp, STATUS)
            return
        except PermissionError:
            if tries == 249:
                raise
            time.sleep(0.02)


def wait_until(check, say, what: str, ask: bool) -> bool:
    """Ask the person to clear a blocker (close the game, close gecko) until check() is true."""
    while not check():
        say(f"\n{what}")
        if not ask:
            return False
        a = input("Close it, then press Enter to go on (or type q and Enter to stop): ").strip().lower()
        if a == "q":
            return False
    return True


def relaunch(gecko: str, map_path: str, say) -> None:
    cmd = [gecko] + (["-m", map_path] if map_path and Path(map_path).is_file() else [])
    say("\nOpening gecko again" + (f" on {Path(map_path).name}" if len(cmd) > 1 else "") + ".")
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0       # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(cmd, cwd=str(Path(gecko).parent), creationflags=flags, close_fds=True)


def step_label(i: int, tool: str, extra: list[str]) -> str:
    note = STEP_NOTES.get(tool, "")
    return f"--- Step {i} of {len(GAME_STEPS)}: {tool} {' '.join(extra)}".rstrip() + (f"   ({note})" if note else "")


def banner(say, word: str, line2: str = "") -> None:
    say("")
    say("=" * 44)
    say(f"  {word}")
    if line2:
        say(f"  {line2}")
    say("=" * 44)


def cmd_apply(args) -> int:
    """The window gecko opens. It checks that the deploy may run, then hands the steps to a
    worker with no window of its own and shows the worker's log until it is done: FINISHED and
    closes itself, or FAILED and waits. The worker does not depend on this window, so closing
    it early stops nothing (an Apply cut off half way through repack_art.py, 2026-11-12, left
    the registry swapped and a stamp unrewritten)."""
    set_title("Apply New Art - closing this window does not stop it")
    status = read_status()
    if status.get("state") == "running" and status.get("pid") and process_alive(status["pid"]):
        print("An Apply New Art is already running; showing it.")
        return follow(args)

    say = Tee(APPLY_LOG)
    say("Apply New Art")
    say("=" * 44)
    pending = waiting()
    if pending:
        say("Waiting to go in:")
        for p in pending:
            say(f"  {p['pid']}  {p.get('name') or ''}  {p.get('what', '')}")
    if args.wait_pid:
        say(f"\nWaiting for M.U.C.K. (process {args.wait_pid}) to close...")
        t0 = time.time()
        while process_alive(args.wait_pid):
            if time.time() - t0 > 120:
                banner(say, "NOT DONE", "gecko didn't close within two minutes. Nothing was deployed.")
                say.close()
                input("Press Enter to close this window.")
                return 1
            time.sleep(0.3)
    ask = not args.dry_run
    blocked = None
    if BROWSE_MARKER.exists():
        blocked = ("gecko is set up for another game (tools/gecko_browse). Close that gecko so your mod's settings "
                   "come back, then use Apply New Art from the gecko for your mod.")
    elif not wait_until(lambda: geckos_running() == 0, say, "Another gecko window is still open.", ask):
        blocked = "A deploy never runs while gecko is open."
    elif not wait_until(lambda: not games_running(), say, f"The game is running ({', '.join(games_running())}).", ask):
        blocked = "A deploy never runs under the game."
    if blocked:
        banner(say, "NOT DONE", blocked + " Nothing was deployed.")
        if args.gecko and not args.dry_run:
            relaunch(args.gecko, args.map, say)
        say.close()
        if not args.dry_run:
            input("\nPress Enter to close this window.")
        return 1

    if args.dry_run:
        for i, (tool, extra) in enumerate(GAME_STEPS, 1):
            say("\n" + step_label(i, tool, extra))
        if args.gecko:
            say(f"\n(dry run) would open: {args.gecko}" + (f" -m {args.map}" if args.map else ""))
        banner(say, "FINISHED (dry run)", "nothing was run")
        say.close()
        return 0

    say("\nThe work runs on its own: closing this window does not stop it, and gecko opens again at the end.")
    say.close()
    write_status(state="starting", step=0, steps=len(GAME_STEPS), started=time.time())
    cmd = [sys.executable, str(Path(__file__).resolve()), "apply-worker", "--gecko", args.gecko, "--map", args.map]
    if args.fake_steps:
        cmd.append("--fake-steps")
    flags = 0x08000000 | 0x00000200 if os.name == "nt" else 0       # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    worker = subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    write_status(state="running", pid=worker.pid, step=0, steps=len(GAME_STEPS), started=time.time())
    return follow(args)


def follow(args) -> int:
    """Print the log as the worker writes it, until it is done."""
    pos = APPLY_LOG.stat().st_size if APPLY_LOG.exists() else 0
    try:
        while True:
            if APPLY_LOG.exists():
                with APPLY_LOG.open("r", encoding="utf-8", errors="replace") as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                if chunk:
                    print(chunk, end="", flush=True)
            st = read_status()
            state = st.get("state")
            if state in ("finished", "failed"):
                break
            if state == "running" and st.get("pid") and not process_alive(st["pid"]):
                time.sleep(0.5)                       # it may have written its last status just now
                if read_status().get("state") == "running":
                    write_status(**{**st, "state": "failed", "error": "the worker stopped without finishing"})
                continue
            time.sleep(0.4)
    except KeyboardInterrupt:
        print("\nStopped watching. The work goes on; its log is", APPLY_LOG)
        return 0
    st = read_status()
    if st.get("state") == "finished":
        print("\nThis window closes in 5 seconds.", flush=True)
        if not args.no_close_wait:
            time.sleep(5)
        return 0
    if st.get("error") and "worker stopped" in st["error"]:
        print(f"\nFAILED: {st['error']}. Its log is {APPLY_LOG}")
    if not args.no_close_wait:
        input("\nPress Enter to close this window.")
    return 1


def cmd_apply_worker(args) -> int:
    """The steps, with no window: the log and the status file are how it is followed."""
    say = Tee(APPLY_LOG, mode="a", quiet=True)
    ok, failed = True, None
    try:
        for i, (tool, extra) in enumerate(GAME_STEPS, 1):
            write_status(state="running", pid=os.getpid(), step=i, steps=len(GAME_STEPS), tool=tool)
            say("\n" + step_label(i, tool, extra))
            if args.fake_steps:                        # the self-test's stand-in for each tool
                cmd = [sys.executable, "-c", f"import time; print('stand-in for {tool}'); time.sleep(0.4)"]
            else:
                cmd = [sys.executable, str(TOOLS / tool), *extra]
            flags = 0x08000000 if os.name == "nt" else 0               # CREATE_NO_WINDOW
            proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                    creationflags=flags, env={**os.environ, "PYTHONUNBUFFERED": "1"})
            for line in proc.stdout:
                say(line.rstrip("\n"))
            if proc.wait():
                say(f"\n{tool} stopped with an error (exit {proc.returncode}). The steps after it did not run.")
                ok, failed = False, f"step {i}, {tool} (exit {proc.returncode})"
                break
    except Exception:                                  # noqa: BLE001 - written down, not lost
        say(traceback.format_exc())
        ok, failed = False, "the worker itself (see the log)"
    if ok and not args.fake_steps:
        PENDING.unlink(missing_ok=True)
        import shutil
        shutil.rmtree(OVERLAY, ignore_errors=True)      # deployed now: gecko reads it from the mod
    if args.gecko:
        try:
            relaunch(args.gecko, args.map, say)
        except OSError as e:
            say(f"\nCould not open gecko again: {e}")
    if ok:
        banner(say, "FINISHED", "The new pieces are in the palette (Scenery tab, or search for their names).")
    else:
        banner(say, "FAILED", f"at {failed}. Read the lines above; nothing after that step ran.")
    say(f"Log: {APPLY_LOG}")
    say.close()
    write_status(state="finished" if ok else "failed", pid=os.getpid(), step=len(GAME_STEPS), steps=len(GAME_STEPS),
                 error=failed)
    return 0 if ok else 1


# ------------------------------------------------------------------------------ main

def piece_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("picture", type=Path)
    p.add_argument("--name", default="", help="art file name, up to 8 letters")
    p.add_argument("--height", type=int, help="height in game pixels")
    p.add_argument("--scale", type=float, help="instead of --height: game pixels per picture pixel")
    p.add_argument("--kind", choices=list(KINDS), default="prop")
    p.add_argument("--stand", help="foot | centre | X,Y (picture pixel that stands on the hex); "
                                   "default from --kind")
    p.add_argument("--colour", choices=["none", *COLOUR_REFS], default="none",
                   help="move the colours toward these vanilla pieces")
    p.add_argument("--match-amount", type=float, default=1.0)
    p.add_argument("--shadow", action="store_true", help="also make a ground shadow piece")
    p.add_argument("--shadow-name", default="")
    p.add_argument("--white", type=int, default=150)
    p.add_argument("--sat", type=int, default=28)
    p.add_argument("--grain", type=float, default=1.5)
    p.add_argument("--rim", type=float, default=0.30)
    p.add_argument("--radius", type=float, default=3.0)
    p.add_argument("--falloff", type=float, default=0.15)
    p.add_argument("--ao", type=float, help="foot darkening; default from --kind")
    p.add_argument("--seed", type=int, default=7)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    p = sub.add_parser("suggest-name")
    p.add_argument("word", nargs="?", default="")
    p.add_argument("--pid", type=lambda s: int(s, 0), help="start from this scenery proto's art name")
    p.add_argument("--suffix", default="")
    p = sub.add_parser("preview")
    piece_args(p)
    p.add_argument("--out", type=Path, default=WORK / "preview.png")
    p = sub.add_parser("create")
    piece_args(p)
    p.add_argument("--title", required=True, help="the name the game shows")
    p.add_argument("--text", required=True, help="the examine text")
    for name in ("mirror", "resize"):
        p = sub.add_parser(name)
        p.add_argument("pid", type=lambda s: int(s, 0))
        p.add_argument("--name", required=True)
        if name == "resize":
            p.add_argument("--scale", type=float, required=True)
            p.add_argument("--pixel", action="store_true")
    p = sub.add_parser("text")
    p.add_argument("pid", type=lambda s: int(s, 0))
    p.add_argument("--title")
    p.add_argument("--text")
    sub.add_parser("pending")
    sub.add_parser("own-pieces")
    sub.add_parser("sources")
    p = sub.add_parser("source")
    p.add_argument("name")
    p.add_argument("--new", action="store_true", help="also list the pieces Fallout 2 doesn't have")
    p = sub.add_parser("port")
    p.add_argument("source")
    p.add_argument("pid", type=lambda s: int(s, 0))
    sub.add_parser("stamp-games")
    p = sub.add_parser("stamp-convert")
    p.add_argument("source")
    p.add_argument("stamp")
    p = sub.add_parser("map-copy")
    p.add_argument("map", help="a Fallout 1 map's name, without .map")
    p.add_argument("--name", default="")
    p.add_argument("--file", type=Path)
    for name in ("building-preview", "building-create"):
        p = sub.add_parser(name)
        p.add_argument("picture", type=Path)
        p.add_argument("--prefix", default="", required=name == "building-create",
                       help="piece names PREFIX001.frm ..., 1 to 5 letters")
        p.add_argument("--stamp", default="", help="the stamp's name in gecko's patterns\\Custom")
        p.add_argument("--height", type=int)
        p.add_argument("--scale", type=float)
        p.add_argument("--line", nargs="+", default=["auto"], help="the foot, left to right: X,Y X,Y ... or auto")
        p.add_argument("--wall-top", default="auto",
                       help="the walls' height above the foot in picture pixels, auto, or none (roof stays in the walls)")
        p.add_argument("--colour", choices=["none", "walls"], default="none")
        p.add_argument("--rim", type=float, default=0.25)
        if name == "building-preview":
            p.add_argument("--out", type=Path, default=WORK / "building.png")
    for name in ("tiles-preview", "tiles-create"):
        p = sub.add_parser(name)
        p.add_argument("picture", type=Path)
        p.add_argument("--prefix", default="", required=name == "tiles-create",
                       help="tile names PREFIX01.frm ..., 1 to 6 letters")
        p.add_argument("--stamp", default="", help="the stamp's name in gecko's patterns\\Custom (none: no stamp)")
        p.add_argument("--block", type=int, default=2, help="squares a side the picture covers")
        p.add_argument("--roof", action="store_true")
        p.add_argument("--rotate", type=float, default=0.0, help="degrees clockwise, any number")
        p.add_argument("--repeat-edges", action="store_true")
        p.add_argument("--even-light", action="store_true")
        p.add_argument("--own-colours", action="store_true")
        if name == "tiles-preview":
            p.add_argument("--out", type=Path, default=WORK / "tiles.png")
    p = sub.add_parser("apply")
    p.add_argument("--wait-pid", type=int, default=0)
    p.add_argument("--gecko", default="")
    p.add_argument("--map", default="")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--fake-steps", action="store_true", help=argparse.SUPPRESS)      # the self-test's
    p.add_argument("--no-close-wait", action="store_true", help=argparse.SUPPRESS)   # the self-test's
    sub.add_parser("critter-info")
    p = sub.add_parser("critter-load")
    p.add_argument("model")
    p.add_argument("--kind", default=None, help="a creature's (critter-info lists them); a person if not given")
    p.add_argument("--turn", type=int, default=0, help="a creature: quarter turns more than were guessed")
    p = sub.add_parser("art-open")                     # Sounds, Aimed Shot and Sprite Sheets: critter_art.py
    p.add_argument("--sprite", default="")
    p.add_argument("--fid", default="")
    for name in ("art-sheet", "art-like", "art-sound", "art-silence", "art-play", "art-aimed"):
        p = sub.add_parser(name)
        p.add_argument("sprite")
        if name == "art-sheet":
            p.add_argument("folder", type=Path)
            p.add_argument("--by", choices=("animation", "facing"), default="animation")
            p.add_argument("--codes", default="")
            p.add_argument("--scale", type=int, default=1)
            p.add_argument("--moving", action="store_true")
        elif name == "art-like":
            p.add_argument("other")
            p.add_argument("--all", action="store_true")
        elif name in ("art-sound", "art-silence", "art-play"):
            p.add_argument("code")
            if name == "art-sound":
                p.add_argument("file", type=Path)
        elif name == "art-aimed":
            p.add_argument("--fallout2", nargs="?", const="hmjmps", default="")
            p.add_argument("--picture", type=Path)
            p.add_argument("--spots", default="")
            p.add_argument("--remove", action="store_true")
    p = sub.add_parser("critter-preview")
    p.add_argument("work")
    p.add_argument("--joints", default="", help="a file of the joints as moved: {joint: [x, y, z]}")
    p.add_argument("--shoulders", type=float, default=1.0, help="how far apart its shoulders stand (1: the rigging's)")
    p.add_argument("--width", type=float, default=1.0, help="how wide the whole body is (1: the model's own)")
    for k in ("chest", "waist", "belly", "arms", "head"):
        p.add_argument("--" + k, type=float, default=1.0, help=f"its {k} (critter.py body --{k}; 1: as it is)")
    p.add_argument("--tone", type=float, default=1.0, help="its skin's lightness (critter.py preview --tone)")
    p.add_argument("--height", type=float, default=None, help="in pixels; its kind's own if not given (kinds.py)")
    p.add_argument("--sex", choices=("m", "f"), default="m")
    p.add_argument("--strength", type=float, default=1.0)
    p.add_argument("--skin", choices=("auto", "own", "body", "heat"), default="auto",
                   help="its weights (critter.py body --skin): auto keeps a rig's own, else bone heat")
    p.add_argument("--kind", default=None,
                   help="what it is (kinds.py: a man, a woman, power armour, a super mutant; or a creature, "
                        "monster_kinds.py); by --sex if not given")
    p.add_argument("--build", choices=("own", "hog"), default="own",
                   help="its proportions (critter.py body --build): own keeps the model's, hog stretches it to the "
                        "Hog body's")
    sub.add_parser("dialogue-info")
    p = sub.add_parser("dialogue-open")
    p.add_argument("--script", default="", help="the critter's script (scripts.lst's name); none: a new dialogue")
    p.add_argument("--name", default="", help="the critter's name, a new script's name's start")
    p.add_argument("--fid", default="", help="the critter's art, drawn where it has no head")
    p.add_argument("--pid", default="", help="its proto, map and hex: who the game's global script gives a script to")
    p.add_argument("--map", default="")
    p.add_argument("--tile", type=int, default=-1)
    p.add_argument("--elev", type=int, default=0)
    p = sub.add_parser("dialogue-head")
    p.add_argument("--head", default="-1")
    p.add_argument("--bg", default="-1")
    p = sub.add_parser("dialogue-voice")
    p.add_argument("--head", required=True)
    p.add_argument("--stem", required=True)
    p = sub.add_parser("dialogue-add-voice")
    p.add_argument("--head", required=True, help="a head of the mod's own")
    p.add_argument("--sound", required=True, help="the recording")
    p.add_argument("--words", default="", help="what it says")
    p.add_argument("--stem", default="", help="the line's name; the head's own and a number with none")
    p = sub.add_parser("dialogue-save")
    p.add_argument("--model", required=True, help="a file of the editor's model (JSON)")
    p.add_argument("--name", default="")

    def moves(p):
        p.add_argument("--glasses", default="", choices=("", "yes", "no"), help="it wears glasses, which are held still")
        p.add_argument("--covered", default="", choices=("", "none", "right", "left"), help="its eye under a patch")
        p.add_argument("--eyeballs", default="", choices=("", "yes", "no"), help="its eyes turn as balls behind their lids")
        p.add_argument("--open", default="", help="how far its mouth opens, 1 wide (talking_head.py)")
    p = sub.add_parser("head-load")
    p.add_argument("model")
    p.add_argument("--turn", type=int, default=0, choices=(0, 90, 180, 270))
    p = sub.add_parser("head-test")
    p.add_argument("work")
    p.add_argument("--name", required=True, help="the head's name: five letters or numbers")
    p.add_argument("--points", default="", help="a file of the face's points as the dots were left")
    p.add_argument("--no-teeth", action="store_true")
    p.add_argument("--framing", default="", help="TOP,CHIN,X: its size and place in the dialogue window (talking_head.py)")
    p.add_argument("--teeth", default="", help="BACK,SHOW: where its teeth stand (talking_head.py)")
    p.add_argument("--clay", default="", help="how much of its skin is clay, 0 to 1 (talking_head.py)")
    p.add_argument("--eyes", default="", help="R,G,B: its eyes' colour; its model's own with none, or \"own\"")
    moves(p)
    p.add_argument("--gestures", action="store_true", help="what it does while it speaks, too: three minutes more")
    p = sub.add_parser("head-gestures")
    p.add_argument("work")
    p.add_argument("--stem", required=True)
    p.add_argument("--cues", required=True, help="a file of them: [[the sentence, its gesture], ...]")
    p = sub.add_parser("head-move")
    p.add_argument("work")
    p.add_argument("--points", default="")
    moves(p)
    p = sub.add_parser("head-look")
    p.add_argument("work")
    for name in ("--points", "--framing", "--clay", "--eyes"):
        p.add_argument(name, default="")
    moves(p)
    p = sub.add_parser("head-mouth")
    p.add_argument("work")
    p.add_argument("--points", default="")
    p.add_argument("--teeth", default="")
    moves(p)
    p = sub.add_parser("head-screen")
    p.add_argument("--bg", type=int, default=0, help="the backdrop's number")
    p = sub.add_parser("head-by-hand")
    for what in ("--name", "--rig", "--built"):
        p.add_argument(what, required=True)
    p.add_argument("--clay", default="0.66")
    p = sub.add_parser("head-open")
    p.add_argument("--name", required=True)
    p = sub.add_parser("head-resize")
    p.add_argument("--name", required=True)
    p.add_argument("--framing", required=True)
    p.add_argument("--teeth", default="", help="BACK,SHOW, or none; as it was last rendered when not given")
    p.add_argument("--clay", default="", help="0 to 1; as it was last rendered when not given")
    p.add_argument("--eyes", default="", help="R,G,B, or own; as it was last rendered when not given")
    moves(p)
    p.add_argument("--gestures", default="", choices=("", "yes", "no"), help="what it does while it speaks; as it has them now")
    p = sub.add_parser("head-voice")
    p.add_argument("work")
    p.add_argument("--stem", required=True, help="the line's name, eight letters at most")
    p.add_argument("--sound", required=True)
    p.add_argument("--words", default="")
    p = sub.add_parser("head-name")
    p.add_argument("--name", default="")
    p.add_argument("--words", default="", help="the head's own name, a suggestion's start")
    p = sub.add_parser("head-make")
    p.add_argument("work")
    p.add_argument("--test-name", required=True, help="the name the last test was made under")
    p.add_argument("--name", required=True)
    p.add_argument("--lines", nargs="*", default=[])
    p.add_argument("--source", default="")
    p = sub.add_parser("critter-shape")
    p.add_argument("work")
    p.add_argument("--joints", default="", help="a file of the joints as moved: {joint: [x, y, z]}")
    p.add_argument("--sex", choices=("m", "f"), default="m")
    p.add_argument("--skin", choices=("auto", "own", "body", "heat"), default="auto")
    p.add_argument("--kind", default=None)
    p.add_argument("--build", choices=("own", "hog"), default="own")
    p = sub.add_parser("critter-name")
    p.add_argument("--name", default="")
    p.add_argument("--base", default="")
    p.add_argument("--sex", choices=("m", "f"), default="m")
    p.add_argument("--kind", default=None)
    p = sub.add_parser("critter-make")                 # opened by gecko in a window of its own
    p.add_argument("work")
    p.add_argument("base")
    p.add_argument("name")
    p.add_argument("--height", type=float, default=None, help="in pixels; its kind's own if not given (kinds.py)")
    p.add_argument("--sex", choices=("m", "f"), default="m")
    p.add_argument("--kind", default=None)
    p.add_argument("--strength", type=float, default=1.0)
    p.add_argument("--tone", type=float, default=1.0, help="its skin's lightness, as its preview's")
    p.add_argument("--desc", default="")
    p.add_argument("--weapons", default=None, help="a person's: goatboy (his, with our pistol and shotgun) or fallout2")
    sub.add_parser("map-maker-info")
    p = sub.add_parser("map-maker")                    # opened by gecko: the Map Maker's own window
    p.add_argument("--check", action="store_true", help="make the window unseen, close it and say what it opened with")
    p = sub.add_parser("apply-worker")                 # started by apply, with no window
    p.add_argument("--gecko", default="")
    p.add_argument("--map", default="")
    p.add_argument("--fake-steps", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.cmd == "apply-worker":
        return cmd_apply_worker(args)
    if args.cmd == "map-maker":
        return cmd_map_maker(args)
    if args.cmd == "critter-make":
        try:
            return cmd_critter_make(args)
        except Exception:                                       # keep the window open to read it
            traceback.print_exc()
            input("\nMake Critter failed. Press Enter to close this window.")
            return 1
    if args.cmd == "apply":
        try:
            return cmd_apply(args)
        except Exception:                                       # keep the window open to read it
            traceback.print_exc()
            input("\nApply New Art failed. Press Enter to close this window.")
            return 1

    handlers = {"info": cmd_info, "suggest-name": cmd_suggest_name, "preview": cmd_preview,
                "create": cmd_create, "mirror": cmd_mirror, "resize": cmd_resize,
                "text": cmd_text, "pending": cmd_pending, "own-pieces": cmd_own_pieces,
                "sources": cmd_sources, "source": cmd_source, "port": cmd_port,
                "stamp-games": cmd_stamp_games, "stamp-convert": cmd_stamp_convert,
                "map-copy": cmd_map_copy,
                "building-preview": cmd_building_preview, "building-create": cmd_building_create,
                "tiles-preview": cmd_tiles_preview, "tiles-create": cmd_tiles_create,
                "critter-info": cmd_critter_info, "critter-load": cmd_critter_load,
                "critter-preview": cmd_critter_preview, "critter-shape": cmd_critter_shape,
                "dialogue-info": cmd_dialogue_info, "dialogue-open": cmd_dialogue_open,
                "dialogue-head": cmd_dialogue_head, "dialogue-voice": cmd_dialogue_voice,
                "dialogue-add-voice": cmd_dialogue_add_voice, "dialogue-save": cmd_dialogue_save,
                "head-load": cmd_head_load, "head-test": cmd_head_test, "head-voice": cmd_head_voice,
                "head-name": cmd_head_name, "head-make": cmd_head_make,
                "head-screen": cmd_head_screen, "head-by-hand": cmd_head_by_hand, "head-open": cmd_head_open, "head-resize": cmd_head_resize,
                "head-mouth": cmd_head_mouth, "head-look": cmd_head_look, "head-move": cmd_head_move, "head-gestures": cmd_head_gestures,
                "critter-name": cmd_critter_name,
                "art-open": cmd_art_open, "art-sheet": cmd_art, "art-like": cmd_art, "art-sound": cmd_art,
                "art-silence": cmd_art, "art-play": cmd_art, "art-aimed": cmd_art,
                "map-maker-info": cmd_map_maker_info}
    missing = missing_packages() if args.cmd != "info" else []
    if missing:
        result = {"ok": False, "missing": missing, "python_path": sys.executable,
                  "error": f"The Python running the map tools ({sys.executable}) doesn't have {', '.join(missing)}, "
                           f"which they need. Install them with: \"{sys.executable}\" -m pip install {' '.join(missing)}"}
        print(json.dumps(result))
        return 1
    if args.cmd not in NO_BASE_NEEDED and (result := missing_working_copy()):
        print(json.dumps(result))
        return 1
    try:
        result = {"ok": True, **handlers[args.cmd](args)}
    except Refused as e:
        result = {"ok": False, "error": str(e)}
    except SystemExit as e:                                     # a tool's own sys.exit("message")
        result = {"ok": False, "error": str(e.code) if e.code not in (None, 0) else "stopped"}
    except Exception as e:                                      # noqa: BLE001 - gecko shows it
        result = {"ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}
        if isinstance(e, ModuleNotFoundError) and e.name in PACKAGES:
            result.update(missing=[PACKAGES[e.name]], python_path=sys.executable)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
