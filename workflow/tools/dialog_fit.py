#!/usr/bin/env python3
"""
dialog_fit.py - check that every dialogue menu fits the dialogue box.

    python tools/dialog_fit.py              # every script in scripts_src/foc
    python tools/dialog_fit.py clmutant     # just these
    python tools/dialog_fit.py -v clmutant  # print each menu's layout

The option box is 107 pixels tall (game_dialog.cc _gdProcessUpdate: top 5,
bottom 112). Each option takes its wrapped lines times the font's line height
(10), plus 2 pixels. An option whose estimated foot does not clear 112 gets no
button, so the player can't pick it; sfall's "9 dialog options" fix
(BugFixes.cpp gdProcessUpdate_hack) leaves the 2 pixels out of that test, which
is what lets nine one-line options fit. So a menu holds nine lines, and a long
option that wraps to two lines costs a short option further down. The text is measured with
the dialogue font itself (font1.aaf, font 101), with sfall's "N. " numbering
(NumbersInDialogue=1), wrapped exactly as gameDialogDrawText wraps it.

Options are read from each node procedure, and from the non-node procedures it
calls (topic lists). Branches are resolved the pessimistic way: of an if/else,
the taller side; an if alone, counted as holding. Low-Intelligence options are
a menu of their own, since a player sees one set or the other. A menu reported
here may be one no player can reach; check the conditions before rewording.
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from foclib import GameIndex  # noqa: E402
from foclib.formats import parse_msg  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "scripts_src" / "foc"
MSG = ROOT / "mod" / "data" / "text" / "english" / "dialog"

OPT_TOP, OPT_BOTTOM = 5, 112        # _optionRect in _gdProcessUpdate
OPT_WIDTH = 388 - 5                 # the estimate and the wrap both use right - left


class Font:
    """An .aaf font's metrics (font_manager.cc interfaceFontLoad)."""

    def __init__(self, data: bytes):
        assert data[:4] == b"AAFF"
        self.max_height, self.letter, self.word, self.line_spacing = struct.unpack_from(">hhhh", data, 4)
        self.widths = [struct.unpack_from(">h", data, 12 + i * 8)[0] for i in range(256)]

    @property
    def line_height(self) -> int:
        return self.max_height + self.line_spacing

    def width(self, s: str) -> int:
        total = 0
        for ch in s.encode("cp1252", "replace"):
            total += (self.word if ch == 32 else self.widths[ch]) + self.letter
        return total

    def estimate_lines(self, s: str) -> int:
        """_text_num_lines: the width cut into whole box widths."""
        w, n = self.width(s), 0
        while w > 0:
            w -= OPT_WIDTH
            n += 1
        return n

    def wrap(self, s: str) -> list[str]:
        """gameDialogDrawText's word wrap: the longest run of words narrower
        than the box, the first word always taken."""
        lines, words = [], s.split(" ")
        while words:
            if self.width(" ".join(words)) <= OPT_WIDTH:
                lines.append(" ".join(words))
                break
            n = 1
            while n < len(words) and self.width(" ".join(words[:n + 1])) < OPT_WIDTH:
                n += 1
            lines.append(" ".join(words[:n]))
            words = words[n:]
        return lines


def layout(font: Font, texts: list[str]) -> list[tuple[str, int, bool]]:
    """(text, lines, shown) for a menu, as _gdProcessUpdate lays it out."""
    lh = font.line_height
    top, out = OPT_TOP, []
    for i, t in enumerate(texts):
        text = f"{i + 1}. {t}"
        if font.estimate_lines(text) * lh + top < OPT_BOTTOM:     # sfall: no + 2
            n = 0
            for _ in font.wrap(text):
                if OPT_BOTTOM - lh < top:     # drawing stops at the box's foot
                    break
                top += lh
                n += 1
            top += 2
            out.append((t, n, True))
        else:
            out.append((t, font.estimate_lines(text), False))
    return out


# ------------------------------------------------------------------ SSL reading

TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\w+|:=|[^\s\w]')
OPTION = re.compile(r"^(GOption|NOption|BOption|GLowOption|NLowOption|BLowOption|giQ_Option|giq_option)$")


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def procedures(text: str) -> dict[str, list[str]]:
    """procedure name -> its body's tokens (begin..end, exclusive)."""
    toks = TOKEN.findall(strip_comments(text))
    procs: dict[str, list[str]] = {}
    i = 0
    while i < len(toks):
        if toks[i] == "procedure" and i + 1 < len(toks):
            name = toks[i + 1]
            j = i + 2
            if j < len(toks) and toks[j] == "(":
                while toks[j] != ")":
                    j += 1
                j += 1
            if j < len(toks) and toks[j] == "begin":
                depth, k = 1, j + 1
                while k < len(toks) and depth:
                    if toks[k] == "begin":
                        depth += 1
                    elif toks[k] == "end":
                        depth -= 1
                    k += 1
                procs[name] = toks[j + 1:k - 1]
                i = k
                continue
        i += 1
    return procs


def args_of(toks: list[str], i: int) -> tuple[list[str], int]:
    """Comma-split argument texts of the call whose '(' is at toks[i]."""
    depth, cur, out = 0, [], []
    while True:
        t = toks[i]
        if t == "(":
            depth += 1
            if depth > 1:
                cur.append(t)
        elif t == ")":
            depth -= 1
            if depth == 0:
                out.append(" ".join(cur))
                return out, i + 1
            cur.append(t)
        elif t == "," and depth == 1:
            out.append(" ".join(cur))
            cur = []
        else:
            cur.append(t)
        i += 1


class Menu:
    """Options in the order the script offers them: (msg, low_iq)."""

    def __init__(self, opts=None):
        self.opts: list[tuple[str, bool]] = opts or []

    def __add__(self, other: "Menu") -> "Menu":
        return Menu(self.opts + other.opts)


def is_node(name: str) -> bool:
    return name.lower().startswith("node") or name.startswith("N_")


class Paths:
    """The tallest menu offered on the way to a `return` (ret) and on the way
    past the end (on); None where no path goes."""

    def __init__(self, on: Menu | None = None, ret: Menu | None = None):
        self.on, self.ret = on, ret


class Reader:
    def __init__(self, procs: dict[str, list[str]], height):
        self.procs = procs
        self.height = height          # Menu -> pixels, to pick the taller branch
        self.memo: dict[str, Menu] = {}

    def proc(self, name: str, seen=()) -> Menu:
        """The tallest menu a procedure can offer, however it ends."""
        if name not in self.memo:
            p = self.block(self.procs[name], 0, len(self.procs[name]), seen + (name,))[0]
            self.memo[name] = self.taller(p.on, p.ret) or Menu()
        return self.memo[name]

    def taller(self, a: Menu | None, b: Menu | None) -> Menu | None:
        if a is None or b is None:
            return a if b is None else b
        return a if self.height(a) >= self.height(b) else b

    def block(self, toks, i, end, seen) -> tuple[Paths, int]:
        state = Paths(on=Menu())
        while i < end:
            p, j = self.statement(toks, i, end, seen)
            i = j if j > i else i + 1      # a stray else/end: step over it
            if p.ret is not None:
                state.ret = self.taller(state.ret, state.on + p.ret)
            if p.on is None:
                state.on = None
                return state, end
            state.on = state.on + p.on
        return state, i

    def statement(self, toks, i, end, seen) -> tuple[Paths, int]:
        t = toks[i]
        if t == ";":
            return Paths(on=Menu()), i + 1
        if t == "begin":
            depth, k = 1, i + 1
            while depth:
                if toks[k] == "begin":
                    depth += 1
                elif toks[k] == "end":
                    depth -= 1
                k += 1
            return self.block(toks, i + 1, k - 1, seen)[0], k
        if t in ("if", "while"):
            k = i + 1
            while toks[k] not in ("then", "do"):
                k += 1
            then, k = self.statement(toks, k + 1, end, seen)
            other = Paths(on=Menu())       # an if alone may not hold
            if t == "if" and k < end and toks[k] == "else":
                other, k = self.statement(toks, k + 1, end, seen)
            return Paths(on=self.taller(then.on, other.on), ret=self.taller(then.ret, other.ret)), k
        if OPTION.match(t) and i + 1 < end and toks[i + 1] == "(":
            args, k = args_of(toks, i + 1)
            if t.lower() == "giq_option":
                iq, msg = args[0], args[2]
            else:
                msg = args[0]
                iq = "LOW_IQ" if "Low" in t else (args[2] if len(args) > 2 else "4")
            low = iq.replace(" ", "").startswith("-") or "LOW_IQ" in iq
            return Paths(on=Menu([(msg.replace(" ", ""), low)])), self.skip(toks, k, end)
        if t == "return":
            return Paths(ret=Menu()), self.skip(toks, i, end)
        if t == "call" and toks[i + 1] in self.procs and not is_node(toks[i + 1]) and toks[i + 1] not in seen:
            return Paths(on=self.proc(toks[i + 1], seen)), self.skip(toks, i + 2, end)
        return Paths(on=Menu()), self.skip(toks, i, end)

    @staticmethod
    def skip(toks, i, end) -> int:
        """Past the end of a plain statement: its ';', or the else/end of an
        if-branch written without one."""
        depth = 0
        while i < end:
            t = toks[i]
            if t == "(":
                depth += 1
            elif t == ")":
                depth -= 1
            elif depth == 0 and t == ";":
                return i + 1
            elif depth == 0 and t in ("else", "end"):
                return i
            i += 1
        return i


def msg_text(msgs: dict[int, str], expr: str) -> str:
    m = re.fullmatch(r"\(?(\d+)\)?", expr)
    if m and int(m.group(1)) in msgs:
        return msgs[int(m.group(1))]
    return f"<{expr}>"


def check(font: Font, path: Path, verbose: bool) -> int:
    msg_path = MSG / f"{path.stem}.msg"
    msgs = parse_msg(msg_path.read_bytes()) if msg_path.is_file() else {}
    lh = font.line_height

    def texts(menu: Menu, low: bool) -> list[str]:
        return [msg_text(msgs, m) for m, lo in menu.opts if lo == low]

    def height(menu: Menu) -> int:
        return max(sum(font.estimate_lines(f"9. {t}") * lh + 2 for t in texts(menu, low)) for low in (False, True))

    procs = procedures(path.read_text(encoding="latin-1"))
    reader = Reader(procs, height)
    bad = 0
    for name in procs:
        if not is_node(name):
            continue
        menu = reader.proc(name)
        for low in (False, True):
            opts = texts(menu, low)
            if not opts:
                continue
            lay = layout(font, opts)
            hidden = [t for t, _, shown in lay if not shown]
            if hidden or verbose:
                tag = " (low INT)" if low else ""
                print(f"{path.stem} {name}{tag}: {len(opts)} options, "
                      f"{sum(n for _, n, s in lay if s)} lines shown"
                      + (f", {len(hidden)} cut off" if hidden else ""))
                for t, n, shown in lay:
                    print(f"   {'  ' if shown else 'X '}{n}  {t}")
            if hidden:
                bad += 1
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scripts", nargs="*")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    font = Font(GameIndex(pristine=False).vfs.read("font1.aaf"))
    paths = [SRC / f"{s}.ssl" for s in args.scripts] if args.scripts else sorted(SRC.glob("*.ssl"))
    bad = sum(check(font, p, args.verbose) for p in paths)
    if not args.verbose:
        print(f"{bad} menus can lose options off the bottom of the box" if bad else "every menu fits")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
