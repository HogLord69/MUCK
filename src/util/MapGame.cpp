#include "util/MapGame.h"

#include <array>
#include <fstream>
#include <system_error>

namespace geck::util {

namespace {

    using Word = std::array<unsigned char, 4>;

    std::optional<Word> readWord(std::ifstream& in) {
        Word word{};
        if (!in.read(reinterpret_cast<char*>(word.data()), static_cast<std::streamsize>(word.size()))) {
            return std::nullopt;
        }
        return word;
    }

    uint32_t bigEndian(const Word& b) {
        return (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | uint32_t(b[3]);
    }

    uint32_t littleEndian(const Word& b) {
        return (uint32_t(b[3]) << 24) | (uint32_t(b[2]) << 16) | (uint32_t(b[1]) << 8) | uint32_t(b[0]);
    }

    bool isMasterDat(const std::filesystem::path& folder) {
        std::error_code ec;
        // both spellings: Fallout 1 ships MASTER.DAT, which a case-sensitive disk tells apart
        return std::filesystem::is_regular_file(folder / "master.dat", ec)
            || std::filesystem::is_regular_file(folder / "MASTER.DAT", ec);
    }

} // namespace

std::optional<uint32_t> mapFileVersion(const std::filesystem::path& file) {
    std::ifstream in(file, std::ios::binary);
    const auto word = in ? readWord(in) : std::nullopt;
    if (!word) {
        return std::nullopt;
    }
    const uint32_t version = bigEndian(*word);
    if (version != FALLOUT1_MAP_VERSION && version != FALLOUT2_MAP_VERSION) {
        return std::nullopt;
    }
    return version;
}

std::filesystem::path gameFolderOf(const std::filesystem::path& path) {
    std::error_code ec;
    std::filesystem::path folder = std::filesystem::absolute(path, ec).lexically_normal();
    if (ec) {
        return {};
    }
    if (!std::filesystem::is_directory(folder, ec)) {
        folder = folder.parent_path();
    }
    while (!folder.empty()) {
        if (isMasterDat(folder)) {
            return folder;
        }
        const std::filesystem::path above = folder.parent_path();
        if (above == folder) { // the drive's root
            break;
        }
        folder = above;
    }
    return {};
}

bool isFallout1Archive(const std::filesystem::path& dat) {
    std::error_code ec;
    const auto size = std::filesystem::file_size(dat, ec);
    if (ec || size < 16) {
        return false;
    }
    std::ifstream in(dat, std::ios::binary);
    const auto first = in ? readWord(in) : std::nullopt;
    in.seekg(-4, std::ios::end);
    const auto last = in ? readWord(in) : std::nullopt;
    if (!first || !last || littleEndian(*last) == size) {
        return false; // Fallout 2's own length at the end
    }
    const uint32_t folders = bigEndian(*first);
    return folders > 0 && folders <= 10000; // as DatReader::readDat1 takes it
}

} // namespace geck::util
