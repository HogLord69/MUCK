HogLord Gecko - the all-in-one build
====================================

gecko (my build of the Fallout map editor) with everything already set up: a Python of its own,
the map workflow, and the assets of Fallout 2 (with the Restoration Project Unofficial), Fallout 1
and six total conversions. Every game's maps, pieces and stamps open in gecko and in the map tools
with nothing else to install.

The games are here as assets for making maps, not to play. Fallout 1 and Fallout 2 have none of
what plays them: no scripts, dialogue, sound, speech, movies or programs, so neither can be played
from these files. To play them, get them from GOG or Steam. The total conversions are their data
without sound, music, movies or programs.

What is in it
  gecko.exe, its stamps (stamps\), the map workflow (workflow\) and Make Critter's kit
  (critter_kit\), as in gecko's own release
  python\            a Python of its own, with Pillow, NumPy, SciPy and OpenCV: nothing to install
  workflow\base\     Fallout 2 with the Restoration Project Unofficial, as assets
  games\             Fallout 1, as assets, and the total conversions, already set up in
                     workflow\config.json: Fallout: Sonora, Fallout: Nevada, Nevada Mod (Extended),
                     Olympus 2207, Fallout 1.5: Resurrection, Fallout: Story of the Jackal

To use it
  1. Download every "HogLord-Gecko-....zip" and Unpack.bat into one folder, and run Unpack.bat.
     (Or extract each zip into the same folder by hand: they fill one "HogLord Gecko" folder.)
  2. Run "HogLord Gecko\Start gecko.bat". It points gecko at this folder (its working copy, its
     games, its Python) and opens it. The gecko settings it replaces are kept once, beside them,
     as settings.json.before-workflow (%LOCALAPPDATA%\gecko\gecko).
  3. "Map workflow.bat" opens the workflow's menu (python foc.py) with the bundled Python.

The folder can live anywhere: workflow\config.json holds its game folders relative to workflow\.
Run Start gecko.bat again after moving it.

Credits
  Credit the games below when you share something made with their art.

  gecko: Jan Simek (https://github.com/JanSimek/gecko), Apache 2.0; my changes are under the same
    licence (https://github.com/HogLord69/gecko).
  Fallout and Fallout 2: Black Isle Studios / Interplay. Fallout is a trademark of Bethesda
    Softworks LLC.
  The Restoration Project Unofficial: the Restoration Project by killap, maintained as RPU by
    BGforge (https://github.com/BGforgeNet/Fallout2_Restoration_Project).
  Fallout: Sonora (2020-2021): Alexander "BLACK DESIGNER" Poshelyuzhin (design, scripting, 3D,
    maps, text) and Alexander "Red888guns" Berezin (3D, critters, talking heads), with Osman
    "Wolfram" Adzhiusmanov, Grigory Sokolov, Denis "MASTER" Voloshin, Dmitry Kuznetsov, Foxx
    (installer, HRP/sfall) and Lexx. English localization by HogLord.
  Fallout: Nevada (2009-2015): lead Alexander "BLACK DESIGNER" Poshelyuzhin (scripts, design, art,
    3D), engine tweaks Denis "Master" Voloshin, promo Anton "SAMIRAKUS" Smirnov, additional
    graphics Osman "Wolfram" Ajiusmanov, Alexey Osadchiy, X'IL, Pixote, Mr.Stalin, Dmitriy Yermak,
    Pyran and Foxx. English localization by HogLord.
  Nevada Mod (Extended) 2.0.3.4: Mr.Stalin, built on Fallout: Nevada (credit the Nevada team too).
  Olympus 2207 v1.2: Nebesa Games, 2010-2015: Artem "Rainman" Samoilov (lead design), Alexander
    "Saur" Berezin (lead artist), Sergey "Zoomer" Bokarev (dialogue, design) and Elena Samoilova;
    English translation by keyboard gecko. This Full Edition is Foxx's build.
  Fallout 1.5: Resurrection: the Resurrection team (http://resurrection.cz/en).
  Fallout: Story of the Jackal: Foxx; text editing Rokoo; English localization HogLord; with
    materials by Mr.Stalin, .pixote., Josan12, Rainman, Red888Guns, BlackDesigner, burner1024,
    Goat_Boy, deadlus and others.
