#!/usr/bin/env python3
"""
new_critter.py - put a critter built from a 3D model (art/critter_maker_src, the Hog rigging) into the mod.

    python tools/new_critter.py FRM_DIR BASE "Name" --sex m|f [--desc TEXT] [--source TEXT] [--dry-run]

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
from foclib import GameIndex  # noqa: E402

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


def install(frm_dir: Path, base: str, name: str, sex: str, desc: str, source: str, dry_run: bool,
            kind: str | None = None) -> dict:
    kind = kind or ("woman" if sex == "f" else "man")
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
    buf = bytearray(gi.vfs.read(gi.proto_path(HUMAN)))
    struct.pack_into(">i", buf, 0, (1 << 24) | index)
    struct.pack_into(">i", buf, 4, msg_id)
    struct.pack_into(">i", buf, 8, 0x01000000 | art_index)
    struct.pack_into(">i", buf, 28, -1)
    struct.pack_into(">i", buf, 40, TEAM)
    struct.pack_into(">i", buf, STATS_OFF + 4 * STAT_GENDER, 1 if sex == "f" else 0)
    result = {"base": base, "art_index": art_index, "proto": index, "pid": (1 << 24) | index, "name": name,
              "files": len(files)}
    if dry_run:
        return result
    ART_DIR.mkdir(parents=True, exist_ok=True)
    for p in files:
        (ART_DIR / p.name.lower()).write_bytes(p.read_bytes())
    art_head, art_slots = port.registry_slots(ART_REG)
    assert ART_START + len(art_slots) == art_index
    ART_REG.write_text("\n".join(art_head + art_slots + [f"{base},{ART_LINE[kind]}"]) + "\n",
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
                                f"{name}: a 3D model made into a critter on the Hog rigging (art/critter_maker_src); "
                                "credit the model's author before release"])
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("frm_dir", type=Path)
    ap.add_argument("base")
    ap.add_argument("name")
    ap.add_argument("--sex", choices=("m", "f"), default="m")
    ap.add_argument("--desc", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    try:
        out = install(a.frm_dir, a.base, a.name, a.sex, a.desc, a.source, a.dry_run)
    except Refused as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    print(json.dumps({"ok": True, **out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
