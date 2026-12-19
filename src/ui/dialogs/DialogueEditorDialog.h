#pragma once

#include "ui/dialogs/HeadGestures.h"

#include <QDialog>
#include <QElapsedTimer>
#include <QHash>
#include <QImage>
#include <QJsonArray>
#include <QJsonObject>
#include <QList>
#include <QPair>
#include <QString>
#include <QStringList>

class QCheckBox;
class QComboBox;
class QLabel;
class QListWidget;
class QPushButton;
class QTimer;

namespace geck {

class DialogueScreenWidget;
class ModToolsRunner;
struct ModToolResult;

/**
 * A critter's conversation, edited on Fallout 2's own dialogue screen (right-click a critter > Dialogue...). The
 * screen is the one the player sees: the talking head (or, with none, the critter itself) over its backdrop, the
 * NPC's reply, the player's numbered options. Clicking an option follows it as the player would; the head's mood
 * moves with it as the engine moves it (a good option one step toward good, a bad one toward bad), a reply can move
 * it too, and a voiced reply speaks on the head's mouths. Right-click an option to change its words, where it goes,
 * its mood, or who sees it; double-click the reply to change its words. The side panel holds the head and its
 * backdrop, the replies, and this reply's mood and voice.
 *
 * The conversation is the mod's dialogue file for the critter's script (mod/dialog_src/<script>.dlg, tools/dlg.py's
 * format), a new one for a critter with no script; Save writes it (everything else in the file kept as it was),
 * makes the script from it and compiles it, and the critter is given that script on the map.
 *
 * A mod can also give its people their scripts as the player arrives, by proto, map and hex, with nothing on the map
 * to show it (Where says who and where the critter is, and the mod's tools find the script), and can write a
 * conversation in SSL by hand. Both open here too; one written by hand is for reading, not for changing.
 */
class DialogueEditorDialog : public QDialog {
    Q_OBJECT

public:
    struct Option {
        QString text;
        QString target;
        QString mood; ///< "good", "bad" or empty
        QString cond;
        QString act;
        bool low = false;
    };
    struct Node {
        QString name;
        QString say;
        bool hasSay = true;
        QString mood;  ///< the head's mood as it is said: "good", "neutral", "bad" or empty
        QString voice; ///< its voiced line's name, or empty
        QList<Option> options;
        QJsonArray routes;
        bool code = false;
    };

    /// Who the critter is and where it stands, for a script the mod gives it as the game runs.
    struct Where {
        quint32 pid = 0;
        QString map;
        int tile = -1;
        int elevation = 0;
    };

    DialogueEditorDialog(ModToolsRunner* runner, const QString& script, const QString& critterName, quint32 fid,
        QWidget* parent = nullptr);
    DialogueEditorDialog(ModToolsRunner* runner, const QString& script, const QString& critterName, quint32 fid,
        QWidget* parent, const Where& where);
    ~DialogueEditorDialog() override;

    [[nodiscard]] bool isReady() const { return _ready; }
    [[nodiscard]] QString currentNode() const { return _current; }
    /// The head's mood now: "good", "neutral" or "bad".
    [[nodiscard]] QString mood() const;
    [[nodiscard]] QStringList nodeNames() const;
    [[nodiscard]] const Node* node(const QString& name) const;
    /// The options the player sees on this reply (of normal Intelligence, or low).
    [[nodiscard]] QList<int> shownOptions() const;

    /// What the player does and what the editor does, without the mouse (tests use them).
    void chooseOption(int shown);
    void goTo(const QString& node);
    void restart();
    void setReplyText(const QString& text);
    void setReplyMood(const QString& mood);
    void setReplyVoice(const QString& voice);
    void addOption(const Option& option);
    void setOption(int index, const Option& option);
    void removeOption(int index);
    QString addReply(const QString& text);
    void setLowIntelligence(bool low);
    void setHead(int index);
    [[nodiscard]] QString headExpression() const { return _headExpr; }

    [[nodiscard]] QJsonObject model() const;
    void save();
    /// After Save: the script's number as a map stores it (scripts.lst's line from 0), -1 before.
    [[nodiscard]] int savedIndex() const { return _savedIndex; }
    [[nodiscard]] QString savedScript() const { return _script; }
    /// The conversation is written by hand: it can be read and played, not changed.
    [[nodiscard]] bool isReadOnly() const { return _readOnly; }
    /// The game gives the critter its script: the map needs none.
    [[nodiscard]] bool isGivenByGame() const { return _byProto; }

    /// Make a recording the reply's voiced line, with its lip-sync and its gestures (as Add Voice... does).
    void addVoice(const QString& sound);
    [[nodiscard]] bool isAddingVoice() const { return _addingVoice; }

private:
    void setupUI();
    void showOpened(const ModToolResult& result);
    void loadHead();
    void sizeHead();
    void showHead(const ModToolResult& result);
    void showNode(const QString& name);
    void refreshScreen();
    void refreshPanel();
    void refreshNodeList();
    void editReply();
    void editOption(int index);
    void optionMenu(int shown, const QPoint& global);
    void removeReply();
    /// The head has every recording a voice names: one line, or several joined by "+" that the game plays one after another.
    [[nodiscard]] bool headSays(const QString& voice) const;
    void playVoice();
    void chooseVoice();
    void react(const QString& mood);
    void tick();
    void showIdle();
    void queue(const QString& file);
    void setInfo(const QString& text, bool error = false);
    [[nodiscard]] Node* currentNodePtr();
    [[nodiscard]] QImage headFrame(const QString& file, int frame) const;
    [[nodiscard]] QString uniqueNodeName() const;

    ModToolsRunner* _runner;
    QString _script;
    QString _critterName;
    quint32 _fid = 0;
    bool _ready = false;
    bool _new = false;
    bool _readOnly = false;
    bool _byProto = false;
    QString _file;
    QString _headExpr = "-1";
    QString _bgExpr = "-1";
    int _headIndex = -1;
    QString _headName;
    QList<Node> _nodes;
    QString _current;
    bool _low = false;
    int _savedIndex = -1;
    QList<QPair<int, QString>> _heads;
    QList<QPair<int, QString>> _backdrops;
    QStringList _voices;
    QImage _screenArt;
    QImage _backdropArt;

    // the head as the engine plays it: its mood, its fidgets, its changes of mood, its mouths
    QHash<QString, QImage> _strips;
    QHash<QString, int> _frames;
    char _mood = 'n';
    QList<QPair<QString, int>> _queue; ///< (file, frame) to show, a tenth of a second each
    QTimer* _ticker = nullptr;
    int _idleTicks = 0;
    int _nextFidget = 50;
    QList<QPair<int, int>> _mouths; ///< the voiced line playing: (milliseconds, frame)
    HeadGestures::Steps _act;       ///< and its gestures, and its eyelids
    HeadGestures::Steps _lid;
    QHash<QString, HeadGestures> _gestures; ///< the head's, by mood ("n", "g", "b"); empty when it was made without
    bool _modsOwnHead = false;              ///< lines can be added to it
    bool _addingVoice = false;
    double _speaking = 0.0;
    QElapsedTimer _clock;

    DialogueScreenWidget* _screen = nullptr;
    QComboBox* _headCombo = nullptr;
    QPushButton* _sizeHeadButton = nullptr;
    QComboBox* _backdropCombo = nullptr;
    QListWidget* _nodeList = nullptr;
    QPushButton* _newReplyButton = nullptr;
    QPushButton* _removeReplyButton = nullptr;
    QComboBox* _moodCombo = nullptr;
    QComboBox* _voiceCombo = nullptr;
    QPushButton* _playButton = nullptr;
    QPushButton* _addVoiceButton = nullptr;
    QLabel* _noteLabel = nullptr;
    QPushButton* _addOptionButton = nullptr;
    QCheckBox* _lowCheck = nullptr;
    QPushButton* _restartButton = nullptr;
    QLabel* _infoLabel = nullptr;
    QPushButton* _saveButton = nullptr;
    bool _settingPanel = false;
};

} // namespace geck
