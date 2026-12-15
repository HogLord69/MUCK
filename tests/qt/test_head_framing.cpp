#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include "ui/assets/ModToolsRunner.h"
#include "ui/dialogs/HeadFramingDialog.h"
#include "ui/dialogs/HeadFramingWidget.h"
#include "ui/dialogs/HeadLookWidget.h"
#include "ui/dialogs/HeadMoveWidget.h"
#include "ui/dialogs/HeadTeethWidget.h"

#include <QCheckBox>
#include <QApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QImage>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QPainter>
#include <QPushButton>
#include <QSignalSpy>
#include <QSlider>
#include <QTabWidget>
#include <QTemporaryDir>
#include <QTest>
#include <QWheelEvent>

#include <filesystem>
#include <fstream>

using geck::HeadFraming;
using geck::HeadFramingWidget;

namespace {

constexpr double PX = 600.0; ///< the still's pixels to the window's height

/// A bust as the head's camera sees it: a head from the crown (row 0.03) to the chin (0.66), and shoulders `half` window
/// heights to each side, cut off flat at `cut`.
QImage bust(double cut, double half = 0.5) {
    QImage im(1200, 1200, QImage::Format_ARGB32);
    im.fill(Qt::transparent);
    QPainter p(&im);
    p.fillRect(QRectF(600 - 0.2 * PX, 0.03 * PX, 0.4 * PX, 0.63 * PX), QColor(200, 150, 120));
    if (cut > 0.0) {
        p.fillRect(QRectF(600 - half * PX, 0.66 * PX, 2 * half * PX, (cut - 0.66) * PX), QColor(80, 60, 40));
    }
    return im;
}

QJsonObject measures() {
    return { { "px", PX }, { "x0", 600.0 }, { "y0", 0.0 }, { "top", 0.03 }, { "chin", 0.66 } };
}

bool isBody(QRgb c) {
    return qAbs(qRed(c) - 80) < 12 && qAbs(qGreen(c) - 60) < 12;
}

} // namespace

TEST_CASE("A talking head is sized in the dialogue window so its cut edge doesn't show", "[qt][headframing]") {
    HeadFramingWidget widget;
    CHECK_FALSE(widget.hasStill());
    CHECK(widget.problem().isEmpty());
    widget.setStill(bust(0.90), measures());

    // at Fallout 2's own heads' size the shoulders end at row 180 of 200, a window height wide: the cut shows
    widget.setFraming(HeadFraming());
    CHECK(widget.cutColumns() == 200);
    CHECK(widget.problem().contains("cut edge"));
    QImage window = widget.window();
    CHECK(window.size() == QSize(388, 200));
    CHECK(isBody(window.pixel(194, 175)));
    CHECK_FALSE(isBody(window.pixel(194, 185)));

    // Fit: the least size that puts the edge past the window's foot, the crown where it was
    QSignalSpy changed(&widget, &HeadFramingWidget::framingChanged);
    widget.fit();
    CHECK(changed.count() == 1);
    CHECK(widget.isFitted());
    CHECK(widget.cutColumns() == 0);
    CHECK(widget.problem().isEmpty());
    CHECK(widget.framing().top == Catch::Approx(0.03));
    CHECK(widget.framing().x == Catch::Approx(0.0));
    CHECK(widget.framing().size() > 1.10);
    CHECK(widget.framing().size() < 1.15);
    window = widget.window();
    CHECK(isBody(window.pixel(194, 199)));

    // a bust long enough as it is keeps Fallout 2's own size
    widget.setStill(bust(1.10), measures());
    widget.fit();
    CHECK(widget.framing().size() == Catch::Approx(1.0));

    // one that ends right under its chin: as large and as low as it can be with its mouth in the window, and said so
    widget.setStill(bust(0.72), measures());
    widget.fit();
    CHECK(widget.framing().chin <= 0.955);
    CHECK(widget.framing().chin > 0.87);
    CHECK((widget.cutColumns() == 0 || widget.problem().contains("too soon")));

    // a head with no shoulders at all has no edge below its chin to hide
    widget.setStill(bust(0.0), measures());
    widget.fit();
    CHECK(widget.framing().size() == Catch::Approx(1.0));
}

TEST_CASE("A talking head is moved and sized by hand, and follows the dots until it is", "[qt][headframing]") {
    HeadFramingWidget widget;
    widget.setStill(bust(1.10), measures());
    widget.fit();
    auto* canvas = widget.findChild<QWidget*>("framingCanvas");
    auto* size = widget.findChild<QSlider*>("headSizeSlider");
    auto* up = widget.findChild<QSlider*>("headUpSlider");
    auto* across = widget.findChild<QSlider*>("headAcrossSlider");
    REQUIRE((canvas && size && up && across));
    CHECK(size->value() == 100);

    // the dots moved while it is Fit's: the chin dot half as far down again is a larger head, whose shoulders end sooner
    // below it, so Fit makes it as large as it can and moves it down a little
    widget.setDots(0.03, 0.975, 0.0);
    CHECK(widget.isFitted());
    CHECK(widget.framing().chin <= 0.955);
    CHECK(widget.framing().size() > 1.3);
    CHECK(widget.cutColumns() == 0);
    widget.setStill(bust(1.10), measures());
    widget.fit();

    // dragged ten of the game's pixels right and four down (the canvas is drawn 1.25 times as large)
    QTest::mousePress(canvas, Qt::LeftButton, Qt::NoModifier, QPoint(250, 150));
    QMouseEvent move(QEvent::MouseMove, QPointF(262.5, 155), canvas->mapToGlobal(QPointF(262.5, 155)), Qt::NoButton, Qt::LeftButton, Qt::NoModifier);
    QApplication::sendEvent(canvas, &move);
    QTest::mouseRelease(canvas, Qt::LeftButton, Qt::NoModifier, QPoint(262, 155));
    CHECK_FALSE(widget.isFitted());
    CHECK(widget.framing().x == Catch::Approx(0.05));
    CHECK(widget.framing().top == Catch::Approx(0.05));
    CHECK(widget.framing().size() == Catch::Approx(1.0));
    CHECK(across->value() == 10);
    CHECK(up->value() == -4);
    QTest::keyClick(canvas, Qt::Key_Left);
    CHECK(across->value() == 9);

    // the wheel sizes it about its crown
    QWheelEvent wheel(QPointF(250, 150), canvas->mapToGlobal(QPointF(250, 150)), QPoint(), QPoint(0, 120), Qt::NoButton, Qt::NoModifier,
        Qt::NoScrollPhase, false);
    QApplication::sendEvent(canvas, &wheel);
    CHECK(widget.framing().size() == Catch::Approx(1.03));
    CHECK(widget.framing().top == Catch::Approx(0.05));

    // the sliders do the same
    size->setValue(150);
    CHECK(widget.framing().size() == Catch::Approx(1.5));
    up->setValue(20);
    CHECK(widget.framing().top == Catch::Approx(0.03 - 0.1));
    CHECK(widget.framing().size() == Catch::Approx(1.5));
    across->setValue(-30);
    CHECK(widget.framing().x == Catch::Approx(-0.15));

    // set by hand, it stays where it was put when the dots move
    const HeadFraming mine = widget.framing();
    widget.setDots(0.05, 0.70, 0.01);
    CHECK(widget.framing().text() == mine.text());
    widget.findChild<QPushButton*>("gameSizeButton")->click();
    CHECK(widget.framing().text() == "0.0300,0.6600,0.0000");

    // its chin below the window is said
    widget.setFraming({ 0.3, 1.0, 0.0 });
    CHECK(widget.problem().contains("mouth"));
}

TEST_CASE("A head the mod has is rendered again at another size", "[qt][headframing]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const std::filesystem::path kit(tmp.path().toStdU16String());
    std::filesystem::create_directories(kit / "tools");
    std::ofstream(kit / "tools" / "gecko_assets.py", std::ios::binary) << R"PY(import json, os, sys
kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(kit, "calls.txt"), "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
still = {"png": os.path.join(kit, "still.png"), "px": 600.0, "x0": 600.0, "y0": 0.0, "top": 0.03, "chin": 0.66}
name = sys.argv[sys.argv.index("--name") + 1] if "--name" in sys.argv else ""
if name == "elder":
    out = {"ok": False, "error": "elder can't be rendered at another size here: the model it was made from is not here."}
elif sys.argv[1] == "head-open":
    out = {"ok": True, "name": name, "work": "W", "still": still, "framing": None,
           "teeth": True if name == "older" else {"back": 0.008, "show": 1.0},
           "look": {"clay": 0.33, "eyes": [0.2, 0.3294, 0.149]} if name == "clays" else None,
           "move": None if name == "still" else {"glasses": name == "clays", "covered": None, "balls": True, "open": 0.7}}
elif sys.argv[1] == "head-move":
    out = {"ok": True, "held": 100, "worn": "", "eyes_plain": [], "pictures": []}
elif sys.argv[1] == "head-look":
    out = {"ok": True, "eyes_lost": [], "face": "", "eyes": "", "game": ""}
elif sys.argv[1] == "head-mouth":
    out = {"ok": True, "closed": 0, "open": 12, "pictures": []}
else:
    out = {"ok": True, "name": name, "still": still, "framing": None, "kept": "before"}
print(json.dumps(out))
)PY";
    REQUIRE(bust(0.90).save(QDir(tmp.path()).filePath("still.png")));
    geck::ModToolsRunner runner(kit, "python");
    if (!runner.runAndWait({ "head-open", "--name", "vault" }, 60000).ok) {
        SKIP("no python on this machine's PATH");
    }
    const QImage screen(640, 480, QImage::Format_RGB32), backdrop(388, 200, QImage::Format_RGB32);

    geck::HeadFramingDialog dialog(&runner, "vault", screen, backdrop);
    auto* render = dialog.findChild<QPushButton*>("renderHeadButton");
    auto* info = dialog.findChild<QLabel*>("framingInfo");
    REQUIRE((render && info));
    CHECK_FALSE(render->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return dialog.framing()->hasStill(); }, 60000));
    CHECK(dialog.framing()->framing().text() == "0.0300,0.6600,0.0000"); // made before a size could be chosen
    CHECK_FALSE(render->isEnabled());                                    // as it is already
    dialog.framing()->fit();
    CHECK(render->isEnabled());
    const QString as = dialog.framing()->framing().text();
    QSignalSpy done(&dialog, &geck::HeadFramingDialog::headRendered);
    render->click();
    CHECK_FALSE(render->isEnabled());
    REQUIRE(QTest::qWaitFor([&]() { return done.count() == 1; }, 60000));
    CHECK(dialog.rendered());
    CHECK_FALSE(render->isEnabled()); // its files are at this size now
    CHECK(info->text().contains("Apply New Art"));
    QFile calls(QDir(tmp.path()).filePath("calls.txt"));
    REQUIRE(calls.open(QIODevice::ReadOnly));
    CHECK(QString::fromUtf8(calls.readAll()).contains("\"head-resize\", \"--name\", \"vault\", \"--framing=" + as + "\", \"--teeth=0.0080,1.00\", \"--clay=0.00\", \"--eyes=own\", \"--glasses=no\", \"--covered=none\", \"--eyeballs=yes\", \"--open=0.70\", \"--gestures=no\""));

    // its teeth are set there too, and shown when their tab is opened; moved, the head can be rendered again
    auto* tabs = dialog.findChild<QTabWidget*>("adjustTabs");
    REQUIRE(tabs != nullptr);
    tabs->setCurrentIndex(2);
    REQUIRE(QTest::qWaitFor([&]() { return dialog.teeth()->closedPixels() == 0; }, 60000));
    dialog.findChild<QSlider*>("teethBackSlider")->setValue(11);
    CHECK(render->isEnabled());

    // so are its clay and its eyes: one rendered with them opens with them, and back at none it can be rendered again
    geck::HeadFramingDialog clays(&runner, "clays", screen, backdrop);
    REQUIRE(QTest::qWaitFor([&]() { return clays.framing()->hasStill(); }, 60000));
    auto* again = clays.findChild<QPushButton*>("renderHeadButton");
    CHECK(clays.look()->look().text() == "--clay=0.33 --eyes=51,84,38");
    CHECK_FALSE(again->isEnabled());
    clays.findChild<QTabWidget*>("adjustTabs")->setCurrentIndex(3);
    REQUIRE(QTest::qWaitFor([&]() { return clays.look()->isShown(); }, 60000));
    clays.findChild<QPushButton*>("lookResetButton")->click();
    CHECK(clays.look()->look().text() == "--clay=0.00 --eyes=own");
    CHECK(again->isEnabled());

    // and its glasses, which it was rendered with; taken off, it can be rendered again too
    CHECK(clays.moves()->move().glasses);
    clays.findChild<QTabWidget*>("adjustTabs")->setCurrentIndex(1);
    REQUIRE(QTest::qWaitFor([&]() { return clays.moves()->isShown(); }, 60000));
    clays.findChild<QCheckBox*>("glassesCheck")->setChecked(false);
    CHECK(again->isEnabled());

    // one made before its moves could be set turns with its shoulders: it can be rendered again as it is
    geck::HeadFramingDialog stiff(&runner, "still", screen, backdrop);
    REQUIRE(QTest::qWaitFor([&]() { return stiff.framing()->hasStill(); }, 60000));
    CHECK(stiff.findChild<QPushButton*>("renderHeadButton")->isEnabled());

    // a head made before its teeth could be set shows them through its lips: it can be rendered again as it is
    geck::HeadFramingDialog older(&runner, "older", screen, backdrop);
    REQUIRE(QTest::qWaitFor([&]() { return older.framing()->hasStill(); }, 60000));
    CHECK(older.findChild<QPushButton*>("renderHeadButton")->isEnabled());

    // one of the game's own says why it can't be, and closing before the answer comes is safe
    geck::HeadFramingDialog other(&runner, "elder", screen, backdrop);
    auto* why = other.findChild<QLabel*>("framingInfo");
    REQUIRE(QTest::qWaitFor([&]() { return why->text().contains("can't be rendered"); }, 60000));
    CHECK_FALSE(other.findChild<QPushButton*>("renderHeadButton")->isEnabled());
    { geck::HeadFramingDialog closed(&runner, "vault", screen, backdrop); }
    QTest::qWait(1500);
}

// Hidden: Fit on real heads. GECKO_STILLS_DIR holds NAME.png and NAME.json (talking_head.py still's), and backdrop.png;
//   NAME_game.png and NAME_fit.png are written beside them.    qt_tests "[.headframing-live]"
TEST_CASE("Fit on the stills of real heads", "[.headframing-live]") {
    const QDir dir(qEnvironmentVariable("GECKO_STILLS_DIR"));
    if (qEnvironmentVariable("GECKO_STILLS_DIR").isEmpty()) {
        SKIP("set GECKO_STILLS_DIR");
    }
    const QImage backdrop(dir.filePath("backdrop.png"));
    for (const QString& file : dir.entryList({ "*.json" })) {
        QFile json(dir.filePath(file));
        REQUIRE(json.open(QIODevice::ReadOnly));
        const QString name = QFileInfo(file).completeBaseName();
        HeadFramingWidget widget;
        widget.setBackdrop(backdrop);
        widget.setStill(QImage(dir.filePath(name + ".png")), QJsonDocument::fromJson(json.readAll()).object());
        widget.setFraming(HeadFraming());
        const int cut = widget.cutColumns();
        REQUIRE(widget.window().save(dir.filePath(name + "_game.png")));
        widget.fit();
        REQUIRE(widget.window().save(dir.filePath(name + "_fit.png")));
        WARN(name.toStdString() << ": " << cut << " columns of cut edge at Fallout 2's size; Fit " << widget.framing().text().toStdString()
                                << ", size " << widget.framing().size() << ", " << widget.cutColumns() << " left " << widget.problem().toStdString());
        if (!qEnvironmentVariable("GECKO_STILLS_GRAB").isEmpty() && qEnvironmentVariable("GECKO_STILLS_GRAB") == name) {
            widget.setScreen(QImage(dir.filePath("screen.png")));
            widget.setBackdrops({ { 2, "rstymetl" } }, 2);
            REQUIRE(widget.grab().save(dir.filePath("widget_fit.png")));
            widget.setFraming(HeadFraming());
            REQUIRE(widget.grab().save(dir.filePath("widget_game.png")));
        }
    }
}
