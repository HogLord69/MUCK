#include "TownLabelDialog.h"

#include "resource/GameResources.h"
#include "ui/QtDialogs.h"
#include "ui/theme/ThemeManager.h"

#include <QCheckBox>
#include <QComboBox>
#include <QDialogButtonBox>
#include <QDir>
#include <QFile>
#include <QFileDialog>
#include <QFileInfo>
#include <QFormLayout>
#include <QGridLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QLabel>
#include <QLineEdit>
#include <QPainter>
#include <QPixmap>
#include <QPushButton>
#include <QRegularExpressionValidator>
#include <QSpinBox>
#include <QVBoxLayout>

#include <algorithm>
#include <set>

namespace geck {

namespace {

    constexpr int PREVIEW_SCALE = 5;
    constexpr int LIST_SCALE = 3;
    /// Fallout 2's own labels the new one is shown between, as in the town list.
    const char* const LIST_NEIGHBOURS[] = { "wm_arroy", "wm_klam", "wm_reno", "wm_vltct" };

    QString title(const std::string& donor) {
        for (const auto& d : townlabel::donors()) {
            if (donor == d.name) {
                return QString::fromLatin1(d.title);
            }
        }
        return QString::fromStdString(donor);
    }

} // namespace

TownLabelDialog::TownLabelDialog(resource::GameResources& resources, std::filesystem::path modRoot, QWidget* parent)
    : QDialog(parent)
    , _resources(resources)
    , _modRoot(std::move(modRoot)) {
    setWindowTitle("Make Town Label");
    try {
        _letters = std::make_unique<townlabel::Letters>(townlabel::loadSource(_resources));
    } catch (const std::exception& e) {
        _problem = QString::fromStdString(e.what());
    }
    setupUI();
    if (ready()) {
        redraw();
    }
}

TownLabelDialog::~TownLabelDialog() = default;

QString TownLabelDialog::suggestedName(const QString& words) {
    QString name;
    for (const QChar c : words.toLower()) {
        if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) {
            name += c;
        }
        if (name.size() == 5) {
            break;
        }
    }
    return "wm_" + name;
}

QString TownLabelDialog::defaultFolder() const {
    std::error_code ec;
    if (!_modRoot.empty() && std::filesystem::is_directory(_modRoot / "mod", ec)) {
        return QDir::cleanPath(QString::fromStdU16String((_modRoot / "mod" / "data" / "art" / "intrface").u16string()));
    }
    return QDir::homePath();
}

void TownLabelDialog::setupUI() {
    auto* outer = new QVBoxLayout(this);
    outer->setSpacing(ui::theme::spacing::LOOSE);

    if (!ready()) {
        auto* why = new QLabel(
            "The town list labels are made from Fallout 2's own, read from the game M.U.C.K. has open, and "
            "these couldn't be read:\n\n"
                + _problem + "\n\nAdd your Fallout 2 folder in File > Preferences.",
            this);
        why->setWordWrap(true);
        outer->addWidget(why);
        auto* buttons = new QDialogButtonBox(QDialogButtonBox::Close, this);
        connect(buttons, &QDialogButtonBox::rejected, this, &QDialog::reject);
        outer->addWidget(buttons);
        return;
    }

    auto* intro = new QLabel(
        "The world map lists the places the player knows down its right side, each as an 82 by 18 label. "
        "Type a place's name: it is set in letters cut from Fallout 2's own labels, on Fallout 2's own plate.",
        this);
    intro->setWordWrap(true);
    outer->addWidget(intro);

    auto* columns = new QHBoxLayout();
    columns->setSpacing(ui::theme::spacing::LOOSE);
    outer->addLayout(columns, 1);

    // --- left: what it says and how it is set
    auto* left = new QVBoxLayout();
    columns->addLayout(left);
    auto* form = new QFormLayout();
    left->addLayout(form);

    _wordsEdit = new QLineEdit(this);
    _wordsEdit->setObjectName("words");
    _wordsEdit->setPlaceholderText("SAN ANTONIO");
    form->addRow("Words:", _wordsEdit);

    _fileEdit = new QLineEdit(this);
    _fileEdit->setObjectName("file");
    _fileEdit->setValidator(new QRegularExpressionValidator(QRegularExpression("[A-Za-z0-9_]{1,8}"), _fileEdit));
    _fileEdit->setToolTip("The file in art/intrface: eight letters at most, before .frm (Fallout 2's are wm_ and five)");
    form->addRow("File:", _fileEdit);

    _sizeCombo = new QComboBox(this);
    _sizeCombo->setObjectName("size");
    _sizeCombo->addItem("Automatic: the largest that fits", QString());
    _sizeCombo->addItem("Big, as GECKO and MODOC", "big");
    _sizeCombo->addItem("Middle, as ARROYO and NEW RENO", "middle");
    _sizeCombo->addItem("Small, as VAULT CITY and SAN FRANCISCO", "small");
    _sizeCombo->addItem("Narrow, as BROKEN HILLS", "narrow");
    form->addRow("Letters:", _sizeCombo);

    for (std::size_t i = 0; i < _firstCombos.size(); ++i) {
        auto* combo = new QComboBox(this);
        combo->setObjectName(QString("first%1").arg(i + 1));
        combo->addItem("-", QString());
        for (const auto& d : townlabel::donors()) {
            if (_letters->has(d.name)) {
                combo->addItem(QString("%1 (%2)").arg(QString::fromLatin1(d.title), QString::fromStdString(townlabel::sizeOf(d.name))),
                    QString::fromLatin1(d.name));
            }
        }
        _firstCombos[i] = combo;
        form->addRow(i == 0 ? "First from:" : (i == 1 ? "Then from:" : "And then:"), combo);
    }

    _gapSpin = new QSpinBox(this);
    _gapSpin->setObjectName("gap");
    _gapSpin->setRange(0, 8);
    _gapSpin->setSpecialValueText("Auto");
    _gapSpin->setSuffix(" px");
    _gapSpin->setToolTip("Between letters; made smaller when the words don't fit");
    form->addRow("Letter gap:", _gapSpin);

    _spaceSpin = new QSpinBox(this);
    _spaceSpin->setObjectName("space");
    _spaceSpin->setRange(3, 10);
    _spaceSpin->setValue(5);
    _spaceSpin->setSuffix(" px");
    form->addRow("Word space:", _spaceSpin);

    _tiltSpin = new QSpinBox(this);
    _tiltSpin->setObjectName("tilt");
    _tiltSpin->setRange(-4, 4);
    _tiltSpin->setSuffix(" px");
    _tiltSpin->setToolTip("How far the last letter stands below the first (negative: above), as several of "
                          "Fallout 2's labels slope");
    form->addRow("Tilt:", _tiltSpin);

    _flipCheck = new QCheckBox("Mirror the plate", this);
    _flipCheck->setObjectName("flip");
    form->addRow(QString(), _flipCheck);

    auto* letterGroup = new QGroupBox("Letter by letter", this);
    _lettersGrid = new QGridLayout(letterGroup);
    _lettersGrid->setSpacing(ui::theme::spacing::TIGHT);
    _lettersBox = letterGroup;
    left->addWidget(letterGroup);
    left->addStretch();

    // --- right: the label, large and in the town list
    auto* right = new QVBoxLayout();
    columns->addLayout(right, 1);
    right->addWidget(new QLabel("The label:", this));
    _previewLabel = new QLabel(this);
    _previewLabel->setObjectName("preview");
    _previewLabel->setFixedSize(townlabel::WIDTH * PREVIEW_SCALE, townlabel::HEIGHT * PREVIEW_SCALE);
    right->addWidget(_previewLabel);
    right->addSpacing(ui::theme::spacing::NORMAL);
    right->addWidget(new QLabel("In the town list, between Fallout 2's own:", this));
    _listLabel = new QLabel(this);
    right->addWidget(_listLabel);
    right->addStretch();

    _statusLabel = new QLabel(this);
    _statusLabel->setObjectName("status");
    _statusLabel->setWordWrap(true);
    outer->addWidget(_statusLabel);

    auto* buttons = new QDialogButtonBox(this);
    _saveButton = buttons->addButton("Save Label...", QDialogButtonBox::AcceptRole);
    _saveButton->setObjectName("save");
    buttons->addButton(QDialogButtonBox::Close);
    connect(_saveButton, &QPushButton::clicked, this, &TownLabelDialog::save);
    connect(buttons, &QDialogButtonBox::rejected, this, &QDialog::reject);
    outer->addWidget(buttons);

    connect(_wordsEdit, &QLineEdit::textChanged, this, &TownLabelDialog::wordsChanged);
    connect(_fileEdit, &QLineEdit::textEdited, this, [this] {
        _fileEdited = true;
        redraw();
    });
    connect(_sizeCombo, &QComboBox::currentIndexChanged, this, &TownLabelDialog::redraw);
    for (auto* combo : _firstCombos) {
        connect(combo, &QComboBox::currentIndexChanged, this, &TownLabelDialog::redraw);
    }
    connect(_gapSpin, &QSpinBox::valueChanged, this, &TownLabelDialog::redraw);
    connect(_spaceSpin, &QSpinBox::valueChanged, this, &TownLabelDialog::redraw);
    connect(_tiltSpin, &QSpinBox::valueChanged, this, &TownLabelDialog::redraw);
    connect(_flipCheck, &QCheckBox::toggled, this, &TownLabelDialog::redraw);
}

void TownLabelDialog::wordsChanged() {
    if (!_fileEdited) {
        _fileEdit->setText(suggestedName(_wordsEdit->text()));
    }
    rebuildLetterChoices();
    redraw();
}

void TownLabelDialog::rebuildLetterChoices() {
    // keep the choices already made for letters the words still have
    std::map<char, QString> chosen;
    for (const auto& [ch, combo] : _letterCombos) {
        chosen[ch] = combo->currentData().toString();
        delete combo;
    }
    for (auto& [ch, caption] : _letterCaptions) {
        delete caption;
    }
    _letterCombos.clear();
    _letterCaptions.clear();

    std::set<char> seen;
    int n = 0;
    for (const QChar qc : _wordsEdit->text().toUpper()) {
        const char ch = qc.toLatin1();
        if (ch == ' ' || ch == 0 || !seen.insert(ch).second) {
            continue;
        }
        auto* combo = new QComboBox(_lettersBox);
        combo->setObjectName(QString("letter_%1").arg(QChar(ch)));
        combo->addItem("Auto", QString());
        for (const auto& d : townlabel::donors()) {
            const auto& have = _letters->of(d.name);
            if (have.count(ch) || townlabel::madeFrom(ch, have)) {
                combo->addItem(QString::fromLatin1(d.title), QString::fromLatin1(d.name));
            }
        }
        if (const auto it = chosen.find(ch); it != chosen.end()) {
            combo->setCurrentIndex(std::max(0, combo->findData(it->second)));
        }
        auto* caption = new QLabel(QString("%1:").arg(QChar(ch)), _lettersBox);
        _letterCaptions[ch] = caption;
        _lettersGrid->addWidget(caption, n / 3, (n % 3) * 2);
        _lettersGrid->addWidget(combo, n / 3, (n % 3) * 2 + 1);
        connect(combo, &QComboBox::currentIndexChanged, this, &TownLabelDialog::redraw);
        _letterCombos[ch] = combo;
        ++n;
    }
}

QImage TownLabelDialog::image(const std::vector<uint8_t>& pixels) const {
    QImage out(townlabel::WIDTH, townlabel::HEIGHT, QImage::Format_RGB32);
    const auto& rgb = _letters->rgb();
    for (int y = 0; y < townlabel::HEIGHT; ++y) {
        for (int x = 0; x < townlabel::WIDTH; ++x) {
            const auto& c = rgb[pixels[static_cast<std::size_t>(y * townlabel::WIDTH + x)]];
            out.setPixel(x, y, qRgb(c[0], c[1], c[2]));
        }
    }
    return out;
}

void TownLabelDialog::redraw() {
    if (!ready()) {
        return;
    }
    const QString words = _wordsEdit->text().trimmed().toUpper();
    const std::string text = words.toLatin1().toStdString();

    std::vector<std::string> firsts;
    for (auto* combo : _firstCombos) {
        if (const QString d = combo->currentData().toString(); !d.isEmpty()) {
            firsts.push_back(d.toStdString());
        }
    }
    const std::string size = _sizeCombo->currentData().toString().toStdString();
    townlabel::Style style;
    QString problem;
    if (size.empty() && firsts.empty()) {
        if (const auto chosen = townlabel::defaultStyle(*_letters, text)) {
            style = *chosen;
        } else if (!text.empty()) {
            problem = "These words fit none of the middle, small or narrow sizes. Choose a size or the labels to take "
                      "letters from, or shorten them.";
        }
    } else {
        const std::string family = size.empty() ? townlabel::sizeOf(firsts.front()) : size;
        style.donors = firsts;
        const auto& more = townlabel::sizeDonors(family);
        style.donors.insert(style.donors.end(), more.begin(), more.end());
        style.gap = (family == "small" || family == "narrow") ? 2 : 3;
    }
    if (_gapSpin->value() > 0) {
        style.gap = _gapSpin->value();
    }
    style.space = _spaceSpin->value();
    style.tilt = _tiltSpin->value();
    style.flip = _flipCheck->isChecked();
    for (const auto& [ch, combo] : _letterCombos) {
        if (const QString d = combo->currentData().toString(); !d.isEmpty()) {
            style.prefer.emplace_back(ch, d.toStdString());
        }
    }
    _style = style;

    _label = townlabel::Label();
    if (!text.empty() && problem.isEmpty()) {
        _label = townlabel::render(*_letters, text, style);
        if (!_label.ok) {
            problem = QString::fromStdString(_label.error);
        }
    }
    const auto& shown = _label.ok ? _label.pixels : _letters->plate(style.flip);
    const QImage picture = image(shown);
    _previewLabel->setPixmap(QPixmap::fromImage(picture.scaled(
        townlabel::WIDTH * PREVIEW_SCALE, townlabel::HEIGHT * PREVIEW_SCALE, Qt::IgnoreAspectRatio, Qt::FastTransformation)));

    // the town list: Fallout 2's own labels with the new one second
    std::vector<QImage> list;
    for (const char* name : LIST_NEIGHBOURS) {
        if (_letters->has(name)) {
            list.push_back(image(_letters->label(name)));
        }
        if (list.size() == 1) {
            list.push_back(picture);
        }
    }
    const int lw = townlabel::WIDTH * LIST_SCALE, lh = townlabel::HEIGHT * LIST_SCALE, step = lh + LIST_SCALE * 2;
    QImage column(lw, step * static_cast<int>(list.size()), QImage::Format_RGB32);
    column.fill(Qt::black);
    {
        QPainter painter(&column);
        for (std::size_t i = 0; i < list.size(); ++i) {
            painter.drawImage(QRect(0, static_cast<int>(i) * step, lw, lh), list[i]);
        }
    }
    _listLabel->setPixmap(QPixmap::fromImage(column));

    if (!problem.isEmpty()) {
        _statusLabel->setStyleSheet(QString("color: %1").arg(ui::theme::colors::STATUS_ERROR));
        _statusLabel->setText(problem);
    } else if (_label.ok) {
        std::vector<std::string> used;
        for (const char ch : text) {
            if (ch == ' ') {
                continue;
            }
            if (const auto g = townlabel::letterFor(ch, style, *_letters);
                g && std::find(used.begin(), used.end(), g->donor) == used.end()) {
                used.push_back(g->donor);
            }
        }
        QStringList from;
        for (const auto& d : used) {
            from << title(d);
        }
        _statusLabel->setStyleSheet(QString());
        _statusLabel->setText(QString("Letters from %1. Gap %2 px, word space %3 px%4.")
                                  .arg(from.join(", "))
                                  .arg(_label.gap)
                                  .arg(_label.space)
                                  .arg(_label.gap < style.gap || _label.space < style.space ? " (made smaller to fit)" : ""));
    } else {
        _statusLabel->setStyleSheet(QString());
        _statusLabel->setText("Type the place's name.");
    }
    _saveButton->setEnabled(_label.ok && _fileEdit->hasAcceptableInput());
}

bool TownLabelDialog::saveTo(const QString& path, QString* error) const {
    if (!_label.ok) {
        if (error) {
            *error = "There is no label to save: " + QString::fromStdString(_label.error);
        }
        return false;
    }
    QDir().mkpath(QFileInfo(path).absolutePath());
    QFile file(path);
    const auto bytes = townlabel::frmBytes(_label.pixels);
    if (!file.open(QIODevice::WriteOnly)
        || file.write(reinterpret_cast<const char*>(bytes.data()), static_cast<qint64>(bytes.size()))
            != static_cast<qint64>(bytes.size())) {
        if (error) {
            *error = "Couldn't write " + QDir::toNativeSeparators(path) + ": " + file.errorString();
        }
        return false;
    }
    return true;
}

void TownLabelDialog::save() {
    const QString name = _fileEdit->text().toLower() + ".frm";
    const QString path = QFileDialog::getSaveFileName(
        this, "Save Town Label", QDir(defaultFolder()).filePath(name), "Fallout art (*.frm)");
    if (path.isEmpty()) {
        return;
    }
    QString error;
    if (!saveTo(path, &error)) {
        QtDialogs::showWarning(this, "Make Town Label", error);
        return;
    }
    QtDialogs::showInfo(this, "Make Town Label",
        QString("Saved %1.\n\nTo show it in the world map's town list, add %2 at the end of art/intrface/intrface.lst, "
                "and set townmap_label_art_idx in the place's section of data/city.txt to its line in that list, "
                "counting from 0.")
            .arg(QDir::toNativeSeparators(path), QFileInfo(path).fileName()));
}

} // namespace geck
