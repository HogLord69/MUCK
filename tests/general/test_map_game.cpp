#include <catch2/catch_test_macros.hpp>

#include "format/lst/Lst.h"
#include "resource/GameResources.h"
#include "util/MapGame.h"

#include <atomic>
#include <filesystem>
#include <fstream>
#include <string>

// Which game a map file belongs to, and where that game is: File > Open goes by it, so a Fallout 1 map
// opens on Fallout 1's data, and the .edg files in Fallout 1's MAPS folder lead to the maps in MASTER.DAT.

namespace {

namespace fs = std::filesystem;

class TempFolder {
public:
    TempFolder() {
        static std::atomic<int> count{ 0 };
        _path = fs::temp_directory_path() / ("gecko_map_game_" + std::to_string(++count) + "_" + std::to_string(reinterpret_cast<std::uintptr_t>(this)));
        fs::create_directories(_path);
    }
    ~TempFolder() {
        std::error_code ec;
        fs::remove_all(_path, ec);
    }
    const fs::path& path() const { return _path; }

private:
    fs::path _path;
};

fs::path write(const fs::path& file, const std::string& bytes) {
    fs::create_directories(file.parent_path());
    std::ofstream(file, std::ios::binary) << bytes;
    return file;
}

std::string bigEndian(uint32_t value) {
    return { char(value >> 24), char(value >> 16), char(value >> 8), char(value) };
}

std::string littleEndian(uint32_t value) {
    return { char(value), char(value >> 8), char(value >> 16), char(value >> 24) };
}

/// Fallout 1's archive: big-endian, the number of its folders first.
std::string dat1() { return bigEndian(3) + std::string(40, '\0'); }

/// Fallout 2's: its own length in the last four bytes.
std::string dat2() { return std::string(40, '\1') + littleEndian(44); }

} // namespace

TEST_CASE("A map file's version says which game it is for", "[mapgame]") {
    const TempFolder tmp;
    CHECK(geck::util::mapFileVersion(write(tmp.path() / "one.map", bigEndian(19) + "SHADYE.MAP")) == geck::util::FALLOUT1_MAP_VERSION);
    CHECK(geck::util::mapFileVersion(write(tmp.path() / "two.map", bigEndian(20) + "ARVILLAG.MAP")) == geck::util::FALLOUT2_MAP_VERSION);
    CHECK_FALSE(geck::util::mapFileVersion(write(tmp.path() / "shadye.edg", "EDGE" + bigEndian(1))).has_value());
    CHECK_FALSE(geck::util::mapFileVersion(write(tmp.path() / "short.map", "ab")).has_value());
    CHECK_FALSE(geck::util::mapFileVersion(tmp.path() / "missing.map").has_value());
    CHECK_FALSE(geck::util::mapFileVersion(tmp.path()).has_value());
}

TEST_CASE("A file's game is the nearest folder above it with a master.dat", "[mapgame]") {
    const TempFolder tmp;
    const fs::path game = tmp.path() / "Fallout";
    write(game / "master.dat", dat1());
    const fs::path edge = write(game / "DATA" / "MAPS" / "SHADYE.edg", "EDGE");
    CHECK(fs::equivalent(geck::util::gameFolderOf(edge), game));
    CHECK(fs::equivalent(geck::util::gameFolderOf(game / "master.dat"), game));
    CHECK(fs::equivalent(geck::util::gameFolderOf(game), game));

    // a game inside another game's folder is its own
    const fs::path inner = game / "mods" / "other";
    write(inner / "master.dat", dat2());
    CHECK(fs::equivalent(geck::util::gameFolderOf(write(inner / "data" / "maps" / "a.map", bigEndian(20))), inner));

    CHECK(geck::util::gameFolderOf(write(tmp.path() / "loose" / "a.map", bigEndian(19))).empty());
}

TEST_CASE("Fallout 1's archives are told from Fallout 2's", "[mapgame]") {
    const TempFolder tmp;
    CHECK(geck::util::isFallout1Archive(write(tmp.path() / "one.dat", dat1())));
    CHECK_FALSE(geck::util::isFallout1Archive(write(tmp.path() / "two.dat", dat2())));
    CHECK_FALSE(geck::util::isFallout1Archive(write(tmp.path() / "zip.dat", "PK\3\4" + std::string(40, 'x'))));
    CHECK_FALSE(geck::util::isFallout1Archive(write(tmp.path() / "tiny.dat", "ab")));
    CHECK_FALSE(geck::util::isFallout1Archive(tmp.path() / "missing.dat"));
}

TEST_CASE("A folder's files are found whatever their capitals, as the game finds them", "[mapgame][vfs]") {
    // As Fallout: Yesterday has them: the newer list is in proto\\SCENERY, over an older one in lower case.
    const TempFolder tmp;
    write(tmp.path() / "old" / "proto" / "scenery" / "scenery.lst", "00000001.pro\n");
    write(tmp.path() / "new" / "proto" / "SCENERY" / "scenery.lst", "00000001.pro\n00000002.pro\n");
    write(tmp.path() / "new" / "MAPS" / "SHADYE.edg", "EDGE");

    geck::resource::GameResources resources;
    resources.files().addDataPath(tmp.path() / "old");
    resources.files().addDataPath(tmp.path() / "new");
    const auto* list = resources.repository().load<geck::Lst>("proto/scenery/scenery.lst");
    REQUIRE(list != nullptr);
    CHECK(list->list().size() == 2);
    CHECK(resources.files().exists("maps/shadye.edg"));
    CHECK(resources.files().exists("Maps/Shadye.EDG"));
    CHECK_FALSE(resources.files().exists("maps/shadyw.edg"));
    CHECK(resources.files().readRawBytes("maps/shadye.edg").value().size() == 4);

    // a listing keeps the names on disk, and reading the folders again keeps the lookup
    CHECK(resources.files().list("*.edg").front().filename() == "SHADYE.edg");
    resources.files().refresh();
    CHECK(resources.files().exists("maps/shadye.edg"));
}

TEST_CASE("A list that can't be read, or isn't there, is done without", "[mapgame][lst]") {
    const TempFolder tmp;
    write(tmp.path() / "scripts" / "scripts.lst", std::string("\0\1\2\3", 4));
    geck::resource::GameResources resources;
    resources.files().addDataPath(tmp.path());
    CHECK(resources.repository().tryLoad<geck::Lst>("scripts/scripts.lst") == nullptr);
    CHECK(resources.repository().tryLoad<geck::Lst>("scripts/none.lst") == nullptr);
}
