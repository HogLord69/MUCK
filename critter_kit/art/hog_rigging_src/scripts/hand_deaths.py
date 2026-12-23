"""The special deaths of GoatBoy's female NCR Ranger, on the body skeleton (critter_maker_src/scripts/hog_body.py).

hog_body.death() asks this for a woman's death: her body's fall is GoatBoy's, posed by hand (build/hog_rig/hand_f/
ncr_ranger.npz, bake_hand_moves.py), and the cuts, the gore and the pieces that fly stay the kit's own. Four of the
seven are hers: BD, BF, BG, BI. Her explosion and her melting are made of her own model's pieces, and she has no
charred death: those stay the kit's.

    HAND_MOVES=AA,BD     only these codes by hand (hand_moves.py), the rest the kit's own; HAND_MOVES=0: none

(Blender's Python reads this too: numpy only.)"""
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.normpath(os.path.join(HERE, "..", "..", "..", "build", "hog_rig", "hand_f", "ncr_ranger.npz"))
# code -> (her move, its frames, the kit's frame it is matched at, hers then): the arm and the head come off in BF
# just where hers do, so its first frames are shown one for one and what follows is spread over the rest
DEATHS = {"BD": ("crit_big_hole", 22, 0, 1), "BF": ("crit_rip", 24, 5, 6), "BG": ("crit_burst", 17, 0, 1),
          "BI": ("crit_cut_half", 11, 0, 1)}
TO = np.array([[0.0, -1, 0], [1, 0, 0], [0, 0, 1]])    # the Ranger (facing +x, left at +y) to the skeleton (+y, left -x)
TRUNK = {"Bip01 Pelvis": ("root.x",), "Bip01 Spine": ("root.x", "spine_02.x"), "Bip01 Spine1": ("spine_02.x",),
         "Bip01 Spine2": ("spine_03.x",), "Bip01 Neck": ("spine_03.x", "neck.x"), "Bip01 Neck1": ("neck.x",),
         "Bip01 Head": ("head.x",)}
LIMBS = [(a.format(S), by.format(s), p and p.format(s), q and q.format(s)) for S, s in (("L", "l"), ("R", "r")) for a, by, p, q in (
    ("Bip01 {} Clavicle", "shoulder.{}", "shoulder.{}", "c_arm_twist_offset.{}"),
    ("Bip01 {} UpperArm", "arm_stretch.{}", "c_arm_twist_offset.{}", "forearm_stretch.{}"),
    ("Bip01 {} Forearm", "forearm_stretch.{}", "forearm_stretch.{}", "hand.{}"),
    ("Bip01 {} Hand", "hand.{}", None, None),
    ("Bip01 {} Thigh", "thigh_stretch.{}", "thigh_twist.{}", "leg_stretch.{}"),
    ("Bip01 {} Calf", "leg_stretch.{}", "leg_stretch.{}", "foot.{}"),
    ("Bip01 {} Foot", "foot.{}", None, None), ("Bip01 {} Toe0", "toes_01.{}", None, None))]
NEXT = {"Clavicle": "UpperArm", "UpperArm": "Forearm", "Forearm": "Hand", "Thigh": "Calf", "Calf": "Foot"}


def _turn(a, b):
    """The smallest turn that brings the direction a to b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), a @ b
    if c < -0.999999:
        x = np.cross(a, [1.0, 0, 0] if abs(a[0]) < 0.9 else [0, 1.0, 0])
        x /= np.linalg.norm(x)
        return 2 * np.outer(x, x) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def _mean(turns):
    u, _, vt = np.linalg.svd(sum(turns))
    return u @ np.diag([1, 1, np.linalg.det(u @ vt)]) @ vt


def _worlds(local, parent):
    W = {}

    def world(b):
        if b not in W:
            p = parent.get(b)
            W[b] = local[b] if p not in local else world(p) @ local[b]
        return W[b]
    for b in local:
        world(b)
    return W


class _Hers:
    def __init__(self):
        self.z = np.load(DATA)
        self.at = {str(b): i for i, b in enumerate(self.z["bones"])}
        self.rest = self._pose(self.z["rest"])

    def _pose(self, m):
        out = {}
        for b, i in self.at.items():
            q = np.eye(4)
            r = m[i][:3, :3].astype(float)
            q[:3, :3] = TO @ (r / np.linalg.norm(r, axis=0)) @ TO.T
            q[:3, 3] = TO @ m[i][:3, 3]
            out[b] = q
        return out

    def frame(self, move, f):
        """Her bones at a frame of a move, part way between two where f falls between them"""
        frames = list(self.z["f_ncr_" + move])
        i = min(int(np.floor(f)), frames[-1])
        a = self._pose(self.z["m_ncr_" + move][frames.index(i)])
        if f <= i or i + 1 not in frames:
            return a
        b, t = self._pose(self.z["m_ncr_" + move][frames.index(i + 1)]), f - i
        out = {}
        for n in a:
            m = np.eye(4)
            m[:3, :3] = _mean([a[n][:3, :3] * (1 - t), b[n][:3, :3] * t])
            m[:3, 3] = a[n][:3, 3] * (1 - t) + b[n][:3, 3] * t
            out[n] = m
        return out


    def bend(self, i):
        """How each bone of her upper half, cut off, has given by its frame i, from where it was at the cut"""
        out = {}
        for b in self.at:
            if "bend_" + b in self.z:
                m = self.z["bend_" + b][i].astype(float)
                out[b] = np.eye(4)
                out[b][:3, :3], out[b][:3, 3] = TO @ m[:3, :3] @ TO.T, TO @ m[:3, 3]
        return out


_hers = None


def wanted(code, sex):
    use = os.environ.get("HAND_MOVES", "")
    return sex == "f" and code in DEATHS and (not use or code in use.split(",")) and os.path.isfile(DATA)


def moments(code, n):
    _, own, k, f = DEATHS[code]
    return np.interp(np.arange(n), [0, k, n - 1] if k else [0, n - 1], [1, f, own] if k else [1, own])


def poses(code, stand, rest, parent, n):
    """n poses ({node: its 4x4 in its parent}) of her death. stand: the kit's standing pose, whose lengths and fingers
    are kept; rest: {node: 4x4 in the world} at the skeleton's rest, as hers is at hers"""
    global _hers
    _hers = _hers or _Hers()
    move, R, H = DEATHS[code][0], _hers.rest, rest
    # the kit's deaths hold the shoulders 5 units further out than the body has them, which shows as arms too long once
    # they are thrown out: back to where the body has them
    stand = dict(stand)
    for s in "LR":
        at = np.linalg.inv(H[f"Bip01 {s} Clavicle"]) @ H[f"Bip01 {s} UpperArm"]
        stand[f"Bip01 {s} UpperArm"] = np.block([[stand[f"Bip01 {s} UpperArm"][:3, :3], at[:3, 3:]], [0, 0, 0, 1]])
    first = _worlds(stand, parent)
    feet = [f"Bip01 {s} {b}" for s in "LR" for b in ("Foot", "Toe0")]
    floor = min(first[b][2, 3] for b in feet)
    scale = H["Bip01 Pelvis"][2, 3] / R["root.x"][2, 3]
    body = [b for b in stand if b not in ("Bip01", "Bip01 NonAccum", "Weapon", "HeadAnims")]
    order = sorted(stand, key=lambda b: _depth(b, parent))

    def built(S):
        turns = {}
        for bone, by in TRUNK.items():
            turns[bone] = _mean([S[b][:3, :3] @ R[b][:3, :3].T for b in by]) @ H[bone][:3, :3]
        for bone, by, a, b in LIMBS:
            turns[bone] = S[by][:3, :3] @ R[by][:3, :3].T @ H[bone][:3, :3]
            if a:                                        # the limb to point just where hers does
                side, part = bone.split()[1:]
                along = turns[bone] @ np.linalg.inv(H[bone][:3, :3]) @ (
                    H[f"Bip01 {side} {NEXT[part]}"][:3, 3] - H[bone][:3, 3])
                turns[bone] = _turn(along, S[b][:3, 3] - S[a][:3, 3]) @ turns[bone]
        W = {}
        for b in order:
            p = parent.get(b)
            W[b] = stand[b].copy() if p not in stand else W[p] @ stand[b]
            if b in turns:
                W[b][:3, :3] = turns[b]
        # as far from where they stand as hers, and as high: by her feet while she is on them, by her hips once down
        hip = S["root.x"][:3, 3] * scale
        hip[:2] -= R["root.x"][:2, 3] * scale
        at = hip - W["Bip01 Pelvis"][:3, 3]
        lowest = min((S[f"foot.{s}"][2, 3] - R[f"foot.{s}"][2, 3]) * scale + H[f"Bip01 {s.upper()} Foot"][2, 3]
                     - W[f"Bip01 {s.upper()} Foot"][2, 3] for s in "lr")
        up = float(np.clip((S["root.x"][2, 3] - 0.10) / 0.12, 0, 1))
        at[2] = lowest * up + at[2] * (1 - up)
        for m in W.values():
            m[:3, 3] += at
        return W

    out, cut = [], None
    for k, f in enumerate(moments(code, n)):
        W = built(_hers.frame(move, f))
        if code == "BI":                                 # the upper half goes its own way, giving as it lands
            part = _below("Bip01 Spine", parent)
            cut = cut or (_hers.frame(move, f), W)
            T = _hers.z["top_ncr_" + move]
            i = min(int(round(f)), len(T)) - 1
            bend = _hers.bend(i)
            U = built({b: bend[b] @ m if b in bend else m for b, m in cut[0].items()})
            # the cut end goes where hers does, the rest hangs from it
            end = bend["root.x"].copy()
            end[:3, 3] *= scale
            off = (end @ cut[1]["Bip01 Spine"])[:3, 3] - U["Bip01 Spine"][:3, 3]
            upper = {b: U[b] for b in part}
            for m in upper.values():
                m[:3, 3] += off
            by = np.eye(4)
            by[:3, :3] = TO @ T[i][:3, :3] @ TO.T
            by[:3, 3] = TO @ T[i][:3, 3] * scale
            W.update({b: by @ m for b, m in upper.items()})
            halves = [[b for b in body if b in part], [b for b in body if b not in part]]
        else:
            halves = [body]
        for half in halves:                              # nothing through the ground
            low = floor - min(W[b][2, 3] for b in half)
            if low > 0:
                for b in (half if len(halves) > 1 else W):
                    W[b][2, 3] += low
        out.append({b: m if parent.get(b) not in W else np.linalg.inv(W[parent[b]]) @ m for b, m in W.items()})
    return out


def _depth(b, parent):
    return 0 if b not in parent else 1 + _depth(parent[b], parent)


def _below(top, parent):
    out = set()
    for b in parent:
        p = b
        while p in parent and p != top:
            p = parent[p]
        if p == top:
            out.add(b)
    return out


def landed(code, n):
    """The frame she is down by: the blood spreads under her from it"""
    down = {"BD": 19, "BF": 20, "BG": 13, "BI": 8}[code]
    return int(np.searchsorted(moments(code, n), down))


if __name__ == "__main__":                   # python -I hand_deaths.py: every death against her own
    import sys
    sys.path.insert(0, os.path.join(HERE, "..", "..", "critter_maker_src", "scripts"))
    import hog_body
    os.environ.pop("HAND_MOVES", None)
    s = hog_body.skeleton()
    name = {i: b["name"] for i, b in enumerate(s["blocks"]) if b["type"]}
    parent = {name[int(i)]: name[p] for i, p in s["parents"].items() if int(i) in name and p in name}
    hers, body = _Hers(), hog_body.standard_world()
    for code in DEATHS:
        made = hog_body.death(code, "f")
        n = len(made.poses)
        assert n == len(made.fx) == np.load(os.path.join(hog_body.DIR, "deaths_f.npz"))[code].shape[0], code
        for k, f in enumerate(moments(code, n)):
            W, S = _worlds(made.poses[k], parent), hers.frame(DEATHS[code][0], f)
            if code == "BI":                             # (cut in half, her arms go with the upper half)
                i = int(round(f)) - 1
                T = np.eye(4)
                m = hers.z["top_ncr_crit_cut_half"][i]
                T[:3, :3], T[:3, 3] = TO @ m[:3, :3] @ TO.T, TO @ m[:3, 3]
                first = hers.frame(DEATHS[code][0], 1)
                S.update({b: T @ m @ first[b] for b, m in hers.bend(i).items()})
            for bone, _, a, b in LIMBS:
                side, part = bone.split()[1:]
                if not a or part == "Clavicle":
                    continue
                d = W[f"Bip01 {side} {NEXT[part]}"][:3, 3] - W[bone][:3, 3]
                h = S[b][:3, 3] - S[a][:3, 3]
                assert d @ h > 0.999 * np.linalg.norm(d) * np.linalg.norm(h), (code, k, bone)
            for a, b in (("L UpperArm", "R UpperArm"), ("L UpperArm", "L Forearm"), ("L Forearm", "L Hand")):
                long, own = (np.linalg.norm(w[f"Bip01 {a}"][:3, 3] - w[f"Bip01 {b}"][:3, 3]) for w in (W, body))
                assert long < own * 1.12, (code, k, a, b, long, own)      # no arm longer than the body's
            assert min(W[b][2, 3] for b in W if b not in ("Bip01", "Bip01 NonAccum")) > -3, (code, k)
    print(f"{len(DEATHS)} deaths: her arms and legs lie as hers do, and nothing is through the ground")
