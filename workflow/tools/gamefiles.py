#!/usr/bin/env python3
"""
gamefiles.py - read single files out of a Fallout 2 (or a total conversion's) install folder, with nothing of the
mod project's: loose files first, then the folder's .dat archives. For tools that are given away on their own
(tools/map_maker.py); inside the project use foclib.

    g = GameFolder(r"C:\\Games\\Fallout 2")
    g.read("color.pal")                       # bytes; KeyError if the install has no such file
    g.has("art\\\\intrface\\\\wrldmp00.frm")

Read-only: nothing here opens a file for writing.

A .dat is Fallout 2's DAT2: the last 8 bytes are <u32 tree size> <u32 file size>; the tree is <u32 count> then, an
entry, <u32 name length> <name> <u8 compressed> <u32 real size> <u32 packed size> <u32 offset>; compressed is zlib.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _norm(name: str) -> str:
    return name.replace("/", "\\").lower().lstrip("\\")


class Dat2:
    def __init__(self, path: Path):
        self.path = path
        self.entries: dict[str, tuple[int, int, int, int]] = {}
        size = path.stat().st_size
        with path.open("rb") as f:
            if size < 8:
                raise ValueError(f"{path.name}: too small to be a .dat")
            f.seek(size - 8)
            tree_size, total = struct.unpack("<II", f.read(8))
            if total != size or tree_size + 8 > size:
                raise ValueError(f"{path.name}: not a Fallout 2 .dat")
            f.seek(size - 8 - tree_size)
            blob = f.read(tree_size)
        (count,) = struct.unpack_from("<I", blob, 0)
        p = 4
        for _ in range(count):
            (n,) = struct.unpack_from("<I", blob, p)
            name = blob[p + 4:p + 4 + n].decode("cp1252", "replace")
            comp, real, packed, off = struct.unpack_from("<BIII", blob, p + 4 + n)
            p += 4 + n + 13
            self.entries[_norm(name)] = (comp, real, packed, off)

    def read(self, name: str) -> bytes:
        comp, real, packed, off = self.entries[_norm(name)]
        with self.path.open("rb") as f:
            f.seek(off)
            raw = f.read(packed)
        return zlib.decompress(raw) if comp else raw


class GameFolder:
    """An install folder: its loose files (in it and in its data folder), then its .dat archives, patches first."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.is_dir():
            raise FileNotFoundError(f"{self.path} is not a folder")
        self._dats: list[Dat2] | None = None

    def _archives(self) -> list[Dat2]:
        if self._dats is None:
            found = sorted(self.path.glob("*.dat"), key=lambda p: (not p.name.lower().startswith("patch"), p.name.lower()))
            self._dats = []
            for p in found:
                try:
                    self._dats.append(Dat2(p))
                except (ValueError, OSError, struct.error):
                    pass                      # another kind of .dat (Fallout 1's, a save): not ours to read
        return self._dats

    def _loose(self, name: str) -> Path | None:
        parts = _norm(name).split("\\")
        for root in (self.path / "data", self.path):
            here = root
            for part in parts:                # folder and file names in any letter case
                if not here.is_dir():
                    here = None
                    break
                match = next((c for c in here.iterdir() if c.name.lower() == part), None)
                if match is None:
                    here = None
                    break
                here = match
            if here is not None and here.is_file():
                return here
        return None

    def has(self, name: str) -> bool:
        return self._loose(name) is not None or any(_norm(name) in d.entries for d in self._archives())

    def read(self, name: str) -> bytes:
        loose = self._loose(name)
        if loose is not None:
            return loose.read_bytes()
        for d in self._archives():
            if _norm(name) in d.entries:
                return d.read(name)
        raise KeyError(f"{name} is not in {self.path}")


GREEN = 992                                   # the world map's green, 0 31 0 in five bits a colour (colorTable[992])


class Colours:
    """color.pal as the game draws with it: its 256 colours, and its table from any colour, five bits each of red, green
    and blue, to the one of them it uses for it. Whatever is see-through, a place's circle or the soft edge of a letter,
    the game mixes through that table, so its green is the palette's own and not the one a sum would give. What is done
    here is what fallout2.exe does (0x4C7B44, 0x48BF88, 0x442288), checked against a transcription of it."""

    def __init__(self, blob: bytes):
        import numpy as np
        c = np.frombuffer(blob, np.uint8, 768).reshape(256, 3).astype(int)
        self.five = np.where((c > 0x3F).any(1, keepdims=True), 0, c) >> 1
        self.table = np.frombuffer(blob, np.uint8, 0x8000, 768)
        self.grey = (self.five @ np.array([3, 6, 1]) // 10) >> 2              # how strongly a circle's pixel covers, 0..7
        self.grey[0] = 0

    def nearest(self, five):
        return self.table[(five[..., 0] << 10) | (five[..., 1] << 5) | five[..., 2]]

    def mixed(self, colour: int):
        """[level 0..7][the colour there]: `colour` laid over it, level sevenths of the way."""
        import numpy as np
        level = np.arange(1, 8)[:, None, None]
        over = (self.five[colour] * level + self.five[None] * (7 - level)) // 7
        return np.vstack([np.arange(256, dtype=np.uint8)[None], self.nearest(over)])

    def circle(self, idx, art, x: int, y: int) -> None:
        """A place's circle (WRLDSPR0 to 2) laid on a picture in the game's colours, its top left at (x, y)."""
        H, W = idx.shape
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + art.shape[1], W), min(y + art.shape[0], H)
        if x1 <= x0 or y1 <= y0:
            return
        there, a = idx[y0:y1, x0:x1], art[y0 - y:y1 - y, x0 - x:x1 - x]
        new = self.nearest(self.five[self.mixed(self.table[GREEN])[self.grey[a], there]])
        there[a != 0] = new[a != 0]


class Font:
    """One of the game's .aaf fonts. The world map's place names are in font1.aaf, the same file in Fallout 1 and 2."""

    def __init__(self, blob: bytes):
        if blob[:4] != b"AAFF":
            raise ValueError("not an AAF font")
        self.max_h, self.letter_sp, self.word_sp, self.line_sp = struct.unpack_from(">4H", blob, 4)
        self.glyphs = [struct.unpack_from(">HHI", blob, 12 + i * 8) for i in range(256)]
        self.data = blob[2060:]

    def _step(self, c: int) -> int:
        return (self.word_sp if c == 32 else self.glyphs[c][0]) + self.letter_sp

    def width(self, s: str) -> int:
        return sum(self._step(c) for c in s.encode("cp1252", "replace"))

    def draw(self, idx, s: str, x: int, y: int, mixed) -> None:
        """The text on a picture in the game's colours; `mixed` is Colours.mixed of its colour. A glyph's byte is how
        far it covers, 0..7, and glyphs sit on the bottom line."""
        H, W = idx.shape
        for c in s.encode("cp1252", "replace"):
            w, h, off = self.glyphs[c]
            for gy in range(h):
                ty = y + self.max_h - h + gy
                for gx, a in enumerate(self.data[off + gy * w: off + (gy + 1) * w]):
                    if a and 0 <= ty < H and 0 <= x + gx < W:
                        idx[ty, x + gx] = mixed[min(a, 7)][idx[ty, x + gx]]
            x += self._step(c)


def frm_first_frame(blob: bytes):
    """(width, height, palette indices) of a .FRM's first frame."""
    import numpy as np
    w, h = struct.unpack_from(">HH", blob, 0x3E)
    return w, h, np.frombuffer(blob[0x3E + 12: 0x3E + 12 + w * h], np.uint8).reshape(h, w)
