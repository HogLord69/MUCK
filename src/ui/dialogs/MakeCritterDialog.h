#pragma once

#include <QByteArray>
#include <QDialog>
#include <QHash>
#include <QImage>
#include <QString>
#include <QStringList>
#include <QVector3D>

class QBuffer;
class QCheckBox;
class QComboBox;
class QLabel;
class QLineEdit;
class QMovie;
class QPushButton;
class QSpinBox;
class QTimer;

namespace geck {

class JointMarksWidget;
class ModToolsRunner;
struct ModToolResult;

/**
 * Tools > Make Critter from 3D Model. A 3D model of a person (.glb, .gltf, .fbx, .obj, .dae or .blend, rigged or
 * not) becomes a Fallout 2 critter, through the mod's own tools/gecko_assets.py: the model is read at rest and put
 * on the skeleton the mod's 3D critters are built on (its own weights when it has a rig, else bound by where each
 * point is), every animation is rendered on the mod's rigging, the colours are pulled toward Fallout 2's own
 * sprites, and the critter goes into the mod with a proto of its own.
 *
 * Left: the model as it was read, with its joints as dots that can be dragged to where they belong (the
 * skeleton is fitted to them, and the next Preview uses them). Right: the preview, standing (six facings) and walking, beside
 * Fallout 2's own man or woman. Make Critter builds every sprite in a window of its own (about half an hour).
 */
class MakeCritterDialog : public QDialog {
    Q_OBJECT

public:
    explicit MakeCritterDialog(ModToolsRunner* runner, QWidget* parent = nullptr);
    ~MakeCritterDialog() override;
    /// Read a model as Choose... does, without the file dialog (tests use it).
    void loadModel(const QString& path);
    /// What the preview is asked for, without the command: with the joints' file once a joint was moved.
    [[nodiscard]] QStringList previewArguments() const;
    /// What the build is asked for, without the command.
    [[nodiscard]] QStringList makeArguments() const;

    [[nodiscard]] int crittersStarted() const { return _started; }

private:
    void setupUI();
    void chooseModel();
    void showLoaded(const ModToolResult& result);
    void jointsMoved();
    [[nodiscard]] QString jointsFile() const;
    bool writeJoints();
    void runPreview();
    void showPreview(const ModToolResult& result);
    void stopWalk();
    void scheduleNameCheck();
    void checkName();
    void make();
    void updateButtons();
    void settingsChanged();
    void setBusy(const QString& text);
    void setInfo(const QString& text, bool error = false);

    ModToolsRunner* _runner;

    QString _modelPath;
    QString _work;      ///< the tools' working folder for this model
    QHash<QString, QVector3D> _guess; ///< the joints as the tools found them
    QImage _sheet;
    bool _busy = false;
    bool _previewOk = false;
    bool _nameOk = false;
    bool _baseEdited = false;
    bool _jointsMoved = false;
    int _jointsSerial = 0;  ///< counts every move of a joint
    int _previewSerial = 0; ///< the count when the preview now running (or last shown) was asked for
    int _settingsSerial = 0;  ///< counts every change of a setting a preview is made from (sex, height, ...)
    int _previewSettings = 0; ///< the count when the preview now running (or last shown) was asked for
    int _started = 0;
    QTimer* _nameTimer = nullptr;
    QMovie* _walk = nullptr;
    QByteArray _walkBytes;          ///< the walk's GIF, read whole: the file itself is never kept open
    QBuffer* _walkBuffer = nullptr; ///< _walkBytes as the device the movie plays from

    QLineEdit* _modelEdit = nullptr;
    QPushButton* _chooseButton = nullptr;
    JointMarksWidget* _joints = nullptr;
    QLabel* _jointLabel = nullptr;
    QCheckBox* _mirrorCheck = nullptr;
    QPushButton* _resetButton = nullptr;
    QLabel* _sheetLabel = nullptr;
    QLabel* _walkLabel = nullptr;
    QComboBox* _kindCombo = nullptr;
    bool _heightEdited = false;  ///< the height was set by hand: a new kind leaves it
    bool _settingHeight = false; ///< the height is being set by the dialog
    QSpinBox* _heightSpin = nullptr;
    QSpinBox* _colourSpin = nullptr;
    QSpinBox* _shouldersSpin = nullptr;
    QSpinBox* _widthSpin = nullptr;
    QPushButton* _previewButton = nullptr;
    QLineEdit* _nameEdit = nullptr;
    QLineEdit* _baseEdit = nullptr;
    QLabel* _problemLabel = nullptr;
    QLabel* _infoLabel = nullptr;
    QPushButton* _makeButton = nullptr;
};

} // namespace geck
