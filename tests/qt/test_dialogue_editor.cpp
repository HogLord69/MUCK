#include <catch2/catch_test_macros.hpp>

#include "ui/assets/ModToolsRunner.h"
#include "ui/dialogs/DialogueEditorDialog.h"
#include "ui/dialogs/DialogueScreenWidget.h"

#include <QComboBox>
#include <QDir>
#include <QFile>
#include <QImage>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPushButton>
#include <QTemporaryDir>
#include <QTest>

#include <algorithm>
#include <filesystem>
#include <fstream>

namespace {

void writeText(const std::filesystem::path& path, const std::string& text) {
    std::filesystem::create_directories(path.parent_path());
    std::ofstream(path, std::ios::binary) << text;
}

// A stand-in for the mod's tools/gecko_assets.py: a conversation of three replies and a route, a head, a save.
const char* FAKE_TOOLS = R"PY(import json, os, shutil, sys
kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(kit, "calls.txt"), "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
cmd = sys.argv[1]
def at(name):
    return os.path.join(kit, name)
if cmd == "dialogue-open":
    opt = lambda text, target, mood=None, low=False: {"text": text, "target": target, "mood": mood, "cond": None,
                                                       "act": "", "low": low}
    model = {"file": at("zztalk.dlg"), "script": "zztalk", "head": {"expr": "-1", "bg": "-1"}, "nodes": [
        {"name": "start", "say": "Yes?", "mood": None, "voice": None, "routes": [], "code": False,
         "options": [opt("Who are you?", "who"), opt("Goodbye.", "end"), opt("Me friend!", "who", "good", True)]},
        {"name": "who", "say": "Nobody you need to know.", "mood": "bad", "voice": None, "routes": [], "code": False,
         "options": [opt("Back.", "start")]},
        {"name": "skip", "say": None, "mood": None, "voice": None, "routes": [[None, "who"]], "code": False,
         "options": []}]}
    out = {"ok": True, "new": True, "script": "zztalk", "model": model,
           "art": {"screen": at("screen.png"), "font": {"sheet": at("font.png"), "cell_width": 10, "max_height": 9,
                   "letter_spacing": 1, "word_spacing": 5, "line_spacing": 1, "widths": [6] * 256},
                   "colors": {"text": [0, 250, 0], "hover": [255, 255, 120], "good": [0, 0, 250],
                              "good_hover": [250, 0, 250], "bad": [250, 0, 0], "bad_hover": [250, 80, 80]}},
           "heads": [{"index": 57, "name": "rwdgl"}], "backdrops": [{"index": 16, "name": "wastelnd"}],
           "critter": None}
elif cmd == "dialogue-head":
    head = sys.argv[sys.argv.index("--head") + 1]
    if head == "-1":
        out = {"ok": True, "head": None, "backdrop": None, "head_index": -1, "bg_index": -1}
    else:
        strips = {f: {"png": at("strip.png"), "frames": 2} for f in ("nf1", "gf1", "bf1", "ng", "gn", "nb", "bn", "np", "gp", "bp")}
        out = {"ok": True, "head": {"index": 57, "name": "rwdgl", "strips": strips, "voices": ["rwdgl1"], "mods_own": True, "gestures": {}},
               "backdrop": None, "head_index": 57, "bg_index": -1}
elif cmd == "dialogue-voice":
    out = {"ok": True, "wav": at("line.wav"), "seconds": 1.0, "mouths": [[0, 0], [300, 1]]}
elif cmd == "dialogue-add-voice":
    if "bad.wav" in sys.argv[sys.argv.index("--sound") + 1]:
        out = {"ok": False, "error": "The recording is too short."}
    else:
        out = {"ok": True, "name": "rwdgl", "stem": "rwdgl2", "speech": "sound/speech/rwdgl/", "seconds": 1.0, "cues": []}
elif cmd == "dialogue-save":
    shutil.copy(sys.argv[sys.argv.index("--model") + 1], at("model_seen.json"))
    out = {"ok": True, "script": "zztalk", "index": 1700, "line": 1701}
else:
    out = {"ok": False, "error": "not this command"}
print(json.dumps(out))
)PY";

} // namespace

TEST_CASE("The dialogue editor plays a conversation as the player sees it, edits it and saves it", "[qt][dialogue]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    writeText(kit / "tools" / "gecko_assets.py", FAKE_TOOLS);
    QImage screen(640, 480, QImage::Format_RGB32);
    screen.fill(QColor(60, 50, 40));
    REQUIRE(screen.save(QDir(tmp.path()).filePath("screen.png")));
    QImage font(160, 144, QImage::Format_ARGB32);
    font.fill(QColor(255, 255, 255, 255));
    REQUIRE(font.save(QDir(tmp.path()).filePath("font.png")));
    QImage strip(388 * 2, 200, QImage::Format_ARGB32);
    strip.fill(QColor(200, 150, 100, 255));
    REQUIRE(strip.save(QDir(tmp.path()).filePath("strip.png")));

    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "dialogue-voice" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }
    geck::DialogueEditorDialog dialog(&runner, QString(), "Vault Dweller", 0);
    REQUIRE(QTest::qWaitFor([&]() { return dialog.isReady(); }, 60000));
    auto* screenWidget = dialog.findChild<geck::DialogueScreenWidget*>("dialogueScreen");
    REQUIRE(screenWidget != nullptr);

    // the start, as the player of normal Intelligence sees it: two options, both in the box
    CHECK(dialog.currentNode() == "start");
    CHECK(dialog.mood() == "neutral");
    CHECK(dialog.shownOptions() == QList<int>({ 0, 1 }));
    CHECK(screenWidget->optionsShown() == 2);
    CHECK(dialog.nodeNames() == QStringList({ "start", "who", "skip" }));

    // following an option: the next reply, and its mood moves the head (neutral to bad)
    dialog.chooseOption(0);
    CHECK(dialog.currentNode() == "who");
    CHECK(dialog.mood() == "bad");

    // a player of low Intelligence sees the low option only; its good mood, then the reply's bad one: back to neutral
    dialog.restart();
    CHECK(dialog.mood() == "neutral");
    dialog.setLowIntelligence(true);
    CHECK(dialog.shownOptions() == QList<int>({ 2 }));
    dialog.chooseOption(0);
    CHECK(dialog.currentNode() == "who");
    CHECK(dialog.mood() == "neutral");
    dialog.setLowIntelligence(false);

    // a reply that goes on by itself shows where it goes
    dialog.goTo("skip");
    CHECK(dialog.currentNode() == "who");

    // editing: the reply's words, its mood, a new option to a new reply
    dialog.restart();
    dialog.setReplyText("Hello there,   stranger.");
    CHECK(dialog.node("start")->say == "Hello there, stranger.");
    dialog.setReplyMood("good");
    const QString added = dialog.addReply("A new reply.");
    CHECK(added == "reply1");
    dialog.addOption({ "Tell me more.", added, "good", QString(), QString(), false });
    CHECK(dialog.node("start")->options.size() == 4);
    CHECK(dialog.shownOptions().size() == 3);
    dialog.chooseOption(2);
    CHECK(dialog.currentNode() == "reply1");

    // the screen is drawn: the screen art and the text in it
    const QImage drawn = screenWidget->render();
    CHECK(drawn.size() == QSize(640, 480));
    CHECK(drawn.pixelColor(10, 10) == QColor(60, 50, 40));

    // a talking head: its frames come, and its voiced lines
    auto* sizeHead = dialog.findChild<QPushButton*>("sizeHeadButton");
    REQUIRE(sizeHead != nullptr);
    CHECK_FALSE(sizeHead->isEnabled()); // no head, nothing to size
    dialog.setHead(57);
    CHECK(dialog.headExpression() == "57");
    auto* voice = dialog.findChild<QComboBox*>("voiceCombo");
    REQUIRE(voice != nullptr);
    REQUIRE(QTest::qWaitFor([&]() { return voice->findData("rwdgl1") >= 0; }, 60000));
    dialog.restart();
    dialog.setReplyVoice("rwdgl1");

    // a recording of its own for the reply: made the head's line and given to the reply; one that fails changes nothing
    auto* addVoice = dialog.findChild<QPushButton*>("addVoiceButton");
    REQUIRE(addVoice != nullptr);
    REQUIRE(QTest::qWaitFor([&]() { return addVoice->isEnabled(); }, 60000));
    const QString before = voice->currentData().toString();
    dialog.addVoice("bad.wav");
    CHECK(dialog.isAddingVoice());
    CHECK_FALSE(addVoice->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return !dialog.isAddingVoice(); }, 60000));
    CHECK(voice->currentData().toString() == before);
    dialog.addVoice("reply.wav");
    REQUIRE(QTest::qWaitFor([&]() { return !dialog.isAddingVoice(); }, 60000));
    CHECK(voice->currentData().toString() == "rwdgl2");
    CHECK(voice->findData("rwdgl1") >= 0);
    voice->setCurrentIndex(std::max(0, voice->findData(before)));

    // Save: the conversation as it was left, and the script's number for the map
    dialog.save();
    REQUIRE(QTest::qWaitFor([&]() { return dialog.savedIndex() == 1700; }, 60000));
    QFile seen(QDir(tmp.path()).filePath("model_seen.json"));
    REQUIRE(seen.open(QIODevice::ReadOnly));
    const QJsonObject model = QJsonDocument::fromJson(seen.readAll()).object();
    CHECK(model.value("head").toObject().value("expr").toString() == "57");
    const QJsonArray nodes = model.value("nodes").toArray();
    REQUIRE(nodes.size() == 4);
    const QJsonObject start = nodes.at(0).toObject();
    CHECK(start.value("say").toString() == "Hello there, stranger.");
    CHECK(start.value("mood").toString() == "good");
    CHECK(start.value("voice").toString() == "rwdgl1");
    CHECK(start.value("options").toArray().at(3).toObject().value("target").toString() == "reply1");
    CHECK(start.value("options").toArray().at(2).toObject().value("low").toBool());
    CHECK(nodes.at(2).toObject().value("say").isNull()); // the route keeps no words of its own
    CHECK(nodes.at(3).toObject().value("name").toString() == "reply1");
}

// Hidden: the editor on the mod's real tools, off screen, as pictures; nothing is saved.
//   GECKO_DIALOGUE_ROOT=<mod folder> GECKO_SHOTS_DIR=<folder> qt_tests "[.dialogue-live]"
TEST_CASE("The dialogue editor on the mod's own tools", "[.dialogue-live]") {
    const QString root = qEnvironmentVariable("GECKO_DIALOGUE_ROOT");
    const QString shots = qEnvironmentVariable("GECKO_SHOTS_DIR");
    if (root.isEmpty() || shots.isEmpty()) {
        SKIP("set GECKO_DIALOGUE_ROOT and GECKO_SHOTS_DIR");
    }
    geck::ModToolsRunner runner(std::filesystem::path(root.toStdU16String()), "python");
    {
        geck::DialogueEditorDialog dialog(&runner, "rwdemo", "Demo Girl", 0);
        dialog.show();
        REQUIRE(QTest::qWaitFor([&]() { return dialog.isReady(); }, 120000));
        auto* head = dialog.findChild<QComboBox*>("headCombo");
        REQUIRE(head != nullptr);
        REQUIRE(QTest::qWaitFor([&]() { return head->currentIndex() > 0; }, 120000)); // the head is in
        QTest::qWait(500);
        REQUIRE(dialog.grab().save(QDir(shots).filePath("dialogue-head.png")));
        dialog.chooseOption(0);
        QTest::qWait(700);
        REQUIRE(dialog.grab().save(QDir(shots).filePath("dialogue-head-2.png")));
    }
    {
        geck::DialogueEditorDialog dialog(&runner, "lamzero", "Bishop Zero", 0x01000010);
        dialog.show();
        REQUIRE(QTest::qWaitFor([&]() { return dialog.isReady(); }, 120000));
        QTest::qWait(800);
        REQUIRE(dialog.grab().save(QDir(shots).filePath("dialogue-nohead.png")));
    }
}
