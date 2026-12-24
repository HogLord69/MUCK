#pragma once

#include <QDialog>
#include <QJsonObject>
#include <QString>
#include <QStringList>

#include <functional>

class QCheckBox;
class QComboBox;
class QLabel;
class QListWidget;
class QPushButton;
class QSpinBox;
class QTabWidget;
class QTreeWidget;

namespace geck {

class ModToolsRunner;
struct ModToolResult;

/**
 * Tools > Critter Sounds, Aimed Shot and Sprites, and right-click a critter. Three things any critter of the game can be
 * given or taken from, through the mod's own tools/gecko_assets.py (critter_art.py):
 *
 * Sounds: every moment the game plays one (standing about, each attack, a hit, a death), where the sound it plays then
 * comes from, and a recording of one's own for any of them; or all of another critter's at once. A critter with a new
 * sprite name is silent until it has some.
 * Aimed Shot: the green picture the game's aimed shot window shows. People, power armour and super mutants have Fallout
 * 2's own of a man; a creature's is drawn from its sprite, and the end of each of its lines set by clicking.
 * Sprite Sheet: its animations as .png files with a clear background, for any painting or animation program.
 *
 * What is changed waits for Tools > Apply New Art.
 */
class CritterArtDialog : public QDialog {
    Q_OBJECT

public:
    /// @p sprite its sprite's name, or empty with @p fid the art number of the critter clicked on.
    explicit CritterArtDialog(ModToolsRunner* runner, const QString& sprite, int fid, QWidget* parent = nullptr);

    [[nodiscard]] const QString& sprite() const { return _sprite; }
    /// How many things were changed in the mod, which Apply New Art puts in the game.
    [[nodiscard]] int changes() const { return _changes; }
    /// What a sprite sheet export is asked for (tests look at it).
    [[nodiscard]] QStringList sheetArguments(const QString& folder) const;

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    void setupUI();
    [[nodiscard]] QWidget* makeSoundsTab();
    [[nodiscard]] QWidget* makeAimedTab();
    [[nodiscard]] QWidget* makeSheetTab();
    void open(const QStringList& which);
    void showCritter(const QJsonObject& all);
    void showPicture(const QJsonObject& aimed);
    void run(const QString& text, const QStringList& args, std::function<void(const QJsonObject&)> done);
    /// Run a command that changes the mod, then read the critter again.
    void change(const QString& text, const QStringList& args, const QString& after);
    void playSound();
    void addSound();
    void takeSound();
    void soundsLike();
    void choosePicture();
    void moveLine(const QPoint& at);
    void exportSheets();
    [[nodiscard]] QString selectedMoment() const;
    [[nodiscard]] QString spotsArgument() const;
    void setInfo(const QString& text, bool error = false);
    void updateButtons();

    ModToolsRunner* _runner;
    QString _sprite;
    QString _sheetFolder;
    QJsonObject _spots; ///< where each line of a drawn picture ends: {"head": [x, y], ...}
    bool _busy = false;
    bool _ownPicture = false; ///< the mod has a picture of its own for it
    int _changes = 0;

    QComboBox* _spriteCombo = nullptr;
    QPushButton* _openButton = nullptr;
    QTabWidget* _tabs = nullptr;
    QTreeWidget* _sounds = nullptr;
    QPushButton* _playButton = nullptr;
    QPushButton* _addButton = nullptr;
    QPushButton* _takeButton = nullptr;
    QLabel* _soundsNote = nullptr; // said when the game here has no sounds and no other was found
    QComboBox* _likeCombo = nullptr;
    QCheckBox* _likeAll = nullptr;
    QPushButton* _likeButton = nullptr;
    QLabel* _picture = nullptr;
    QLabel* _pictureLabel = nullptr;
    QPushButton* _fallout2Button = nullptr;
    QPushButton* _drawButton = nullptr;
    QPushButton* _pictureButton = nullptr;
    QPushButton* _removeButton = nullptr;
    QComboBox* _partCombo = nullptr;
    QListWidget* _animations = nullptr;
    QComboBox* _byCombo = nullptr;
    QSpinBox* _scaleSpin = nullptr;
    QCheckBox* _movingCheck = nullptr;
    QPushButton* _exportButton = nullptr;
    QPushButton* _folderButton = nullptr;
    QLabel* _infoLabel = nullptr;
};

} // namespace geck
