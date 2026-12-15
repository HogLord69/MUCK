#pragma once

#include <QImage>
#include <QJsonObject>
#include <QList>
#include <QPair>
#include <QString>
#include <QVector>
#include <QWidget>

class QComboBox;
class QLabel;
class QPushButton;
class QSlider;

namespace geck {

/// A talking head's size and place in the dialogue window: where its crown and its chin fall, in shares of the window's
/// 200 rows from the top, and how far right of the window's middle the middle of its eyes is, in shares of 200 too.
/// The engine draws a head as its file has it, so this is set when the head is rendered (talking_head.py --framing).
struct HeadFraming {
    double top = 0.03;
    double chin = 0.66;
    double x = 0.0;

    /// Fallout 2's own heads: the crown just under the window's top, the chin two thirds down. Size 1 is theirs.
    static constexpr double GAME_TOP = 0.03;
    static constexpr double GAME_SPAN = 0.63;
    [[nodiscard]] double size() const { return (chin - top) / GAME_SPAN; }
    /// "top,chin,x", as the tools take it.
    [[nodiscard]] QString text() const;
    [[nodiscard]] static bool read(const QJsonObject& json, HeadFraming& out);
};

/**
 * A talking head set to size in the game's own dialogue window: the 388 x 200 window of alltlk.frm over a backdrop, the
 * model in it as the render will show it. Drag the head to move it, turn the wheel or use the sliders to size it; where
 * the model was cut off (its lowest edge below the chin) and that edge shows in the window, it is marked red. Fit gives
 * the smallest size, from Fallout 2's own heads' up, at which none of it shows.
 *
 * The head is drawn from one still of the whole model through the render's own camera (head_blender.py still): a
 * framing only zooms and shifts that camera, so the still scaled and moved is what the render gives.
 */
class HeadFramingWidget : public QWidget {
    Q_OBJECT

public:
    explicit HeadFramingWidget(QWidget* parent = nullptr);

    /// The game's 640 x 480 dialogue screen (without it, the window alone), and the backdrops to choose from.
    void setScreen(const QImage& screen);
    void setBackdrops(const QList<QPair<int, QString>>& names, int current);
    void setBackdrop(const QImage& backdrop);

    /// The still and its measures (still.json); the head's dots are then where the still has them.
    void setStill(const QImage& still, const QJsonObject& info);
    void clear();
    [[nodiscard]] bool hasStill() const { return !_still.isNull(); }
    /// Where the crown, the chin and the eyes' middle are now, as the still's window has them: dots moved since it was
    /// drawn (a share of 200 rows; the middle 0).
    void setDots(double crown, double chin, double middle);
    [[nodiscard]] double stillTop() const { return _stillTop; }
    [[nodiscard]] double stillChin() const { return _stillChin; }

    [[nodiscard]] HeadFraming framing() const { return _framing; }
    void setFraming(const HeadFraming& framing);
    /// The smallest size from Fallout 2's own at which no cut edge shows, the crown at the window's top.
    void fit();
    void useGameSize();
    /// The framing is Fit's, not the user's: it follows the dots and a new model.
    [[nodiscard]] bool isFitted() const { return _fitted; }

    /// How many of the window's 388 columns show the model's cut edge.
    [[nodiscard]] int cutColumns() const;
    /// What is wrong with the framing as it is, or empty.
    [[nodiscard]] QString problem() const;
    /// The 388 x 200 window as the game would show the head over its backdrop (no marks).
    [[nodiscard]] QImage window() const;

signals:
    void framingChanged(); ///< by the user, or by Fit
    void backdropChosen(int index);

private:
    class Canvas;
    friend class Canvas;

    void changed(bool fitted);
    void refresh();
    void sizeTo(double size);
    void moveBy(double columns, double rows);
    [[nodiscard]] HeadFraming fitted() const;
    /// The window row the model's cut edge is at in each column where it shows, or comes within `near` rows of it; else -1.
    [[nodiscard]] QVector<double> cutRows(const HeadFraming& framing, double near = 0.0) const;
    [[nodiscard]] QRectF headRect(const HeadFraming& framing) const; ///< the whole still, in window pixels

    QImage _screen;
    QImage _backdrop;
    QImage _still;
    double _px = 1.0; ///< still pixels to the window's height
    double _x0 = 0.0; ///< the still pixel at the window's middle column and top row
    double _y0 = 0.0;
    double _stillTop = HeadFraming::GAME_TOP;
    double _stillChin = HeadFraming::GAME_TOP + HeadFraming::GAME_SPAN;
    double _dotTop = HeadFraming::GAME_TOP;
    double _dotChin = HeadFraming::GAME_TOP + HeadFraming::GAME_SPAN;
    double _dotMiddle = 0.0;
    QVector<int> _lowest; ///< for each column of the still, its lowest row with the model in it (-1: none)

    HeadFraming _framing;
    bool _fitted = true;
    bool _setting = false;

    Canvas* _canvas = nullptr;
    QSlider* _sizeSlider = nullptr;
    QSlider* _upSlider = nullptr;
    QSlider* _acrossSlider = nullptr;
    QLabel* _sizeLabel = nullptr;
    QLabel* _upLabel = nullptr;
    QLabel* _acrossLabel = nullptr;
    QPushButton* _fitButton = nullptr;
    QPushButton* _gameButton = nullptr;
    QComboBox* _backdropCombo = nullptr;
    QLabel* _stateLabel = nullptr;
};

} // namespace geck
