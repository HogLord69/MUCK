#include "MakeCritterDialog.h"

#include "ui/QtDialogs.h"
#include "ui/assets/ModToolsRunner.h"
#include "ui/theme/ThemeManager.h"

#include <QComboBox>
#include <QDialogButtonBox>
#include <QDir>
#include <QFileInfo>
#include <QFormLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QMovie>
#include <QPixmap>
#include <QPushButton>
#include <QRegularExpression>
#include <QRegularExpressionValidator>
#include <QScrollArea>
#include <QSpinBox>
#include <QTimer>
#include <QVBoxLayout>

#include <algorithm>

namespace geck {

using namespace ui::constants;

namespace {

    constexpr int MARKS_W = 420;
    constexpr int MARKS_H = 210;
    constexpr int SHEET_W = 600;
    constexpr int NAME_DELAY_MS = 350;

    const QColor PANE_BACKGROUND(40, 36, 30);

    QString joinLines(const QJsonArray& lines) {
        QStringList out;
        for (const auto& line : lines) {
            out << line.toString();
        }
        return out.join('\n');
    }

} // namespace

MakeCritterDialog::MakeCritterDialog(ModToolsRunner* runner, QWidget* parent)
    : QDialog(parent)
    , _runner(runner) {
    setWindowTitle("Make Critter from 3D Model");
    setModal(true);
    setupUI();

    _nameTimer = new QTimer(this);
    _nameTimer->setSingleShot(true);
    _nameTimer->setInterval(NAME_DELAY_MS);
    connect(_nameTimer, &QTimer::timeout, this, &MakeCritterDialog::checkName);

    updateButtons();
}

MakeCritterDialog::~MakeCritterDialog() = default;

void MakeCritterDialog::setupUI() {
    auto* main = new QVBoxLayout(this);
    main->setContentsMargins(SPACING_LOOSE, SPACING_LOOSE, SPACING_LOOSE, SPACING_LOOSE);
    main->setSpacing(SPACING_LOOSE);

    auto* modelRow = new QHBoxLayout();
    modelRow->addWidget(new QLabel("Model:"));
    _modelEdit = new QLineEdit();
    _modelEdit->setReadOnly(true);
    _modelEdit->setPlaceholderText("A person standing, rigged or not: .glb, .gltf, .fbx, .obj, .dae or .blend");
    modelRow->addWidget(_modelEdit, 1);
    _chooseButton = new QPushButton("Choose...");
    connect(_chooseButton, &QPushButton::clicked, this, &MakeCritterDialog::chooseModel);
    modelRow->addWidget(_chooseButton);
    main->addLayout(modelRow);

    auto* panes = new QHBoxLayout();
    panes->setSpacing(SPACING_LOOSE);

    auto* marksBox = new QGroupBox("The model and its joints");
    auto* marksLayout = new QVBoxLayout(marksBox);
    _marksLabel = new QLabel("Choose a model to see it here.");
    _marksLabel->setAlignment(Qt::AlignCenter);
    _marksLabel->setWordWrap(true);
    _marksLabel->setFixedSize(MARKS_W, MARKS_H);
    _marksLabel->setStyleSheet(QString("QLabel { background: %1; color: #ddd; }").arg(PANE_BACKGROUND.name()));
    marksLayout->addWidget(_marksLabel);
    auto* hint = new QLabel("Seen from the front and from its right side. Each dot is a joint the skeleton is fitted "
                            "to (red: its left side, blue: its right). A model with a rig of its own keeps its own "
                            "weights; one without is bound by where each point is.");
    hint->setWordWrap(true);
    hint->setMaximumWidth(MARKS_W);
    marksLayout->addWidget(hint);
    marksLayout->addStretch();
    panes->addWidget(marksBox);

    auto* previewBox = new QGroupBox("Preview: Fallout 2's own above, the new critter below");
    auto* previewLayout = new QVBoxLayout(previewBox);
    auto* scroll = new QScrollArea();
    scroll->setMinimumSize(SHEET_W + 24, 300);
    scroll->setAlignment(Qt::AlignCenter);
    scroll->setStyleSheet(QString("QScrollArea { background: %1; }").arg(PANE_BACKGROUND.name()));
    auto* inner = new QWidget();
    auto* innerLayout = new QVBoxLayout(inner);
    _sheetLabel = new QLabel("The preview shows here: standing in the six facings, then walking.");
    _sheetLabel->setAlignment(Qt::AlignCenter);
    _sheetLabel->setWordWrap(true);
    _sheetLabel->setStyleSheet("QLabel { color: #ddd; }");
    innerLayout->addWidget(_sheetLabel);
    _walkLabel = new QLabel();
    _walkLabel->setAlignment(Qt::AlignCenter);
    innerLayout->addWidget(_walkLabel);
    innerLayout->addStretch();
    scroll->setWidget(inner);
    scroll->setWidgetResizable(true);
    previewLayout->addWidget(scroll, 1);
    panes->addWidget(previewBox, 1);
    main->addLayout(panes, 1);

    auto* form = new QFormLayout();
    form->setSpacing(SPACING_NORMAL);

    auto* lookRow = new QHBoxLayout();
    _sexCombo = new QComboBox();
    _sexCombo->setObjectName("sexCombo");
    _sexCombo->addItem("A man", "m");
    _sexCombo->addItem("A woman", "f");
    _sexCombo->setToolTip("Whose moves and timing it gets: Fallout 2's man's or woman's");
    lookRow->addWidget(_sexCombo);
    lookRow->addWidget(new QLabel("Height:"));
    _heightSpin = new QSpinBox();
    _heightSpin->setObjectName("heightSpin");
    _heightSpin->setRange(40, 100);
    _heightSpin->setValue(61);
    _heightSpin->setSuffix(" px");
    _heightSpin->setToolTip("How tall it stands in the game. Fallout 2's man and woman stand about 61 pixels; "
                            "a big man in armour 65 to 75.");
    lookRow->addWidget(_heightSpin);
    lookRow->addWidget(new QLabel("Colours:"));
    _colourSpin = new QSpinBox();
    _colourSpin->setObjectName("colourSpin");
    _colourSpin->setRange(0, 100);
    _colourSpin->setSingleStep(25);
    _colourSpin->setValue(75);
    _colourSpin->setSuffix("% toward Fallout 2's");
    _colourSpin->setToolTip("How far the colours are pulled toward Fallout 2's own sprites: each colour keeps its hue, "
                            "its brightness and saturation spread as the originals'. 0%: the render's own colours.");
    lookRow->addWidget(_colourSpin);
    _previewButton = new QPushButton("Preview");
    _previewButton->setObjectName("previewButton");
    _previewButton->setToolTip("Put the model on the rigging and draw it standing and walking (about two minutes)");
    connect(_previewButton, &QPushButton::clicked, this, &MakeCritterDialog::runPreview);
    lookRow->addWidget(_previewButton);
    lookRow->addStretch();
    form->addRow("It is:", lookRow);

    auto* nameRow = new QHBoxLayout();
    _nameEdit = new QLineEdit();
    _nameEdit->setObjectName("nameEdit");
    _nameEdit->setPlaceholderText("what the game calls it, e.g. Vault Dweller");
    nameRow->addWidget(_nameEdit, 1);
    nameRow->addWidget(new QLabel("Sprite name:"));
    _baseEdit = new QLineEdit();
    _baseEdit->setObjectName("baseEdit");
    _baseEdit->setMaxLength(6);
    _baseEdit->setValidator(new QRegularExpressionValidator(QRegularExpression("[a-z][a-z0-9]{0,5}"), _baseEdit));
    _baseEdit->setPlaceholderText("6 letters");
    _baseEdit->setToolTip("The sprites' file names: this plus the animation's two letters (hmvalt + aa: hmvaltaa.frm)");
    _baseEdit->setMaximumWidth(110);
    nameRow->addWidget(_baseEdit);
    form->addRow("Name:", nameRow);

    _problemLabel = new QLabel();
    _problemLabel->setStyleSheet(ui::theme::styles::statusError());
    _problemLabel->setWordWrap(true);
    form->addRow(QString(), _problemLabel);
    main->addLayout(form);

    _infoLabel = new QLabel();
    _infoLabel->setWordWrap(true);
    _infoLabel->setStyleSheet(ui::theme::styles::statusInfo());
    main->addWidget(_infoLabel);

    auto* note = new QLabel("Make Critter builds every animation (each weapon, the deaths) in a window of its own: "
                            "about half an hour. When it says FINISHED, Tools > Apply New Art puts the critter in the "
                            "game and in the critter palette.");
    note->setWordWrap(true);
    main->addWidget(note);

    auto* buttons = new QDialogButtonBox(QDialogButtonBox::Close);
    _makeButton = buttons->addButton("Make Critter", QDialogButtonBox::ActionRole);
    _makeButton->setObjectName("makeButton");
    connect(_makeButton, &QPushButton::clicked, this, &MakeCritterDialog::make);
    connect(buttons, &QDialogButtonBox::rejected, this, &QDialog::reject);
    main->addWidget(buttons);

    connect(_sexCombo, &QComboBox::currentIndexChanged, this, [this]() {
        _previewOk = false;
        if (!_baseEdited) {
            _baseEdit->clear(); // a new suggestion: hm... or hf...
        }
        scheduleNameCheck();
        updateButtons();
    });
    for (QSpinBox* spin : { _heightSpin, _colourSpin }) {
        connect(spin, &QSpinBox::valueChanged, this, [this]() {
            _previewOk = false;
            updateButtons();
        });
    }
    connect(_nameEdit, &QLineEdit::textEdited, this, [this]() {
        if (!_baseEdited) {
            _baseEdit->clear();
        }
        scheduleNameCheck();
    });
    connect(_baseEdit, &QLineEdit::textEdited, this, [this]() {
        _baseEdited = !_baseEdit->text().isEmpty();
        scheduleNameCheck();
    });

    resize(1120, 720);
}

void MakeCritterDialog::setBusy(const QString& text) {
    _busy = true;
    setInfo(text);
    updateButtons();
}

void MakeCritterDialog::setInfo(const QString& text, bool error) {
    _infoLabel->setStyleSheet(error ? ui::theme::styles::statusError() : ui::theme::styles::statusInfo());
    _infoLabel->setText(text);
}

void MakeCritterDialog::chooseModel() {
    const QString path = QtDialogs::openFile(this, "Choose a 3D Model of a Person",
        "3D models (*.glb *.gltf *.fbx *.obj *.dae *.blend);;All Files (*.*)");
    if (!path.isEmpty()) {
        loadModel(path);
    }
}

void MakeCritterDialog::loadModel(const QString& path) {
    if (_busy) {
        return;
    }
    _modelPath = path;
    _work.clear();
    _previewOk = false;
    _marks = QImage();
    _modelEdit->setText(QDir::toNativeSeparators(path));
    _marksLabel->setPixmap(QPixmap());
    _marksLabel->setText("Reading the model...");
    // the file's name is offered as the critter's when it reads as one (an AI model's is a string of hex)
    const QString stem = QFileInfo(path).completeBaseName().replace('_', ' ').simplified();
    if (_nameEdit->text().isEmpty() && QRegularExpression("^[A-Za-z][A-Za-z '-]{1,29}$").match(stem).hasMatch()) {
        _nameEdit->setText(stem);
        scheduleNameCheck();
    }
    setBusy("Reading the model and finding its joints...");
    _runner->run({ "critter-load", path }, [this](const ModToolResult& result) { showLoaded(result); });
}

void MakeCritterDialog::showLoaded(const ModToolResult& result) {
    _busy = false;
    if (!result.ok) {
        _marksLabel->setText("Not read.");
        setInfo(result.error, true);
        updateButtons();
        return;
    }
    _work = result.json.value("work").toString();
    _marks = QImage(result.json.value("marks").toString());
    if (!_marks.isNull()) {
        _marksLabel->setText(QString());
        _marksLabel->setPixmap(QPixmap::fromImage(
            _marks.scaled(MARKS_W, MARKS_H, Qt::KeepAspectRatio, Qt::SmoothTransformation)));
    }
    QString text = result.json.value("rigged").toBool()
        ? QString("Read with its own rig: its own weights are kept.")
        : QString("Read with no rig of its own (%1): it is bound by where each point is.")
              .arg(result.json.value("pose").toString());
    const QString notes = joinLines(result.json.value("notes").toArray());
    if (!notes.isEmpty()) {
        text += "\n" + notes;
    }
    setInfo(text + "\nMaking the preview...");
    updateButtons();
    runPreview();
}

QStringList MakeCritterDialog::previewArguments() const {
    return { _work, "--height", QString::number(_heightSpin->value()), "--sex", _sexCombo->currentData().toString(),
        "--strength", QString::number(_colourSpin->value() / 100.0) };
}

void MakeCritterDialog::runPreview() {
    if (_busy || _work.isEmpty()) {
        return;
    }
    setBusy("Making the preview: the model on the rigging, standing and walking (about two minutes)...");
    _runner->run(QStringList{ "critter-preview" } + previewArguments(),
        [this](const ModToolResult& result) { showPreview(result); });
}

void MakeCritterDialog::showPreview(const ModToolResult& result) {
    _busy = false;
    _previewOk = result.ok;
    if (!result.ok) {
        setInfo("No preview.\n" + result.error, true);
        updateButtons();
        return;
    }
    _sheet = QImage(result.json.value("sheet").toString()); // QImage: no pixmap cache to go stale
    if (!_sheet.isNull()) {
        _sheetLabel->setWordWrap(false); // a word-wrapping label gives a picture no height
        _sheetLabel->setText(QString());
        _sheetLabel->setPixmap(QPixmap::fromImage(_sheet.scaledToWidth(SHEET_W, Qt::FastTransformation)));
    }
    delete _walk;
    _walk = new QMovie(result.json.value("walk").toString(), QByteArray(), this);
    if (_walk->isValid()) {
        const QImage first(_walk->fileName());
        if (!first.isNull()) {
            _walk->setScaledSize(QSize(SHEET_W, first.height() * SHEET_W / std::max(1, first.width())));
        }
        _walkLabel->setMovie(_walk);
        _walk->start();
    }
    setInfo(QString("The preview is %1 px tall. Make Critter builds every animation the same way.")
                .arg(_heightSpin->value()));
    updateButtons();
}

void MakeCritterDialog::scheduleNameCheck() {
    _nameOk = false;
    updateButtons();
    _nameTimer->start();
}

void MakeCritterDialog::checkName() {
    _runner->run({ "critter-name", "--name", _nameEdit->text().trimmed(), "--base", _baseEdit->text(), "--sex",
                     _sexCombo->currentData().toString() },
        [this](const ModToolResult& result) {
            if (!result.ok) {
                _problemLabel->setText(result.error);
                _nameOk = false;
                updateButtons();
                return;
            }
            if (_baseEdit->text().isEmpty()) {
                _baseEdit->setText(result.json.value("base").toString());
            }
            QStringList problems;
            for (const char* key : { "problem", "name_problem" }) {
                const QString problem = result.json.value(key).toString();
                if (!problem.isEmpty()) {
                    problems << problem;
                }
            }
            _problemLabel->setText(problems.join(' '));
            _nameOk = problems.isEmpty() && !_nameEdit->text().trimmed().isEmpty() && !_baseEdit->text().isEmpty();
            updateButtons();
        });
}

QStringList MakeCritterDialog::makeArguments() const {
    return { _work, _baseEdit->text(), _nameEdit->text().trimmed(), "--height", QString::number(_heightSpin->value()),
        "--sex", _sexCombo->currentData().toString(), "--strength", QString::number(_colourSpin->value() / 100.0) };
}

void MakeCritterDialog::updateButtons() {
    _chooseButton->setEnabled(!_busy);
    _previewButton->setEnabled(!_busy && !_work.isEmpty());
    const bool ready = !_busy && _previewOk && _nameOk;
    _makeButton->setEnabled(ready);
    QString why;
    if (!_busy && !_work.isEmpty()) {
        if (!_previewOk) {
            why = "Still needed: a preview with these settings";
        } else if (!_nameOk) {
            why = "Still needed: a name and a free sprite name";
        }
    }
    _makeButton->setToolTip(why);
}

void MakeCritterDialog::make() {
    if (!_makeButton->isEnabled()) {
        return;
    }
    QString error;
    if (!_runner->startInConsole(QStringList{ "critter-make" } + makeArguments(), &error)) {
        QtDialogs::showWarning(this, "Make Critter", error);
        return;
    }
    ++_started;
    _infoLabel->setStyleSheet(ui::theme::styles::statusSuccess());
    _infoLabel->setText(QString("Building %1 (%2) in its own window: about half an hour. When it says FINISHED, "
                                "Tools > Apply New Art puts it in the game and the critter palette.")
                            .arg(_nameEdit->text().trimmed(), _baseEdit->text()));
    _nameEdit->clear();
    _baseEdit->clear();
    _baseEdited = false;
    _nameOk = false;
    updateButtons();
}

} // namespace geck
