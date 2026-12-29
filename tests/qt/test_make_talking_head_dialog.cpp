#include <catch2/catch_test_macros.hpp>

#include "ui/assets/ModToolsRunner.h"
#include "ui/dialogs/HeadFramingWidget.h"
#include "ui/dialogs/HeadLookWidget.h"
#include "ui/dialogs/HeadMoveWidget.h"
#include "ui/dialogs/HeadTeethWidget.h"
#include "ui/dialogs/JointMarksWidget.h"
#include "ui/dialogs/MakeTalkingHeadDialog.h"

#include <QApplication>
#include <QCheckBox>
#include <QDir>
#include <QFile>
#include <QImage>
#include <QLabel>
#include <QLineEdit>
#include <QLineF>
#include <QPainter>
#include <QPushButton>
#include <QSlider>
#include <QTabWidget>
#include <QTableWidget>
#include <QTemporaryDir>
#include <QTest>
#include <QWheelEvent>

#include <algorithm>
#include <filesystem>
#include <fstream>

namespace {

std::string joined(const QStringList& list) {
    return list.join(" | ").toStdString();
}

void writeText(const std::filesystem::path& path, const std::string& text) {
    std::filesystem::create_directories(path.parent_path());
    std::ofstream(path, std::ios::binary) << text;
}

// A stand-in for the mod's tools/gecko_assets.py: answers the head commands, and notes each one's arguments.
const char* FAKE_TOOLS = R"PY(import json, os, sys, tempfile

kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

calls_dir = os.path.join(kit, "calls")
os.makedirs(calls_dir, exist_ok=True)

fd, calls_path = tempfile.mkstemp(
    prefix="call-",
    suffix=".json",
    dir=calls_dir
)

with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(sys.argv[1:], f)

cmd = sys.argv[1]
work = os.path.join(kit, "work")
still = {"png": os.path.join(kit, "still.png"), "px": 300.0, "x0": 300.0, "y0": 0.0, "top": 0.03, "chin": 0.66,
         "points": {"L Pupil": [-0.06, -0.1, 0.4], "R Pupil": [0.06, -0.1, 0.4], "Chin": [0.0, -0.1, 0.1],
                    "Top": [0.0, 0.0, 0.55]}}
if cmd == "head-load":
    os.makedirs(work, exist_ok=True)
    out = {"ok": True, "work": work, "front": os.path.join(kit, "view.png"), "side": os.path.join(kit, "view.png"),
           "view": {"size": 640, "scale": 1000.0, "cx": 0.0, "cy": 0.0, "cz": 0.3, "lo": [-0.3, -0.2, 0.0],
                    "hi": [0.3, 0.2, 0.6]},
           "joints": {"L Pupil": [-0.06, -0.1, 0.4], "R Pupil": [0.06, -0.1, 0.4], "Chin": [0.0, -0.1, 0.1],
                      "Top": [0.0, 0.0, 0.55], "Throat": [0.0, -0.05, 0.05], "Nape": [-0.1, -0.2, 0.2]},
           "bones": [["L Pupil", "R Pupil"]],
           "labels": {"L Pupil": "its left pupil", "R Pupil": "its right pupil", "Chin": "the bottom of the chin",
                      "Top": "the top of the head"}, "turn": int(sys.argv[sys.argv.index("--turn") + 1]), "still": still}
elif cmd == "head-screen":
    out = {"ok": True, "screen": os.path.join(kit, "view.png"), "bg": 2, "backdrop": os.path.join(kit, "mouth.png"),
           "backdrops": [{"index": 1, "name": "back1"}, {"index": 2, "name": "rstymetl"}]}
elif cmd == "head-test":
    import time
    if "--points" in sys.argv:
        import shutil
        shutil.copy(sys.argv[sys.argv.index("--points") + 1], os.path.join(kit, "points_seen.json"))
    out = {"ok": True, "work": work, "name": sys.argv[sys.argv.index("--name") + 1],
           "preview": os.path.join(kit, "mouth.png"), "rest": os.path.join(kit, "mouth.png"),
           "mouths": [os.path.join(kit, "mouth.png")] * 9, "still": still}
    if "--gestures" in sys.argv:
        out["gestures"] = {"n": {"png": os.path.join(kit, "view.png"), "size": [200, 200],
                                 "pieces": [[0, 0, 200, 200, 0, 0]] * 28 + [[200, 0, 20, 10, 90, 120]] * 280}}
elif cmd == "head-mouth":
    through = 4 if "--teeth=0.0020,1.00" in sys.argv else 0
    out = {"ok": True, "closed": through, "open": 20,
           "pictures": [{"png": os.path.join(kit, "mouth.png"), "name": n} for n in ("Lips closed", "Smiling", "ah", "ee")]}
elif cmd == "head-move":
    out = {"ok": True, "held": 100 if "--glasses=yes" in sys.argv else 0, "eyes_plain": [],
           "worn": os.path.join(kit, "mouth.png") if "--glasses=yes" in sys.argv else "",
           "neck": {"Throat": [0.0, -0.04, 0.06], "Nape": [-0.1, -0.2, 0.22]},
           "pictures": [{"png": os.path.join(kit, "mouth.png"), "name": str(n)} for n in range(6)]}
elif cmd == "head-look":
    out = {"ok": True, "eyes_lost": [], **{n: os.path.join(kit, "mouth.png") for n in ("face", "eyes", "game")}}
elif cmd == "head-voice":
    stem = sys.argv[sys.argv.index("--stem") + 1]
    out = {"ok": True, "stem": stem, "wav": os.path.join(kit, "line.wav"), "seconds": 1.5,
           "mouths": [[0, 0], [200, 1], [450, 6], [900, 3], [1300, 0]],
           "cues": [["Welcome to the wastes.", "smile", 0]], "act": [[0, 0], [100, 15], [170, 1]], "lid": [[300, 1], [355, 2], [440, 0]]}
elif cmd == "head-gestures":
    cues = json.load(open(sys.argv[sys.argv.index("--cues") + 1], encoding="utf-8"))
    out = {"ok": True, "stem": "vault1", "cues": [[s, g, 0] for s, g in cues], "act": [[0, 0], [100, 6]], "lid": []}
elif cmd == "head-name":
    name = sys.argv[sys.argv.index("--name") + 1] or "vault"
    out = {"ok": True, "name": name, "problem": "The mod already has a head called taken." if name == "taken" else None}
elif cmd == "head-make":
    name = sys.argv[sys.argv.index("--name") + 1]
    lines = sys.argv[sys.argv.index("--lines") + 1:]
    out = {"ok": True, "name": name, "index": 59, "lines": lines}
else:
    out = {"ok": False, "error": "not this command"}
print(json.dumps(out))
)PY";

} // namespace

TEST_CASE("Make Talking Head reads a head, tests it, gives it voiced lines and makes it", "[qt][talkinghead]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    writeText(kit / "tools" / "gecko_assets.py", FAKE_TOOLS);
    QImage view(640, 640, QImage::Format_RGB32);
    view.fill(QColor(200, 200, 200));
    REQUIRE(view.save(QDir(tmp.path()).filePath("view.png")));
    QImage mouth(388, 200, QImage::Format_RGB32);
    mouth.fill(QColor(30, 20, 10));
    REQUIRE(mouth.save(QDir(tmp.path()).filePath("mouth.png")));
    // the head as the game's camera sees it: shoulders cut off at 0.9 of the window's height
    QImage still(600, 600, QImage::Format_ARGB32);
    still.fill(Qt::transparent);
    {
        QPainter p(&still);
        p.fillRect(QRect(240, 9, 120, 189), QColor(200, 150, 120));
        p.fillRect(QRect(150, 198, 300, 72), QColor(80, 60, 40));
    }
    REQUIRE(still.save(QDir(tmp.path()).filePath("still.png")));
    writeText(kit / "Vault_Head.glb", "glTF");
    writeText(kit / "line.wav", "RIFF");

    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "head-name", "--name", "" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }
    geck::MakeTalkingHeadDialog dialog(&runner);
    auto* make = dialog.findChild<QPushButton*>("makeButton");
    auto* test = dialog.findChild<QPushButton*>("testButton");
    auto* name = dialog.findChild<QLineEdit*>("headNameEdit");
    auto* teeth = dialog.findChild<QCheckBox*>("teethCheck");
    auto* points = dialog.findChild<geck::JointMarksWidget*>("facePoints");
    auto* tabs = dialog.findChild<QTabWidget*>("headTabs");
    auto* table = dialog.findChild<QTableWidget*>("lineTable");
    auto* play = dialog.findChild<QPushButton*>("playButton");
    REQUIRE((make && test && name && teeth && points && tabs && table && play));
    CHECK_FALSE(make->isEnabled());
    CHECK_FALSE(test->isEnabled()); // nothing read yet
    CHECK(tabs->tabText(0) == "Face");
    CHECK(tabs->tabText(1) == "Movement");
    CHECK(tabs->tabText(2) == "Size and Place");
    CHECK(tabs->tabText(3) == "Teeth");
    CHECK(tabs->tabText(4) == "Look");
    CHECK(tabs->tabText(5) == "Voice");
    auto* teethSet = dialog.findChild<geck::HeadTeethWidget*>("headTeeth");
    auto* back = dialog.findChild<QSlider*>("teethBackSlider");
    auto* state = dialog.findChild<QLabel*>("teethState");
    REQUIRE((teethSet && back && state));
    CHECK_FALSE(back->isEnabled());
    auto* framing = dialog.findChild<geck::HeadFramingWidget*>("headFraming");
    auto* size = dialog.findChild<QSlider*>("headSizeSlider");
    REQUIRE((framing && size));

    // reading the model shows its face's points and tests it by itself; a free name is suggested
    dialog.loadModel(QDir(tmp.path()).filePath("Vault_Head.glb"));
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(name->text() == "vault");
    CHECK(points->joints().size() == 6);
    const QString work = QDir::toNativeSeparators(QDir(tmp.path()).filePath("work")); // as the tools say it
    // the first Test is at the size that hides where the model was cut off
    CHECK(framing->isFitted());
    CHECK(framing->cutColumns() == 0);
    CHECK(framing->framing().size() > 1.1);
    const QString fit = "--framing=" + framing->framing().text();
    CHECK(joined(dialog.testArguments()) == joined(QStringList{ work, "--name", "vault", "--teeth=0.0080,1.00", fit, "--clay=0.00", "--eyes=own", "--glasses=no", "--covered=none", "--eyeballs=yes", "--open=0.70" }));

    // its teeth: the mouth is drawn when their tab is opened; moved forward they come through the lips, and it is said;
    // Test is asked for them as they stand
    CHECK(teethSet->closedPixels() == -1);
    tabs->setCurrentIndex(3);
    REQUIRE(QTest::qWaitFor([&]() { return teethSet->closedPixels() == 0; }, 60000));
    CHECK(state->text().contains("none of its teeth show"));
    back->setValue(2);
    CHECK_FALSE(make->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return teethSet->closedPixels() == 4; }, 60000));
    CHECK(state->text().contains("come through its closed lips"));
    back->setValue(9);
    REQUIRE(QTest::qWaitFor([&]() { return teethSet->closedPixels() == 0; }, 60000));
    CHECK(dialog.testArguments().contains("--teeth=0.0090,1.00"));
    tabs->setCurrentIndex(0);
    test->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));

    // its look: drawn when its tab is opened and again as it is changed; Test is asked for it so
    auto* look = dialog.findChild<geck::HeadLookWidget*>("headLook");
    auto* clay = dialog.findChild<QSlider*>("claySlider");
    REQUIRE((look && clay));
    tabs->setCurrentIndex(4);
    REQUIRE(QTest::qWaitFor([&]() { return look->isShown(); }, 60000));
    CHECK(make->isEnabled()); // looked at, not changed
    clay->setValue(66);
    CHECK_FALSE(make->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return look->isShown(); }, 60000));
    CHECK(dialog.testArguments().contains("--clay=0.66"));
    tabs->setCurrentIndex(0);
    test->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));

    // its glasses: ticked, its moves are drawn with them held still, and Test is asked for it so; the throat and the nape
    // nobody has moved go where the tools found them, the other dots stay
    auto* moves = dialog.findChild<geck::HeadMoveWidget*>("headMove");
    auto* glasses = dialog.findChild<QCheckBox*>("glassesCheck");
    REQUIRE((moves && glasses));
    const QVector3D chin = points->joints().value("Chin");
    CHECK(points->joints().value("Throat") == QVector3D(0.0F, -0.05F, 0.05F));
    tabs->setCurrentIndex(1);
    REQUIRE(QTest::qWaitFor([&]() { return moves->isShown(); }, 60000));
    CHECK(make->isEnabled());
    CHECK(points->joints().value("Throat") == QVector3D(0.0F, -0.04F, 0.06F));
    CHECK(points->joints().value("Chin") == chin);
    glasses->setChecked(true);
    CHECK_FALSE(make->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return moves->isShown(); }, 60000));
    CHECK(dialog.testArguments().contains("--glasses=yes"));
    tabs->setCurrentIndex(0);
    test->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));

    // a face moved whole keeps its middle when the tools find its neck again: a dot moved alone still mirrors about it
    const auto drag = [&](const QPointF& a, const QPointF& b) {
        QTest::mousePress(points, Qt::LeftButton, Qt::NoModifier, a.toPoint());
        QTest::mouseMove(points, ((a + b) / 2).toPoint());
        QTest::mouseMove(points, b.toPoint());
        QTest::mouseRelease(points, Qt::LeftButton, Qt::NoModifier, b.toPoint());
    };
    const auto front = [&](const QString& dot) { return points->dotAt(dot, geck::JointMarksWidget::Pane::Front); };
    const auto across = [&]() { return points->joints().value("L Pupil").x() + points->joints().value("R Pupil").x(); };
    drag(front("R Pupil") - QPointF(16, 16), front("L Pupil") + QPointF(16, 16));
    REQUIRE(points->selected() == QSet<QString>{ "L Pupil", "R Pupil" });
    drag(front("L Pupil"), front("L Pupil") + QPointF(20, 0));
    const float middle = across();
    REQUIRE(std::abs(middle) > 0.02F);
    tabs->setCurrentIndex(1);
    REQUIRE(QTest::qWaitFor([&]() { return moves->isShown(); }, 60000));
    tabs->setCurrentIndex(0);
    drag(front("Chin") + QPointF(40, 0), front("Chin") + QPointF(41, 0)); // an empty spot: they are let go
    REQUIRE(points->selected().isEmpty());
    drag(front("L Pupil"), front("L Pupil") + QPointF(0, 10));
    CHECK(std::abs(across() - middle) < 0.01F);
    test->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));

    // a moved point or the teeth taken off needs a new Test before Make
    const QPointF from = points->dotAt("L Pupil", geck::JointMarksWidget::Pane::Front);
    QTest::mousePress(points, Qt::LeftButton, Qt::NoModifier, from.toPoint());
    QTest::mouseMove(points, (from + QPointF(5, -5)).toPoint());
    QTest::mouseRelease(points, Qt::LeftButton, Qt::NoModifier, (from + QPointF(5, -5)).toPoint());
    CHECK_FALSE(make->isEnabled());
    teeth->setChecked(false);
    const QStringList args = dialog.testArguments();
    CHECK(args.contains("--points"));
    CHECK(args.contains("--no-teeth"));
    CHECK_FALSE(back->isEnabled());
    test->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    QFile seen(QDir(tmp.path()).filePath("points_seen.json"));
    REQUIRE(seen.open(QIODevice::ReadOnly));
    const QByteArray sent = seen.readAll();
    CHECK(sent.contains("L Pupil"));
    CHECK_FALSE(sent.contains("Throat")); // left to the tools, which find it again for the dots as they are now

    // so does the head made larger by hand, and the Test is asked for that size
    size->setValue(140);
    CHECK_FALSE(make->isEnabled());
    CHECK_FALSE(framing->isFitted());
    CHECK(framing->framing().size() > 1.39);
    const QString larger = "--framing=" + framing->framing().text();
    CHECK(dialog.testArguments().contains(larger));
    test->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(dialog.testArguments().contains(larger)); // the Test's own still leaves the size as it was chosen

    // the mouse wheel zooms a view about the point under the pointer, that view only
    using Pane = geck::JointMarksWidget::Pane;
    const QPointF eye = points->dotAt("R Pupil", Pane::Front);
    const double apart = QLineF(eye, points->dotAt("Chin", Pane::Front)).length();
    QWheelEvent wheel(eye, points->mapToGlobal(eye), QPoint(), QPoint(0, 120 * 4), Qt::NoButton, Qt::NoModifier,
        Qt::NoScrollPhase, false);
    QApplication::sendEvent(points, &wheel);
    CHECK(points->zoomOf(Pane::Front) > 2.0);
    CHECK(points->zoomOf(Pane::Side) == 1.0);
    CHECK(QLineF(eye, points->dotAt("R Pupil", Pane::Front)).length() < 1.0); // the point under the pointer stays
    CHECK(QLineF(points->dotAt("R Pupil", Pane::Front), points->dotAt("Chin", Pane::Front)).length() > apart * 2.0);
    points->resetZoom();
    CHECK(points->zoomOf(Pane::Front) == 1.0);

    // a line from a recording: named for the head, made, and played on its mouths as the engine picks them
    dialog.addLine(QDir(tmp.path()).filePath("line.wav"), "Welcome to the wastes.");
    CHECK(dialog.lineCount() == 1);
    CHECK(tabs->currentIndex() == 5);
    REQUIRE(QTest::qWaitFor([&]() { return dialog.lineMade(0); }, 60000));
    CHECK(table->item(0, 0)->text() == "vault1");
    CHECK(table->item(0, 2)->text() == "Welcome to the wastes.");
    CHECK(dialog.mouthAt(0, 0) == 0);
    CHECK(dialog.mouthAt(0, 300) == 1);
    CHECK(dialog.mouthAt(0, 450) == 6);
    CHECK(dialog.mouthAt(0, 1000) == 3);
    CHECK(dialog.mouthAt(0, 5000) == 0);
    table->selectRow(0);
    CHECK(play->isEnabled());
    play->click(); // no sound off screen; the mouths change on the clock
    QTest::qWait(100);
    dialog.addLine(QDir(tmp.path()).filePath("line.wav"), "");
    REQUIRE(QTest::qWaitFor([&]() { return dialog.lineMade(1); }, 60000));
    CHECK(table->item(1, 0)->text() == "vault2");

    // its gestures: picked by what it says, shown in its row, and changed
    CHECK(table->item(0, 3)->text() == "Smile");
    table->selectRow(0);
    CHECK(dialog.findChild<QPushButton*>("gesturesButton")->isEnabled());
    dialog.setGestures(0, { { "Welcome to the wastes.", "nod" } });
    REQUIRE(QTest::qWaitFor([&]() { return dialog.gesturesOf(0) == "Nod"; }, 60000));
    CHECK(table->item(0, 3)->text() == "Nod");
    auto* gestures = dialog.findChild<QCheckBox*>("gesturesCheck");
    REQUIRE(gestures != nullptr);
    CHECK_FALSE(dialog.testArguments().contains("--gestures"));
    gestures->setChecked(true);
    CHECK_FALSE(make->isEnabled());
    CHECK(dialog.testArguments().contains("--gestures"));
    test->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    play->click();
    QTest::qWait(250);

    // Make: the last Test's files under the head's name, and the lines that have their sound
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(joined(dialog.makeArguments().mid(1, 4)) == joined(QStringList{ "--test-name", "vault", "--name", "vault" }));
    CHECK(dialog.makeArguments().mid(dialog.makeArguments().indexOf("--lines") + 1) == QStringList({ "vault1", "vault2" }));
    make->click();
    REQUIRE(QTest::qWaitFor([&]() { return dialog.headsMade() == 1; }, 60000));
    const auto* info = dialog.findChild<QLabel*>("infoLabel");
    REQUIRE(info != nullptr);
    CHECK(info->text().contains("head number 59"));
    CHECK(info->text().contains("2 voiced line(s)"));

    // a name that is taken is said, and Make waits for another
    name->setText("taken");
    emit name->textEdited(name->text());
    REQUIRE(QTest::qWaitFor([&]() {
        const auto labels = dialog.findChildren<QLabel*>();
        return std::any_of(labels.begin(), labels.end(),
            [](const QLabel* l) { return l->text().contains("already has a head called taken"); });
    },
        60000));
    CHECK_FALSE(make->isEnabled());

    QDir callsDir(QDir(tmp.path()).filePath("calls"));
    REQUIRE(callsDir.exists());

    const QStringList callFiles =
        callsDir.entryList({ "*.json" }, QDir::Files, QDir::Name);

    QString log;

    for (const QString& fileName : callFiles) {
        QFile call(callsDir.filePath(fileName));
        REQUIRE(call.open(QIODevice::ReadOnly));
        log += QString::fromUtf8(call.readAll());
        log += '\n';
    }
    CHECK(log.count("\"head-test\"") == 8);
    CHECK(log.count("\"head-gestures\"") == 1);
    CHECK(log.count("\"head-move\"") == 3);
    CHECK(log.count("\"head-look\"") == 2);
    CHECK(log.count("\"head-mouth\"") == 3);
    CHECK(log.contains(fit));
    CHECK(log.contains(larger));
    CHECK(log.count("\"head-voice\"") == 2);
    CHECK(log.count("\"head-make\"") == 1);
}

// Hidden: the dialog on the mod's real tools, off screen, from a model to its Test and a voiced line, as pictures.
//   GECKO_HEAD_ROOT=<mod folder> GECKO_HEAD_MODEL=<a head model> GECKO_HEAD_SOUND=<a .wav> GECKO_HEAD_WORDS=<its words>
//   GECKO_SHOTS_DIR=<folder> qt_tests "[.talkinghead-live]"
TEST_CASE("Make Talking Head on the mod's own tools, from a model to a voiced line", "[.talkinghead-live]") {
    const QString root = qEnvironmentVariable("GECKO_HEAD_ROOT");
    const QString model = qEnvironmentVariable("GECKO_HEAD_MODEL");
    const QString sound = qEnvironmentVariable("GECKO_HEAD_SOUND");
    const QString shots = qEnvironmentVariable("GECKO_SHOTS_DIR");
    if (root.isEmpty() || model.isEmpty() || sound.isEmpty() || shots.isEmpty()) {
        SKIP("set GECKO_HEAD_ROOT, GECKO_HEAD_MODEL, GECKO_HEAD_SOUND and GECKO_SHOTS_DIR");
    }
    geck::ModToolsRunner runner(std::filesystem::path(root.toStdU16String()), "python");
    geck::MakeTalkingHeadDialog dialog(&runner);
    dialog.show();
    auto* test = dialog.findChild<QPushButton*>("testButton");
    auto* tabs = dialog.findChild<QTabWidget*>("headTabs");
    auto* table = dialog.findChild<QTableWidget*>("lineTable");
    auto* play = dialog.findChild<QPushButton*>("playButton");
    REQUIRE((test && tabs && table && play));
    dialog.loadModel(model);
    REQUIRE(QTest::qWaitFor([&]() { return test->isEnabled(); }, 900000)); // read, then tested
    QTest::qWait(600);                                                     // a few frames of the head
    REQUIRE(dialog.grab().save(QDir(shots).filePath("talking-head.png")));
    auto* dots = dialog.findChild<geck::JointMarksWidget*>("facePoints");
    REQUIRE(dots != nullptr);
    const QPointF mouth = dots->dotAt("Bite", geck::JointMarksWidget::Pane::Front);
    dots->zoomAt(geck::JointMarksWidget::Pane::Front, mouth, 4.0); // the mouth close up
    QTest::qWait(200);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("talking-head-zoom.png")));
    dots->resetZoom();
    if (!qEnvironmentVariable("GECKO_HEAD_GLASSES").isEmpty()) { // the model wears glasses
        dialog.findChild<QCheckBox*>("glassesCheck")->setChecked(true);
    }
    tabs->setCurrentIndex(1); // its moves
    auto* moves = dialog.findChild<geck::HeadMoveWidget*>("headMove");
    REQUIRE(QTest::qWaitFor([&]() { return moves->isShown(); }, 300000));
    QTest::qWait(200);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("talking-head-moves.png")));
    tabs->setCurrentIndex(2); // in the dialogue window
    QTest::qWait(300);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("talking-head-size.png")));
    tabs->setCurrentIndex(3); // its teeth
    auto* mouths = dialog.findChild<geck::HeadTeethWidget*>("headTeeth");
    REQUIRE(QTest::qWaitFor([&]() { return mouths->closedPixels() >= 0; }, 300000));
    QTest::qWait(200);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("talking-head-teeth.png")));
    auto* look = dialog.findChild<geck::HeadLookWidget*>("headLook");
    look->setLook({ 0.66, QColor(51, 84, 38) });
    tabs->setCurrentIndex(4); // its clay and its eyes
    REQUIRE(QTest::qWaitFor([&]() { return look->isShown(); }, 300000));
    QTest::qWait(200);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("talking-head-look.png")));
    dialog.addLine(sound, qEnvironmentVariable("GECKO_HEAD_WORDS"));
    REQUIRE(QTest::qWaitFor([&]() { return dialog.lineMade(0); }, 300000));
    table->selectRow(0);
    play->click();
    QTest::qWait(1900); // mid-line: a mouth on the head
    REQUIRE(dialog.grab().save(QDir(shots).filePath("talking-head-voice.png")));
}
