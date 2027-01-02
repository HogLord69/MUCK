#!/usr/bin/env python3
"""
copy_map.py - a Fallout 1 map copied into the mod as a Fallout 2 map, so every piece the mod has can go on it.

    python tools/copy_map.py SHADYE                      # Fallout 1's shadye.map -> mod/data/maps/SHADYE.MAP
    python tools/copy_map.py SHADYE --name MYTOWN        # under another name
    python tools/copy_map.py SHADYE --file F:/mine.map   # a Fallout 1 map file, one you have changed for instance
    python tools/copy_map.py --ask                       # asks which map

M.U.C.K.'s File > Copy to My Project runs it on the map that is open (gecko_assets.py map-copy).

WHY A PLAIN CONVERSION WON'T DO
-------------------------------
Fallout 2's lists begin with Fallout 1's, so a floor tile, wall, piece of scenery or item has the same number in both.
But Fallout 2 drew some of them anew and kept the number: its adobe walls are cut otherwise than Fallout 1's, and Shady
Sands drawn with them falls to pieces. So every picture is compared, and where Fallout 2's is another one, Fallout 1's own
comes into the mod as a new piece (port.py) or a new tile (tile_slots.py).

WHAT BECOMES OF EACH THING
--------------------------
  floors, roofs     the same tile, or Fallout 1's own in a spare line of tiles.lst; once those run out, the nearest-looking
  walls, scenery    the same piece where it is the same kind of thing with the same picture, or Fallout 1's own
  items             Fallout 2's item of that number: it is the same item in both games
  people, animals   Fallout 2's own where its name and sprite are the same, or Fallout 1's, brought in with its sprite
  ladders           lead where they led, on the same map
  exits, stairs to  the world map (exits), nowhere (stairs): the maps they led to have other numbers here
  another map
  scripts           left behind: their numbers mean other scripts here
"""
from __future__ import annotations

import argparse
import contextlib
import io
import struct
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import port  # noqa: E402
import port_stamp  # noqa: E402
from foclib.formats import MapFile, is_exit_grid, parse_msg, pid_type  # noqa: E402

SOURCE = "fo1"
OLD, NEW = 19, 20                   # the map version of each game
NO_SCRIPT = -1
WORLD_MAP = -2                      # where an exit leads when its map isn't here
ITEM, CRITTER, SCENERY, WALL, _TILE, MISC = range(6)
DOOR, STAIRS, ELEVATOR, LADDER_UP, LADDER_DOWN = range(5)
# how many bytes of its own an object has after the ones they all have (proto.cc objectDataRead), by (type, kind)
TAIL = {(ITEM, 3): 8, (ITEM, 4): 4, (ITEM, 5): 4, (ITEM, 6): 4, (SCENERY, DOOR): 4, (SCENERY, STAIRS): 8,
        (SCENERY, ELEVATOR): 8, (SCENERY, LADDER_UP): 4, (SCENERY, LADDER_DOWN): 4}
SCRIPT_EXTRA = {1: 8, 2: 4}         # a spatial and a timed script's record is longer than the 64 bytes of the others
NAME_MAX = 8                        # the map's name without .MAP, as the game's own are


class Refused(Exception):
    """Something the user can put right, in words for them."""


def plain(name: str | None) -> str:
    return "".join(c for c in (name or "").lower() if c.isalnum())


class Pieces:
    """Fallout 1's numbers as the mod's"""

    def __init__(self, label: str):
        self.label = label
        self.src = port.open_source(SOURCE)
        self.foc = port_stamp.Foc()
        self.conv = port_stamp.Converter(self.foc, SOURCE, self.src, False, label)
        self.pids: dict[int, int] = {}
        self.brought: list[int] = []
        self.notes: list[str] = []
        self._matcher = None
        self._names: dict[tuple[str, str], dict[int, str]] = {}
        self._people: dict[tuple[str, str], int] | None = None

    # -- who is who
    def names(self, gi, fname: str) -> dict[int, str]:
        key = (str(gi.base), fname)
        if key not in self._names:
            try:
                self._names[key] = parse_msg(gi.vfs.read(f"text\\english\\game\\{fname}"))
            except FileNotFoundError:
                self._names[key] = {}
        return self._names[key]

    @staticmethod
    def sprite(entry: str) -> str:
        return entry.split(",", 1)[0].strip().lower()

    def person_key(self, gi, sprites: list[str], proto) -> tuple[str, str]:
        i = proto.fid & 0xFFF
        return (self.sprite(sprites[i]) if i < len(sprites) else "",
                plain(self.names(gi, "pro_crit.msg").get(proto.message_id)))

    def person(self, pid: int) -> int | None:
        """Fallout 2's own critter of the same name and sprite, if it has one"""
        gi = self.foc.gi
        if self._people is None:
            self._people = {}
            sprites = port_stamp.parse_lst(gi.vfs.read("art\\critters\\critters.lst"))
            for i in range(1, len(gi.proto_lst(CRITTER)) + 1):
                p = gi.proto(CRITTER << 24 | i)
                if p is not None:
                    self._people.setdefault(self.person_key(gi, sprites, p), CRITTER << 24 | i)
        proto = self.src.proto(pid)
        return self._people.get(self.person_key(self.src, self.conv.src_art_list("critters"), proto)) if proto else None

    # -- pieces
    def same(self, pid: int) -> int | None:
        """The mod's piece that is this one: the same kind of thing with the same picture"""
        t = pid_type(pid)
        proto = self.src.proto(pid)
        if proto is None:
            raise Refused(f"{self.label} has a piece (0x{pid:08X}) that Fallout 1 doesn't: it can't be copied.")
        if t == MISC:
            return pid
        if t == CRITTER:
            return self.person(pid)
        here = self.foc.proto(pid)
        if t == ITEM:
            return pid if here is not None and here.subtype == proto.subtype else None
        d = port_stamp.TYPE_NAME[t]
        picture = self.conv.src_art_bytes(d, proto.fid & 0xFFFFFF)[1]
        if picture is None:
            return pid if here is not None and here.subtype == proto.subtype else None
        if (here is not None and here.subtype == proto.subtype
                and self.foc.art_bytes(d, here.fid & 0xFFFFFF) == picture):
            return pid
        index = self.foc.art_hash_index(d).get(port_stamp.sha(picture))
        for c in self.foc.protos_by_art(t).get(index, []) if index is not None else []:
            p = self.foc.proto(c)
            if p is not None and p.subtype == proto.subtype and p.flags == proto.flags:
                return c
        return None

    def bring(self, pids: set[int]) -> None:
        """Every one of `pids` as a number of the mod's; those the mod has nothing like are brought in, all at once"""
        want = []
        for pid in sorted(pids):
            done = self.conv.ledger("proto", f"0x{pid:08X}")
            out = int(done, 16) if done else self.same(pid)
            if out is None:
                want.append(pid)
            else:
                self.pids[pid] = out
        if not want:
            return
        said = self.conv._quiet(port.cmd_proto, argparse.Namespace(
            source=SOURCE, pids=[f"0x{p:08X}" for p in want], notes=f"map {self.label} copied into the mod"))
        for pid in want:
            dest = self.conv.ledger("proto", f"0x{pid:08X}")
            if not dest:
                raise Refused(f"A piece of {self.label} (0x{pid:08X}) couldn't be brought in: {said.strip()[-200:]}")
            self.pids[pid] = int(dest, 16)
            self.brought.append(pid)
            self.settle(pid, self.pids[pid])
        self.foc.reset()

    def settle(self, pid: int, new: int) -> None:
        """What a proto brought in still says in Fallout 1's numbers: its script, and a person's head, AI and sprite"""
        import gecko_assets as ga
        path = port.MOD / "data" / "proto" / port_stamp.TYPE_NAME[pid_type(pid)] / f"{new & 0xFFFFFF:08d}.pro"
        data = bytearray(path.read_bytes())
        if pid_type(pid) == CRITTER:
            ga.critter_across(data, "Fallout 1", self.src.vfs, self.foc.gi)
            # a sprite Fallout 1's copy was sold without (the children of GOG's): Fallout 2's own of that name
            fid = struct.unpack_from(">I", data, 8)[0]
            theirs = self.conv.src_art_list("critters")
            i = self.src.proto(pid).fid & 0xFFF
            if i < len(theirs) and self.conv.src_art_bytes("critters", i)[1] is None:
                ours = [self.sprite(e) for e in port_stamp.parse_lst(self.foc.gi.vfs.read("art\\critters\\critters.lst"))]
                if self.sprite(theirs[i]) in ours:
                    struct.pack_into(">I", data, 8, (fid & ~0xFFF) | ours.index(self.sprite(theirs[i])))
        elif pid_type(pid) in (ITEM, SCENERY, WALL):
            struct.pack_into(">i", data, ga.PROTO_SID_OFFSET, NO_SCRIPT)
        path.write_bytes(bytes(data))

    def picture(self, pid: int, fid: int) -> int:
        """The picture an object is drawn with"""
        new, was = self.foc.proto(self.pids[pid]), self.src.proto(pid)
        if new is None:
            raise Refused(f"The mod's piece for 0x{pid:08X} can't be read.")
        if pid_type(pid) == CRITTER and fid >> 24 & 0xF == CRITTER and fid & 0xFFF == was.fid & 0xFFF:
            return (fid & ~0xFFF) | (new.fid & 0xFFF)               # its animation and side as they were
        if fid == was.fid or pid_type(pid) == ITEM:
            return new.fid
        out = self.conv.map_frm(pid, fid, self.pids[pid])
        return new.fid if out is None else out

    def tile(self, square: int) -> int:
        """A floor or a roof square's 16 bits"""
        def matcher():
            if self._matcher is None:
                self._matcher = port_stamp.TileMatcher(self.foc)
            return self._matcher
        return square & 0xF000 | self.conv.map_tile(square & 0xFFF, matcher)


def hit_points(pro: bytes) -> int:
    return struct.unpack_from(">i", pro, 76)[0] + struct.unpack_from(">i", pro, 216)[0]


def convert(data: bytes, pieces: Pieces, name: str, count: Counter) -> bytes:
    """A Fallout 1 map's bytes as a Fallout 2 map's"""
    def word(p: int) -> int:
        return struct.unpack_from(">i", data, p)[0]

    if len(data) < 0xEC or word(0) != OLD:
        raise Refused("This isn't a Fallout 1 map.")
    known = pieces.src.load_map(data)
    todo, used = list(known.objects), set()
    while todo:
        o = todo.pop()
        todo += o.inventory
        if o.pid not in (0, -1):
            used.add(o.pid)
    pieces.bring(used)

    flags, own = word(0x28), word(0x34)
    out = bytearray(data[:0xEC])
    for at, value in ((0, NEW), (0x20, 0), (0x24, NO_SCRIPT), (0x30, 0)):   # version; no variables and no script
        struct.pack_into(">i", out, at, value)
    out[4:20] = f"{name}.MAP".encode("ascii").ljust(16, b"\0")
    p = 0xEC + 4 * (word(0x20) + word(0x30))

    squares = 20000 * sum(not flags & bit for bit in (2, 4, 8))
    was = struct.unpack_from(f">{squares}H", data, p)
    # the most used first: there are few spare lines for tiles, and what comes after them gets a look-alike
    now = {v: pieces.tile(v) for v, _ in Counter(was).most_common()}
    out += struct.pack(f">{squares}H", *(now[v] for v in was))
    p += 2 * squares

    for _ in range(5):
        scripts = word(p)
        p += 4
        count["scripts"] += max(scripts, 0)
        for j in range((scripts + 15) // 16 * 16 if scripts > 0 else 0):
            p += 64 + SCRIPT_EXTRA.get(word(p) >> 24 & 0xFF, 0) + (8 if j % 16 == 15 else 0)
        out += struct.pack(">i", 0)

    def one(p: int) -> tuple[bytes, int]:
        w = list(struct.unpack_from(">21i", data, p))
        p += 84
        pid, kind = w[11], None
        t = pid_type(pid) if pid not in (0, -1) else None
        w[16] = w[17] = NO_SCRIPT
        if t is not None:
            w[11] = pieces.pids[pid]
            w[8] = pieces.picture(pid, w[8])
        if t == CRITTER:
            c = list(struct.unpack_from(">11i", data, p))
            p += 44
            pro = pieces.foc.proto_bytes(w[11])
            c[5] = struct.unpack_from(">i", pro, 36)[0]             # its AI is a number of this game's ai.txt
            c[7] = -1                                               # nobody has hit it yet
            c[8] = min(c[8], hit_points(pro)) if c[8] > 0 else c[8]
            tail = struct.pack(">11i", *c)
            count["people"] += 1
        else:
            tail = data[p:p + 4]
            p += 4
            if t in (ITEM, SCENERY):
                kind = pieces.src.proto(pid).subtype
            n = 16 if t == MISC and is_exit_grid(pid) else TAIL.get((t, kind), 0)
            own_part = data[p:p + n]
            p += n
            if t == SCENERY and kind in (LADDER_UP, LADDER_DOWN):
                own_part = struct.pack(">i", 0) + own_part          # Fallout 1 keeps no map for it: 0 is this one
            elif t == SCENERY and kind == STAIRS:
                to, there = struct.unpack(">2i", own_part)
                if there > 0 and there != own:
                    to = w[1] & 0xFFFF | w[10] << 29                # to itself, until it is given somewhere to lead
                    to -= 1 << 32 if to >= 1 << 31 else 0
                    count["stairs"] += 1
                own_part = struct.pack(">2i", to, 0)
            elif n == 16:
                there, tile, level, side = struct.unpack(">4i", own_part)
                if there >= 0:
                    own_part = struct.pack(">4i", WORLD_MAP, tile, level, side)
                    count["exits"] += 1
            tail += own_part
        carried = b""
        for _ in range(w[18]):
            many = data[p:p + 4]
            child, p = one(p + 4)
            carried += many + child
        return struct.pack(">21i", *w) + tail + carried, p

    total = word(p)
    p += 4
    out += struct.pack(">i", total)
    for _ in range(3):
        n = word(p)
        p += 4
        out += struct.pack(">i", n)
        for _ in range(n):
            b, p = one(p)
            out += b
    if p != len(data):
        raise Refused(f"This map has {len(data) - p} bytes more than it should: it wasn't copied.")
    count["objects"] = total
    return bytes(out)


def name_problem(name: str) -> str | None:
    if not name or len(name) > NAME_MAX or not name.isascii() or not name.replace("_", "").isalnum():
        return f"A map's name is 1 to {NAME_MAX} letters and numbers."
    folder = port.MOD / "data" / "maps"
    if folder.is_dir() and any(q.name.lower() == f"{name.lower()}.map" for q in folder.iterdir()):
        return f"Your project has a map called {name.upper()} already. Give this one another name."
    return None


def check_game() -> None:
    """Refuse while the tools don't know where Fallout 1 is"""
    source = port.load_sources().get(SOURCE) or {}
    if source.get("path") and Path(source["path"]).is_dir():
        return
    if (port.ROOT / "config.full.json").is_file() and not (port.ROOT / "config.json").is_file():
        raise Refused("M.U.C.K. finds its games the first time it is opened: open it once, close it, and try again.")
    raise Refused("Fallout 1 isn't set up for the map tools: run python setup.py in the workflow folder and give it "
                  "your Fallout 1 folder.")


def copy(game_map: str, name: str = "", file: Path | None = None) -> dict:
    """Copy it; what was done, for M.U.C.K. and for main()"""
    name = (name or game_map).strip().upper()
    if problem := name_problem(name):
        raise Refused(problem)
    check_game()
    pieces = Pieces(f"{game_map.upper()}.MAP")
    inside = f"maps\\{game_map}.map"
    if file is not None:
        data = file.read_bytes()
    elif pieces.src.vfs.exists(inside):
        data = pieces.src.vfs.read(inside)
    else:
        raise Refused(f"Fallout 1 has no map called {game_map}.")

    count: Counter = Counter()
    new = convert(data, pieces, name, count)
    back = MapFile.parse(new, pieces.foc.proto)          # read again with the mod's own pieces
    if back.version != NEW or len(back.objects) != count["objects"]:
        raise Refused("The copy didn't read back as it was written, so it wasn't kept.")
    folder = port.MOD / "data" / "maps"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{name}.MAP"
    dest.write_bytes(new)
    edge = f"maps\\{game_map}.edg"
    if pieces.src.vfs.exists(edge):
        (folder / f"{name}.edg").write_bytes(pieces.src.vfs.read(edge))
    port.regen_ledger_md()
    conv = pieces.conv
    return {"map": str(dest), "name": name, "objects": count["objects"], "people": count["people"],
            "exits": count["exits"], "stairs": count["stairs"], "scripts": count["scripts"],
            "pieces": len(pieces.brought), "tiles": conv.ported_tiles, "tiles_swapped": len(conv.swaps)}


def maps() -> list[str]:
    """The names of Fallout 1's maps"""
    names = (n.replace("/", "\\").rsplit("\\", 1)[-1].lower() for n in port.open_source(SOURCE).vfs.names("maps"))
    return sorted({n[:-4] for n in names if n.endswith(".map")})


def muck_runs() -> bool:
    import subprocess
    try:
        said = subprocess.run(["tasklist", "/FI", "IMAGENAME eq MUCK.exe", "/NH"], capture_output=True, text=True).stdout
    except OSError:
        return False
    return "muck.exe" in said.lower()


def one(game_map: str, name: str = "", file: Path | None = None) -> Path:
    """Copy a map, with its new pieces where M.U.C.K. finds them, and say how it went"""
    import gecko_assets as ga
    with contextlib.redirect_stderr(io.StringIO()):         # the tools' own reports
        done = ga.cmd_map_copy(argparse.Namespace(map=game_map, name=name, file=file))
    print(f"Done: {done['name']}.MAP is in your project, with its {done['objects']} objects ({done['people']} of them people "
          f"and animals).")
    if done["pieces"] or done["tiles"]:
        print(f"  {done['pieces']} pieces and {done['tiles']} floor and roof tiles of Fallout 1's own came into your mod with it.")
    if done["tiles_swapped"]:
        print(f"  {done['tiles_swapped']} kinds of tile found no room in the tile list and became the nearest-looking ones.")
    left = [f"{done[k]} {what}" for k, what in (("exits", "exit hexes now lead to the world map"),
                                               ("stairs", "stairs or ladders lead nowhere yet"),
                                               ("scripts", "scripts stayed behind")) if done[k]]
    if left:
        print("  Still to set: " + ", ".join(left) + ".")
    return Path(done["map"])


def ask() -> int:
    import gecko_assets as ga
    try:
        check_game()
    except Refused as e:
        print(e)
        return 1
    if missing := ga.missing_working_copy():
        print(missing["error"])
        return 1
    print("Copies a Fallout 1 map into your project, so pieces from every game can go on it.\n"
          "Fallout 1 itself is only read, and a map you have already is never written over.\n")
    while muck_runs():
        input("M.U.C.K. is open. Save your map and close it, then press Enter here. ")
    known = maps()
    for i in range(0, len(known), 8):
        print("  " + "".join(f"{n:<10}" for n in known[i:i + 8]).rstrip())
    print("\nshadye and shadyw are Shady Sands, hubdwntn is the Hub, junkent is Junktown.")
    last = None
    while True:
        wanted = input("\nWhich map? (Enter alone to finish) ").strip().strip('"').lower().removesuffix(".map")
        if not wanted:
            break
        if wanted not in known:
            print(f"Fallout 1 has no map called {wanted}: type one of the names above.")
            continue
        name = wanted
        while problem := name_problem(name):
            print(problem)
            name = input("What should yours be called? (Enter alone to leave it) ").strip()
            if not name:
                break
        if not name:
            continue
        print("Copying it. This takes a few seconds...")
        try:
            last = one(wanted, name)
        except (Refused, ga.Refused) as e:
            print(f"It wasn't copied: {e}")
    if last is None:
        return 0
    print(f"\nYour copies are in {last.parent}")
    print("Open them from there with File > Open Map. Tools > Apply New Art puts their new pieces in the game.")
    program = port.ROOT.parent / "MUCK.exe"
    if program.is_file() and input(f"\nOpen {last.name} in M.U.C.K. now? (y and Enter for yes) ").strip().lower() in ("y", "yes"):
        ga.relaunch(str(program), str(last), lambda _said: None)
    return 0


def main() -> int:
    import gecko_assets as ga
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("map", nargs="?", help="a Fallout 1 map's name, without .map")
    ap.add_argument("--name", default="", help="the copy's name (the same when left out)")
    ap.add_argument("--file", type=Path, help="a Fallout 1 map file to copy in place of the game's own")
    ap.add_argument("--ask", action="store_true", help="ask which map")
    args = ap.parse_args()
    if args.ask:
        return ask()
    if not args.map:
        ap.error("name a map, or pass --ask")
    try:
        one(args.map.lower().removesuffix(".map"), args.name, args.file)
    except (Refused, ga.Refused) as e:
        sys.exit(str(e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
