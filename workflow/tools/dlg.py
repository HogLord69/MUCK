#!/usr/bin/env python3
"""
dlg.py - compile a character's dialogue file (mod/dialog_src/<name>.dlg) into
its script (scripts_src/foc/<name>.ssl) and message file
(mod/data/text/english/dialog/<name>.msg).

    python tools/dlg.py                    # every .dlg
    python tools/dlg.py lamzero lamrem     # just these
    python tools/dlg.py --check            # parse only, write nothing

One file holds everything a talking NPC needs: the look and description text,
barks, and the conversation as nodes in the docs/AI_WRITING_BRIEF.md format (» for
the NPC, → for the player). Message numbers are assigned here, so text and
script can never drift apart. The script is registered in mod/ids/scripts.txt
if it is new (run gen_ids.py after, as build.py does).

FORMAT  (one directive per line; # starts a comment line)

  script lamzero              the script name (8 chars at most)
  about <text>                a line for the header comment (repeatable)
  include foc_lam.h           extra header after foc_ids.h (repeatable)
  head <n> [<bg>]             talking head (default -1: the plain dialogue box)
  trigger use                 open the conversation from use_p_proc (a terminal,
                              a sign) instead of talk_p_proc
  look <text>                 look-at line (msg 100); with no look and no desc,
                              each critter shows its own proto's name and
                              description (a script that speaks for many people)
  desc <text>                 description line (msg 101)
  lvar <NAME>                 a local variable: #define LVAR_<NAME> (1..7)
  kind good|evil|neutral      killed by the player: karma and the kill counts as
                              Fallout 2 keeps them (foc_crit.h): good costs 10
                              karma, evil gives 5, neutral neither; a child
                              counts as a childkiller whatever the kind
  barter_mod <ssl>            the price modifier `barter` trades at (default FOC_MARKUP, foc_shop.h;
                              negative is cheaper for the player, in percent); also set as
                              the talk opens, for the dialogue window's own Barter button
  grudge                      hurt by the player, or caught picking their
                              pocket twice, they hold a grudge (LVAR_GRUDGE,
                              one of the 7): they attack on sight and won't
                              talk (foc_crit.h). Leave it out for anyone whose
                              own script decides what a fight does to them
  bark <min> <max>            bark timer in seconds (default 25 50)
  bark [<cond>] <text>        a bark; the first condition that holds picks
                              its group, and a group with several lines picks
                              one at random. No barks, no timer.
  refuse [<cond>] <text>      when talked to and <cond> holds (or always),
                              float this instead of opening the dialogue
  walk [<cond>] <range>       the person walks about within <range> hexes of
                              where the map file stands them, as Fallout 2's
                              townsfolk do, and never through a door, into a
                              doorway or out of sight of where they are
                              (foc_walk.h). The first condition that holds
                              gives the range; 0 keeps them where they are; a
                              line with no condition is everyone else's.
                              Takes one of the 7 lvars (LVAR_HOME, after
                              GRUDGE); foc_home_tile(LVAR_HOME) is their spot
  walk <min> <max>            seconds between walks (default 15 45)
  on <event> {                raw SSL, until a line that is just }
     enter     map_enter_p_proc (not on a save-load)
     heartbeat critter_p_proc
     death     destroy_p_proc
     hurt      damage_p_proc
     skill     use_skill_on_p_proc (action_being_used)
     timer     timed_event_p_proc (fixed_param; barks use 9, walks 10)
     after     talk_p_proc, after the dialogue closes
     top       file scope: defines, variables, procedures (declare them too)
  }

  node <name>                 a dialogue node; the conversation enters at `start`
    goto [<cond>] <node>      route: if <cond> holds, go there instead
    do <ssl>                  run on entering the node (or `do {` ... `}`)
    mood good|neutral|bad     the talking head's mood moves that way as the NPC
                              says this line (dialogue_reaction: one step, as a
                              good or bad option moves it)
    voice <name>              the line is spoken: its .msg line names the sound,
                              sound/speech/<head>/<name>.acm and .lip (8 letters
                              at most; Make Talking Head makes them)
    » <text>   / say <text>   the NPC's line; {expr} splices a value in (not in a
                              voiced line: the engine speaks a message, not a
                              string)
    → [good:|bad:] [<cond>] <text> -> <target> [{ <ssl> }]   / opt ...
                              good: and bad: are the option's reaction: chosen, it
                              moves the head's mood one step that way (GOption,
                              BOption; with Empathy the player sees it in blue or
                              red); none is neutral (NOption)
    low [good:|bad:] [<cond>] <text> -> <target> [{ <ssl> }]  an option for INT 3 or less

  Targets: a node name, `end` (close), `fight` (close, then attack the
  player), `barter` (trade, then this node again).

  Anywhere in SSL, @"some text" becomes that text's message number, so
  `do display_msg(mstr(@"Arren gives you a Pip-Boy."));` works.

Conditions are SSL; scripts_src/foc/foc_dlg.h has the shorthands (skill(),
stat(), has(), gv(), lv(), give(), take(), xp(), caps()). sslc's and/or
evaluate both sides.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "mod" / "dialog_src"
SSL_OUT = ROOT / "scripts_src" / "foc"
MSG_OUT = ROOT / "mod" / "data" / "text" / "english" / "dialog"
SCRIPTS_TXT = ROOT / "mod" / "ids" / "scripts.txt"

EVENTS = {"enter", "heartbeat", "death", "hurt", "skill", "timer", "after", "top"}
KINDS = ("good", "evil", "neutral")
# a mood as dialogue_reaction takes it (the engine's HeadFidget: below 4 good, 4 neutral, above 4 bad; the mod's CE fixes
# its sign, interpreter_extra.cc opGameDialogReaction)
MOODS = {"good": 1, "neutral": 4, "bad": 7}
BARK_EVENT = 9
MAX_OPTIONS = 9           # the most options the dialogue box can show
OPT_RE = re.compile(r"^(?:\[(?P<cond>.*?)\]\s*)?(?P<text>.+?)\s*->\s*(?P<target>[A-Za-z_][\w]*)"
                    r"\s*(?:\{(?P<act>.*)\})?\s*$")
COND_RE = re.compile(r"^\[(?P<cond>.*?)\]\s*(?P<rest>.*)$")
AT_RE = re.compile(r'@"((?:[^"\\]|\\.)*)"')


class DlgError(Exception):
    pass


class Messages:
    def __init__(self):
        self.ids: dict[str, int] = {}
        self.order: list[tuple[int, str, str]] = []
        self.next = 102
        self.sounds: dict[int, str] = {}

    def add_voiced(self, text: str, sound: str) -> int:
        """a line with its own sound: a message of its own, even where its words repeat another's"""
        text = clean(text)
        n = self.next
        self.next += 1
        self.order.append((n, text, ""))
        self.sounds[n] = sound
        return n

    def add(self, text: str, note: str = "", fixed: int | None = None, keep_space: bool = False) -> int:
        text = clean(text, keep_space)
        if fixed is not None:
            self.order.append((fixed, text, note))
            return fixed
        if text in self.ids:
            return self.ids[text]
        n = self.next
        self.next += 1
        self.ids[text] = n
        self.order.append((n, text, note))
        return n


def clean(text: str, keep_space: bool = False) -> str:
    if not keep_space:
        text = text.strip()
    if "{" in text or "}" in text:
        raise DlgError(f"braces are not allowed in message text: {text!r}")
    if " - " in text or " -- " in text or "—" in text or "–" in text:
        raise DlgError(f"no dashes in dialogue (owner rule): {text!r}")
    return text


class Option:
    def __init__(self, cond, text, target, act, low, line, mood=None):
        self.cond, self.text, self.target, self.act, self.low, self.line = cond, text, target, act, low, line
        self.mood = mood                # "good", "bad" or None (neutral)


class Node:
    def __init__(self, name, line):
        self.name, self.line = name, line
        self.gotos: list[tuple[str | None, str]] = []
        self.do: list[str] = []
        self.say: str | None = None
        self.opts: list[Option] = []
        self.mood: str | None = None    # the head's mood as the line is said
        self.voice: str | None = None   # the line's sound, in the head's speech folder


class Dialogue:
    def __init__(self, path: Path):
        self.path = path
        self.script = ""
        self.about: list[str] = []
        self.includes: list[str] = []
        self.head, self.bg = "-1", "-1"
        self.trigger = "talk"
        self.look = self.desc = None
        self.lvars: list[str] = []
        self.kind: str | None = None
        self.grudge = False
        self.barter_mod = "FOC_MARKUP"
        self.bark_timer = (25, 50)
        self.barks: list[tuple[str | None, str]] = []
        self.walks: list[tuple[str | None, int]] = []
        self.walk_timer: tuple[int, int] | None = None
        self.refuse: list[tuple[str | None, str]] = []
        self.events: dict[str, list[str]] = {}
        self.nodes: dict[str, Node] = {}
        self.node_order: list[str] = []


def parse(path: Path) -> Dialogue:
    d = Dialogue(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    i = 0
    node: Node | None = None

    def block(start: int) -> tuple[list[str], int]:
        body = []
        j = start
        while j < len(lines):
            if lines[j].strip() == "}":
                return body, j + 1
            body.append(lines[j])
            j += 1
        raise DlgError(f"{path.name}:{start}: block never closed with }}")

    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        ln = i + 1
        i += 1
        if not s or s.startswith("#"):
            continue
        word, _, rest = s.partition(" ")
        rest = rest.strip()
        try:
            if s.startswith("»"):
                word, rest = "say", s[1:].strip()
            elif s.startswith("→"):
                word, rest = "opt", s[1:].strip()
            if word == "script":
                d.script = rest.lower()
                if not re.fullmatch(r"[a-z][a-z0-9_]{0,7}", d.script):
                    raise DlgError("script names are 1-8 letters/digits")
            elif word == "about":
                d.about.append(rest)
            elif word == "include":
                d.includes.append(rest)
            elif word == "head":
                parts = rest.split()
                d.head = parts[0]
                d.bg = parts[1] if len(parts) > 1 else "-1"
            elif word == "trigger":
                if rest not in ("talk", "use"):
                    raise DlgError("trigger is talk or use")
                d.trigger = rest
            elif word == "look":
                d.look = rest
            elif word == "desc":
                d.desc = rest
            elif word == "lvar":
                if len(d.lvars) >= 7:
                    raise DlgError("at most 7 lvars (LVAR 0 stays 0)")
                d.lvars.append(rest.upper())
            elif word == "kind":
                if rest not in KINDS:
                    raise DlgError(f"kind is one of {', '.join(KINDS)}")
                d.kind = rest
            elif word == "grudge":
                d.grudge = True
            elif word == "barter_mod":
                d.barter_mod = rest
            elif word in ("bark", "refuse"):
                m = re.fullmatch(r"(\d+)\s+(\d+)", rest)
                if word == "bark" and m:
                    d.bark_timer = (int(m.group(1)), int(m.group(2)))
                else:
                    cm = COND_RE.match(rest)
                    cond, text = (cm.group("cond"), cm.group("rest")) if cm else (None, rest)
                    (d.barks if word == "bark" else d.refuse).append((cond, text))
            elif word == "walk":
                m = re.fullmatch(r"(\d+)\s+(\d+)", rest)
                if m:
                    d.walk_timer = (int(m.group(1)), int(m.group(2)))
                else:
                    cm = COND_RE.match(rest)
                    cond, num = (cm.group("cond"), cm.group("rest")) if cm else (None, rest)
                    if not re.fullmatch(r"\d+", num.strip()):
                        raise DlgError("walk needs a range in hexes (walk [cond] 4), or two numbers for its timer")
                    d.walks.append((cond, int(num)))
            elif word == "on":
                ev = rest.rstrip("{").strip()
                if ev not in EVENTS:
                    raise DlgError(f"unknown event {ev!r}")
                body, i = block(i)
                d.events.setdefault(ev, []).extend(body)
            elif word == "node":
                if rest in ("end", "fight", "barter"):
                    raise DlgError(f"`{rest}` is a special option target; name the node something else")
                if rest in d.nodes:
                    raise DlgError(f"node {rest} defined twice")
                node = Node(rest, ln)
                d.nodes[rest] = node
                d.node_order.append(rest)
            elif node is None:
                raise DlgError(f"{word!r} outside a node")
            elif word == "goto":
                cm = COND_RE.match(rest)
                if cm:
                    node.gotos.append((cm.group("cond"), cm.group("rest").strip()))
                else:
                    node.gotos.append((None, rest))
            elif word == "do":
                if rest == "{":
                    body, i = block(i)
                    node.do.extend(body)
                else:
                    node.do.append(rest)
            elif word == "say":
                if node.say is not None:
                    raise DlgError(f"node {node.name} has two NPC lines")
                node.say = rest
            elif word == "mood":
                if rest not in MOODS:
                    raise DlgError(f"mood is one of {', '.join(MOODS)}")
                node.mood = rest
            elif word == "voice":
                if not re.fullmatch(r"[A-Za-z0-9_]{1,8}", rest):
                    raise DlgError("a voiced line's name is 1-8 letters or digits (the game keeps eight)")
                node.voice = rest.lower()
            elif word in ("opt", "low"):
                mm = re.match(r"^(good|bad|neutral):\s*", rest)
                mood = mm.group(1) if mm else None
                rest = rest[mm.end():] if mm else rest
                m = OPT_RE.match(rest)
                if not m:
                    raise DlgError(f"bad option (need text -> target): {rest!r}")
                node.opts.append(Option(m.group("cond"), m.group("text"), m.group("target"),
                                        (m.group("act") or "").strip(), word == "low", ln,
                                        None if mood == "neutral" else mood))
            else:
                raise DlgError(f"unknown directive {word!r}")
        except DlgError as e:
            raise DlgError(f"{path.name}:{ln}: {e}") from None
    if not d.script:
        raise DlgError(f"{path.name}: no `script` line")
    if d.grudge:
        if len(d.lvars) >= 7:
            raise DlgError(f"{path.name}: `grudge` needs one of the 7 lvars, and all are taken")
        d.lvars.append("GRUDGE")
    if d.walks:
        if len(d.lvars) >= 7:
            raise DlgError(f"{path.name}: `walk` needs one of the 7 lvars, and all are taken")
        d.lvars.append("HOME")
    for n in d.nodes.values():
        for _c, t in n.gotos:
            if t not in d.nodes:
                raise DlgError(f"{path.name}:{n.line}: goto to unknown node {t!r}")
        for o in n.opts:
            if o.target not in d.nodes and o.target not in ("end", "fight", "barter"):
                raise DlgError(f"{path.name}:{o.line}: option goes to unknown node {o.target!r}")
        if n.say is None and not n.gotos:
            raise DlgError(f"{path.name}:{n.line}: node {n.name} has no NPC line")
        if n.voice and n.say is not None and re.search(r"\{[^{}]*\}", n.say):
            raise DlgError(f"{path.name}:{n.line}: node {n.name}'s voiced line splices a value in: the engine "
                           "speaks a message as it is written")
    if d.nodes and "start" not in d.nodes:
        raise DlgError(f"{path.name}: the conversation needs a `node start`")
    return d


def sub_at(code: str, msgs: Messages) -> str:
    return AT_RE.sub(lambda m: str(msgs.add(m.group(1).replace('\\"', '"'))), code)


def reply_expr(text: str, msgs: Messages) -> str:
    parts = re.split(r"\{([^{}]*)\}", text)
    if len(parts) == 1:
        return f"Reply({msgs.add(text)});"
    pieces = []
    for k, p in enumerate(parts):
        if k % 2 == 0:
            if p.strip():
                pieces.append(f"mstr({msgs.add(p, keep_space=True)})")
        else:
            pieces.append(f"({p})")
    if pieces and not pieces[0].startswith("mstr"):
        pieces.insert(0, '""')
    return f"gsay_reply(NAME, {' + '.join(pieces)});"


def check_option_count(d: Dialogue) -> None:
    """The dialogue box can't pick a tenth option (owner, 2026-11-03), so no
    node may offer more than nine at once. A player sees either the
    low-Intelligence options or the others, never both; options with a
    condition are counted as if it holds."""
    for n in d.nodes.values():
        low = sum(1 for o in n.opts if o.low)
        most = max(low, len(n.opts) - low)
        if most > MAX_OPTIONS:
            sys.exit(f"{d.path.name}: node {n.name} can offer {most} options; "
                     f"the dialogue box shows {MAX_OPTIONS}. Move some into a follow-up node.")


def compile_dlg(d: Dialogue) -> tuple[str, str]:
    check_option_count(d)
    msgs = Messages()
    out: list[str] = []
    w = out.append
    name_up = d.script.upper()
    look = msgs.add(d.look or "You see someone.", fixed=100)
    desc = msgs.add(d.desc or d.look or "You see someone.", fixed=101)
    assert (look, desc) == (100, 101)

    w("/*")
    w(f"   {d.script}.ssl - GENERATED by tools/dlg.py from mod/dialog_src/{d.path.name}.")
    w("   Edit the .dlg and recompile; changes made here are overwritten.")
    for a in d.about:
        w(f"   {a}")
    w("*/")
    w("")
    w(f'#define SCRIPT_REALNAME "{d.script}"')
    w("")
    w('#include "../headers/define.h"')
    w('#include "foc_ids.h"')
    for inc in d.includes:
        w(f'#include "{inc}"')
    w("")
    w(f"#define NAME    SCRIPT_{name_up}")
    w("")
    w('#include "../headers/command.h"')
    w('#include "foc_dlg.h"')
    if d.kind or d.grudge:
        if d.grudge and not has_foccrit():
            for n, line in CAUGHT_LINES.items():
                msgs.add(line, "a pickpocket caught (foc_crit.h; the mod has no foccrit)", fixed=n)
            w("#define FOC_CAUGHT_MSG          NAME")
            w(f"#define FOC_CAUGHT_WARN         {min(CAUGHT_LINES)}")
            w(f"#define FOC_CAUGHT_WARN_LAST    {min(CAUGHT_LINES) + 4}")
            w(f"#define FOC_CAUGHT_AGAIN        {max(CAUGHT_LINES)}")
        w('#include "foc_crit.h"')
    if d.barks:
        w('#include "foc_bark.h"')
    w("")
    for k, lv in enumerate(d.lvars, start=1):
        w(f"#define LVAR_{lv:<14}({k})")
    if d.lvars:
        w("")
    if d.walks:
        if d.walk_timer:
            w(f"#define FOC_WALK_MIN        ({d.walk_timer[0]})")
            w(f"#define FOC_WALK_MAX        ({d.walk_timer[1]})")
        w('#include "foc_walk.h"')
        w("")

    entry = "talk_p_proc" if d.trigger == "talk" else "use_p_proc"
    procs = ["start", "map_enter_p_proc", "timed_event_p_proc", entry]
    # with no `look` the engine shows each critter's own proto name and description, as
    # Fallout 2 does for a script without look_at_p_proc (lamfolk speaks for many people)
    if d.look or d.desc:
        procs += ["look_at_p_proc", "description_p_proc"]
    ev_proc = {"heartbeat": "critter_p_proc", "death": "destroy_p_proc",
               "hurt": "damage_p_proc", "skill": "use_skill_on_p_proc", "pickup": "pickup_p_proc"}
    # foc_crit.h's statements, run before the .dlg's own code for that event
    gen: dict[str, list[str]] = {}
    if d.kind:
        gen["death"] = [f"   foc_killed_{d.kind}"]
    grudge = d.grudge and d.trigger == "talk"
    if grudge:
        gen["hurt"] = ["   foc_hurt(LVAR_GRUDGE)"]
        gen["heartbeat"] = ["   foc_grudge(LVAR_GRUDGE)"]
        gen["pickup"] = ["   foc_caught(LVAR_GRUDGE)"]
    for ev, p in ev_proc.items():
        if ev in d.events or ev in gen:
            procs.append(p)
    for p in procs:
        w(f"procedure {p};")
    if d.barks:
        w("procedure dlg_bark;")
    if d.refuse:
        w("procedure dlg_refuse;")
    if d.walks:
        w("procedure dlg_walk;")

    # option procedures
    opt_procs: list[tuple[str, Node, Option]] = []
    for nname in d.node_order:
        n = d.nodes[nname]
        w(f"procedure N_{nname};")
        for k, o in enumerate(n.opts):
            if o.act or o.target in ("fight", "barter"):
                pn = f"N_{nname}_{k}"
                opt_procs.append((pn, n, o))
                w(f"procedure {pn};")
    w("procedure Node999;")
    w("")
    w("variable dlg_after;")
    w("")
    if "top" in d.events:
        w(sub_at("\n".join(d.events["top"]), msgs))
        w("")

    w("procedure start begin")
    w("end")
    w("")
    w("procedure map_enter_p_proc begin")
    w("   if (is_loading_game == false) then begin")
    for line in d.events.get("enter", []):
        w("   " + sub_at(line, msgs))
    if d.barks:
        lo, hi = d.bark_timer
        w(f"      flush_add_timer_event_sec(self_obj, random({max(3, lo // 3)}, {lo}), {BARK_EVENT});")
    if d.walks:
        w("      foc_walk_start;")
    w("   end")
    w("end")
    w("")
    w("procedure timed_event_p_proc begin")
    if d.barks:
        lo, hi = d.bark_timer
        w("   variable b;")
        w(f"   if (fixed_param == {BARK_EVENT}) then begin")
        w("      if ((not combat_is_initialized)")
        w("          and ((critter_state(self_obj) bwand DAM_KNOCKED_DOWN) == 0)")
        w("          and (not (self_can_see_dude and (distance_dude <= 2)))")
        w("          and foc_bark_ok) then begin")
        w("         b := dlg_bark;")
        w("         if (b > 0) then begin")
        w("            float_msg(self_obj, mstr(b), FLOAT_COLOR_NORMAL);")
        w("            foc_bark_done;")
        w("         end")
        w("      end")
        w(f"      flush_add_timer_event_sec(self_obj, random({lo}, {hi}), {BARK_EVENT});")
        w("   end")
    if d.walks:
        w("   foc_walk_handle(LVAR_HOME, dlg_walk)")
    for line in d.events.get("timer", []):
        w(sub_at(line, msgs))
    w("end")
    w("")
    if d.look or d.desc:
        w("procedure look_at_p_proc begin")
        w("   script_overrides;")
        w("   display_mstr(100);")
        w("end")
        w("")
        w("procedure description_p_proc begin")
        w("   script_overrides;")
        w("   display_mstr(101);")
        w("end")
        w("")

    def grouped(entries):
        groups: list[tuple[str | None, list[int]]] = []
        for cond, text in entries:
            n = msgs.add(text)
            if groups and groups[-1][0] == cond:
                groups[-1][1].append(n)
            else:
                groups.append((cond, [n]))
        return groups

    def pick(ids: list[int]) -> str:
        if len(ids) == 1:
            return str(ids[0])
        if ids == list(range(ids[0], ids[0] + len(ids))):
            return f"random({ids[0]}, {ids[-1]})"
        arr = " ".join(f"if (r == {k}) then return {v};" for k, v in enumerate(ids))
        return None if not arr else f"__RANDARR__{len(ids)}__" + arr

    def emit_chooser(pname, entries):
        w(f"procedure {pname} begin")
        w("   variable r;")
        for cond, ids in grouped(entries):
            p = pick(ids)
            if p.startswith("__RANDARR__"):
                cnt = int(p.split("__")[2])
                body = p.split("__", 3)[3]
                inner = f"r := random(0, {cnt - 1}); {body}"
                line = f"begin {inner} end"
            else:
                line = f"return {p};"
            if cond:
                w(f"   if ({cond}) then {line}")
            else:
                w(f"   {line}")
        w("   return 0;")
        w("end")
        w("")

    if d.barks:
        emit_chooser("dlg_bark", d.barks)
    if d.refuse:
        emit_chooser("dlg_refuse", d.refuse)
    if d.walks:
        w("procedure dlg_walk begin")
        for cond, rng in d.walks:
            w(f"   if ({cond}) then return {rng};" if cond else f"   return {rng};")
        w("   return 0;")
        w("end")
        w("")

    w(f"procedure {entry} begin")
    w("   variable f;")
    w("   script_overrides;")
    if grudge:
        # attack() does nothing inside a talk: the engine drops it until talk_p_proc has returned (opAttackComplex
        # asks _gdialogActive). attack_setup asks for the same fight and is not dropped
        w("   if (foc_grudged(LVAR_GRUDGE)) then begin")
        w("      attack_setup(self_obj, dude_obj);")
        w("      return;")
        w("   end")
    if d.refuse:
        w("   f := dlg_refuse;")
        w("   if (f > 0) then begin")
        w("      float_msg(self_obj, mstr(f), FLOAT_COLOR_NORMAL);")
        w("      return;")
        w("   end")
    if d.nodes:
        w("   dlg_after := 0;")
        if d.trigger == "talk":
            # the dialogue window's own Barter button trades at the modifier set last, and the engine sets 0 as a
            # talk opens (game_dialog.cc gameDialogEnter): a critter with the barter flag would sell at no markup.
            # gdialog_set_barter_mod (0x814E) only sets it; gdialog_mod_barter OPENS the barter screen
            w(f"   gdialog_set_barter_mod({d.barter_mod});")
        w(f"   start_gdialog(NAME, self_obj, 4, {d.head}, {d.bg});")
        w("   gsay_start;")
        w("      call N_start;")
        w("   gsay_end;")
        w("   end_dialogue;")
        w("   if (dlg_after == 1) then")
        w("      attack_setup(self_obj, dude_obj);")       # not attack(): see above
    for line in d.events.get("after", []):
        w(sub_at(line, msgs))
    w("end")
    w("")

    for ev, p in ev_proc.items():
        if ev in d.events or ev in gen:
            own = d.events.get(ev, [])
            # SSL wants a procedure's variables first: the generated lines go after them
            k = 0
            while k < len(own) and own[k].strip().startswith("variable"):
                k += 1
            w(f"procedure {p} begin")
            for line in own[:k]:
                w(sub_at(line, msgs))
            for line in gen.get(ev, []):
                w(line)
            for line in own[k:]:
                w(sub_at(line, msgs))
            w("end")
            w("")

    for nname in d.node_order:
        n = d.nodes[nname]
        w(f"procedure N_{nname} begin")
        for cond, t in n.gotos:
            if cond:
                w(f"   if ({sub_at(cond, msgs)}) then begin")
                w(f"      call N_{t};")
                w("      return;")
                w("   end")
            else:
                w(f"   call N_{t};")
                w("   return;")
        for line in n.do:
            w("   " + sub_at(line.strip(), msgs))
        if n.mood:                                  # the head's mood moves as the line is said
            w(f"   dialogue_reaction({MOODS[n.mood]});")
        if n.say is not None:
            w("   " + (f"Reply({msgs.add_voiced(n.say, n.voice)});" if n.voice else reply_expr(n.say, msgs)))
        for k, o in enumerate(n.opts):
            pn = f"N_{nname}_{k}" if (o.act or o.target in ("fight", "barter")) else (
                "Node999" if o.target == "end" else f"N_{o.target}")
            mid = msgs.add(o.text)
            r = {"good": "G", "bad": "B"}.get(o.mood, "N")
            call = f"{r}LowOption({mid}, {pn});" if o.low else f"{r}Option({mid}, {pn}, 004);"
            if o.cond:
                w(f"   if ({sub_at(o.cond, msgs)}) then")
                w(f"      {call}")
            else:
                w(f"   {call}")
        w("end")
        w("")

    for pn, n, o in opt_procs:
        w(f"procedure {pn} begin")
        if o.act:
            w("   " + sub_at(o.act, msgs))
        if o.target == "fight":
            w("   dlg_after := 1;")
        elif o.target == "barter":
            w(f"   gdialog_mod_barter({d.barter_mod});")
            w(f"   call N_{n.name};")
        elif o.target != "end":
            w(f"   call N_{o.target};")
        w("end")
        w("")

    w("procedure Node999 begin")
    w("end")
    ssl = "\n".join(out) + "\n"

    msg = [f"# {d.script}.msg - GENERATED by tools/dlg.py from mod/dialog_src/{d.path.name}"]
    for n, text, _note in sorted(msgs.order):
        msg.append(f"{{{n}}}{{{msgs.sounds.get(n, '')}}}{{{text}}}")
    return ssl, "\n".join(msg) + "\n"


# The pickpocket lines foc_crit.h floats, for a mod with no foccrit.msg of its own (M.U.C.K.'s map workflow): each
# script carries them in its own .msg, at these numbers. foccrit.msg's 200 to 204 and 210, word for word.
CAUGHT_LINES = {950: "Get your hand out of my pocket.",
                951: "I felt that. Keep your hands to yourself.",
                952: "That's mine. Leave it alone.",
                953: "Try that again and you'll be sorry.",
                954: "Don't think I didn't notice that.",
                960: "I warned you."}


def has_foccrit() -> bool:
    """whether the mod has the mod's foccrit script, whose .msg holds the pickpocket lines"""
    if not SCRIPTS_TXT.exists():
        return False
    return any(line.split("#")[0].strip().lower() == "foccrit.int"
               for line in SCRIPTS_TXT.read_text(encoding="utf-8").splitlines())


def register(script: str) -> bool:
    lines = SCRIPTS_TXT.read_text(encoding="utf-8").splitlines()
    names = {l.split("#")[0].strip().lower() for l in lines}
    if f"{script}.int" in names:
        return False
    text = SCRIPTS_TXT.read_text(encoding="utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    if not text.endswith(("\n", "\r\n")):
        text += nl
    SCRIPTS_TXT.write_text(text + f"{script}.int" + nl, encoding="utf-8", newline="")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    files = ([SRC / f"{n}.dlg" for n in args.names] if args.names
             else sorted(SRC.glob("*.dlg")))
    bad = 0
    for f in files:
        try:
            d = parse(f)
            ssl, msg = compile_dlg(d)
        except DlgError as e:
            print(f"ERROR {e}")
            bad += 1
            continue
        if args.check:
            print(f"ok {f.name}: {len(d.nodes)} nodes")
            continue
        SSL_OUT.mkdir(parents=True, exist_ok=True)          # a new mod's first dialogue
        MSG_OUT.mkdir(parents=True, exist_ok=True)
        (SSL_OUT / f"{d.script}.ssl").write_text(ssl, encoding="cp1252", newline="\r\n")
        (MSG_OUT / f"{d.script}.msg").write_text(msg, encoding="cp1252", newline="\r\n")
        new = register(d.script)
        print(f"{f.name} -> {d.script}.ssl / .msg ({len(d.nodes)} nodes)"
              + (" [registered in scripts.txt]" if new else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
