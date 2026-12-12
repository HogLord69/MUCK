#!/usr/bin/env python3
"""
dlg_edit.py - a character's dialogue file (mod/dialog_src/<name>.dlg, tools/dlg.py's format) as M.U.C.K.'s dialogue
editor sees it, and written back.

    python tools/dlg_edit.py read  FILE              # the conversation as JSON
    python tools/dlg_edit.py write FILE MODEL.json   # the conversation as the editor left it, written into FILE
    python tools/dlg_edit.py check                   # every .dlg read and written back: each comes out the same

What the editor edits is the conversation and the head: each node's NPC line, its mood and its voice, its options
(their words, where they go, their mood, an option for low Intelligence), new nodes and nodes taken out, and the
`head` line. Everything else in the file (barks, look and description, walking, kind, events, a node's own code and
routes, comments) is written back as it was, where it was; a node the editor did not change is written back line
for line. A file is checked by dlg.py before it is written.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dlg  # noqa: E402

TOP = {"script", "about", "include", "head", "trigger", "look", "desc", "lvar", "kind", "grudge", "barter_mod", "bark",
       "refuse", "walk", "on"}
INDENT = "  "


def _word(s: str) -> tuple[str, str]:
    if s.startswith("»"):
        return "say", s[1:].strip()
    if s.startswith("→"):
        return "opt", s[1:].strip()
    word, _, rest = s.partition(" ")
    return word, rest.strip()


def _option(word: str, rest: str) -> dict:
    mm = re.match(r"^(good|bad|neutral):\s*", rest)
    mood = mm.group(1) if mm and mm.group(1) != "neutral" else None
    rest = rest[mm.end():] if mm else rest
    m = dlg.OPT_RE.match(rest)
    if not m:
        raise dlg.DlgError(f"bad option (need text -> target): {rest!r}")
    return {"text": m.group("text"), "target": m.group("target"), "mood": mood, "cond": m.group("cond"),
            "act": (m.group("act") or "").strip(), "low": word == "low"}


def _blank_node(name: str) -> dict:
    return {"name": name, "say": None, "mood": None, "voice": None, "options": [], "routes": [], "code": False}


def read(path: Path) -> dict:
    """the file as items in order (top-level lines kept as they are, nodes by name) and each node's conversation"""
    text = path.read_bytes().decode("utf-8")           # as it is on disk: its own line endings
    lines = text.splitlines()
    items: list[dict] = []
    nodes: dict[str, dict] = {}
    node = None
    head = {"expr": "-1", "bg": "-1"}
    script = ""
    i = 0
    after_top = False                                      # a block or directive inside a node: what follows it stays
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        word, rest = _word(s) if s and not s.startswith("#") else ("", "")
        block = []
        if s.endswith("{") and word in ("on", "do"):      # a block, to its closing line
            j = i + 1
            while j < len(lines) and lines[j].strip() != "}":
                j += 1
            block = lines[i:j + 1]
        if word in TOP:
            if word == "head":
                parts = rest.split()
                head = {"expr": parts[0] if parts else "-1", "bg": parts[1] if len(parts) > 1 else "-1"}
            if word == "script":
                script = rest.lower()
            items.append({"top": block or [raw]})
            i += len(block) or 1
            after_top = node is not None
            continue
        if word == "node":
            after_top = False
            node = _blank_node(rest)
            node["raw"] = [raw]
            nodes[rest] = node
            items.append({"node": rest})
            i += 1
            continue
        if node is None or (after_top and not word):       # comments and blank lines outside a node's lines
            items.append({"top": [raw]})
            i += 1
            continue
        after_top = False
        node["raw"].extend(block or [raw])
        if word == "say":
            node["say"] = rest
            node.setdefault("_indent", raw[:len(raw) - len(raw.lstrip())])
        elif word == "mood":
            node["mood"] = rest
        elif word == "voice":
            node["voice"] = rest.lower()
        elif word in ("opt", "low"):
            node["options"].append(_option(word, rest))
            node.setdefault("_indent", raw[:len(raw) - len(raw.lstrip())])
        elif word == "goto":
            cm = dlg.COND_RE.match(rest)
            node["routes"].append([cm.group("cond"), cm.group("rest").strip()] if cm else [None, rest])
        elif word == "do":
            node["code"] = True
        i += len(block) or 1
    for n in nodes.values():
        n["_original"] = _conversation(n)
    return {"file": str(path), "script": script, "head": head, "items": items, "nodes": nodes,
            "nl": "\r\n" if "\r\n" in text else "\n", "final": text.endswith("\n")}


def _conversation(n: dict) -> str:
    return json.dumps([n.get("say"), n.get("mood"), n.get("voice"), n.get("options")], sort_keys=True)


def model(doc: dict) -> dict:
    """what the editor is given: the head, and the nodes in the file's order"""
    order = [it["node"] for it in doc["items"] if "node" in it]
    out = {"file": doc["file"], "script": doc["script"], "head": doc["head"],
           "nodes": [{k: v for k, v in doc["nodes"][n].items() if not k.startswith("_") and k != "raw"}
                     for n in order]}
    return json.loads(json.dumps(out))                     # a copy: editing it leaves the file's reading as it was


def option_line(o: dict) -> str:
    text = " ".join(str(o["text"]).split())
    mood = f"{o['mood']}: " if o.get("mood") in ("good", "bad") else ""
    cond = f"[{o['cond']}] " if o.get("cond") else ""
    act = f" {{ {o['act']} }}" if o.get("act") else ""
    return f"{'low' if o.get('low') else '→'} {mood}{cond}{text} -> {o['target']}{act}"


def node_lines(old: dict | None, new: dict) -> list[str]:
    """a node's lines: as they were when nothing of its conversation changed; else its own code and routes kept
    where they were, and its mood, voice, NPC line and options written after them"""
    if old is not None and old["_original"] == _conversation(new):
        return list(old["raw"])
    ind = (old or {}).get("_indent", INDENT)
    out = [f"node {new['name']}"]
    trailing = []
    if old is not None:
        body = old["raw"][1:]
        while body and not body[-1].strip():
            trailing.insert(0, body.pop())
        in_block = False
        for raw in body:
            s = raw.strip()
            if in_block:
                out.append(raw)
                in_block = s != "}"
                continue
            word, _ = _word(s) if s and not s.startswith("#") else ("", "")
            if word in ("say", "mood", "voice", "opt", "low"):
                continue
            out.append(raw)
            in_block = word == "do" and s.endswith("{")
    if new.get("mood") in dlg.MOODS:
        out.append(f"{ind}mood {new['mood']}")
    if new.get("voice"):
        out.append(f"{ind}voice {new['voice']}")
    if new.get("say") is not None:
        out.append(f"{ind}» {' '.join(str(new['say']).split())}")
    out += [f"{ind}{option_line(o)}" for o in new.get("options", [])]
    return out + (trailing or ([""] if old is None else []))


def write_text(doc: dict, edited: dict) -> str:
    """the file's text with the editor's conversation and head in it"""
    new_nodes = {n["name"]: n for n in edited["nodes"]}
    out: list[str] = []
    head = edited.get("head") or doc["head"]
    head_line = f"head {head['expr']}" + (f" {head['bg']}" if str(head.get("bg", "-1")) != "-1" else "")
    wrote_head = False
    for it in doc["items"]:
        if "top" in it:
            first = it["top"][0].strip()
            if _word(first)[0] == "head":
                if str(head["expr"]) != "-1" or str(head.get("bg", "-1")) != "-1":
                    out.append(head_line if head != doc["head"] else it["top"][0])
                wrote_head = True
                continue
            out.extend(it["top"])
            if _word(first)[0] == "script" and not wrote_head and head != doc["head"] and str(head["expr"]) != "-1":
                out.append(head_line)
                wrote_head = True
            continue
        name = it["node"]
        if name in new_nodes:
            out.extend(node_lines(doc["nodes"][name], new_nodes[name]))
    for n in edited["nodes"]:                              # new nodes at the end
        if n["name"] not in doc["nodes"]:
            if out and out[-1].strip():
                out.append("")
            out.extend(node_lines(None, n)[:-1])
    return doc["nl"].join(out) + (doc["nl"] if doc["final"] else "")


def new_file(script: str, name: str) -> str:
    """a dialogue file for someone who has none: who they are by the owner's rules (rule 26: a neutral person who
    holds a grudge), and a start the editor fills"""
    return (f"script {script}\n"
            f"about {name}'s conversation, begun in M.U.C.K.'s dialogue editor\n"
            "kind neutral\n"
            "grudge\n"
            "\n"
            "node start\n"
            "  » Yes?\n"
            "  → Goodbye. -> end\n")


def save(path: Path, edited: dict) -> str:
    """the editor's conversation written into the file, once dlg.py has read it whole; returns the text"""
    doc = read(path)
    text = write_text(doc, edited)
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / path.name
        probe.write_bytes(text.encode("utf-8"))
        dlg.compile_dlg(dlg.parse(probe))                 # a DlgError says what is wrong, and nothing is written
    path.write_bytes(text.encode("utf-8"))
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("read")
    p.add_argument("file", type=Path)
    p = sub.add_parser("write")
    p.add_argument("file", type=Path)
    p.add_argument("model", type=Path)
    sub.add_parser("check")
    a = ap.parse_args()
    if a.cmd == "read":
        print(json.dumps(model(read(a.file)), ensure_ascii=False, indent=1))
    elif a.cmd == "write":
        save(a.file, json.loads(a.model.read_text(encoding="utf-8")))
        print(f"wrote {a.file}")
    else:
        bad = 0
        files = sorted(dlg.SRC.glob("*.dlg"))
        for f in files:
            doc = read(f)
            same = write_text(doc, model(doc)).encode("utf-8") == f.read_bytes()
            if not same:
                bad += 1
                print(f"NOT THE SAME: {f.name}")
        print(f"{len(files) - bad} of {len(files)} dialogue files read and written back unchanged")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
