#!/usr/bin/env python3
"""
join_games.py - put the games of M.U.C.K.'s full download in place, out of MUCK-part-2-games.zip. Install-MUCK.bat runs it with
the Python that comes in part 1:

    python join_games.py MUCK-part-2-games.zip MUCK_FOLDER [--list FILE]

Most of the games are mods of Fallout 2 and carry its art again, so the download holds every picture once: games.bin is all the
different pieces one after another, and games.json says which of them make up each file of each game. Each file is written
under another name first, checked against its SHA-256 and only then given its own, so a run that was stopped leaves no broken
file and can be run again; what is there already and right is left as it is. --list writes the names of all the files.
make_bundle.py makes the zip and has the other half of this.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import zipfile
import zlib

BLOCK = 1 << 22


class Stopped(Exception):
    pass


def on_disk(root, rel):
    """REL (with /) under ROOT, and nowhere else; a path of any length on Windows"""
    parts = rel.split("/")
    if not rel or any(p in ("", ".", "..") or ":" in p or "\\" in p for p in parts):
        raise Stopped(f"The zip names a file outside its folder: {rel}")
    path = os.path.join(root, *parts)
    return "\\\\?\\" + path if os.name == "nt" and not path.startswith("\\\\") else path


def pieces(f, start, runs):
    """the bytes of a file, from its runs: [where, how many] as they are, [where, how many, unpacked size] zlib's"""
    for run in runs:
        f.seek(start + run[0])
        left = run[1]
        if len(run) == 3:
            data = zlib.decompress(f.read(left))
            if len(data) != run[2]:
                raise Stopped("A piece in the zip has the wrong size.")
            yield data
            continue
        while left:
            data = f.read(min(left, BLOCK))
            if not data:
                raise Stopped("The zip ends too soon.")
            left -= len(data)
            yield data


def is_there(path, size, digest):
    if not os.path.isfile(path) or os.path.getsize(path) != size:
        return False
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(BLOCK):
            h.update(block)
    return h.hexdigest() == digest


def join(zip_path, root, say=print):
    root = os.path.abspath(root)
    with zipfile.ZipFile(zip_path) as z:
        index = json.loads(z.read("games.json"))
        info = z.getinfo("games.bin")
        if index["format"] != 1 or info.compress_type != zipfile.ZIP_STORED:
            raise Stopped("This zip is newer than the script in it.")
    total = sum(entry[1] for entry in index["files"]) or 1
    done = shown = 0
    names, folders = [], set()
    with open(zip_path, "rb") as f:
        f.seek(info.header_offset + 26)
        start = info.header_offset + 30 + sum(struct.unpack("<HH", f.read(4)))
        for rel, size, digest, runs in index["files"]:
            path = on_disk(root, rel)
            if not is_there(path, size, digest):
                folder = os.path.dirname(path)
                if folder not in folders:
                    os.makedirs(folder, exist_ok=True)
                    folders.add(folder)
                h = hashlib.sha256()
                with open(path + ".part", "wb") as out:
                    for data in pieces(f, start, runs):
                        h.update(data)
                        out.write(data)
                if h.hexdigest() != digest:
                    os.remove(path + ".part")
                    raise Stopped(f"{rel} did not come out right. Run this again.")
                os.replace(path + ".part", path)
            names.append(rel)
            done += size
            if done * 10 // total > shown:
                shown = done * 10 // total
                say(f"  {shown * 10} %", flush=True)
    return names


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("zip")
    ap.add_argument("root")
    ap.add_argument("--list", help="write the names of all the files here")
    a = ap.parse_args()
    try:
        names = join(a.zip, a.root)
        if a.list:
            with open(a.list, "w", encoding="utf-8", newline="\n") as f:
                f.writelines(n.replace("/", "\\") + "\n" for n in names)
    except (Stopped, OSError, zlib.error, zipfile.BadZipFile) as e:
        print(f"The games could not be put in place: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
