#include <catch2/catch_test_macros.hpp>

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <string>
#include <string_view>
#include <vector>

#include "format/dat/Dat.h"
#include "format/dat/DatEntry.h"
#include "reader/dat/DatReader.h"
#include "support/Fixtures.h"
#include "util/Utf8FileNames.h"

using namespace geck;

namespace {

// f2_res.dat (the Fallout2-CE hi-res resource archive) is a valid DAT2 with 178
// zlib-compressed entries (also pinned by the vfspp-based qt test).
constexpr size_t F2_RES_ENTRY_COUNT = 178;

const DatEntry* findBySuffix(const Dat& dat, std::string_view suffix) {
    for (const auto& [name, entry] : dat.getEntries()) {
        if (std::string_view(name).ends_with(suffix)) {
            return entry.get();
        }
    }
    return nullptr;
}

} // namespace

TEST_CASE("DatReader parses the f2_res.dat entry table", "[dat]") {
    DatReader reader;
    const auto dat = reader.openFile(geck::test::dataPath("f2_res.dat"));

    REQUIRE(dat != nullptr);
    CHECK(dat->getEntries().size() == F2_RES_ENTRY_COUNT);
}

TEST_CASE("DatReader normalizes names and reads entry metadata", "[dat]") {
    const size_t fileSize = std::filesystem::file_size(geck::test::dataPath("f2_res.dat"));

    DatReader reader;
    const auto dat = reader.openFile(geck::test::dataPath("f2_res.dat"));
    REQUIRE(dat != nullptr);

    // Names are normalized to lowercase, forward-slash, and key the entry map.
    const DatEntry* entry = findBySuffix(*dat, "hr_alltlk.frm");
    REQUIRE(entry != nullptr);
    CHECK(entry->getFilename() == "art/intrface/hr_alltlk.frm");
    CHECK(entry->getCompressed());
    CHECK(entry->getDecompressedSize() > 0);
    CHECK(entry->getPackedSize() > 0);
    CHECK(entry->getOffset() < fileSize);

    // Every entry has a normalized name keying itself and an in-bounds offset.
    for (const auto& [name, e] : dat->getEntries()) {
        CHECK_FALSE(name.empty());
        CHECK(name == e->getFilename());
        CHECK(name.find('\\') == std::string::npos);
        CHECK(e->getOffset() < fileSize);
    }
}

TEST_CASE("DatReader rejects a file too small to be a DAT archive", "[dat]") {
    DatReader reader;
    REQUIRE_THROWS(reader.openFile("tiny.dat", std::vector<uint8_t>{ 1, 2, 3, 4 }));
}

TEST_CASE("A file name typed in an old code page does not close the whole archive", "[dat]") {
    // Olympus 2207's critter.dat: 10,129 files, one of them with a Russian letter in its name.
    const std::string name = "art\\critters\\nmrobea\xf1.frm";
    std::vector<uint8_t> bytes(4, 'x'); // the file itself
    const auto le32 = [&bytes](uint32_t v) {
        for (int shift = 0; shift < 32; shift += 8) {
            bytes.push_back(static_cast<uint8_t>(v >> shift));
        }
    };
    le32(1); // one entry
    le32(static_cast<uint32_t>(name.size()));
    bytes.insert(bytes.end(), name.begin(), name.end());
    bytes.push_back(0); // not packed
    le32(4);
    le32(4);
    le32(0);
    le32(static_cast<uint32_t>(4 + 4 + name.size() + 1 + 12)); // the size of the list of files
    le32(static_cast<uint32_t>(bytes.size() + 4));

    const auto path = std::filesystem::temp_directory_path() / "geck_old_code_page.dat"; // NOSONAR: throwaway test file
    std::ofstream(path, std::ios::binary).write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    DatReader reader;
    const auto dat = reader.openFile(path);
    std::filesystem::remove(path);
    REQUIRE(dat != nullptr);
    REQUIRE(dat->getEntries().size() == 1);
    CHECK(dat->getEntries().begin()->first == "art/critters/nmrobea\xc3\xb1.frm");
}

TEST_CASE("File names that are plain or UTF-8 already stay as they are", "[dat]") {
    for (const std::string name : { "art/tiles/edg5000.frm", "\xd0\x98\xd0\xb3\xd1\x80\xd1\x8b.map", "\xc3\xb1\xe2\x82\xac\xf0\x9f\x90\x97", "" }) {
        CHECK(util::asUtf8FileName(name) == name);
    }
    // cut short, a lone byte, too long a form, half of a pair, past the last character
    for (const std::string name : { "\xd0", "a\x80", "\xc0\xaf", "\xe0\x80\xaf", "\xed\xa0\x80", "\xf4\x90\x80\x80", "\xff" }) {
        const std::string text = util::asUtf8FileName(name);
        CHECK(text != name);
        CHECK(util::asUtf8FileName(text) == text);
    }
}
