"""Blender: the moves of GoatBoy's female NCR Ranger, read off her rig for hand_moves.py.

    blender -b -P bake_hand_moves.py -- NCR_R_F_13.blend OUT.npz

NCR_R_F_13.blend is the last of her files and has every move in it as an action (ncr_idle, ncr_walk ...). The file is
only read. OUT.npz (build/hog_rig/hand_f/ncr_ranger.npz):
    bones, rest          her bones, and where they are at rest (4x4, in the world: she faces +x, z up, her left at +y)
    weapons, cov_<name>  her weapons, how each is spread along its axes (3x3: which way is long; not the model itself)
    f_ncr_<move>         the frames kept: 1 to the last one hand_moves.MOVES shows, and the one after it (a loop's
                         first again)
    m_ncr_<move>         every bone in each of them
    w_ncr_<move>         every weapon in each of them
    top_ncr_crit_cut_half   the upper half of her body in each frame of that death, from where it was in the first
    bend_<bone>          how that half gives as it lands (its shape key "Down"): each of its bones in each frame, from
                         where it was in the first, before top_ncr_crit_cut_half moves the whole"""
import os
import re
import sys

import bpy
import numpy as np

src, out = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(src), load_ui=False, use_scripts=False)
scene = bpy.context.scene
rig = bpy.data.objects["rig.001"]
for o in bpy.data.objects:
    if o.type == "MESH":
        o.modifiers.clear()                     # only the bones are read: her skin and gore are not worked out

# hand_moves.py's own table, read as text: it needs the kit's skeleton to be imported
text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_moves.py"), encoding="utf-8").read()
last = {}
for move, frames in re.findall(r'"[A-Z]{2}": \("(\w+)", (\d+), \d+\)', text):
    last[move] = max(last.get(move, 0), int(frames))
# and the special deaths' (hand_deaths.py)
text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_deaths.py"), encoding="utf-8").read()
last.update({move: int(frames) for move, frames in re.findall(r'"[A-Z]{2}": \("(crit_\w+)", (\d+),', text)})
ACTIONS = {"crit_cut_half": "ncr_crit_half"}        # the action of a move that is not called after it

BONES = ["root.x", "spine_02.x", "spine_03.x", "neck.x", "head.x"] + [
    f"{b}.{s}" for s in "lr" for b in ("shoulder", "c_arm_twist_offset", "arm_stretch", "forearm_stretch", "hand",
                                       "thigh_twist", "thigh_stretch", "leg_stretch", "foot", "toes_01", "weapon_bone")]
WEAPONS = ["Baton", "Flamer", "Gun", "Hammer", "Knife", "Minigun", "Rifle", "Rocket", "SMG", "Spear"]
data = {"bones": np.array(BONES), "weapons": np.array(WEAPONS),
        "rest": np.array([rig.matrix_world @ rig.data.bones[b].matrix_local for b in BONES], np.float32)}
for w in WEAPONS:
    mesh = bpy.data.objects[w].data
    v = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", v)
    data["cov_" + w] = np.cov(v.reshape(-1, 3).astype(float).T)


def play(action):
    rig.animation_data.action = action
    rig.animation_data.action_slot = next(s for s in action.slots if s.target_id_type == "OBJECT")


for move, n in sorted(last.items()):
    action = bpy.data.actions[ACTIONS.get(move, "ncr_" + move)]
    for pb in rig.pose.bones:                   # nothing left over from the move before in what this one does not key
        pb.matrix_basis.identity()
    play(bpy.data.actions["ncr_0_reset"])
    scene.frame_set(1)
    play(action)
    frames = list(range(1, min(n + 1, int(action.frame_range[1])) + 1))
    assert len(frames) >= n, (move, n, tuple(action.frame_range))
    bones, weapons = [], []
    for f in frames:
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        r = rig.evaluated_get(dg)
        bones.append([r.matrix_world @ r.pose.bones[b].matrix for b in BONES])
        weapons.append([bpy.data.objects[w].evaluated_get(dg).matrix_world.copy() for w in WEAPONS])
    data["f_ncr_" + move] = np.array(frames)
    data["m_ncr_" + move] = np.array(bones, np.float32)
    data["w_ncr_" + move] = np.array(weapons, np.float32)
# the upper half of her cut in half, a piece of its own: how it has moved since the first frame
action, top = bpy.data.actions["ncr_crit_half"], bpy.data.objects["Ranger_Top_Half_Arm"]
top.animation_data.action = action
top.animation_data.action_slot = next(s for s in action.slots if s.identifier == "OB" + top.name)
at = []
for f in data["f_ncr_crit_cut_half"]:
    scene.frame_set(int(f))
    e = top.evaluated_get(bpy.context.evaluated_depsgraph_get())
    at.append(np.array(e.matrix_world @ e.pose.bones["Bone"].matrix))
data["top_ncr_crit_cut_half"] = np.array([m @ np.linalg.inv(at[0]) for m in at], np.float32)
# and how it flattens on the ground: a shape key, not bones, so each bone's turn is fitted to the skin that hangs on it
half = bpy.data.objects["Ranger_Top_Half"]
scene.frame_set(1)
place = np.array(half.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world)
keys = half.data.shape_keys
stood, down = (np.array([p.co for p in keys.key_blocks[k].data], float) @ place[:3, :3].T + place[:3, 3]
               for k in ("Basis", "Down"))
curve = next(c for layer in action.layers for strip in layer.strips for bag in strip.channelbags
             if bag.slot == keys.animation_data.action_slot for c in bag.fcurves
             if c.data_path == 'key_blocks["Down"].value')
SKIN = {"root.x": ["spine_01.x"], "spine_02.x": ["spine_02.x"], "spine_03.x": ["spine_03.x"], "neck.x": ["neck.x"],
        "head.x": ["head.x"]}
for s in "lr":
    SKIN.update({f"shoulder.{s}": [f"shoulder.{s}"], f"c_arm_twist_offset.{s}": [f"c_arm_twist_offset.{s}"],
                 f"arm_stretch.{s}": [f"arm_stretch.{s}"], f"forearm_stretch.{s}": [f"forearm_stretch.{s}"],
                 f"hand.{s}": [g.name for g in half.vertex_groups if g.name.endswith("." + s) and
                               re.match(r"hand|(c_)?(thumb|index|middle|ring|pinky)\d", g.name)]})
for bone, groups in SKIN.items():
    ids = {half.vertex_groups[g].index for g in groups if g in half.vertex_groups}
    w = np.array([sum(g.weight for g in v.groups if g.group in ids) for v in half.data.vertices])
    assert (w > 0.5).sum() >= 10, (bone, groups)
    w /= w.sum()
    bend = []
    for f in data["f_ncr_crit_cut_half"]:
        now = stood + (down - stood) * curve.evaluate(int(f))
        a, b = w @ stood, w @ now
        u, _, vt = np.linalg.svd((now - b).T @ ((stood - a) * w[:, None]))
        m = np.eye(4)
        m[:3, :3] = u @ np.diag([1, 1, np.linalg.det(u @ vt)]) @ vt
        m[:3, 3] = b - m[:3, :3] @ a
        bend.append(m)
    data["bend_" + bone] = np.array(bend, np.float32)
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
np.savez_compressed(out, **data)
print(f"{len(last)} moves to {out}")
