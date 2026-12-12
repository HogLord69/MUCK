#include <catch2/catch_test_macros.hpp>

#include "editor/worldmap/TownLabels.h"
#include "resource/GameResources.h"
#include "ui/dialogs/TownLabelDialog.h"

#include <QCheckBox>
#include <QComboBox>
#include <QDir>
#include <QFile>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QSpinBox>
#include <QTemporaryDir>

#include <filesystem>

using namespace geck;

namespace {

std::filesystem::path plainFallout2() {
    return std::filesystem::path(GECK_TEST_DATA_DIR) / ".." / ".." / "resources";
}

template <typename T>
T* child(QWidget& parent, const char* name) {
    T* widget = parent.findChild<T*>(QString::fromLatin1(name));
    REQUIRE(widget != nullptr);
    return widget;
}

void pick(QComboBox* combo, const QString& data) {
    const int index = combo->findData(data);
    REQUIRE(index >= 0);
    combo->setCurrentIndex(index);
}

uint32_t crcOf(const townlabel::Label& label) {
    return townlabel::crc32(label.pixels.data(), label.pixels.size());
}

} // namespace

TEST_CASE("Make Town Label sets a place's name in Fallout 2's letters and saves it as an FRM", "[qt][townlabel]") {
    const auto data = plainFallout2();
    if (!std::filesystem::is_regular_file(data / "master.dat")) {
        SKIP("no plain Fallout 2 in resources/");
    }
    resource::GameResources resources;
    resources.files().addDataPath(data / "master.dat");
    resources.files().addDataPath(data / "critter.dat");
    QTemporaryDir mod;
    REQUIRE(mod.isValid());
    QDir(mod.path()).mkpath("mod");

    TownLabelDialog dialog(resources, std::filesystem::path(mod.path().toStdU16String()));
    REQUIRE(dialog.ready());
    auto* words = child<QLineEdit>(dialog, "words");
    auto* file = child<QLineEdit>(dialog, "file");
    auto* save = child<QPushButton>(dialog, "save");

    // a name in no style of its own: the largest size it fits, as the original label maker sets it
    words->setText("Austin");
    CHECK(dialog.label().ok);
    CHECK(crcOf(dialog.label()) == 0xc7c88f27u);
    CHECK(file->text() == "wm_austi");
    CHECK(dialog.defaultFolder() == QDir(mod.path()).filePath("mod/data/art/intrface"));

    // a style set by hand: three labels first, small letters, a gap, a tilt and RANCH's P from BROKEN HILLS
    words->setText("Puuku Ranch");
    pick(child<QComboBox>(dialog, "first1"), "wm_klam");
    pick(child<QComboBox>(dialog, "first2"), "wm_vltct");
    pick(child<QComboBox>(dialog, "first3"), "wm_sanfn");
    pick(child<QComboBox>(dialog, "size"), "small");
    child<QSpinBox>(dialog, "gap")->setValue(2);
    child<QSpinBox>(dialog, "tilt")->setValue(-1);
    pick(child<QComboBox>(dialog, "letter_P"), "wm_hills");
    REQUIRE(dialog.label().ok);
    CHECK(crcOf(dialog.label()) == 0x267a4525u);
    CHECK(dialog.style().prefer == std::vector<std::pair<char, std::string>> { { 'P', "wm_hills" } });

    // saved, it is the label as an 82x18 FRM
    const QString path = QDir(mod.path()).filePath("mod/data/art/intrface/wm_puuku.frm");
    QString error;
    REQUIRE(dialog.saveTo(path, &error));
    QFile saved(path);
    REQUIRE(saved.open(QIODevice::ReadOnly));
    const QByteArray bytes = saved.readAll();
    const auto expected = townlabel::frmBytes(dialog.label().pixels);
    CHECK(bytes == QByteArray(reinterpret_cast<const char*>(expected.data()), static_cast<qsizetype>(expected.size())));

    // words its letters can't set (no label of Fallout 2's has a 6, or can make one): no label, and Save is off
    pick(child<QComboBox>(dialog, "first1"), QString());
    pick(child<QComboBox>(dialog, "first2"), QString());
    pick(child<QComboBox>(dialog, "first3"), QString());
    pick(child<QComboBox>(dialog, "size"), QString());
    words->setText("Route 66");
    CHECK_FALSE(dialog.label().ok);
    CHECK_FALSE(save->isEnabled());
    CHECK_FALSE(child<QLabel>(dialog, "status")->text().isEmpty());
    CHECK_FALSE(dialog.saveTo(QDir(mod.path()).filePath("x.frm")));
}

TEST_CASE("Make Town Label says why when the game has no labels to cut", "[qt][townlabel]") {
    resource::GameResources empty;
    TownLabelDialog dialog(empty, {});
    CHECK_FALSE(dialog.ready());
    CHECK(dialog.findChild<QLineEdit*>("words") == nullptr);
}
