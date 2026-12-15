#include <catch2/catch_test_macros.hpp>

#include "ui/dialogs/HeadGestures.h"

#include <QComboBox>
#include <QImage>
#include <QJsonArray>
#include <QJsonObject>
#include <QTemporaryDir>

using geck::HeadGestures;
using geck::LineGesturesDialog;

TEST_CASE("A head's gestures are put together from their pieces", "[qt][headgestures]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    // a head 100 wide, red in the first gesture and green in the rest, with a blue mouth and a see-through, then white, eye piece
    QImage sheet(200, 250, QImage::Format_ARGB32);
    sheet.fill(Qt::transparent);
    for (int y = 0; y < 200; ++y) {
        for (int x = 0; x < 200; ++x) {
            sheet.setPixelColor(x, y, x < 100 ? Qt::red : Qt::green);
        }
    }
    for (int y = 200; y < 210; ++y) {
        for (int x = 0; x < 20; ++x) {
            sheet.setPixelColor(x, y, Qt::blue);
            sheet.setPixelColor(40 + x, y, Qt::white);
        }
    }
    const QString png = tmp.filePath("sheet.png");
    REQUIRE(sheet.save(png));
    QJsonArray pieces;
    for (int g = 0; g < 28; ++g) {
        pieces.append(QJsonArray{ g == 0 ? 0 : 100, 0, 100, 200, 0, 0 });
    }
    for (int n = 0; n < 28 * 8; ++n) {
        pieces.append(QJsonArray{ 0, 200, 20, 10, 40, 120 }); // the mouth's place on the head
    }
    for (int n = 0; n < 28; ++n) {
        pieces.append(QJsonArray{ 20, 200, 20, 10, 30, 60 }); // half shut: see-through on the sheet
        pieces.append(QJsonArray{ 40, 200, 20, 10, 30, 60 }); // shut
    }
    const QJsonObject mood{ { "png", png }, { "size", QJsonArray{ 100, 200 } }, { "pieces", pieces } };

    const HeadGestures gestures = HeadGestures::read(mood);
    REQUIRE_FALSE(gestures.isEmpty());
    const QImage rest = gestures.frame(0, 0, 0);
    REQUIRE(rest.size() == QSize(388, 200));
    CHECK(rest.pixelColor(144 + 45, 125) == QColor(Qt::red)); // centred in the window
    CHECK(rest.pixelColor(100, 100).alpha() == 0);
    CHECK(gestures.frame(6, 0, 0).pixelColor(144 + 45, 125) == QColor(Qt::green));
    const QImage speaking = gestures.frame(6, 3, 2);
    CHECK(speaking.pixelColor(144 + 45, 125) == QColor(Qt::blue));
    CHECK(speaking.pixelColor(144 + 35, 65) == QColor(Qt::white));
    CHECK(speaking.pixelColor(144 + 70, 65) == QColor(Qt::green));
    CHECK(gestures.frame(6, 0, 1).pixelColor(144 + 35, 65).alpha() == 0); // a piece replaces what is under it
    CHECK(gestures.frame(99, 0, 0).pixelColor(194, 100).alpha() == 0);

    // a head made without, or files of another kind
    CHECK(HeadGestures::read(QJsonObject()).isEmpty());
    CHECK(HeadGestures::read({ { "png", png }, { "size", QJsonArray{ 100, 200 } }, { "pieces", QJsonArray() } }).isEmpty());
}

TEST_CASE("A moment of a line has the last step before it", "[qt][headgestures]") {
    const auto steps = HeadGestures::readSteps(QJsonArray{ QJsonArray{ 0, 0 }, QJsonArray{ 200, 6 }, QJsonArray{ 900, 20 } });
    CHECK(HeadGestures::at(steps, 0) == 0);
    CHECK(HeadGestures::at(steps, 199) == 0);
    CHECK(HeadGestures::at(steps, 200) == 6);
    CHECK(HeadGestures::at(steps, 5000) == 20);
    CHECK(HeadGestures::at({}, 100) == 0);
}

TEST_CASE("A line's gestures are chosen sentence by sentence", "[qt][headgestures]") {
    LineGesturesDialog dialog("vault1", { { "Morning.", "smile" }, { "Take this.", "nod" }, { "It's odd.", "glance_right" } });
    auto* second = dialog.findChild<QComboBox*>("gesture1");
    REQUIRE(second != nullptr);
    CHECK(second->currentText() == "Nod");
    CHECK(dialog.findChild<QComboBox*>("gesture2")->currentText() == "None"); // not one that is offered
    second->setCurrentIndex(second->findData("shake"));
    const auto cues = dialog.cues();
    REQUIRE(cues.size() == 3);
    CHECK(cues.at(0) == QPair<QString, QString>{ "Morning.", "smile" });
    CHECK(cues.at(1) == QPair<QString, QString>{ "Take this.", "shake" });
    CHECK(LineGesturesDialog::nameOf("brows_up") == "Brows up");
}
