# Changes to the 3D critter kit

The kit itself (the `critter_kit` folder beside `MUCK.exe`) is not in this repository, only in the release zip. This folder holds changes to it, each file at its place in the kit. M.U.C.K. does not read this folder.

## The woman's moves, animated by hand

GoatBoy's animations for his female NCR Ranger, for every critter made as a woman: 93 moves on 101 animation codes, and the body's fall in four of the critical deaths: BD (big hole), BF (torn apart), BG (riddled) and BI (cut in half). The cuts, the blood and the pieces that fly in those stay the kit's. BE, BL and BM (charred, blown apart, melted) are the kit's as before: his are made of his own model's pieces, or there is none. Men, power armour and super mutants keep the moves they have.

| File | What it is |
|---|---|
| `art/hog_rigging_src/scripts/hand_moves.py` | turns a move onto the kit's skeleton; its `MOVES` table says which code plays which move |
| `art/hog_rigging_src/scripts/hand_deaths.py` | the same for the critical deaths, which are posed on the kit's body skeleton |
| `build/hog_rig/hand_f/ncr_ranger.npz` | the moves: where each bone and weapon is in every frame |
| `art/hog_rigging_src/scripts/bake_hand_moves.py` | makes that file from his Blender file |
| `hand_moves.patch` | the lines `hog_codes.py`, `hog_build.py`, `hog_body.py` and `fo2_look.py` need |

### To put them in

Copy `art` and `build` over the kit's, then, in the kit's folder:

    git apply --ignore-whitespace hand_moves.patch

The preview reads the moves from `build/hog_rig/anims_f/hog.pkl`, which a build makes again but the preview does not. Make it once, with the kit's `build/hog_rig/source` as `HOG_SOURCE`:

    set HOG_SEX=f
    set HOG_SOURCE=<kit>\build\hog_rig\source
    python -I art\hog_rigging_src\scripts\hog_codes.py build\hog_rig\anims_f

`python -I art\hog_rigging_src\scripts\hand_moves.py`, with the same two set, checks that every limb lies as it does in his animations, but for the left arm where it is brought onto a gun. `hand_deaths.py` in the same folder does it for the deaths.

### To pick and choose

Take a code's entry out of `MOVES` in `hand_moves.py` (or `DEATHS` in `hand_deaths.py`), and the kit's own move plays it again. To try it without changing the file, set `HAND_MOVES` to the codes that should be his (`AA,AB,AT`), or to `0` for none.

### To change a move

Change it in his Blender file, then make the moves file again:

    blender -b -P art\hog_rigging_src\scripts\bake_hand_moves.py -- NCR_R_F_13.blend build\hog_rig\hand_f\ncr_ranger.npz

## Make Talking Head's dots on hair and low-poly models

`head_dots.patch` changes three scripts in `art/head3d_src/scripts` (`talking_head.py`, `head_look.py`, `head_rig.py`), GoatBoy's work, made against the kit in muck-2026-12-29; releases after that one have it already. The face's dots are found on a head with a fringe, with hair that stands out over its forehead or with a whole body under it, larger painted irises are found, and a model with few points about its eyes no longer stops Test with `zero-size array to reduction operation minimum`. In the kit's folder:

    git apply --ignore-whitespace head_dots.patch

A model already open has to be chosen again for its dots to be guessed anew.
