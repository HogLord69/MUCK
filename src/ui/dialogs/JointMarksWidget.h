#pragma once

#include <QHash>
#include <QImage>
#include <QList>
#include <QPair>
#include <QPointF>
#include <QRectF>
#include <QSet>
#include <QString>
#include <QVector3D>
#include <QWidget>

namespace geck {

/**
 * A model seen from the front and from its right side, with its joints as dots that can be dragged
 * (Tools > Make Critter from 3D Model). A dot dragged in the front view moves side to side and up and down;
 * in the side view, front to back and up and down. With "left and right together", a left joint's twin on the
 * right follows as its mirror image.
 *
 * The pictures and the joints are in the model's own frame (x: its right, y: forward, z: up): a picture's pixel
 * (u, v) is x = cx - (u - size/2)/scale and z = cz - (v - size/2)/scale in the front view, and
 * y = cy + (u - size/2)/scale in the side view. Each view is cut to the model and drawn as large as fits.
 *
 * The mouse wheel over a view zooms it in and out about the point under the pointer (to twelve times), each view
 * on its own; dragging an empty spot of a zoomed view moves about in it (the middle button anywhere), and a
 * double-click on an empty spot shows it whole again.
 *
 * A box dragged round several dots selects them, from an empty spot of a whole view or anywhere with Shift held:
 * dragging one of them then moves them all alike. A pair selected whole moves as it is; the twin of one selected
 * alone still mirrors it.
 */
class JointMarksWidget : public QWidget {
    Q_OBJECT

public:
    enum class Pane { Front,
        Side };

    struct View {
        double size = 0;  ///< the pictures' width and height in pixels
        double scale = 0; ///< pixels per unit of the model
        QVector3D centre; ///< the model's point at the pictures' middle
        QVector3D lo;     ///< the model's smallest x, y, z
        QVector3D hi;     ///< and its largest
    };

    explicit JointMarksWidget(QWidget* parent = nullptr);

    void setModel(const QImage& front, const QImage& side, const View& view);
    void setJoints(const QHash<QString, QVector3D>& joints);
    void putJoint(const QString& joint, const QVector3D& at); ///< one dot put elsewhere: the rest, and those selected, stay
    [[nodiscard]] const QSet<QString>& selected() const { return _selected; }
    void setBones(const QList<QPair<QString, QString>>& bones) { _bones = bones; }
    void setLabels(const QHash<QString, QString>& labels) { _labels = labels; }
    void setMirror(bool on) { _mirror = on; }
    /// The line a left point's twin is mirrored across (x = that): 0, between a critter's hips; a face's middle.
    void setMirrorAxis(double x) { _mirrorAxis = x; }
    void clear();

    /// How far a view is zoomed in (1: whole), and zooming it by a factor about a point of the widget.
    [[nodiscard]] double zoomOf(Pane pane) const { return _layout[pane == Pane::Front ? 0 : 1].zoom; }
    void zoomAt(Pane pane, const QPointF& at, double factor);
    void resetZoom();

    [[nodiscard]] const QHash<QString, QVector3D>& joints() const { return _joints; }
    /// Where a joint's dot is drawn in a view, in the widget's own pixels (tests drag from it).
    [[nodiscard]] QPointF dotAt(const QString& joint, Pane pane) const;
    /// "left elbow" for "L Forearm": what the person is shown.
    [[nodiscard]] QString labelOf(const QString& joint) const { return _labels.value(joint, joint); }

signals:
    void jointsEdited();
    void hovered(const QString& label); ///< the joint under the pointer, or empty

protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void leaveEvent(QEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;
    void wheelEvent(QWheelEvent* event) override;
    void mouseDoubleClickEvent(QMouseEvent* event) override;

private:
    struct PaneLayout {
        QRectF source; ///< the part of the picture shown, in its pixels
        QRectF target; ///< where it is drawn, in the widget's
        QRectF base;   ///< the part shown when the view is whole
        double zoom = 1.0;
    };

    void layoutPanes();
    [[nodiscard]] QPointF toPicture(const QVector3D& p, Pane pane) const;
    [[nodiscard]] QPointF toWidget(const QVector3D& p, Pane pane) const;
    [[nodiscard]] bool nearest(const QPointF& at, QString* joint, Pane* pane) const;
    void moveTo(const QString& joint, Pane pane, const QPointF& at);
    void moveHeld(Pane pane, const QPointF& at);          ///< every dot taken hold of, by as much as the pointer went
    void place(const QString& joint, const QVector3D& p); ///< a joint put there, and its twin as its mirror image
    void selectIn(Pane pane, const QRectF& box);
    [[nodiscard]] QString twinOf(const QString& joint) const; ///< the same joint on the other side, or empty
    [[nodiscard]] int paneAt(const QPointF& at) const; ///< 0 front, 1 side, -1 neither
    void pan(int pane, const QPointF& by);

    QImage _front;
    QImage _side;
    View _view;
    PaneLayout _layout[2];
    QHash<QString, QVector3D> _joints;
    QList<QPair<QString, QString>> _bones;
    QHash<QString, QString> _labels;
    bool _mirror = true;
    QString _dragging;
    Pane _dragPane = Pane::Front;
    QString _hover;
    double _mirrorAxis = 0.0;
    double _middleMoved = 0.0; ///< how far the mirror's line went with a body or a face moved whole
    int _panPane = -1;
    QPointF _panFrom;
    QSet<QString> _selected;
    QHash<QString, QVector3D> _held; ///< where the selected dots were when one of them was taken hold of
    QPointF _heldFrom;
    int _boxPane = -1; ///< the view a box is being dragged in, -1 for none
    QPointF _boxFrom;
    QPointF _boxTo;
};

} // namespace geck
