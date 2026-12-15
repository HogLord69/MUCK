#!/usr/bin/env python3
"""
new_head.py - a talking head made by Make Talking Head (art/head3d_src/scripts/talking_head.py test) put into the mod,
with its voiced lines.

    python tools/new_head.py FRM_DIR TEST_NAME NAME [--voice DIR] [--lines STEM ...] [--source MODEL] [--dry-run]

  mod/data/art/heads/<NAME>*.frm          its 16 FRMs (the test's, named as the head is named)
  mod/ids/art_heads.txt                   its heads.lst line, "<NAME>,3,3,3": three fidgets a mood
  mod/data/sound/speech/<NAME>/<STEM>.acm and .lip      each voiced line, where the engine looks for it
                                          (lips.cc: SOUND\\SPEECH\\<the head's name>\\); a .msg line names it in its
                                          middle field: {110}{rwnet110}{What it says.}
  mod/assets.csv                          a row for the model it was made from

The printed index is the head's number: what a script passes to start_gdialog(), a .dlg's `head` line.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import port  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HEADS = ROOT / "mod" / "data" / "art" / "heads"
SPEECH = ROOT / "mod" / "data" / "sound" / "speech"
REG = port.IDS / "art_heads.txt"
ASSETS = ROOT / "mod" / "assets.csv"
START = port.FOC_START["art_heads"]
# a head's files (head_anims.py, as Fallout 2's own): blinks and glances, mood changes, and the mouths
FILES = ["nf1", "nf2", "nf3", "gf1", "gf2", "gf3", "bf1", "bf2", "bf3", "ng", "gn", "nb", "bn", "np", "gp", "bp"]


class Refused(Exception):
    pass


def base_heads() -> set[str]:
    """the heads the game has before the mod (heads.lst of Fallout 2 and what the mod loads under it)"""
    try:
        from foclib import GameIndex
        text = GameIndex(pristine=True).vfs.read("art\\heads\\heads.lst").decode("cp1252", "replace")
    except Exception:                                 # no game to read: only the mod's own are checked
        return set()
    return {ln.split(",")[0].strip().lower() for ln in text.splitlines() if ln.strip()}


def name_problem(name: str) -> str | None:
    if not re.fullmatch(r"[a-z][a-z0-9]{4}", name):
        return "A head's name is five letters or numbers, starting with a letter, as the game's are (myron: mrcus)."
    if any(e and e.split(",")[0].strip().lower() == name for e in port.registry_entries(REG)):
        return f"The mod already has a head called {name}."
    if name in base_heads():
        return f"Fallout 2 already has a head called {name}."
    if list(HEADS.glob(f"{name}*")):
        return f"There are already head files called {name}..."
    return None


def suggest(words: str) -> str:
    """a free name from the head's own name: the first letters of it, then a number"""
    stem = (re.sub(r"[^a-z0-9]", "", words.lower()) or "head")
    stem = (stem if stem[0].isalpha() else "h" + stem)[:5].ljust(5, "x")
    if not name_problem(stem):
        return stem
    for n in range(1, 100):
        cand = stem[:5 - len(str(n))] + str(n)
        if not name_problem(cand):
            return cand
    return stem


def install(frm_dir: Path, test_name: str, name: str, voice: Path | None, lines: list[str], source: str,
            dry_run: bool) -> dict:
    problem = name_problem(name)
    if problem:
        raise Refused(problem)
    frms = {f: frm_dir / f"{test_name}{f}.frm" for f in FILES}
    missing = [p.name for p in frms.values() if not p.is_file()]
    if missing:
        raise Refused(f"The test head is not whole ({', '.join(missing[:4])} missing): press Test again.")
    sounds = []
    for stem in lines:
        pair = [voice / f"{stem}.acm", voice / f"{stem}.lip"] if voice else []
        if not pair or not all(p.is_file() for p in pair):
            raise Refused(f"The line {stem} has no sound made yet: make its lip-sync first.")
        sounds += pair
    index = START - 1 + len(port.registry_slots(REG)[1])
    out = {"name": name, "index": index, "files": [f"{name}{f}.frm" for f in FILES],
           "speech": f"sound/speech/{name}/" if lines else None, "lines": lines}
    if dry_run:
        return out
    HEADS.mkdir(parents=True, exist_ok=True)
    for f, src in frms.items():
        shutil.copyfile(src, HEADS / f"{name}{f}.frm")
    got = port.allocate(REG, f"{name},3,3,3", START - 1)
    assert got == index, (got, index)
    if sounds:
        dest = SPEECH / name
        dest.mkdir(parents=True, exist_ok=True)
        for p in sounds:
            shutil.copyfile(p, dest / p.name.lower())
    with open(ASSETS, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([datetime.date.today().isoformat(), "model", "art", source, "",
                                f"mod/data/art/heads/{name}*.frm", index,
                                f"{name}: a 3D model made into a talking head (art/head3d_src, Make Talking Head)"
                                + (f", {len(lines)} voiced lines" if lines else "")
                                + "; credit the model's author before release"])
    return out


def replace(frm_dir: Path, test_name: str, name: str, keep: Path) -> dict:
    """a head the mod has already, rendered again (another size): its 16 files copied to KEEP, then written over. Its
    number, its lines and its ledger row stay."""
    if not any(e and e.split(",")[0].strip().lower() == name for e in port.registry_entries(REG)):
        raise Refused(f"The mod has no head called {name}.")
    frms = {f: frm_dir / f"{test_name}{f}.frm" for f in FILES}
    missing = [p.name for p in frms.values() if not p.is_file()]
    if missing:
        raise Refused(f"The new render is not whole ({', '.join(missing[:4])} missing).")
    # the files as they are named here, whatever their letters' case
    there = {p.name.lower(): p for p in HEADS.glob(f"{name}*")} | {p.name.lower(): p for p in HEADS.glob(f"{name.upper()}*")}
    keep.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        old = there.get(f"{name}{f}.frm")
        if old:
            shutil.copyfile(old, keep / old.name)
    for f, src in frms.items():
        shutil.copyfile(src, there.get(f"{name}{f}.frm", HEADS / f"{name}{f}.frm"))
    return {"name": name, "files": [f"{name}{f}.frm" for f in FILES], "kept": str(keep)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("frm_dir", type=Path)
    ap.add_argument("test_name")
    ap.add_argument("name")
    ap.add_argument("--voice", type=Path, default=None, help="the folder of the lines' .acm and .lip")
    ap.add_argument("--lines", nargs="*", default=[])
    ap.add_argument("--source", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    try:
        out = install(a.frm_dir, a.test_name.lower(), a.name.lower(), a.voice, [s.lower() for s in a.lines],
                      a.source, a.dry_run)
    except Refused as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    print(json.dumps({"ok": True, **out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
