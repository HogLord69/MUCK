#pragma once

#include <QColor>
#include <QJsonObject>
#include <QString>
#include <QStringList>
#include <QWidget>

class QComboBox;
class QLabel;
class QPushButton;
class QSlider;
class QTimer;

namespace geck {

/// How a talking head looks: how much of its skin is turned to painted clay, as Fallout's own heads were (0 to 1), and
/// its eyes' colour (an invalid colour: its model's own). talking_head.py --clay, --eyes.
struct HeadLook {
    double clay = 0.0;
    QColor eyes;

    /// Both settings as the tools take them, so a head can be told from how it was last rendered.
    [[nodiscard]] QStringList arguments() const;
    [[nodiscard]] QString text() const { return arguments().join(' '); }
    [[nodiscard]] static HeadLook read(const QJsonValue& json);
};

/**
 * A talking head's look: a slider for the clay, through the levels its makers settled on (none, very subtle, subtle,
 * rough), and its eyes' colour, over pictures of its face and its eyes close to and the head as the game shows it, drawn
 * again a moment after a setting changes (gecko_assets.py head-look).
 *
 * The widget runs nothing itself: previewWanted asks whoever owns it for the pictures, showLook gives them.
 */
class HeadLookWidget : public QWidget {
    Q_OBJECT

public:
    explicit HeadLookWidget(QWidget* parent = nullptr);

    [[nodiscard]] HeadLook look() const { return _look; }
    void setLook(const HeadLook& look);
    /// There is a head: without one the settings are off.
    void setReady(bool ready);
    /// The face or its place is not the pictures' any more (a dot was moved, another model read).
    void setStale();
    /// Ask for the pictures if they are not of the look as it is now.
    void refresh();

    /// head-look's answer, or why there is none.
    void showLook(const QJsonObject& answer);
    void showProblem(const QString& problem);
    [[nodiscard]] bool isWaiting() const { return _waiting; }
    /// The pictures shown are of the look as it is set.
    [[nodiscard]] bool isShown() const { return !_waiting && _shown == _look.text() && _drawn; }

signals:
    void lookChanged(); ///< by the user
    void previewWanted(const QStringList& look);

private:
    void clayMoved(int percent);
    void eyesPicked(int index);
    void changed();
    void showEyes();
    void refreshLabels();

    HeadLook _look;
    QString _shown; ///< the look the pictures are of
    QString _asked;
    bool _ready = false;
    bool _waiting = false;
    bool _setting = false;
    bool _drawn = false;
    QStringList _lost; ///< the eyes no iris was found in
    QTimer* _timer = nullptr;
    QSlider* _claySlider = nullptr;
    QLabel* _clayLabel = nullptr;
    QComboBox* _eyesCombo = nullptr;
    QPushButton* _resetButton = nullptr;
    QLabel* _stateLabel = nullptr;
    QLabel* _facePicture = nullptr;
    QLabel* _eyesPicture = nullptr;
    QLabel* _gamePicture = nullptr;
};

} // namespace geck
