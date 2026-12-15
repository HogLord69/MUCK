#pragma once

#include <QJsonObject>
#include <QList>
#include <QString>
#include <QStringList>
#include <QWidget>

class QCheckBox;
class QComboBox;
class QLabel;
class QPushButton;
class QSlider;
class QTimer;

namespace geck {

/// How a talking head moves: the glasses it wears keep their shape, an eye under a patch is still, its eyes turn as balls
/// behind their lids, and how far its mouth opens. talking_head.py --glasses, --covered, --plain-eyes, --open.
struct HeadMove {
    static constexpr double OPEN = 0.7; ///< talking_head.py's own

    bool glasses = false;
    QString covered; ///< "right", "left", or empty: no patch
    bool balls = true;
    double open = OPEN;

    /// Every setting as the tools take them, so a head can be told from how it was last rendered.
    [[nodiscard]] QStringList arguments() const;
    [[nodiscard]] QString text() const { return arguments().join(' '); }
    [[nodiscard]] static HeadMove read(const QJsonValue& json);
};

/**
 * A talking head's moves: a box for its glasses, which eye a patch covers, its eyes, and how far its mouth opens, over
 * pictures of its face blinking, glancing, angry, pleased, speaking and nodding, drawn again a moment after a setting
 * changes (gecko_assets.py head-move). Where it wears something, one of them shows what was found to hold still.
 *
 * The widget runs nothing itself: previewWanted asks whoever owns it for the pictures, showMoves gives them.
 */
class HeadMoveWidget : public QWidget {
    Q_OBJECT

public:
    explicit HeadMoveWidget(QWidget* parent = nullptr);

    [[nodiscard]] HeadMove move() const { return _move; }
    void setMove(const HeadMove& move);
    /// There is a head: without one the settings are off.
    void setReady(bool ready);
    /// The face is not the pictures' any more (a dot was moved, another model read).
    void setStale();
    /// Ask for the pictures if they are not of the moves as they are now.
    void refresh();

    /// head-move's answer, or why there is none.
    void showMoves(const QJsonObject& answer);
    void showProblem(const QString& problem);
    [[nodiscard]] bool isWaiting() const { return _waiting; }
    /// The pictures shown are of the moves as they are set.
    [[nodiscard]] bool isShown() const { return !_waiting && _shown == _move.text() && _drawn; }

signals:
    void moveChanged(); ///< by the user
    void previewWanted(const QStringList& move);

private:
    void changed();
    void showSettings();
    void refreshLabels();

    HeadMove _move;
    QString _shown; ///< the moves the pictures are of
    QString _asked;
    bool _ready = false;
    bool _waiting = false;
    bool _setting = false;
    bool _drawn = false;
    int _held = 0;       ///< how many of the model's points are held still
    QStringList _plain;  ///< the eyes no ball could be made for
    QTimer* _timer = nullptr;
    QCheckBox* _glassesCheck = nullptr;
    QComboBox* _coveredCombo = nullptr;
    QCheckBox* _ballsCheck = nullptr;
    QSlider* _openSlider = nullptr;
    QLabel* _openLabel = nullptr;
    QPushButton* _resetButton = nullptr;
    QLabel* _stateLabel = nullptr;
    QList<QLabel*> _pictures;
    QList<QLabel*> _names;
};

} // namespace geck
