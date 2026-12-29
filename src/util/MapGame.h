#pragma once

#include <cstdint>
#include <filesystem>
#include <optional>

namespace geck::util {

/// The map versions the two games write: every map of Fallout 1 is 19, every map of Fallout 2 and of the
/// mods on its engine is 20. The object numbers in a map are its own game's, so the version says whose
/// data it has to be read with.
constexpr uint32_t FALLOUT1_MAP_VERSION = 19;
constexpr uint32_t FALLOUT2_MAP_VERSION = 20;

/// The version a map file on disk starts with, or nothing when the file can't be read or starts with
/// anything else (it is no map: an .edg, an archive, ...).
std::optional<uint32_t> mapFileVersion(const std::filesystem::path& file);

/// The folder of the game `path` lies in: the nearest folder at or above it with a master.dat in it;
/// empty when there is none. Fallout 1 keeps its maps inside master.dat and only their .edg files in
/// DATA\MAPS, so this is how a file picked there leads to the maps.
std::filesystem::path gameFolderOf(const std::filesystem::path& path);

/// Whether an archive is Fallout 1's kind (DAT1). Fallout 2's ends in its own length, Fallout 1's
/// starts with the number of its folders.
bool isFallout1Archive(const std::filesystem::path& dat);

} // namespace geck::util
