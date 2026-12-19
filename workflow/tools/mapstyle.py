#!/usr/bin/env python3
"""
mapstyle.py - a world map painted in the style of Fallout: Sonora's, from any ground.

This is the painting itself, with nothing of the mod's in it (numpy, scipy and Pillow only): tools/paint_worldmap.py
paints the mod's own map with it, and tools/map_maker.py is a window over it that reads the ground from a picture.

    paint_map(z, acc, ...)     the ground painted, float RGB            (heights, or a hills mask and a water mask)
    paint_foliage(img, strokes, ...)  foliage brushed onto it, or come by itself: woods, trees, scrub, grass, an orchard
    paint_grounds, paint_tints, paint_look  other kinds of ground and a colour brushed on, and a look for the whole map
    paint_lines(img, lines, ...)      roads and rivers drawn by hand; shape_ground: hills and water before it is painted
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


# ---------------------------------------------------------------- strokes of every kind, and foliage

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


def _grain(seed: int, salt: int, h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    """Two noises the size of the map, a fine one and a broad one, that make strokes' edges ragged."""
    return tuple(_noise(np.random.default_rng([int(seed) + 7919, salt, i]), (h, w), s) for i, s in ((0, 4), (1, 10)))


def _clear(h: int, w: int, water: np.ndarray | None, towns=(), lo: float = 0.9, hi: float = 1.3) -> np.ndarray:
    """1 where the land is open, 0 on water and in a town (rising from `lo` to `hi` of its size)."""
    keep = np.ones((h, w))
    if water is not None:
        keep *= 1 - np.clip(ndi.gaussian_filter(np.asarray(water, float), 1.5) * 1.6, 0, 1)
    for x, y, r in towns:
        x0, x1, y0, y1 = max(int(x - 2 * r), 0), min(int(x + 2 * r) + 1, w), max(int(y - 2 * r), 0), min(int(y + 2 * r) + 1, h)
        if x1 > x0 and y1 > y0:
            yy, xx = np.mgrid[y0:y1, x0:x1]
            keep[y0:y1, x0:x1] *= smoothstep(lo * r, hi * r, np.hypot(xx - x, yy - y))
    return keep


def _stroke_mask(st: dict, h: int, w: int, grain, soft: bool = False):
    """(The box a stroke covers, how fully it covers each pixel of it 0..1, ragged at the edge), or None when it covers
    nothing; `soft`: it fades out over most of its width, as a wash of colour does."""
    from PIL import ImageDraw
    if not st.get("points"):
        return None
    pts, r, (x0, y0, x1, y1) = _stroke_box(st, h, w)
    if x1 <= x0 or y1 <= y0:
        return None
    shape = Image.new("L", (x1 - x0, y1 - y0), 0)
    d = ImageDraw.Draw(shape)
    local = [(x - x0, y - y0) for x, y in pts]
    if len(local) > 1:
        d.line(local, fill=255, width=max(1, int(round(2 * r))), joint="curve")
    for x, y in local:
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    box = (slice(y0, y1), slice(x0, x1))
    deep = ndi.distance_transform_edt(np.asarray(shape) > 0)
    deep = np.clip(deep / max(3.0, (0.8 if soft else 0.45) * r), 0, 2)
    ragged = 0.45 * (grain[0][box] - 0.5)
    if st.get("kind") != "rub":                               # a rub-out is cleaner, so it does what it is told
        ragged += min(1.0, r / 20) * (1.5 * grain[1][box] - 0.9)
    ragged *= np.clip(1.5 * deep, 0, 1) * np.clip(2.4 - 1.5 * deep, 0, 1)                        # its edge, not its middle
    return box, smoothstep(*((0.05, 1.0) if soft else (0.2, 0.75)), deep + ragged).astype(np.float32)


def stroke_masks(strokes, kinds, h: int, w: int, grain, base: dict | None = None) -> tuple[dict, dict, np.ndarray]:
    """The strokes of these `kinds` taken in order: what of each kind shows, 0..1 (its stroke's thickness, ragged at the
    edge), the same with nothing covered, and which orchard's rows stand where. A stroke is {"kind", "size": its radius
    in pixels, "thick": 0..1, "points": [[x, y], ...] in fractions of the map's width and height} and

      "over"   true: it takes the place of what is there; false or left out: it mixes with it
      "only"   for a rub-out (kind "rub"), the one kind it takes away ("" or left out: every kind)
      "all"    for a rub-out, the whole map and not a stroke

    What a stroke takes the place of is covered and not lost: rub out only the dead grass brushed over a wood, and the
    wood is there again. `grain` (_grain) makes the edges ragged; `base` is what is there before any stroke (the woods
    read from a picture)."""
    masks = {k: np.array(v, np.float32, copy=True) for k, v in (base or {}).items() if v is not None}
    cover: dict[tuple[str, str], np.ndarray] = {}             # (a kind, the kind over it): how much of it is covered
    last = np.full((h, w), -1, np.int32)
    for number, st in enumerate(strokes):
        kind, only = st.get("kind"), st.get("only") or ""
        if kind != "rub" and kind not in kinds:
            continue
        if kind == "rub" and st.get("all"):
            box, m = (slice(0, h), slice(0, w)), np.float32(1)
        else:
            got = _stroke_mask(st, h, w, grain)
            if got is None:
                continue
            box, m = got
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
        if kind == "orchard":                                 # its rows run along its own stroke
            last[box] = np.where((m > 0.5) | ((last[box] < 0) & (m > 0)), number, last[box])
    seen = {k: v.copy() for k, v in masks.items()}
    for (under, _), c in cover.items():
        seen[under] *= 1 - c
    return seen, masks, last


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


def _fill(much: float, near: np.ndarray, hills: np.ndarray, hollow, forest, seed: int) -> dict:
    """Foliage that comes by itself, by the lie of the land: how thick each kind stands, 0..1, before any stroke."""
    h, w = hills.shape
    rng = np.random.default_rng([int(seed) + 7919, 59])
    broad, patch = _noise(rng, (h, w), 22), _noise(rng, (h, w), 7)
    low = np.clip(near + (0 if hollow is None else hollow), 0, 1)
    open_ = 1 - np.clip(1.6 * hills, 0, 1)
    room = 1 - np.clip(1.5 * forest, 0, 1) if forest is not None else 1.0
    lie = 0.65 * broad + 0.35 * patch
    top = 0.6 - 0.28 * much                                   # the more there is, the further its patches spread
    thick = 0.45 + 0.55 * much
    grass = (0.35 + 0.5 * much) * smoothstep(top, top + 0.16, lie) * open_
    scrub = thick * np.clip(1.2 * low + 0.6 * smoothstep(top + 0.02, top + 0.2, 1 - lie), 0, 1)
    scrub *= smoothstep(0.62 - 0.4 * much, 0.85 - 0.4 * much, patch + 0.35 * low)
    trees = thick * low * smoothstep(0.62 - 0.35 * much, 0.84 - 0.35 * much, 0.5 * (1 - broad) + 0.5 * patch + 0.1)
    return dict(grass=grass * room, scrub=scrub * room, trees=trees * room)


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
                  forest: np.ndarray | None = None, green: bool = True, bare: np.ndarray | None = None,
                  damp: np.ndarray | None = None, hollow: np.ndarray | None = None, fill: float = 0.0) -> np.ndarray:
    """Dead foliage brushed onto a painted map (float RGB, before the grid and the game's colours); a new picture.

    strokes  as stroke_masks takes them, the last on top: thick woods (a canopy of crowns packed close, living green
             or, without `green`, dead and grey), dead trees (groves of dark dabs, pale grey on dark ground), dry scrub
             (a fine olive-brown stipple), dead grass (a straw tone combed by the wind), burnt woods (charred snags on ash-dark ground), a dead
             orchard (rows along the stroke), and rubbing out, one kind or all of them
    hills, water, acc, towns  the ground it is painted on, as paint_map takes them: nothing grows on water or in a
             town, and with `gather` trees and scrub keep to the draws and the foot of the hills, thinning on the tops
    forest   thick woods there before any stroke, 0..1 (read from a picture's green): brushing adds to it, rubbing out
             takes it away
    bare, damp  where nothing grows (a road, a river), and the ground by a river, where trees and scrub gather (paint_lines)
    fill     0: only what is brushed. More, up to 1: foliage that comes by itself and lies under every stroke: scrub in
             the draws, in the `hollow`s (0..1) and by the rivers, trees at the foot of the hills, grass on the plains
    """
    out = np.array(img, float, copy=True)
    if not strokes and forest is None and fill <= 0:
        return out
    H, W = out.shape[:2]

    def chance(kind, use=0):
        return np.random.default_rng([int(seed) + 7919, list(FOLIAGE).index(kind), use])

    hl = None if hills is None else np.asarray(hills, float)
    near = np.zeros((H, W))                                   # the foot of the hills, the draws and the rivers
    if hl is not None:
        near += np.clip(4.0 * (ndi.gaussian_filter(hl, 6) - hl), 0, 1)
    if acc is not None:
        a = np.log1p(np.maximum(np.asarray(acc, float), 0))
        near += np.clip(ndi.gaussian_filter(a / (np.percentile(a, 99.5) + 1e-9), 1.0) ** 2, 0, 1)
    if damp is not None:
        near += damp
    base = dict(woods=forest)
    if fill > 0:
        base.update(_fill(float(min(fill, 1.0)), near, hl if hl is not None else np.zeros((H, W)), hollow, forest, seed))
    masks, whole, rows = stroke_masks(strokes, FOLIAGE, H, W, _grain(seed, list(FOLIAGE).index("rub"), H, W), base=base)
    if not masks:
        return out
    _patches(masks, whole, lambda kind: _noise(chance(kind, 1), (H, W), 5))
    keep = _clear(H, W, water, towns)
    if bare is not None:
        keep *= 1 - np.clip(1.6 * bare, 0, 1)
    lean = np.ones((H, W))
    if gather:
        lean = 0.5 + 0.5 * np.clip(near, 0, 1)
        if hl is not None:
            lean *= 1 - 0.3 * hl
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


# ---------------------------------------------------------------- roads and rivers, drawn by hand

LINES = {"road": "Broken highway", "track": "Dirt track", "river": "River", "dry": "Dry riverbed"}


def line_paths(lines, h: int, w: int) -> list[dict]:
    """The lines as they are drawn, in pixels, a point a pixel or so: smoothed, so a shaky hand does not show, and cut
    where they were rubbed out. A line is {"kind", "size": its width in pixels, "thick": how whole a road still is, 0..1,
    "points"}; a rub-out among them {"kind": "rub", "size": its radius, "points", "only": the one kind it cuts}."""
    out: list[dict] = []
    for st in lines:
        if st.get("kind") == "rub" and st.get("all"):
            out = [p for p in out if (st.get("only") or p["kind"]) != p["kind"]]
        if not st.get("points"):
            continue
        pts = np.array([(float(x) * w, float(y) * h) for x, y in st["points"]])
        step = np.hypot(*np.diff(pts, axis=0).T) if len(pts) > 1 else np.zeros(0)
        far = np.concatenate([[0.0], np.cumsum(step)])
        if st.get("kind") == "rub":
            at = np.linspace(0, far[-1], max(2, int(far[-1] / max(1.0, st["size"] / 4)) + 1))
            rub = np.stack([np.interp(at, far, pts[:, c]) for c in (0, 1)], 1)
            cut = []
            for p in out:
                if (st.get("only") or p["kind"]) != p["kind"]:
                    cut.append(p)
                    continue
                d = np.hypot(p["at"][:, None, 0] - rub[None, :, 0], p["at"][:, None, 1] - rub[None, :, 1]).min(1)
                lab, n = ndi.label(d > st["size"])
                for i in range(1, n + 1):
                    sel = lab == i
                    if sel.sum() > 2:
                        cut.append(dict(p, at=p["at"][sel], part=p["part"][sel], whole=p["whole"][sel]))
            out = cut
            continue
        if st.get("kind") not in LINES or far[-1] < 2:
            continue
        n = int(far[-1]) + 2
        at = np.stack([np.interp(np.linspace(0, far[-1], n), far, pts[:, c]) for c in (0, 1)], 1)
        rng = np.random.default_rng([abs(int(v * 7919)) for v in at[0]] + [len(at)])
        wide = max(1.0, float(st.get("size", 4)))
        soft = min(10.0, n / 8)
        wander = 0.0
        for reach, far_off in ((6, 0.2 * wide + 0.6), (18, 0.45 * wide + 1.5)):
            bend = ndi.gaussian_filter1d(rng.standard_normal((n, 2)), min(reach, n / 6), axis=0, mode="nearest")
            wander = wander + bend * far_off * (0.45 if st["kind"] == "road" else 1.0) / max(bend.std(), 1e-9)
        ends = np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / 12.0)[:, None]        # it ends where it was let go
        smooth = ndi.gaussian_filter1d(at, soft, axis=0, mode="nearest")
        at = at * (1 - ends) + (smooth + wander) * ends
        gone = ndi.gaussian_filter1d(rng.standard_normal(n), 6, mode="nearest")
        gone = np.argsort(np.argsort(gone)) / n                # each stretch's turn to be buried, evenly 0..1
        left = 0.7 * (1 - float(np.clip(st.get("thick", 0.7), 0, 1)))
        out.append(dict(kind=st["kind"], wide=wide, at=at, part=np.linspace(0, 1, n),
                        whole=smoothstep(left - 0.12, left + 0.18, gone) if left > 0 else np.ones(n)))
    return out


def _ink(paths, h: int, w: int, width, worn: bool = True) -> np.ndarray:
    """The paths drawn with soft edges, 0..1; width(path) gives their width at each point. `worn`: each stretch as faint
    as it is buried."""
    from PIL import ImageDraw
    big = Image.new("L", (w * 3, h * 3), 0)
    d = ImageDraw.Draw(big)
    for p in paths:
        r = np.broadcast_to(np.asarray(width(p), float), len(p["at"])) * 1.5
        at = p["at"] * 3 + 1.5
        ink = np.round(255 * p["whole"]).astype(int) if worn else np.full(len(at), 255)
        for i, (x, y) in enumerate(at):
            if ink[i] > 2:
                d.ellipse([x - r[i], y - r[i], x + r[i], y + r[i]], fill=int(ink[i]))
    return np.asarray(big.resize((w, h), Image.BOX), np.float32) / 255.0


def _later(a: np.ndarray) -> np.ndarray:
    """The picture moved a pixel down and right: where the light, from the north-west, has not come yet."""
    out = np.zeros_like(a)
    out[1:, 1:] = a[:-1, :-1]
    return out


def paint_lines(img: np.ndarray, lines, *, seed: int = 11, water: np.ndarray | None = None, towns=()):
    """Roads and rivers drawn onto a painted map: (a new picture, where nothing grows for them 0..1, the ground by the
    rivers 0..1), the last two None with no lines. A broken highway is dark on pale ground and pale on dark, with
    stretches of it buried; a dirt track is thin and more broken; a river widens the way it was drawn and runs into the
    sea; a dry riverbed is pale sand between its banks. Roads stop at a town's edge and at the water."""
    H, W = img.shape[:2]
    paths = line_paths(lines, H, W)
    if not paths:
        return img, None, None
    out = np.array(img, float, copy=True)
    rng = np.random.default_rng([int(seed) + 7919, 41])
    speck = (0.88 + 0.24 * rng.random((H, W)))[..., None]
    pale = smoothstep(45.0, 100.0, ndi.gaussian_filter(out.mean(-1), 9))[..., None]
    rough = np.clip(0.55 + 0.9 * _noise(rng, (H, W), 1.2), 0, 1)                              # no edge is ruled
    dry = _clear(H, W, water)
    street = dry * _clear(H, W, None, towns, 1.3, 1.9)
    bare, damp = np.zeros((H, W)), np.zeros((H, W))
    of = {k: [p for p in paths if p["kind"] == k] for k in LINES}

    def grow(p):
        return p["wide"] * (0.55 + 0.45 * p["part"])

    if of["dry"]:
        bed = _ink(of["dry"], H, W, grow, False) * dry
        sand = out * 0.35 + np.array([172.0, 154, 124]) * 0.65 * (0.75 + 0.25 * pale)
        out = mix(out, sand * speck, 0.85 * bed)
        for side in (-1, 1):                                  # threads of the last water
            def off(p, side=side):
                t = np.arange(len(p["at"]))
                n = np.gradient(ndi.gaussian_filter1d(p["at"], 2, axis=0, mode="nearest"), axis=0)
                n = np.stack([-n[:, 1], n[:, 0]], 1) / np.maximum(np.hypot(*n.T), 1e-6)[:, None]
                return dict(p, at=p["at"] + n * (side * 0.26 * grow(p) * np.sin(t / (6.0 + p["wide"]) + side))[:, None])
            thin = _ink([off(p) for p in of["dry"] if p["wide"] >= 4], H, W, lambda p: 0.8, False) * dry
            out = out * (1 - 0.3 * thin)[..., None]
        out = out * (1 - 0.5 * np.clip(bed - _later(bed), 0, 1) + 0.28 * np.clip(_later(bed) - bed, 0, 1))[..., None]
        bare, damp = np.maximum(bare, bed), np.maximum(damp, 0.6 * np.clip(2.2 * ndi.gaussian_filter(bed, 5), 0, 1))
    if of["river"]:
        bed = _ink(of["river"], H, W, grow, False) * dry
        bank = _ink(of["river"], H, W, lambda p: grow(p) + 3.0, False) * dry
        deep = _ink(of["river"], H, W, lambda p: 0.55 * grow(p), False)
        out = mix(out, out * 0.55 + np.array([140.0, 128, 106]) * 0.45, 0.5 * bank)
        stream = mix(np.broadcast_to(np.array([54.0, 64, 62]), out.shape), np.broadcast_to(np.array([27.0, 34, 47]), out.shape), deep)
        out = mix(out, stream * speck, 0.95 * bed)
        out = out * (1 - 0.35 * np.clip(bed - _later(bed), 0, 1) + 0.22 * np.clip(_later(bed) - bed, 0, 1))[..., None]
        bare, damp = np.maximum(bare, bed), np.maximum(damp, np.clip(2.2 * ndi.gaussian_filter(bed, 6), 0, 1))
    if of["track"]:
        way = _ink(of["track"], H, W, lambda p: max(1.0, 0.45 * p["wide"])) * street
        out = mix(out, out * (0.6 * pale + 1.55 * (1 - pale)) * speck, 0.85 * way * rough)
        bare = np.maximum(bare, way)
    if of["road"]:
        way = _ink(of["road"], H, W, lambda p: p["wide"]) * street
        edge = _ink(of["road"], H, W, lambda p: p["wide"] + 2.0) * street
        out = mix(out, out * (0.74 * pale + 1.25 * (1 - pale)), 0.6 * edge)
        tar = np.array([46.0, 44, 44]) * pale + np.array([104.0, 98, 90]) * (1 - pale)
        out = mix(out, tar * speck, 0.92 * way * rough)
        worn = _ink([p for p in of["road"] if p["wide"] >= 3], H, W, lambda p: 0.28 * p["wide"]) * street
        out = out * (1 + 0.35 * worn)[..., None]
        bare = np.maximum(bare, edge)
    return out, bare, damp


# ---------------------------------------------------------------- the ground's own kinds and colours, brushed on

GROUNDS = {"red": "Red earth", "salt": "Salt flat", "sand": "Sand dunes", "mud": "Cracked mud", "ash": "Ash",
           "glow": "Glowing ground"}
SWATCHES = {                                          # its colours, darkest to lightest, and how much of the ground's own stays
    "red": ([(28, 14, 10), (84, 42, 28), (136, 78, 54), (184, 134, 102)], 0.25),
    "salt": ([(58, 57, 57), (126, 124, 121), (174, 170, 162), (214, 210, 200)], 0.2),
    "sand": ([(52, 38, 22), (128, 100, 62), (178, 146, 96), (216, 190, 142)], 0.1),
    "mud": ([(28, 20, 15), (82, 64, 49), (122, 100, 78), (156, 134, 108)], 0.15),
    "ash": ([(10, 10, 11), (34, 33, 34), (58, 56, 56), (92, 89, 87)], 0.12),
    "glow": ([(9, 12, 8), (32, 40, 25), (58, 70, 42), (96, 110, 66)], 0.25)}
LUMA = np.array([0.299, 0.587, 0.114])


def _luma(a: np.ndarray) -> np.ndarray:
    return (a * LUMA).sum(-1, keepdims=True)


def _plates(rng, h: int, w: int, size: float, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
    """How far each pixel is from the crack between the two plates of dried ground it lies nearest, in pixels."""
    from scipy.spatial import cKDTree
    gy, gx = np.mgrid[-size:h + size:size, -size:w + size:size]
    seeds = np.stack([gy.ravel(), gx.ravel()], 1) + rng.uniform(-0.42, 0.42, (gy.size, 2)) * size
    d, _ = cKDTree(seeds).query(np.stack([ys, xs], 1), k=2)
    return d[:, 1] - d[:, 0]


def paint_grounds(img: np.ndarray, strokes, *, seed: int = 11, water: np.ndarray | None = None, towns=()) -> np.ndarray:
    """The ground itself brushed over with another kind (GROUNDS): each takes the colours of that kind by the ground's own
    light and shade, so the hills stay, and a grain of its own: dunes, plates of dried mud, salt's pale seams, ash
    blown into drifts, pools that glow. The last stroke takes the place of the others; none on water or in a town.
    Strokes are as stroke_masks takes them; any of another kind are passed over."""
    mine = [dict(st, over=True) for st in strokes if st.get("kind") in GROUNDS
            or (st.get("kind") == "rub" and (st.get("only") or "red") in GROUNDS)]
    if not any(st["kind"] in GROUNDS for st in mine):
        return img
    H, W = img.shape[:2]
    out = np.array(img, float, copy=True)
    seen, _, _ = stroke_masks(mine, GROUNDS, H, W, _grain(seed, 43, H, W))
    keep = _clear(H, W, water, towns)
    bright = _luma(out)[..., 0]
    land = bright[keep > 0.9] if (keep > 0.9).any() else bright
    lo, hi = np.percentile(land, 1), np.percentile(land, 99)
    for kind, m in seen.items():
        m = m * keep
        ys, xs = np.nonzero(m > 0.003)
        if not len(ys):
            continue
        rng = np.random.default_rng([int(seed) + 7919, 44, list(GROUNDS).index(kind)])
        here = out[ys, xs]
        t = np.clip((bright[ys, xs] - lo) / max(hi - lo, 1.0), 0, 1)
        stops, own = SWATCHES[kind]
        tone = np.ones(len(ys))
        if kind == "sand":                                    # dunes: a long lit slope, a short dark one, all one way
            bend = _noise(rng, (H, W), 16)[ys, xs] * 5.0 + _noise(rng, (H, W), 5)[ys, xs] * 1.1
            f = (xs * 0.86 + ys * 0.5) / 7.5 + bend
            f = f - np.floor(f)
            tone = np.where(f < 0.72, 0.94 + 0.24 * f / 0.72, 0.74 + 0.2 * (f - 0.72) / 0.28)
            t = 0.25 + 0.75 * t
        elif kind == "mud":
            crack = smoothstep(1.5, 0.3, _plates(rng, H, W, 10.0, ys, xs)) * smoothstep(0.38, 0.62, _noise(rng, (H, W), 9)[ys, xs])
            tone = (0.9 + 0.2 * _noise(rng, (H, W), 5)[ys, xs]) * (1 - 0.42 * crack)
        elif kind == "salt":                                  # nearly flat and pale; seams of it stand up between the plates
            seam = smoothstep(1.4, 0.3, _plates(rng, H, W, 17.0, ys, xs)) * smoothstep(0.42, 0.66, _noise(rng, (H, W), 12)[ys, xs])
            t = 0.4 + 0.6 * t
            tone = (0.9 + 0.2 * _noise(rng, (H, W), 8)[ys, xs]) * (1 + 0.12 * seam)
        elif kind == "ash":
            drift = _noise(rng, (H, W), 7)[ys, xs]
            tone = 0.75 + 0.5 * drift + 0.5 * (rng.random((H, W))[ys, xs] > 0.985)
        elif kind == "red":
            tone = 0.94 + 0.12 * _noise(rng, (H, W), 4)[ys, xs]
        cols = np.array(stops, float)
        new = np.stack([np.interp(t, np.linspace(0, 1, len(cols)), cols[:, c]) for c in range(3)], -1)
        new = (new * (1 - own) + here * own) * tone[:, None]
        if kind == "glow":                                    # pools of it, brightest in the middle, and sparks between
            pool = _noise(rng, (H, W), 6)[ys, xs]
            halo, lit = smoothstep(0.5, 0.72, pool), smoothstep(0.66, 0.78, pool)
            new = new * (1 - 0.6 * halo)[:, None] + np.array([84.0, 116, 44]) * 0.6 * halo[:, None]
            new = new * (1 - 0.85 * lit)[:, None] + np.array([138.0, 172, 72]) * 0.85 * lit[:, None]
            spark = rng.random((H, W))[ys, xs] > 0.996 - 0.02 * halo
            new = np.where(spark[:, None], np.array([150.0, 184, 88]), new)
        out[ys, xs] = mix(here, new, m[ys, xs])
    return out


def paint_tints(img: np.ndarray, strokes, *, seed: int = 11, water: np.ndarray | None = None) -> np.ndarray:
    """The colour brush: what is under a stroke, foliage too, takes its colour ("colour": [r, g, b]) as strongly as the
    stroke says and keeps its own light and shade; a dark colour darkens a little, a pale one lightens. Water is left
    alone unless the stroke has "water". Strokes of another kind are passed over."""
    mine = [st for st in strokes if st.get("kind") == "tint" or (st.get("kind") == "rub" and (st.get("only") or "tint") == "tint")]
    if not any(st["kind"] == "tint" for st in mine):
        return img
    H, W = img.shape[:2]
    grain, dry = _grain(seed, 47, H, W), _clear(H, W, water)
    how, col = np.zeros((H, W)), np.zeros((H, W, 3))          # how strongly, and the colour times that
    for st in mine:
        if st["kind"] == "rub" and st.get("all"):
            how[:], col[:] = 0, 0
        got = _stroke_mask(st, H, W, grain, soft=True)
        if got is None:
            continue
        box, m = got
        how[box] *= 1 - m
        col[box] *= (1 - m)[..., None]
        if st["kind"] == "tint":
            a = m * float(np.clip(st.get("thick", 0.6), 0, 1)) * (1.0 if st.get("water") else dry[box])
            how[box] += a
            col[box] += a[..., None] * np.array(st.get("colour", (132, 72, 44)), float)
    ys, xs = np.nonzero(how > 0.003)
    if not len(ys):
        return img
    out = np.array(img, float, copy=True)
    here = out[ys, xs]
    a = (how[ys, xs] * (0.8 + 0.2 * grain[0][ys, xs]))[:, None]
    want = col[ys, xs] / how[ys, xs][:, None]
    light = _luma(here)
    gain = 1 + a * (np.clip(((_luma(want) + 20) / 125.0) ** 0.7, 0.5, 1.5) - 1)
    out[ys, xs] = light * gain + (here - light) * (1 - a) + (want - _luma(want)) * a * np.clip(light / 100.0, 0.15, 0.95)
    return out


LOOKS = {                                             # a look for the whole map, and what it does to the colours
    "": ("As painted", {}),
    "fallout1": ("Fallout 1: dark, olive", dict(warm=0.0, green=0.025, sat=0.85, bright=-0.06, contrast=1.08, shadows=(62, 68, 34))),
    "fallout2": ("Fallout 2: warm tan", dict(warm=0.08, sat=1.2, bright=0.02, highlights=(235, 200, 140))),
    "winter": ("Nuclear winter", dict(warm=-0.14, sat=0.45, bright=0.08, contrast=0.9, highlights=(200, 215, 240), shadows=(40, 50, 70))),
    "scorched": ("Scorched", dict(warm=0.17, sat=1.35, contrast=1.15, bright=-0.02, shadows=(90, 25, 10))),
    "glow": ("The Glow", dict(green=0.07, warm=0.02, sat=1.05, bright=-0.03, shadows=(24, 56, 14), highlights=(200, 220, 160))),
    "faded": ("Old faded print", dict(warm=0.04, sat=0.5, bright=0.05, contrast=0.85, shadows=(70, 56, 40)))}


def paint_look(img: np.ndarray, name: str, much: float = 1.0) -> np.ndarray:
    """The whole map given one of LOOKS, `much` of the way."""
    do = LOOKS.get(name, LOOKS[""])[1]
    if not do or much <= 0:
        return img
    x = img / 255.0
    light = _luma(x)
    x = light + (x - light) * do.get("sat", 1.0)
    warm, green = do.get("warm", 0.0), do.get("green", 0.0)
    x = x * np.array([1 + warm - green / 2, 1 + green, 1 - warm - green / 2])
    x = (x - 0.5) * do.get("contrast", 1.0) + 0.5 + do.get("bright", 0.0)
    light = np.clip(_luma(x), 0, 1)
    for c, w in ((do.get("shadows"), 1 - light), (do.get("highlights"), light)):
        if c is not None:
            c = np.array(c, float) / 255.0
            x = x + (c - c.mean()) * w * 0.5
    return img * (1 - much) + np.clip(x * 255.0, 0, 255) * much


# ---------------------------------------------------------------- hills and water, raised and laid by hand

SHAPES = {"hills": "Hills", "flat": "Flat ground", "lake": "Water", "land": "Dry land"}


def shape_ground(m: np.ndarray, water: np.ndarray, strokes, *, seed: int = 11) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(hills 0..1, water, how far the picture's own detail is smoothed away 0..1) with the ground shaped by hand: hills
    raised as high as the stroke is thick (in the water, an island), ground made flat, water laid, water made dry
    land. The last stroke takes the place of the others, and a rub-out gives back what the picture has."""
    H, W = m.shape
    if not any(st.get("kind") in SHAPES for st in strokes):
        return m, water, np.zeros((H, W))
    mine = [dict(st, over=True, thick=1.0 if st.get("kind") in ("lake", "land") else st.get("thick", 0.7)) for st in strokes]
    seen, _, _ = stroke_masks(mine, SHAPES, H, W, _grain(seed, 53, H, W))        # water is there or it is not
    none = np.zeros((H, W))
    up, flat, lake, land = (seen.get(k, none) for k in SHAPES)
    water = (water | (lake > 0.5)) & ~(land > 0.5) & ~(up > 0.1)
    made = np.clip(up + flat + land + lake, 0, 1)
    m = np.maximum(m * (1 - np.clip(flat + land, 0, 1)), up)
    m = np.where(water, 0.0, m)
    return m, water, made * (1 - up) * ~water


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
