"""The woman's moves animated by hand (GoatBoy's female NCR Ranger, bake_hand_moves.py), turned onto FOnline 3D's
skeleton in the form hog_codes.py writes: a move a code, tick k is frame k.

    import hand_moves
    hand_moves.make("AQ", "bare", n, action)    (the move, the frames that do not draw its weapon), or None

MOVES[code] = (move, its frames, its action frame). Take a code's line out, and FOnline 3D's move (hog_codes.py CODES)
plays it again. HAND_MOVES in the environment does the same for a try: 0 for none of them, or the codes to use (AA,AB).

A move keeps its own frames where it has as many as Fallout 2's woman; where it has not, it is spread over hers, its
action frame on her action frame. The critical deaths are not here: they are bodies baked whole (bake_hog_deaths.py)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hog_moves as M  # noqa: E402
import hog_pose as F  # noqa: E402
import fo3d_pose  # noqa: E402  (hog_moves puts its folder on the path)

DATA = os.path.join(F.ROOT, "build", "hog_rig", "hand_f", "ncr_ranger.npz")
MOVES = {
    "AA": ("idle", 18, 0), "AB": ("walk", 8, 0), "AE": ("climb", 8, 0), "AK": ("pickup", 9, 3), "AL": ("use", 12, 6),
    "AN": ("dodge", 8, 1), "AO": ("hurt_front", 5, 0), "AP": ("hurt_back", 6, 0), "AQ": ("punch", 9, 3),
    "AR": ("kick", 16, 6), "AS": ("throw", 12, 4), "AT": ("run", 11, 0), "BA": ("fall_back", 10, 0),
    "BB": ("fall_front", 7, 0), "BO": ("bleed_back", 4, 0), "BP": ("bleed_front", 4, 0), "CH": ("stand_front", 10, 0),
    "CJ": ("stand_back", 16, 0), "NA": ("idle", 1, 0),
    "DA": ("knife_idle", 11, 0), "DB": ("knife_walk", 8, 0), "DC": ("knife_put_out", 4, 0),
    "DD": ("knife_put_in", 5, 0), "DE": ("knife_dodge", 8, 4), "DF": ("knife_thrust", 10, 4),
    "DG": ("knife_swing", 11, 5), "DM": ("knife_throw", 11, 4),
    "EA": ("melee_idle", 18, 0), "EB": ("melee_walk", 8, 0), "EC": ("melee_put_out", 7, 0),
    "ED": ("melee_put_in", 7, 0), "EE": ("melee_dodge", 7, 2), "EF": ("melee_thrust", 8, 4),
    "EG": ("melee_swing", 11, 7),
    "FA": ("hammer_idle", 18, 0), "FB": ("hammer_walk", 8, 0), "FC": ("hammer_put_out", 10, 0),
    "FD": ("hammer_put_in", 11, 0), "FE": ("hammer_dodge", 7, 1), "FF": ("hammer_thrust", 9, 3),
    "FG": ("hammer_swing", 14, 6),
    "GA": ("spear_idle", 16, 0), "GB": ("spear_walk", 8, 0), "GC": ("spear_put_out", 9, 0),
    "GD": ("spear_put_in", 9, 0), "GE": ("spear_dodge", 10, 2), "GF": ("spear_thrust", 9, 3),
    "GG": ("spear_thrust", 9, 3), "GM": ("spear_throw", 14, 8),
    "HA": ("gun_idle", 15, 0), "HB": ("gun_walk", 8, 0), "HC": ("gun_put_out", 5, 0), "HD": ("gun_put_in", 5, 0),
    "HE": ("gun_dodge", 8, 1), "HH": ("gun_aim", 4, 0), "HJ": ("gun_shoot", 4, 1), "HI": ("gun_put_down", 4, 0),
    "IA": ("smg_idle", 10, 0), "IB": ("gun_walk", 8, 0), "IC": ("gun_put_out", 5, 0), "ID": ("gun_put_in", 5, 0),
    "IE": ("gun_dodge", 8, 1), "IH": ("gun_aim", 4, 0), "IJ": ("smg_shoot", 4, 1), "II": ("gun_put_down", 4, 0),
    "IK": ("smg_burst", 7, 0),
    "JA": ("rifle_idle", 14, 0), "JB": ("rifle_walk", 8, 0), "JC": ("rifle_put_out", 9, 0),
    "JD": ("rifle_put_in", 9, 0), "JE": ("rifle_dodge", 7, 2), "JH": ("rifle_aim", 5, 0), "JJ": ("rifle_shoot", 4, 0),
    "JI": ("rifle_put_down", 5, 0), "JK": ("rifle_burst", 7, 0),
    "KA": ("heavy_idle", 11, 0), "KB": ("heavy_walk", 8, 0), "KC": ("heavy_put_out", 11, 0),
    "KD": ("heavy_put_in", 12, 0), "KE": ("heavy_dodge", 8, 2), "KH": ("heavy_aim", 5, 0), "KJ": ("heavy_shoot", 5, 0),
    "KI": ("heavy_put_away", 5, 0), "KK": ("heavy_burst", 8, 0), "KL": ("heavy_flame", 8, 0),
    "LA": ("minigun_idle", 9, 0), "LB": ("minigun_walk", 8, 0), "LC": ("minigun_put_out", 5, 0),
    "LD": ("minigun_put_in", 6, 0), "LE": ("minigun_dodge", 6, 1), "LH": ("minigun_aim", 4, 0),
    "LK": ("minigun_burst", 12, 0), "LI": ("minigun_put_down", 4, 0),
    "MA": ("rocket_idle", 10, 0), "MB": ("rocket_walk", 8, 0), "MC": ("rocket_put_out", 10, 0),
    "MD": ("rocket_put_in", 11, 0), "ME": ("rocket_dodge", 8, 1), "MH": ("rocket_aim", 5, 0),
    "MJ": ("rocket_shoot", 8, 3), "MI": ("rocket_put_down", 6, 0),
}
LOOPS = {c for c in MOVES if c[1] in "AB"} - {"BA", "BB"} | {"AT"}
# the frame her own sprites start a loop from, where it is not the first: the foot Fallout 2's walk and run start on
STARTS = {**{w + "walk": 5 for w in ("", "knife_", "melee_", "hammer_", "spear_", "gun_", "rifle_")}, "run": 8}
# rig -> (the Ranger's weapon, the bone it hangs from, the move and frame that show it pointed)
WEAPONS = {"knife": ("Knife", "r", "knife_thrust", 5), "club": ("Baton", "r", "melee_swing", 8),
           "hammer": ("Hammer", "l", "hammer_idle", 1), "spear": ("Spear", "r", "spear_thrust", 4),
           "pistol": ("Gun", "r", "gun_aim", 4), "smg": ("SMG", "r", "smg_shoot", 1),
           "rifle": ("Rifle", "r", "rifle_aim", 5), "flamer": ("Flamer", "l", "heavy_aim", 5),
           "minigun": ("Minigun", "r", "minigun_aim", 4), "rocket": ("Rocket", "r", "rocket_aim", 5)}
# the moment of FOnline 3D's moves hog_rebody.py (GRIP_AT, the woman's) fixes each weapon in the fist at
GRIP_AT = {"pistol": ("Pistol_Shoot", 0.53), "smg": ("Pistol_Shoot", 0.53), "rifle": ("Rifle_Shoot", 0.50),
           "knife": ("Knife_Thrust", 0.40), "club": ("Club_Swing", 0.60), "hammer": ("Sledgehammer_Fidget", 0.0),
           "spear": ("Spear_Thrust", 0.57), "flamer": ("Biggun_Shoot", 0.45), "minigun": ("Minigun_Burst", 0.50),
           "rocket": ("Bazooka_Shoot", 0.40)}
# her flamer is in her left hand, FOnline 3D's in the right: not drawn until both are on it, this far apart at the most
BOTH = 0.26
# Where her left hand is on the gun: as in this frame of a move, brought so far (in the handle's axes) onto the kit's own
# gun. Her arms are not of the kit's proportions, and the hand would drift off it as she breathes. Kept while hers is
# within the first of ON of that place (of her height), and let go of by the second.
HOLD = {"rifle": ("rifle_aim", 5, (0, 1.2, 0)), "flamer": ("heavy_aim", 5, (0.3, -1.4, 2.3)),
        "rocket": ("rocket_aim", 5, (-7, 0, 2))}
ON = 0.05, 0.12
KNIFE = np.array([-0.032, 0.999, 0.001])                  # where the blade points, in its handle (hog_rebody.py WEAPON lays it so)
# her back bends at three joints, FOnline 3D's at one, where the whole bend is a crease: the share of it taken out, by
# turning her hips toward her chest (the arms and the feet stay as she has them, and no knee bends more than hers)
EASE, SHIFT = 0.65, 0.03
LEAN = 0.6, 9.0                                           # the share of her chest's lean back taken out, and the most, degrees
FLAT = {"idle": "R", "melee_idle": "R"}                   # the foot she stands on, flat on the ground

TO = np.array([[0.0, 1, 0], [0, 0, 1], [1, 0, 0]])      # the Ranger (facing +x, z up, left at +y) to hog_moves.py's
UP, FWD = np.array([0.0, 1, 0]), np.array([0.0, 0, 1])


def _unit(v):
    return v / np.linalg.norm(v)


def _frame(a, b):
    """The turn whose x is along a, its y as near b as it can be."""
    x = _unit(a)
    y = _unit(b - x * (b @ x))
    return np.array([x, y, np.cross(x, y)]).T


def _rest():
    out = {}
    for n in M.SK.order:
        p = M.SK.frames[n]["parent"]
        local = M.right(M.SK.frames[n]["local"])
        out[n] = local if p is None else out[p] @ local
    return out


class _Ranger:
    def __init__(self):
        z = np.load(DATA)
        self.z = z
        self.at = {str(b): i for i, b in enumerate(z["bones"])}
        self.rest = self.pose(z["rest"])
        self.hog = _rest()
        self.scale = self.hog["Pelvis"][1, 3] / self.rest["root.x"][1, 3]
        self.fix = self._fix()
        self.grips, self.held = {}, {}

    def pose(self, m):
        """{bone: 4x4} in our frame; a turn only, the bone's stretch and its own axes kept as they are"""
        out = {}
        for b, i in self.at.items():
            w = np.eye(4)
            r = TO @ m[i][:3, :3]
            w[:3, :3] = r / np.maximum(np.linalg.norm(r, axis=0), 1e-9)
            w[:3, 3] = TO @ m[i][:3, 3]
            out[b] = w
        return out

    def _fix(self):
        """What turns FOnline 3D's limbs at rest (arms out) to lie as the Ranger's at rest (arms down): the bone along
        the bone, the bend of the elbow or knee to the same side"""
        R, H, out = self.rest, self.hog, {}
        for s in "LR":
            t = s.lower()
            fore = {"L": "L__Forearm", "R": "R_Forearm"}[s]
            for (a, b, c), (x, y, w) in (((f"{s}_UpperArm", fore, f"{s}_Hand"),
                                          (f"c_arm_twist_offset.{t}", f"forearm_stretch.{t}", f"hand.{t}")),
                                         ((f"{s}_Thigh", f"{s}_Calf", f"{s}_Foot"),
                                          (f"thigh_twist.{t}", f"leg_stretch.{t}", f"foot.{t}"))):
                h1, h2 = H[b][:3, 3] - H[a][:3, 3], H[c][:3, 3] - H[b][:3, 3]
                r1, r2 = R[y][:3, 3] - R[x][:3, 3], R[w][:3, 3] - R[y][:3, 3]
                hn, rn = np.cross(h1, h2), np.cross(r1, r2)
                out[a] = _frame(r1, rn) @ _frame(h1, hn).T
                out[b] = _frame(r2, rn) @ _frame(h2, hn).T
            out[f"{s}_Hand"] = out[fore]
            out[f"{s}_Clavicle"] = fo3d_pose._turn(
                H[f"{s}_UpperArm"][:3, 3] - H[f"{s}_Clavicle"][:3, 3],
                R[f"c_arm_twist_offset.{t}"][:3, 3] - R[f"shoulder.{t}"][:3, 3])
        return out

    def grip(self, rig):
        """(the hand, its handle, the handle in the hand, the hand's turn when the weapon points ahead, top up)"""
        if rig not in self.grips:
            side = "L" if rig == "hammer" else "R"
            hand, handle = f"{side}_Hand", f"{side}_Handle_1"
            if rig in GRIP_AT:
                move, sec = GRIP_AT[rig]
                W = {n: M.right(m) for n, m in M.SK.worlds(F.moves()[move][1], sec).items()}
            else:
                W = self.hog
            ahead = FWD
            if rig == "hammer":                              # its shaft runs from the left fist through the right
                ahead = W["R_Hand"][:3, 3] - W["L_Hand"][:3, 3]
            if rig == "minigun":                             # laid with its muzzle up (hog_arm.py TILT): level is ahead
                ahead = FWD * np.cos(np.radians(12)) + UP * np.sin(np.radians(12))
            if rig == "knife":
                ahead = W[handle][:3, :3] @ KNIFE
            turn = _frame(ahead, UP).T @ W[hand][:3, :3]
            self.grips[rig] = hand, handle, np.linalg.inv(W[hand]) @ W[handle], turn
        return self.grips[rig]

    def points(self, rig):
        """The weapon's point and top, in its own axes: its long side, and what is up when it is pointed"""
        name, _, move, frame = WEAPONS[rig]
        k = list(self.z["f_ncr_" + move]).index(frame)
        w = list(map(str, self.z["weapons"])).index(name)
        r = TO @ self.z["w_ncr_" + move][k][w][:3, :3]
        long = np.linalg.eigh(r @ self.z["cov_" + name] @ r.T)[1][:, -1]
        ahead = FWD
        if rig == "hammer":
            m = self.pose(self.z["m_ncr_" + move][k])
            ahead = m["hand.r"][:3, 3] - m["hand.l"][:3, 3]
        long = long if long @ ahead > 0 else -long
        return self._turn(move, k, w).T @ _frame(long, UP), w

    def _turn(self, move, k, w):
        r = TO @ self.z["w_ncr_" + move][k][w][:3, :3]
        return r / np.maximum(np.linalg.norm(r, axis=0), 1e-9)

    @staticmethod
    def _built(turns):
        W = {}
        for bone in M.SK.order:
            if bone in turns:
                p = M.SK.frames[bone]["parent"]
                W[bone] = np.eye(4) if p is None else W[p] @ M.right(M.SK.frames[bone]["local"])
                W[bone][:3, :3] = turns[bone]
        return W

    def _eased(self, W, turns, hips, chest, ease, lift):
        """W with the bend of her back eased: her hips turned toward her chest, and her legs bent to keep her feet, the
        body moved off them until neither knee bends more than it did (less eased where a leg would not reach, or the
        body would move by more than SHIFT of her height, twice that where a foot laid flat has brought her down)"""
        legs = {s: [W[f"{s}_{b}"][:3, 3] for b in ("Thigh", "Calf", "Foot")] for s in "LR"}
        long = {s: (np.linalg.norm(knee - hip), np.linalg.norm(foot - knee)) for s, (hip, knee, foot) in legs.items()}
        for s in lift:
            legs[s][2] = legs[s][2] + UP * lift[s]
        off = _unit(sum(hip - foot for hip, _, foot in legs.values()))
        for share in np.linspace(ease, 0, 14)[:-1]:
            by = fo3d_pose._blend(hips, chest, share) @ hips.T
            eased = {**turns, **{bone: by @ turns[bone] for bone in ("Pelvis", "Spine_2")}}
            new = self._built(eased)
            at = W["Spine_1"][:3, 3] - new["Spine_1"][:3, 3]
            up = []
            for s, (hip, _, foot) in legs.items():
                v = new[f"{s}_Thigh"][:3, 3] + at - foot
                up.append(np.sqrt(max((v @ off) ** 2 - v @ v + (hip - foot) @ (hip - foot), 0.0)) - v @ off)
            at = at + off * max(up)
            if abs(max(up)) <= SHIFT * (2 if lift else 1) * self.hog["Head"][1, 3] and all(
                    np.linalg.norm(legs[s][2] - new[f"{s}_Thigh"][:3, 3] - at) <= sum(long[s]) * 1.0001 for s in "LR"):
                break
        else:
            return W
        turns = eased
        for s in "LR":
            (hip, knee, foot), (a, b) = legs[s], long[s]
            now = new[f"{s}_Thigh"][:3, 3] + at
            far, ahead = min(np.linalg.norm(foot - now), (a + b) * 0.99999), _unit(foot - now)
            along = (far * far + a * a - b * b) / (2 * far)
            out = (knee - hip) - ahead * ((knee - hip) @ ahead)          # the knee to the side it was on
            bent = ahead * along + _unit(out) * np.sqrt(max(a * a - along * along, 0.0))
            turns[f"{s}_Thigh"] = fo3d_pose._turn(knee - hip, bent) @ turns[f"{s}_Thigh"]
            turns[f"{s}_Calf"] = fo3d_pose._turn(W[f"{s}_Foot"][:3, 3] - knee, ahead * far - bent) @ turns[f"{s}_Calf"]
        new = self._built(turns)
        for m in new.values():
            m[:3, 3] += at
        return new

    def _off(self, move, k, rig):
        """Her left hand in the weapon's own axes, a share of her height"""
        w = list(map(str, self.z["weapons"])).index(WEAPONS[rig][0])
        left = self.pose(self.z["m_ncr_" + move][k])["hand.l"][:3, 3]
        return self._turn(move, k, w).T @ (left - TO @ self.z["w_ncr_" + move][k][w][:3, 3]) * self.scale / self.hog["Head"][1, 3]

    def _held(self, W, move, k, rig, handle):
        """Her left hand brought to its place on the gun (HOLD), the elbow to the side it was on"""
        at, frame, by = HOLD[rig]
        ref = list(self.z["f_ncr_" + at]).index(frame)
        if rig not in self.held:
            local = self.frame(at, ref, rig, hold=False)
            R = {}
            for bone in M.SK.order:
                p = M.SK.frames[bone]["parent"]
                m = local.get(bone, M.right(M.SK.frames[bone]["local"]))
                R[bone] = m if p is None else R[p] @ m
            self.held[rig] = np.linalg.inv(R[handle]) @ R["L_Hand"]
            self.held[rig][:3, 3] += by
        away = np.linalg.norm(self._off(move, k, rig) - self._off(at, ref, rig))
        share = float(np.clip((ON[1] - away) / (ON[1] - ON[0]), 0, 1))
        if not share:
            return
        goal = W[handle] @ self.held[rig]
        S, E, H = (W[b][:3, 3].copy() for b in ("L_UpperArm", "L__Forearm", "L_Hand"))
        a, b = np.linalg.norm(E - S), np.linalg.norm(H - E)
        hand = W["R_Hand"][:3, 3]                            # out of reach: nearer the other hand, along the gun
        for back in np.linspace(0, 0.6, 25):
            at_gun = goal[:3, 3] + (hand - goal[:3, 3]) * back
            if np.linalg.norm(at_gun - S) <= 0.97 * (a + b):
                break
        to = H + (at_gun - H) * share
        far, ahead = min(np.linalg.norm(to - S), (a + b) * 0.9999), _unit(to - S)
        along = (far * far + a * a - b * b) / (2 * far)
        out = (E - S) - ahead * ((E - S) @ ahead)
        elbow = S + ahead * along + _unit(out) * np.sqrt(max(a * a - along * along, 0.0))
        wrist = S + ahead * far
        W["L_UpperArm"][:3, :3] = fo3d_pose._turn(E - S, elbow - S) @ W["L_UpperArm"][:3, :3]
        W["L__Forearm"][:3, :3] = fo3d_pose._turn(H - E, wrist - elbow) @ W["L__Forearm"][:3, :3]
        W["L__Forearm"][:3, 3] = elbow
        W["L_Hand"][:3, 3] = wrist
        W["L_Hand"][:3, :3] = fo3d_pose._blend(W["L_Hand"][:3, :3], goal[:3, :3], share)

    def frame(self, move, k, rig, ease=EASE, hold=True):
        """FOnline 3D's bones as the Ranger stands in a frame (k: its place in the file): {bone: 4x4 in its parent}"""
        S, R, H = self.pose(self.z["m_ncr_" + move][k]), self.rest, self.hog

        def turned(bone, by):
            return S[by][:3, :3] @ R[by][:3, :3].T @ self.fix.get(bone, np.eye(3)) @ H[bone][:3, :3]

        turns = {"Root": H["Root"][:3, :3], "Pelvis": turned("Pelvis", "root.x")}
        turns["Spine_2"] = turned("Spine_2", "root.x")       # the thighs hang from it: it goes with the hips
        # one joint bends where her spine has three: the chest's turn, brought round to where her neck is
        over = turned("Spine_1", "spine_03.x")
        lean = S["spine_03.x"][:3, :3] @ R["spine_03.x"][:3, :3].T
        was = R["neck.x"][:3, 3] - R["spine_02.x"][:3, 3]
        now = S["neck.x"][:3, 3] - S["spine_02.x"][:3, 3]
        turns["Spine_1"] = fo3d_pose._turn(lean @ was, now) @ over
        turns["Neck"] = turned("Neck", "spine_03.x")         # the collar bones hang from it: it goes with the chest
        turns["Head"] = turned("Head", "head.x")
        for s in "LR":
            t, fore = s.lower(), {"L": "L__Forearm", "R": "R_Forearm"}[s]
            for bone, by, a, b in ((f"{s}_Clavicle", f"shoulder.{t}", f"shoulder.{t}", f"c_arm_twist_offset.{t}"),
                                   (f"{s}_UpperArm", f"arm_stretch.{t}", f"c_arm_twist_offset.{t}", f"forearm_stretch.{t}"),
                                   (fore, f"forearm_stretch.{t}", f"forearm_stretch.{t}", f"hand.{t}"),
                                   (f"{s}_Thigh", f"thigh_stretch.{t}", f"thigh_twist.{t}", f"leg_stretch.{t}"),
                                   (f"{s}_Calf", f"leg_stretch.{t}", f"leg_stretch.{t}", f"foot.{t}")):
                d = S[by][:3, :3] @ R[by][:3, :3].T          # the limb to point just where hers does
                turns[bone] = fo3d_pose._turn(d @ (R[b][:3, 3] - R[a][:3, 3]), S[b][:3, 3] - S[a][:3, 3]) @ turned(bone, by)
            turns[f"{s}_Hand"] = turned(f"{s}_Hand", f"hand.{t}")
            turns[f"{s}_Foot"] = turned(f"{s}_Foot", f"foot.{t}")
            turns[f"{s}_Toes"] = turned(f"{s}_Toes", f"toes_01.{t}")
            if FLAT.get(move) == s:
                x, _, z = S[f"foot.{t}"][:3, :3] @ R[f"foot.{t}"][:3, :3].T @ FWD
                level = _frame(np.array([z, 0.0, -x]), UP)
                turns[f"{s}_Foot"], turns[f"{s}_Toes"] = (level @ H[f"{s}_{b}"][:3, :3] for b in ("Foot", "Toes"))
        chest = S["spine_03.x"][:3, :3] @ R["spine_03.x"][:3, :3].T
        if ease:                                             # forward by some of what her chest leans back
            to = _unit((chest @ FWD) * [1, 0, 1])
            back = np.degrees(np.arctan2(-(chest @ UP) @ to, (chest @ UP) @ UP))
            by = np.radians(np.clip(back * LEAN[0], 0, LEAN[1]) * np.clip((60 - back) / 20, 0, 1))
            by = fo3d_pose._turn(UP, UP * np.cos(by) + to * np.sin(by))
            chest = by @ chest
            for bone in ("Spine_1", "Neck", "L_Clavicle", "R_Clavicle"):
                turns[bone] = by @ turns[bone]
        hand, handle, held, ahead = self.grip(rig)
        if rig in WEAPONS:                                   # the fist turned so that the weapon points as hers does
            axes, w = self.points(rig)
            turns[hand] = self._turn(move, k, w) @ axes @ ahead
        W = self._built(turns)
        # where the hips stand: as far from where they rest as hers, times the bodies' sizes; up and down by the
        # lower foot while she is on her feet (the legs are not of one proportion), by the hips once she is down
        hip = (S["root.x"][:3, 3] - R["root.x"][:3, 3]) * self.scale
        want = {s: (S[f"foot.{s.lower()}"][1, 3] - R[f"foot.{s.lower()}"][1, 3]) * self.scale + H[f"{s}_Foot"][1, 3]
                for s in "LR"}
        if move in FLAT:
            want[FLAT[move]] = H[f"{FLAT[move]}_Foot"][1, 3]
        s = FLAT.get(move) or min("LR", key=lambda q: want[q])
        standing = want[s] - W[f"{s}_Foot"][1, 3]
        lying = S["root.x"][1, 3] * self.scale
        up = float(np.clip((S["root.x"][1, 3] - 0.10) / 0.12, 0, 1))
        at = np.array([hip[0], standing * up + lying * (1 - up), hip[2]])
        for m in W.values():
            m[:3, 3] += at
        if ease:
            hips = S["root.x"][:3, :3] @ R["root.x"][:3, :3].T
            # a foot flat brings her down: the other one not into the ground
            lift = {s: max(0.0, *(H[f"{s}_{b}"][1, 3] - W[f"{s}_{b}"][1, 3] for b in ("Foot", "Toes")))
                    for s in "LR" if FLAT.get(move, s) != s}
            W = self._eased(W, turns, hips, chest, ease, lift)
        W[handle] = W[hand] @ held
        if hold and rig in HOLD:
            self._held(W, move, k, rig, handle)
        out = {}
        for bone, m in W.items():
            p = M.SK.frames[bone]["parent"]
            out[bone] = m if p is None else np.linalg.inv(W[p]) @ m
        return out

    def drawn(self, move, k, rig):
        if rig not in WEAPONS:
            return True
        m = self.z["m_ncr_" + move][k][self.at["weapon_bone." + WEAPONS[rig][1]]]
        if rig == "flamer":
            left, right = (self.z["m_ncr_" + move][k][self.at["hand." + s]][:3, 3] for s in "lr")
            if np.linalg.norm(left - right) > BOTH:
                return False
        return float(np.linalg.norm(m[:3, :3], axis=0).mean()) > 0.5     # she shrinks what is stowed or thrown


_ranger = None


def moments(code, n, action):
    """The frame of her move (1 is the first; part way between two for a move spread over more or fewer) each of n shows"""
    move, own, at = MOVES[code]
    if code in LOOPS:
        return 1 + (STARTS.get(move, 1) - 1 + own * np.arange(n) / n) % own
    if own == n:
        return np.arange(1.0, n + 1)
    if at and action:
        return 1 + np.interp(np.arange(n), [0, action, n - 1], [0, at, own - 1])
    return np.linspace(1, own, n)


def wanted(code):
    use = os.environ.get("HAND_MOVES", "")
    return F.SEX == "f" and code in MOVES and (not use or code in use.split(",")) and os.path.isfile(DATA)


def make(code, rig, n, action):
    global _ranger
    if not wanted(code):
        return None
    _ranger = _ranger or _Ranger()
    move = MOVES[code][0]
    frames = list(_ranger.z["f_ncr_" + move])
    secs = moments(code, n, action)
    keys = M.from_locals([_ranger.frame(move, frames.index(f), rig) for f in range(1, MOVES[code][1] + 2) if f in frames],
                         code)
    if code == "AE":                         # the sprite's own offsets carry her up the ladder: her hips stay where they are
        keys["tracks"][M.fo3d.murmur2("Root")]["tv"][:, 1] = _ranger.hog["Root"][1, 3]
    ticks = np.arange(n, dtype=float)
    for tr in keys["tracks"].values():
        t = np.minimum(secs - 1, len(tr["rt"]) - 1)
        tr.update(rv=np.array([fo3d_pose._quat(tr["rt"], tr["rv"], x) for x in t]),
                  tv=np.array([fo3d_pose._vec(tr["tt"], tr["tv"], x) for x in t]), sv=np.ones((n, 3)))
        tr.update(rt=ticks, tt=ticks, st=ticks)
    # (the flamer is out of sight until both frames a moment lies between have it: it turns over as she brings it round)
    gone = {i for i, f in enumerate(secs) if not all(_ranger.drawn(move, frames.index(int(g)), rig) for g in
                                                     ({np.floor(f), np.ceil(f)} if rig == "flamer" else {round(f)}))}
    return dict(keys, ticks=float(n)), gone


if __name__ == "__main__":                   # HOG_SEX=f python -I hand_moves.py: every move against her own
    import json
    T = json.load(open(os.path.join(F.ROOT, "build", "hog_rig", "template_f.json")))["codes"]
    import hog_codes
    LIMBS = [(a.format(s, fore), b.format(s, fore), x.format(t), y.format(t))
             for s, t, fore in (("L", "l", "L__Forearm"), ("R", "r", "R_Forearm"))
             for a, b, x, y in (("{}_UpperArm", "{1}", "c_arm_twist_offset.{}", "forearm_stretch.{}"),
                                ("{1}", "{}_Hand", "forearm_stretch.{}", "hand.{}"))]

    def worlds(local):
        W = {}
        for bone in M.SK.order:
            p, m = M.SK.frames[bone]["parent"], local(bone)
            W[bone] = m if p is None else W[p] @ m
        return W

    def rest(bone):
        return M.right(M.SK.frames[bone]["local"])

    worst = 1.0
    for code, (name, own, _) in MOVES.items():
        n, rig = T[code]["frames"], hog_codes.CODES[code][0]
        made, gone = make(code, rig, n, T[code]["action"])
        assert made["ticks"] == n and gone <= set(range(n)), code
        her = list(_ranger.z["f_ncr_" + name])
        for k, f in enumerate(moments(code, n, T[code]["action"])):
            assert 1 <= f < own + 1, (code, k, f)
            if f % 1:
                continue
            i, tr = her.index(int(f)), {b: made["tracks"].get(M.fo3d.murmur2(b)) for b in M.SK.order}
            S, bent = _ranger.pose(_ranger.z["m_ncr_" + name][i]), _ranger.frame(name, i, rig, ease=0)
            W = worlds(lambda b: fo3d_pose.local(tr[b], k) if tr[b] else rest(b))
            as_hers = worlds(lambda b: bent.get(b, rest(b)))
            for a, b, x, y in LIMBS:
                off = _unit(W[b][:3, 3] - W[a][:3, 3]) @ _unit(S[y][:3, 3] - S[x][:3, 3])
                if a in ("L_UpperArm", "L__Forearm") and rig in HOLD:
                    worst = min(worst, off)                  # brought to the gun
                else:
                    assert off > 0.9999, (code, k, a, off)
            def bend(A, s):
                hip, knee, foot = (A[f"{s}_{b}"][:3, 3] for b in ("Thigh", "Calf", "Foot"))
                return np.degrees(np.arccos(np.clip(_unit(knee - hip) @ _unit(foot - knee), -1, 1)))
            off = (W["L_Foot"] - W["R_Foot"] - as_hers["L_Foot"] + as_hers["R_Foot"])[:3, 3]
            assert name in FLAT or np.linalg.norm(off) < 0.005 * _ranger.hog["Head"][1, 3], (code, k, off)
            for s in "LR":
                assert bend(W, s) < bend(as_hers, s) + 1, (code, k, s, bend(W, s), bend(as_hers, s))
    print(f"{len(MOVES)} codes: her arms lie as hers do, her feet stand as hers do, and no knee bends more than hers; "
          f"her left arm is at most {np.degrees(np.arccos(worst)):.0f} degrees off hers to hold a gun")
