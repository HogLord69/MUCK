#include <catch2/catch_test_macros.hpp>

#include "ui/Settings.h"
#include "ui/assets/BundledSetup.h"

#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStandardPaths>
#include <QTemporaryDir>

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <string>

// The full download: gecko.exe, the map workflow and Fallout 2's assets in one folder, which sets itself up.

namespace {

namespace fs = std::filesystem;

void write(const fs::path& file, const std::string& text) {
    fs::create_directories(file.parent_path());
    std::ofstream(file, std::ios::binary) << text;
}

/// A full download unpacked in @p folder, as bundle/make_bundle.py lays it out.
fs::path makeDownload(const fs::path& folder, bool full = true) {
    write(folder / "gecko.exe", "exe");
    write(folder / "workflow" / "tools" / "gecko_assets.py", "# tools");
    write(folder / "workflow" / (full ? "config.full.json" : "config.json"),
        full ? R"({"bundle": true, "base": "base", "games": {"fo1": "../games/Fallout 1", "sonora": "../games/Fallout Sonora"}})" : R"({"base": "base"})");
    write(folder / "workflow" / "base" / "master.dat", "dat");
    write(folder / "workflow" / "base" / "critter.dat", "dat");
    write(folder / "workflow" / "base" / "mods" / "mods_order.txt", "rpu.dat\r\nfoc\r\n");
    write(folder / "workflow" / "base" / "mods" / "rpu.dat", "dat");
    return folder;
}

bool lists(const geck::Settings& settings, const fs::path& wanted) {
    const auto paths = settings.getDataPaths();
    return std::any_of(paths.begin(), paths.end(), [&](const fs::path& path) {
        std::error_code ec;
        return fs::equivalent(path, wanted, ec);
    });
}

void forgetSettings() {
    const QDir config(QDir(QStandardPaths::writableLocation(QStandardPaths::ConfigLocation)).filePath("gecko"));
    QFile::remove(config.filePath("settings.json"));
    QFile::remove(config.filePath("settings.json.before-full-download"));
}

} // namespace

TEST_CASE("The full download sets itself up the first time it is opened", "[qt][bundledsetup]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    forgetSettings();
    const fs::path root(tmp.path().toStdU16String());
    const fs::path muck = makeDownload(root / "MUCK");

    geck::Settings settings;
    REQUIRE(geck::bundled_setup::apply(settings, muck));
    CHECK(lists(settings, muck / "workflow" / "base" / "master.dat"));
    CHECK(lists(settings, muck / "workflow" / "base" / "mods" / "rpu.dat"));
    CHECK(lists(settings, muck / "workflow" / "base"));
    CHECK(fs::equivalent(settings.getModToolsRoot(), muck / "workflow"));
    settings.save();

    // the next time there is nothing to do, and what the user changed since stays
    geck::Settings again;
    again.load();
    CHECK_FALSE(geck::bundled_setup::apply(again, muck));
    again.setDataPaths({ root });
    CHECK_FALSE(geck::bundled_setup::apply(again, muck));
    CHECK(again.getDataPaths().size() == 1);
    again.save();

    // moved, it is set up again where it is now, and the settings it had are kept once
    const fs::path moved = root / "Tools" / "MUCK";
    fs::create_directories(moved.parent_path());
    fs::rename(muck, moved);
    geck::Settings after;
    after.load();
    REQUIRE(geck::bundled_setup::apply(after, moved));
    CHECK(lists(after, moved / "workflow" / "base" / "master.dat"));
    CHECK(QFile::exists(QDir(QStandardPaths::writableLocation(QStandardPaths::ConfigLocation)).filePath("gecko/settings.json.before-full-download")));
    forgetSettings();
}

TEST_CASE("The games of the full download join those the user set", "[qt][bundledsetup]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    const fs::path workflow = makeDownload(fs::path(tmp.path().toStdU16String()) / "MUCK") / "workflow";
    const auto config = [&] {
        QFile file(QString::fromStdU16String((workflow / "config.json").u16string()));
        REQUIRE(file.open(QIODevice::ReadOnly));
        return QJsonDocument::fromJson(file.readAll()).object();
    };
    // a config from before: a Sonora and another game of the user's, no working copy named
    write(workflow / "config.json", R"({"base": "", "games": {"sonora": "D:/Games/Sonora", "et_tu": "D:/Games/Et Tu"}, "own_worldmap": true})");
    CHECK(geck::bundled_setup::joinConfig(workflow));
    CHECK(config().value("bundle").toBool());
    CHECK(config().value("base").toString() == "base");
    CHECK(config().value("own_worldmap").toBool());
    const QJsonObject games = config().value("games").toObject();
    CHECK(games.value("sonora").toString() == "D:/Games/Sonora");
    CHECK(games.value("fo1").toString() == "../games/Fallout 1");
    CHECK(games.value("et_tu").toString() == "D:/Games/Et Tu");
    CHECK_FALSE(geck::bundled_setup::joinConfig(workflow)); // nothing more to add

    // one that can't be read is left for the user to mend
    write(workflow / "config.json", "{ not json");
    CHECK_FALSE(geck::bundled_setup::joinConfig(workflow));
    CHECK(fs::file_size(workflow / "config.json") == 10);
}

TEST_CASE("Only the full download sets itself up", "[qt][bundledsetup]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    forgetSettings();
    const fs::path root(tmp.path().toStdU16String());
    geck::Settings settings;
    settings.setDataPaths({ root });

    // a working copy somebody made from their own game, in the editor's own download
    CHECK_FALSE(geck::bundled_setup::apply(settings, makeDownload(root / "Editor", false)));

    // the program unpacked without Fallout 2's assets: it asks for a game, as the editor alone does
    const fs::path partly = makeDownload(root / "Partly");
    fs::remove(partly / "workflow" / "base" / "master.dat");
    CHECK(geck::bundled_setup::workflowFolder(partly).empty());
    CHECK_FALSE(geck::bundled_setup::apply(settings, partly));

    // one whose working copy was set to a folder elsewhere
    const fs::path elsewhere = makeDownload(root / "Elsewhere");
    fs::remove(elsewhere / "workflow" / "config.full.json");
    write(elsewhere / "workflow" / "config.json", "{\"bundle\": true, \"base\": \"" + (root / "Editor" / "workflow" / "base").generic_string() + "\"}");
    CHECK_FALSE(geck::bundled_setup::apply(settings, elsewhere));

    CHECK_FALSE(geck::bundled_setup::apply(settings, root / "nothing here"));
    CHECK(settings.getDataPaths().size() == 1);
}

TEST_CASE("Play is given the game's program, also where a folder was kept", "[qt][bundledsetup]") {
    QTemporaryDir tmp;
    REQUIRE(tmp.isValid());
    forgetSettings();
    const fs::path game = fs::path(tmp.path().toStdU16String()) / "Fallout 2";
    fs::create_directories(game / "data");
    write(game / "master.dat", "dat");
    write(game / "fallout2.exe", "exe");

    {
        geck::Settings kept; // as Auto-Detect used to leave it: the folder in the program's place
        kept.setExecutableGameLocation(game);
        kept.setGameDataDirectory(game);
        CHECK_FALSE(kept.isGameLocationValid());
        kept.save();
    }
    geck::Settings settings;
    settings.load();
    CHECK(settings.isGameLocationValid());
    CHECK(fs::equivalent(settings.getExecutableGameLocation(), game / "fallout2.exe"));
    CHECK(fs::equivalent(settings.getGameLocation(), game));

    // what is found on this computer is a program too, or nothing
    geck::Settings found;
    found.autoDetectGameLocation();
    CHECK((found.getExecutableGameLocation().empty() || fs::is_regular_file(found.getExecutableGameLocation())));
    forgetSettings();
}
