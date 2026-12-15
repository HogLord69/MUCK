#pragma once

#include "ui/dialogs/HeadGestures.h"

#include <QByteArray>
#include <QDialog>
#include <QElapsedTimer>
#include <QHash>
#include <QImage>
#include <QJsonObject>
#include <QList>
#include <QPair>
#include <QString>
#include <QStringList>
#include <QVector3D>

class QBuffer;
class QCheckBox;
class QLabel;
class QLineEdit;
class QMovie;
class QPushButton;
class QTableWidget;
class QTabWidget;
class QTimer;

namespace geck {

class HeadFramingWidget;
class HeadLookWidget;
class HeadMoveWidget;
class HeadTeethWidget;
class JointMarksWidget;
class ModToolsRunner;
struct ModToolResult;

/**
 * Tools > Make Talking Head from 3D Model. A 3D model of a head (a bust from a picture-to-3D service, or any .glb,
 * .gltf, .fbx, .obj, .dae or .blend) becomes a Fallout 2 talking head, through the mod's tools
 * (art/head3d_src/scripts/talking_head.py by way of tools/gecko_assets.py): its face rigged from points set on it,
 * then rendered and cut to Fallout's colours as the engine's 16 head files, three moods with their blinks, glances,
 * nods, mood changes and nine mouths. Lines of speech are added from recordings: each is made the game's speech, its
 * lip-sync (.lip) read from the sound and its words, and played here on the head's mouths as the game plays it.
 *
 * Left, six tabs. Face: the model from the front and the side with the face's points as dots to drag (pupils, eye
 * openings, brows, cheeks, nose, lips, mouth corners, chin, crown, the jaw's hinge, the neck's pivot, and the throat and
 * the nape where its clothes begin). Movement: the glasses or the patch it wears, held still, its eyes and how far its
 * mouth opens, with its face in its animations. Size and Place: the head in the game's dialogue window, sized and moved so it sits as it should and the edge the model was cut
 * at doesn't show. Teeth: how they stand behind its lips, with its mouth close to. Look: how much of its skin is clay,
 * and its eyes' colour. Voice: the lines. Right: the last Test, the head as the dialogue window shows it. Make Talking
 * Head puts the head and its lines into the mod; Apply New Art puts them in the game.
 */
class MakeTalkingHeadDialog : public QDialog {
    Q_OBJECT

public:
    explicit MakeTalkingHeadDialog(ModToolsRunner* runner, QWidget* parent = nullptr);
    ~MakeTalkingHeadDialog() override;

    /// Read a model as Choose... does, without the file dialog (tests use it).
    void loadModel(const QString& path);
    /// Add a line from a recording, with its words, and make its lip-sync (as Add Line... does).
    void addLine(const QString& sound, const QString& words);
    /// What Test is asked for, without the command.
    [[nodiscard]] QStringList testArguments() const;
    /// What Make Talking Head is asked for, without the command.
    [[nodiscard]] QStringList makeArguments() const;
    [[nodiscard]] int lineCount() const { return static_cast<int>(_lines.size()); }
    [[nodiscard]] bool lineMade(int row) const;
    /// The mouth's frame a line shows at a moment, as the engine picks it from the line's .lip (-1: none).
    [[nodiscard]] int mouthAt(int row, int ms) const;
    [[nodiscard]] int headsMade() const { return _made; }
    /// Give a line's sentences these gestures (as Gestures... does), and time them again.
    void setGestures(int row, const QList<QPair<QString, QString>>& cues);
    /// A line's gestures, as they are shown in its row.
    [[nodiscard]] QString gesturesOf(int row) const;

private:
    struct Line {
        QString stem;
        QString sound;
        QString words;
        bool made = false;
        bool busy = false;
        double seconds = 0.0;
        QString wav;
        QList<QPair<int, int>> mouths; ///< (milliseconds, frame)
        HeadGestures::Steps act;       ///< its gestures, and its eyelids (head_gestures.py)
        HeadGestures::Steps lid;
        QList<QPair<QString, QString>> cues; ///< (a sentence, its gesture)
        QString problem;
    };

    void setupUI();
    void chooseModel();
    void loadModelTurned(const QString& path, int turn);
    void showLoaded(const ModToolResult& result);
    void pointsMoved();
    void framingMoved();
    /// The size and place's dots put where the face's are now.
    void syncFraming();
    void askScreen(int backdrop);
    void askMouth(const QString& teeth);
    void askLook(const QStringList& look);
    void askMoves(const QStringList& move);
    /// The throat and the nape where the tools found them, while nobody has moved them by hand.
    void showNeck(const QJsonObject& neck);
    [[nodiscard]] QString pointsFile() const;
    bool writePoints();
    void runTest();
    void showTest(const ModToolResult& result);
    void chooseLine();
    void makeLine(int row);
    void removeLine();
    void editGestures();
    static void readGestures(Line& line, const QJsonObject& json);
    void refreshLines();
    void playLine();
    void stopPlaying();
    void tickPlaying();
    void scheduleNameCheck();
    void checkName();
    void make();
    void updateButtons();
    void settingsChanged();
    void setBusy(const QString& text);
    void setInfo(const QString& text, bool error = false);
    void showMovie(const QString& gif);
    void stopMovie();
    [[nodiscard]] QString headName() const;
    [[nodiscard]] QString nextStem() const;

    ModToolsRunner* _runner;

    QString _modelPath;
    int _turn = 0;
    QString _work;
    QHash<QString, QVector3D> _guess;
    QHash<QString, QVector3D> _foundNeck; ///< the throat and the nape as the tools last put them
    bool _busy = false;
    bool _testOk = false;
    bool _testing = false;
    bool _pointsMoved = false;
    bool _nameOk = false;
    bool _nameEdited = false;
    int _settingsSerial = 0;
    int _modelSerial = 0;
    int _testSerial = 0;
    int _made = 0;
    QString _testName;
    QJsonObject _still; ///< the head's still (talking_head.py), with the points its camera was set by
    bool _loading = false;
    bool _screenAsked = false;
    QImage _rest;
    QList<QImage> _mouths;
    HeadGestures _gestures; ///< the last Test's, at rest in its mood; empty when it was made without
    QList<Line> _lines;
    QTimer* _nameTimer = nullptr;
    QTimer* _playTimer = nullptr;
    QElapsedTimer _playClock;
    int _playRow = -1;
    QMovie* _movie = nullptr;
    QByteArray _movieBytes;
    QBuffer* _movieBuffer = nullptr;

    QLineEdit* _modelEdit = nullptr;
    QPushButton* _chooseButton = nullptr;
    QPushButton* _turnButton = nullptr;
    QTabWidget* _tabs = nullptr;
    QWidget* _voiceTab = nullptr;
    HeadFramingWidget* _framing = nullptr;
    QWidget* _teethTab = nullptr;
    HeadTeethWidget* _teeth = nullptr;
    QWidget* _lookTab = nullptr;
    QWidget* _moveTab = nullptr;
    HeadLookWidget* _look = nullptr;
    HeadMoveWidget* _move = nullptr;
    JointMarksWidget* _points = nullptr;
    QLabel* _pointLabel = nullptr;
    QCheckBox* _mirrorCheck = nullptr;
    QPushButton* _resetButton = nullptr;
    QTableWidget* _lineTable = nullptr;
    QPushButton* _addLineButton = nullptr;
    QPushButton* _removeLineButton = nullptr;
    QPushButton* _playButton = nullptr;
    QLabel* _headLabel = nullptr;
    QLineEdit* _nameEdit = nullptr;
    QCheckBox* _teethCheck = nullptr;
    QCheckBox* _gesturesCheck = nullptr;
    QPushButton* _gesturesButton = nullptr;
    QPushButton* _testButton = nullptr;
    QLabel* _problemLabel = nullptr;
    QLabel* _infoLabel = nullptr;
    QPushButton* _makeButton = nullptr;
};

} // namespace geck
