#!/usr/bin/env python3
"""
ssl_dialogue.py - the conversation of anybody on a map, for M.U.C.K.'s dialogue window (right-click > Dialogue...).

    python tools/ssl_dialogue.py who CLAIREMONT            # everyone on a map and the script each of them gets
    python tools/ssl_dialogue.py show rwleadr              # a script's conversation, as text
    python tools/ssl_dialogue.py show clcamper --pid 0x0100034E
    python tools/ssl_dialogue.py check                     # every talking script read: how many replies and options

Two things kept the window from showing the mod's people. Their scripts are not in the map: gl_foc.ssl's attach gives
each person one as the player arrives, by proto, map and hex. And half of the scripts are written by hand
(scripts_src/foc/<name>.ssl), not made from a dialogue file.

Who gets which script (script_for): gl_foc.ssl is run through the C preprocessor, and its attach procedure is read
and followed for one object, with a new game's globals. What it would set_script is the answer, so this never goes
out of step with the game. A map's own script can do the same for its people (attach_all in webb.ssl, midland.ssl and
lamesa.ssl): the map's header says which script it has. People who wait hidden in a map and come later get theirs on
arrival (foc_arrive.h): those are read from the calls that bring them.

A script's conversation (model): the script is read procedure by procedure. A Reply is what they say; NOption,
GOption and BOption are what the player can say (the G and B ones move the head's mood), NLowOption the ones a
player of low Intelligence has. Options a procedure adds by calling another (topics) are taken in where they are
called. Where the script chooses between several lines, each is a reply of its own ("Node001 ~2") with the same
options, and the reply says on what it depends. Lines worked out from who is speaking (the refugees share a script)
are worked out for the person asked about. A part only the game knows (a count of places left) is shown in braces.
A reply put together from several lines is shown in full where its parts can be read, and each reply has its
recording: the one its line names in the .msg, or several joined by "+" (rwarn404+rwarn410), which the game plays one
after another (foc_reply_lines.cc). The head is the one a new game shows.

It is for reading: a hand-written script is never written from here.
"""
from __future__ import annotations

import argparse
import functools
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "scripts_src" / "foc"
MSG = ROOT / "mod" / "data" / "text" / "english" / "dialog"
CPP = ROOT / "tools" / "w64devkit" / "bin" / "cpp.exe"
OUT = ROOT / "build" / "sslview"

TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|0[xX][0-9A-Fa-f]+|\d+\.\d+|\d+|[A-Za-z_]\w*|:=|==|!=|<=|>=|\+=|-=|[-+*/%<>(),;\[\]@.]')
OPTIONS = {"NOption": (None, False), "GOption": ("good", False), "BOption": ("bad", False),
           "NLowOption": (None, True), "GLowOption": ("good", True), "BLowOption": ("bad", True)}
MOODS = {"MOOD_GOOD": "good", "MOOD_NEUTRAL": "neutral", "MOOD_BAD": "bad"}


class Unknown(Exception):
    """a value only the running game has"""


# ------------------------------------------------------------------ reading SSL
def strip(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    out, keep = [], True
    for line in text.split("\n"):                          # the preprocessor's own lines, with their continuations
        here = keep and not line.lstrip().startswith("#")
        out.append(line if here else "")
        keep = here or not line.rstrip().endswith("\\")
    return "\n".join(out)


def split_args(toks: list[str]) -> list[list[str]]:
    out, cur, depth = [], [], 0
    for t in toks:
        if t == "," and depth == 0:
            out.append(cur)
            cur = []
            continue
        depth += (t in "([") - (t in ")]") if t in ("(", ")", "[", "]") else 0
        cur.append(t)
    if cur or out:
        out.append(cur)
    return out


class Parser:
    """SSL's statements as tuples: ("if", cond, then, else), ("block", [..]), ("set", name, expr), ("call", name,
    args), ("return", expr). A macro used as a statement may come with no ';' after it."""

    def __init__(self, text: str):
        self.t = TOKEN.findall(text)
        self.i = 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else None

    def until(self, stop: set[str]) -> list[str]:
        out, depth = [], 0
        while self.i < len(self.t):
            t = self.t[self.i]
            if depth == 0 and t in stop:
                break
            depth += 1 if t in "([" else (-1 if t in ")]" else 0)
            out.append(t)
            self.i += 1
        return out

    def parens(self) -> list[str]:
        assert self.peek() == "("
        self.i += 1
        out, depth = [], 1
        while self.i < len(self.t):
            t = self.t[self.i]
            depth += (t == "(") - (t == ")")
            self.i += 1
            if depth == 0:
                return out
            out.append(t)
        return out

    def semi(self):
        if self.peek() == ";":
            self.i += 1

    def block(self) -> tuple:
        body = []
        while self.peek() is not None and self.peek() != "end":
            body.append(self.statement())
        self.i += 1
        return ("block", body)

    def statement(self) -> tuple:
        t = self.peek()
        if t is None:
            return ("block", [])
        self.i += 1
        if t == ";":
            return ("block", [])
        if t == "begin":
            return self.block()
        if t == "if":
            cond = self.until({"then"})
            self.i += 1
            then = self.statement()
            other = None
            if self.peek() == "else":
                self.i += 1
                other = self.statement()
            return ("if", cond, then, other)
        if t == "while":
            cond = self.until({"do"})
            self.i += 1
            return ("while", cond, self.statement())
        if t == "for":
            self.parens()
            return ("while", ["1"], self.statement())
        if t == "variable":
            toks = self.until({";"})
            self.semi()
            out = []
            for part in split_args(toks):
                if len(part) > 2 and part[1] in (":=", "="):
                    out.append(("set", part[0], part[2:]))
            return ("block", out)
        if t == "return":
            expr = self.until({";"})
            self.semi()
            return ("return", expr)
        if t == "call":
            name = self.peek()
            self.i += 1
            args = split_args(self.parens()) if self.peek() == "(" else []
            self.semi()
            return ("call", name, args)
        if self.peek() in (":=", "+=", "-="):
            op = self.peek()
            self.i += 1
            expr = self.until({";"})
            self.semi()
            return ("set", t, expr if op == ":=" else [t, op[0], "("] + expr + [")"])
        args = split_args(self.parens()) if self.peek() == "(" else []
        self.semi()
        return ("call", t, args)


def procedures(text: str) -> dict[str, tuple[list[str], tuple]]:
    """name: (its arguments, its body)"""
    out = {}
    for m in re.finditer(r"^procedure\s+(\w+)\s*(\(([^)]*)\))?\s*begin\b(.*?)^end\b", text, re.S | re.M):
        args = [a.replace("variable", "").strip() for a in (m.group(3) or "").split(",") if a.strip()]
        p = Parser(m.group(4) + " end")
        out[m.group(1)] = (args, p.block())
    return out


# ------------------------------------------------------------------ values
HEADERS = [SRC, SRC.parent / "headers", SRC.parent / "sfall"]


@functools.lru_cache(maxsize=1)
def defines() -> dict[str, str]:
    out = {}
    for d in reversed(HEADERS):
        for h in sorted(d.glob("*.h")):
            for m in re.finditer(r"^[ \t]*#define[ \t]+(\w+)[ \t]+([^\n]*)", h.read_text(encoding="cp1252", errors="replace"), re.M):
                out[m.group(1)] = re.sub(r"/\*.*?(\*/|$)|//.*", "", m.group(2)).strip()
    return out


class Script:
    def __init__(self, name: str, pid: int = -1, map_index: int = -1, tile: int = -1, elev: int = 0,
                 text: str | None = None):
        self.name, self.pid, self.map, self.tile, self.elev = name, pid, map_index, tile, elev
        raw = text if text is not None else (SRC / f"{name}.ssl").read_text(encoding="cp1252", errors="replace")
        self.own = dict(re.findall(r"^[ \t]*#define[ \t]+(\w+)[ \t]+([^\n]*)", raw, re.M))
        self.procs = procedures(strip(raw))
        for inc in re.findall(r'^[ \t]*#include[ \t]+"([\w./]+)"', raw, re.M):     # procedures the headers carry
            h = SRC / inc
            if h.is_file():
                for k, v in procedures(strip(h.read_text(encoding="cp1252", errors="replace"))).items():
                    self.procs.setdefault(k, v)
        self.set_script = None
        self.one_object = False         # following an attach procedure for one object: loops run once, and what only
                                        # the game knows counts as no

    def value(self, toks: list[str], env: dict | None = None, depth: int = 0) -> int:
        """an expression's number, for this person on this map in a new game; Unknown when only the game has it"""
        if depth > 12 or not toks:
            raise Unknown
        env = env or {}
        py, i = [], 0
        while i < len(toks):
            t = toks[i]
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            if re.fullmatch(r"0[xX][0-9A-Fa-f]+|\d+", t):
                py.append(str(int(t, 0) if t.lower().startswith("0x") else int(t)))
            elif t in ("and", "or", "not", "(", ")", "+", "-", "*", "%", "==", "!=", "<", ">", "<=", ">="):
                py.append(t)
            elif t == "/":
                py.append("//")
            elif t in ("bwand", "bwor", "bwxor", "bwnot"):
                py.append({"bwand": "&", "bwor": "|", "bwxor": "^", "bwnot": "~"}[t])
            elif t in ("true", "false"):
                py.append("1" if t == "true" else "0")
            elif re.fullmatch(r"[A-Za-z_]\w*", t):
                if t in env:
                    if not isinstance(env[t], int):
                        raise Unknown
                    py.append(f"({env[t]})")
                elif nxt == "(":
                    p = Parser("")
                    p.t, p.i = toks, i + 1
                    args = split_args(p.parens())
                    i = p.i
                    py.append(f"({self.function(t, args, env, depth)})")
                    continue
                elif t in self.procs:
                    py.append(f"({self.function(t, [], env, depth)})")
                elif t == "cur_map_index":
                    if self.map < 0:
                        raise Unknown
                    py.append(str(self.map))
                else:
                    body = self.own.get(t) or defines().get(t)
                    if not body:
                        raise Unknown
                    py.append(f"({self.value(TOKEN.findall(body), env, depth + 1)})")
            else:
                raise Unknown
            i += 1
        try:
            return int(eval(" ".join(py), {"__builtins__": {}}))         # numbers and operators only, built above
        except Exception:
            raise Unknown

    def function(self, name: str, args: list[list[str]], env: dict, depth: int) -> int:
        it = (["self_obj"], ["obj"], ["o"])
        if name == "obj_pid" and args and args[0] in it:
            if self.pid < 0:
                raise Unknown
            return self.pid
        if name == "tile_num" and args and args[0] in it:
            return self.tile
        if name == "elevation":
            return self.elev
        if name == "obj_type":
            return self.pid >> 24
        if name == "has_trait":
            return 1                    # shown on the map (foc_arrive.h obj_is_visible_flag)
        if name in ("global_var", "local_var", "get_script", "is_critter_dead", "get_sfall_global_int",
                    "critter_state"):
            return 0
        if self.one_object and name in ("list_as_array", "get_array", "len_array"):
            return 1
        if name in self.procs:
            return self.run(name, [self.value(a, env, depth + 1) for a in args], depth + 1)
        raise Unknown

    def run(self, name: str, args: list[int], depth: int = 0) -> int:
        names, body = self.procs[name]
        env = dict(zip(names, args))

        class Return(Exception):
            pass

        def go(st):
            kind = st[0]
            if kind == "block":
                for s in st[1]:
                    go(s)
            elif kind == "if":
                try:
                    yes = self.value(st[1], env, depth + 1)
                except Unknown:
                    if not self.one_object:
                        raise
                    yes = 0
                if yes:
                    go(st[2])
                elif st[3] is not None:
                    go(st[3])
            elif kind == "set":
                try:
                    env[st[1]] = self.value(st[2], env, depth + 1)
                except Unknown:
                    if not self.one_object:
                        raise
                    env.pop(st[1], None)
            elif kind == "return":
                env["\0"] = self.value(st[1], env, depth + 1) if st[1] else 0
                raise Return
            elif kind == "call" and st[1] == "set_script":
                if self.set_script is None:
                    self.set_script = self.value(st[2][1], env, depth + 1)
            elif kind == "while":
                if not self.one_object:
                    raise Unknown
                go(st[2])
        try:
            go(body)
        except Return:
            pass
        return env.get("\0", 0)


# ------------------------------------------------------------------ who gets which script
def map_index(map_name: str) -> int:
    ids = (SRC / "foc_ids.h").read_text(encoding="utf-8", errors="replace")
    stem = re.sub(r"\.map$", "", map_name.strip(), flags=re.I).upper()
    m = re.search(r"#define\s+MAP_FOC_" + re.escape(stem) + r"\s+\((\d+)\)", ids)
    return int(m.group(1)) if m else -1


@functools.lru_cache(maxsize=None)
def expanded(name: str) -> str:
    """a script with every macro worked out, by the C preprocessor"""
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{name}.i"
    newest = max(p.stat().st_mtime for p in list(SRC.glob("*.h")) + [SRC / f"{name}.ssl"])
    if not out.exists() or out.stat().st_mtime < newest:
        r = subprocess.run([str(CPP), "-P", "-undef", "-w", "-x", "c", str(SRC / f"{name}.ssl"), "-o", str(out)],
                           capture_output=True, text=True, cwd=SRC)
        if r.returncode != 0:
            raise RuntimeError(f"{name}.ssl could not be read: " + r.stderr.strip()[-400:])
    return out.read_text(encoding="cp1252", errors="replace")


@functools.lru_cache(maxsize=None)
def map_script(map_name: str) -> str | None:
    """the map's own script, from its header (the word at 0x24, a line of scripts.lst counted from 1)"""
    stem = re.sub(r"\.map$", "", map_name.strip(), flags=re.I).lower()
    for p in (ROOT / "mod" / "data" / "maps").glob("*"):
        if p.suffix.lower() == ".map" and p.stem.lower() == stem:
            with p.open("rb") as f:
                head = f.read(0x28)
            return script_names().get(int.from_bytes(head[0x24:0x28], "big", signed=True))
    return None


@functools.lru_cache(maxsize=1)
def arrivals() -> dict[int, str]:
    """a proto's script once it comes to Redwell, from the calls that bring people (foc_arrive.h)"""
    out = {}
    for f in ("gl_foc.ssl", "rwbattle.ssl"):
        text = strip((SRC / f).read_text(encoding="cp1252", errors="replace"))
        pairs = re.findall(r"arrive_at\((\w+),[^;]*?(SCRIPT_\w+)\)", text)
        pairs += re.findall(r"arrive_find\((\w+)[^;]*;(?:(?!arrive_find).){0,400}?arrive_show\(\w+, (SCRIPT_\w+)\)", text, re.S)
        for pid, script in pairs:
            try:
                out.setdefault(_reader().value([pid]), script[len("SCRIPT_"):].lower())
            except Unknown:
                pass
    return out


@functools.lru_cache(maxsize=1)
def _reader() -> Script:
    return Script("none", text="")


@functools.lru_cache(maxsize=1)
def script_names() -> dict[int, str]:
    ids = (SRC / "foc_ids.h").read_text(encoding="utf-8", errors="replace")
    return {int(n): s.lower() for s, n in re.findall(r"#define\s+SCRIPT_(\w+)\s+\((\d+)\)", ids)}


@functools.lru_cache(maxsize=None)
def _giver(name: str) -> Script:
    s = Script(name, text=expanded(name))
    s.one_object = True
    return s


def script_for(map_name: str, pid: int, tile: int = -1, elev: int = 0) -> str | None:
    """the script the game gives this person on this map, or None"""
    own = map_script(map_name)
    givers = [(own, "attach_all")] if own and (SRC / f"{own}.ssl").is_file() else []
    for name, proc in givers + [("gl_foc", "attach")]:
        s = _giver(name)
        if proc not in s.procs:
            continue
        s.pid, s.map, s.tile, s.elev, s.set_script = pid, map_index(map_name), tile, elev, None
        try:
            s.run(proc, [0] if proc == "attach" else [])
        except Unknown:
            pass                        # what it set before the part only the game knows
        if s.set_script is not None:
            return script_names().get(s.set_script)
    if map_name.upper().startswith("RWCORE"):
        return arrivals().get(pid)
    return None


# ------------------------------------------------------------------ a script's conversation
def messages(name: str) -> dict[int, str]:
    p = MSG / f"{name}.msg"
    if not p.is_file():
        return {}
    return {int(n): " ".join(x.split()) for n, x in
            re.findall(r"\{(\d+)\}\{[^}]*\}\{([^}]*)\}", p.read_text(encoding="cp1252", errors="replace"))}


@functools.lru_cache(maxsize=None)
def recordings(name: str) -> tuple[tuple[str, str], ...]:
    """(a line's words, the recording it names) of every voiced line, the longest first"""
    p = MSG / f"{name}.msg"
    if not p.is_file():
        return ()
    found = {}
    for stem, x in re.findall(r"\{\d+\}\{([^}]+)\}\{([^}]*)\}", p.read_text(encoding="cp1252", errors="replace")):
        found.setdefault(" ".join(x.split()), stem.strip().lower())
    return tuple(sorted(((x, s) for x, s in found.items() if x and s), key=lambda e: -len(e[0])))


def voice_of(name: str, say: str) -> str | None:
    """the recordings a reply plays, joined by "+" in the order they are said; what stands in braces has none. None for a
    reply with words no voiced line has."""
    out, left = [], " ".join(say.split())
    while left:
        for text, stem in recordings(name):
            if left.startswith(text):
                out.append(stem)
                left = left[len(text):].strip()
                break
        else:
            m = re.match(r"\{[^}]*\}\s*", left)
            if not m:
                return None
            left = left[m.end():]
    return "+".join(out) or None


def words(toks: list[str]) -> str:
    s = " ".join(toks)
    s = re.sub(r"\s*([(),])\s*", r"\1", s).replace(",", ", ")
    s = re.sub(r"\b(and|or|not|bwand|bwor)\(", r"\1 (", re.sub(r"\)(\w|[=!<>:*/+-])", r") \1", s))
    while s.startswith("(") and s.endswith(")") and _balanced(s[1:-1]):
        s = s[1:-1]
    return s


def _balanced(s: str) -> bool:
    d = 0
    for c in s:
        d += (c == "(") - (c == ")")
        if d < 0:
            return False
    return d == 0


class Conversation:
    def __init__(self, script: Script):
        self.s = script
        self.msgs = messages(script.name)
        self.nodes: dict[str, dict] = {}
        self.order: list[str] = []
        self.done: set[str] = set()

    def says(self, name: str, seen=None) -> tuple[bool, bool]:
        """whether a procedure says something, and whether it offers options (through what it calls)"""
        seen = seen or set()
        if name in seen or name not in self.s.procs:
            return False, False
        seen.add(name)
        r = o = False

        def go(st):
            nonlocal r, o
            if st[0] == "block":
                for x in st[1]:
                    go(x)
            elif st[0] == "if":
                go(st[2])
                if st[3]:
                    go(st[3])
            elif st[0] == "while":
                go(st[2])
            elif st[0] == "call":
                if st[1] == "Reply":
                    r = True
                elif st[1] in OPTIONS:
                    o = True
                elif st[1] in self.s.procs:
                    a, b = self.says(st[1], seen)
                    r, o = r or a, o or b
        go(self.s.procs[name][1])
        return r, o

    def text(self, toks: list[str], env: dict) -> list[str]:
        """the lines an expression can be: one, or several where a value has several"""
        if len(toks) == 1 and toks[0] in env and isinstance(env[toks[0]], list):
            out = []
            for v in env[toks[0]]:
                out.append(v if isinstance(v, str) else self.msgs.get(v, f"(line {v})"))
            return list(dict.fromkeys(out)) or ["{" + toks[0] + "}"]
        if len(toks) == 1 and toks[0] in self.s.procs and not self.s.procs[toks[0]][0]:
            built = self.built(toks[0])
            if built:
                return [built]
            many = self.returns(toks[0])
            if many:
                return [self.msgs.get(v, f"(line {v})") for v in many]
        nums = {k: v for k, v in env.items() if isinstance(v, list) and isinstance(v[-1], int)}
        many = next((k for k in toks if len(nums.get(k, [])) > 1), None)
        if many:                                            # 382 + what, where what is one of several: each line there is
            out = []
            for v in nums[many]:
                try:
                    n = self.s.value(toks, {**{k: x[-1] for k, x in nums.items()}, many: v})
                except Unknown:
                    break
                if n in self.msgs:
                    out.append(self.msgs[n])
            if out:
                return list(dict.fromkeys(out))
        try:
            n = self.s.value(toks, {k: v[-1] for k, v in nums.items()})
            return [self.msgs.get(n, f"(line {n})")]
        except Unknown:
            pass
        parts, cur, depth = [], [], 0
        for t in toks:
            if t == "+" and depth == 0:
                parts.append(cur)
                cur = []
                continue
            depth += (t == "(") - (t == ")")
            cur.append(t)
        parts.append(cur)
        if len(parts) == 1:
            return [self.part(parts[0], env)]
        # a part that is one of several lines, as a procedure with several answers gives it: a reply for each
        many = [self.chosen(p, env) for p in parts]
        if sum(len(m) > 1 for m in many) == 1:
            k = next(i for i, m in enumerate(many) if len(m) > 1)
            return [" ".join("".join(x if i == k else self.part(p, env) for i, p in enumerate(parts)).split())
                    for x in many[k][1:] + many[k][:1]]             # the first of them last: the reply itself, not a "~2"
        return [" ".join("".join(self.part(p, env) for p in parts).split())]

    def chosen(self, p: list[str], env: dict) -> list[str]:
        """the lines mstr(choice(x)) can be, when the choice is a procedure of the script's and can't be worked out; not in
        a procedure that was given its arguments, where each call would show them all again"""
        if len(p) > 5 and p[0] == "mstr" and p[1] == "(" and p[2] in self.s.procs and p[3] == "(" and "\0given" not in env:
            return [self.msgs.get(v, f"(line {v})") for v in self.returns(p[2])]
        return []

    def built(self, name: str) -> str:
        """the text a procedure puts together line by line and returns (recon_sites_text), everything in it; "" for any
        other procedure"""
        env: dict = {}
        out = []

        def go(st):
            if st[0] == "block":
                for x in st[1]:
                    go(x)
            elif st[0] == "if":
                go(st[2])
            elif st[0] == "set":
                toks = st[2]
                if any(t == "mstr" or t.startswith('"') or (t in env and isinstance(env[t][-1], str)) for t in toks):
                    env[st[1]] = [self.text(toks, {**env, "\0given": True})[-1]]
            elif st[0] == "return" and len(st[1]) == 1 and st[1][0] in env:
                out.append(env[st[1][0]][-1])
        go(self.s.procs[name][1])
        return " ".join(out[-1].split()) if out else ""

    def part(self, p: list[str], env: dict) -> str:
        if len(p) == 1 and p[0].startswith('"'):
            return p[0][1:-1]
        if len(p) > 2 and p[0] in ("mstr", "lowm") and p[1] == "(":
            args = split_args(p[2:-1])
            return self.text(args[-1], env)[-1]
        if len(p) == 1 and p[0] in env and isinstance(env[p[0]], list) and isinstance(env[p[0]][-1], str):
            return env[p[0]][-1]
        if len(p) == 1 and p[0] in self.s.procs and not self.s.procs[p[0]][0]:
            text = self.built(p[0])
            if text:
                return " " + text
        return "{" + words(p) + "}"

    def returns(self, name: str) -> list[int]:
        out = []

        def go(st):
            if st[0] == "block":
                for x in st[1]:
                    go(x)
            elif st[0] == "if":
                go(st[2])
                if st[3]:
                    go(st[3])
            elif st[0] == "return" and st[1]:
                if len(st[1]) == 1 and st[1][0] in self.s.procs and st[1][0] != name:
                    out.extend(self.returns(st[1][0]))
                    return
                try:
                    out.append(self.s.value(st[1]))
                except Unknown:
                    pass
        go(self.s.procs[name][1])
        return list(dict.fromkeys(out))

    def add(self, name: str) -> str:
        """a procedure as a reply of the conversation; its name there, or "end" when it closes the talk"""
        if name not in self.s.procs:
            return "end"
        r, o = self.says(name)
        if not r and not o:
            return "end"
        if name in self.done:
            return name
        self.done.add(name)
        node = {"name": name, "say": None, "mood": None, "voice": None, "options": [], "routes": [], "code": False}
        self.nodes[name] = node
        self.order.append(name)
        replies: list[tuple[str, str, str | None]] = []             # (on what it depends, the line, its mood)
        self.walk(self.s.procs[name][1], node, replies, [], {}, {name})
        lines = list(dict.fromkeys(replies))
        if lines:
            node["say"], node["mood"] = lines[-1][1], lines[-1][2]
            for k, (cond, line, mood) in enumerate(lines[:-1], 1):
                v = f"{name} ~{k + 1}"
                self.nodes[v] = dict(node, name=v, say=line, mood=mood, routes=[], options=node["options"])
                self.order.append(v)
                node["routes"].append([cond or "sometimes", v])
        return name

    def walk(self, st, node, replies, conds, env, inside) -> bool:
        """a statement's part in a reply; True when it ended the procedure on every path"""
        kind = st[0]
        if kind == "block":
            for x in st[1]:
                if self.walk(x, node, replies, conds, env, inside):
                    return True
            return False
        if kind == "if":
            cond = words(st[1])
            a = self.walk(st[2], node, replies, conds + [cond], env, inside)
            b = False
            if st[3] is not None:
                b = self.walk(st[3], node, replies, conds + (["else"] if not conds else []), env, inside)
            return a and b
        if kind == "while":
            return False
        if kind == "return":
            return True
        here = " and ".join(c for c in conds if c != "else")
        if kind == "set":
            name, expr = st[1], st[2]
            if len(expr) == 1 and expr[0] in self.s.procs and not self.s.procs[expr[0]][0]:
                many = self.returns(expr[0])
                if len(many) > 1 and all(0 <= v < 100 for v in many):      # what only the game knows: one of these
                    env[name] = many
                    return False
            try:
                nums = {k: v[-1] for k, v in env.items() if isinstance(v, list) and isinstance(v[-1], int)}
                value = self.s.value(expr, nums)
            except Unknown:
                if any(t in ("mstr", "lowm") or t.startswith('"') for t in expr) or \
                        any(isinstance(env.get(t), list) and isinstance(env[t][-1], str) for t in expr):
                    value = self.text(expr, env)[-1]
                else:
                    value = None
            if value is None:
                env.pop(name, None)
            elif conds and isinstance(env.get(name), list) and isinstance(env[name][-1], type(value)) and env[name][-1] != "":
                env[name] = env[name] + [value]
            else:
                env[name] = [value]
            return False
        name, args = st[1], st[2]
        if name == "Reply" and args:
            if args[0][:2] == ["lowm", "("]:                # what they say to a player of low Intelligence, and the rest
                low, _other = split_args(args[0][2:-1])
                for line in self.text(low, env):
                    replies.append((" and ".join(x for x in (here, "low Intelligence") if x), line, node["mood"]))
            for line in self.text(args[0], env):
                replies.append((here, line, node["mood"]))
        elif name in OPTIONS and len(args) >= 2:
            mood, low = OPTIONS[name]
            target = self.add(words(args[1]))
            for line in self.text(args[0], env):
                node["options"].append({"text": line, "target": target, "mood": mood,
                                        "cond": here or None, "act": "", "low": low})
        elif name == "rw_mood" and args:
            node["mood"] = MOODS.get(words(args[0]), node["mood"])
        elif name in self.s.procs and name not in inside:
            r, o = self.says(name)
            if r and args and len(args) == len(self.s.procs[name][0]):
                sub = {**env, "\0given": True}
                for a, v in zip(self.s.procs[name][0], args):
                    try:
                        sub[a] = [self.s.value(v, {k: x[-1] for k, x in env.items() if isinstance(x, list) and isinstance(x[-1], int)})]
                    except Unknown:
                        sub.pop(a, None)
                return self.walk(self.s.procs[name][1], node, replies, conds, sub, inside | {name})
            if r:
                to = self.add(name)
                if to != "end":
                    node["routes"].append([here or None, to])
                    if not conds:
                        return True
            elif o:
                names = self.s.procs[name][0]
                sub = dict(env)
                for a, v in zip(names, args):
                    try:
                        sub[a] = [self.s.value(v, {k: x[-1] for k, x in env.items() if isinstance(x, list) and isinstance(x[-1], int)})]
                    except Unknown:
                        sub.pop(a, None)
                self.walk(self.s.procs[name][1], node, replies, conds, sub, inside | {name})
            else:
                node["code"] = True
        elif name not in ("gsay_start", "gsay_end", "end_dialogue"):
            node["code"] = True
        return False


PAGE = 6            # options of one kind the dialogue screen surely has room for


def paged(nodes: list[dict]) -> list[dict]:
    """The window shows every option a reply can have, whatever the game would hide, and the screen has room for
    about nine lines: the rest go on to further pages of the same reply."""
    out, has = [], {}           # what can be said -> the reply whose further pages have it: replies with the same share them
    for n in nodes:
        key = tuple((o["text"], o["target"], o["cond"], o["low"]) for o in n["options"])
        first = has.setdefault(key, n["name"])
        plain = [o for o in n["options"] if not o["low"]]
        low = [o for o in n["options"] if o["low"]]
        pages = max((len(plain) + PAGE - 1) // PAGE if len(plain) > PAGE + 2 else 1,
                    (len(low) + PAGE - 1) // PAGE if len(low) > PAGE + 2 else 1)
        for k in range(pages if first == n["name"] else 1):
            name = n["name"] if k == 0 else f"{n['name']} +{k + 1}"
            opts = []
            for group in (plain, low):
                many = len(group) > PAGE + 2
                part = group[k * PAGE:(k + 1) * PAGE] if many else (group if k == 0 else [])
                opts += part
                if many and (k + 1) * PAGE < len(group):
                    opts.append({"text": f"(More that can be said here: {len(group) - (k + 1) * PAGE})",
                                 "target": f"{first} +{k + 2}", "mood": None, "cond": None, "act": "",
                                 "low": group is low})
            # the reply is said once, not again on each page
            out.append(dict(n, name=name, options=opts, routes=n["routes"] if k == 0 else [],
                            voice=n["voice"] if k == 0 else None))
    return out


def talk_start(script: Script) -> tuple[str, str, list]:
    """(head, backdrop, the statements that open the conversation), from the procedure that has start_gdialog"""
    found = []

    def opens(st, depth=0):
        """the start_gdialog a new game comes to in a statement, through the script's own procedures"""
        if st[0] == "block":
            return next((c for c in (opens(x, depth) for x in st[1]) if c), None)
        if st[0] == "if":
            try:
                ways = [st[2] if script.value(st[1]) else st[3]]
            except Unknown:
                ways = [st[2], st[3]]
            return next((c for c in (opens(w, depth) for w in ways if w) if c), None)
        if st[0] == "call" and st[1] == "start_gdialog" and len(st[2]) >= 5:
            return st
        if st[0] == "call" and st[1] in script.procs and depth < 3:
            return opens(script.procs[st[1]][1], depth + 1)
        return None

    def go(st, proc):
        if st[0] == "block":
            for k, x in enumerate(st[1]):
                if x[0] == "call" and x[1] in script.procs:          # a procedure of its own chooses the head (rwelder)
                    x = opens(x) if any(y[:2] == ("call", "gsay_start") for y in st[1][k + 1:]) else None
                    if x is None:
                        continue
                if x[0] == "call" and x[1] == "start_gdialog" and len(x[2]) >= 5:
                    body = []
                    for y in st[1][k + 1:]:
                        if y[0] == "call" and y[1] in ("gsay_end", "end_dialogue"):
                            break
                        body.append(y)
                    found.append((words(x[2][3]), words(x[2][4]), body, proc))
                go(x, proc)
        elif st[0] == "if":
            go(st[2], proc)
            if st[3]:
                go(st[3], proc)
        elif st[0] == "while":
            go(st[2], proc)
    for name, (_a, body) in script.procs.items():
        go(body, name)
    found.sort(key=lambda f: (f[3] != "talk_p_proc", not f[2]))
    return (found[0][0], found[0][1], found[0][2]) if found else ("", "", [])


def floats(script: Script) -> list[str]:
    """what somebody with no conversation says over their head"""
    conv, out = Conversation(script), []

    def go(st):
        if st[0] == "block":
            for x in st[1]:
                go(x)
        elif st[0] == "if":
            go(st[2])
            if st[3]:
                go(st[3])
        elif st[0] == "while":
            go(st[2])
        elif st[0] == "call" and st[1] == "float_msg" and len(st[2]) >= 2:
            toks = st[2][1]
            m = re.search(r"random \( (\w+) , (\w+) \)", " ".join(toks))
            if m:
                try:
                    a, b = script.value([m.group(1)]), script.value([m.group(2)])
                    out.extend(conv.msgs[n] for n in range(a, b + 1) if n in conv.msgs)
                    return
                except Unknown:
                    pass
            out.extend(t for t in conv.text(toks, {}) if not t.startswith("{"))
    for name, (_a, body) in script.procs.items():
        if name in ("talk_p_proc", "timed_event_p_proc", "critter_p_proc"):
            go(body)
    return list(dict.fromkeys(out))


def model(name: str, pid: int = -1, map_name: str = "", tile: int = -1, elev: int = 0) -> dict:
    """the conversation as the dialogue window takes it (dlg_edit.model's form), for reading only"""
    script = Script(name, pid, map_index(map_name) if map_name else -1, tile, elev)
    head, bg, opening = talk_start(script)
    conv = Conversation(script)
    start = {"name": "start", "say": None, "mood": None, "voice": None, "options": [], "routes": [], "code": False}
    conv.nodes["start"] = start
    conv.order.append("start")
    if opening:
        replies: list[tuple[str, str, str | None]] = []
        conv.walk(("block", opening), start, replies, [], {}, set())
        if replies:
            start["say"] = replies[-1][1]
        elif start["routes"] and not any(r[0] is None for r in start["routes"]):
            start["routes"].append([None, start["routes"][-1][1]])      # the last way in stands for the usual one
    if start["say"] is None and not start["routes"]:
        lines = floats(script)
        start["say"] = ("No conversation opens with this one. Over their head they say:" if lines
                        else "No conversation opens with this one, and they say nothing.")
        start["options"] = [{"text": t, "target": "end", "mood": None, "cond": None, "act": "", "low": False}
                            for t in lines[:9]]
    for n in conv.nodes.values():
        n["voice"] = voice_of(name, n["say"]) if n["say"] else None
    return {"file": str(SRC / f"{name}.ssl"), "script": name, "head": {"expr": head.replace(" ", "") or "-1", "bg": bg.replace(" ", "") or "-1"},
            "nodes": paged([conv.nodes[n] for n in conv.order]), "read_only": True}


def head_name(expr: str) -> str:
    """the heads.lst name of a conversation's head, "-" for none"""
    import dialogue_art
    n = dialogue_art.define(expr) if expr else None
    return dialogue_art.head_names().get(n, "-") if n is not None and n >= 0 else "-"


# ------------------------------------------------------------------ the command line
def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("who")
    p.add_argument("map")
    p = sub.add_parser("show")
    p.add_argument("script")
    p.add_argument("--pid", default="-1")
    p.add_argument("--map", default="")
    sub.add_parser("check")
    args = ap.parse_args()
    if args.cmd == "who":
        from foclib import GameIndex, MapFile
        gi = GameIndex(pristine=False)
        path = next(p for p in (ROOT / "mod" / "data" / "maps").glob("*") if p.suffix.lower() == ".map"
                    and p.stem.lower() == re.sub(r"\.map$", "", args.map, flags=re.I).lower())
        for o in MapFile.parse(path.read_bytes(), gi.proto).objects:
            if (o.pid >> 24) == 1:
                s = script_for(path.name, o.pid, o.tile, o.elevation)
                print(f"{o.pid:08X} elev {o.elevation} tile {o.tile:6d}  {s or '-'}")
        return 0
    if args.cmd == "show":
        m = model(args.script.lower(), int(args.pid, 0), args.map)
        print(f"{m['file']}  head {m['head']['expr']} backdrop {m['head']['bg']}")
        for n in m["nodes"]:
            print(f"\n[{n['name']}]" + (f" {n['mood']}" if n["mood"] else "") + (f" {n['voice']}" if n["voice"] else ""))
            for c, to in n["routes"]:
                print(f"   ({c or 'goes on to'}) => {to}")
            if n["say"]:
                print(f"   » {n['say']}")
            for o in n["options"]:
                print(f"   {'low' if o['low'] else '→'} {o['text']} -> {o['target']}" + (f"   [{o['cond']}]" if o["cond"] else ""))
        return 0
    bad = 0
    for f in sorted(SRC.glob("*.ssl")):
        text = f.read_text(encoding="cp1252", errors="replace")
        if "start_gdialog" not in text or "GENERATED by tools/dlg.py" in text[:400]:
            continue
        try:
            m = model(f.stem)
        except Exception as e:
            bad += 1
            print(f"{f.stem:10s} FAILED {type(e).__name__}: {e}")
            continue
        says = [n for n in m["nodes"] if n["say"]]
        opts = sum(len(n["options"]) for n in m["nodes"])
        odd = sum(1 for n in says if n["say"].startswith(("(line", "{")))
        targets = {o["target"] for n in m["nodes"] for o in n["options"]} - {"end"} - {n["name"] for n in m["nodes"]}
        shut = bool(says) and says[0]["say"].startswith("No conversation opens with this one")
        # every recording the .msg names is in a reply, and the head has its files
        stems = {s for _x, s in recordings(f.stem)}
        heard = {s for n in says for s in (n["voice"] or "").split("+") if s}
        folder = ROOT / "mod" / "data" / "sound" / "speech" / head_name(m["head"]["expr"])
        gone = sorted(s for s in stems if not (folder / f"{s}.acm").is_file()) if stems else []
        bad += bool(targets) + shut + bool(gone)
        print(f"{f.stem:10s} replies {len(says):3d}  options {opts:3d}  unread {odd:2d}  head {m['head']['expr']}"
              + (f"  voiced {len(heard)} of {len(stems)}" if stems else "")
              + (f"  not in a reply {sorted(stems - heard)}" if stems - heard else "")
              + ("  NO CONVERSATION OPENS" if shut else "") + (f"  NO RECORDING {gone}" if gone else "")
              + (f"  MISSING {sorted(targets)}" if targets else ""))
    print(f"{bad} fault(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
