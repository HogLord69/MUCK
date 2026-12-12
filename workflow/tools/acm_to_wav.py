#!/usr/bin/env python3
"""
acm_to_wav.py - decode a game ACM (music, speech, sound) to a 16-bit WAV with the engine's own decoder.

    python tools/acm_to_wav.py in.acm out.wav
    python tools/acm_to_wav.py "F:\\GOG Games\\Fallout 2\\data\\sound\\music\\07desert.acm" build/sound/07desert.wav

ffmpeg's Interplay ACM decoder fails on most of Fallout 2's music. This compiles acm_to_wav.cc with the CE
engine's sound_decoder.cc (reference/fallout2-ce-f2ce/src) the first time it runs, into build/acm_to_wav/,
and decodes with that, so a track comes out as the game plays it. Only reads the ACM. Where the decoder comes
built (tools/acm_to_wav/acm_to_wav.exe, as M.U.C.K.'s download carries it, with the CE engine's licence), that
one is used and nothing is compiled.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "reference" / "fallout2-ce-f2ce" / "src"
GXX = ROOT / "tools" / "w64devkit" / "bin" / "g++.exe"
EXE = ROOT / "build" / "acm_to_wav" / "acm_to_wav.exe"
PREBUILT = ROOT / "tools" / "acm_to_wav" / "acm_to_wav.exe"


def build() -> Path:
    if PREBUILT.is_file():
        return PREBUILT
    here = ROOT / "tools" / "acm_to_wav.cc"
    if not (GXX.is_file() and (SRC / "sound_decoder.cc").is_file()):
        raise SystemExit(f"No ACM decoder: neither {PREBUILT} nor a compiler and the CE engine's source to make one")
    if EXE.exists() and EXE.stat().st_mtime > here.stat().st_mtime:
        return EXE
    EXE.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(GXX), "-O2", "-std=c++17", "-I", str(SRC), str(here), str(SRC / "sound_decoder.cc"),
                    "-o", str(EXE), "-static"], check=True,
                   env={**os.environ, "PATH": str(GXX.parent) + os.pathsep + os.environ.get("PATH", "")})
    return EXE


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit(__doc__.split("\n\n")[1])
    out = Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.run([str(build()), sys.argv[1], str(out)]).returncode


if __name__ == "__main__":
    sys.exit(main())
