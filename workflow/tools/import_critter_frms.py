#!/usr/bin/env python3
"""
import_critter_frms.py - bring a downloaded critter FRM pack into the mod.

    python tools/import_critter_frms.py "racoon.zip" racoon --dry-run
    python tools/import_critter_frms.py "racoon.zip" racoon

Takes a .zip (read in place, nothing extracted) or a folder of FRMs named
<8 letters><2-letter animation code>.FRM, and writes them to
mod/data/art/critters/ as <base><code>.frm, lowercased, so every file of the
family shares one critters.lst name (<=6 chars: the engine keeps 12 chars of a
list line and the code + extension take the rest).

Vanilla animals always ship the single-frame dead poses 'ra' (fall back) and
'rb' (fall front) next to the animated 'ba' / 'bb'. Packs from other games often
leave them out, so when 'ra' / 'rb' are missing they are made from the last frame
of 'ba' / 'bb' - which is exactly what the single-frame files are in the packs
that do include them (same pixels, one frame per direction).

Refuses to overwrite a file already in the mod unless --force is given.
Then register the name: add "<base>,<own index>" to mod/ids/art_critters.txt.
"""
from __future__ import annotations

import argparse
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "mod" / "data" / "art" / "critters"
HEADER = 0x3E
# single-frame dead pose -> the animated death it is made from when missing
SF_FROM = {"ra": "ba", "rb": "bb"}


def read_pack(src: Path) -> dict[str, bytes]:
    """{lowercase file name: bytes} for every .frm in a zip or a folder."""
    out: dict[str, bytes] = {}
    if src.is_dir():
        for p in src.rglob("*"):
            if p.suffix.lower() == ".frm":
                out[p.name.lower()] = p.read_bytes()
    else:
        with zipfile.ZipFile(src) as z:
            for n in z.namelist():
                if n.lower().endswith(".frm"):
                    out[n.replace("\\", "/").rsplit("/", 1)[-1].lower()] = z.read(n)
    return out


def check(name: str, data: bytes) -> None:
    if len(data) < HEADER:
        sys.exit(f"{name}: shorter than an FRM header")
    version = struct.unpack_from(">I", data, 0)[0]
    if version != 4:
        sys.exit(f"{name}: FRM version {version}, expected 4")


def last_frames(data: bytes) -> list[tuple[int, int, bytes]]:
    """(w, h, pixels) of the final frame in each of the file's directions."""
    fpd = struct.unpack_from(">H", data, 0x08)[0] or 1
    offs = struct.unpack_from(">6I", data, 0x22)
    out = []
    for d in range(6):
        if d > 0 and offs[d] == 0:
            break
        pos = HEADER + offs[d]
        for i in range(fpd):
            w, h, _size, _ox, _oy = struct.unpack_from(">HHIhh", data, pos)
            if i == fpd - 1:
                out.append((w, h, data[pos + 12:pos + 12 + w * h]))
            pos += 12 + w * h
    return out


def single_frame(src: bytes) -> bytes:
    """A one-frame-per-direction FRM holding the last frame of each direction in src."""
    frames = last_frames(src)
    fps = struct.unpack_from(">H", src, 4)[0]
    body = bytearray()
    offs = []
    for w, h, px in frames:
        offs.append(len(body))
        body += struct.pack(">HHIhh", w, h, w * h, 0, 0) + px
    offs += [0] * (6 - len(offs))
    head = struct.pack(">IHHH", 4, fps, 0, 1)
    head += struct.pack(">6h", *([0] * 6)) + struct.pack(">6h", *([0] * 6))
    head += struct.pack(">6I", *offs) + struct.pack(">I", len(body))
    return head + bytes(body)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("pack", type=Path, help="zip or folder of FRMs")
    ap.add_argument("base", help="critters.lst name to write, <=6 lowercase chars")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite files already in the mod")
    args = ap.parse_args()

    base = args.base.lower()
    if not (1 <= len(base) <= 6) or not base.isalnum():
        sys.exit("base must be 1-6 letters/digits")

    pack = read_pack(args.pack)
    if not pack:
        sys.exit(f"no .frm files in {args.pack}")

    files: dict[str, bytes] = {}
    for name, data in sorted(pack.items()):
        check(name, data)
        files[f"{base}{Path(name).stem[-2:]}.frm"] = data
    for sf, src in SF_FROM.items():
        out, from_ = f"{base}{sf}.frm", f"{base}{src}.frm"
        if out not in files and from_ in files:
            files[out] = single_frame(files[from_])
            print(f"  made {out} from the last frame of {from_}")

    clash = [n for n in files if (DEST / n).exists()]
    if clash and not args.force:
        sys.exit(f"already in the mod, pass --force to overwrite: {', '.join(clash[:6])}")

    for n, data in sorted(files.items()):
        print(f"  {n:<16} {len(data):>8} bytes")
        if not args.dry_run:
            DEST.mkdir(parents=True, exist_ok=True)
            (DEST / n).write_bytes(data)
    print(f"{len(files)} files {'would go' if args.dry_run else 'written'} to {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
