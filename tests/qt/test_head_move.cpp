#include <catch2/catch_test_macros.hpp>

#include "ui/dialogs/HeadMoveWidget.h"

#include <QCheckBox>
#include <QComboBox>
#include <QFile>
#include <QImage>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QPushButton>
#include <QSignalSpy>
#include <QSlider>
#include <QTemporaryDir>
#include <QTest>

using geck::HeadMove;
using geck::HeadMoveWidget;

TEST_CASE("A talking head's glasses, patch, eyes and mouth are set over pictures of it moving", "[qt][headmove]") {
    HeadMoveWidget widget;
    QSignalSpy wanted(&widget, &HeadMoveWidget::previewWanted);
    QSignalSpy changed(&widget, &HeadMoveWidget::moveChanged);
    auto* glasses = widget.findChild<QCheckBox*>("glassesCheck");
    auto* covered = widget.findChild<QComboBox*>("coveredCombo");
    auto* balls = widget.findChild<QCheckBox*>("ballsCheck");
    auto* open = widget.findChild<QSlider*>("openSlider");
    auto* state = widget.findChild<QLabel*>("moveState");
    auto* last = widget.findChild<QLabel*>("moveName5");
    REQUIRE((glasses && covered && balls && open && state && last));
    QTemporaryDir tmp;
    QImage picture(184, 220, QImage::Format_ARGB32);
    picture.fill(QColor(200, 100, 50));
    const QString png = tmp.filePath("p.png");
    REQUIRE(picture.save(png));
    QJsonArray pictures;
    for (const char* name : { "Blinking", "Glancing", "Angry", "Pleased", "Saying \"ah\"", "Nodding" }) {
        pictures.append(QJsonObject{ { "png", png }, { "name", name } });
    }
    const QJsonObject answer{ { "pictures", pictures }, { "held", 0 }, { "worn", "" }, { "eyes_plain", QJsonArray() } };

    // no head yet: nothing to choose or draw
    CHECK_FALSE(glasses->isEnabled());
    widget.refresh();
    CHECK(wanted.isEmpty());

    // as they come: no glasses, no patch, eyes that turn, the mouth less wide than its first heads opened it
    widget.setReady(true);
    CHECK(widget.move().text() == "--glasses=no --covered=none --eyeballs=yes --open=0.70");
    widget.refresh();
    REQUIRE(wanted.count() == 1);
    wanted.clear();
    widget.showMoves(answer);
    CHECK(widget.isShown());
    CHECK(last->text() == "Nodding");
    CHECK(changed.isEmpty());

    // its glasses: asked for once, and what holds still is shown
    glasses->setChecked(true);
    CHECK(changed.count() == 1);
    CHECK_FALSE(widget.isShown());
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    CHECK(wanted.takeFirst().at(0).toStringList().contains("--glasses=yes"));
    QJsonObject worn = answer;
    worn["held"] = 2383;
    worn["worn"] = png;
    widget.showMoves(worn);
    CHECK(last->text().contains("holds still"));
    CHECK(state->text().isEmpty());

    // none found: the dots are not on its pupils, and it is said
    open->setValue(90);
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    CHECK(wanted.takeFirst().at(0).toStringList().contains("--open=0.90"));
    widget.showMoves(answer);
    CHECK(state->text().contains("No glasses were found"));

    // a patch over its left eye; an eye with no iris slides, and it is said
    glasses->setChecked(false);
    covered->setCurrentIndex(covered->findData("left"));
    balls->setChecked(false);
    balls->setChecked(true);
    CHECK(widget.move().text() == "--glasses=no --covered=left --eyeballs=yes --open=0.90");
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    wanted.clear();
    QJsonObject plain = worn;
    plain["eyes_plain"] = QJsonArray{ "right" };
    widget.showMoves(plain);
    CHECK(state->text().contains("right eye"));

    // a dot moved while it is drawn: those pictures are not of it any more
    open->setValue(60);
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    wanted.clear();
    widget.setStale();
    widget.showMoves(answer);
    CHECK_FALSE(widget.isShown());
    widget.refresh();
    REQUIRE(wanted.count() == 1);
    wanted.clear();
    widget.showProblem("Traceback\nnearly out of memory");
    CHECK(state->text().contains("nearly out of memory"));
    CHECK_FALSE(widget.isWaiting());

    widget.findChild<QPushButton*>("moveResetButton")->click();
    CHECK(widget.move().text() == HeadMove().text());
    CHECK(wanted.count() == 1);

    // as face.json keeps it, and a head made before there was any
    CHECK(HeadMove::read(QJsonObject{ { "glasses", true }, { "covered", "right" }, { "balls", false }, { "open", 0.55 } }).text()
        == "--glasses=yes --covered=right --eyeballs=no --open=0.55");
    CHECK(HeadMove::read(QJsonObject{ { "glasses", true }, { "covered", QJsonValue::Null }, { "balls", true }, { "open", 0.7 } }).text()
        == "--glasses=yes --covered=none --eyeballs=yes --open=0.70");
    CHECK(HeadMove::read(QJsonValue::Null).text() == HeadMove().text());
}

// Hidden: the widget on a real head, as a picture. GECKO_MOVE_JSON=<head-move's answer> GECKO_SHOT=<a .png>
TEST_CASE("A real head's moves", "[.headmove-live]") {
    QFile file(qEnvironmentVariable("GECKO_MOVE_JSON"));
    if (!file.open(QIODevice::ReadOnly)) {
        SKIP("set GECKO_MOVE_JSON and GECKO_SHOT");
    }
    const QJsonObject answer = QJsonDocument::fromJson(file.readAll()).object();
    HeadMoveWidget widget;
    widget.setReady(true);
    widget.setMove(HeadMove::read(answer.value("move")));
    widget.refresh();
    widget.showMoves(answer);
    widget.adjustSize();
    REQUIRE(widget.grab().save(qEnvironmentVariable("GECKO_SHOT")));
}
