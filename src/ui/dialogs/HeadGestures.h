#pragma once

#include <QDialog>
#include <QImage>
#include <QJsonObject>
#include <QList>
#include <QPair>
#include <QRect>
#include <QString>
#include <QStringList>

class QComboBox;

namespace geck {

/**
 * What a talking head does while it speaks, in one mood: the whole head in every gesture, and the pieces of it that change,
 * its mouth's shapes and its eyes shutting (art/head3d_src/scripts/head_gestures.py, through tools/dialogue_art.py). frame()
 * puts them together as they go: the gesture's head, its mouth's piece over it, its eyes' piece over that.
 */
class HeadGestures {
public:
    /// A moment and what is so from then on: a line's gestures, its mouths, its eyelids.
    using Steps = QList<QPair<int, int>>;

    /// One mood of a head's "gestures" ({"png", "size", "pieces"}); empty when there are none.
    [[nodiscard]] static HeadGestures read(const QJsonObject& mood);
    [[nodiscard]] static Steps readSteps(const QJsonValue& json);
    /// What is so at a moment: the last step at or before it (0 before the first).
    [[nodiscard]] static int at(const Steps& steps, int ms);

    [[nodiscard]] bool isEmpty() const { return _pieces.isEmpty(); }
    /// The head window (388 x 200, see-through round the head) with a gesture (0 to 27), a mouth (0 to 8) and the eyes (0
    /// open, 1 half shut, 2 shut).
    [[nodiscard]] QImage frame(int gesture, int mouth, int lid) const;

private:
    struct Piece {
        QRect from; ///< on the sheet
        QPoint to;  ///< on the whole head
    };
    QImage _sheet;
    QSize _size;
    QList<Piece> _pieces;
};

/// A voiced line's gestures, a list for each of its sentences: None, Nod, Glance aside ...
class LineGesturesDialog : public QDialog {
    Q_OBJECT

public:
    /// @p cues: (the sentence, its gesture as head_anims.py names it).
    LineGesturesDialog(const QString& line, const QList<QPair<QString, QString>>& cues, QWidget* parent = nullptr);

    [[nodiscard]] QList<QPair<QString, QString>> cues() const;
    /// A gesture's name as people say it ("nod_half" -> "Slight nod").
    [[nodiscard]] static QString nameOf(const QString& gesture);

private:
    QStringList _sentences;
    QList<QComboBox*> _choices;
};

} // namespace geck
