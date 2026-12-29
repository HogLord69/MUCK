#pragma once

#include <cstddef>
#include <string>

#ifdef _WIN32
#include <clocale>
#endif

namespace geck::util {

/// Text is read as UTF-8 where it names a file, as Qt gives it. Windows reads it in the computer's old code
/// page until told, and a map or a game in a folder with a Cyrillic name, say, could not be opened.
/// Called once, at the start of the program. Elsewhere file names are bytes and there is nothing to do.
inline void useUtf8FileNames() {
#ifdef _WIN32
    std::setlocale(LC_CTYPE, ".UTF-8"); // std::filesystem and the C library's fopen both go by it
#endif
}

/// A file name as a game's archive or list has it, made fit to be read as UTF-8. The games' own are plain
/// English, but Olympus 2207's critter.dat has one typed with a Russian letter in the old code page, and a
/// path can't be made of that byte: the whole archive was refused. Such bytes become the letters of Latin-1.
inline std::string asUtf8FileName(std::string name) {
    const auto byteAt = [&name](size_t i) { return static_cast<unsigned char>(name[i]); };
    bool valid = true;
    for (size_t i = 0; valid && i < name.size();) {
        const unsigned char first = byteAt(i);
        const size_t length = first < 0x80 ? 1 : first >= 0xC2 && first < 0xE0 ? 2
            : first >= 0xE0 && first < 0xF0                                    ? 3
            : first >= 0xF0 && first < 0xF5                                    ? 4
                                                                               : 0;
        valid = length != 0 && i + length <= name.size();
        for (size_t k = 1; valid && k < length; ++k) {
            valid = (byteAt(i + k) & 0xC0) == 0x80;
        }
        if (valid && length > 2) { // too long a form, half of a pair, or past the last character
            const unsigned char second = byteAt(i + 1);
            valid = !((first == 0xE0 && second < 0xA0) || (first == 0xED && second >= 0xA0)
                || (first == 0xF0 && second < 0x90) || (first == 0xF4 && second >= 0x90));
        }
        i += length;
    }
    if (valid) {
        return name;
    }
    std::string text;
    for (const char c : name) {
        const auto byte = static_cast<unsigned char>(c);
        if (byte < 0x80) {
            text += c;
        } else {
            text += static_cast<char>(0xC0 | (byte >> 6));
            text += static_cast<char>(0x80 | (byte & 0x3F));
        }
    }
    return text;
}

} // namespace geck::util
