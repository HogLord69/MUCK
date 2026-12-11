#pragma once

#include <QHash>
#include <QImage>
#include <QPoint>
#include <QString>
#include <QStringList>
#include <QVector3D>
#include <QWidget>

#include <cstdint>
#include <vector>

namespace geck {

/**
 * Make Critter's Shape view: the body as the mod's tools fitted it to the skeleton at rest (critter.py shape), drawn
 * in 3D and turned by dragging it. Each of the body's settings (shoulders, width, chest, waist, belly, arms, head)
 * moves its points by a field the tools measured; the view adds them up at once as a slider moves, near enough to
 * judge by, and the dialog's Test builds the real sprites.
 *
 * The file: float32 points (x his right, y forward, z up), RGBA bytes a point, uint32 triangles, a float32 field a
 * setting, each how far a point moves for a whole unit of the setting, then a byte a point, how much of its colour is
 * skin's (255: all of it), which the "tone" setting darkens or lightens as the tools' recolour does.
 */
class BodyViewWidget : public QWidget {
    Q_OBJECT

public:
    explicit BodyViewWidget(QWidget* parent = nullptr);

    /// The body from the tools' file; false (and nothing shown) when the file is not the size the answer says.
    bool load(const QString& path, int points, int triangles, const QStringList& settings);
    void clear();
    [[nodiscard]] bool isEmpty() const { return _base.empty(); }

    /// A setting's value: 1 leaves the body as the model is.
    void setSetting(const QString& name, double value);
    [[nodiscard]] double setting(const QString& name) const { return _values.value(name, 1.0); }

    /// How far it is turned about its upright, in degrees: 0 faces the viewer.
    void setTurn(double degrees);
    [[nodiscard]] double turn() const { return _yaw; }

    /// A point of the body where it is drawn now, in the tools' units (tests).
    [[nodiscard]] QVector3D pointAt(int index) const;
    /// The body drawn as the widget draws it.
    [[nodiscard]] QImage render(const QSize& size) const;

signals:
    void turned(double degrees);

protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void mouseDoubleClickEvent(QMouseEvent* event) override;

private:
    void reshape();

    std::vector<float> _base; ///< the points with every setting at 1
    std::vector<float> _now;  ///< the points as the settings have them
    std::vector<std::uint8_t> _rgba;
    std::vector<std::uint8_t> _skin; ///< how much of each point's colour is skin's, 0 to 255
    std::vector<std::uint32_t> _triangles;
    QHash<QString, std::vector<float>> _fields;
    QHash<QString, double> _values;
    QVector3D _centre;
    float _height = 1.0f;
    double _yaw = 25.0;  ///< turned a little, so the build shows from the front and the side at once
    double _pitch = 8.0; ///< seen a little from above, as the game sees him
    bool _dragging = false;
    QPoint _last;
};

} // namespace geck
