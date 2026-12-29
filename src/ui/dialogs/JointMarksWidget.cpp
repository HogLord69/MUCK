#include "JointMarksWidget.h"

#include <QMouseEvent>
#include <QPainter>
#include <QToolTip>
#include <QWheelEvent>

#include <algorithm>
#include <cmath>
#include <utility>

namespace geck {

namespace {

    constexpr double DOT_RADIUS = 5.5;
    constexpr double GRAB_RADIUS = 14.0;
    constexpr double GAP = 10.0;
    constexpr double MARGIN = 0.06; ///< of the model's height, kept round it in each view
    constexpr double ZOOM_MOST = 12.0;
    constexpr double ZOOM_STEP = 1.25; ///< a notch of the wheel

    const QColor BACKGROUND(40, 36, 30);
    const QColor LEFT_SIDE(230, 70, 60);
    const QColor RIGHT_SIDE(70, 140, 240);
    const QColor MIDDLE(240, 200, 50);

    /// The side a joint is on, by its name ("L Forearm") or by what it is called ("left front knee": a creature's
    /// bones are named in ways of their own).
    QColor colourOf(const QString& joint, const QString& label) {
        if (joint.startsWith("L ") || label.startsWith("left ")) {
            return LEFT_SIDE;
        }
        return joint.startsWith("R ") || label.startsWith("right ") ? RIGHT_SIDE : MIDDLE;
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
    _selected.clear();
    _held.clear();
    _boxPane = -1;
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
    _selected.clear();
    _held.clear();
    _middleMoved = 0.0;
    update();
}

void JointMarksWidget::putJoint(const QString& joint, const QVector3D& at) {
    _joints[joint] = at;
    update();
}

QString JointMarksWidget::twinOf(const QString& joint) const {
    if (joint.startsWith("L ")) {
        return "R " + joint.mid(2);
    }
    if (joint.startsWith("R ")) {
        return "L " + joint.mid(2);
    }
    const QString label = _labels.value(joint);
    if (label.startsWith("left ")) {
        return _labels.key("right " + label.mid(5));
    }
    if (label.startsWith("right ")) {
        return _labels.key("left " + label.mid(6));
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
    for (PaneLayout& l : _layout) { // whole again: a new model or a new size
        l.base = l.source;
        l.zoom = 1.0;
    }
}

int JointMarksWidget::paneAt(const QPointF& at) const {
    for (int i = 0; i < 2; ++i) {
        if (_layout[i].target.contains(at)) {
            return i;
        }
    }
    return -1;
}

void JointMarksWidget::zoomAt(Pane pane, const QPointF& at, double factor) {
    PaneLayout& l = _layout[pane == Pane::Front ? 0 : 1];
    if (l.target.width() <= 0 || l.base.width() <= 0) {
        return;
    }
    const double zoom = std::clamp(l.zoom * factor, 1.0, ZOOM_MOST);
    if (std::abs(zoom - l.zoom) < 1e-9) {
        return;
    }
    if (zoom <= 1.0 + 1e-9) {
        l.source = l.base;
        l.zoom = 1.0;
        update();
        return;
    }
    // the picture's point under the pointer stays under it
    const QPointF held(std::clamp(at.x(), l.target.left(), l.target.right()),
        std::clamp(at.y(), l.target.top(), l.target.bottom()));
    const double fx = (held.x() - l.target.left()) / l.target.width();
    const double fy = (held.y() - l.target.top()) / l.target.height();
    const QPointF point(l.source.left() + fx * l.source.width(), l.source.top() + fy * l.source.height());
    const double w = l.base.width() / zoom;
    const double h = l.base.height() / zoom;
    l.source = QRectF(point.x() - fx * w, point.y() - fy * h, w, h);
    l.zoom = zoom;
    pan(pane == Pane::Front ? 0 : 1, {}); // kept on the picture
    update();
}

void JointMarksWidget::pan(int pane, const QPointF& by) {
    PaneLayout& l = _layout[pane];
    if (l.target.width() <= 0) {
        return;
    }
    const double k = l.source.width() / l.target.width();
    QRectF s = l.source.translated(-by.x() * k, -by.y() * k);
    const double size = _view.size;
    s.moveLeft(std::clamp(s.left(), 0.0, std::max(0.0, size - s.width())));
    s.moveTop(std::clamp(s.top(), 0.0, std::max(0.0, size - s.height())));
    l.source = s;
    update();
}

void JointMarksWidget::resetZoom() {
    for (PaneLayout& l : _layout) {
        l.source = l.base;
        l.zoom = 1.0;
    }
    update();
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
    place(joint, p);
    update();
}

void JointMarksWidget::place(const QString& joint, const QVector3D& p) {
    _joints[joint] = p;
    const QString twin = twinOf(joint);
    if (_mirror && _joints.contains(twin) && !_held.contains(twin)) {
        // mirrored across the middle line: x = 0 between a critter's hips, a face's own middle for a head
        _joints[twin] = QVector3D(static_cast<float>(2.0 * (_mirrorAxis + _middleMoved) - p.x()), p.y(), p.z());
    }
}

void JointMarksWidget::moveHeld(Pane pane, const QPointF& at) {
    const PaneLayout& l = _layout[pane == Pane::Front ? 0 : 1];
    if (l.target.width() <= 0) {
        return;
    }
    QPointF by = (at - _heldFrom) * (l.source.width() / l.target.width());
    // none of them out of the view, where it could not be taken hold of again
    for (const QVector3D& p : std::as_const(_held)) {
        const QPointF was = toPicture(p, pane);
        by.setX(std::clamp(by.x(), std::min(0.0, l.base.left() - was.x()), std::max(0.0, l.base.right() - was.x())));
        by.setY(std::clamp(by.y(), std::min(0.0, l.base.top() - was.y()), std::max(0.0, l.base.bottom() - was.y())));
    }
    const auto across = static_cast<float>(by.x() / _view.scale);
    const auto down = static_cast<float>(by.y() / _view.scale);
    const QVector3D step = pane == Pane::Front ? QVector3D(-across, 0, -down) : QVector3D(0, across, -down);
    for (auto it = _held.constBegin(); it != _held.constEnd(); ++it) {
        place(it.key(), it.value() + step);
    }
    update();
}

void JointMarksWidget::selectIn(Pane pane, const QRectF& box) {
    _selected.clear();
    for (auto it = _joints.constBegin(); it != _joints.constEnd(); ++it) {
        if (box.contains(toWidget(it.value(), pane))) {
            _selected.insert(it.key());
        }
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
            const bool lit = it.key() == _dragging || it.key() == _hover || _selected.contains(it.key());
            painter.setPen(QPen(lit ? QColor(255, 255, 255) : QColor(0, 0, 0), lit ? 2.0 : 1.0));
            painter.setBrush(colourOf(it.key(), _labels.value(it.key())));
            const double r = lit ? DOT_RADIUS + 1.5 : DOT_RADIUS;
            painter.drawEllipse(toWidget(it.value(), pane), r, r);
        }
        const PaneLayout& l = _layout[pane == Pane::Front ? 0 : 1];
        if (l.zoom > 1.0 + 1e-9) {
            painter.setPen(QColor(255, 255, 255));
            painter.drawText(l.target.adjusted(6, 4, -6, -4), Qt::AlignLeft | Qt::AlignTop,
                QString("x%1").arg(l.zoom, 0, 'f', 1));
        }
        if (_boxPane == (pane == Pane::Front ? 0 : 1)) {
            painter.setPen(QPen(QColor(255, 255, 255), 1.0, Qt::DashLine));
            painter.setBrush(QColor(255, 255, 255, 40));
            painter.drawRect(QRectF(_boxFrom, _boxTo).normalized());
        }
    }
}

void JointMarksWidget::mousePressEvent(QMouseEvent* event) {
    const int under = paneAt(event->position());
    if (event->button() == Qt::MiddleButton && under >= 0) { // moving about a zoomed view
        _panPane = under;
        _panFrom = event->position();
        setCursor(Qt::SizeAllCursor);
        return;
    }
    if (event->button() != Qt::LeftButton) {
        return;
    }
    const bool boxed = event->modifiers().testFlag(Qt::ShiftModifier); // where the dots leave no empty spot, or zoomed in
    QString joint;
    Pane pane = Pane::Front;
    if (!boxed && nearest(event->position(), &joint, &pane)) {
        _dragging = joint;
        _dragPane = pane;
        if (_selected.contains(joint)) {
            for (const QString& one : std::as_const(_selected)) {
                _held.insert(one, _joints.value(one));
            }
            _heldFrom = event->position();
        } else {
            _selected.clear();
        }
        setCursor(Qt::ClosedHandCursor);
        emit hovered(labelOf(joint));
        update();
    } else if (!boxed && under >= 0 && _layout[under].zoom > 1.0 + 1e-9) {
        _panPane = under;
        _panFrom = event->position();
        setCursor(Qt::SizeAllCursor);
    } else if (under >= 0) {
        _boxPane = under;
        _boxFrom = _boxTo = event->position();
        setCursor(Qt::CrossCursor);
    }
}

void JointMarksWidget::mouseMoveEvent(QMouseEvent* event) {
    if (_panPane >= 0) {
        pan(_panPane, event->position() - _panFrom);
        _panFrom = event->position();
        return;
    }
    if (_boxPane >= 0) {
        const QRectF& view = _layout[_boxPane].target;
        _boxTo = { std::clamp(event->position().x(), view.left(), view.right()),
            std::clamp(event->position().y(), view.top(), view.bottom()) };
        update();
        return;
    }
    if (!_held.isEmpty()) {
        moveHeld(_dragPane, event->position());
        return;
    }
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
    if (_panPane >= 0) {
        _panPane = -1;
        setCursor(Qt::ArrowCursor);
        return;
    }
    if (event->button() == Qt::LeftButton && _boxPane >= 0) {
        const Pane pane = _boxPane == 0 ? Pane::Front : Pane::Side;
        _boxPane = -1;
        setCursor(Qt::ArrowCursor);
        selectIn(pane, QRectF(_boxFrom, _boxTo).normalized());
        return;
    }
    if (event->button() != Qt::LeftButton || _dragging.isEmpty()) {
        return;
    }
    bool moved = true;
    if (_held.isEmpty()) {
        moveTo(_dragging, _dragPane, event->position());
    } else {
        moveHeld(_dragPane, event->position());
        const QVector3D by = _joints.value(_dragging) - _held.value(_dragging);
        moved = !by.isNull();
        // every pair moved whole takes the middle they mirror across with it
        const bool whole = std::ranges::all_of(_joints.keys(), [this](const QString& one) {
            return !_joints.contains(twinOf(one)) || _held.contains(one);
        });
        if (whole) {
            _middleMoved += by.x();
        }
        _held.clear();
    }
    _dragging.clear();
    setCursor(Qt::OpenHandCursor);
    update();
    if (moved) {
        emit jointsEdited();
    }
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

void JointMarksWidget::wheelEvent(QWheelEvent* event) {
    const int under = paneAt(event->position());
    if (under < 0 || event->angleDelta().y() == 0) {
        event->ignore();
        return;
    }
    zoomAt(under == 0 ? Pane::Front : Pane::Side, event->position(), std::pow(ZOOM_STEP, event->angleDelta().y() / 120.0));
    event->accept();
}

void JointMarksWidget::mouseDoubleClickEvent(QMouseEvent* event) {
    QString joint;
    Pane pane = Pane::Front;
    const int under = paneAt(event->position());
    if (under >= 0 && !nearest(event->position(), &joint, &pane)) { // an empty spot: the view whole again
        _layout[under].source = _layout[under].base;
        _layout[under].zoom = 1.0;
        update();
    }
}

} // namespace geck
