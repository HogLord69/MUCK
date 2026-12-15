#pragma once

#include <QJsonObject>
#include <QList>
#include <QString>
#include <QWidget>

class QLabel;
class QPushButton;
class QSlider;
class QTimer;

namespace geck {

/// How a talking head's teeth stand: how far behind its lips (in shares of a head 0.55 tall, chin to crown; less is
/// forward), and how much of them an open mouth shows (1: as teeth do, 0: none). talking_head.py --teeth.
struct HeadTeeth {
    double back = 0.008;
    double show = 1.0;

    [[nodiscard]] QString text() const;
    [[nodiscard]] static bool read(const QJsonValue& json, HeadTeeth& out);
};

/**
 * A talking head's teeth set behind its lips: two sliders, forward and back and how much shows, over pictures of its
 * mouth close to, closed, smiling and open, drawn again a moment after a slider stops. While its lips are closed no
 * tooth should show: the tools count what does (gecko_assets.py head-mouth), and it is said in red.
 *
 * The widget runs nothing itself: previewWanted asks whoever owns it for the pictures, showMouth gives them.
 */
class HeadTeethWidget : public QWidget {
    Q_OBJECT

public:
    explicit HeadTeethWidget(QWidget* parent = nullptr);

    [[nodiscard]] HeadTeeth teeth() const { return _teeth; }
    void setTeeth(const HeadTeeth& teeth);
    /// Whether the head has teeth made for it at all.
    void setOn(bool on);
    /// There is a head: without one the sliders are off.
    void setReady(bool ready);
    /// The face is not the pictures' any more (a dot was moved, another model read).
    void setStale();
    /// Ask for the pictures if they are not of the teeth as they are now.
    void refresh();

    /// head-mouth's answer, or why there is none.
    void showMouth(const QJsonObject& answer);
    void showProblem(const QString& problem);
    /// Teeth seen with the lips closed, in the game's pixels, in the last pictures (-1: none yet).
    [[nodiscard]] int closedPixels() const { return _closed; }
    [[nodiscard]] bool isWaiting() const { return _waiting; }

signals:
    void teethChanged(); ///< by the user
    void previewWanted(const QString& teeth);

private:
    void changed();
    void refreshLabels();

    HeadTeeth _teeth;
    QString _shown; ///< the teeth the pictures are of
    QString _asked;
    bool _on = true;
    bool _ready = false;
    bool _waiting = false;
    bool _setting = false;
    int _closed = -1;
    int _open = -1;
    QTimer* _timer = nullptr;
    QSlider* _backSlider = nullptr;
    QSlider* _showSlider = nullptr;
    QLabel* _backLabel = nullptr;
    QLabel* _showLabel = nullptr;
    QPushButton* _resetButton = nullptr;
    QLabel* _stateLabel = nullptr;
    QList<QLabel*> _pictures;
    QList<QLabel*> _names;
};

} // namespace geck
