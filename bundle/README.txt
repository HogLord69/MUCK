HogLord Gecko - the all-in-one private build
============================================

FOR MY OWN USE ONLY. This folder carries the data of games I own (Fallout 1 and 2, with the
Restoration Project Unofficial) and of the total conversions I have installed. Never share it,
and never put it anywhere public.

What is in it
  gecko.exe, its stamps (stamps\) and the map workflow (workflow\), as in the public release
  python\            a Python of its own, with Pillow, NumPy and SciPy: nothing to install
  workflow\base\     a ready working copy of Fallout 2 + RPU (it plays: workflow\base\PLAY.bat)
  games\             every other game's data, already set up in workflow\config.json:
                     Fallout 1, Sonora, Nevada, Nevada Mod (Extended), Olympus 2207,
                     Resurrection, Story of the Jackal, Fallout Yesterday
                     (data only: no sound, music or movies)

To use it
  1. Download every "HogLord Gecko - ....zip" and Unpack.bat into one folder, and run Unpack.bat.
     (Or extract each zip into the same folder by hand: they fill one "HogLord Gecko" folder.)
  2. Run "HogLord Gecko\Start gecko.bat". It points gecko at this folder (its working copy, its
     games, its Python) and opens it. The gecko settings it replaces are kept once, beside them,
     as settings.json.before-workflow (%LOCALAPPDATA%\gecko\gecko).
  3. "Map workflow.bat" opens the workflow's menu (python foc.py) with the bundled Python.

The folder can live anywhere: workflow\config.json holds its game folders relative to workflow\.
Run Start gecko.bat again after moving it.
