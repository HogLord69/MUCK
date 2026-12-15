#include <catch2/catch_test_macros.hpp>

#include "ui/dialogs/HeadTeethWidget.h"

#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QPushButton>
#include <QSignalSpy>
#include <QSlider>
#include <QTest>

using geck::HeadTeeth;
using geck::HeadTeethWidget;

TEST_CASE("A talking head's teeth are set by sliders and its mouth drawn when they stand still", "[qt][headteeth]") {
    HeadTeethWidget widget;
    QSignalSpy wanted(&widget, &HeadTeethWidget::previewWanted);
    QSignalSpy changed(&widget, &HeadTeethWidget::teethChanged);
    auto* back = widget.findChild<QSlider*>("teethBackSlider");
    auto* show = widget.findChild<QSlider*>("teethShowSlider");
    auto* state = widget.findChild<QLabel*>("teethState");
    auto* reset = widget.findChild<QPushButton*>("teethResetButton");
    REQUIRE((back && show && state && reset));

    // no head yet: nothing to set or draw
    CHECK_FALSE(back->isEnabled());
    widget.refresh();
    CHECK(wanted.isEmpty());

    widget.setReady(true);
    CHECK(widget.teeth().text() == "0.0080,1.00");
    widget.refresh();
    REQUIRE(wanted.count() == 1);
    CHECK(wanted.takeFirst().at(0).toString() == "0.0080,1.00");
    widget.refresh(); // one at a time
    CHECK(wanted.isEmpty());
    widget.showMouth({ { "closed", 0 }, { "open", 14 }, { "pictures", QJsonArray() } });
    CHECK(state->text().contains("none of its teeth show"));
    widget.refresh(); // they are of these teeth already
    CHECK(wanted.isEmpty());

    // a slider dragged asks once, when it stops
    for (int v : { 5, 4, 3, 2 }) {
        back->setValue(v);
    }
    CHECK(changed.count() == 4);
    CHECK(wanted.isEmpty());
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    CHECK(wanted.takeFirst().at(0).toString() == "0.0020,1.00");
    widget.showMouth({ { "closed", 7 }, { "open", 20 }, { "pictures", QJsonArray() } });
    CHECK(widget.closedPixels() == 7);
    CHECK(state->text().contains("7 of the game's pixels"));

    // the face moved while its mouth is drawn: those pictures are not of it any more
    show->setValue(50);
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    wanted.clear();
    widget.setStale();
    widget.showMouth({ { "closed", 0 }, { "open", 5 }, { "pictures", QJsonArray() } });
    widget.refresh();
    REQUIRE(wanted.count() == 1);
    CHECK(wanted.takeFirst().at(0).toString() == "0.0020,0.50");
    widget.showProblem("Traceback\nnearly out of memory");
    CHECK(state->text().contains("nearly out of memory"));
    CHECK_FALSE(widget.isWaiting());

    reset->click();
    CHECK(widget.teeth().text() == "0.0080,1.00");
    CHECK(wanted.count() == 1);

    // a head with no teeth made for it has none to set
    widget.setOn(false);
    CHECK_FALSE(back->isEnabled());

    HeadTeeth read;
    CHECK_FALSE(HeadTeeth::read(true, read));
    CHECK(HeadTeeth::read(QJsonObject{ { "back", 0.01 }, { "show", 0.4 } }, read));
    CHECK(read.text() == "0.0100,0.40");
}

// Hidden: the widget on a real mouth, as a picture. GECKO_MOUTH_JSON=<head-mouth's mouth.json> GECKO_SHOT=<a .png>
TEST_CASE("A real head's teeth", "[.headteeth-live]") {
    QFile file(qEnvironmentVariable("GECKO_MOUTH_JSON"));
    if (!file.open(QIODevice::ReadOnly)) {
        SKIP("set GECKO_MOUTH_JSON and GECKO_SHOT");
    }
    HeadTeethWidget widget;
    widget.setReady(true);
    widget.refresh();
    widget.showMouth(QJsonDocument::fromJson(file.readAll()).object());
    widget.adjustSize();
    REQUIRE(widget.grab().save(qEnvironmentVariable("GECKO_SHOT")));
}
