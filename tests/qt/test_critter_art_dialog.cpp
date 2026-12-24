#include <catch2/catch_test_macros.hpp>

#include "ui/assets/ModToolsRunner.h"
#include "ui/dialogs/CritterArtDialog.h"

#include <QComboBox>
#include <QDir>
#include <QFile>
#include <QImage>
#include <QLabel>
#include <QListWidget>
#include <QPushButton>
#include <QSpinBox>
#include <QTabWidget>
#include <QTemporaryDir>
#include <QTest>
#include <QTreeWidget>

#include <filesystem>
#include <fstream>

namespace {

void writeText(const std::filesystem::path& path, const std::string& text) {
    std::filesystem::create_directories(path.parent_path());
    std::ofstream(path, std::ios::binary) << text;
}

// A stand-in for the mod's tools/gecko_assets.py: one critter with a sound of the game's and a silent moment, whose
// changes are kept in a file, and each command's arguments noted.
const char* FAKE_TOOLS = R"PY(import json, os, sys
kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(kit, "calls.txt"), "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
state = os.path.join(kit, "state.json")
S = json.load(open(state)) if os.path.exists(state) else {"picture": False, "liked": False}
cmd = sys.argv[1]
aimed = lambda: {"picture": os.path.join(kit, "aimed.png"), "own": S["picture"], "mods": S["picture"]}
if cmd == "art-open":
    sprite = sys.argv[3] if sys.argv[2] == "--sprite" else "maddog"
    out = {"ok": True, "sprite": sprite, "person": None, "sprites": ["hmjmps", "maddog", "macool"],
           "animations": [{"code": "AA", "label": "stand"}, {"code": "AB", "label": "walk"}],
           "moments": [{"code": "AQ", "label": "Its first attack", "from": "mod" if S["liked"] else "game", "seconds": 1.2},
                       {"code": "BA", "label": "It dies", "from": "mod" if S["liked"] else None, "seconds": 0.0}],
           "with_sounds": [{"sprite": "magcko", "sounds": 19, "label": ""}, {"sprite": "hmxxxx", "sounds": 83,
                            "label": "Fallout 2's men"}], "aimed": aimed(),
           "sounds_note": "" if S["liked"] else "No sounds here."}
elif cmd == "art-aimed":
    S["picture"] = "--remove" not in sys.argv
    out = {"ok": True, **aimed()}
    if "--fallout2" not in sys.argv and "--remove" not in sys.argv:
        out["spots"] = {"head": [80, 20], "eyes": [84, 30]}
elif cmd == "art-like":
    S["liked"] = True
    out = {"ok": True, "made": ["AQ", "BA"], "kept": []}
else:
    out = {"ok": False, "error": "not this command"}
json.dump(S, open(state, "w"))
print(json.dumps(out))
)PY";

} // namespace

TEST_CASE("A critter's sounds, its aimed shot picture and its sprite sheets", "[qt][critter]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    writeText(kit / "tools" / "gecko_assets.py", FAKE_TOOLS);
    QImage picture(340, 450, QImage::Format_RGB32);
    picture.fill(QColor(0, 80, 0));
    REQUIRE(picture.save(QDir(tmp.path()).filePath("aimed.png")));
    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "art-open", "--fid", "3" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }

    geck::CritterArtDialog dialog(&runner, QString(), 16);
    dialog.show();
    auto* sounds = dialog.findChild<QTreeWidget*>("soundList");
    auto* play = dialog.findChild<QPushButton*>("playButton");
    auto* add = dialog.findChild<QPushButton*>("addSoundButton");
    auto* take = dialog.findChild<QPushButton*>("takeSoundButton");
    auto* like = dialog.findChild<QPushButton*>("likeButton");
    auto* likeWho = dialog.findChild<QComboBox*>("likeCombo");
    auto* fallout2 = dialog.findChild<QPushButton*>("fallout2Button");
    auto* draw = dialog.findChild<QPushButton*>("drawButton");
    auto* remove = dialog.findChild<QPushButton*>("removePictureButton");
    auto* part = dialog.findChild<QComboBox*>("partCombo");
    auto* shown = dialog.findChild<QLabel*>("aimedPicture");
    auto* tabs = dialog.findChild<QTabWidget*>("artTabs");
    auto* list = dialog.findChild<QListWidget*>("animationList");
    auto* by = dialog.findChild<QComboBox*>("byCombo");
    auto* scale = dialog.findChild<QSpinBox*>("scaleSpin");
    auto* exportSheets = dialog.findChild<QPushButton*>("exportButton");
    REQUIRE((sounds && play && add && take && like && likeWho && fallout2 && draw && remove && part && shown && tabs && list && by && scale && exportSheets));
    REQUIRE(QTest::qWaitFor([&]() { return dialog.sprite() == "maddog" && like->isEnabled(); }, 60000));

    // its sounds: one the game has can be heard, a silent one only filled, neither taken away
    REQUIRE(sounds->topLevelItemCount() == 2);
    CHECK_FALSE(add->isEnabled());
    sounds->setCurrentItem(sounds->topLevelItem(0));
    CHECK(play->isEnabled());
    CHECK(add->isEnabled());
    CHECK_FALSE(take->isEnabled());
    sounds->setCurrentItem(sounds->topLevelItem(1));
    CHECK_FALSE(play->isEnabled());
    CHECK(add->isEnabled());
    auto* note = dialog.findChild<QLabel*>("soundsNote"); // said only when there are no sounds to read
    REQUIRE(note);
    CHECK((note->isVisible() && note->text() == "No sounds here."));
    likeWho->setCurrentIndex(likeWho->findData("hmxxxx"));
    like->click();
    REQUIRE(QTest::qWaitFor([&]() { return like->isEnabled() && sounds->topLevelItem(1)->text(1) == "this mod"; }, 60000));
    CHECK(sounds->currentItem() == sounds->topLevelItem(1)); // still the one picked
    CHECK(take->isEnabled());
    CHECK_FALSE(note->isVisible());

    // its picture: Fallout 2's own has no lines to move; one drawn from the sprite has
    tabs->setCurrentIndex(1);
    CHECK_FALSE(remove->isEnabled());
    fallout2->click();
    REQUIRE(QTest::qWaitFor([&]() { return remove->isEnabled(); }, 60000));
    CHECK_FALSE(part->isEnabled());
    draw->click();
    REQUIRE(QTest::qWaitFor([&]() { return part->isEnabled(); }, 60000));
    part->setCurrentIndex(part->findData("eyes"));
    QTest::mouseClick(shown, Qt::LeftButton, Qt::NoModifier, QPoint(100, 60));
    REQUIRE(QTest::qWaitFor([&]() { return dialog.changes() == 4 && part->isEnabled(); }, 60000));

    // the sheets: every animation unless some are left out
    CHECK(dialog.sheetArguments("X").join(' ') == "art-sheet maddog X --by animation --scale 1");
    list->item(0)->setCheckState(Qt::Unchecked);
    by->setCurrentIndex(by->findData("facing"));
    scale->setValue(3);
    CHECK(dialog.sheetArguments("X").join(' ') == "art-sheet maddog X --by facing --scale 3 --codes AB");
    list->item(1)->setCheckState(Qt::Unchecked);
    CHECK_FALSE(exportSheets->isEnabled());

    QFile calls(QDir(tmp.path()).filePath("calls.txt"));
    REQUIRE(calls.open(QIODevice::ReadOnly));
    const QString log = QString::fromUtf8(calls.readAll());
    CHECK(log.contains("\"art-like\", \"maddog\", \"hmxxxx\"]"));
    CHECK(log.contains("\"art-aimed\", \"maddog\", \"--fallout2\"]"));
    CHECK(log.contains("\\\"eyes\\\":[50,30]"));
}

// Hidden: the window on the mod's real tools, off screen, each tab saved as a picture. Changes nothing.
//   GECKO_CRITTER_ROOT=<mod folder> GECKO_ART_SPRITE=<a sprite> GECKO_SHOTS_DIR=<folder> qt_tests "[.critter-art-live]"
TEST_CASE("A critter's sounds and pictures on the mod's own tools", "[.critter-art-live]") {
    const QString root = qEnvironmentVariable("GECKO_CRITTER_ROOT");
    const QString sprite = qEnvironmentVariable("GECKO_ART_SPRITE");
    const QString shots = qEnvironmentVariable("GECKO_SHOTS_DIR");
    if (root.isEmpty() || sprite.isEmpty() || shots.isEmpty()) {
        SKIP("set GECKO_CRITTER_ROOT, GECKO_ART_SPRITE and GECKO_SHOTS_DIR");
    }
    geck::ModToolsRunner runner(std::filesystem::path(root.toStdU16String()), "python");
    geck::CritterArtDialog dialog(&runner, sprite, 0);
    dialog.show();
    auto* like = dialog.findChild<QPushButton*>("likeButton");
    auto* tabs = dialog.findChild<QTabWidget*>("artTabs");
    REQUIRE((like && tabs));
    REQUIRE(QTest::qWaitFor([&]() { return like->isEnabled(); }, 120000));
    for (int i = 0; i < tabs->count(); ++i) {
        tabs->setCurrentIndex(i);
        QTest::qWait(100);
        REQUIRE(dialog.grab().save(QDir(shots).filePath(QString("critter-art-%1.png").arg(i))));
    }
}
