#include "CritterArtDialog.h"

#include "ui/QtDialogs.h"
#include "ui/assets/ModToolsRunner.h"
#include "ui/dialogs/SoundPlayback.h"
#include "ui/theme/ThemeManager.h"

#include <QCheckBox>
#include <QComboBox>
#include <QCompleter>
#include <QDesktopServices>
#include <QDialogButtonBox>
#include <QDir>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QImage>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QMouseEvent>
#include <QPixmap>
#include <QPushButton>
#include <QSpinBox>
#include <QTabWidget>
#include <QTreeWidget>
#include <QUrl>
#include <QVBoxLayout>

namespace geck {

using namespace ui::constants;

namespace {

    constexpr int PICTURE_SCALE = 2; ///< the picture is shown twice its size, as critter_art.py writes it
    constexpr int PICTURE_W = 170 * PICTURE_SCALE;
    constexpr int PICTURE_H = 225 * PICTURE_SCALE;
    constexpr int CODE_ROLE = Qt::UserRole;

    QString whereFrom(const QString& from) {
        if (from == "mod") {
            return "this mod";
        }
        if (from == "game") {
            return "the game";
        }
        return from == "person" ? QString("Fallout 2's people") : QString("none: silent");
    }

    QLabel* hintLabel(const QString& text) {
        auto* label = new QLabel(text);
        label->setWordWrap(true);
        return label;
    }

} // namespace

CritterArtDialog::CritterArtDialog(ModToolsRunner* runner, const QString& sprite, int fid, QWidget* parent)
    : QDialog(parent)
    , _runner(runner) {
    setWindowTitle("Critter Sounds, Aimed Shot and Sprites");
    setModal(true);
    setupUI();
    if (!sprite.isEmpty()) {
        open({ "--sprite", sprite });
    } else {
        open({ "--fid", QString::number(fid) });
    }
}

void CritterArtDialog::setupUI() {
    auto* main = new QVBoxLayout(this);
    main->setContentsMargins(SPACING_LOOSE, SPACING_LOOSE, SPACING_LOOSE, SPACING_LOOSE);
    main->setSpacing(SPACING_LOOSE);

    auto* top = new QHBoxLayout();
    top->addWidget(new QLabel("Critter's sprite:"));
    _spriteCombo = new QComboBox();
    _spriteCombo->setObjectName("spriteCombo");
    _spriteCombo->setEditable(true);
    _spriteCombo->setInsertPolicy(QComboBox::NoInsert);
    _spriteCombo->setMinimumWidth(140);
    _spriteCombo->setToolTip("The sprite's name, as the game's list has it: maddog is Fallout 2's dog. Type a few letters "
                             "to find one.");
    top->addWidget(_spriteCombo);
    _openButton = new QPushButton("Open");
    _openButton->setObjectName("openButton");
    connect(_openButton, &QPushButton::clicked, this,
        [this]() { open({ "--sprite", _spriteCombo->currentText().trimmed().toLower() }); });
    connect(_spriteCombo, &QComboBox::activated, this,
        [this]() { open({ "--sprite", _spriteCombo->currentText().trimmed().toLower() }); });
    top->addWidget(_openButton);
    top->addStretch();
    main->addLayout(top);

    _tabs = new QTabWidget();
    _tabs->setObjectName("artTabs");
    _tabs->addTab(makeSoundsTab(), "Sounds");
    _tabs->addTab(makeAimedTab(), "Aimed Shot");
    _tabs->addTab(makeSheetTab(), "Sprite Sheet");
    main->addWidget(_tabs, 1);

    _infoLabel = new QLabel();
    _infoLabel->setObjectName("infoLabel");
    _infoLabel->setWordWrap(true);
    main->addWidget(_infoLabel);

    auto* buttons = new QDialogButtonBox(QDialogButtonBox::Close);
    connect(buttons, &QDialogButtonBox::rejected, this, &QDialog::reject);
    main->addWidget(buttons);
    for (QPushButton* button : findChildren<QPushButton*>()) {
        button->setAutoDefault(false); // Enter in the name's box opens the critter, and presses nothing else
    }
    connect(_spriteCombo->lineEdit(), &QLineEdit::returnPressed, _openButton, &QPushButton::click);
    resize(760, 700);
}

QWidget* CritterArtDialog::makeSoundsTab() {
    auto* tab = new QWidget();
    auto* layout = new QVBoxLayout(tab);
    layout->addWidget(hintLabel("When the game plays a sound of this critter's, and where that sound comes from. A sprite "
                                "with a new name is silent until it has sounds: take them all from a critter like it, "
                                "then put in recordings of your own for any moment."));
    auto* like = new QHBoxLayout();
    like->addWidget(new QLabel("Sound like:"));
    _likeCombo = new QComboBox();
    _likeCombo->setObjectName("likeCombo");
    _likeCombo->setMinimumWidth(220);
    like->addWidget(_likeCombo);
    _likeAll = new QCheckBox("Replace those it has from this mod too");
    _likeAll->setObjectName("likeAll");
    like->addWidget(_likeAll);
    _likeButton = new QPushButton("Use These Sounds");
    _likeButton->setObjectName("likeButton");
    connect(_likeButton, &QPushButton::clicked, this, &CritterArtDialog::soundsLike);
    like->addWidget(_likeButton);
    like->addStretch();
    layout->addLayout(like);
    _soundsNote = hintLabel(QString());
    _soundsNote->setObjectName("soundsNote");
    _soundsNote->hide();
    layout->addWidget(_soundsNote);

    _sounds = new QTreeWidget();
    _sounds->setObjectName("soundList");
    _sounds->setRootIsDecorated(false);
    _sounds->setAlternatingRowColors(true);
    _sounds->setHeaderLabels({ "When", "Sound from", "Seconds" });
    _sounds->header()->setSectionResizeMode(0, QHeaderView::Stretch);
    _sounds->header()->setSectionResizeMode(1, QHeaderView::ResizeToContents);
    _sounds->header()->setStretchLastSection(false);
    connect(_sounds, &QTreeWidget::itemSelectionChanged, this, &CritterArtDialog::updateButtons);
    connect(_sounds, &QTreeWidget::itemDoubleClicked, this, &CritterArtDialog::playSound);
    layout->addWidget(_sounds, 1);

    auto* row = new QHBoxLayout();
    _playButton = new QPushButton("Play");
    _playButton->setObjectName("playButton");
    connect(_playButton, &QPushButton::clicked, this, &CritterArtDialog::playSound);
    row->addWidget(_playButton);
    _addButton = new QPushButton("Use a Recording...");
    _addButton->setObjectName("addSoundButton");
    _addButton->setToolTip("A recording for this moment: .wav, .mp3, .ogg, .flac or .acm, made into the game's own kind");
    connect(_addButton, &QPushButton::clicked, this, &CritterArtDialog::addSound);
    row->addWidget(_addButton);
    _takeButton = new QPushButton("Take It Away");
    _takeButton->setObjectName("takeSoundButton");
    _takeButton->setToolTip("Take this mod's own sound for this moment away: the game's own plays again, where it has one");
    connect(_takeButton, &QPushButton::clicked, this, &CritterArtDialog::takeSound);
    row->addWidget(_takeButton);
    row->addStretch();
    layout->addLayout(row);
    return tab;
}

QWidget* CritterArtDialog::makeAimedTab() {
    auto* tab = new QWidget();
    auto* layout = new QHBoxLayout(tab);
    _picture = new QLabel();
    _picture->setObjectName("aimedPicture");
    _picture->setFixedSize(PICTURE_W, PICTURE_H);
    _picture->setStyleSheet("QLabel { background: #000; }");
    _picture->installEventFilter(this);
    layout->addWidget(_picture, 0, Qt::AlignTop);

    auto* side = new QVBoxLayout();
    side->addWidget(hintLabel("The green picture in the game's aimed shot window, where the player picks the part of the "
                              "body to aim at. Some builds of the game crash when a critter without one is aimed at."));
    _pictureLabel = hintLabel(QString());
    _pictureLabel->setObjectName("pictureLabel");
    side->addWidget(_pictureLabel);
    _fallout2Button = new QPushButton("Fallout 2's Own Person");
    _fallout2Button->setObjectName("fallout2Button");
    _fallout2Button->setToolTip("For people, power armour and super mutants: the picture of a man Fallout 2 itself uses");
    connect(_fallout2Button, &QPushButton::clicked, this, [this]() {
        change("Taking Fallout 2's own picture...", { "art-aimed", _sprite, "--fallout2" }, "It has Fallout 2's own picture of a person.");
    });
    side->addWidget(_fallout2Button);
    _drawButton = new QPushButton("Draw It from the Sprite");
    _drawButton->setObjectName("drawButton");
    _drawButton->setToolTip("For creatures: a green wireframe drawn from the way it stands, with a line to each part");
    connect(_drawButton, &QPushButton::clicked, this, [this]() {
        _spots = {};
        change("Drawing it...", { "art-aimed", _sprite }, "Drawn from its sprite. If a line ends in the wrong place, pick the "
                                                          "part and click where it should end.");
    });
    side->addWidget(_drawButton);
    _pictureButton = new QPushButton("Use a Picture...");
    _pictureButton->setObjectName("pictureButton");
    _pictureButton->setToolTip("A picture of your own, 170 by 225 pixels, put into the window's greens");
    connect(_pictureButton, &QPushButton::clicked, this, &CritterArtDialog::choosePicture);
    side->addWidget(_pictureButton);
    _removeButton = new QPushButton("Take It Away");
    _removeButton->setObjectName("removePictureButton");
    _removeButton->setToolTip("Take this mod's own picture of it away");
    connect(_removeButton, &QPushButton::clicked, this, [this]() {
        _spots = {};
        change("Taking it away...", { "art-aimed", _sprite, "--remove" }, "This mod's own picture of it is gone.");
    });
    side->addWidget(_removeButton);

    auto* lines = new QGroupBox("Where the lines end");
    auto* linesLayout = new QVBoxLayout(lines);
    linesLayout->addWidget(hintLabel("Pick a part, then click the picture where its line should end. Only for a picture drawn "
                                     "from the sprite."));
    _partCombo = new QComboBox();
    _partCombo->setObjectName("partCombo");
    for (const char* part : { "head", "eyes", "right arm", "right leg", "torso", "groin", "left arm", "left leg" }) {
        QString shown = part;
        shown[0] = shown.at(0).toUpper();
        _partCombo->addItem(shown, part);
    }
    linesLayout->addWidget(_partCombo);
    side->addWidget(lines);
    side->addStretch();
    layout->addLayout(side, 1);
    return tab;
}

QWidget* CritterArtDialog::makeSheetTab() {
    auto* tab = new QWidget();
    auto* layout = new QVBoxLayout(tab);
    layout->addWidget(hintLabel("Its animations as .png files with a clear background. Beside each is a small .json file with "
                                "the size of a cell, where the ground is in it and the frames a second."));
    _animations = new QListWidget();
    _animations->setObjectName("animationList");
    layout->addWidget(_animations, 1);
    auto* pick = new QHBoxLayout();
    const auto addPick = [this, pick](const QString& text, Qt::CheckState state) {
        auto* button = new QPushButton(text);
        connect(button, &QPushButton::clicked, this, [this, state]() {
            for (int i = 0; i < _animations->count(); ++i) {
                _animations->item(i)->setCheckState(state);
            }
        });
        pick->addWidget(button);
    };
    addPick("All", Qt::Checked);
    addPick("None", Qt::Unchecked);
    pick->addStretch();
    layout->addLayout(pick);

    auto* row = new QHBoxLayout();
    row->addWidget(new QLabel("A sheet for each:"));
    _byCombo = new QComboBox();
    _byCombo->setObjectName("byCombo");
    _byCombo->addItem("animation, a row for each facing", "animation");
    _byCombo->addItem("facing, a row for each animation", "facing");
    row->addWidget(_byCombo);
    row->addWidget(new QLabel("Size:"));
    _scaleSpin = new QSpinBox();
    _scaleSpin->setObjectName("scaleSpin");
    _scaleSpin->setRange(1, 8);
    _scaleSpin->setSuffix("x");
    _scaleSpin->setToolTip("1x is the sprite's own size; larger keeps its pixels square and sharp");
    row->addWidget(_scaleSpin);
    _movingCheck = new QCheckBox("Walks move forward");
    _movingCheck->setObjectName("movingCheck");
    _movingCheck->setToolTip("Off: a walk is drawn in place, as other engines want it. On: it moves across each cell as the "
                             "game moves it.");
    row->addWidget(_movingCheck);
    row->addStretch();
    layout->addLayout(row);

    auto* out = new QHBoxLayout();
    _exportButton = new QPushButton("Export...");
    _exportButton->setObjectName("exportButton");
    connect(_exportButton, &QPushButton::clicked, this, &CritterArtDialog::exportSheets);
    out->addWidget(_exportButton);
    _folderButton = new QPushButton("Open the Folder");
    _folderButton->setObjectName("folderButton");
    connect(_folderButton, &QPushButton::clicked, this,
        [this]() { QDesktopServices::openUrl(QUrl::fromLocalFile(_sheetFolder)); });
    out->addWidget(_folderButton);
    out->addStretch();
    layout->addLayout(out);
    connect(_animations, &QListWidget::itemChanged, this, &CritterArtDialog::updateButtons);
    return tab;
}

void CritterArtDialog::setInfo(const QString& text, bool error) {
    _infoLabel->setStyleSheet(error ? ui::theme::styles::statusError() : ui::theme::styles::statusInfo());
    _infoLabel->setText(text);
}

void CritterArtDialog::run(const QString& text, const QStringList& args, std::function<void(const QJsonObject&)> done) {
    if (_busy) {
        return;
    }
    _busy = true;
    setInfo(text);
    updateButtons();
    _runner->run(args, [this, done = std::move(done)](const ModToolResult& result) {
        _busy = false;
        if (!result.ok) {
            setInfo(result.error, true);
        } else {
            setInfo(QString());
            done(result.json);
        }
        updateButtons();
    });
}

void CritterArtDialog::open(const QStringList& which) {
    run("Reading the critter...", QStringList{ "art-open" } + which, [this](const QJsonObject& all) {
        if (all.value("sprite").toString() != _sprite) {
            _spots = {}; // another critter's
        }
        showCritter(all);
    });
}

void CritterArtDialog::change(const QString& text, const QStringList& args, const QString& after) {
    run(text, args, [this, after](const QJsonObject& result) {
        ++_changes;
        if (result.contains("spots")) {
            _spots = result.value("spots").toObject();
        }
        const QString kept = after + " Tools > Apply New Art puts it in the game.";
        run("Reading the critter again...", { "art-open", "--sprite", _sprite }, [this, kept](const QJsonObject& all) {
            showCritter(all);
            setInfo(kept);
        });
    });
}

void CritterArtDialog::showCritter(const QJsonObject& all) {
    const bool another = _sprite != all.value("sprite").toString();
    _sprite = all.value("sprite").toString();
    if (_spriteCombo->count() == 0) {
        for (const auto& name : all.value("sprites").toArray()) {
            _spriteCombo->addItem(name.toString());
        }
        _spriteCombo->completer()->setFilterMode(Qt::MatchContains);
        _spriteCombo->completer()->setCompletionMode(QCompleter::PopupCompletion);
    }
    _spriteCombo->setCurrentIndex(_spriteCombo->findText(_sprite));
    _spriteCombo->setEditText(_sprite);

    const QString picked = selectedMoment();
    _sounds->clear();
    for (const auto& entry : all.value("moments").toArray()) {
        const QJsonObject m = entry.toObject();
        const double seconds = m.value("seconds").toDouble();
        auto* item = new QTreeWidgetItem(_sounds, { m.value("label").toString(), whereFrom(m.value("from").toString()),
                                                      seconds > 0 ? QString::number(seconds, 'f', 1) : QString() });
        item->setData(0, CODE_ROLE, m.value("code").toString());
        item->setData(1, CODE_ROLE, m.value("from").toString());
        if (m.value("code").toString() == picked) {
            _sounds->setCurrentItem(item);
        }
    }
    const QString note = all.value("sounds_note").toString(); // no Fallout 2 with its sounds was found
    _soundsNote->setText(note);
    _soundsNote->setVisible(!note.isEmpty());
    const QString liked = _likeCombo->currentData().toString();
    _likeCombo->clear();
    for (const auto& entry : all.value("with_sounds").toArray()) {
        const QJsonObject s = entry.toObject();
        const QString name = s.value("sprite").toString();
        const QString label = s.value("label").toString();
        _likeCombo->addItem(QString("%1 (%2 sounds)").arg(label.isEmpty() ? name : label).arg(s.value("sounds").toInt()), name);
    }
    _likeCombo->setCurrentIndex(std::max(0, _likeCombo->findData(liked)));

    if (another) {
        _animations->clear();
        for (const auto& entry : all.value("animations").toArray()) {
            const QJsonObject a = entry.toObject();
            const QString code = a.value("code").toString();
            auto* item = new QListWidgetItem(QString("%1  %2").arg(code, a.value("label").toString()), _animations);
            item->setFlags(item->flags() | Qt::ItemIsUserCheckable);
            item->setData(CODE_ROLE, code);
            item->setCheckState(Qt::Checked);
        }
    }
    showPicture(all.value("aimed").toObject());
    updateButtons();
}

void CritterArtDialog::showPicture(const QJsonObject& aimed) {
    const QImage image(aimed.value("picture").toString()); // QImage: no pixmap cache to go stale
    _picture->setPixmap(image.isNull() ? QPixmap() : QPixmap::fromImage(image));
    _ownPicture = aimed.value("mods").toBool();
    _pictureLabel->setText(_ownPicture ? QString("<b>%1</b> has this one from this mod.").arg(_sprite)
            : aimed.value("own").toBool()
            ? QString("<b>%1</b> has this one from the game.").arg(_sprite)
            : QString("<b>%1 has none of its own.</b> Fallout 2 crashes when it is aimed at: give it one here.").arg(_sprite));
}

QString CritterArtDialog::selectedMoment() const {
    const auto items = _sounds->selectedItems();
    return items.isEmpty() ? QString() : items.front()->data(0, CODE_ROLE).toString();
}

void CritterArtDialog::playSound() {
    const QString code = selectedMoment();
    if (code.isEmpty() || _sounds->selectedItems().front()->data(1, CODE_ROLE).toString().isEmpty()) {
        return;
    }
    run("Reading the sound...", { "art-play", _sprite, code },
        [](const QJsonObject& result) { sound::play(result.value("wav").toString()); });
}

void CritterArtDialog::addSound() {
    const QString path = QtDialogs::openFile(this, "Choose a Recording",
        "Recordings (*.wav *.mp3 *.ogg *.flac *.acm);;All Files (*.*)");
    if (!path.isEmpty()) {
        change("Making it into the game's kind of sound...", { "art-sound", _sprite, selectedMoment(), path },
            "It has your recording.");
    }
}

void CritterArtDialog::takeSound() {
    change("Taking it away...", { "art-silence", _sprite, selectedMoment() }, "This mod's sound for it is gone.");
}

void CritterArtDialog::soundsLike() {
    QStringList args{ "art-like", _sprite, _likeCombo->currentData().toString() };
    if (_likeAll->isChecked()) {
        args << "--all";
    }
    change("Copying the sounds...", args, QString("It sounds like %1.").arg(_likeCombo->currentText().section(" (", 0, 0)));
}

void CritterArtDialog::choosePicture() {
    const QString path = QtDialogs::openFile(this, "Choose a Picture", "Pictures (*.png *.bmp *.jpg *.gif);;All Files (*.*)");
    if (!path.isEmpty()) {
        _spots = {};
        change("Putting it into the window's greens...", { "art-aimed", _sprite, "--picture", path }, "It has your picture.");
    }
}

QString CritterArtDialog::spotsArgument() const {
    return QString::fromUtf8(QJsonDocument(_spots).toJson(QJsonDocument::Compact));
}

void CritterArtDialog::moveLine(const QPoint& at) {
    if (_busy || _spots.isEmpty()) {
        return;
    }
    _spots.insert(_partCombo->currentData().toString(), QJsonArray{ at.x() / PICTURE_SCALE, at.y() / PICTURE_SCALE });
    change("Drawing it again...", { "art-aimed", _sprite, "--spots", spotsArgument() },
        QString("The line to its %1 ends there now.").arg(_partCombo->currentData().toString()));
}

bool CritterArtDialog::eventFilter(QObject* watched, QEvent* event) {
    if (watched == _picture && event->type() == QEvent::MouseButtonPress) {
        const auto* mouse = static_cast<QMouseEvent*>(event);
        if (mouse->button() == Qt::LeftButton) {
            moveLine(mouse->position().toPoint());
            return true;
        }
    }
    return QDialog::eventFilter(watched, event);
}

QStringList CritterArtDialog::sheetArguments(const QString& folder) const {
    QStringList codes;
    for (int i = 0; i < _animations->count(); ++i) {
        if (_animations->item(i)->checkState() == Qt::Checked) {
            codes << _animations->item(i)->data(CODE_ROLE).toString();
        }
    }
    QStringList args{ "art-sheet", _sprite, folder, "--by", _byCombo->currentData().toString(), "--scale",
        QString::number(_scaleSpin->value()) };
    if (codes.size() < _animations->count()) {
        args << "--codes" << codes.join(',');
    }
    if (_movingCheck->isChecked()) {
        args << "--moving";
    }
    return args;
}

void CritterArtDialog::exportSheets() {
    const QString folder = QtDialogs::selectDirectory(this, "Where the Sprite Sheets Go");
    if (folder.isEmpty()) {
        return;
    }
    run("Writing the sprite sheets...", sheetArguments(folder), [this](const QJsonObject& result) {
        _sheetFolder = result.value("folder").toString();
        setInfo(QString("%1 sprite sheet(s) in %2").arg(result.value("count").toInt()).arg(QDir::toNativeSeparators(_sheetFolder)));
    });
}

void CritterArtDialog::updateButtons() {
    const bool ready = !_busy && !_sprite.isEmpty();
    const auto picked = _sounds->selectedItems();
    const QString from = picked.isEmpty() ? QString() : picked.front()->data(1, CODE_ROLE).toString();
    _openButton->setEnabled(!_busy);
    _spriteCombo->setEnabled(!_busy);
    _playButton->setEnabled(ready && !from.isEmpty());
    _addButton->setEnabled(ready && !picked.isEmpty());
    _takeButton->setEnabled(ready && from == "mod");
    _likeButton->setEnabled(ready && _likeCombo->count() > 0);
    for (QPushButton* button : { _fallout2Button, _drawButton, _pictureButton }) {
        button->setEnabled(ready);
    }
    _removeButton->setEnabled(ready && _ownPicture);
    _partCombo->setEnabled(ready && !_spots.isEmpty());
    bool any = false;
    for (int i = 0; i < _animations->count() && !any; ++i) {
        any = _animations->item(i)->checkState() == Qt::Checked;
    }
    _exportButton->setEnabled(ready && any);
    _folderButton->setEnabled(!_sheetFolder.isEmpty());
}

} // namespace geck
