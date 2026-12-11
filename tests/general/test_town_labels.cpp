#include <catch2/catch_test_macros.hpp>

#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "editor/worldmap/TownLabels.h"
#include "reader/frm/FrmReader.h"
#include "resource/GameResources.h"

using namespace geck;

namespace {

// The plain Fallout 2 a developer copies into resources/ (see CLAUDE.md). gecko ships none of its art, so
// these tests only run where it is.
std::filesystem::path plainFallout2() {
    return std::filesystem::path(GECK_TEST_DATA_DIR) / ".." / ".." / "resources";
}

struct Expected {
    const char* words;
    std::vector<std::string> donors; ///< empty: the default style
    int gap;
    int tilt;
    bool flip;
    std::vector<std::pair<char, std::string>> prefer;
    uint32_t crc; ///< of the 82x18 pixels; 0: it can't be set
};

std::vector<std::string> plus(std::vector<std::string> first, const std::string& size) {
    const auto& more = townlabel::sizeDonors(size);
    first.insert(first.end(), more.begin(), more.end());
    return first;
}

} // namespace

TEST_CASE("Town labels are set in Fallout 2's own letters, as the label maker they were ported from sets them",
    "[townlabel]") {
    const auto data = plainFallout2();
    if (!std::filesystem::is_regular_file(data / "master.dat")) {
        SKIP("no plain Fallout 2 in resources/");
    }
    resource::GameResources resources;
    resources.files().addDataPath(data / "master.dat");
    resources.files().addDataPath(data / "critter.dat");
    const townlabel::Letters letters(townlabel::loadSource(resources));

    // plain Fallout 2 has every donor but RAIDERS (the Restoration Project's)
    CHECK(letters.missing() == std::vector<std::string> { "wm_raid" });

    // the plate: wm_ncr.frm with its letters patched out, plain and mirrored
    CHECK(townlabel::crc32(letters.plate(false).data(), letters.plate(false).size()) == 0xcbbcd55bu);
    CHECK(townlabel::crc32(letters.plate(true).data(), letters.plate(true).size()) == 0x186ca350u);

    // Checksums of the labels the original tool made from the same data (none of its pixels are kept here).
    const std::vector<Expected> expected = {
        { "REDWELL", plus({ "wm_raid", "wm_reno", "wm_vlt13" }, "middle"), 3, 0, false, {}, 0x2c9f26ccu },
        { "LAMESA DEPOT", plus({ "wm_sanfn", "wm_mltry", "wm_hills" }, "small"), 2, 1, false, { { 'P', "wm_hills" } }, 0x31e1458au },
        { "CLAIREMONT", plus({ "wm_vltct", "wm_enclv", "wm_klam" }, "small"), 2, 1, false, {}, 0x23e1989cu },
        { "MIDLAND RUINS", plus({ "wm_mltry", "wm_hills", "wm_sanfn" }, "small"), 2, 0, true, {}, 0x2160d7f9u },
        { "WEBB AIRBASE", plus({ "wm_hills", "wm_mltry", "wm_sanfn" }, "small"), 2, -1, false, {}, 0x3f64e16cu },
        { "RELAY STATION", plus({ "wm_sanfn", "wm_hills", "wm_mltry" }, "small"), 2, 2, true, {}, 0xdef86db5u },
        { "THE CRATER", plus({ "wm_enclv", "wm_sanfn", "wm_vltct" }, "small"), 3, 0, true, {}, 0x0a35c4feu },
        { "THE TANK FARM", plus({ "wm_hills", "wm_sanfn", "wm_mltry" }, "small"), 2, 0, false, {}, 0x4c2097b6u },
        { "PUUKU RANCH", plus({ "wm_klam", "wm_vltct", "wm_sanfn" }, "small"), 2, -1, false, { { 'P', "wm_hills" } }, 0x267a4525u },
        // its S is RAIDERS' alone among these donors
        { "ODESSA", plus({ "wm_arroy", "wm_navar", "wm_raid" }, "middle"), 5, -1, true, {}, 0 },
    };
    for (const auto& e : expected) {
        townlabel::Style style;
        style.donors = e.donors;
        style.gap = e.gap;
        style.tilt = e.tilt;
        style.flip = e.flip;
        style.prefer = e.prefer;
        const auto label = townlabel::render(letters, e.words, style);
        INFO(e.words << ": " << label.error);
        if (e.crc == 0) {
            CHECK_FALSE(label.ok);
            CHECK(label.error.find("no 'S'") != std::string::npos);
            continue;
        }
        REQUIRE(label.ok);
        REQUIRE(label.pixels.size() == static_cast<std::size_t>(townlabel::WIDTH * townlabel::HEIGHT));
        CHECK(townlabel::crc32(label.pixels.data(), label.pixels.size()) == e.crc);
    }

    // words in no style of their own: the largest size they fit, its donors in a turn picked by the words
    const std::vector<std::pair<const char*, uint32_t>> defaults = {
        { "San Antonio", 0xb94b515du }, { "Den", 0xaa50c6e0u }, { "Austin", 0xc7c88f27u },
    };
    for (const auto& [words, crc] : defaults) {
        const auto style = townlabel::defaultStyle(letters, words);
        REQUIRE(style.has_value());
        const auto label = townlabel::render(letters, words, *style);
        REQUIRE(label.ok);
        CHECK(townlabel::crc32(label.pixels.data(), label.pixels.size()) == crc);
    }
    CHECK(townlabel::defaultStyle(letters, "Den")->donors.front() == "wm_arroy");
    for (const char* words : { "Boot Hill", "Fort Stockton", "Wichita Falls", "Vault 101" }) {
        INFO(words);
        CHECK_FALSE(townlabel::defaultStyle(letters, words).has_value());
    }
}

TEST_CASE("Letters a donor lacks are made from its own", "[townlabel]") {
    const auto data = plainFallout2();
    if (!std::filesystem::is_regular_file(data / "master.dat")) {
        SKIP("no plain Fallout 2 in resources/");
    }
    resource::GameResources resources;
    resources.files().addDataPath(data / "master.dat");
    const townlabel::Letters letters(townlabel::loadSource(resources));

    // MODOC's O makes C, U and D, and VAULT 13's V makes W
    const auto& modoc = letters.of("wm_modoc");
    REQUIRE(modoc.count('O'));
    for (char ch : { 'C', 'U', 'D' }) {
        INFO(ch);
        const auto made = townlabel::madeFrom(ch, modoc);
        REQUIRE(made.has_value());
        CHECK(made->donor == "wm_modoc");
    }
    const auto w = townlabel::madeFrom('W', letters.of("wm_vlt13"));
    REQUIRE(w.has_value());
    CHECK(w->width() > letters.of("wm_vlt13").at('V').width());
    CHECK_FALSE(townlabel::madeFrom('Q', modoc).has_value());

    // a label written out reads back as an 82x18 FRM
    const auto style = townlabel::defaultStyle(letters, "Austin");
    REQUIRE(style.has_value());
    const auto bytes = townlabel::frmBytes(townlabel::render(letters, "Austin", *style).pixels);
    CHECK(bytes.size() == 62 + 12 + 82 * 18);
    const auto path = std::filesystem::temp_directory_path() / "geck_town_label.frm"; // NOSONAR: throwaway test file
    {
        std::ofstream out(path, std::ios::binary);
        out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    }
    FrmReader reader;
    const auto frm = reader.openFile(path);
    REQUIRE(frm != nullptr);
    CHECK(frm->directions().front().frames().front().width() == 82);
    CHECK(frm->directions().front().frames().front().height() == 18);
    std::filesystem::remove(path);
}
