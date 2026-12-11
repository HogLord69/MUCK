#include "BodyViewWidget.h"

#include <QFile>
#include <QMouseEvent>
#include <QPainter>

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <numbers>

namespace geck {

namespace {

    const QColor BACKGROUND(40, 36, 30);
    const QColor HINT(200, 190, 170);
    constexpr double PITCH_MOST = 70.0;
    constexpr double DEGREES_A_PIXEL = 0.6;
    constexpr float FILL = 0.9f; ///< the body's height, of the view's

    template <typename T>
    bool readArray(const QByteArray& bytes, qsizetype& at, std::vector<T>& out, std::size_t count) {
        const auto size = static_cast<qsizetype>(count * sizeof(T));
        if (at + size > bytes.size()) {
            return false;
        }
        out.resize(count);
        std::memcpy(out.data(), bytes.constData() + at, static_cast<std::size_t>(size));
        at += size;
        return true;
    }

} // namespace

BodyViewWidget::BodyViewWidget(QWidget* parent)
    : QWidget(parent) {
    setMouseTracking(false);
    setCursor(Qt::OpenHandCursor);
    setToolTip("Drag to turn the body; double-click to face it to the front again");
}

bool BodyViewWidget::load(const QString& path, int points, int triangles, const QStringList& settings) {
    clear();
    QFile file(path);
    if (points <= 0 || triangles <= 0 || !file.open(QIODevice::ReadOnly)) {
        return false;
    }
    const QByteArray bytes = file.readAll();
    const auto n = static_cast<std::size_t>(points);
    const auto m = static_cast<std::size_t>(triangles);
    qsizetype at = 0;
    std::vector<float> base;
    std::vector<std::uint8_t> rgba;
    std::vector<std::uint32_t> tris;
    if (!readArray(bytes, at, base, n * 3) || !readArray(bytes, at, rgba, n * 4) || !readArray(bytes, at, tris, m * 3)) {
        return false;
    }
    QHash<QString, std::vector<float>> fields;
    for (const QString& name : settings) {
        std::vector<float> field;
        if (!readArray(bytes, at, field, n * 3)) {
            return false;
        }
        fields.insert(name, std::move(field));
    }
    std::vector<std::uint8_t> skin;
    if (!readArray(bytes, at, skin, n) || at != bytes.size()
        || std::any_of(tris.begin(), tris.end(), [n](std::uint32_t i) { return i >= n; })) {
        return false;
    }
    _base = std::move(base);
    _skin = std::move(skin);
    _rgba = std::move(rgba);
    _triangles = std::move(tris);
    _fields = std::move(fields);
    QVector3D lo(std::numeric_limits<float>::max(), std::numeric_limits<float>::max(), std::numeric_limits<float>::max());
    QVector3D hi = -lo;
    for (std::size_t i = 0; i < n; ++i) {
        const QVector3D p(_base[3 * i], _base[3 * i + 1], _base[3 * i + 2]);
        lo = QVector3D(std::min(lo.x(), p.x()), std::min(lo.y(), p.y()), std::min(lo.z(), p.z()));
        hi = QVector3D(std::max(hi.x(), p.x()), std::max(hi.y(), p.y()), std::max(hi.z(), p.z()));
    }
    _centre = (lo + hi) / 2.0f;
    _height = std::max(hi.z() - lo.z(), 1e-6f);
    reshape();
    return true;
}

void BodyViewWidget::clear() {
    _base.clear();
    _now.clear();
    _rgba.clear();
    _skin.clear();
    _triangles.clear();
    _fields.clear();
    update();
}

void BodyViewWidget::setSetting(const QString& name, double value) {
    if (std::abs(_values.value(name, 1.0) - value) < 1e-9) {
        return;
    }
    _values.insert(name, value);
    reshape();
}

void BodyViewWidget::setTurn(double degrees) {
    _yaw = std::fmod(degrees, 360.0);
    update();
    emit turned(_yaw);
}

QVector3D BodyViewWidget::pointAt(int index) const {
    if (index < 0 || static_cast<std::size_t>(index) * 3 + 2 >= _now.size()) {
        return {};
    }
    const auto i = static_cast<std::size_t>(index) * 3;
    return { _now[i], _now[i + 1], _now[i + 2] };
}

void BodyViewWidget::reshape() {
    _now = _base;
    for (auto it = _fields.constBegin(); it != _fields.constEnd(); ++it) {
        const auto by = static_cast<float>(_values.value(it.key(), 1.0) - 1.0);
        if (std::abs(by) < 1e-6f) {
            continue;
        }
        const std::vector<float>& field = it.value();
        for (std::size_t i = 0; i < _now.size(); ++i) {
            _now[i] += by * field[i];
        }
    }
    update();
}

QImage BodyViewWidget::render(const QSize& size) const {
    QImage image(size, QImage::Format_ARGB32);
    image.fill(BACKGROUND);
    if (_now.empty() || size.isEmpty()) {
        return image;
    }
    const int w = size.width();
    const int h = size.height();
    const std::size_t n = _now.size() / 3;
    const double yaw = _yaw * std::numbers::pi / 180.0;
    const double pitch = _pitch * std::numbers::pi / 180.0;
    const auto cy = static_cast<float>(std::cos(yaw));
    const auto sy = static_cast<float>(std::sin(yaw));
    const auto cp = static_cast<float>(std::cos(pitch));
    const auto sp = static_cast<float>(std::sin(pitch));
    const float scale = FILL * static_cast<float>(h) / _height;

    // into the view: x across the screen (his right on the viewer's left when he faces us), up, and toward the viewer
    const auto toView = [&](float x, float y, float z) {
        const float xr = x * cy - y * sy;
        const float yr = x * sy + y * cy;
        return QVector3D(-xr, z * cp - yr * sp, yr * cp + z * sp);
    };
    std::vector<QVector3D> view(n);
    for (std::size_t i = 0; i < n; ++i) {
        view[i] = toView(_now[3 * i] - _centre.x(), _now[3 * i + 1] - _centre.y(), _now[3 * i + 2] - _centre.z());
    }
    // each point's normal: its triangles', added up (lit from both sides, whichever way a model's triangles wind)
    std::vector<QVector3D> normal(n);
    const std::size_t m = _triangles.size() / 3;
    for (std::size_t t = 0; t < m; ++t) {
        const std::uint32_t a = _triangles[3 * t];
        const std::uint32_t b = _triangles[3 * t + 1];
        const std::uint32_t c = _triangles[3 * t + 2];
        const QVector3D face = QVector3D::crossProduct(view[b] - view[a], view[c] - view[a]);
        normal[a] += face;
        normal[b] += face;
        normal[c] += face;
    }
    const QVector3D light = QVector3D(0.45f, 0.55f, 0.7f).normalized();
    const auto tone = static_cast<float>(_values.value("tone", 1.0)); // the skin's lightness, as the recolour sets it
    std::vector<QVector3D> colour(n);
    for (std::size_t i = 0; i < n; ++i) {
        const float lit = 0.4f + 0.6f * std::abs(QVector3D::dotProduct(normal[i].normalized(), light));
        const float skin = 1.0f + (tone - 1.0f) * static_cast<float>(_skin[i]) / 255.0f;
        colour[i] = QVector3D(_rgba[4 * i], _rgba[4 * i + 1], _rgba[4 * i + 2]) * lit * skin;
    }

    std::vector<float> depth(static_cast<std::size_t>(w) * static_cast<std::size_t>(h),
        -std::numeric_limits<float>::max());
    auto* pixels = reinterpret_cast<QRgb*>(image.bits());
    const auto px = [&](const QVector3D& v) { return QPointF(w / 2.0 + v.x() * scale, h / 2.0 - v.y() * scale); };
    for (std::size_t t = 0; t < m; ++t) {
        const std::uint32_t ia = _triangles[3 * t];
        const std::uint32_t ib = _triangles[3 * t + 1];
        const std::uint32_t ic = _triangles[3 * t + 2];
        if (_rgba[4 * ia + 3] < 128 && _rgba[4 * ib + 3] < 128 && _rgba[4 * ic + 3] < 128) {
            continue; // cut out of its texture (hair cards, lace)
        }
        const QPointF a = px(view[ia]);
        const QPointF b = px(view[ib]);
        const QPointF c = px(view[ic]);
        const double area = (b.x() - a.x()) * (c.y() - a.y()) - (b.y() - a.y()) * (c.x() - a.x());
        if (std::abs(area) < 1e-9) {
            continue;
        }
        const int x0 = std::max(0, static_cast<int>(std::floor(std::min({ a.x(), b.x(), c.x() }))));
        const int x1 = std::min(w - 1, static_cast<int>(std::ceil(std::max({ a.x(), b.x(), c.x() }))));
        const int y0 = std::max(0, static_cast<int>(std::floor(std::min({ a.y(), b.y(), c.y() }))));
        const int y1 = std::min(h - 1, static_cast<int>(std::ceil(std::max({ a.y(), b.y(), c.y() }))));
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                const double fx = x + 0.5;
                const double fy = y + 0.5;
                const double wa = ((b.x() - fx) * (c.y() - fy) - (b.y() - fy) * (c.x() - fx)) / area;
                const double wb = ((c.x() - fx) * (a.y() - fy) - (c.y() - fy) * (a.x() - fx)) / area;
                const double wc = 1.0 - wa - wb;
                if (wa < 0.0 || wb < 0.0 || wc < 0.0) {
                    continue;
                }
                const auto d = static_cast<float>(wa * view[ia].z() + wb * view[ib].z() + wc * view[ic].z());
                const std::size_t k = static_cast<std::size_t>(y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(x);
                if (d <= depth[k]) {
                    continue;
                }
                depth[k] = d;
                const QVector3D col = colour[ia] * static_cast<float>(wa) + colour[ib] * static_cast<float>(wb)
                    + colour[ic] * static_cast<float>(wc);
                pixels[k] = qRgb(std::clamp(static_cast<int>(col.x()), 0, 255), std::clamp(static_cast<int>(col.y()), 0, 255),
                    std::clamp(static_cast<int>(col.z()), 0, 255));
            }
        }
    }
    return image;
}

void BodyViewWidget::paintEvent(QPaintEvent* /*event*/) {
    QPainter painter(this);
    if (_now.empty()) {
        painter.fillRect(rect(), BACKGROUND);
        painter.setPen(HINT);
        painter.drawText(rect().adjusted(12, 12, -12, -12), Qt::AlignCenter | Qt::TextWordWrap,
            "The body shows here once the model is read and fitted: drag it to turn it.");
        return;
    }
    painter.drawImage(0, 0, render(size()));
    painter.setPen(HINT);
    painter.drawText(rect().adjusted(8, 6, -8, -6), Qt::AlignLeft | Qt::AlignTop, "Drag to turn it");
}

void BodyViewWidget::mousePressEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        _dragging = true;
        _last = event->position().toPoint();
        setCursor(Qt::ClosedHandCursor);
    }
}

void BodyViewWidget::mouseMoveEvent(QMouseEvent* event) {
    if (!_dragging) {
        return;
    }
    const QPoint now = event->position().toPoint();
    const QPoint by = now - _last;
    _last = now;
    _pitch = std::clamp(_pitch + by.y() * DEGREES_A_PIXEL, -PITCH_MOST, PITCH_MOST);
    setTurn(_yaw + by.x() * DEGREES_A_PIXEL);
}

void BodyViewWidget::mouseReleaseEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        _dragging = false;
        setCursor(Qt::OpenHandCursor);
    }
}

void BodyViewWidget::mouseDoubleClickEvent(QMouseEvent* /*event*/) {
    _pitch = 8.0;
    setTurn(0.0);
}

} // namespace geck
