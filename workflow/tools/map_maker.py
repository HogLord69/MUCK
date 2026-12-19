#!/usr/bin/env python3
"""
map_maker.py - Fallout Map Maker: a window that turns a picture of a map into a Fallout-style world map, painted
the way the mod's own worldmap is (tools/mapstyle.py paint_map).

    python tools/map_maker.py                                   # the window
    python tools/map_maker.py --picture MAP.png --out OUT.png   # no window: paint one picture with the defaults
                              [--project FILE.json] [--tiles DIR] [--circles] [--fallout2 DIR] [--sonora DIR]

It stands on its own: this file, mapstyle.py and gamefiles.py, with numpy, scipy and Pillow, and no game files of
anyone's in them. tools/map_maker_repo.py makes the folder that is given away from these three.

A picture has no heights in it, so the ground is read from the picture itself: blue is water, and the share of the
land you ask for becomes hills, taken from where the picture is rougher, darker or lighter (your choice). The hills
follow the picture's own detail. The coast is Fallout 1's (the country by the water dark, reaching further inland in
some places than others, murky shallows) and towns spread into the wasteland (a ragged edge, smaller ruins past it,
roads running out); a checkbox and a slider turn them down. Towns, craters, burns, meteor pits and the game's place circles are set by clicking.
Green in the picture can be read as forest, painted as thick woods, living green or dead and grey.

The rest is brushed on, and every stroke is kept in the project, undone with Ctrl+Z and rubbed out, everything or one kind:
  Shape    hills raised or flattened, water laid or drained (the ground is painted again), and roads and rivers drawn
  Foliage  thick woods, dead trees, dry scrub, dead grass, burnt woods and dead orchards, the trees and scrub keeping to
           the draws and the foot of the hills, none on water, on a road or in a town. A stroke takes the place of the
           foliage it is brushed over, or mixes with it; what a rubbed-out kind covered shows again. Or the map fills
           itself, more or less, and is brushed and rubbed out from there
  Colour   a brush that tints what is there, other kinds of ground (red earth, salt, dunes, mud, ash, glowing ground),
           and a look for the whole map
The painted ground is kept, so a stroke that needs no new ground shows a second or two after it is made.

With no game on the computer it paints everything itself and saves a full-colour picture. Two folders, each
optional, add the real thing (the window asks for them; they are remembered in ~/.fallout_map_maker.json):

  Fallout 2          the game's own 256 colours (so the picture is exactly what the game can show, and the game's
                     worldmap tiles can be written: WRLDMP00.FRM onward, 350x300 each), its place circles and its
                     lettering, drawn as the game draws them (or as Fallout 1's map has them)
  Fallout: Sonora    Sonora's own art set into the map (its ruined towns, its crater, its surface grain, its sea
                     with pale green shallows) and the land's colours taken to Sonora's, so the map looks like
                     Sonora's. That art is Sonora's authors': it is read from your own copy and never shipped here,
                     and a map made with it carries their work.

Inside the mod's project both are found by themselves (base/ and the Sonora install in tools/sources.json).
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamefiles as G                 # noqa: E402
import mapstyle as S                  # noqa: E402

VERSION = "1.2"
# what comes built into the program that is given away (tools/map_maker_repo.py puts it beside this file, and
# PyInstaller inside the .exe): Sonora's world map, with its authors' leave and to their credit, and Fallout 2's
# 256 colours. Inside the mod's project there is no such folder and the project's own games are used.
BUILT_IN = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "mapmaker_data"
SONORA_CREDIT = ('Fallout: Sonora (2020-2021) by Alexander "BLACK DESIGNER" Poshelyuzhin and Alexander "Red888guns" '
                 "Berezin and their team")
TILE_W, TILE_H = S.TILE_W, S.TILE_H
CONFIG = Path.home() / ".fallout_map_maker.json"
HILLS_FROM = ("Rougher and darker", "Rougher", "Darker", "Lighter")
TOWN_SIZES = {"A few buildings": 5, "Small town": 11, "Town": 20, "Large town": 30, "City": 60}
CIRCLE_SIZES = ("Small", "Medium", "Large")
CIRCLE_RADIUS = {"Small": 6, "Medium": 12, "Large": 24}
CIRCLE_LOOKS = {"fallout2": "Fallout 2's", "fallout1": "Fallout 1's"}
KINDS = ("town", "crater", "burn", "pit", "circle")
DEFAULTS = dict(across=4, down=3, hills_from=HILLS_FROM[0], hills_cover=0.40, hills_soft=0.15, follow=0.6,
                water=True, water_sens=0.5, pale_lift=0.0, tones=0.85, seed=11, grid=True, sonora=True,
                draws=False, dark_coast=True, sprawl=1.0, gather=True, forest=False, forest_sens=0.5, woods_green=True,
                fill=False, fill_much=0.5, look="", look_much=1.0, circles="fallout2")
QUICK = ("gather", "woods_green", "fill", "fill_much", "look", "look_much", "circles")        # settings that need no new ground
# a brush's radius in the map's pixels, how thick it lays foliage, how strongly colour, how high it raises hills; a line's
# width, and how whole a road still is
BRUSH = dict(size=24, thick=0.7, strong=0.7, high=0.8, width=4, whole=0.7)
BRUSH_SIZES, LINE_WIDTHS = (4, 120), (1, 16)
ZOOMS = (0.25, 0.33, 0.5, 0.67, 0.8, 1, 2, 3, 4, 6, 8)      # whole steps from 1 on, so every pixel is as big as the next
EVERYTHING = "Everything"                 # what a rub-out takes away, or one kind's name
COLOURS = {"tint": "Colour", **S.GROUNDS}
# everything set and brushed by hand, as the project keeps it, and the kinds of stroke each list holds
WORK = {"places": KINDS, "foliage": S.FOLIAGE, "colours": COLOURS, "lines": S.LINES, "shaping": S.SHAPES}
# colours ready for the colour brush: rust, ochre, bone, ash, olive, sick green, cold blue, violet
TINTS = ((132, 72, 44), (176, 130, 62), (204, 190, 160), (52, 50, 50), (86, 88, 48), (96, 132, 48), (78, 102, 134), (104, 74, 108))


# ---------------------------------------------------------------- the user's own game files

def found_folders() -> dict:
    """The folders remembered from last time; inside the mod's project, its own."""
    out = {}
    root = Path(__file__).resolve().parent.parent
    if (root / "base" / "master.dat").is_file():
        out["fallout2"] = str(root / "base")
    try:
        out["sonora"] = json.loads((root / "tools" / "sources.json").read_text(encoding="utf-8"))["sonora"]["path"]
    except (OSError, KeyError, ValueError, TypeError):
        pass
    try:
        out.update({k: v for k, v in json.loads(CONFIG.read_text(encoding="utf-8")).items() if v})
    except (OSError, ValueError):
        pass
    return out


class Game:
    """What the user's own installs give, or what is built in: Fallout 2's colours, circles and lettering; Sonora's world
    map."""

    def __init__(self, fallout2: str | None = None, sonora: str | None = None, built_in: bool = True):
        self.fallout2 = self.sonora = ""
        self.pal = self.colours = self.circles = self.font = None
        self._sonora_folder = None
        self._sonora_src = None
        self._sonora_picture = None
        self.built_in_colours = self.built_in_sonora = False
        if built_in:
            try:
                files = json.loads((BUILT_IN / "fallout2_worldmap.json").read_text(encoding="utf-8"))
                self.take_fallout2(lambda name: base64.b64decode(files[name.lower()]))
                self.built_in_colours = True
            except (OSError, ValueError, KeyError):
                self.pal = self.colours = None
            if (BUILT_IN / "sonora_worldmap.png").is_file():
                self._sonora_picture = BUILT_IN / "sonora_worldmap.png"
                self.sonora, self.built_in_sonora = "built in", True
        if fallout2:
            self.set_fallout2(fallout2)
        if sonora:
            self.set_sonora(sonora)

    def set_fallout2(self, path: str) -> str:
        """Take a Fallout 2 folder; says what went wrong, or nothing."""
        try:
            self.take_fallout2(G.GameFolder(path).read)
        except (OSError, KeyError, ValueError) as e:
            return f"No Fallout 2 in that folder ({e})."
        self.fallout2 = str(path)
        return ""

    def take_fallout2(self, read) -> None:
        """Its colours, and its circles and lettering; from a game that has no such art, those there were before."""
        blob = read("color.pal")
        self.pal, self.colours = S.palette_rgb(blob), G.Colours(blob)
        try:
            circles = {n: G.frm_first_frame(read(f"art\\intrface\\wrldspr{i}.frm"))[2] for i, n in enumerate(CIRCLE_SIZES)}
            self.font, self.circles = G.Font(read("font1.aaf")), circles
        except (OSError, KeyError, ValueError, IndexError):
            pass

    def set_sonora(self, path: str) -> str:
        try:
            g = G.GameFolder(path)
            if not (g.has("art\\intrface\\wrldmp23.frm") and g.has("color.pal")):
                return "That folder has no Fallout: Sonora world map in it."
        except OSError as e:
            return f"That folder could not be read ({e})."
        self.sonora, self._sonora_folder, self._sonora_src, self.built_in_sonora = str(path), g, None, False
        return ""

    @property
    def sonora_src(self):
        """Sonora's world map, read the first time it is wanted."""
        if self._sonora_src is None and self._sonora_folder is not None:
            self._sonora_src = S.sonora_rgb(self._sonora_folder.read)
        elif self._sonora_src is None and self._sonora_picture is not None:
            self._sonora_src = S.sonora_from_picture(np.asarray(Image.open(self._sonora_picture).convert("RGB")))
        return self._sonora_src

    def remember(self) -> None:
        try:
            CONFIG.write_text(json.dumps(dict(fallout2=self.fallout2, sonora="" if self.built_in_sonora else self.sonora),
                                         indent=1), encoding="utf-8")
        except OSError:
            pass


# ---------------------------------------------------------------- the ground, read from a picture

def fit(src: Image.Image, w: int, h: int) -> Image.Image:
    """The picture at w x h, its middle kept: cut to the shape first, never squashed."""
    sw, sh = src.size
    if sw * h > sh * w:
        nw = max(int(round(sh * w / h)), 1)
        box = ((sw - nw) // 2, 0, (sw - nw) // 2 + nw, sh)
    else:
        nh = max(int(round(sw * h / w)), 1)
        box = (0, (sh - nh) // 2, sw, (sh - nh) // 2 + nh)
    return src.convert("RGB").crop(box).resize((w, h), Image.LANCZOS)


def terrain_from_picture(src: Image.Image, s: dict, shaping=()) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(heights in metres, hills 0..1, water) for a picture, by the settings, then shaped by hand (mapstyle.shape_ground)."""
    w, h = s["across"] * TILE_W, s["down"] * TILE_H
    a = np.asarray(fit(src, w, h)).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = a.mean(2)
    water = np.zeros((h, w), bool)
    if s["water"]:
        blue = ndi.gaussian_filter((b - np.maximum(r, g * 0.92)) / (lum + 30.0), 1.5)
        water = ndi.binary_opening(blue > 0.22 - 0.18 * s["water_sens"], np.ones((3, 3)))
        lab, n = ndi.label(water)
        if n:
            sizes = ndi.sum(water, lab, range(1, n + 1))
            water = np.isin(lab, 1 + np.nonzero(sizes >= 80)[0])
            water = ndi.gaussian_filter(water.astype(float), 2.0) > 0.5       # a shore, not a row of pixels
    land = ~water
    if not land.any():
        land = np.ones((h, w), bool)

    def norm(v):
        lo, hi = np.percentile(v[land], [5, 95])
        return np.clip((v - lo) / (hi - lo + 1e-6), 0, 1)

    soft = ndi.gaussian_filter(lum, 1.5)
    dark = 1 - norm(ndi.gaussian_filter(lum, 3))
    rough = norm(ndi.gaussian_filter(np.sqrt(np.maximum(ndi.uniform_filter(soft ** 2, 9)
                                                        - ndi.uniform_filter(soft, 9) ** 2, 0)), 4))
    measure = {"Rougher and darker": 0.6 * rough + 0.4 * dark, "Rougher": rough, "Darker": dark,
               "Lighter": 1 - dark}[s["hills_from"]]
    # where the picture gives no reason to choose (a flat colour), soft noise does, so the share asked for is
    # made up of whole hills and not a half-hill haze over everything
    tie = ndi.gaussian_filter(np.random.default_rng(int(s["seed"])).standard_normal((h, w)), 18)
    measure = measure + 0.03 * tie / (np.abs(tie).max() + 1e-9)
    cover = float(np.clip(s["hills_cover"], 0.0, 1.0))
    if cover <= 0:
        m = np.zeros((h, w))
    else:
        thr = np.quantile(measure[land], 1 - cover)           # that share of the land is hills
        m = S.smoothstep(thr - s["hills_soft"], thr + s["hills_soft"] + 1e-6, measure)
    m[water] = 0
    m, water, still = S.shape_ground(m, water, shaping, seed=int(s["seed"]))
    m = ndi.gaussian_filter(m, 2.0)
    detail = (soft - ndi.gaussian_filter(lum, 14)) * (1 - still)                  # the picture's own ridges and hollows
    z = 110.0 * ndi.gaussian_filter(m, 10) + s["follow"] * 2.2 * detail * (0.25 + 0.75 * m)
    z[water] = 0
    return z, m, water


def forest_from_picture(src: Image.Image, s: dict, water: np.ndarray) -> np.ndarray:
    """Where the picture is forest, 0..1: green, and darker than fields are, as woods look from above."""
    w, h = s["across"] * TILE_W, s["down"] * TILE_H
    a = np.asarray(fit(src, w, h)).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = a.mean(2)
    green = ndi.gaussian_filter((g - np.maximum(r, b)) / (lum + 30.0), 1.5) * S.smoothstep(150.0, 95.0, ndi.gaussian_filter(lum, 1.5))
    thr = 0.13 - 0.1 * float(s["forest_sens"])
    f = S.smoothstep(thr - 0.03, thr + 0.05, green)
    f = ndi.binary_opening(f > 0.5, np.ones((2, 2))) * f      # no single green pixels
    f[water] = 0
    return ndi.gaussian_filter(f, 1.0)


# ---------------------------------------------------------------- the map painted

def render(src: Image.Image, s: dict, places: list[dict], game: Game, foliage=(), colours=(), lines=(),
           shaping=()) -> tuple[np.ndarray, np.ndarray | None]:
    """The map: (RGB, the same as indices into Fallout 2's colours or None without them),
    (down * 300) x (across * 350)."""
    return finish_map(paint_ground(src, s, places, game, shaping), s, foliage, game, colours, lines)


def clean_strokes(strokes, kinds=S.FOLIAGE) -> list[dict]:
    """A project's strokes of these kinds that can be painted; anything else is left out. Foliage saved before strokes
    could take the place of what is there ("over") mixes with it, as it did."""
    out = []
    for st in strokes or []:
        try:
            pts = [[float(x), float(y)] for x, y in st.get("points", [])]
            if (st["kind"] != "rub" and st["kind"] not in kinds) or (st.get("only") and st["only"] not in kinds):
                continue
            one = dict(kind=st["kind"], size=float(st.get("size", 20)), thick=float(st.get("thick", 0.7)), points=pts)
            if st["kind"] == "rub":
                one["only"] = st.get("only") or ""
                if st.get("all"):
                    one["all"] = True
            elif kinds is S.FOLIAGE:
                one["over"] = bool(st.get("over", False))
            elif st["kind"] == "tint":
                r, g, b = (int(min(max(float(v), 0), 255)) for v in st["colour"])
                one.update(colour=[r, g, b], water=bool(st.get("water", False)))
            if pts or one.get("all"):
                out.append(one)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return out


def finish_map(ground: dict, s: dict, foliage, game: Game, colours=(), lines=()) -> tuple[np.ndarray, np.ndarray | None]:
    """The painted ground with everything brushed on it, the map's look, the grid and the game's colours: quick, so a
    stroke shows at once. From the ground up: its own kinds, roads and rivers, foliage, the colour brush."""
    s = {**DEFAULTS, **s}
    seed, water, towns = ground["seed"], ground["water"], ground["towns"]
    colours, lines = clean_strokes(colours, COLOURS), clean_strokes(lines, S.LINES)
    of = json.dumps([[st for st in colours if st["kind"] != "tint"], lines])
    if ground.get("below", ("",))[0] != of:                   # kept for the next stroke, which is most often foliage
        img = S.paint_grounds(ground["img"], colours, seed=seed, water=water, towns=towns)
        ground["below"] = of, S.paint_lines(img, lines, seed=seed, water=water, towns=towns)
    img, bare, damp = ground["below"][1]
    img = S.paint_foliage(img, clean_strokes(foliage), seed=seed, hills=ground["hills"], water=water, acc=ground["acc"],
                          towns=towns, gather=bool(s["gather"]), forest=ground.get("forest"), green=bool(s["woods_green"]),
                          bare=bare, damp=damp, hollow=ground.get("hollow"), fill=float(s["fill_much"]) if s["fill"] else 0.0)
    img = S.paint_tints(img, colours, seed=seed, water=water)
    img = S.paint_look(img, s["look"], float(s["look_much"]))
    if ground["grid"]:
        img = S.grid_lines(np.array(img, float, copy=True))
    if game.pal is None:
        return np.clip(img, 0, 255).astype(np.uint8), None
    idx = S.quantise(img, game.pal)
    return game.pal[idx], idx


def paint_ground(src: Image.Image, s: dict, places: list[dict], game: Game, shaping=()) -> dict:
    """The ground painted with its places, as float RGB with no grid, and what the brushes need to know of it."""
    shaping = clean_strokes(shaping, S.SHAPES)
    z, m, water = terrain_from_picture(src, s, shaping)
    h, w = z.shape
    towns, burns, pits = [], [], []
    for i, p in enumerate(places):
        x, y = int(round(p["x"] * w)), int(round(p["y"] * h))
        if p["kind"] == "town":
            towns.append((x, y, int(p.get("size", 20))))
        elif p["kind"] == "crater":
            burns.append((x, y, 42, 46, True, bool(i % 2)))
        elif p["kind"] == "burn":
            burns.append((x, y, 20, 12, False, False))
        elif p["kind"] == "pit":
            pits.append((x, y))
    acc = S.flow_accumulation(ndi.gaussian_filter(z, 2.0)) if s["draws"] else None
    common = dict(seed=int(s["seed"]), hills=m, water=water, towns=towns, burns=burns, pits=pits, grid=False,
                  coast="dark" if s["dark_coast"] else "pale", sprawl=float(s["sprawl"]))
    sonora_src = game.sonora_src if s["sonora"] else None
    if sonora_src is not None:                                # Sonora's sea and colours with its art
        img = S.paint_map(z, acc, sonora_src=sonora_src, sea=True, tones=float(s["tones"]), pale_lift=0.0,
                          late_lift=float(s["pale_lift"]), **common)
    else:
        img = S.paint_map(z, acc, sonora_src=None, pale_lift=float(s["pale_lift"]), **common)
    forest = forest_from_picture(src, s, water) if s.get("forest") else None
    hollow = np.clip((ndi.gaussian_filter(z, 7) - ndi.gaussian_filter(z, 1.2)) / 10.0, 0, 1)
    return dict(img=img, hills=m, water=water, acc=acc, towns=towns, seed=int(s["seed"]), grid=bool(s["grid"]), forest=forest,
                hollow=hollow, shaping=shaping)


def nearest_colours(rgb: np.ndarray, pal: np.ndarray) -> np.ndarray:
    """Each pixel's nearest of the game's colours 1..228, with no dithering: a map in them already comes back as it is."""
    flat, back = np.unique(rgb.reshape(-1, 3), axis=0, return_inverse=True)
    far = ((flat[:, None].astype(int) - pal[None, 1:229].astype(int)) ** 2).sum(-1)
    return (1 + far.argmin(1)).astype(np.uint8)[back.reshape(-1)].reshape(rgb.shape[:2])


def fallout1_circle(img: np.ndarray, size: int) -> np.ndarray:
    """Fallout 1's circle on a square of the picture (float RGB), `size` wide and in its middle. Fallout 1 has no circle
    of its own to lay on the map: they are painted on its worldmap.frm, 48 wide, a thin dark green ring round a faint
    tint. These are measured off the twelve of them, from the ground on both sides of the ring."""
    n = img.shape[0]
    yy, xx = np.mgrid[0:n, 0:n] - (n - 1) / 2.0
    r, d = size / 2.0 - 1.5, np.hypot(xx, yy)
    tint, ring = 0.25 * np.clip(r - d + 0.5, 0, 1), 0.85 * np.clip(1.25 - np.abs(d - r), 0, 1)
    img = S.mix(img, np.broadcast_to(np.array([52.0, 156, 16]), img.shape), tint)
    return S.mix(img, np.broadcast_to(np.array([8.0, 156, 10]), img.shape), ring)


def write_name(out: np.ndarray, name: str, middle: int, top: int, game: Game, look: str) -> None:
    """A place's name written on a picture (changed in place) as the game writes it, its middle and its top there."""
    c, x, width = game.colours, middle - game.font.width(name) // 2, game.font.width(name)
    x0, x1 = max(x, 0), min(x + width + 1, out.shape[1])
    y0, y1 = max(top, 0), min(top + game.font.max_h + 1, out.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    here = out[y0:y1, x0:x1]
    idx = nearest_colours(here, game.pal)
    was = idx.copy()
    if look == "fallout1":                                    # its shadow
        game.font.draw(idx, name, x - x0 + 1, top - y0 + 1, c.mixed(c.table[0]))
    game.font.draw(idx, name, x - x0, top - y0, c.mixed(c.table[G.GREEN]))
    here[idx != was] = game.pal[idx[idx != was]]


def with_circles(rgb: np.ndarray, places: list[dict], game: Game, look: str = "fallout2", names: bool = True) -> np.ndarray:
    """The picture with the places' circles and names, drawn as the game draws them: in its own colours, with its own
    circles and lettering. Fallout 2's name is a pixel under its circle, with no shadow (fallout2.exe, 0x4C3FA8).
    `look` "fallout1": the circles painted on Fallout 1's map, and its lettering, which has a shadow. With nothing of
    Fallout 2's at hand at all, plain ones."""
    marks = [p for p in places if p["kind"] == "circle"]
    if not marks:
        return rgb
    H, W = rgb.shape[:2]
    if game.circles is not None and game.font is not None:
        out = np.array(rgb, np.uint8, copy=True)
        for p in marks:
            art = game.circles[p.get("size", "Large")]
            ch, cw = art.shape
            x, y = int(round(p["x"] * W)) - cw // 2, int(round(p["y"] * H)) - ch // 2
            x0, x1, y0, y1 = max(x, 0), min(x + cw, W), max(y, 0), min(y + ch, H)
            if x1 > x0 and y1 > y0:
                here = out[y0:y1, x0:x1]
                if look == "fallout1":                        # the ground is dithered already, so each pixel by itself
                    whole = np.pad(here, ((y0 - y, y + ch - y1), (x0 - x, x + cw - x1), (0, 0)), mode="edge").astype(float)
                    drawn = np.clip(fallout1_circle(whole, cw), 0, 255).astype(np.uint8)[y0 - y:y1 - y, x0 - x:x1 - x]
                    inside = (np.hypot(*(np.mgrid[0:ch, 0:cw] - (cw - 1) / 2.0)) <= cw / 2.0)[y0 - y:y1 - y, x0 - x:x1 - x]
                    here[inside] = game.pal[nearest_colours(drawn, game.pal)][inside]
                else:
                    idx = nearest_colours(here, game.pal)
                    was = idx.copy()
                    game.colours.circle(idx, art, x - x0, y - y0)
                    here[idx != was] = game.pal[idx[idx != was]]
            if names and p.get("name"):
                write_name(out, p["name"], x + cw // 2, y + ch + 1, game, look)
        return out
    im = Image.fromarray(rgb).convert("RGBA")
    over = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(over)
    for p in marks:
        r = CIRCLE_RADIUS[p.get("size", "Large")]
        x, y = p["x"] * W, p["y"] * H
        dr.ellipse([x - r, y - r, x + r, y + r], fill=(0, 255, 0, 70), outline=(40, 255, 40, 230), width=2)
        name = p.get("name", "")
        if name:
            tw = dr.textlength(name)
            dr.text((x - tw / 2 + 1, y + r + 4), name, fill=(0, 0, 0, 255))
            dr.text((x - tw / 2, y + r + 3), name, fill=(40, 255, 40, 255))
    return np.asarray(Image.alpha_composite(im, over).convert("RGB"))


def write_tiles(idx: np.ndarray, folder: Path) -> int:
    """The game's worldmap tiles for the map, WRLDMP00.FRM onward, row by row."""
    across, down = idx.shape[1] // TILE_W, idx.shape[0] // TILE_H
    folder.mkdir(parents=True, exist_ok=True)
    for t in range(across * down):
        ty, tx = (t // across) * TILE_H, (t % across) * TILE_W
        (folder / f"WRLDMP{t:02d}.FRM").write_bytes(S.tile_bytes(idx[ty:ty + TILE_H, tx:tx + TILE_W]))
    return across * down


def tiles_for(src: Image.Image, across: int = 4) -> tuple[int, int]:
    """A whole number of tiles down that keeps the picture's shape, for that many across."""
    w, h = src.size
    return across, int(np.clip(round(across * TILE_W * h / (w * TILE_H)), 1, 8))


# ---------------------------------------------------------------- the window

def in_the_ground(places) -> list[dict]:
    """The places that are painted into the ground: all but the circles, which are drawn on top."""
    return [p for p in places if p["kind"] != "circle"]


class App:
    def __init__(self, root, hidden: bool = False, game: Game | None = None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk, self.root = tk, ttk, root
        root.title(f"Fallout Map Maker {VERSION}")
        if game is None:
            f = found_folders()
            game = Game(f.get("fallout2"), f.get("sonora"))
        self.game = game
        self.src: Image.Image | None = None
        self.src_path = ""
        self.rgb: np.ndarray | None = None        # the painted map
        self.idx: np.ndarray | None = None        # and in Fallout 2's colours, when they are there
        for name in WORK:                         # places, foliage, colours, lines, shaping: what is set and brushed by hand
            setattr(self, name, [])
        self._back: list[dict] = []               # the same lists as they were before each change, for undo, and for redo
        self._ahead: list[dict] = []
        self._saved: dict | None = None           # the project as it was last saved or opened
        self.ground: dict | None = None           # the painted ground, kept so a brush stroke shows at once
        self._stroke: tuple[str, dict] | None = None          # where the stroke being brushed goes, and the stroke
        self._refol = None                        # a finish of the map running, and whether another is wanted
        self._refol_again = False
        self._refol_soon = None
        self._painted: tuple = ()                 # what the running or last painting was given
        self.stale = False                        # the places or settings changed since the map was painted
        self.busy = False
        self._paint_again = False
        self._done = None
        self._photo = None
        self._view = None                         # what the canvas shows, whole, and what it was made from
        self.small = False                        # it is shown smaller than it is
        self._view_of: tuple = ()
        self._view_part: tuple = ()
        self._view_job = None
        self._image = None
        self._mouse: tuple[int, int] | None = None
        self.zoom: float | None = None            # None: the whole map in the window
        self.scale = 1.0
        bold = ("Segoe UI", 9, "bold")

        left = ttk.Frame(root, padding=8)
        left.pack(side="left", fill="y")
        right = ttk.Frame(root)
        right.pack(side="right", fill="both", expand=True)
        tabs = ttk.Notebook(left)
        tabs.pack(fill="x")
        ground, shape, spots, leaves, paints, files = (ttk.Frame(tabs, padding=8) for _ in range(6))
        for frame, text in ((ground, "Ground"), (shape, "Shape"), (spots, "Places"), (leaves, "Foliage"),
                            (paints, "Colour"), (files, "Save")):
            tabs.add(frame, text=text)
        self.tabs, self.shape_tab, self.places_tab, self.leaves_tab, self.colour_tab = tabs, shape, spots, leaves, paints
        self.rubs: dict[str, dict] = {}

        def button(parent, text, cmd, **pack):
            b = ttk.Button(parent, text=text, command=cmd)
            b.pack(**(pack or dict(fill="x", pady=1)))
            return b

        def scale(parent, text, lo, hi, var, cmd=None):
            ttk.Label(parent, text=text).pack(anchor="w", pady=(4, 0))
            ttk.Scale(parent, from_=lo, to=hi, variable=var, command=cmd or (lambda e: self.move_outline())).pack(fill="x")

        def slider(parent, text, lo, hi, value):
            v = tk.DoubleVar(value=value)
            scale(parent, text, lo, hi, v, lambda e: self.changed())
            return v

        def check(parent, text, value, cmd):
            v = tk.BooleanVar(value=value)
            ttk.Checkbutton(parent, text=text, variable=v, command=cmd).pack(anchor="w", pady=2)
            return v

        def kinds(parent, var, names):
            for kind, text in names.items():
                ttk.Radiobutton(parent, text=text, variable=var, value=kind, command=self.move_outline).pack(anchor="w")

        def rub_out(tab, parent, var, names, everything):
            """"Rub out" and the list of what it takes away."""
            row = ttk.Frame(parent)
            row.pack(fill="x")
            ttk.Radiobutton(row, text="Rub out", variable=var, value="rub", command=self.move_outline).pack(side="left")
            only = tk.StringVar(value=EVERYTHING)
            cb = ttk.Combobox(row, values=[EVERYTHING, *names.values()], textvariable=only, state="readonly", width=15)
            cb.pack(side="left", padx=5)
            cb.bind("<<ComboboxSelected>>", lambda e: self.pick_only(tab))
            self.rubs[tab] = dict(only=only, brush=var, names=names, everything=everything, button=None)

        def clear_button(tab, parent):
            self.rubs[tab]["button"] = button(parent, "", lambda: self.clear(tab), fill="x", pady=(5, 1))
            self.pick_only(tab, brush=False)

        self.v_bsize = tk.DoubleVar(value=BRUSH["size"])      # one brush size, whatever is brushed

        # ---- the picture and the ground
        button(ground, "Open a picture of a map...", self.open_picture)
        row = ttk.Frame(ground)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Tiles across").pack(side="left")
        self.v_across = tk.IntVar(value=DEFAULTS["across"])
        ttk.Spinbox(row, from_=1, to=8, width=3, textvariable=self.v_across, command=self.changed).pack(side="left", padx=3)
        ttk.Label(row, text="down").pack(side="left")
        self.v_down = tk.IntVar(value=DEFAULTS["down"])
        ttk.Spinbox(row, from_=1, to=8, width=3, textvariable=self.v_down, command=self.changed).pack(side="left", padx=3)
        self.size_label = ttk.Label(ground, text="")
        self.size_label.pack(anchor="w")
        ttk.Separator(ground).pack(fill="x", pady=5)
        ttk.Label(ground, text="Hills are where the picture is").pack(anchor="w")
        self.v_from = tk.StringVar(value=DEFAULTS["hills_from"])
        cb = ttk.Combobox(ground, values=HILLS_FROM, textvariable=self.v_from, state="readonly")
        cb.pack(fill="x")
        cb.bind("<<ComboboxSelected>>", lambda e: self.changed())
        self.v_cover = slider(ground, "How much of the land is hills", 0.0, 0.9, DEFAULTS["hills_cover"])
        self.v_soft = slider(ground, "How soft the hills' edge is", 0.02, 0.4, DEFAULTS["hills_soft"])
        self.v_follow = slider(ground, "How closely hills follow the picture", 0.0, 1.5, DEFAULTS["follow"])
        self.v_water = check(ground, "Blue is water", DEFAULTS["water"], self.changed)
        self.v_wsens = slider(ground, "How readily blue counts as water", 0.0, 1.0, DEFAULTS["water_sens"])
        self.v_forest = check(ground, "Green is forest (thick woods)", DEFAULTS["forest"], self.changed)
        self.v_fsens = slider(ground, "How readily green counts as forest", 0.0, 1.0, DEFAULTS["forest_sens"])
        self.v_dark_coast = check(ground, "Fallout 1's dark coast (off: a pale shore)", DEFAULTS["dark_coast"], self.changed)
        self.v_lift = slider(ground, "Brighten the pale ground", 0.0, 0.35, DEFAULTS["pale_lift"])
        row = ttk.Frame(ground)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Variation").pack(side="left")
        self.v_seed = tk.IntVar(value=DEFAULTS["seed"])
        ttk.Spinbox(row, from_=1, to=9999, width=6, textvariable=self.v_seed, command=self.changed).pack(side="left", padx=3)
        self.v_grid = tk.BooleanVar(value=DEFAULTS["grid"])
        ttk.Checkbutton(row, text="Grid lines", variable=self.v_grid, command=self.changed).pack(side="left", padx=8)
        self.v_draws = check(ground, "Draws and rivers (adds about a minute)", DEFAULTS["draws"], self.changed)
        ttk.Separator(ground).pack(fill="x", pady=5)
        self.v_sonora = tk.BooleanVar(value=DEFAULTS["sonora"] and bool(self.game.sonora))
        self.sonora_check = ttk.Checkbutton(ground, text="Sonora's art (off: everything is drawn)",
                                            variable=self.v_sonora, command=self.changed)
        self.sonora_check.pack(anchor="w")
        self.v_tones = slider(ground, "How close to Sonora's own colours", 0.0, 1.0, DEFAULTS["tones"])

        # ---- the ground shaped by hand: hills and water brushed, roads and rivers drawn
        self.v_shape = tk.StringVar(value="hills")
        ttk.Label(shape, text="Brush the ground", font=bold).pack(anchor="w")
        kinds(shape, self.v_shape, S.SHAPES)
        scale(shape, "Brush size", *BRUSH_SIZES, self.v_bsize)
        self.v_high = tk.DoubleVar(value=BRUSH["high"])
        scale(shape, "How high the hills are", 0.2, 1.0, self.v_high)
        ttk.Label(shape, text="The ground is painted again after a stroke,\nwhich takes some seconds.", justify="left").pack(anchor="w")
        ttk.Separator(shape).pack(fill="x", pady=5)
        ttk.Label(shape, text="Or draw a line", font=bold).pack(anchor="w")
        kinds(shape, self.v_shape, S.LINES)
        self.v_width = tk.DoubleVar(value=BRUSH["width"])
        scale(shape, "How wide", *LINE_WIDTHS, self.v_width)
        self.v_whole = tk.DoubleVar(value=BRUSH["whole"])
        scale(shape, "How whole the road still is", 0.0, 1.0, self.v_whole)
        ttk.Separator(shape).pack(fill="x", pady=5)
        rub_out("shape", shape, self.v_shape, {**S.SHAPES, **S.LINES}, "the shaping and the lines")
        clear_button("shape", shape)

        # ---- places
        ttk.Label(spots, text="Pick one, then click the map", font=bold).pack(anchor="w")
        self.v_tool = tk.StringVar(value="none")
        for text, val in (("Nothing (just look)", "none"), ("Town", "town"), ("Crater (a bomb's)", "crater"),
                          ("Burn (a lesser one)", "burn"), ("Meteor pit", "pit"),
                          ("The game's circle and name", "circle"), ("Remove the nearest", "remove")):
            ttk.Radiobutton(spots, text=text, variable=self.v_tool, value=val, command=self.move_outline).pack(anchor="w")
        ttk.Separator(spots).pack(fill="x", pady=5)
        row = ttk.Frame(spots)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="A town is a").pack(side="left")
        self.v_town = tk.StringVar(value="Town")
        ttk.Combobox(row, values=list(TOWN_SIZES), textvariable=self.v_town, state="readonly", width=14).pack(side="left", padx=3)
        row = ttk.Frame(spots)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="A circle is").pack(side="left")
        self.v_circle = tk.StringVar(value="Large")
        ttk.Combobox(row, values=CIRCLE_SIZES, textvariable=self.v_circle, state="readonly", width=8).pack(side="left", padx=3)
        row = ttk.Frame(spots)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="and is named").pack(side="left")
        self.v_name = tk.StringVar(value="")
        ttk.Entry(row, textvariable=self.v_name, width=18).pack(side="left", padx=3)
        row = ttk.Frame(spots)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Circles are").pack(side="left")
        self.v_circles = tk.StringVar(value=CIRCLE_LOOKS[DEFAULTS["circles"]])
        cb = ttk.Combobox(row, values=list(CIRCLE_LOOKS.values()), textvariable=self.v_circles, state="readonly", width=12)
        cb.pack(side="left", padx=3)
        cb.bind("<<ComboboxSelected>>", lambda e: self.redraw())
        self.v_sprawl = slider(spots, "How far towns spread into the wasteland", 0.0, 1.5, DEFAULTS["sprawl"])
        ttk.Label(spots, text="Towns, craters, burns and pits show after\nyou paint the map again.", justify="left").pack(anchor="w", pady=6)

        # ---- foliage, brushed on or come by itself
        ttk.Label(leaves, text="Pick one, then brush the map", font=bold).pack(anchor="w")
        self.v_brush = tk.StringVar(value="trees")
        plants = {k: v for k, v in S.FOLIAGE.items() if k != "rub"}
        kinds(leaves, self.v_brush, plants)
        rub_out("foliage", leaves, self.v_brush, plants, "the foliage")
        ttk.Label(leaves, text="Over foliage already there, the brush").pack(anchor="w", pady=(6, 0))
        self.v_over = tk.BooleanVar(value=True)
        ttk.Radiobutton(leaves, text="takes its place", variable=self.v_over, value=True).pack(anchor="w")
        ttk.Radiobutton(leaves, text="mixes with it (trees standing in grass)", variable=self.v_over, value=False).pack(anchor="w")
        scale(leaves, "Brush size", *BRUSH_SIZES, self.v_bsize)
        self.v_thick = tk.DoubleVar(value=BRUSH["thick"])
        scale(leaves, "How thick", 0.15, 1.0, self.v_thick)
        clear_button("foliage", leaves)
        ttk.Separator(leaves).pack(fill="x", pady=5)
        self.v_fill = check(leaves, "Fill the map by itself: scrub in the draws,\ntrees under the hills, grass on the plains",
                            DEFAULTS["fill"], self.refoliage)
        self.v_fill_much = tk.DoubleVar(value=DEFAULTS["fill_much"])
        scale(leaves, "How much", 0.1, 1.0, self.v_fill_much, lambda e: self.v_fill.get() and self.soon())
        self.v_gather = check(leaves, "Trees and scrub keep to the draws\nand the foot of the hills", DEFAULTS["gather"], self.refoliage)
        self.v_woods_green = check(leaves, "Thick woods are living green\n(off: dead and grey)", DEFAULTS["woods_green"], self.refoliage)

        # ---- colour: a brush, other kinds of ground, a look for the whole map
        ttk.Label(paints, text="Pick one, then brush the map", font=bold).pack(anchor="w")
        self.v_colour = tk.StringVar(value="tint")
        row = ttk.Frame(paints)
        row.pack(fill="x")
        ttk.Radiobutton(row, text=COLOURS["tint"], variable=self.v_colour, value="tint", command=self.move_outline).pack(side="left")
        self.tint_box = tk.Label(row, width=4, relief="sunken", borderwidth=2)
        self.tint_box.pack(side="left", padx=6)
        self.tint_box.bind("<Button-1>", lambda e: self.choose_tint())
        button(row, "Other...", self.choose_tint, side="left")
        row = ttk.Frame(paints)
        row.pack(fill="x", pady=3)
        for c in TINTS:
            box = tk.Label(row, width=3, background="#%02x%02x%02x" % c, relief="raised", borderwidth=1)
            box.pack(side="left", padx=1)
            box.bind("<Button-1>", lambda e, c=c: self.pick_tint(c))
        self.pick_tint(TINTS[0])
        ttk.Label(paints, text="Or make the ground").pack(anchor="w", pady=(4, 0))
        kinds(paints, self.v_colour, S.GROUNDS)
        rub_out("colours", paints, self.v_colour, COLOURS, "the colour and the ground")
        scale(paints, "Brush size", *BRUSH_SIZES, self.v_bsize)
        self.v_strong = tk.DoubleVar(value=BRUSH["strong"])
        scale(paints, "How strong", 0.1, 1.0, self.v_strong)
        self.v_dry = check(paints, "The colour brush leaves water alone", True, self.move_outline)
        clear_button("colours", paints)
        ttk.Separator(paints).pack(fill="x", pady=5)
        ttk.Label(paints, text="The whole map's look", font=bold).pack(anchor="w")
        self.v_look = tk.StringVar(value=S.LOOKS[DEFAULTS["look"]][0])
        cb = ttk.Combobox(paints, values=[v[0] for v in S.LOOKS.values()], textvariable=self.v_look, state="readonly")
        cb.pack(fill="x")
        cb.bind("<<ComboboxSelected>>", lambda e: self.refoliage())
        self.v_look_much = tk.DoubleVar(value=DEFAULTS["look_much"])
        scale(paints, "How much of it", 0.0, 1.0, self.v_look_much, lambda e: self.soon())

        # ---- saving, and the user's own game files
        button(files, "Save the picture...", lambda: self.save_picture(False))
        button(files, "Save the picture with circles...", lambda: self.save_picture(True))
        button(files, "Save the game's tiles...", self.save_tiles)
        ttk.Separator(files).pack(fill="x", pady=5)
        button(files, "Open a project...", self.open_project)
        button(files, "Save the project... (Ctrl+S)", self.save_project)
        ttk.Label(files, text="A project keeps your settings, the places and every stroke.", wraplength=250,
                  justify="left").pack(anchor="w")
        ttk.Separator(files).pack(fill="x", pady=5)
        ttk.Label(files, text="Your own games (optional)", font=bold).pack(anchor="w")
        ttk.Label(files, text="The Map Maker finds what it needs by itself. Set these only to use another copy.",
                  wraplength=250, justify="left").pack(anchor="w")
        button(files, "Fallout 2 folder...", self.pick_fallout2)
        self.f2_label = ttk.Label(files, text="", wraplength=250, justify="left")
        self.f2_label.pack(anchor="w")
        button(files, "Fallout: Sonora folder...", self.pick_sonora)
        self.sonora_label = ttk.Label(files, text="", wraplength=250, justify="left")
        self.sonora_label.pack(anchor="w")

        # ---- always there
        self.paint_button = button(left, "Paint the map", self.paint, fill="x", pady=(8, 2))
        row = ttk.Frame(left)
        row.pack(fill="x")
        self.undo_button = button(row, "Undo (Ctrl+Z)", self.undo, side="left", fill="x", expand=True)
        self.redo_button = button(row, "Redo (Ctrl+Y)", self.redo, side="left", fill="x", expand=True)
        self.v_show = tk.StringVar(value="map")
        row = ttk.Frame(left)
        row.pack(fill="x", pady=3)
        ttk.Radiobutton(row, text="Show the map", variable=self.v_show, value="map", command=self.redraw).pack(side="left")
        ttk.Radiobutton(row, text="the picture", variable=self.v_show, value="picture", command=self.redraw).pack(side="left")
        ttk.Label(left, text="Wheel: zoom.  Right drag: move.\n[ and ]: brush size.", foreground="#555").pack(anchor="w")

        under = ttk.Frame(right, padding=(6, 3))
        under.pack(side="bottom", fill="x")
        button(under, "Actual size", lambda: self.set_zoom(1.0), side="right")
        button(under, "Fit", lambda: self.set_zoom(None), side="right")
        self.zoom_label = ttk.Label(under, text="", width=6, anchor="e")
        self.zoom_label.pack(side="right", padx=4)
        self.status = ttk.Label(under, text="Open a picture of a map to begin.", justify="left", anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        under.bind("<Configure>", lambda e: self.status.configure(wraplength=max(e.width - 240, 200)))
        self.canvas = tk.Canvas(right, bg="#1e1c19", highlightthickness=0, width=900, height=620)
        xs = ttk.Scrollbar(right, orient="horizontal", command=self.canvas.xview)
        ys = ttk.Scrollbar(right, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=lambda *a: (xs.set(*a), self.view_moved()),
                              yscrollcommand=lambda *a: (ys.set(*a), self.view_moved()))
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.canvas.pack(fill="both", expand=True)
        for seq, do in (("<Button-1>", self.press), ("<B1-Motion>", self.drag), ("<ButtonRelease-1>", self.release),
                        ("<Motion>", self.move_outline), ("<Leave>", self.leave), ("<MouseWheel>", self.wheel),
                        ("<Configure>", lambda e: self.redraw())):
            self.canvas.bind(seq, do)
        for n in (2, 3):
            self.canvas.bind(f"<Button-{n}>", lambda e: self.canvas.scan_mark(e.x, e.y))
            self.canvas.bind(f"<B{n}-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        tabs.bind("<<NotebookTabChanged>>", lambda e: self.move_outline())
        for seq in ("<Control-z>", "<Control-Z>", "<Control-y>", "<Control-Y>", "<Control-s>", "<Control-S>", "<bracketleft>",
                    "<bracketright>", "<Control-Key-0>", "<Control-Key-1>"):
            root.bind(seq, self.key)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.show_games()
        self.show_history()
        if hidden:
            root.withdraw()

    # ------------------------------------------------------------ the user's games
    def show_games(self) -> None:
        g = self.game
        if g.pal is None:
            self.f2_label.configure(text="Not set: pictures are saved in full colour, circles are drawn, and the "
                                         "game's tiles cannot be written.")
        elif g.circles is None:
            self.f2_label.configure(text="Found the game's colours, but not its circles and lettering: those are drawn.")
        elif not g.fallout2:
            self.f2_label.configure(text="Not set, and not needed: the game's colours, circles and lettering are built in.")
        else:
            self.f2_label.configure(text="Found: the game's own colours, circles and lettering.")
        if g.built_in_sonora:
            self.sonora_label.configure(text="Built in: art from " + SONORA_CREDIT + ", used with their leave. "
                                             "Credit them when you share a map made with it.")
            self.sonora_check.state(["!disabled"])
        elif g.sonora:
            self.sonora_label.configure(text="Found: its art can be set into the map (the Ground tab).")
            self.sonora_check.state(["!disabled"])
        else:
            self.sonora_label.configure(text="Not set: towns, burns and water are drawn.")
            self.v_sonora.set(False)
            self.sonora_check.state(["disabled"])

    def pick_fallout2(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.askdirectory(title="The folder Fallout 2 is installed in (it holds master.dat)")
        if path:
            wrong = self.game.set_fallout2(path)
            if wrong:
                messagebox.showinfo("Fallout Map Maker", wrong)
            self.game.remember()
            self.show_games()
            self.changed()

    def pick_sonora(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.askdirectory(title="The folder Fallout: Sonora is installed in")
        if path:
            wrong = self.game.set_sonora(path)
            if wrong:
                messagebox.showinfo("Fallout Map Maker", wrong)
            else:
                self.v_sonora.set(True)
            self.game.remember()
            self.show_games()
            self.changed()

    # ------------------------------------------------------------ state
    def settings(self) -> dict:
        return dict(across=int(self.v_across.get()), down=int(self.v_down.get()), hills_from=self.v_from.get(),
                    hills_cover=float(self.v_cover.get()), hills_soft=float(self.v_soft.get()),
                    follow=float(self.v_follow.get()), water=bool(self.v_water.get()),
                    water_sens=float(self.v_wsens.get()), pale_lift=float(self.v_lift.get()),
                    tones=float(self.v_tones.get()), seed=int(self.v_seed.get()), grid=bool(self.v_grid.get()),
                    sonora=bool(self.v_sonora.get()), draws=bool(self.v_draws.get()),
                    dark_coast=bool(self.v_dark_coast.get()), sprawl=float(self.v_sprawl.get()),
                    gather=bool(self.v_gather.get()), forest=bool(self.v_forest.get()),
                    forest_sens=float(self.v_fsens.get()), woods_green=bool(self.v_woods_green.get()),
                    fill=bool(self.v_fill.get()), fill_much=float(self.v_fill_much.get()),
                    look=next(k for k, v in S.LOOKS.items() if v[0] == self.v_look.get()), look_much=float(self.v_look_much.get()),
                    circles=self.circle_look())

    def apply_settings(self, s: dict) -> None:
        s = {**DEFAULTS, **s}
        for var, key in ((self.v_across, "across"), (self.v_down, "down"), (self.v_from, "hills_from"),
                         (self.v_cover, "hills_cover"), (self.v_soft, "hills_soft"), (self.v_follow, "follow"),
                         (self.v_water, "water"), (self.v_wsens, "water_sens"), (self.v_lift, "pale_lift"),
                         (self.v_tones, "tones"), (self.v_seed, "seed"), (self.v_grid, "grid"), (self.v_draws, "draws"),
                         (self.v_dark_coast, "dark_coast"), (self.v_sprawl, "sprawl"), (self.v_gather, "gather"),
                         (self.v_forest, "forest"), (self.v_fsens, "forest_sens"), (self.v_woods_green, "woods_green"),
                         (self.v_fill, "fill"), (self.v_fill_much, "fill_much"), (self.v_look_much, "look_much")):
            var.set(s[key])
        self.v_look.set(S.LOOKS.get(s["look"], S.LOOKS[""])[0])
        self.v_circles.set(CIRCLE_LOOKS.get(s["circles"], CIRCLE_LOOKS[DEFAULTS["circles"]]))
        self.v_sonora.set(bool(s["sonora"]) and bool(self.game.sonora))

    def circle_look(self) -> str:
        return next(k for k, v in CIRCLE_LOOKS.items() if v == self.v_circles.get())

    def size(self) -> tuple[int, int]:
        return int(self.v_across.get()) * TILE_W, int(self.v_down.get()) * TILE_H

    def say(self, text: str) -> None:
        self.status.configure(text=text)

    def changed(self) -> None:
        w, h = self.size()
        self.size_label.configure(text=f"The map will be {w} x {h} pixels ({w // TILE_W * (h // TILE_H)} tiles).")
        if self.rgb is not None:
            self.stale = True
            self.say("Changed since the map was painted. Paint the map to see it.")
        if self.v_show.get() == "picture" or self.rgb is None:
            self.redraw()

    # ------------------------------------------------------------ undo and redo: places and strokes of every kind
    def state(self) -> dict:
        return {name: list(getattr(self, name)) for name in WORK}

    def remember(self) -> None:
        """Called before a place or a stroke is added or taken away."""
        self._back.append(self.state())
        del self._back[:-300]
        self._ahead.clear()
        self.show_history()

    def show_history(self) -> None:
        self.undo_button.state(["!disabled" if self._back else "disabled"])
        self.redo_button.state(["!disabled" if self._ahead else "disabled"])

    def undo(self, wait: bool = False) -> None:
        self.go_back(self._back, self._ahead, "Nothing to undo.", wait)

    def redo(self, wait: bool = False) -> None:
        self.go_back(self._ahead, self._back, "Nothing to redo.", wait)

    def go_back(self, take: list, put: list, none: str, wait: bool) -> None:
        if self._stroke is not None:
            return
        if not take:
            self.say(none)
            return
        was, now = self.state(), take.pop()
        put.append(was)
        for name in WORK:
            setattr(self, name, list(now[name]))
        self.show_history()
        self.show_change({name for name in WORK if was[name] != now[name]}, wait, was["places"])

    def show_change(self, names: set, wait: bool = False, places_were: list | None = None) -> None:
        """What a change of these lists needs: the ground painted again, or only finished again."""
        if "places" in names and self.rgb is not None and in_the_ground(places_were or []) != in_the_ground(self.places):
            self.stale = True
            self.say("Places changed. Paint the map to see them painted.")
        if "shaping" in names and self.ground is not None:
            self.redraw()
            self.paint(wait)                                  # with everything else on it
        elif names - {"places"}:
            self.refoliage(wait)
        else:
            self.redraw()

    # ------------------------------------------------------------ the picture and the view
    def load_picture(self, path: str) -> None:
        self.src = Image.open(path).convert("RGB")
        self.src_path = str(path)
        self.rgb = self.idx = self.ground = None
        self.stale = False
        for name in WORK:
            setattr(self, name, [])
        self._back.clear()
        self._ahead.clear()
        self.show_history()

    def open_picture(self) -> None:
        from tkinter import filedialog, messagebox
        if not self.may_go():
            return
        path = filedialog.askopenfilename(title="A picture of a map",
                                          filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff"), ("All files", "*.*")])
        if not path:
            return
        try:
            self.load_picture(path)
        except Exception as e:
            messagebox.showerror("Fallout Map Maker", f"That picture could not be opened:\n{e}")
            return
        self.v_down.set(tiles_for(self.src, int(self.v_across.get()))[1])
        self.v_show.set("map")
        self.changed()
        self.set_zoom(None)
        self._saved = self.project()
        self.say("Set the ground and the places, then Paint the map.")

    def on_map(self) -> bool:
        return self.v_show.get() == "map" and self.rgb is not None

    def shown(self) -> Image.Image | None:
        """What the canvas shows, at the map's own size; made again only when something in it changed. The names are left
        out while it is shown smaller than that: show_view writes them then, at their own size, to be read."""
        on_map = self.on_map()
        self.small = (self.zoom or self.fitted()) < 1 and self.game.font is not None
        of = (self.rgb if on_map else self.src, self.game.circles,
              (self.size(), self.circle_look(), self.small, [p for p in self.places if p["kind"] == "circle"]))
        if self._view_of and of[0] is self._view_of[0] and of[1] is self._view_of[1] and of[2] == self._view_of[2]:
            return self._view
        self._view_of = of
        if of[0] is None:
            return None
        rgb = self.rgb if on_map else np.asarray(fit(self.src, *self.size()))
        return Image.fromarray(with_circles(rgb, self.places, self.game, self.circle_look(), names=not self.small))

    def canvas_size(self) -> tuple[int, int]:
        return max(self.canvas.winfo_width(), 50), max(self.canvas.winfo_height(), 50)

    def fitted(self) -> float:
        """The scale that shows the whole map."""
        cw, ch = self.canvas_size()
        w, h = self.rgb.shape[1::-1] if self.on_map() else self.size()
        return min(cw / w, ch / h, 1.0)

    def redraw(self) -> None:
        self.canvas.delete("all")
        self._image = None
        self._view = im = self.shown()
        if im is None:
            return
        self.scale = self.zoom or self.fitted()
        iw, ih = im.width * self.scale, im.height * self.scale
        self.canvas.configure(scrollregion=(0, 0, max(int(iw), 1), max(int(ih), 1)))
        self.show_view()
        self.zoom_label.configure(text=f"{100 * self.scale:.0f}%")
        on_map = self.on_map()
        colours = {"town": "#e8e0d0", "crater": "#ff6a30", "burn": "#ffa040", "pit": "#c0a0ff"}
        for p in in_the_ground(self.places) if self.stale or not on_map else []:        # what the map does not show yet
            x, y = p["x"] * iw, p["y"] * ih
            self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6, outline=colours[p["kind"]], width=2)
            label = p["kind"] if p["kind"] != "town" else next(k for k, v in TOWN_SIZES.items() if v == p["size"])
            self.canvas.create_text(x, y + 14, text=label, fill=colours[p["kind"]], font=("Segoe UI", 8))
        seen = self.ground["shaping"] if on_map and self.ground is not None else []
        unseen = [("shaping", st) for st in self.shaping if st not in seen]
        if not on_map or self.ground is None:
            unseen += [(to, st) for to in ("lines", "colours", "foliage") for st in getattr(self, to)]
        for to, st in unseen:
            self.draw_stroke(to, st, "stroke", thin=True)
        self.move_outline()

    def show_view(self) -> None:
        """The part of the map the canvas looks at, and no more: a map eight times its size is never made whole."""
        from PIL import ImageTk
        self._view_job = None
        im, s = self._view, self.scale
        if im is None:
            return
        cw, ch = self.canvas_size()
        x0, y0 = max(self.canvas.canvasx(0), 0), max(self.canvas.canvasy(0), 0)
        a, b = min(int(x0 / s), im.width - 1), min(int(y0 / s), im.height - 1)
        c, d = min(int((x0 + cw) / s) + 2, im.width), min(int((y0 + ch) / s) + 2, im.height)
        if self._view_part == (a, b, c, d, s) and self._image is not None:
            return
        self._view_part = (a, b, c, d, s)
        part = im.crop((a, b, c, d))
        marks = [p for p in self.places if p["kind"] == "circle" and p.get("name")] if self.small else []
        size = max(int(round(part.width * s)), 1), max(int(round(part.height * s)), 1)
        if size != part.size:
            part = part.resize(size, Image.NEAREST if s > 1 else Image.BILINEAR)
        if marks:
            part = np.array(part)
            for p in marks:
                under = p["y"] * im.height + self.game.circles[p.get("size", "Large")].shape[0] / 2.0
                write_name(part, p["name"], int(round((p["x"] * im.width - a) * s)), int(round((under - b) * s)) + 1,
                           self.game, self.circle_look())
            part = Image.fromarray(part)
        self._photo_is, self._photo = part, ImageTk.PhotoImage(part)
        if self._image is None:
            self._image = self.canvas.create_image(a * s, b * s, anchor="nw", image=self._photo)
            self.canvas.tag_lower(self._image)
        else:
            self.canvas.itemconfigure(self._image, image=self._photo)
            self.canvas.coords(self._image, a * s, b * s)

    def view_moved(self) -> None:
        if self._view is not None and self._view_job is None:
            self._view_job = self.root.after_idle(self.show_view)

    def set_zoom(self, z: float | None, at: tuple[int, int] | None = None) -> None:
        """The map shown at this scale, None for all of it in the window; what lies under `at` on the canvas stays there."""
        if self._stroke is not None:
            return
        x, y = at or tuple(v / 2 for v in self.canvas_size())
        px, py = self.canvas.canvasx(x) / self.scale, self.canvas.canvasy(y) / self.scale
        self.zoom = z
        self.redraw()
        if self._view is None:
            return
        self.canvas.xview_moveto(max(px * self.scale - x, 0) / max(self._view.width * self.scale, 1))
        self.canvas.yview_moveto(max(py * self.scale - y, 0) / max(self._view.height * self.scale, 1))
        self.show_view()
        self.move_outline()

    def wheel(self, event) -> None:
        if self._view is None:
            return
        if event.delta > 0:
            z = next((z for z in ZOOMS if z > self.scale * 1.01), self.scale)
        else:
            z = next((z for z in reversed(ZOOMS) if z < self.scale * 0.99), 0)
            z = z if z > self.fitted() else None
        self.set_zoom(z, (event.x, event.y))

    def key(self, event) -> str | None:
        """The keyboard: Ctrl+Z and Ctrl+Y (or Ctrl+Shift+Z), Ctrl+S, [ and ] for the brush, Ctrl+0 all of the map, Ctrl+1
        actual size."""
        k = event.keysym.lower()
        if k != "s" and hasattr(event.widget, "winfo_class") and event.widget.winfo_class() in ("TEntry", "TSpinbox"):
            return None                                       # typing a name
        if k in ("bracketleft", "bracketright"):
            to = self.tool()
            var, (lo, hi) = (self.v_width, LINE_WIDTHS) if to and to[0] == "lines" else (self.v_bsize, BRUSH_SIZES)
            var.set(min(max(var.get() * (1.2 if k == "bracketright" else 1 / 1.2), lo), hi))
            self.move_outline()
        elif k == "s":
            self.save_project()
        elif k in ("0", "1"):
            self.set_zoom(1.0 if k == "1" else None)
        elif k == "y" or event.state & 1:
            self.redo()
        else:
            self.undo()
        return "break"

    # ------------------------------------------------------------ the mouse: places clicked, strokes brushed
    def tool(self) -> tuple[str, dict] | None:
        """What the tab in front brushes: the list a stroke of it goes to and the stroke, with no points yet; None where
        nothing is brushed."""
        tab, size = self.tabs.select(), round(float(self.v_bsize.get()), 1)
        if tab == str(self.leaves_tab):
            st = dict(kind=self.v_brush.get(), size=size, thick=round(float(self.v_thick.get()), 2))
            st.update(dict(only=self.only("foliage")) if st["kind"] == "rub" else dict(over=bool(self.v_over.get())))
            return "foliage", st
        if tab == str(self.colour_tab):
            st = dict(kind=self.v_colour.get(), size=size, thick=round(float(self.v_strong.get()), 2))
            if st["kind"] == "rub":
                st["only"] = self.only("colours")
            elif st["kind"] == "tint":
                st.update(colour=list(self.tint), water=not self.v_dry.get())
            return "colours", st
        if tab == str(self.shape_tab):
            kind = self.v_shape.get()
            if kind == "rub":
                return "shape", dict(kind="rub", size=size, thick=1.0, only=self.only("shape"))
            if kind in S.LINES:
                return "lines", dict(kind=kind, size=round(float(self.v_width.get()), 1), thick=round(float(self.v_whole.get()), 2))
            return "shaping", dict(kind=kind, size=size, thick=round(float(self.v_high.get()), 2))
        return None

    def map_point(self, event) -> tuple[float, float]:
        im_w, im_h = [v * self.scale for v in self.size()]
        return self.canvas.canvasx(event.x) / im_w, self.canvas.canvasy(event.y) / im_h

    def leave(self, _event=None) -> None:
        self._mouse = None
        self.canvas.delete("outline")

    def move_outline(self, event=None) -> None:
        """The outline of what the brush covers, or of the place a click would set, round the mouse."""
        if event is not None:
            self._mouse = event.x, event.y
        self.canvas.delete("outline")
        if self._mouse is None or self._view is None:
            return
        to, r = self.tool(), 0
        if to is not None:
            r = to[1]["size"] / 2 if to[0] == "lines" else to[1]["size"]
        elif self.tabs.select() == str(self.places_tab):
            r = {"town": TOWN_SIZES[self.v_town.get()], "crater": 42, "burn": 20, "pit": 8,
                 "circle": CIRCLE_RADIUS[self.v_circle.get()]}.get(self.v_tool.get(), 0)
        if not r:
            return
        r = max(r * self.scale, 2)
        x, y = self.canvas.canvasx(self._mouse[0]), self.canvas.canvasy(self._mouse[1])
        for grow, colour in ((1, "#000000"), (0, "#ffffff")):                         # seen on dark ground and on pale
            self.canvas.create_oval(x - r - grow, y - r - grow, x + r + grow, y + r + grow, outline=colour, tags="outline")

    def draw_stroke(self, to: str, st: dict, tag: str, thin: bool = False) -> None:
        """A stroke that the map does not show yet: where it runs, or (while it is brushed) all it covers."""
        if not st.get("points"):
            return
        w, h = self.size()
        pts = [(x * w * self.scale, y * h * self.scale) for x, y in st["points"]]
        line = to == "lines" and st["kind"] != "rub"
        r = max(st["size"] * self.scale * (0.5 if line else 1.0), 1)
        if st["kind"] == "tint":
            colour = "#%02x%02x%02x" % tuple(st["colour"])
        else:
            colour = dict(rub="#ff8080", river="#6090d0", lake="#6090d0", hills="#d09060", dry="#e0c890").get(st["kind"], "#ffe060")
        flat = [c for pt in pts for c in pt]
        if thin and not line:
            if len(pts) > 1:
                self.canvas.create_line(*flat, fill=colour, width=1, tags=tag)
            for x, y in (pts[0], pts[-1]):
                self.canvas.create_oval(x - r, y - r, x + r, y + r, outline=colour, tags=tag)
        elif len(pts) > 1:
            self.canvas.create_line(*flat, fill=colour, width=2 * r, capstyle="round", joinstyle="round", tags=tag,
                                    stipple="" if line else "gray25")
        else:
            x, y = pts[0]
            self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=colour, outline="", tags=tag, stipple="gray25")

    def press(self, event) -> None:
        if self.src is None and self.rgb is None:
            return
        x, y = self.map_point(event)
        if not (0 <= x <= 1 and 0 <= y <= 1):
            return
        to = self.tool()
        if to is not None:
            self._stroke = to[0], dict(to[1], points=[[x, y]])
            self.show_stroke()
        elif self.tabs.select() == str(self.places_tab):
            self.place(self.v_tool.get(), x, y)

    def show_stroke(self) -> None:
        self.canvas.delete("brushing")
        self.draw_stroke(*self._stroke, tag="brushing")
        self.canvas.tag_raise("outline")

    def drag(self, event) -> None:
        self.move_outline(event)
        if self._stroke is None:
            return
        to, st = self._stroke
        x, y = (min(max(v, 0.0), 1.0) for v in self.map_point(event))
        w, h = self.size()
        lx, ly = st["points"][-1]
        if np.hypot((x - lx) * w, (y - ly) * h) >= (4.0 if to == "lines" else max(2.0, st["size"] * 0.3)):
            st["points"].append([x, y])
            self.show_stroke()

    def release(self, event) -> None:
        if self._stroke is None:
            return
        (to, st), self._stroke = self._stroke, None
        if to == "lines" and len(st["points"]) < 2:
            self.canvas.delete("brushing")
            self.say("Hold the button down and draw the line.")
            return
        self.lay(to, st)

    def lay(self, to: str, stroke: dict, wait: bool = False) -> None:
        """A stroke finished: kept in its list and shown. A rub-out on the Shape tab goes to the hills and water, to the
        lines, or to both."""
        lists = {to}
        if to == "shape":
            lists = {name for name, its in (("shaping", S.SHAPES), ("lines", S.LINES))
                     if getattr(self, name) and (not stroke["only"] or stroke["only"] in its)}
            if not lists:
                self.canvas.delete("brushing")
                self.say("There is none of that on the map to rub out.")
                return
        self.remember()
        for name in lists:
            getattr(self, name).append(stroke)
        self.show_change(lists, wait)

    def place(self, tool: str, x: float, y: float) -> None:
        """Set a place at a point (fractions of the map), or take the nearest away."""
        if tool not in (*KINDS, "remove") or (tool == "remove" and not self.places):
            return
        self.remember()
        were = list(self.places)
        if tool == "remove":
            w, h = self.size()
            i = min(range(len(self.places)), key=lambda k: ((self.places[k]["x"] - x) * w) ** 2 + ((self.places[k]["y"] - y) * h) ** 2)
            self.places.pop(i)
        elif tool == "town":
            self.places.append(dict(kind="town", x=x, y=y, size=TOWN_SIZES[self.v_town.get()]))
        elif tool == "circle":
            self.places.append(dict(kind="circle", x=x, y=y, size=self.v_circle.get(), name=self.v_name.get().strip()))
        else:
            self.places.append(dict(kind=tool, x=x, y=y))
        self.show_change({"places"}, places_were=were)

    # ------------------------------------------------------------ rubbing out, and the colour in hand
    def only(self, tab: str) -> str:
        """The one kind the tab's rub-out takes away, "" for every kind."""
        rub = self.rubs[tab]
        return next((k for k, v in rub["names"].items() if v == rub["only"].get()), "")

    def pick_only(self, tab: str, brush: bool = True) -> None:
        """What is rubbed out was picked: the brush rubs out, and the button below says what it takes off the map."""
        rub, only = self.rubs[tab], self.only(tab)
        if brush:
            rub["brush"].set("rub")
            self.move_outline()
        rub["button"].configure(text="Take away all " + (rub["names"][only].lower() if only else rub["everything"]))

    def clear(self, tab: str, wait: bool = False) -> None:
        """Everything a tab brushed taken off the map, or one kind of it (a rub-out of the whole map); undone as a stroke is."""
        only = self.only(tab)
        lists = {name for name in (("shaping", "lines") if tab == "shape" else (tab,))
                 if getattr(self, name) and (not only or only in WORK[name])}
        if only and tab == "foliage":                         # the map may have it by itself, or from the picture
            lists = {"foliage"}
        if not lists:
            self.say("There is none of that on the map.")
            return
        self.remember()
        for name in lists:
            if only:
                getattr(self, name).append(dict(kind="rub", only=only, all=True, size=1.0, thick=1.0, points=[]))
            else:
                setattr(self, name, [])
        self.show_change(lists, wait)

    def pick_tint(self, colour) -> None:
        self.tint = tuple(int(v) for v in colour)
        self.tint_box.configure(background="#%02x%02x%02x" % self.tint)
        self.v_colour.set("tint")

    def choose_tint(self) -> None:
        from tkinter import colorchooser
        rgb, _ = colorchooser.askcolor(color="#%02x%02x%02x" % self.tint, title="The colour to brush on", parent=self.root)
        if rgb:
            self.pick_tint(rgb)

    # ------------------------------------------------------------ the painted ground finished with what is brushed on it
    def quick(self) -> tuple:
        """Everything that shows without the ground painted again: foliage, colours, lines, settings."""
        s = self.settings()
        return list(self.foliage), list(self.colours), list(self.lines), {k: s[k] for k in QUICK}

    def soon(self) -> None:
        """A slider is moving: finish the map once it has rested a moment."""
        if self._refol_soon is not None:
            self.root.after_cancel(self._refol_soon)

        def now():
            self._refol_soon = None
            self.refoliage()
        self._refol_soon = self.root.after(200, now)

    def refoliage(self, wait: bool = False) -> None:
        """The map finished again with what is brushed on it as it is now: a second or two, and the ground is not painted
        again."""
        if self.ground is None:
            self.redraw()
            if self.src is not None and (self.foliage or self.colours or self.lines or self.shaping):
                self.say("Brushed. Paint the map to see it.")
            return
        if self._refol is not None:                           # one at a time: the last stroke is not lost
            self._refol_again = True
            return
        ground, s, (foliage, colours, lines, _) = self.ground, self.settings(), self.quick()
        self._refol = "running"
        self.say("Painting...")

        def work():
            try:
                self._refol = ("ok", ground, finish_map(ground, s, foliage, self.game, colours, lines))
            except Exception as e:                            # shown to the user, not lost in a thread
                self._refol = ("error", ground, f"{type(e).__name__}: {e}")

        if wait:
            work()
            self.refoliage_done()
            return
        threading.Thread(target=work, daemon=True).start()
        self.root.after(60, self.refoliage_poll)

    def refoliage_poll(self) -> None:
        if self._refol == "running":
            self.root.after(60, self.refoliage_poll)
        else:
            self.refoliage_done()

    def refoliage_done(self) -> None:
        kind, ground, value = self._refol
        self._refol = None
        again, self._refol_again = self._refol_again, False
        if ground is not self.ground:                         # painted again meanwhile: that map is the newer
            again = self.ground is not None
        elif kind == "ok":
            self.rgb, self.idx = value
            n = len(self.foliage) + len(self.colours) + len(self.lines) + len(self.shaping)
            self.say(f"{n} stroke{'s' if n != 1 else ''} on the map." if n else "Nothing brushed on the map.")
            self.redraw()
        else:
            self.say("What was brushed could not be painted: " + value)
        if again:
            self.refoliage()

    # ------------------------------------------------------------ painting
    def paint(self, wait: bool = False) -> None:
        from tkinter import messagebox
        if self.busy:
            self._paint_again = True
            return
        if self.src is None:
            messagebox.showinfo("Fallout Map Maker", "Open a picture of a map first.")
            return
        s, places, shaping, quick, src = self.settings(), list(self.places), list(self.shaping), self.quick(), self.src
        foliage, colours, lines, _ = quick
        self._painted = s, places, quick, src
        self.busy = True
        self.paint_button.state(["disabled"])
        self.say("Painting... about 20 seconds for a large map" + (", a minute more for the draws." if s["draws"] else "."))

        def work():
            try:
                ground = paint_ground(src, s, places, self.game, shaping)
                self._done = ("ok", (ground, finish_map(ground, s, foliage, self.game, colours, lines)))
            except Exception as e:                            # shown to the user, not lost in a thread
                self._done = ("error", f"{type(e).__name__}: {e}")

        if wait:
            work()
            self.finish()
            return
        threading.Thread(target=work, daemon=True).start()
        self.root.after(200, self.poll)

    def poll(self) -> None:
        if self._done is None:
            self.root.after(200, self.poll)
        else:
            self.finish()

    def finish(self) -> None:
        kind, value = self._done
        self._done = None
        self.busy = False
        again, self._paint_again = self._paint_again, False
        self.paint_button.state(["!disabled"])
        s, places, quick, src = self._painted
        if src is not self.src:                               # another picture was opened meanwhile
            return
        if kind == "ok":
            self.ground, (self.rgb, self.idx) = value
            now = self.settings()
            self.stale = in_the_ground(places) != in_the_ground(self.places) or any(s[k] != now[k] for k in s if k not in QUICK)
            self.v_show.set("map")
            self.say("Painted. Brush on it, save it (the Save tab), or change something and paint again.")
            self.redraw()
            if quick != self.quick():                         # brushed while it painted
                self.refoliage()
        else:
            self.say("Painting failed: " + value)
        if again:                                             # hills or water brushed while it painted
            self.paint()

    # ------------------------------------------------------------ saving
    def need_map(self) -> bool:
        from tkinter import messagebox
        if self.rgb is None:
            messagebox.showinfo("Fallout Map Maker", "Paint the map first.")
            return False
        if self.stale and not messagebox.askyesno("Fallout Map Maker", "The settings or places changed since the map was "
                                                  "painted, and the painted map does not show them.\n\nSave the map as it was painted?"):
            return False
        return True

    def save_picture(self, circles: bool) -> None:
        from tkinter import filedialog
        if not self.need_map():
            return
        path = filedialog.asksaveasfilename(title="Save the picture", defaultextension=".png", filetypes=[("PNG picture", "*.png")])
        if path:
            Image.fromarray(with_circles(self.rgb, self.places, self.game, self.circle_look()) if circles else self.rgb).save(path)
            self.say(f"Saved {path}")

    def save_tiles(self) -> None:
        from tkinter import filedialog, messagebox
        if not self.need_map():
            return
        if self.idx is None:
            messagebox.showinfo("Fallout Map Maker", "The game's tiles are written in Fallout 2's own 256 colours.\n\n"
                                "Set your Fallout 2 folder (below), paint the map again, then save the tiles.")
            return
        folder = filedialog.askdirectory(title="A folder for the game's tiles (WRLDMP00.FRM onward)")
        if folder:
            n = write_tiles(self.idx, Path(folder))
            self.say(f"Wrote {n} tiles to {folder}. The game also needs worldmap.txt set to "
                     f"{self.idx.shape[1] // TILE_W} tiles across.")

    def project(self) -> dict:
        return dict(picture=self.src_path, settings=self.settings(), places=[dict(p) for p in self.places],
                    **{name: clean_strokes(getattr(self, name), kinds) for name, kinds in WORK.items() if name != "places"})

    def load_project(self, data: dict) -> None:
        self.load_picture(data["picture"])
        self.apply_settings(data.get("settings", {}))
        self.places = [dict(p) for p in data.get("places", []) if p.get("kind") in KINDS]
        for name, kinds in WORK.items():
            if name != "places":
                setattr(self, name, clean_strokes(data.get(name, []), kinds))
        self.changed()
        self.set_zoom(None)
        self._saved = self.project()

    def save_project(self) -> bool:
        """Whether it was saved."""
        from tkinter import filedialog, messagebox
        if self.src is None:
            self.say("There is no project to save yet. Open a picture of a map first.")
            return False
        path = filedialog.asksaveasfilename(title="Save the project", defaultextension=".json", filetypes=[("Map project", "*.json")])
        if not path:
            return False
        try:
            Path(path).write_text(json.dumps(self.project(), indent=1), encoding="utf-8")
        except OSError as e:
            messagebox.showerror("Fallout Map Maker", f"The project could not be saved:\n{e}")
            return False
        self._saved = self.project()
        self.say(f"Saved {path}")
        return True

    def open_project(self) -> None:
        from tkinter import filedialog, messagebox
        if not self.may_go():
            return
        path = filedialog.askopenfilename(title="Open a project", filetypes=[("Map project", "*.json")])
        if not path:
            return
        try:
            self.load_project(json.loads(Path(path).read_text(encoding="utf-8")))
            self.say("Project opened. Paint the map to see it.")
        except Exception as e:
            messagebox.showerror("Fallout Map Maker", f"That project could not be opened:\n{e}")

    def may_go(self) -> bool:
        """Whether this map can be left: it is saved, or there is nothing to save, or the user says so."""
        from tkinter import messagebox
        if self.src is None or self.project() == self._saved:
            return True
        answer = messagebox.askyesnocancel("Fallout Map Maker", "Save the project first?\n\nIt keeps your settings, the places and "
                                           "everything brushed on the map, so you can come back to it. Without it they are lost.")
        if answer is None:
            return False
        return self.save_project() if answer else True

    def close(self) -> None:
        if self.may_go():
            self.root.destroy()


def main() -> int:
    ap = argparse.ArgumentParser(description="Turn a picture of a map into a Fallout-style world map.")
    ap.add_argument("--picture", help="paint this picture with no window")
    ap.add_argument("--project", help="a project file (its picture, settings, places and strokes), with no window")
    ap.add_argument("--out", help="where the painted picture goes (with --picture or --project)")
    ap.add_argument("--tiles", help="a folder for the game's tiles (needs Fallout 2's colours)")
    ap.add_argument("--circles", action="store_true", help="draw the project's circles on the picture")
    ap.add_argument("--fallout2", help="your Fallout 2 folder, for the game's colours, circles and tiles")
    ap.add_argument("--sonora", help="your Fallout: Sonora folder, for its art")
    ap.add_argument("--no-games", action="store_true", help="use no game folders, whatever is remembered")
    ap.add_argument("--drawn", action="store_true", help="use nothing built in either: everything drawn, full colour")
    args = ap.parse_args()
    if args.picture or args.project:
        f = {} if args.no_games else found_folders()
        game = Game(args.fallout2 or f.get("fallout2"), args.sonora or f.get("sonora"), built_in=not args.drawn)
        s, places, brushed = dict(DEFAULTS), [], {}
        picture = args.picture
        if args.project:
            data = json.loads(Path(args.project).read_text(encoding="utf-8"))
            s.update(data.get("settings", {}))
            places = data.get("places", [])
            brushed = {name: data.get(name, []) for name in WORK if name != "places"}
            picture = picture or data["picture"]
        src = Image.open(picture).convert("RGB")
        if not args.project:
            s["across"], s["down"] = tiles_for(src, s["across"])
        rgb, idx = render(src, s, places, game, **brushed)
        if args.out:
            Image.fromarray(with_circles(rgb, places, game, s["circles"]) if args.circles else rgb).save(args.out)
            print(f"wrote {args.out} ({rgb.shape[1]} x {rgb.shape[0]})")
        if args.tiles:
            if idx is None:
                sys.exit("the game's tiles need Fallout 2's colours: give --fallout2 DIR")
            print(f"wrote {write_tiles(idx, Path(args.tiles))} tiles to {args.tiles}")
        return 0
    import tkinter as tk
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
