#pragma once

#include "editor/worldmap/TownLabels.h"

#include <QDialog>
#include <QImage>
#include <QString>

#include <array>
#include <filesystem>
#include <map>
#include <memory>

class QCheckBox;
class QComboBox;
class QGridLayout;
class QLabel;
class QLineEdit;
class QPushButton;
class QSpinBox;

namespace geck {

namespace resource {
    class GameResources;
}

/**
 * Tools > Make Town Label. The world map's town list shows one 82x18 label per known place
 * (art/intrface/wm_*.frm); this sets a new place's name in the letters of Fallout 2's own labels,
 * read from the mounted game (see editor/worldmap/TownLabels.h), and saves it as an FRM.
 *
 * Left: the words, the file name, where the letters come from (a size, up to three labels to take
 * them from first, and a label for any one letter), the gap, word space, tilt and a mirrored plate.
 * Right: the label drawn large, and as it stands in the town list between Fallout 2's own.
 */
class TownLabelDialog : public QDialog {
    Q_OBJECT

public:
    TownLabelDialog(resource::GameResources& resources, std::filesystem::path modRoot, QWidget* parent = nullptr);
    ~TownLabelDialog() override;

    /// Whether the game's labels could be read (otherwise the dialog only says why).
    [[nodiscard]] bool ready() const { return _letters != nullptr; }
    /// The label as shown now.
    [[nodiscard]] const townlabel::Label& label() const { return _label; }
    /// The style it is set in.
    [[nodiscard]] const townlabel::Style& style() const { return _style; }
    /// Where Save suggests: the mod's art/intrface when there is a mod folder.
    [[nodiscard]] QString defaultFolder() const;
    /// Write the label as an FRM (what Save does after asking where).
    bool saveTo(const QString& path, QString* error = nullptr) const;
    /// The file name the words suggest ("wm_" and up to five of their letters).
    static QString suggestedName(const QString& words);

private:
    void setupUI();
    void wordsChanged();
    void rebuildLetterChoices();
    void redraw();
    void save();
    [[nodiscard]] QImage image(const std::vector<uint8_t>& pixels) const;

    resource::GameResources& _resources;
    std::filesystem::path _modRoot;
    std::unique_ptr<townlabel::Letters> _letters;
    QString _problem; ///< why the game's labels couldn't be read
    townlabel::Style _style;
    townlabel::Label _label;
    bool _fileEdited = false;

    QLineEdit* _wordsEdit = nullptr;
    QLineEdit* _fileEdit = nullptr;
    QComboBox* _sizeCombo = nullptr;
    std::array<QComboBox*, 3> _firstCombos{};
    QSpinBox* _gapSpin = nullptr;
    QSpinBox* _spaceSpin = nullptr;
    QSpinBox* _tiltSpin = nullptr;
    QCheckBox* _flipCheck = nullptr;
    QWidget* _lettersBox = nullptr;
    QGridLayout* _lettersGrid = nullptr;
    std::map<char, QComboBox*> _letterCombos;
    std::map<char, QLabel*> _letterCaptions;
    QLabel* _previewLabel = nullptr;
    QLabel* _listLabel = nullptr;
    QLabel* _statusLabel = nullptr;
    QPushButton* _saveButton = nullptr;
};

} // namespace geck
