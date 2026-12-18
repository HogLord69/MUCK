#!/usr/bin/env python3
"""
mapstyle.py - a world map painted in the style of Fallout: Sonora's, from any ground.

This is the painting itself, with nothing of the mod's in it (numpy, scipy and Pillow only): tools/paint_worldmap.py
paints the mod's own map with it, and tools/map_maker.py is a window over it that reads the ground from a picture.

    paint_map(z, acc, ...)     the ground painted, float RGB            (heights, or a hills mask and a water mask)
    paint_foliage(img, strokes, ...)  dead foliage brushed onto it: trees, scrub, grass, burnt woods, an orchard
    quantise(img, palette)     that in a Fallout palette's colours 1..228, dithered
    sonora_rgb(read)           Sonora's own world map, from a reader of its game files, to set its art in
    tile_bytes(indices)        one 350x300 world map tile as the game's .FRM

Painted from the ground and noise: broken country as soft shaded relief in dark browns with rust in patches and
pale tops, lit from the north-west; plains as tan ground under pale dusty haze; draws and rivers as thin dark
lines; lakes; burns (scorched ground, a black pit with a lit lip and burning cracks); small meteor pits; towns as
ash-grey ground and small blocks along streets. With Sonora's map given, its own art is set into that instead: its
ruined towns cut out whole, its crater, its surface grain quilted over the ground, its sea, and the land's colours
taken to its own. Sonora's art is its authors'; none of it is in this file.
"""

from __future__ import annotations

import struct

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

TILE_W, TILE_H = 350, 300
M_PER_PX = 162.0                      # the scale the shading is tuned to: metres a pixel
PALE_LIFT = 0.14                      # the mod's map: the pale of the plains this much brighter

# Sonora's pieces: (x, y, w, h) on its map
SONORA_BIG = (787, 578, 99, 146)      # its Phoenix
SONORA_MID = [(164, 932, 85, 76), (201, 861, 68, 65), (887, 647, 65, 92), (1071, 968, 65, 62), (276, 604, 68, 72)]
SONORA_SMALL = [(700, 1052, 40, 44), (398, 432, 40, 40), (1084, 978, 40, 40), (290, 612, 40, 40),
                (215, 872, 40, 40)]
SONORA_TINY = [(1094, 986, 20, 20), (712, 1064, 20, 20)]
SONORA_CRATER = (646, 614, 179, 146)


def palette_rgb(color_pal: bytes) -> np.ndarray:
    """A Fallout color.pal as 256 RGB rows (its 6-bit values times four)."""
    return np.array([[min(255, color_pal[i * 3 + j] * 4) for j in range(3)] for i in range(256)], np.uint8)


def sonora_rgb(read) -> np.ndarray:
    """Sonora's world map (its 24 tiles, four across) as RGB, its grid lines filled in from either side.
    `read(path)` gives a game file's bytes: color.pal and art\\intrface\\wrldmpNN.frm."""
    pal = palette_rgb(read("color.pal")).astype(float)
    tiles = []
    for t in range(24):
        b = read(f"art\\intrface\\wrldmp{t:02d}.frm")
        w, h = struct.unpack_from(">HH", b, 0x3E)
        tiles.append(np.frombuffer(b[0x3E + 12:0x3E + 12 + w * h], np.uint8).reshape(h, w))
    return sonora_from_picture(pal[np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, 24, 4)])])


def sonora_from_picture(a: np.ndarray) -> np.ndarray:
    """Sonora's world map as the painter takes it, from the map as a plain RGB picture (1800 x 1400, as its tiles
    show it): its grid lines filled in from either side."""
    a = np.asarray(a, float)
    h, w = a.shape[:2]
    out = a.copy()
    for x in range(0, w, 50):
        out[:, x] = (a[:, max(x - 1, 0)] + a[:, min(x + 1, w - 1)]) / 2
    for y in range(0, h, 50):
        out[y, :] = (out[max(y - 1, 0), :] + out[min(y + 1, h - 1), :]) / 2
    return out.astype(np.float32).astype(float)


def tile_bytes(idx: np.ndarray) -> bytes:
    """One world map tile (TILE_H x TILE_W palette indices) as the game's .FRM: one frame, one direction."""
    assert idx.shape == (TILE_H, TILE_W), idx.shape
    size = TILE_W * TILE_H
    # the fields of the game's own WRLDMP tiles: version 4, 1 fps, one frame, each direction set 149 down
    head = struct.pack(">IHHH", 4, 1, 0, 1) + struct.pack(">6h", *[0] * 6) + struct.pack(">6h", *[149] * 6)
    head += struct.pack(">6I", *[0] * 6) + struct.pack(">I", size + 12)
    return head + struct.pack(">HHIhh", TILE_W, TILE_H, size, 0, 0) + idx.astype(np.uint8).tobytes()


_drawn_blocks = ((140, 138, 132), (92, 90, 86), (24, 24, 23), (138, 112, 70))


def sonora_ground(src: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where Sonora's map is mountain, where it is flat ground (its towns and water left out of both), and where
    it is open water."""
    lum = src.mean(2)
    water = ndi.binary_dilation((ndi.gaussian_filter(src[..., 2] - src[..., 0], 4) > 4)
                                & (ndi.gaussian_filter(lum, 4) < 62), iterations=12)
    speck = np.abs(lum - ndi.median_filter(lum, 5))
    grey = np.abs(src[..., 0] - src[..., 2]) < 9             # a town's blocks are grey; a mountain's pale tops are not
    town = ndi.binary_dilation(ndi.gaussian_filter(((speck > 30) & grey).astype(float), 3) > 0.10, iterations=12)
    soft = ndi.gaussian_filter(lum, 2)
    rough = ndi.gaussian_filter(np.sqrt(np.maximum(ndi.uniform_filter(soft ** 2, 21)
                                                   - ndi.uniform_filter(soft, 21) ** 2, 0)), 6)
    brown = ndi.gaussian_filter(src[..., 0] - src[..., 2], 8)
    big = ndi.gaussian_filter(lum, 12)
    bad = water | town
    mount = (rough > 11) & (brown > 3) & ~bad
    pale = (rough < 7.5) & (big > 112) & ~bad
    plain = (rough < 9) & (big > 62) & (big < 105) & ~bad
    plain &= ~(ndi.binary_dilation(big < 34, iterations=6) & (rough < 12))       # not its crater's soot
    sea = ndi.binary_erosion((ndi.gaussian_filter(src[..., 2] - src[..., 0], 4) > 6)
                             & (ndi.gaussian_filter(lum, 4) < 55), iterations=14)
    return mount, plain | pale, sea


def hillshade(z: np.ndarray, exag: float, az_deg=315.0, alt_deg=45.0) -> np.ndarray:
    gy, gx = np.gradient(z, M_PER_PX)
    gx, gy = gx * exag, gy * exag
    az, alt = np.radians(az_deg), np.radians(alt_deg)
    # unit vector toward the light; image x grows east, y grows south
    lx, ly, lz = np.sin(az) * np.cos(alt), -np.cos(az) * np.cos(alt), np.sin(alt)
    n = np.sqrt(gx * gx + gy * gy + 1)
    return (-gx * lx - gy * ly + lz) / n


def flow_accumulation(z: np.ndarray) -> np.ndarray:
    """D8: every cell drains to its lowest lower neighbour; count upstream cells."""
    h, w = z.shape
    zp = np.pad(z, 1, mode="edge")
    best = np.zeros_like(z)
    rec = np.full(z.shape, -1, np.int64)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == dx == 0:
                continue
            drop = (z - zp[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]) / np.hypot(dy, dx)
            better = drop > best
            best[better] = drop[better]
            ny = np.clip(np.arange(h)[:, None] + dy, 0, h - 1)
            nx = np.clip(np.arange(w)[None, :] + dx, 0, w - 1)
            rec[better] = (ny * w + nx)[better]
    order = np.argsort(-z, axis=None).tolist()
    acc = [1.0] * (h * w)
    recf = rec.ravel().tolist()
    for i in order:                       # high to low
        r = recf[i]
        if r >= 0:
            acc[r] += acc[i]
    return np.array(acc).reshape(h, w)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(t, stops):
    """Colours along a ramp: stops [(t, (r, g, b))], t rising."""
    ts = np.array([s[0] for s in stops])
    cs = np.array([s[1] for s in stops], float)
    return np.stack([np.interp(t, ts, cs[:, c]) for c in range(3)], -1)


def mix(a, b, w):
    return a * (1 - w[..., None]) + b * w[..., None]


def drawn_town(img: np.ndarray, rng, x: int, y: int, r: int, dens: float = 0.75) -> None:
    """A town drawn, not Sonora's: ash-grey ground and small blocks along a street grid, ragged and longer one way
    than the other. For a map with none of Sonora's art in it."""
    H, W = img.shape[:2]
    x0, x1, y0, y1 = max(x - 2 * r, 0), min(x + 2 * r, W), max(y - 2 * r, 0), min(y + 2 * r, H)
    if x1 <= x0 or y1 <= y0:
        return
    sub = img[y0:y1, x0:x1]
    gy, gx = np.mgrid[y0:y1, x0:x1]
    wob = ndi.gaussian_filter(rng.standard_normal(sub.shape[:2]), max(r / 6, 2.5))
    wob /= max(np.abs(wob).max(), 1e-9)
    ang, squash = rng.uniform(0, np.pi), rng.uniform(0.7, 1.0)
    u = (gx - x) * np.cos(ang) + (gy - y) * np.sin(ang)
    v = -(gx - x) * np.sin(ang) + (gy - y) * np.cos(ang)
    a = np.clip(1.15 - np.hypot(u, v / squash) / r * (1 + 0.6 * wob), 0, 1)
    grey = sub.mean(2, keepdims=True) * 0.30 + np.array([30.0, 29, 27])
    sub[:] = mix(sub, grey, np.clip(1.5 * a, 0, 0.88))
    pitch = 4
    for by in range(y0 - y0 % pitch, y1 - 3, pitch):
        for bx in range(x0 - x0 % pitch, x1 - 3, pitch):
            if by < y0 or bx < x0:
                continue
            if rng.random() > np.clip(1.25 * a[by - y0, bx - x0], 0, 1) ** 0.9 * dens:
                continue
            bw, bh = rng.integers(2, 4), rng.integers(2, 4)
            k = rng.random()
            img[by:by + bh, bx:bx + bw] = _drawn_blocks[0 if k < 0.22 else 1 if k < 0.66 else 2 if k < 0.95 else 3]
            img[by + bh:by + bh + 1, bx + 1:bx + bw + 1] *= 0.45       # its shadow, away from the light
            img[by + 1:by + bh + 1, bx + bw:bx + bw + 1] *= 0.45


def grid_lines(im: np.ndarray) -> np.ndarray:
    """Sonora's grid: thin, blue, every 50."""
    blue = np.array([46.0, 70, 104])
    for x in range(0, im.shape[1], 50):
        im[:, x] = im[:, x] * 0.58 + blue * 0.42
    for y in range(0, im.shape[0], 50):
        im[y, :] = im[y, :] * 0.58 + blue * 0.42
    return im


# ---------------------------------------------------------------- dead foliage, brushed on

FOLIAGE = {"woods": "Thick woods", "trees": "Dead trees", "scrub": "Dry scrub", "grass": "Dead grass",
           "burnt": "Burnt woods", "orchard": "Dead orchard", "rub": "Rub out"}
LEAVES = {True: np.array([46.0, 60, 36]), False: np.array([70.0, 68, 66])}     # thick woods: living green, or dead and grey
COVER = ("woods", "grass", "burnt")                  # kinds that cover the ground; the others stand on it
# a tree's dab, two pixels or so: its first cell is the one the light catches
DAB_SHAPES = [[(0, 0), (0, 1), (1, 0), (1, 1)], [(0, 0), (0, 1), (1, 0)], [(0, 0), (1, 0), (1, 1)],
              [(0, 1), (1, 0), (1, 1)], [(0, 0), (0, 1), (1, 0), (1, 1), (2, 1)], [(0, 0), (1, 0), (1, 1), (2, 1)],
              [(0, 0), (0, 1), (1, 1)]]
SPECK_SHAPES = [[(0, 0)], [(0, 0)], [(0, 0)], [(0, 0), (0, 1)]]


def _noise(rng, shape, sigma) -> np.ndarray:
    n = ndi.gaussian_filter(rng.random(shape), sigma)
    return (n - n.min()) / (n.max() - n.min() + 1e-9)


def _stroke_box(st: dict, h: int, w: int):
    """A stroke's points in pixels, its radius, and the box it covers (with room for a ragged edge)."""
    r = max(1.0, float(st.get("size", 20)))
    pts = [(float(x) * w, float(y) * h) for x, y in st["points"]]
    pad = int(r) + 3
    x0, y0 = max(int(min(p[0] for p in pts)) - pad, 0), max(int(min(p[1] for p in pts)) - pad, 0)
    x1, y1 = min(int(max(p[0] for p in pts)) + pad + 1, w), min(int(max(p[1] for p in pts)) + pad + 1, h)
    return pts, r, (x0, y0, x1, y1)


def foliage_masks(strokes, h: int, w: int, grain, base: dict | None = None) -> tuple[dict, dict, np.ndarray]:
    """The strokes taken in order: what of each kind of foliage shows, 0..1 (its stroke's thickness, ragged at the edge),
    the same with nothing covered, and which orchard stroke's rows stand where. A stroke is {"kind", "size": its radius
    in pixels, "thick": 0..1, "points": [[x, y], ...] in fractions of the map's width and height} and

      "over"   true: it takes the place of the foliage there; false or left out: it mixes with it
      "only"   for a rub-out, the one kind it takes away ("" or left out: every kind)
      "all"    for a rub-out, the whole map and not a stroke

    What a stroke takes the place of is covered and not lost: rub out only the dead grass brushed over a wood, and the
    wood is there again. `grain` (two noises the size of the map, a fine one and a broad one) makes the edges ragged;
    `base` is foliage there before any stroke (the woods read from a picture)."""
    from PIL import ImageDraw
    masks = {k: np.array(v, np.float32, copy=True) for k, v in (base or {}).items() if v is not None}
    cover: dict[tuple[str, str], np.ndarray] = {}             # (a kind, the kind over it): how much of it is covered
    rows = np.full((h, w), -1, np.int32)
    for number, st in enumerate(strokes):
        kind, only = st.get("kind"), st.get("only") or ""
        if kind not in FOLIAGE:
            continue
        if kind == "rub" and st.get("all"):
            box, m = (slice(0, h), slice(0, w)), np.float32(1)
        else:
            if not st.get("points"):
                continue
            pts, r, (x0, y0, x1, y1) = _stroke_box(st, h, w)
            if x1 <= x0 or y1 <= y0:
                continue
            shape = Image.new("L", (x1 - x0, y1 - y0), 0)
            d = ImageDraw.Draw(shape)
            local = [(x - x0, y - y0) for x, y in pts]
            if len(local) > 1:
                d.line(local, fill=255, width=max(1, int(round(2 * r))), joint="curve")
            for x, y in local:
                d.ellipse([x - r, y - r, x + r, y + r], fill=255)
            inside = np.asarray(shape) > 0
            box = (slice(y0, y1), slice(x0, x1))
            soft = np.clip(ndi.distance_transform_edt(inside) / max(3.0, 0.45 * r), 0, 2)
            ragged = 0.45 * (grain[0][box] - 0.5)
            if kind != "rub":                                 # a rub-out is cleaner, so it does what it is told
                ragged += min(1.0, r / 20) * (1.5 * grain[1][box] - 0.9)
            ragged *= np.clip(1.5 * soft, 0, 1) * np.clip(2.4 - 1.5 * soft, 0, 1)                # its edge, not its middle
            m = smoothstep(0.2, 0.75, soft + ragged).astype(np.float32)
        if kind == "rub":
            for k in masks:
                if only in ("", k):
                    masks[k][box] *= 1 - m
            for (_, upper), c in cover.items():               # and what it covered shows again
                if only in ("", upper):
                    c[box] *= 1 - m
            continue
        thick = float(np.clip(st.get("thick", 0.7), 0.0, 1.0))
        if kind not in masks:
            masks[kind] = np.zeros((h, w), np.float32)
        mine = masks[kind][box]
        for (under, _), c in cover.items():                   # what is brushed now is on top
            if under == kind:
                c[box] *= 1 - m
        if st.get("over"):
            masks[kind][box] = mine * (1 - m) + m * thick
            for k in masks:
                if k != kind:
                    c = cover.setdefault((k, kind), np.zeros((h, w), np.float32))
                    c[box] = np.maximum(c[box], m)
        else:
            masks[kind][box] = np.maximum(mine, m * thick)
        if kind == "orchard":
            rows[box] = np.where((m > 0.5) | ((rows[box] < 0) & (m > 0)), number, rows[box])
    seen = {k: v.copy() for k, v in masks.items()}
    for (under, _), c in cover.items():
        seen[under] *= 1 - c
    return seen, masks, rows


def _patches(seen: dict, masks: dict, noise) -> None:
    """Where two kinds of cover meet or were mixed, patches of one and of the other, as clearings lie in a wood, and not
    one colour washed over the other: each pixel goes to one of them, the more of a kind there is the oftener to it."""
    here = [k for k in COVER if k in seen]
    if len(here) < 2:
        return
    both = sum((seen[k] > 0.01).astype(np.uint8) for k in here) > 1
    if not both.any():
        return
    there = np.minimum(sum(seen[k] for k in here), np.maximum.reduce([masks[k] for k in here]))[both]
    pull = [seen[k][both] ** 2 * np.exp(21.0 * noise(k)[both]) for k in here]
    whole = sum(pull) + 1e-12
    for k, v in zip(here, pull):
        seen[k][both] = there * v / whole


BLEACHED = np.array([118.0, 112, 102])                 # dead wood, grey in the sun


def _bleach(col: np.ndarray, g: np.ndarray, tone) -> np.ndarray:
    """On dark ground dead wood shows as it is, pale grey, and not as a darker dab that the ground would swallow."""
    w = np.clip((95.0 - g.mean(-1, keepdims=True)) / 70.0, 0, 0.75)
    return col * (1 - w) + BLEACHED * np.asarray(tone).reshape(-1, 1) * w


def _dabs(img, ground, where, rng, density, *, dark, grey, light, shadow, shapes, clump, lo, tint=None, jitter=0.08,
          bleach=False) -> int:
    """Dabs darkened from the ground under them, as a world map shows trees and brush: each an irregular shape, its top
    lit from the north-west, its shadow to the south-east; they gather in groves, with ground between. Returns how many."""
    H, W = where.shape
    p = density * where * smoothstep(lo, lo + 0.35, _noise(rng, (H, W), clump))
    ys, xs = np.nonzero(rng.random((H, W)) < p)
    ok = (ys < H - 3) & (xs < W - 3)
    ys, xs = ys[ok], xs[ok]
    which = rng.integers(len(shapes), size=(H, W))[ys, xs]    # drawn for every place, so a dab stays as it is when
    lit = rng.random((H, W))[ys, xs] < 0.5                    # foliage somewhere else is brushed or rubbed out
    tone = 1 + jitter * rng.standard_normal((H, W))[ys, xs]
    for k, shape in enumerate(shapes):                        # the shadows first, so no dab is darkened by its own
        sel = which == k
        for dy, dx in shape:
            if (dy + 1, dx + 1) not in shape:
                img[ys[sel] + dy + 1, xs[sel] + dx + 1] *= shadow
    for k, shape in enumerate(shapes):
        sel = which == k
        for c, (dy, dx) in enumerate(shape):
            yy, xx = ys[sel] + dy, xs[sel] + dx
            g = ground[yy, xx]
            col = (g * (1 - grey) + g.mean(-1, keepdims=True) * grey) * dark * tone[sel][:, None]
            if tint is not None:
                col = col * 0.7 + np.array(tint, float) * 0.3
            if bleach:
                col = _bleach(col, g, tone[sel])
            if c == 0:
                col = np.where(lit[sel][:, None], col * light, col)
            img[yy, xx] = col
    return len(ys)


def paint_foliage(img: np.ndarray, strokes, *, seed: int = 11, hills: np.ndarray | None = None,
                  water: np.ndarray | None = None, acc: np.ndarray | None = None, towns=(), gather: bool = True,
                  forest: np.ndarray | None = None, green: bool = True) -> np.ndarray:
    """Dead foliage brushed onto a painted map (float RGB, before the grid and the game's colours); a new picture.

    strokes  as foliage_masks takes them, the last on top: thick woods (a canopy of crowns packed close, living green
             or, without `green`, dead and grey), dead trees (groves of dark dabs, pale grey on dark ground), dry scrub
             (a fine olive-brown stipple), dead grass (a straw tone combed by the wind), burnt woods (charred snags on ash-dark ground), a dead
             orchard (rows along the stroke), and rubbing out, one kind or all of them
    hills, water, acc, towns  the ground it is painted on, as paint_map takes them: nothing grows on water or in a
             town, and with `gather` trees and scrub keep to the draws and the foot of the hills, thinning on the tops
    forest   thick woods there before any stroke, 0..1 (read from a picture's green): brushing adds to it, rubbing out
             takes it away
    """
    out = np.array(img, float, copy=True)
    if not strokes and forest is None:
        return out
    H, W = out.shape[:2]

    def chance(kind, use=0):
        return np.random.default_rng([int(seed) + 7919, list(FOLIAGE).index(kind), use])

    grain = _noise(chance("rub"), (H, W), 4), _noise(chance("rub", 1), (H, W), 10)
    masks, whole, rows = foliage_masks(strokes, H, W, grain, base=dict(woods=forest))
    if not masks:
        return out
    _patches(masks, whole, lambda kind: _noise(chance(kind, 1), (H, W), 5))
    keep = np.ones((H, W))
    if water is not None:
        keep *= 1 - np.clip(ndi.gaussian_filter(np.asarray(water, float), 1.5) * 1.6, 0, 1)
    for x, y, r in towns:
        x0, x1, y0, y1 = max(int(x - 2 * r), 0), min(int(x + 2 * r) + 1, W), max(int(y - 2 * r), 0), min(int(y + 2 * r) + 1, H)
        if x1 > x0 and y1 > y0:
            yy, xx = np.mgrid[y0:y1, x0:x1]
            keep[y0:y1, x0:x1] *= smoothstep(0.9 * r, 1.3 * r, np.hypot(xx - x, yy - y))
    lean = np.ones((H, W))
    if gather:
        near = np.zeros((H, W))
        if hills is not None:
            hl = np.asarray(hills, float)
            near += np.clip(4.0 * (ndi.gaussian_filter(hl, 6) - hl), 0, 1)        # the foot of the hills
        if acc is not None:
            a = np.log1p(np.maximum(np.asarray(acc, float), 0))
            near += np.clip(ndi.gaussian_filter(a / (np.percentile(a, 99.5) + 1e-9), 1.0) ** 2, 0, 1)
        lean = 0.5 + 0.5 * np.clip(near, 0, 1)
        if hills is not None:
            lean *= 1 - 0.3 * np.asarray(hills, float)
    if "woods" in masks:                                      # a canopy: the ground's light and shade, in leaves
        m = masks["woods"] * keep
        leaf = LEAVES[bool(green)]
        light_of = out.mean(-1, keepdims=True) / 128.0                        # the hills' light and shade, kept
        rng = chance("woods")
        stands = 0.8 + 0.4 * _noise(rng, (H, W), 5)[..., None]                # stands of trees and darker gaps
        canopy = leaf * (0.3 + 1.25 * light_of) * stands
        a = (0.85 * m)[..., None]
        out = out * (1 - a) + canopy * a
        _dabs(out, out.copy(), m, rng, 0.3, dark=0.84, grey=0.0, light=1.28, shadow=0.76, shapes=DAB_SHAPES, clump=2,
              lo=0.25, jitter=0.08)
    if "grass" in masks:                                      # under everything else
        comb = ndi.gaussian_filter(chance("grass").random((H, W)), (0.7, 3.5))
        comb = (comb - comb.min()) / (comb.max() - comb.min() + 1e-9)
        a = (np.clip(0.8 * masks["grass"] * keep * (0.4 + 0.9 * comb), 0, 0.9))[..., None]
        out = out * (1 - a) + (out * 0.4 + np.array([192.0, 172, 112]) * 0.6) * a
    if "burnt" in masks:
        a = (0.6 * masks["burnt"] * keep)[..., None]
        out = out * (1 - a) + out.mean(-1, keepdims=True) * 0.62 * a
    ground = out.copy()
    if "scrub" in masks:
        _dabs(out, ground, masks["scrub"] * keep * lean, chance("scrub"), 0.42, dark=0.66, grey=0.2, light=1.0, shadow=0.9,
              shapes=SPECK_SHAPES, clump=2.5, lo=0.3, tint=(84, 76, 48), jitter=0.12)
    if "trees" in masks:
        _dabs(out, ground, masks["trees"] * keep * lean, chance("trees"), 0.22, dark=0.5, grey=0.6, light=1.55, shadow=0.82,
              shapes=DAB_SHAPES, clump=4, lo=0.36, bleach=True)
    if "burnt" in masks:
        _dabs(out, ground, masks["burnt"] * keep, chance("burnt"), 0.14, dark=0.34, grey=1.0, light=2.0, shadow=0.8,
              shapes=DAB_SHAPES, clump=4, lo=0.3)
    if "orchard" in masks:                                    # rows along each stroke, a tree every four pixels
        where = masks["orchard"] * keep
        missing = chance("orchard").random((H, W))
        for number, st in enumerate(strokes):
            if st.get("kind") != "orchard" or not st.get("points"):
                continue
            pts, r, (x0, y0, x1, y1) = _stroke_box(st, H, W)
            (ax, ay), (bx, by) = pts[0], pts[-1]
            ang = np.arctan2(by - ay, bx - ax) if np.hypot(bx - ax, by - ay) > 2 else np.radians(22)
            c, s = np.cos(ang), np.sin(ang)
            n = int(np.hypot(x1 - x0, y1 - y0) / 4) + 2
            i, j = np.meshgrid(np.arange(-n, n + 1), np.arange(-n, n + 1))
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            xs = np.round(cx + 4 * (i * c - j * s)).astype(int).ravel()
            ys = np.round(cy + 4 * (i * s + j * c)).astype(int).ravel()
            ok = (xs >= x0) & (xs < min(x1, W - 3)) & (ys >= y0) & (ys < min(y1, H - 3))
            xs, ys = xs[ok], ys[ok]
            there = 0.9 * np.clip(where[ys, xs] / 0.7, 0, 1)                           # thinner than 0.7: trees missing
            ok = (rows[ys, xs] == number) & (missing[ys, xs] < there)
            xs, ys = xs[ok], ys[ok]
            g = ground[ys, xs]
            wood = (g * 0.5 + g.mean(-1, keepdims=True) * 0.5)
            one = np.ones(len(xs))
            for dy, dx in ((1, 2), (2, 1), (2, 2)):
                out[ys + dy, xs + dx] *= 0.86
            for dy, dx in ((0, 1), (1, 0), (1, 1)):
                out[ys + dy, xs + dx] = _bleach(wood * 0.56, g, one)
            out[ys, xs] = _bleach(wood * 0.85, g, one * 1.15)
    return out


def paint_map(z: np.ndarray, acc: np.ndarray | None = None, *, seed: int = 11, hills: np.ndarray | None = None,
              water: np.ndarray | None = None, towns=(), burns=(), pits=(), pale_lift: float = PALE_LIFT,
              sonora_src: np.ndarray | None = None, grid: bool = True, sea: bool = False, tones: float = 0.0,
              late_lift: float = 0.0, coast: str = "pale", sprawl: float = 0.0) -> np.ndarray:
    """Any ground painted in this style, as float RGB the size of `z`.

    z        heights in metres, M_PER_PX a pixel
    acc      its flow accumulation, for the draws and rivers; None for none
    hills    0 (plain) .. 1 (broken country), where the relief of `z` should not decide it
    water    where the water is; None finds what lies dead level in `z`
    towns    (x, y, size) in the order they are painted; burns (x, y, the pit's radius, burning cracks, Sonora's
             crater set there and not a drawn one, that crater flipped); pits (x, y) of small meteor craters
    sonora_src  Sonora's world map (sonora_rgb): its art is set in (its grain, its towns, its crater); with
             None the towns and burns are drawn
    sea      (with sonora_src) the water is Sonora's sea: its dark water, pale green shallows along a soft shore
    tones    (with sonora_src) how far the land's colours are taken to Sonora's own, 0..1: each colour's spread over
             the land matched to its spread over Sonora's land
    late_lift  the pale ground lifted after that, as pale_lift does before it
    coast    "pale": a pale band on the land along the water; "dark": Fallout 1's coast, the land falling into
             shadow toward the water, a few lit rocks at its edge, murky grey-green shallows
    sprawl   0: a town is its own art and nothing round it; 1: it spreads into the wasteland as Fallout 1's do,
             its edge ragged, smaller ruins scattered past it, fewer further out, roads running out (0..1.5, how far)
    """
    rng = np.random.default_rng(seed)
    rng2 = np.random.default_rng(seed + 7919)                 # the dark coast's and the sprawl's own
    H, W = z.shape
    sonora = sonora_src is not None

    def fbm(octaves):
        """Blurred white noise summed, one (blur sigma px, weight) an octave, scaled to -1..1."""
        out = np.zeros((H, W))
        for sigma, wgt in octaves:
            n = ndi.gaussian_filter(rng.standard_normal((H, W)), sigma, mode="wrap")
            out += wgt * n / n.std()
        return out / np.abs(out).max()

    # where the country is broken
    if hills is None:
        zs = ndi.gaussian_filter(z, 1.0)
        relief = ndi.maximum_filter(zs, 7) - ndi.minimum_filter(zs, 7)
        rough = ndi.gaussian_filter(ndi.maximum_filter(relief, 7), 5)
        m = smoothstep(11.0, 30.0, rough)                     # 0 plain .. 1 broken country
    else:
        m = np.clip(np.asarray(hills, float), 0, 1)

    # the light: real relief, soft, with body to it
    m2 = np.clip(ndi.gaussian_filter(m, 5), 0, 1) ** 0.85     # the breaks rise out of the plain, no hard edge
    lumps = fbm([(9, 1.0), (4, 0.6), (18, 0.7), (2, 0.25)])
    body = z + lumps * (8.0 + 30.0 * m2)                      # metres: the breaks drawn as rounded hills
    flat = np.sin(np.radians(45.0))
    fine = hillshade(ndi.gaussian_filter(body, 1.1), exag=6.0) - flat
    broad = hillshade(ndi.gaussian_filter(body, 4.5), exag=16.0) - flat
    shade = 0.55 * fine + 0.45 * broad

    # rock: dark browns, rust in patches, pale tops
    t = np.clip(0.40 + (0.9 + 0.9 * m2) * shade, 0, 1)
    rock = ramp(t, [(0.00, (8, 7, 7)), (0.20, (28, 23, 20)), (0.40, (54, 45, 37)), (0.55, (80, 66, 52)),
                    (0.70, (110, 92, 76)), (0.84, (148, 136, 126)), (1.00, (208, 203, 198))])
    rust = smoothstep(0.45, 0.85, fbm([(26, 1.0), (9, 0.5)]) * 0.5 + 0.5)
    mid = np.exp(-((t - 0.52) / 0.18) ** 2)
    rock = rock * (1 + (rust * mid)[..., None] * np.array([0.34, 0.02, -0.24]))

    # the dusty plain: tan ground under pale haze
    cloud = smoothstep(0.2, 0.85, fbm([(110, 1.0), (45, 0.8), (16, 0.4), (6, 0.2)]) * 0.5 + 0.5)
    wide = ndi.gaussian_filter(1 - m, 30)                     # the middle of a wide basin is the palest
    pale = np.clip(0.05 + 0.72 * cloud + 0.30 * smoothstep(0.6, 1.0, wide), 0, 1)
    plain = ramp(pale, [(0.0, (70, 60, 51)), (0.3, (96, 84, 73)), (0.6, (124, 114, 107)),
                        (0.85, (140, 135, 131)), (1.0, (154, 151, 148))])
    plain *= np.clip(1 + 1.25 * shade, 0.62, 1.28)[..., None]

    img = mix(plain, rock, m2)

    # draws and rivers: thin dark lines
    if acc is not None:
        bed = smoothstep(np.log(2500), np.log(40000), np.log(acc))
        bed = ndi.gaussian_filter(bed, 0.6) * (0.45 + 0.4 * m)
        img = mix(img, np.broadcast_to(np.array([22.0, 22, 24]), img.shape), np.clip(bed, 0, 0.8))

    # lakes: dead level in the elevation
    if water is None:
        level = (ndi.maximum_filter(z, 3) - ndi.minimum_filter(z, 3)) < 0.02
        level = ndi.binary_opening(level, np.ones((3, 3)))
        lab, n = ndi.label(level)
        sizes = ndi.sum(level, lab, range(1, n + 1))
        lakes = ndi.binary_closing(np.isin(lab, 1 + np.nonzero(sizes >= 60)[0]), np.ones((3, 3)))
        print(f"lakes: {ndi.label(lakes)[1]} bodies, {int(lakes.sum())} px")
    else:
        lakes = np.asarray(water, bool)
    inner = ndi.gaussian_filter(lakes.astype(float), 1.0)
    shore = np.clip(ndi.gaussian_filter(ndi.binary_dilation(lakes, iterations=3).astype(float), 1.2) - inner, 0, 1)
    deep = ndi.gaussian_filter(ndi.binary_erosion(lakes, iterations=2).astype(float), 1.0)
    water = mix(np.broadcast_to(np.array([34.0, 50, 48]), img.shape),
                np.broadcast_to(np.array([22.0, 24, 44]), img.shape), deep)
    water = water * (1 + 0.10 * fbm([(3, 1.0)]))[..., None]
    if coast == "pale":
        img = mix(img, np.broadcast_to(np.array([150.0, 144, 136]), img.shape), 0.45 * shore)
    img = mix(img, water, np.clip(inner * 1.4, 0, 1))

    wet = np.clip(1.5 * ndi.gaussian_filter(lakes.astype(float), 1.5), 0, 1)     # no town stands in the water

    def spread(cx, cy, r):
        """Roads running out of a town into the wasteland (the ruins scattered past its edge are set down with
        the town's art)."""
        R = (2.5 * r + 6) * sprawl
        for _ in range(int(rng2.integers(2, 4)) + (r >= 17) + (r >= 28)):     # roads out of it
            a = rng2.uniform(0, 2 * np.pi)
            length = rng2.uniform(1.6, 3.0) * R
            fx, fy = float(cx), float(cy)
            for k in range(int(length)):
                a += rng2.normal(0, 0.06)
                fx, fy = fx + np.cos(a), fy + np.sin(a)
                px, py = int(fx), int(fy)
                if not (0 <= px < W and 0 <= py < H) or wet[py, px] > 0.2:
                    break
                fade = 1 - k / length
                w = 0.75 * fade
                img[py, px] = img[py, px] * (1 - w) + (img[py, px] * 0.35 + 3) * w

    if sprawl > 0:
        for x, y, r in towns:
            spread(x, y, r)
    if not sonora:
        dry = img.copy()
        for x, y, r in towns:
            drawn_town(img, rng, int(x), int(y), int(r))
            if sprawl > 0:                                    # ruins past its edge, fewer further out
                for _ in range(2 + int(r / 6)):
                    a, q = rng2.uniform(0, 2 * np.pi), rng2.uniform(1.0, 2.0) * sprawl
                    sx, sy = int(x + q * max(r, 8) * np.cos(a)), int(y + q * max(r, 8) * np.sin(a))
                    if 0 <= sx < W and 0 <= sy < H and wet[sy, sx] < 0.2:
                        drawn_town(img, rng2, sx, sy, max(2, int(r / 5 / q)), dens=0.5)
        img = mix(img, dry, wet)

    # the lesser burns, drawn: scorched ground, soot, embers
    yy, xx = np.mgrid[0:H, 0:W]
    for cx, cy, cr, embers, sonoras, _flipped in burns:
        if sonoras and sonora:
            continue
        d = np.hypot(xx - cx, yy - cy) / cr
        if not (d < 3.4).any():
            continue
        smoke = np.clip(1.12 - d / 3.2 * (1 + 0.6 * fbm([(16, 1.0), (6, 0.45)])), 0, 1) ** 1.2   # scorched ground
        img = mix(img, img * 0.36 + np.array([9.0, 8, 8]), 0.88 * smoke)
        soot = np.clip(1.6 - 1.25 * d * (1 + 0.45 * fbm([(7, 1.0), (2.5, 0.5)])), 0, 1)          # the pit: black
        img = mix(img, img * 0.14 + np.array([7.0, 6, 6]), np.clip(soot, 0, 0.96))
        rim = np.exp(-((d - 0.62) / 0.07) ** 2) * (soot > 0.3)                                   # its lip, lit
        img = mix(img, img * 1.7 + 8, 0.4 * rim)
        for _ in range(embers):                                                                  # burning cracks
            a, r = rng.uniform(0, 2 * np.pi), cr * 0.55 * np.sqrt(rng.uniform())
            ex, ey = cx + r * np.cos(a), cy + r * np.sin(a)
            da = rng.uniform(0, 2 * np.pi)
            for k in range(rng.integers(2, 6)):
                px, py = int(ex + k * np.cos(da)), int(ey + k * np.sin(da))
                if 0 <= px < W and 0 <= py < H:
                    img[py, px] = (214, 104, 36) if rng.random() < 0.55 else (150, 52, 20)

    # the meteor crater: a small pit lit from the north-west (its far wall bright, its near wall dark), a raised
    # lip, pale thrown earth round it
    keep_clear = wet.copy()                                   # and no town of Sonora's is set on it, or in water
    for cx, cy in pits:
        R = 5.0
        dx, dy = xx - cx, yy - cy
        d = np.hypot(dx, dy)
        toward = (dx + dy) / (np.sqrt(2) * np.maximum(d, 1e-6))        # +1 away from the light (south-east)
        thrown = np.clip(1.25 - d / 13.0, 0, 1) ** 0.7                 # bare pale earth: no town stands on it
        earth = np.broadcast_to(np.array([138.0, 128, 118]), img.shape) * (1 - 0.12 * toward)[..., None]
        img = mix(img, earth, np.clip(1.15 * thrown, 0, 0.94))
        lip = np.exp(-((d - R - 0.6) / 1.0) ** 2)
        img = mix(img, img * (1 - 0.55 * toward)[..., None], 0.9 * lip)
        bowl = np.clip((R - d) / 1.2, 0, 1)
        wall = np.clip(d / R, 0, 1)
        floor = np.broadcast_to(np.array([74.0, 66, 58]), img.shape) * (1 + 0.95 * toward * wall)[..., None]
        img = mix(img, floor, bowl)
        keep_clear = np.maximum(keep_clear, np.clip(1.6 - d / 11.0, 0, 1))

    img *= (1 + rng.normal(0, 0.035, (H, W)))[..., None]      # grain of its own under Sonora's
    img *= (1 + pale_lift * smoothstep(80.0, 130.0, img.mean(2)) * (1 - m2))[..., None]

    def with_grid(im):
        return grid_lines(im) if grid else im

    if not sonora:
        return with_grid(img)

    # ---------------------------------------------------------------- Sonora's art set into it
    src = sonora_src
    mount_ok, flat_ok, sea_ok = sonora_ground(src)
    rng = np.random.default_rng(5)

    def quilt(tex, ok, patch, step, need=0.9):
        """A field of tex: patches from where `ok` holds, feathered over their overlap."""
        frac = ndi.uniform_filter(ok.astype(np.float32), patch, mode="constant")
        half = patch // 2
        cy, cx = np.nonzero(frac[half:tex.shape[0] - half, half:tex.shape[1] - half] >= need)
        tops = np.stack([cy, cx], 1)
        ov = patch - step
        r1 = np.ones(patch)
        r1[:ov] = 0.5 - 0.5 * np.cos(np.pi * (np.arange(ov) + 0.5) / ov)
        r1[-ov:] = r1[:ov][::-1]
        win = np.outer(r1, r1)[..., None] + 1e-4
        acc2 = np.zeros((H + patch, W + patch, 3))
        ws = np.zeros((H + patch, W + patch, 1))
        for y in range(0, H, step):
            for x in range(0, W, step):
                ty, tx = tops[rng.integers(len(tops))]
                acc2[y:y + patch, x:x + patch] += tex[ty:ty + patch, tx:tx + patch] * win
                ws[y:y + patch, x:x + patch] += win
        return (acc2 / np.maximum(ws, 1e-6))[:H, :W]

    # its grain: what is finer than the broad light, over the mod's own shapes
    fine_tex = src - ndi.gaussian_filter(src, (3.5, 3.5, 0))
    rock_tex = quilt(fine_tex, mount_ok, 56, 38)
    flat_tex = quilt(fine_tex, flat_ok, 56, 38)
    img = img + mix(flat_tex * 0.8, rock_tex * 1.15, m2)

    def piece(box, flipx=False, flipy=False):
        x, y, w, h = box
        p = src[y:y + h, x:x + w]
        if flipx:
            p = p[:, ::-1]
        if flipy:
            p = p[::-1]
        return p

    def paste(p, cx, cy, feather=11.0, ground=0.5, ragged=0.22):
        """A piece set down with its middle at (cx, cy): whole in the middle, its edge ragged and soft. It keeps
        everything fine in it (its blocks, its rubble); its broad tone goes `ground` of the way to the ground it
        is set on, so it lies in the mod's map and not on it."""
        h, w = p.shape[:2]
        x0, y0 = int(cx - w // 2), int(cy - h // 2)
        gy, gx = np.mgrid[0:h, 0:w]
        wob = ndi.gaussian_filter(rng.standard_normal((h, w)), max(min(h, w) / 9, 2.0))
        wob /= max(np.abs(wob).max(), 1e-9)
        d = np.hypot((gx - w / 2) / (w / 2), (gy - h / 2) / (h / 2)) * (1 + ragged * wob)
        a = np.clip((1.0 - d) * min(h, w) / 2 / feather, 0, 1)
        sx0, sy0 = max(-x0, 0), max(-y0, 0)
        sx1, sy1 = min(w, W - x0), min(h, H - y0)
        if sx1 <= sx0 or sy1 <= sy0:
            return
        a = a[sy0:sy1, sx0:sx1] * (1 - keep_clear[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1])
        under = img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]
        p = p[sy0:sy1, sx0:sx1]
        p_low, u_low = ndi.gaussian_filter(p, (9, 9, 0)), ndi.gaussian_filter(under, (9, 9, 0))
        set_in = (1 - ground) * p_low + ground * u_low * 0.82 + (p - p_low)
        img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1] = mix(under, set_in, a)

    def flip():
        return bool(rng.integers(2))

    def town(cx, cy, r):
        if sprawl > 0:
            town_art(cx, cy, r, feather=1.5, ragged=0.5)
            for _ in range(2 + int(r / 6)):                   # ruins past its edge, fewer further out
                a, q = rng2.uniform(0, 2 * np.pi), rng2.uniform(1.0, 1.9) * sprawl
                sx, sy = cx + q * max(r, 8) * np.cos(a), cy + q * max(r, 8) * np.sin(a)
                if 0 <= sx < W and 0 <= sy < H and wet[int(sy), int(sx)] < 0.2:
                    small = SONORA_TINY if q > 1.4 or r < 17 else SONORA_SMALL
                    paste(piece(small[rng2.integers(len(small))], flip(), flip()), sx, sy, feather=5.0,
                          ground=0.6, ragged=0.5)
        else:
            town_art(cx, cy, r)

    def town_art(cx, cy, r, feather=1.0, ragged=0.22):
        if r >= 50:                                           # a city: Sonora's Phoenix, its other towns round it
            k = len(SONORA_MID)
            start = rng.uniform(0, 2 * np.pi)
            for j, i in enumerate(rng.permutation(k)):
                ang = start + 2 * np.pi * j / k
                paste(piece(SONORA_MID[i], flip(), flip()), cx + 0.72 * r * np.cos(ang), cy + 0.72 * r * np.sin(ang),
                      feather=11.0 * feather, ragged=ragged)
            paste(piece(SONORA_BIG, flip(), flip()), cx, cy, feather=11.0 * feather, ragged=ragged)
        elif r >= 28:
            i, j = rng.permutation(len(SONORA_MID))[:2]
            ang = rng.uniform(0, 2 * np.pi)
            paste(piece(SONORA_MID[j], flip(), flip()), cx + 0.6 * r * np.cos(ang), cy + 0.6 * r * np.sin(ang),
                  feather=11.0 * feather, ragged=ragged)
            paste(piece(SONORA_MID[i], flip(), flip()), cx - 0.3 * r * np.cos(ang), cy - 0.3 * r * np.sin(ang),
                  feather=11.0 * feather, ragged=ragged)
        elif r >= 17:
            paste(piece(SONORA_MID[rng.integers(len(SONORA_MID))], flip(), flip()), cx, cy, feather=11.0 * feather,
                  ragged=ragged)
        elif r >= 7:
            paste(piece(SONORA_SMALL[rng.integers(len(SONORA_SMALL))], flip(), flip()), cx, cy, feather=8.0 * feather, ragged=ragged)
        else:
            paste(piece(SONORA_TINY[rng.integers(len(SONORA_TINY))], flip(), flip()), cx, cy, feather=5.0 * feather, ragged=ragged)

    for x, y, r in towns:
        town(x, y, r)
    for cx, cy, _cr, _embers, sonoras, flipped in burns:
        if sonoras:
            paste(piece(SONORA_CRATER, flipped, False), cx, cy, feather=26.0, ground=0.2)

    if tones > 0:                                             # the land's colours taken to Sonora's
        dry, theirs = ~lakes, ~ndi.binary_dilation(sea_ok, iterations=20)
        q = np.linspace(0, 1, 257)
        if dry.any():
            for c in range(3):
                ours_q, their_q = np.quantile(img[..., c][dry], q), np.quantile(src[..., c][theirs], q)
                ours_q = np.maximum.accumulate(ours_q + np.arange(257) * 1e-6)
                img[..., c] = img[..., c] * (1 - tones) + np.interp(img[..., c], ours_q, their_q) * tones
    if late_lift > 0:
        img *= (1 + late_lift * smoothstep(80.0, 130.0, img.mean(2)) * (1 - m2))[..., None]
    if coast == "dark" and lakes.any():                      # Fallout 1's coast: dark country by the water, no line
        d_land = ndi.distance_transform_edt(~lakes)
        n = ndi.gaussian_filter(rng2.standard_normal((H, W)), 6)
        n /= max(np.abs(n).max(), 1e-9)
        big = ndi.gaussian_filter(rng2.standard_normal((H, W)), 40)
        big /= max(np.abs(big).max(), 1e-9)
        # how far inland it reaches changes along the coast, a few pixels here, a hundred there, its inner edge ragged
        reach = np.clip(45.0 * (1 + 1.1 * big), 8.0, 110.0) * (1 + 0.35 * n)
        k = np.clip(1.35 - d_land / reach, 0, 1) ** 0.8 * ~lakes
        grey = img.mean(2, keepdims=True)
        lit = np.clip(grey[..., 0] / max(np.percentile(grey, 95), 1.0), 0, 1)
        k = k * (1.0 - 0.3 * lit)                                # its hollows and shaded slopes go darkest
        img = mix(img, grey, 0.45 * k)                          # the colour goes out of it
        img = img * (1 - 0.8 * k)[..., None]                    # and the light: its rocks still show, dimly
    if sea and lakes.any():                                   # Sonora's sea: dark water, green shallows, a soft shore
        deep_in = ndi.distance_transform_edt(lakes)
        # Sonora's sea colour, a little darker far from land, with the fine grain of its water
        far = smoothstep(20.0, 160.0, deep_in)
        water_tex = mix(np.broadcast_to(np.array([27.0, 31, 47]), img.shape),
                        np.broadcast_to(np.array([21.0, 24, 40]), img.shape), far)
        if sea_ok.sum() > 4000:
            water_tex = water_tex + quilt(src - ndi.gaussian_filter(src, (5, 5, 0)), sea_ok, 48, 32)
        shallows = np.exp(-deep_in / 10.0) * lakes
        if coast == "dark":                                   # Fallout 1's: wide murky grey-green shallows, no surf
            blot = ndi.gaussian_filter(rng2.standard_normal((H, W)), 9)
            blot = np.clip(0.5 + blot / max(np.abs(blot).max(), 1e-9), 0, 1)
            murk = np.exp(-deep_in / (14.0 + 22.0 * blot)) * lakes     # uneven, as silt lies
            sea_img = mix(water_tex, np.broadcast_to(np.array([60.0, 66, 60]), img.shape), 0.6 * murk)
        else:
            sea_img = mix(water_tex, np.broadcast_to(np.array([62.0, 88, 84]), img.shape), 0.8 * shallows ** 1.3)
            surf = np.exp(-((deep_in - 1.0) / 1.3) ** 2) * lakes
            sea_img = mix(sea_img, np.broadcast_to(np.array([126.0, 134, 124]), img.shape), 0.4 * surf)
        img = mix(img, sea_img, np.clip(ndi.gaussian_filter(lakes.astype(float), 1.3) * 1.25 - 0.12, 0, 1))
    return with_grid(img)


def quantise(img: np.ndarray, pal: np.ndarray) -> np.ndarray:
    """The picture in the game's colours 1..228, dithered (Floyd-Steinberg, as Sonora's map is)."""
    use = pal.astype(np.uint8).copy()
    use[0] = use[1]
    use[229:] = use[1]
    pim = Image.new("P", (1, 1))
    pim.putpalette(use.reshape(-1).tolist())
    q = np.asarray(Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
                   .quantize(palette=pim, dither=Image.FLOYDSTEINBERG))
    return np.where((q == 0) | (q >= 229), 1, q).astype(np.uint8)
