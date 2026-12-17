"""M.U.C.K.'s icon: the hog boy of the welcome screen (resources/images/vault-boy.svg), coloured in, on a yellow sunburst
in a dark frame.

    python packaging/icon/make_icon.py [--sheet PREVIEW.png]

Writes resources/gecko.ico (Explorer, the taskbar and the title bar; built into gecko.exe by resources/gecko.rc),
resources/icon.png and icon-full-size.png (1024 pixels: the About box, Linux) and resources/gecko.icns (macOS).
From 48 pixels up the icon shows him to the waist with his thumb up; below that his head alone, with thicker
lines, since a whole figure at 16 pixels is a smudge. Every size is drawn on its own, never one picture scaled.
Needs PySide6 (to draw the SVG), numpy, scipy and Pillow.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

REPO = Path(__file__).resolve().parents[2]
SVG = REPO / "resources" / "images" / "vault-boy.svg"
OUT = REPO / "resources"

W = 1600                                    # the drawing is rendered this wide; points below are on a 600-wide copy
K = W / 600
# The old Vault Boy's colour patches, still in the file but drawn nowhere near the hog: left out.
LEFTOVERS = ("path4024", "path4076", "path4078", "path4082", "path4118")

PINK, SNOUT, BLUE, YELLOW, WHITE = (241, 170, 160), (226, 128, 128), (40, 88, 168), (246, 196, 40), (250, 250, 240)
INK = (25, 20, 20)
# the deepest point inside each area of the drawing (on the 600-wide copy), and its colour
AREAS = [((407, 267), PINK, "head and ears"), ((333, 139), PINK, "quiff"), ((324, 270), SNOUT, "snout"),
         ((374, 312), WHITE, "right tusk"), ((286, 316), WHITE, "left tusk"),
         ((88, 289), PINK, "thumb"), ((63, 347), PINK, "finger"), ((69, 381), PINK, "finger"), ((69, 414), PINK, "finger"),
         ((147, 398), PINK, "wrist"), ((463, 591), PINK, "right hand"),
         ((309, 569), BLUE, "suit front"), ((392, 496), BLUE, "suit, right"), ((194, 399), BLUE, "left sleeve"),
         ((459, 489), BLUE, "right sleeve"), ((403, 634), YELLOW, "the suit's yellow band")]
BUST = (30, 112, 558, 668)                  # thumb, head and suit, on the 600-wide copy
HEAD = (205, 112, 470, 385)                 # the head alone

FRAME, RAY, RAY_DARK = (34, 34, 38), (247, 201, 72), (238, 172, 40)
# size: (what is shown, the drawing's line width in SVG units, rays round the sunburst, plain face)
SIZES = {256: ("bust", 2.6, 24, False), 128: ("bust", 3.2, 24, False), 96: ("bust", 3.6, 24, False),
         64: ("bust", 4.4, 20, False), 48: ("bust", 5.0, 16, False), 40: ("head", 4.4, 16, False),
         32: ("head", 4.8, 12, False), 24: ("head", 5.2, 12, True), 20: ("head", 5.6, 10, True), 16: ("head", 6.0, 8, True)}
DOTS = ("hogNostrilLeft", "hogNostrilRight", "hogEyeLeft")      # filled: their outline stays thin, or they swell into blobs
SNOUT_LINE = 0.7                                                # the snout's outline, against the rest
# Left out of a plain face (24 pixels and less), where they would only darken the snout and the cheeks.
PLAIN = ("hogGrin", "hogTuskLeft", "hogTuskRight", "hogBrowLeft", "hogBrowRight", "hogEarInnerLeft", "hogEarInnerRight")


def svg_text(stroke: float, plain: bool = False) -> str:
    t = SVG.read_text(encoding="utf-8")
    for pid in LEFTOVERS + (PLAIN if plain else ()):
        t, n = re.subn(r'<(path|ellipse)\b[^>]*\bid="%s"[^>]*>' % pid, "", t, flags=re.S)
        assert n == 1, f"{pid} is not in {SVG.name} once"

    def width(m: re.Match) -> str:
        tag = m.group(0)
        pid = re.search(r'\bid="([^"]*)"', tag)
        pid = pid.group(1) if pid else ""
        w = 0.6 + 0.25 * (stroke - 2.6) if pid in DOTS else stroke * SNOUT_LINE if pid == "hogSnout" else stroke
        return re.sub(r"stroke-width:[0-9.]+px", f"stroke-width:{w:.2f}px", tag)

    t, n = re.subn(r"<(path|ellipse)\b[^>]*>", width, t, flags=re.S)
    assert n > 12 and t.count("stroke-width:") > 12, "the drawing's line widths were not found"
    return t


def render(stroke: float, plain: bool = False) -> np.ndarray:
    """The drawing's lines as an alpha mask, W wide."""
    from PySide6.QtCore import QByteArray, QRectF
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    r = QSvgRenderer(QByteArray(svg_text(stroke, plain).encode("utf-8")))
    vb = r.viewBoxF()
    h = int(W * vb.height() / vb.width())
    img = QImage(W, h, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, W, h))
    p.end()
    return np.frombuffer(img.constBits(), np.uint8).reshape(h, W, 4)[:, :, 3].copy()


def colours(plain: bool = False) -> np.ndarray:
    """Each area of the drawing filled with its colour, the fill carried on under the lines (RGBA). A plain face
    has no tusks, so their areas are the head's pink."""
    line = render(2.6) > 100
    lab, n = ndimage.label(~line)
    outside = lab[0, 0]
    fill = np.zeros(line.shape + (4,), np.uint8)
    done = set()
    for (x, y), c, name in AREAS:
        i = lab[int(y * K), int(x * K)]
        assert i not in (0, outside), f"the point for {name} is not inside an area"
        fill[lab == i] = (PINK if plain and "tusk" in name else c) + (255,)
        done.add(i)
    sizes = ndimage.sum(np.ones_like(lab), lab, range(n + 1))
    left = [i for i in range(1, n + 1) if i != outside and i not in done and sizes[i] > 40 * K * K]
    assert not left, f"{len(left)} areas of the drawing have no colour"
    # under each line, the colour of the nearest area (or nothing, at the outline's outer edge)
    _, (iy, ix) = ndimage.distance_transform_edt(line, return_indices=True)
    return fill[iy, ix]


def figure(fill: np.ndarray, stroke: float, box: tuple[int, int, int, int], plain: bool = False) -> Image.Image:
    ink = render(stroke, plain)
    rgba = np.zeros_like(fill)
    rgba[:, :, :3] = INK
    rgba[:, :, 3] = ink
    im = Image.alpha_composite(Image.fromarray(fill), Image.fromarray(rgba))
    x0, y0, x1, y1 = box
    return im.crop((int(x0 * K), int(y0 * K), int(x1 * K), int(y1 * K)))


def icon(size: int, pic: Image.Image, rays: int) -> Image.Image:
    """Drawn at 1024 and brought down to size; the frame never thinner than about a pixel."""
    n = 1024
    t = max(40, round(1.15 * n / size))                    # the frame's width
    radius = round(n * 0.18)
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, n - 1, n - 1), radius, fill=FRAME + (255,))
    sun = Image.new("RGBA", (n, n), RAY + (255,))
    d = ImageDraw.Draw(sun)
    cx, cy, far = n * 0.55, n * 0.42, n * 2
    for i in range(0, 2 * rays, 2):
        a0, a1 = math.pi * i / rays, math.pi * (i + 1) / rays
        d.polygon([(cx, cy), (cx + far * math.cos(a0), cy + far * math.sin(a0)), (cx + far * math.cos(a1), cy + far * math.sin(a1))],
                  fill=RAY_DARK + (255,))
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle((t, t, n - 1 - t, n - 1 - t), max(8, radius - t), fill=255)
    im.paste(sun, (0, 0), mask)
    p = pic.copy()
    if p.width / p.height > 1.0:                           # the bust: from the frame's inside, standing on its bottom
        room = (n - 2 * t - 40, n - t - 70)
    else:                                                  # the head: as large as fits
        room = (n - 2 * t - 30, n - 2 * t - 30)
    p.thumbnail(room, Image.LANCZOS)
    x = (n - p.width) // 2
    y = n - t - p.height if p.width / p.height > 1.0 else (n - p.height) // 2 + 10
    layer = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    layer.alpha_composite(p, (x, max(0, y)))
    # the figure stays inside the frame's rounded corners
    inner = Image.new("L", (n, n), 0)
    ImageDraw.Draw(inner).rounded_rectangle((t, t, n - 1 - t, n - 1 - t), max(8, radius - t), fill=255)
    layer.putalpha(Image.fromarray(np.minimum(np.array(layer.split()[3]), np.array(inner))))
    im.alpha_composite(layer)
    out = im.resize((size, size), Image.LANCZOS)
    if size <= 48:
        out = out.filter(ImageFilter.UnsharpMask(radius=0.6, percent=60, threshold=0))
    return out


def sheet(images: dict[int, Image.Image], path: Path) -> None:
    order = sorted(images, reverse=True)
    width = 40 + sum(s + 20 for s in order)
    out = Image.new("RGBA", (width, 2 * 300 + 40), (243, 243, 243, 255))
    dark = Image.new("RGBA", (width, 300), (32, 32, 32, 255))
    out.alpha_composite(dark, (0, 300))
    x = 20
    for s in order:
        out.alpha_composite(images[s], (x, 20))
        out.alpha_composite(images[s], (x, 320))
        x += s + 20
    zoom = [s for s in order if s <= 48]
    strip = Image.new("RGBA", (40 + sum(s * 4 + 20 for s in zoom), 48 * 4 + 40), (243, 243, 243, 255))
    x = 20
    for s in zoom:
        strip.alpha_composite(images[s].resize((s * 4, s * 4), Image.NEAREST), (x, 20))
        x += s * 4 + 20
    full = Image.new("RGBA", (max(out.width, strip.width), out.height + strip.height), (243, 243, 243, 255))
    full.alpha_composite(out, (0, 0))
    full.alpha_composite(strip, (0, out.height))
    full.save(path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sheet", type=Path, help="also draw every size side by side, light and dark, into this PNG")
    ap.add_argument("--dry-run", action="store_true", help="draw, but write nothing into resources/")
    a = ap.parse_args()
    fills = {False: colours(), True: colours(plain=True)}
    figs: dict[tuple[str, float, bool], Image.Image] = {}
    images: dict[int, Image.Image] = {}
    for size, (shown, stroke, rays, plain) in SIZES.items():
        key = (shown, stroke, plain)
        if key not in figs:
            figs[key] = figure(fills[plain], stroke, BUST if shown == "bust" else HEAD, plain)
        images[size] = icon(size, figs[key], rays)
    big = icon(1024, figs[("bust", 2.6, False)], 24)
    if a.sheet:
        sheet(images, a.sheet)
        print(f"sheet: {a.sheet}")
    if a.dry_run:
        return 0
    order = sorted(images, reverse=True)
    images[256].save(OUT / "gecko.ico", format="ICO", sizes=[(s, s) for s in order],
                     append_images=[images[s] for s in order[1:]])
    big.save(OUT / "icon.png")
    big.save(OUT / "icon-full-size.png")
    icns = {**images, 512: icon(512, figs[("bust", 2.6, False)], 24), 1024: big}
    icns[1024].save(OUT / "gecko.icns", format="ICNS",
                    append_images=[icns[s] for s in (512, 256, 128, 64, 32, 16)])
    check = Image.open(OUT / "gecko.ico")
    got = sorted(check.info["sizes"])
    assert got == sorted((s, s) for s in order), got
    print("gecko.ico:", ", ".join(str(s[0]) for s in sorted(got, reverse=True)))
    print("icon.png, icon-full-size.png: 1024;  gecko.icns: 1024 to 16")
    return 0


if __name__ == "__main__":
    sys.exit(main())
