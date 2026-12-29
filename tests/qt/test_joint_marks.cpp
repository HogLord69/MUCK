#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <QSignalSpy>
#include <QTest>

#include "ui/dialogs/JointMarksWidget.h"

namespace {

using geck::JointMarksWidget;
using Pane = JointMarksWidget::Pane;

/// A face of five dots in views two units wide, its middle at x = 0.
void fill(JointMarksWidget& marks) {
    marks.setFixedSize(610, 300);
    JointMarksWidget::View view;
    view.size = 200;
    view.scale = 100;
    view.lo = { -0.9F, -0.9F, -0.9F };
    view.hi = { 0.9F, 0.9F, 0.9F };
    QImage picture(200, 200, QImage::Format_RGB32);
    picture.fill(Qt::gray);
    marks.show();
    marks.setModel(picture, picture, view);
    marks.setJoints({ { "L Pupil", { -0.3F, 0.5F, 0.3F } }, { "R Pupil", { 0.3F, 0.5F, 0.3F } },
        { "L Brow", { -0.3F, 0.5F, 0.6F } }, { "R Brow", { 0.3F, 0.5F, 0.6F } }, { "Chin", { 0.0F, 0.4F, -0.7F } } });
}

void drag(JointMarksWidget& marks, const QPointF& from, const QPointF& to, Qt::KeyboardModifiers keys = Qt::NoModifier) {
    QTest::mousePress(&marks, Qt::LeftButton, keys, from.toPoint());
    QTest::mouseMove(&marks, ((from + to) / 2).toPoint());
    QTest::mouseMove(&marks, to.toPoint());
    QTest::mouseRelease(&marks, Qt::LeftButton, keys, to.toPoint());
}

/// A box from up and left of one dot to down and right of another, clear of both.
void boxRound(JointMarksWidget& marks, const QString& first, const QString& last, Qt::KeyboardModifiers keys = Qt::NoModifier) {
    drag(marks, marks.dotAt(first, Pane::Front) - QPointF(16, 16), marks.dotAt(last, Pane::Front) + QPointF(16, 16), keys);
}

} // namespace

TEST_CASE("A box round several dots moves them together", "[qt][jointmarks]") {
    JointMarksWidget marks;
    fill(marks);
    QSignalSpy edited(&marks, &JointMarksWidget::jointsEdited);
    const auto was = marks.joints();

    // his right is on the picture's left
    boxRound(marks, "R Brow", "L Pupil");
    CHECK(marks.selected() == QSet<QString>{ "L Pupil", "R Pupil", "L Brow", "R Brow" });
    CHECK(marks.joints() == was);
    CHECK(edited.count() == 0);

    // both of each pair are in it: they go the same way, not each other's mirror image
    const QPointF pupil = marks.dotAt("L Pupil", Pane::Front);
    drag(marks, pupil, pupil + QPointF(20, 30));
    CHECK(edited.count() == 1);
    const QVector3D by = marks.joints().value("L Pupil") - was.value("L Pupil");
    CHECK(by.x() < -0.05F);
    CHECK(by.y() == 0.0F);
    CHECK(by.z() < -0.05F);
    for (const QString joint : { "R Pupil", "L Brow", "R Brow" }) {
        CHECK((marks.joints().value(joint) - was.value(joint) - by).length() < 1e-5F);
    }
    CHECK(marks.joints().value("Chin") == was.value("Chin"));

    // the face's middle went with it: a dot moved alone now mirrors about where the face is
    const QPointF brow = marks.dotAt("L Brow", Pane::Front);
    drag(marks, brow - QPointF(0, 60), brow - QPointF(0, 61)); // an empty spot: nothing is selected any more
    CHECK(marks.selected().isEmpty());
    drag(marks, brow, brow + QPointF(0, 10));
    CHECK(marks.joints().value("L Brow").x() + marks.joints().value("R Brow").x() == Catch::Approx(2.0F * by.x()).margin(0.02));
}

TEST_CASE("One dot put elsewhere leaves the face's middle and the selected dots as they are", "[qt][jointmarks]") {
    JointMarksWidget marks;
    fill(marks);
    boxRound(marks, "R Brow", "L Pupil");
    const QPointF pupil = marks.dotAt("L Pupil", Pane::Front);
    drag(marks, pupil, pupil + QPointF(24, 0));
    const auto across = [&marks]() { return marks.joints().value("L Brow").x() + marks.joints().value("R Brow").x(); };
    const float middle = across();
    REQUIRE(middle < -0.1F);

    marks.putJoint("Chin", { 0.0F, 0.4F, -0.6F });
    CHECK(marks.joints().value("Chin") == QVector3D(0.0F, 0.4F, -0.6F));
    CHECK(marks.selected().size() == 4);

    const QPointF brow = marks.dotAt("L Brow", Pane::Front);
    drag(marks, brow - QPointF(0, 60), brow - QPointF(0, 61)); // let go
    drag(marks, brow, brow + QPointF(0, 10));
    CHECK(across() == Catch::Approx(middle).margin(0.02));
}

TEST_CASE("A dot selected without its twin still takes the twin along as its mirror image", "[qt][jointmarks]") {
    JointMarksWidget marks;
    fill(marks);
    boxRound(marks, "L Brow", "L Pupil");
    REQUIRE(marks.selected() == QSet<QString>{ "L Pupil", "L Brow" });
    const QPointF pupil = marks.dotAt("L Pupil", Pane::Front);

    SECTION("left and right together") {
        drag(marks, pupil, pupil + QPointF(20, 10));
        for (const QString joint : { "Pupil", "Brow" }) {
            const QVector3D left = marks.joints().value("L " + joint);
            CHECK(left.x() < -0.35F);
            CHECK(marks.joints().value("R " + joint) == QVector3D(-left.x(), left.y(), left.z()));
        }
    }
    SECTION("one side alone") {
        marks.setMirror(false);
        const QVector3D right = marks.joints().value("R Pupil");
        drag(marks, pupil, pupil + QPointF(20, 10));
        CHECK(marks.joints().value("L Pupil").x() < -0.35F);
        CHECK(marks.joints().value("R Pupil") == right);
    }
    SECTION("a dot that is not one of them moves alone, and they are let go") {
        const auto was = marks.joints();
        const QPointF chin = marks.dotAt("Chin", Pane::Front);
        drag(marks, chin, chin - QPointF(0, 20));
        CHECK(marks.selected().isEmpty());
        CHECK(marks.joints().value("Chin") != was.value("Chin"));
        CHECK(marks.joints().value("L Pupil") == was.value("L Pupil"));
    }
}

TEST_CASE("Selected dots stop at the view's edge, in the order they were", "[qt][jointmarks]") {
    JointMarksWidget marks;
    fill(marks);
    boxRound(marks, "R Brow", "L Pupil");
    const auto was = marks.joints();
    const QPointF pupil = marks.dotAt("L Pupil", Pane::Front);
    drag(marks, pupil, QPointF(pupil.x(), 1)); // the brows are higher: they reach the top first
    const float up = marks.joints().value("L Brow").z() - was.value("L Brow").z();
    CHECK(up > 0.2F);
    CHECK(marks.joints().value("L Brow").z() <= 1.0F);
    CHECK(marks.joints().value("L Pupil").z() - was.value("L Pupil").z() == Catch::Approx(up).margin(1e-5));
}

TEST_CASE("Zoomed in, an empty spot still moves the view and Shift drags a box", "[qt][jointmarks]") {
    JointMarksWidget marks;
    fill(marks);
    QSignalSpy edited(&marks, &JointMarksWidget::jointsEdited);
    marks.zoomAt(Pane::Front, marks.dotAt("L Pupil", Pane::Front), 2.0);
    const QPointF pupil = marks.dotAt("L Pupil", Pane::Front);

    drag(marks, pupil + QPointF(-30, 30), pupil + QPointF(-20, 30));
    CHECK(marks.selected().isEmpty());
    CHECK(marks.dotAt("L Pupil", Pane::Front).x() == Catch::Approx(pupil.x() + 10).margin(1.0));

    // the box may start on a dot
    const QPointF now = marks.dotAt("L Pupil", Pane::Front);
    drag(marks, now - QPointF(4, 4), now + QPointF(12, 12), Qt::ShiftModifier);
    CHECK(marks.selected() == QSet<QString>{ "L Pupil" });
    CHECK(edited.count() == 0);

    // a click on one of them moves nothing
    drag(marks, now, now);
    CHECK(edited.count() == 0);
    CHECK(marks.selected() == QSet<QString>{ "L Pupil" });
}
