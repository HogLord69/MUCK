#pragma once

#include <QByteArray>
#include <QDialog>
#include <QHash>
#include <QImage>
#include <QJsonArray>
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
class QSlider;
class QSpinBox;
class QTabWidget;
class QTimer;

namespace geck {

class BodyViewWidget;
class JointMarksWidget;
class ModToolsRunner;
struct ModToolResult;

/**
 * Tools > Make Critter from 3D Model. A 3D model of a person or a creature (.glb, .gltf, .fbx, .obj, .dae or .blend,
 * rigged or not) becomes a Fallout 2 critter, through the mod's own tools/gecko_assets.py: the model is read at rest and put
 * on the skeleton the mod's 3D critters are built on (its own weights when it has a rig, else bound by where each
 * point is), every animation is rendered on the mod's rigging, the colours are pulled toward Fallout 2's own
 * sprites, and the critter goes into the mod with a proto of its own.
 *
 * Left, two tabs. Shape: the body as it is fitted to the skeleton, in 3D, turned by dragging it, with a slider for
 * each part of its build (shoulders, width, chest, waist, belly, arms, head) that reshapes it at once. Joints: the
 * model as it was read, with its joints as dots that can be dragged to where they belong (the skeleton is fitted to
 * them, and the Shape view and the next Test use them). Right: Test's sprites, standing (six facings) and walking,
 * beside Fallout 2's own of its kind. Make Critter builds every sprite in a window of its own (about half an hour).
 *
 * "It is" also lists the creatures the tools have a skeleton for (setCreatures: a dog, a gecko, a scorpion, a robot).
 * Those are New Vegas's skeletons, each with moves of its own, so a model is read afresh for the kind it is: its joints
 * are that kind's, and it is turned to face the way that kind does (Turn It turns it a quarter more). A creature has no
 * build to set: the sliders are a person's.
 */
class MakeCritterDialog : public QDialog {
    Q_OBJECT

public:
    explicit MakeCritterDialog(ModToolsRunner* runner, QWidget* parent = nullptr);
    ~MakeCritterDialog() override;
    /// The creatures the tools can make, as critter-info lists them: {kind, label, group, height}. Before a model is read.
    void setCreatures(const QJsonArray& creatures);
    /// Read a model as Choose... does, without the file dialog (tests use it).
    void loadModel(const QString& path);
    /// What the preview is asked for, without the command: with the joints' file once a joint was moved.
    [[nodiscard]] QStringList previewArguments() const;
    /// What the build is asked for, without the command.
    [[nodiscard]] QStringList makeArguments() const;

    [[nodiscard]] int crittersStarted() const { return _started; }

    /// The body's settings, in the tools' names (critter.py SETTINGS, and tone: the skin's, recolour.py's), each with
    /// its slider's range in percent.
    struct ShapeSetting {
        const char* name;
        const char* label;
        int lo;
        int hi;
        int strong; ///< Fallout 2's tribal man's build (the Strong button)
        const char* tip;
    };
    static const QList<ShapeSetting>& shapeSettings();
    /// A setting as its slider has it, in percent.
    [[nodiscard]] int shapeValue(const QString& name) const;
    void setShapeValue(const QString& name, int percent);

private:
    void setupUI();
    void chooseModel();
    void readModel();
    void turnModel();
    void kindChanged();
    [[nodiscard]] bool isCreature() const;
    /// The kind a model has to be read for: a creature's, or empty for a person of any kind.
    [[nodiscard]] QString kindToRead() const;
    void showLoaded(const ModToolResult& result);
    void jointsMoved();
    [[nodiscard]] QString jointsFile() const;
    bool writeJoints();
    void runPreview();
    void startPreview();
    void showPreview(const ModToolResult& result);
    void requestShape();
    void runShape();
    void showShape(const ModToolResult& result);
    void afterRun();
    [[nodiscard]] QWidget* makeShapeTab();
    void stopWalk();
    void scheduleNameCheck();
    void checkName();
    void make();
    void updateButtons();
    void settingsChanged();
    void setBusy(const QString& text);
    void setInfo(const QString& text, bool error = false);

    ModToolsRunner* _runner;

    QHash<QString, int> _creatures; ///< each creature's kind, and how tall one stands
    QString _readAs;                ///< the kind the model was read for (kindToRead)
    int _turns = 0;                 ///< a creature: quarter turns more than the tools guessed

    QString _modelPath;
    QString _work;                    ///< the tools' working folder for this model
    QHash<QString, QVector3D> _guess; ///< the joints as the tools found them
    QImage _sheet;
    bool _busy = false;          ///< a model being read or a Test being made
    bool _shaping = false;       ///< the body being fitted for the Shape view (a few seconds)
    bool _shapeStale = false;    ///< the joints or the kind changed while something ran: fit it again after
    bool _previewQueued = false; ///< Test was asked for while the body was being fitted: it runs after
    bool _previewOk = false;
    bool _nameOk = false;
    bool _baseEdited = false;
    bool _jointsMoved = false;
    int _jointsSerial = 0;    ///< counts every move of a joint
    int _previewSerial = 0;   ///< the count when the preview now running (or last shown) was asked for
    int _settingsSerial = 0;  ///< counts every change of a setting a preview is made from (sex, height, ...)
    int _previewSettings = 0; ///< the count when the preview now running (or last shown) was asked for
    int _started = 0;
    QTimer* _nameTimer = nullptr;
    QMovie* _walk = nullptr;
    QByteArray _walkBytes;          ///< the walk's GIF, read whole: the file itself is never kept open
    QBuffer* _walkBuffer = nullptr; ///< _walkBytes as the device the movie plays from

    QLineEdit* _modelEdit = nullptr;
    QPushButton* _chooseButton = nullptr;
    QTabWidget* _modelTabs = nullptr;
    BodyViewWidget* _body = nullptr;
    QLabel* _shapeLabel = nullptr;
    QHash<QString, QSlider*> _shapeSliders;
    QHash<QString, QLabel*> _shapeValues;
    JointMarksWidget* _joints = nullptr;
    QLabel* _jointLabel = nullptr;
    QCheckBox* _mirrorCheck = nullptr;
    QPushButton* _resetButton = nullptr;
    QPushButton* _turnButton = nullptr;
    QList<QWidget*> _personOnly; ///< the settings only a person has
    QLabel* _sheetLabel = nullptr;
    QLabel* _walkLabel = nullptr;
    QComboBox* _kindCombo = nullptr;
    bool _heightEdited = false;  ///< the height was set by hand: a new kind leaves it
    bool _settingHeight = false; ///< the height is being set by the dialog
    QSpinBox* _heightSpin = nullptr;
    QSpinBox* _colourSpin = nullptr;
    QComboBox* _weaponsCombo = nullptr;
    QPushButton* _previewButton = nullptr;
    QLineEdit* _nameEdit = nullptr;
    QLineEdit* _baseEdit = nullptr;
    QLabel* _problemLabel = nullptr;
    QLabel* _infoLabel = nullptr;
    QLabel* _noteLabel = nullptr;
    QPushButton* _makeButton = nullptr;
};

} // namespace geck
