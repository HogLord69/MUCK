#!/usr/bin/env python3
"""
new_critter.py - put a critter built from a 3D model (art/critter_maker_src, the Hog rigging) into the mod.

    python tools/new_critter.py FRM_DIR BASE "Name" --sex m|f [--desc TEXT] [--source TEXT] [--dry-run]
    python tools/new_critter.py --repair [MAP ...] [--dry-run]

A creature (art/monster_src, one of the kinds in its monster_kinds.py) goes in with --kind KIND --like SPRITE: its
proto is then a copy of Fallout 2's own creature with that sprite (MONSTER_PROTO), so it has that one's health, attacks,
kill type and behaviour; its line in the art list names that sprite as its stand-in, "<base>,<that one's line>", with ",1"
when it has a run; and it gets that one's sounds.

FRM_DIR holds <BASE><code>.FRM (and .FR0..FR5), as build_critter.sh writes them. What is written:
  mod/data/art/critters/<base><code>.frm     lower case, as every mod critter's
  mod/ids/art_critters.txt                   "<base>,11,1" for a man, "<base>,11" for a woman (as hmpcot / hfpcot)
  mod/data/proto/critters/<index>.pro        Fallout 2's "Healthy Slave" (npc_protos.HUMAN) with this art, the
                                             name, no script of its own, the townsfolk team,
                                             the gender
  mod/ids/proto_critters.txt, msg_critters.txt, msg_critters_desc.txt, pro_crit.msg
  mod/assets.csv                             a row for the model it was made from
Refuses a BASE that is taken (in the art list or as files) or longer than six letters. Then gen_ids.py and
deploy.py (gecko's Tools > Apply New Art runs them) put it in the game and in gecko's critter list.

--repair gives critters made before M.U.C.K. 2026-12-15c their own art number (it came out one too high), in the
mod and on its maps, and on any other MAP given. deploy.py does the same by itself when there is one.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import glob
import json
import os
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import port  # noqa: E402
from foclib import TYPE_NAME, GameIndex, MapFile, parse_pro  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CRIT_DIR = ROOT / "mod" / "data" / "proto" / "critters"
REG = port.IDS / "proto_critters.txt"
NAMES = port.IDS / "msg_critters.txt"
DESCS = port.IDS / "msg_critters_desc.txt"
HUMAN = 0x1000014          # Fallout 2's "Healthy Slave": a plain townsperson (npc_protos.py's template too)
STATS_OFF, STAT_GENDER = 48, 34
TEAM = 1                   # the team every Fallout 2 peasant is on


def registry(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


ART_DIR = ROOT / "mod" / "data" / "art" / "critters"
ART_REG = port.IDS / "art_critters.txt"
ASSETS = ROOT / "mod" / "assets.csv"
# The engine counts the art list from 0 and FOC_START is a line number, counted from 1: hence the -1 (port.py cmd_art).
ART_START = port.FOC_START["art_critters"] - 1
PROTO_START = port.FOC_START["proto_critters"]


class Refused(Exception):
    pass


def art_entries() -> list[str]:
    """Every slot of the art list, a retired one blank (port.registry_slots): its index is ART_START + position."""
    return port.registry_slots(ART_REG)[1]


def base_problem(base: str) -> str | None:
    if not re.fullmatch(r"[a-z][a-z0-9]{2,5}", base):
        return "The sprite name is 3 to 6 letters or digits, starting with a letter."
    if any(e and e.split(",")[0].strip().lower() == base for e in art_entries()):
        return f"There is already a critter called {base}."
    if glob.glob(str(ART_DIR / f"{base}*")):
        return f"There are already sprite files called {base}..."
    if base in port.vanilla_critter_bases():            # its files would lie over the game's own: hmwarr is the tribal
        return f"{base} is one of Fallout 2's own sprites."
    return None


def frm_files(frm_dir: Path, base: str) -> list[Path]:
    up = base.upper()
    out = [p for p in frm_dir.iterdir()
           if p.is_file() and p.name.upper().startswith(up) and re.fullmatch(r"\.FR[M0-5]", p.suffix.upper())]
    if not any(p.suffix.upper() == ".FRM" and p.name.upper() == f"{up}AA.FRM" for p in out):
        raise Refused(f"{frm_dir} has no {up}AA.FRM: the build did not finish")
    return sorted(out)


# its line in critters.lst after the name, by kind (as Fallout 2's own: hmjmps, the mod's women, hapowr, mamtnt)
ART_LINE = {"man": "11,1", "woman": "11", "power": "21,1", "mutant": "21"}


# whose numbers a creature of a kind copies, where it isn't the first of Fallout 2's with the sprite it is like: the
# floater's first proto is a test, and the wasp's (the fruit fly) has no kill type
MONSTER_PROTO = {"cazador": 0x100000C, "bloatfly": 0x100000C, "radroach": 0x100017E}


def like_line(gi: GameIndex, like: str) -> int:
    """a sprite's own line in critters.lst, counted from 0: what another line names as its stand-in"""
    for i, line in enumerate(gi.vfs.read("art\\critters\\critters.lst").decode("latin1").splitlines()):
        if line.split(",")[0].strip().lower() == like.lower():
            return i
    raise Refused(f"This game has no critter {like}.")


def like_proto(gi: GameIndex, kind: str, like: str) -> int:
    """the critter proto a creature of this kind copies"""
    if kind in MONSTER_PROTO:
        return MONSTER_PROTO[kind]
    line = like_line(gi, like)
    count = len(gi.vfs.read("proto\\critters\\critters.lst").decode("latin1").splitlines())
    for i in range(1, count + 1):
        try:
            data = gi.vfs.read(gi.proto_path((1 << 24) | i))
        except Exception:  # noqa: BLE001 - a line with no file
            continue
        if data and len(data) > 400 and struct.unpack_from(">I", data, 8)[0] & 0xFFF == line:
            return (1 << 24) | i
    raise Refused(f"No critter of this game has the sprite {like}.")


def install(frm_dir: Path, base: str, name: str, sex: str, desc: str, source: str, dry_run: bool,
            kind: str | None = None, like: str | None = None) -> dict:
    kind = kind or ("woman" if sex == "f" else "man")
    if kind not in ART_LINE and not like:
        raise Refused(f"A {kind} needs the Fallout 2 creature it is like.")
    base = base.strip().lower()
    problem = base_problem(base)
    if problem:
        raise Refused(problem)
    name = name.strip()
    if not name:
        raise Refused("The critter needs a name.")
    files = frm_files(frm_dir, base)
    entries = art_entries()
    art_index = ART_START + len(entries)
    head, pro_entries = port.registry_slots(REG)
    wrong = port.proto_slots_wrong(pro_entries, PROTO_START)
    if wrong:
        raise Refused("mod/ids/proto_critters.txt is out of order (" + "; ".join(wrong[:3]) + "): fix it first.")
    index = PROTO_START + len(pro_entries)
    fn = f"{index:08d}.pro"
    if (CRIT_DIR / fn).exists():
        raise Refused(f"{fn} is there already but not in mod/ids/proto_critters.txt: fix the list first.")
    names = port.registry_entries(NAMES)
    if name in names:
        raise Refused(f"There is already a critter named {name!r}: give this one another name.")
    msg_id = port.msg_id_for_index(len(names))
    gi = GameIndex(pristine=False)
    copied = like_proto(gi, kind, like) if like else HUMAN
    buf = bytearray(gi.vfs.read(gi.proto_path(copied)))
    struct.pack_into(">i", buf, 0, (1 << 24) | index)
    struct.pack_into(">i", buf, 4, msg_id)
    struct.pack_into(">i", buf, 8, 0x01000000 | art_index)
    struct.pack_into(">i", buf, 28, -1)
    if like:
        runs = any(p.name.upper() == f"{base.upper()}AT.FRM" for p in files)
        line = f"{like_line(gi, like)}" + (",1" if runs else "")
    else:
        struct.pack_into(">i", buf, 40, TEAM)
        struct.pack_into(">i", buf, STATS_OFF + 4 * STAT_GENDER, 1 if sex == "f" else 0)
        line = ART_LINE[kind]
    result = {"base": base, "art_index": art_index, "proto": index, "pid": (1 << 24) | index, "name": name,
              "files": len(files), "copied": copied}
    if dry_run:
        return result
    ART_DIR.mkdir(parents=True, exist_ok=True)
    for p in files:
        (ART_DIR / p.name.lower()).write_bytes(p.read_bytes())
    art_head, art_slots = port.registry_slots(ART_REG)
    assert ART_START + len(art_slots) == art_index
    ART_REG.write_text("\n".join(art_head + art_slots + [f"{base},{line}"]) + "\n",
                       encoding="utf-8")
    CRIT_DIR.mkdir(parents=True, exist_ok=True)
    (CRIT_DIR / fn).write_bytes(bytes(buf))
    REG.write_text("\n".join(head + pro_entries + [fn]) + "\n", encoding="utf-8")
    names.append(name)
    NAMES.write_text("\n".join(names) + "\n", encoding="utf-8")
    descs = {k: v for k, v in (ln.split("\t", 1) for ln in registry(DESCS) if "\t" in ln)}
    descs[name] = desc.strip() or f"You see {name}."
    DESCS.write_text("".join(f"{k}\t{v}\n" for k, v in descs.items()), encoding="utf-8")
    port.write_merged_msg("critters")
    with open(ASSETS, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([datetime.date.today().isoformat(), "model", "art", source, "",
                                f"mod/data/art/critters/{base}*.frm", art_index,
                                f"{name}: " + (f"a 3D model made into a creature with New Vegas's moves for a {kind} "
                                               "(art/monster_src); " if like else
                                               "a 3D model made into a critter on the Hog rigging "
                                               "(art/critter_maker_src); ")
                                + "credit the model's author before release"])
    if like:
        result["sounds"] = like_sounds(base, like)
    return result


def like_sounds(base: str, like: str) -> list[str]:
    """the sounds of the creature it is like, under its own name: the game finds a sound by the sprite's six letters, so a
    new sprite is silent without them"""
    import critter_art
    try:
        return critter_art.sounds_like(base, like)["made"]
    except critter_art.Refused as e:
        print(f"no sounds: {e}", flush=True)
        return []


# ------------------------------------------------------------------------------ critters made before the fix

# Until M.U.C.K. 2026-12-15c the art number came out one too high (ART_START lacked its -1), so a critter drew the
# next one in the list, and the newest nothing. The number is in three places: the critter's proto, its row in
# mod/assets.csv, and every critter already standing on a map, since a map file keeps each one's own art.
MADE_NOTE = "a 3D model made into a critter on the Hog rigging"
BACKUPS = ROOT / "_safety_backups" / "critter_numbers"
MAPS = ROOT / "mod" / "data" / "maps"


def made_critters() -> list[dict]:
    """Every critter Make Critter has put in, in the art list's order: the art number written down for it, its right
    one, and its proto with the number that has now (None for one whose proto is gone or has been given other art)."""
    if not ASSETS.is_file():
        return []
    slots = [e.split(",")[0].strip().lower() for e in art_entries()]
    made = []
    with open(ASSETS, newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f):
            if len(row) < 8 or row[1] != "model" or MADE_NOTE not in row[7] or not row[6].strip().isdigit():
                continue
            m = re.fullmatch(r"mod/data/art/critters/(\w+)\*\.frm", row[5].replace("\\", "/"))
            if m and m[1].lower() in slots:
                made.append({"base": m[1].lower(), "name": row[7].split(f": {MADE_NOTE}")[0],
                             "written": int(row[6]), "right": ART_START + slots.index(m[1].lower())})
    made.sort(key=lambda c: c["right"])

    protos = {}                                          # number -> [message number, art number]
    for i, fn in enumerate(port.registry_slots(REG)[1]):
        p = CRIT_DIR / fn
        if fn and p.is_file():
            _pid, msg, fid = struct.unpack(">3i", p.read_bytes()[:12])
            protos[PROTO_START + i] = [msg, fid & 0xFFF]
    names = port.registry_entries(NAMES)
    for c in made:
        msg = port.msg_id_for_index(names.index(c["name"])) if c["name"] in names else None
        c["named"] = [n for n, (m, _art) in protos.items() if m == msg]
    claimed = {n for c in made for n in c["named"]}
    for c in made:
        # One renamed since (Name and Examine Text) has another message number. Protos are only ever added at the
        # end, so of those with its number the lowest is its own and a later one belongs to the next critter.
        pool = c["named"] or [n for n in protos if n not in claimed]
        own = [n for n in pool if protos[n][1] == c["right"]] or \
              [n for n in pool if protos[n][1] == c["right"] + 1 and c["written"] == c["right"] + 1]
        c["proto"] = min(own) if own else None
        c["art"] = protos[c["proto"]][1] if own else None
        if own:
            claimed.add(c["proto"])
            protos[c["proto"]][1] = c["right"]           # as it will be, for the critters after it
    return made


def wrong_numbers() -> list[dict]:
    """The critters an earlier build gave the next critter's art number, and nobody has put right yet."""
    return [c for c in made_critters() if c["written"] == c["right"] + 1]


def repair(base_dir: Path | None = None, maps: list[Path] = (), every_map: bool = False, dry_run: bool = False,
           say=print) -> dict:
    """Give each of them its own number: in its proto, on the mod's maps (and any given), and in assets.csv.
    deploy.py runs this, so Tools > Apply New Art does. Does nothing at all when every number is right, unless
    every_map: then the maps are read for critters of any Make Critter proto that still draw the next one's art.
    Every file is copied to _safety_backups/critter_numbers first."""
    out = {"critters": 0, "on_maps": 0, "unread": []}
    made = made_critters()
    wrong = [c for c in made if c["written"] == c["right"] + 1]
    look_for = {(1 << 24) | c["proto"]: c for c in (made if every_map else wrong) if c["proto"] is not None}
    if not wrong and not (every_map and look_for):
        return out
    backup = BACKUPS / datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")

    def write(path: Path, data: bytes, kept_as: str) -> None:
        if dry_run:
            return
        kept = backup / kept_as
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(path.read_bytes())
        was = path.stat()
        path.write_bytes(data)
        # Two seconds later than it was, not now: deploy.py takes the newer of a map's two copies for the one with
        # the latest edits, and both are changed here.
        os.utime(path, ns=(was.st_atime_ns, was.st_mtime_ns + 2_000_000_000))

    if wrong:
        say("Critters made with an earlier build, which drew the next critter's sprite:")
    # the maps first and assets.csv last: stopped half way, the next run finds what is left
    gi = GameIndex(base_dir, pristine=False)
    folders = [("mod_maps", MAPS), ("deployed_maps", gi.base / "mods" / "foc" / "maps")]
    files = [(f"{tag}/{p.name}", p) for tag, d in folders if d.is_dir()
             for p in sorted(d.iterdir()) if p.suffix.lower() == ".map"]
    seen = {p.resolve() for _, p in files}
    files += [(f"other_maps/{i}/{p.name}", p) for i, p in enumerate(map(Path, maps)) if p.resolve() not in seen]

    def proto_of(pid: int):
        """The game's, or the mod's own file for one made since the last deploy."""
        have = gi.proto(pid)
        own = ROOT / "mod" / "data" / "proto" / TYPE_NAME.get(pid >> 24, "") / f"{pid & 0xFFFFFF:08d}.pro"
        return have if have is not None or not own.is_file() else parse_pro(own.read_bytes())

    changed = {}
    for kept_as, path in files:
        try:
            raw = bytearray(path.read_bytes())
            if not any(struct.pack(">I", pid) in raw for pid in look_for):
                continue
            objects = MapFile.parse(bytes(raw), proto_of).objects
        except (OSError, ValueError, struct.error, IndexError) as e:
            out["unread"].append(str(path))
            say(f"  {path}: could not be read ({e}), so nothing on it was changed")
            continue
        n = 0
        for o in objects:
            c = look_for.get(o.pid)
            if c and (o.fid >> 24) & 0xF == 1 and (o.fid & 0xFFF) == c["right"] + 1:
                struct.pack_into(">I", raw, o.fid_offset, (o.fid & ~0xFFF & 0xFFFFFFFF) | c["right"])
                n += 1
        if n:
            write(path, bytes(raw), kept_as)
            changed[path.name.upper()] = max(n, changed.get(path.name.upper(), 0))
    out["on_maps"] = sum(changed.values())
    for c in wrong:
        if c["proto"] is None:
            say(f"  {c['name']} ({c['base']}): its proto is gone or has other art now; left alone")
        elif c["art"] != c["right"]:
            p = CRIT_DIR / f"{c['proto']:08d}.pro"
            buf = bytearray(p.read_bytes())
            fid = struct.unpack_from(">I", buf, 8)[0]
            struct.pack_into(">I", buf, 8, (fid & ~0xFFF & 0xFFFFFFFF) | c["right"])
            write(p, bytes(buf), f"protos/{p.name}")
            out["critters"] += 1
            say(f"  {c['name']} ({c['base']}): art {c['art']} -> {c['right']}, its own")
        else:
            say(f"  {c['name']} ({c['base']}): its proto has its own number already")
    for name, n in sorted(changed.items()):
        say(f"  {name}: {n} critter(s) standing on it")
    if wrong and not out["unread"]:
        text = ASSETS.read_bytes()
        for c in wrong:
            row = f"mod/data/art/critters/{c['base']}*.frm,".encode()
            text = text.replace(row + str(c["written"]).encode() + b",", row + str(c["right"]).encode() + b",")
        write(ASSETS, text, "assets.csv")
    if not dry_run and backup.is_dir():
        say(f"  as they were: {backup}")
    return out


def main() -> int:
    if "--repair" in sys.argv[1:]:
        rest = [a for a in sys.argv[1:] if a != "--repair"]
        done = repair(maps=[Path(a) for a in rest if a != "--dry-run"], every_map=True, dry_run="--dry-run" in rest)
        print(f"{done['critters']} critter(s) given their own number, {done['on_maps']} on maps"
              + (" (dry run: nothing written)" if "--dry-run" in rest else ""))
        return 1 if done["unread"] else 0
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("frm_dir", type=Path)
    ap.add_argument("base")
    ap.add_argument("name")
    ap.add_argument("--sex", choices=("m", "f"), default="m")
    ap.add_argument("--desc", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--kind", default=None, help="man, woman, power, mutant, or a creature's (monster_kinds.py)")
    ap.add_argument("--like", default=None, help="a creature: the Fallout 2 sprite it is like (monster_kinds.py)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    try:
        out = install(a.frm_dir, a.base, a.name, a.sex, a.desc, a.source, a.dry_run, a.kind, a.like)
    except Refused as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    print(json.dumps({"ok": True, **out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
