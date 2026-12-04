#include "JointMarksWidget.h"

#include <QMouseEvent>
#include <QPainter>
#include <QToolTip>

#include <algorithm>
#include <cmath>

namespace geck {

namespace {

    constexpr double DOT_RADIUS = 5.5;
    constexpr double GRAB_RADIUS = 14.0;
    constexpr double GAP = 10.0;
    constexpr double MARGIN = 0.06; ///< of the model's height, kept round it in each view

    const QColor BACKGROUND(40, 36, 30);
    const QColor LEFT_SIDE(230, 70, 60);
    const QColor RIGHT_SIDE(70, 140, 240);
    const QColor MIDDLE(240, 200, 50);

    QColor colourOf(const QString& joint) {
        if (joint.startsWith("L ")) {
            return LEFT_SIDE;
        }
        return joint.startsWith("R ") ? RIGHT_SIDE : MIDDLE;
    }

} // namespace

JointMarksWidget::JointMarksWidget(QWidget* parent)
    : QWidget(parent) {
    setMouseTracking(true);
    setMinimumSize(360, 300);
}

void JointMarksWidget::clear() {
    _front = QImage();
    _side = QImage();
    _joints.clear();
    _dragging.clear();
    _hover.clear();
    update();
}

void JointMarksWidget::setModel(const QImage& front, const QImage& side, const View& view) {
    _front = front;
    _side = side;
    _view = view;
    layoutPanes();
    update();
}

void JointMarksWidget::setJoints(const QHash<QString, QVector3D>& joints) {
    _joints = joints;
    update();
}

QString JointMarksWidget::twinOf(const QString& joint) {
    if (joint.startsWith("L ")) {
        return "R " + joint.mid(2);
    }
    if (joint.startsWith("R ")) {
        return "L " + joint.mid(2);
    }
    return {};
}

QPointF JointMarksWidget::toPicture(const QVector3D& p, Pane pane) const {
    const double half = _view.size / 2.0;
    const double v = half - (p.z() - _view.centre.z()) * _view.scale;
    if (pane == Pane::Front) {
        return { half - (p.x() - _view.centre.x()) * _view.scale, v };
    }
    return { half + (p.y() - _view.centre.y()) * _view.scale, v };
}

void JointMarksWidget::layoutPanes() {
    if (_front.isNull() || _view.scale <= 0) {
        return;
    }
    // each view cut to the model, with a margin, and the two drawn side by side as large as fits
    const double margin = MARGIN * (_view.hi.z() - _view.lo.z());
    const QVector3D lo = _view.lo - QVector3D(margin, margin, margin);
    const QVector3D hi = _view.hi + QVector3D(margin, margin, margin);
    const QPointF frontA = toPicture({ hi.x(), 0, hi.z() }, Pane::Front); // his left is on the picture's right
    const QPointF frontB = toPicture({ lo.x(), 0, lo.z() }, Pane::Front);
    const QPointF sideA = toPicture({ 0, lo.y(), hi.z() }, Pane::Side);
    const QPointF sideB = toPicture({ 0, hi.y(), lo.z() }, Pane::Side);
    const QRectF bounds(0, 0, _view.size, _view.size);
    _layout[0].source = QRectF(frontA, frontB).normalized().intersected(bounds);
    _layout[1].source = QRectF(sideA, sideB).normalized().intersected(bounds);
    const double wide = _layout[0].source.width() + _layout[1].source.width();
    const double tall = std::max(_layout[0].source.height(), _layout[1].source.height());
    if (wide <= 0 || tall <= 0) {
        return;
    }
    const double zoom = std::min((width() - GAP) / wide, static_cast<double>(height()) / tall);
    const double left = (width() - (wide * zoom + GAP)) / 2.0;
    const double top = (height() - tall * zoom) / 2.0;
    _layout[0].target = QRectF(left, top, _layout[0].source.width() * zoom, _layout[0].source.height() * zoom);
    _layout[1].target = QRectF(_layout[0].target.right() + GAP, top, _layout[1].source.width() * zoom,
        _layout[1].source.height() * zoom);
}

QPointF JointMarksWidget::toWidget(const QVector3D& p, Pane pane) const {
    const PaneLayout& l = _layout[pane == Pane::Front ? 0 : 1];
    if (l.source.width() <= 0) {
        return {};
    }
    const QPointF at = toPicture(p, pane);
    const double zoom = l.target.width() / l.source.width();
    return { l.target.left() + (at.x() - l.source.left()) * zoom, l.target.top() + (at.y() - l.source.top()) * zoom };
}

QPointF JointMarksWidget::dotAt(const QString& joint, Pane pane) const {
    return toWidget(_joints.value(joint), pane);
}

bool JointMarksWidget::nearest(const QPointF& at, QString* joint, Pane* pane) const {
    double best = GRAB_RADIUS;
    bool found = false;
    for (auto it = _joints.constBegin(); it != _joints.constEnd(); ++it) {
        for (const Pane p : { Pane::Front, Pane::Side }) {
            const QPointF dot = toWidget(it.value(), p);
            const double d = std::hypot(dot.x() - at.x(), dot.y() - at.y());
            if (d < best) {
                best = d;
                *joint = it.key();
                *pane = p;
                found = true;
            }
        }
    }
    return found;
}

void JointMarksWidget::moveTo(const QString& joint, Pane pane, const QPointF& at) {
    const PaneLayout& l = _layout[pane == Pane::Front ? 0 : 1];
    if (l.target.width() <= 0 || !_joints.contains(joint)) {
        return;
    }
    const QPointF held(std::clamp(at.x(), l.target.left(), l.target.right()),
        std::clamp(at.y(), l.target.top(), l.target.bottom()));
    const double zoom = l.target.width() / l.source.width();
    const double u = l.source.left() + (held.x() - l.target.left()) / zoom;
    const double v = l.source.top() + (held.y() - l.target.top()) / zoom;
    const double half = _view.size / 2.0;
    QVector3D p = _joints.value(joint);
    p.setZ(static_cast<float>(_view.centre.z() - (v - half) / _view.scale));
    if (pane == Pane::Front) {
        p.setX(static_cast<float>(_view.centre.x() - (u - half) / _view.scale));
    } else {
        p.setY(static_cast<float>(_view.centre.y() + (u - half) / _view.scale));
    }
    _joints[joint] = p;
    const QString twin = twinOf(joint);
    if (_mirror && _joints.contains(twin)) {
        _joints[twin] = QVector3D(-p.x(), p.y(), p.z()); // x = 0 runs between the hips
    }
    update();
}

void JointMarksWidget::paintEvent(QPaintEvent*) {
    QPainter painter(this);
    painter.fillRect(rect(), BACKGROUND);
    if (_front.isNull()) {
        painter.setPen(QColor(220, 220, 220));
        painter.drawText(rect(), Qt::AlignCenter | Qt::TextWordWrap, "Choose a model to see it here.");
        return;
    }
    painter.setRenderHint(QPainter::SmoothPixmapTransform);
    painter.setRenderHint(QPainter::Antialiasing);
    painter.drawImage(_layout[0].target, _front, _layout[0].source);
    painter.drawImage(_layout[1].target, _side, _layout[1].source);
    for (const Pane pane : { Pane::Front, Pane::Side }) {
        painter.setClipRect(_layout[pane == Pane::Front ? 0 : 1].target);
        painter.setPen(QPen(QColor(255, 255, 255, 220), 1.6));
        for (const auto& bone : _bones) {
            if (_joints.contains(bone.first) && _joints.contains(bone.second)) {
                painter.drawLine(toWidget(_joints.value(bone.first), pane), toWidget(_joints.value(bone.second), pane));
            }
        }
        for (auto it = _joints.constBegin(); it != _joints.constEnd(); ++it) {
            const bool lit = it.key() == _dragging || it.key() == _hover;
            painter.setPen(QPen(lit ? QColor(255, 255, 255) : QColor(0, 0, 0), lit ? 2.0 : 1.0));
            painter.setBrush(colourOf(it.key()));
            const double r = lit ? DOT_RADIUS + 1.5 : DOT_RADIUS;
            painter.drawEllipse(toWidget(it.value(), pane), r, r);
        }
    }
}

void JointMarksWidget::mousePressEvent(QMouseEvent* event) {
    if (event->button() != Qt::LeftButton) {
        return;
    }
    QString joint;
    Pane pane = Pane::Front;
    if (nearest(event->position(), &joint, &pane)) {
        _dragging = joint;
        _dragPane = pane;
        setCursor(Qt::ClosedHandCursor);
        emit hovered(labelOf(joint));
        update();
    }
}

void JointMarksWidget::mouseMoveEvent(QMouseEvent* event) {
    if (!_dragging.isEmpty()) {
        moveTo(_dragging, _dragPane, event->position());
        return;
    }
    QString joint;
    Pane pane = Pane::Front;
    const QString now = nearest(event->position(), &joint, &pane) ? joint : QString();
    if (now != _hover) {
        _hover = now;
        setCursor(now.isEmpty() ? Qt::ArrowCursor : Qt::OpenHandCursor);
        QToolTip::showText(event->globalPosition().toPoint(), now.isEmpty() ? QString() : labelOf(now), this);
        emit hovered(now.isEmpty() ? QString() : labelOf(now));
        update();
    }
}

void JointMarksWidget::mouseReleaseEvent(QMouseEvent* event) {
    if (event->button() != Qt::LeftButton || _dragging.isEmpty()) {
        return;
    }
    moveTo(_dragging, _dragPane, event->position());
    _dragging.clear();
    setCursor(Qt::OpenHandCursor);
    update();
    emit jointsEdited();
}

void JointMarksWidget::leaveEvent(QEvent*) {
    if (!_hover.isEmpty()) {
        _hover.clear();
        emit hovered(QString());
        update();
    }
}

void JointMarksWidget::resizeEvent(QResizeEvent*) {
    layoutPanes();
}

} // namespace geck
