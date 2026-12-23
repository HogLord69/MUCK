#include <catch2/catch_test_macros.hpp>

#include "ui/assets/ModToolsRunner.h"
#include "ui/dialogs/BodyViewWidget.h"
#include "ui/dialogs/JointMarksWidget.h"
#include "ui/dialogs/MakeCritterDialog.h"

#include <QCheckBox>
#include <QComboBox>
#include <QDir>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QImage>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QSlider>
#include <QSpinBox>
#include <QTabWidget>
#include <QTemporaryDir>
#include <QTest>

#include <cmath>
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

// A stand-in for the mod's tools/gecko_assets.py: answers the critter commands, and notes each one's arguments.
const char* FAKE_TOOLS = R"PY(import json, os, sys
kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(kit, "calls.txt"), "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
cmd = sys.argv[1]
if cmd == "critter-load":
    os.makedirs(os.path.join(kit, "work"), exist_ok=True)
    # a model 1 wide, 0.4 deep and 2 tall, drawn 200 pixels a unit in pictures of 640
    out = {"ok": True, "work": os.path.join(kit, "work"), "rigged": False, "pose": "arms down", "notes": [],
           "marks": os.path.join(kit, "marks.png"), "front": os.path.join(kit, "view.png"),
           "side": os.path.join(kit, "view.png"),
           "view": {"size": 640, "scale": 200.0, "cx": 0.0, "cy": 0.0, "cz": 1.0, "height": 2.0,
                    "lo": [-0.5, -0.2, 0.0], "hi": [0.5, 0.2, 2.0]},
           "joints": {"Neck": [0.0, 0.0, 1.6], "Head": [0.0, 0.0, 1.75], "L Forearm": [-0.3, 0.0, 1.2],
                      "R Forearm": [0.3, 0.0, 1.2]},
           "bones": [["Neck", "Head"]],
           "labels": {"Neck": "base of the neck", "Head": "base of the skull", "L Forearm": "left elbow",
                      "R Forearm": "right elbow"}}
    if "--kind" in sys.argv:                         # a creature's joints are its kind's own, named its own way
        out["joints"] = {"Bip01 Head": [0.0, 0.4, 1.0], "Bip01FrontLeftLeg": [-0.3, 0.2, 0.5],
                         "Bip01FrontRightLeg": [0.3, 0.2, 0.5]}
        out["bones"] = [["Bip01 Head", "Bip01FrontLeftLeg"]]
        out["labels"] = {"Bip01 Head": "head", "Bip01FrontLeftLeg": "left front knee",
                         "Bip01FrontRightLeg": "right front knee"}
elif cmd == "critter-preview":
    if "--joints" in sys.argv:                       # kept, for the test to read what the dots were left at
        import shutil
        shutil.copy(sys.argv[sys.argv.index("--joints") + 1], os.path.join(kit, "joints_seen.json"))
    # the last walk is cleared away first, under the same name: Windows refuses that while a window has it open
    walk = os.path.join(kit, "walk.gif")
    try:
        if os.path.exists(walk):
            os.remove(walk)
        with open(walk, "wb") as f:                  # a GIF of one white pixel
            f.write(b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
                    b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")
        out = {"ok": True, "sheet": os.path.join(kit, "sheet.png"), "walk": walk}
    except OSError as e:
        out = {"ok": False, "error": "the last walk is still open: " + str(e)}
elif cmd == "critter-shape":
    # the body for the Shape view: a tetrahedron 2 tall, which the waist moves out along x as far as each point is
    import struct
    names = ["shoulders", "width", "chest", "waist", "belly", "arms", "head"]
    pts = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 2.0)]
    path = os.path.join(kit, "shape_view.bin")
    with open(path, "wb") as f:
        for p in pts:
            f.write(struct.pack("<3f", *p))
        for _ in pts:
            f.write(bytes([200, 160, 120, 255]))
        for tri in ((0, 1, 2), (0, 1, 3), (1, 2, 3), (0, 2, 3)):
            f.write(struct.pack("<3I", *tri))
        for n in names:
            for p in pts:
                f.write(struct.pack("<3f", p[0] if n == "waist" else 0.0, 0.0, 0.0))
        f.write(bytes([255, 255, 0, 0]))  # how much each point is skin's
    out = {"ok": True, "bin": path, "points": 4, "triangles": 4,
           "settings": [{"name": n, "lo": 0.5, "hi": 1.5} for n in names]}
elif cmd == "critter-name":
    i = sys.argv.index("--base")
    base = sys.argv[i + 1] or "hmvalt"
    out = {"ok": True, "base": base, "problem": "There is already a critter called hmtake." if base == "hmtake" else None,
           "name_problem": None}
else:
    out = {"ok": False, "error": "not this command"}
print(json.dumps(out))
)PY";

} // namespace

TEST_CASE("Make Critter reads a model, previews it and asks for a free sprite name", "[qt][critter]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    writeText(kit / "tools" / "gecko_assets.py", FAKE_TOOLS);
    QImage marks(200, 100, QImage::Format_RGB32);
    marks.fill(QColor(90, 90, 90));
    REQUIRE(marks.save(QDir(tmp.path()).filePath("marks.png")));
    QImage sheet(540, 220, QImage::Format_RGB32);
    sheet.fill(QColor(96, 92, 84));
    REQUIRE(sheet.save(QDir(tmp.path()).filePath("sheet.png")));
    QImage view(640, 640, QImage::Format_RGB32);
    view.fill(QColor(200, 200, 200));
    REQUIRE(view.save(QDir(tmp.path()).filePath("view.png")));
    const QString model = QDir(tmp.path()).filePath("Vault_Dweller.glb");
    writeText(kit / "Vault_Dweller.glb", "glTF");

    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "critter-name", "--base", "" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }
    geck::MakeCritterDialog dialog(&runner);
    auto* make = dialog.findChild<QPushButton*>("makeButton");
    auto* preview = dialog.findChild<QPushButton*>("previewButton");
    auto* name = dialog.findChild<QLineEdit*>("nameEdit");
    auto* base = dialog.findChild<QLineEdit*>("baseEdit");
    auto* height = dialog.findChild<QSpinBox*>("heightSpin");
    auto* colour = dialog.findChild<QSpinBox*>("colourSpin");
    auto* sex = dialog.findChild<QComboBox*>("kindCombo");
    REQUIRE((make && preview && name && base && height && colour && sex));
    CHECK_FALSE(make->isEnabled());
    CHECK_FALSE(preview->isEnabled()); // nothing read yet

    // reading the model runs the preview by itself, and the file's name is offered as the critter's
    dialog.loadModel(model);
    CHECK(name->text() == "Vault Dweller");
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(base->text() == "hmvalt");
    const QString work = QDir::toNativeSeparators(QDir(tmp.path()).filePath("work")); // as the tools say it
    CHECK(joined(dialog.previewArguments()) == joined(QStringList{ work, "--height", "64", "--kind", "man", "--strength", "1" }));
    CHECK(joined(dialog.makeArguments()) == joined(QStringList{ work, "hmvalt", "Vault Dweller", "--height", "64", "--kind", "man", "--strength", "1" }));

    // a new height or colour needs a new preview before Make
    height->setValue(65);
    CHECK_FALSE(make->isEnabled());
    CHECK(preview->isEnabled());
    colour->setValue(50);
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(joined(dialog.previewArguments()) == joined(QStringList{ work, "--height", "65", "--kind", "man", "--strength", "0.5" }));

    // its build: wider shoulders and a wider body go to the Test, which Make then builds; 100% sends nothing
    auto* shoulders = dialog.findChild<QSlider*>("shape_shoulders");
    auto* width = dialog.findChild<QSlider*>("shape_width");
    REQUIRE((shoulders && width));
    CHECK(shoulders->value() == 100);
    CHECK(width->value() == 100);
    shoulders->setValue(125);
    CHECK_FALSE(make->isEnabled()); // the body on the rigging is the last preview's
    width->setValue(115);
    CHECK(joined(dialog.previewArguments()) == joined(QStringList{ work, "--height", "65", "--kind", "man", "--strength", "0.5", "--shoulders", "1.25", "--width", "1.15" }));
    CHECK_FALSE(dialog.makeArguments().contains("--shoulders"));
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    shoulders->setValue(100);
    width->setValue(100);
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));

    // a sprite name that is taken is said, and Make waits for another
    base->setText("hmtake");
    emit base->textEdited(base->text()); // as if typed
    REQUIRE(QTest::qWaitFor([&]() {
        const auto labels = dialog.findChildren<QLabel*>();
        for (const QLabel* label : labels) {
            if (label->text().contains("already a critter called hmtake")) {
                return true;
            }
        }
        return false;
    },
        60000));
    CHECK_FALSE(make->isEnabled());

    // a woman: her own moves; the arguments say so
    base->clear();
    emit base->textEdited(QString());
    sex->setCurrentIndex(1);
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(joined(dialog.makeArguments().mid(5, 2)) == joined(QStringList{ "--kind", "woman" }));
    CHECK(height->value() == 65); // set by hand: a new kind leaves it

    // power armour and a super mutant: their own kinds, at Fallout 2's heights for them while it is not set by hand
    {
        geck::MakeCritterDialog fresh(&runner);
        auto* kind = fresh.findChild<QComboBox*>("kindCombo");
        auto* tall = fresh.findChild<QSpinBox*>("heightSpin");
        REQUIRE((kind && tall));
        CHECK(kind->count() == 4);
        CHECK(tall->value() == 64);
        kind->setCurrentIndex(kind->findData("woman"));
        CHECK(tall->value() == 61);
        kind->setCurrentIndex(kind->findData("power"));
        CHECK(tall->value() == 72);
        kind->setCurrentIndex(kind->findData("mutant"));
        CHECK(tall->value() == 81);
        CHECK(fresh.makeArguments().contains("mutant"));
    }
    CHECK(dialog.crittersStarted() == 0); // Make itself opens a window of its own: not pressed here

    // the joints are dots that can be dragged: a left joint in the front view, and its twin follows as its mirror
    auto* dots = dialog.findChild<geck::JointMarksWidget*>("jointMarks");
    auto* reset = dialog.findChild<QPushButton*>("resetJointsButton");
    auto* mirror = dialog.findChild<QCheckBox*>("mirrorCheck");
    REQUIRE((dots && reset && mirror));
    using Pane = geck::JointMarksWidget::Pane;
    CHECK(dots->labelOf("L Forearm") == "left elbow");
    CHECK_FALSE(reset->isEnabled());
    CHECK_FALSE(dialog.previewArguments().contains("--joints")); // nothing moved: the tools' own joints
    const QPointF from = dots->dotAt("L Forearm", Pane::Front);
    const QPointF right = dots->dotAt("R Forearm", Pane::Front);
    CHECK(from.x() > right.x()); // seen from the front, his left is on the right
    const QPoint to = (from + QPointF(20, -30)).toPoint();
    QTest::mousePress(dots, Qt::LeftButton, Qt::NoModifier, from.toPoint());
    QTest::mouseMove(dots, to);
    QTest::mouseRelease(dots, Qt::LeftButton, Qt::NoModifier, to);
    const QVector3D moved = dots->joints().value("L Forearm");
    CHECK(moved.x() < -0.3f); // further out to his left
    CHECK(moved.z() > 1.2f);  // and higher
    CHECK(moved.y() == 0.0f); // the front view does not move it front to back
    const QVector3D twin = dots->joints().value("R Forearm");
    CHECK(std::abs(twin.x() + moved.x()) < 1e-5f);
    CHECK(std::abs(twin.z() - moved.z()) < 1e-5f);
    CHECK_FALSE(make->isEnabled()); // a moved joint needs a new preview
    CHECK(reset->isEnabled());
    CHECK(dialog.previewArguments().contains("--joints"));

    // in the side view a joint moves front to back; with the twins apart, only the one that is dragged
    mirror->setChecked(false);
    const QPointF neck = dots->dotAt("Neck", Pane::Side);
    const QPoint back = (neck + QPointF(-15, 0)).toPoint();
    QTest::mousePress(dots, Qt::LeftButton, Qt::NoModifier, neck.toPoint());
    QTest::mouseMove(dots, back);
    QTest::mouseRelease(dots, Qt::LeftButton, Qt::NoModifier, back);
    CHECK(dots->joints().value("Neck").y() < 0.0f);
    CHECK(dots->joints().value("Neck").x() == 0.0f);

    // Preview sends the joints as they were left
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    QFile seen(QDir(tmp.path()).filePath("joints_seen.json"));
    REQUIRE(seen.open(QIODevice::ReadOnly));
    const QJsonObject sent = QJsonDocument::fromJson(seen.readAll()).object();
    CHECK(sent.size() == 4);
    CHECK(std::abs(sent.value("L Forearm").toArray().at(0).toDouble() - moved.x()) < 1e-5);
    CHECK(sent.value("Neck").toArray().at(1).toDouble() < 0.0);

    // Back to the Guess puts them where they were found, and that too needs a preview
    reset->click();
    CHECK(dots->joints().value("L Forearm") == QVector3D(-0.3f, 0.0f, 1.2f));
    CHECK(dots->joints().value("Neck") == QVector3D(0.0f, 0.0f, 1.6f));
    CHECK_FALSE(make->isEnabled());

    QFile calls(QDir(tmp.path()).filePath("calls.txt"));
    REQUIRE(calls.open(QIODevice::ReadOnly));
    const QString log = QString::fromUtf8(calls.readAll());
    CHECK(log.contains("\"critter-load\""));
    CHECK(log.contains("\"critter-shape\"")); // the body fitted for the Shape view
    // the model as read, the new height and colour, the wider build, the build put back, the moved joints, ...
    CHECK(log.count("\"critter-preview\"") == 6);
    CHECK(log.count("\"--shoulders\"") == 1); // only the preview that asked for a wider build says so
}

TEST_CASE("Make Critter makes a creature on its own kind's skeleton", "[qt][critter]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    writeText(kit / "tools" / "gecko_assets.py", FAKE_TOOLS);
    for (const char* picture : { "marks.png", "sheet.png", "view.png" }) {
        QImage image(640, 640, QImage::Format_RGB32);
        image.fill(QColor(120, 120, 120));
        REQUIRE(image.save(QDir(tmp.path()).filePath(picture)));
    }
    const QString model = QDir(tmp.path()).filePath("Fire_Gecko.glb");
    writeText(kit / "Fire_Gecko.glb", "glTF");
    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "critter-name", "--base", "" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }

    geck::MakeCritterDialog dialog(&runner);
    dialog.setCreatures(QJsonArray{
        QJsonObject{ { "kind", "dog" }, { "label", "a dog or a wolf" }, { "group", "Animals" }, { "height", 41 } },
        QJsonObject{ { "kind", "gecko" }, { "label", "a gecko" }, { "group", "Animals" }, { "height", 37 } },
        QJsonObject{ { "kind", "eyebot" }, { "label", "a floating ball" }, { "group", "Robots" }, { "height", 49 } } });
    auto* kind = dialog.findChild<QComboBox*>("kindCombo");
    auto* height = dialog.findChild<QSpinBox*>("heightSpin");
    auto* colour = dialog.findChild<QSpinBox*>("colourSpin");
    auto* make = dialog.findChild<QPushButton*>("makeButton");
    auto* turn = dialog.findChild<QPushButton*>("turnButton");
    auto* waist = dialog.findChild<QSlider*>("shape_waist");
    auto* dots = dialog.findChild<geck::JointMarksWidget*>("jointMarks");
    REQUIRE((kind && height && colour && make && turn && waist && dots));
    CHECK(kind->count() == 9); // the four people, two headings, three creatures
    CHECK(kind->findText("Animals") == 4);
    CHECK(kind->itemData(4).toString().isEmpty()); // a heading stands for nothing

    // read as a person, then told it is a gecko: read again as one, with a gecko's joints and height
    dialog.loadModel(model);
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(dots->joints().contains("Neck"));
    kind->setCurrentIndex(kind->findData("gecko"));
    CHECK(height->value() == 37);
    CHECK_FALSE(waist->isEnabled());
    CHECK_FALSE(colour->isEnabled());
    auto* weapons = dialog.findChild<QComboBox*>("weaponsCombo");
    REQUIRE(weapons);
    CHECK_FALSE(weapons->isEnabled());
    CHECK_FALSE(make->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(dots->joints().contains("Bip01FrontLeftLeg"));
    CHECK_FALSE(dots->joints().contains("Neck"));
    const QString work = QDir::toNativeSeparators(QDir(tmp.path()).filePath("work"));
    CHECK(joined(dialog.previewArguments()) == joined(QStringList{ work, "--height", "37", "--kind", "gecko" }));
    CHECK(joined(dialog.makeArguments()).find("--height | 37 | --kind | gecko") != std::string::npos);

    // left and right go together by what they are called, whatever the bones' names are
    using Pane = geck::JointMarksWidget::Pane;
    const QPoint from = dots->dotAt("Bip01FrontLeftLeg", Pane::Front).toPoint();
    QTest::mousePress(dots, Qt::LeftButton, Qt::NoModifier, from);
    QTest::mouseMove(dots, from + QPoint(12, -20));
    QTest::mouseRelease(dots, Qt::LeftButton, Qt::NoModifier, from + QPoint(12, -20));
    const QVector3D moved = dots->joints().value("Bip01FrontLeftLeg");
    const QVector3D twin = dots->joints().value("Bip01FrontRightLeg");
    CHECK(moved.x() < -0.3f);
    CHECK(std::abs(twin.x() + moved.x()) < 1e-5f);
    REQUIRE(QTest::qWaitFor([&]() { return turn->isEnabled(); }, 60000)); // the body fitted to it again

    // turned a quarter: read again, its joints found afresh
    turn->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(dots->joints().value("Bip01FrontLeftLeg") == QVector3D(-0.3f, 0.2f, 0.5f));

    // back to a person: read as one
    kind->setCurrentIndex(kind->findData("man"));
    CHECK(height->value() == 64);
    CHECK(waist->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
    CHECK(dots->joints().contains("Neck"));

    // a person's weapons: GoatBoy's unless the others are picked
    CHECK(weapons->isEnabled());
    CHECK_FALSE(dialog.makeArguments().contains("--weapons"));
    weapons->setCurrentIndex(weapons->findData("fallout2"));
    CHECK(joined(dialog.makeArguments()).find("--weapons | fallout2") != std::string::npos);
    QFile calls(QDir(tmp.path()).filePath("calls.txt"));
    REQUIRE(calls.open(QIODevice::ReadOnly));
    const QString log = QString::fromUtf8(calls.readAll());
    CHECK(log.count("\"critter-load\"") == 4);
    CHECK(log.count("\"--kind\", \"gecko\", \"--turn\", \"0\"") == 1);
    CHECK(log.count("\"--kind\", \"gecko\", \"--turn\", \"1\"") == 1);
}

// Hidden: a creature on the mod's real tools, off screen, from a model to its preview, saved as pictures.
//   GECKO_CRITTER_ROOT, GECKO_CRITTER_MODEL, GECKO_SHOTS_DIR as below, GECKO_CRITTER_KIND=<gecko, dog, ...>
TEST_CASE("Make Critter on the mod's own tools, a creature", "[.creature-live]") {
    const QString root = qEnvironmentVariable("GECKO_CRITTER_ROOT");
    const QString model = qEnvironmentVariable("GECKO_CRITTER_MODEL");
    const QString shots = qEnvironmentVariable("GECKO_SHOTS_DIR");
    const QString which = qEnvironmentVariable("GECKO_CRITTER_KIND");
    if (root.isEmpty() || model.isEmpty() || shots.isEmpty() || which.isEmpty()) {
        SKIP("set GECKO_CRITTER_ROOT, GECKO_CRITTER_MODEL, GECKO_CRITTER_KIND and GECKO_SHOTS_DIR");
    }
    geck::ModToolsRunner runner(std::filesystem::path(root.toStdU16String()), "python");
    const geck::ModToolResult info = runner.runAndWait({ "critter-info" }, 120000);
    REQUIRE(info.ok);
    geck::MakeCritterDialog dialog(&runner);
    dialog.setCreatures(info.json.value("creatures").toArray());
    dialog.show();
    auto* kind = dialog.findChild<QComboBox*>("kindCombo");
    auto* name = dialog.findChild<QLineEdit*>("nameEdit");
    auto* make = dialog.findChild<QPushButton*>("makeButton");
    auto* tabs = dialog.findChild<QTabWidget*>("modelTabs");
    REQUIRE((kind && name && make && tabs));
    REQUIRE(kind->findData(which) > 0);
    kind->setCurrentIndex(kind->findData(which));
    name->setText("Test Creature");
    emit name->textEdited(name->text());
    dialog.loadModel(model);
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 600000));
    QTest::qWait(400);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("make-creature.png")));
    tabs->setCurrentIndex(1);
    QTest::qWait(100);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("make-creature-joints.png")));
}

// Hidden: the dialog on the mod's real tools, off screen, from a model to its preview, saved as a picture.
//   GECKO_CRITTER_ROOT=<mod folder> GECKO_CRITTER_MODEL=<a model> GECKO_SHOTS_DIR=<folder> qt_tests "[.critter-live]"
TEST_CASE("Make Critter on the mod's own tools, from a model to its preview", "[.critter-live]") {
    const QString root = qEnvironmentVariable("GECKO_CRITTER_ROOT");
    const QString model = qEnvironmentVariable("GECKO_CRITTER_MODEL");
    const QString shots = qEnvironmentVariable("GECKO_SHOTS_DIR");
    if (root.isEmpty() || model.isEmpty() || shots.isEmpty()) {
        SKIP("set GECKO_CRITTER_ROOT, GECKO_CRITTER_MODEL and GECKO_SHOTS_DIR");
    }
    geck::ModToolsRunner runner(std::filesystem::path(root.toStdU16String()), "python");
    geck::MakeCritterDialog dialog(&runner);
    dialog.show();
    auto* name = dialog.findChild<QLineEdit*>("nameEdit");
    REQUIRE(name != nullptr);
    name->setText("Vault Dweller"); // an AI model's file name is hex: no name is offered from it
    emit name->textEdited(name->text());
    dialog.loadModel(model);
    auto* make = dialog.findChild<QPushButton*>("makeButton");
    REQUIRE(make != nullptr);
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 600000));
    QTest::qWait(400); // a few frames of the walk
    REQUIRE(dialog.grab().save(QDir(shots).filePath("make-critter.png")));

    // the Shape tab on the real tools: the body fitted, Strong pressed, turned a little, and tested
    auto* dots = dialog.findChild<geck::JointMarksWidget*>("jointMarks");
    auto* preview = dialog.findChild<QPushButton*>("previewButton");
    auto* strong = dialog.findChild<QPushButton*>("strongButton");
    auto* body = dialog.findChild<geck::BodyViewWidget*>("bodyView");
    auto* tabs = dialog.findChild<QTabWidget*>("modelTabs");
    REQUIRE((dots && preview && strong && body && tabs));
    CHECK_FALSE(body->isEmpty());
    strong->click();
    body->setTurn(35.0);
    QTest::qWait(100);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("make-critter-shape.png")));
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 600000));
    QTest::qWait(400);
    REQUIRE(dialog.grab().save(QDir(shots).filePath("make-critter-strong.png")));
    tabs->setCurrentIndex(1); // the joints

    // a joint moved, and a second preview while the first one's walk is playing: the real tools clear the last
    // preview away first, which Windows refused them while the dialog kept that walk's file open
    const QPoint from = dots->dotAt("L Forearm", geck::JointMarksWidget::Pane::Front).toPoint();
    QTest::mousePress(dots, Qt::LeftButton, Qt::NoModifier, from);
    QTest::mouseMove(dots, from + QPoint(6, 4));
    QTest::mouseRelease(dots, Qt::LeftButton, Qt::NoModifier, from + QPoint(6, 4));
    CHECK_FALSE(make->isEnabled());
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return preview->isEnabled(); }, 600000));
    const auto* said = dialog.findChild<QLabel*>("infoLabel");
    const std::string saidText = said ? said->text().toStdString() : std::string();
    INFO(saidText);
    CHECK(make->isEnabled()); // the second preview was made
    REQUIRE(dialog.grab().save(QDir(shots).filePath("make-critter-2.png")));
}

TEST_CASE("Make Critter's dots can be dragged with the mouse, through the window, even while a preview is made",
    "[qt][critter][drag]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    // the stand-in tools, with a preview that takes three seconds
    std::string tools = FAKE_TOOLS;
    const std::string marker = "elif cmd == \"critter-preview\":\n";
    const auto at = tools.find(marker);
    REQUIRE(at != std::string::npos);
    tools.insert(at + marker.size(), "    import time\n    time.sleep(3)\n");
    writeText(kit / "tools" / "gecko_assets.py", tools);
    QImage view(640, 640, QImage::Format_RGB32);
    view.fill(QColor(200, 200, 200));
    REQUIRE(view.save(QDir(tmp.path()).filePath("view.png")));
    REQUIRE(view.save(QDir(tmp.path()).filePath("sheet.png")));
    writeText(kit / "Vault_Dweller.glb", "glTF");

    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "critter-name", "--base", "" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }
    geck::MakeCritterDialog dialog(&runner);
    dialog.show();
    REQUIRE(QTest::qWaitForWindowExposed(&dialog));
    auto* tabs = dialog.findChild<QTabWidget*>("modelTabs");
    REQUIRE(tabs != nullptr);
    CHECK(tabs->tabText(tabs->currentIndex()) == "Shape"); // the body and its sliders first
    tabs->setCurrentIndex(1);                              // the dots, as a person opens them
    CHECK(tabs->tabText(1) == "Joints");
    auto* dots = dialog.findChild<geck::JointMarksWidget*>("jointMarks");
    auto* preview = dialog.findChild<QPushButton*>("previewButton");
    auto* make = dialog.findChild<QPushButton*>("makeButton");
    REQUIRE((dots && preview && make));
    using Pane = geck::JointMarksWidget::Pane;

    // the mouse as the window gets it: found by where it is, and not delivered to a widget that is switched off
    const auto drag = [&](const QString& joint, Pane pane, QPoint by) {
        const QPoint from = dots->mapTo(&dialog, dots->dotAt(joint, pane).toPoint());
        QTest::mousePress(dialog.windowHandle(), Qt::LeftButton, Qt::NoModifier, from);
        QTest::mouseMove(dialog.windowHandle(), from + by / 2);
        QTest::mouseMove(dialog.windowHandle(), from + by);
        QTest::mouseRelease(dialog.windowHandle(), Qt::LeftButton, Qt::NoModifier, from + by);
    };

    dialog.loadModel(QDir(tmp.path()).filePath("Vault_Dweller.glb"));
    // the model is read and its dots are there, while the first preview is still being made (the body is fitted
    // for the Shape tab first: a dot moved then goes into the Test that follows)
    REQUIRE(QTest::qWaitFor([&]() { return !dots->joints().isEmpty(); }, 60000));
    CHECK_FALSE(preview->isEnabled()); // still busy with the preview
    const auto* info = dialog.findChild<QLabel*>("infoLabel");
    REQUIRE(info != nullptr);
    REQUIRE(QTest::qWaitFor([&]() { return info->text().startsWith("Making the Test sprites"); }, 60000));
    const QVector3D before = dots->joints().value("L Forearm");
    drag("L Forearm", Pane::Front, QPoint(18, -24));
    const QVector3D during = dots->joints().value("L Forearm");
    CHECK(during != before); // a dot moves the moment it is shown

    // that preview was of the joints as they were: when it comes back, Make still waits for a new one
    REQUIRE(QTest::qWaitFor([&]() { return preview->isEnabled(); }, 60000));
    CHECK_FALSE(make->isEnabled());
    CHECK(dialog.previewArguments().contains("--joints"));

    // a setting changed while a preview is made: that preview is of the setting as it was, and Make waits
    auto* height = dialog.findChild<QSpinBox*>("heightSpin");
    auto* shapeSays = dialog.findChild<QLabel*>("shapeLabel");
    REQUIRE((height && shapeSays));
    REQUIRE(QTest::qWaitFor([&]() { return shapeSays->text().isEmpty(); }, 60000)); // the moved dot's body fitted
    preview->click();
    CHECK_FALSE(preview->isEnabled());
    CHECK(info->text().startsWith("Making the Test sprites")); // running, not waiting for the body
    height->setValue(66);
    REQUIRE(QTest::qWaitFor([&]() { return preview->isEnabled(); }, 60000));
    CHECK_FALSE(make->isEnabled());

    // and once nothing is running
    drag("Neck", Pane::Side, QPoint(-12, 0));
    CHECK(dots->joints().value("Neck").y() < 0.0f);
    preview->click();
    REQUIRE(QTest::qWaitFor([&]() { return make->isEnabled(); }, 60000));
}

TEST_CASE("Make Critter's Shape tab: the body in 3D, reshaped at once by its sliders and turned by dragging",
    "[qt][critter][shape]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    writeText(kit / "tools" / "gecko_assets.py", FAKE_TOOLS);
    QImage view(640, 640, QImage::Format_RGB32);
    view.fill(QColor(200, 200, 200));
    REQUIRE(view.save(QDir(tmp.path()).filePath("view.png")));
    REQUIRE(view.save(QDir(tmp.path()).filePath("sheet.png")));
    writeText(kit / "Vault_Dweller.glb", "glTF");

    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "critter-name", "--base", "" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }
    geck::MakeCritterDialog dialog(&runner);
    auto* body = dialog.findChild<geck::BodyViewWidget*>("bodyView");
    auto* waist = dialog.findChild<QSlider*>("shape_waist");
    auto* waistSays = dialog.findChild<QLabel*>("shapeValue_waist");
    auto* strong = dialog.findChild<QPushButton*>("strongButton");
    auto* asModel = dialog.findChild<QPushButton*>("asModelButton");
    auto* preview = dialog.findChild<QPushButton*>("previewButton");
    REQUIRE((body && waist && waistSays && strong && asModel && preview));
    CHECK(body->isEmpty());
    CHECK(preview->text() == "Test");
    CHECK(dialog.shapeSettings().size() == 8);

    // reading the model fits the body for the Shape view, then makes the Test sprites by itself
    dialog.loadModel(QDir(tmp.path()).filePath("Vault_Dweller.glb"));
    REQUIRE(QTest::qWaitFor([&]() { return !body->isEmpty() && preview->isEnabled(); }, 60000));
    CHECK(body->pointAt(1) == QVector3D(1.0f, 0.0f, 0.0f));

    // a slider reshapes it at once, by the field the tools measured, and goes to the next Test
    waist->setValue(88);
    CHECK(waistSays->text() == "88%");
    CHECK(std::abs(body->pointAt(1).x() - 0.88f) < 1e-5f);
    CHECK(body->pointAt(3) == QVector3D(0.0f, 0.0f, 2.0f)); // on the middle: not moved
    const QStringList args = dialog.previewArguments();
    REQUIRE(args.contains("--waist"));
    CHECK(args.at(args.indexOf("--waist") + 1) == "0.88");

    // it is drawn: not only the background
    const QImage drawn = body->render(QSize(200, 200));
    const QRgb background = drawn.pixel(0, 0);
    bool painted = false;
    for (int y = 0; y < drawn.height() && !painted; ++y) {
        for (int x = 0; x < drawn.width() && !painted; ++x) {
            painted = drawn.pixel(x, y) != background;
        }
    }
    CHECK(painted);

    // dragging it turns it
    const double before = body->turn();
    QTest::mousePress(body, Qt::LeftButton, Qt::NoModifier, QPoint(100, 100));
    QTest::mouseMove(body, QPoint(160, 100));
    QTest::mouseRelease(body, Qt::LeftButton, Qt::NoModifier, QPoint(160, 100));
    CHECK(std::abs(body->turn() - before) > 10.0);

    // Strong: Fallout 2's tribal man's build; As the Model Is: every slider back to 100%
    strong->click();
    for (const auto& s : geck::MakeCritterDialog::shapeSettings()) {
        CHECK(dialog.shapeValue(s.name) == s.strong);
    }
    CHECK(dialog.previewArguments().contains("--arms"));
    asModel->click();
    for (const auto& s : geck::MakeCritterDialog::shapeSettings()) {
        CHECK(dialog.shapeValue(s.name) == 100);
    }
    CHECK_FALSE(dialog.previewArguments().contains("--waist"));
    CHECK(body->pointAt(1) == QVector3D(1.0f, 0.0f, 0.0f));

    // the skin's tone: darker skin in the view, and the colours of the Test and of Make
    auto* skin = dialog.findChild<QSlider*>("shape_tone");
    REQUIRE(skin != nullptr);
    const QImage asIs = body->render(QSize(200, 200));
    skin->setValue(70);
    CHECK(body->render(QSize(200, 200)) != asIs);
    const QStringList test = dialog.previewArguments();
    REQUIRE(test.contains("--tone"));
    CHECK(test.at(test.indexOf("--tone") + 1) == "0.7");
    const QStringList make = dialog.makeArguments();
    REQUIRE(make.contains("--tone"));
    CHECK(make.at(make.indexOf("--tone") + 1) == "0.7");
    CHECK(body->pointAt(1) == QVector3D(1.0f, 0.0f, 0.0f)); // its shape stays
}
