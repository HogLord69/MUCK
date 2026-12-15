#include <catch2/catch_test_macros.hpp>

#include "ui/dialogs/HeadLookWidget.h"

#include <QComboBox>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QPushButton>
#include <QSignalSpy>
#include <QSlider>
#include <QTest>

using geck::HeadLook;
using geck::HeadLookWidget;

TEST_CASE("A talking head's clay and its eyes' colour are chosen over pictures of it", "[qt][headlook]") {
    HeadLookWidget widget;
    QSignalSpy wanted(&widget, &HeadLookWidget::previewWanted);
    QSignalSpy changed(&widget, &HeadLookWidget::lookChanged);
    auto* clay = widget.findChild<QSlider*>("claySlider");
    auto* name = widget.findChild<QLabel*>("clayLabel");
    auto* eyes = widget.findChild<QComboBox*>("eyesCombo");
    auto* state = widget.findChild<QLabel*>("lookState");
    auto* reset = widget.findChild<QPushButton*>("lookResetButton");
    REQUIRE((clay && name && eyes && state && reset));
    const QJsonObject answer{ { "face", "" }, { "eyes", "" }, { "game", "" }, { "eyes_lost", QJsonArray() } };

    // no head yet: nothing to choose or draw
    CHECK_FALSE(clay->isEnabled());
    CHECK_FALSE(eyes->isEnabled());
    widget.refresh();
    CHECK(wanted.isEmpty());

    // a head as its model is
    widget.setReady(true);
    CHECK(widget.look().text() == "--clay=0.00 --eyes=own");
    CHECK(name->text() == "None");
    CHECK(eyes->currentIndex() == 0);
    widget.refresh();
    REQUIRE(wanted.count() == 1);
    CHECK(wanted.takeFirst().at(0).toStringList() == QStringList{ "--clay=0.00", "--eyes=own" });
    widget.refresh(); // one at a time
    CHECK(wanted.isEmpty());
    widget.showLook(answer);
    CHECK(widget.isShown());
    widget.refresh(); // they are of this look already
    CHECK(wanted.isEmpty());

    // the slider names the level, and asks once, when it stops
    for (int v : { 20, 33, 66 }) {
        clay->setValue(v);
    }
    CHECK(name->text() == "Subtle (66)");
    CHECK(changed.count() == 3);
    CHECK_FALSE(widget.isShown());
    CHECK(wanted.isEmpty());
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    CHECK(wanted.takeFirst().at(0).toStringList() == QStringList{ "--clay=0.66", "--eyes=own" });
    widget.showLook(answer);
    clay->setValue(100);
    CHECK(name->text() == "Rough (100)");
    clay->setValue(33);
    CHECK(name->text() == "Very subtle (33)");

    // green eyes; on a face whose dots are not on its pupils it is said that the colour could not be laid on
    eyes->setCurrentIndex(1);
    emit eyes->activated(1);
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    CHECK(wanted.takeFirst().at(0).toStringList() == QStringList{ "--clay=0.33", "--eyes=51,84,38" });
    QJsonObject lost = answer;
    lost["eyes_lost"] = QJsonArray{ "left" };
    widget.showLook(lost);
    CHECK(state->text().contains("left eye"));

    // the face moved while it is drawn: that picture is not of it any more
    clay->setValue(50);
    REQUIRE(QTest::qWaitFor([&]() { return wanted.count() == 1; }, 5000));
    wanted.clear();
    widget.setStale();
    widget.showLook(answer);
    CHECK_FALSE(widget.isShown());
    widget.refresh();
    REQUIRE(wanted.count() == 1);
    wanted.clear();
    widget.showProblem("Traceback\nnearly out of memory");
    CHECK(state->text().contains("nearly out of memory"));
    CHECK_FALSE(widget.isWaiting());

    // a colour of the user's own stands in the list by itself, and goes when another is chosen
    const int listed = eyes->count();
    widget.setLook({ 0.5, QColor(200, 20, 20) });
    CHECK(eyes->count() == listed + 1);
    CHECK(eyes->currentText().contains("#c81414"));
    widget.setLook({ 0.5, QColor(64, 107, 158) });
    CHECK(eyes->count() == listed);
    CHECK(eyes->currentText() == "Blue");

    reset->click();
    CHECK(widget.look().text() == "--clay=0.00 --eyes=own");
    CHECK(wanted.count() == 1);

    // as face.json keeps it, and a head made before there was any
    CHECK(HeadLook::read(QJsonObject{ { "clay", 0.66 }, { "eyes", QJsonArray{ 0.2, 0.3294, 0.149 } } }).text() == "--clay=0.66 --eyes=51,84,38");
    CHECK(HeadLook::read(QJsonObject{ { "clay", 0.66 }, { "eyes", QJsonValue::Null } }).text() == "--clay=0.66 --eyes=own");
    CHECK(HeadLook::read(QJsonValue::Null).text() == "--clay=0.00 --eyes=own");
}

// Hidden: the widget on a real head, as a picture. GECKO_LOOK_JSON=<head-look's answer> GECKO_SHOT=<a .png>
TEST_CASE("A real head's look", "[.headlook-live]") {
    QFile file(qEnvironmentVariable("GECKO_LOOK_JSON"));
    if (!file.open(QIODevice::ReadOnly)) {
        SKIP("set GECKO_LOOK_JSON and GECKO_SHOT");
    }
    const QJsonObject answer = QJsonDocument::fromJson(file.readAll()).object();
    HeadLookWidget widget;
    widget.setReady(true);
    widget.setLook(HeadLook::read(answer.value("look")));
    widget.refresh();
    widget.showLook(answer);
    widget.adjustSize();
    REQUIRE(widget.grab().save(qEnvironmentVariable("GECKO_SHOT")));
}
