#pragma once

#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace geck::resource {
class GameResources;
}

/// @file
/// @brief The world map's town list labels, set in the letters of Fallout 2's own.
///
/// Fallout 2 lists the places the player knows down the right of its world map, each as an 82 by 18
/// picture in `art/intrface` (`wm_arroy.frm`, `wm_gecko.frm`, ...), named by `townmap_label_art_idx`
/// in city.txt. A new place needs a new label, and one painted like Fallout 2's.
///
/// The letters are cut at run time out of 18 of Fallout 2's own labels in the mounted game (gecko
/// ships none of them: they are Interplay's art). A pixel is the letter's if it is pale (the letter
/// itself), a paler blue touching it (its fading edge) or a dark one just below or right of it (its
/// shadow). The labels come in four sizes (big, middle, small, narrow); a new label takes each letter
/// from the first of its donors that has it, and a letter a donor lacks is made from its own, as the
/// face builds it: C and U are an O opened on the right or at the top, D an O with an upright side,
/// P an R without its leg, F an E without its foot, W two Vs. Letters keep how far they sit off their
/// own label's line, and a style may tilt the line a pixel or few. The plate is Fallout 2's own
/// (`wm_ncr.frm` with its three letters patched out with the plate beside them), optionally mirrored.
namespace geck::townlabel {

inline constexpr int WIDTH = 82;
inline constexpr int HEIGHT = 18;

/// A donor: one of Fallout 2's labels and the words it shows (letters too faint to cut are left out
/// of the words as spaces, as MILITARY BASE's two I's are).
struct Donor {
    const char* name;  ///< art/intrface/<name>.frm
    const char* words; ///< what it says
    const char* title; ///< as a person reads it
};

/// The 18 labels the letters are cut from, in order.
const std::vector<Donor>& donors();
/// The four sizes and their donors, largest letters first: big, middle, small, narrow.
const std::vector<std::pair<std::string, std::vector<std::string>>>& sizes();
/// The donors of one size ("big", "middle", "small", "narrow"); empty for another name.
const std::vector<std::string>& sizeDonors(const std::string& size);
/// The size a donor's letters are, or "" for a name that is no donor.
std::string sizeOf(const std::string& donor);

/// How a label is set.
struct Style {
    std::vector<std::string> donors; ///< where the letters come from, first choice first
    int gap = 3;                     ///< between letters, pixels (made smaller if the words don't fit)
    int space = 5;                   ///< a word space, pixels
    int tilt = 0;                    ///< how far the last letter stands below the first (negative: above)
    bool flip = false;               ///< the plate mirrored
    std::vector<std::pair<char, std::string>> prefer; ///< (letter, donor) taken before the donors' order
    bool borrow = true; ///< a letter none of the donors has or can make taken from another size, at this one's height
};

/// A letter cut from a label: its pixels (-1 where the plate shows) and its core (the pale letter
/// itself), whose columns run left to right and rows top to foot. sit: how far the foot stands below
/// the line of its own label (a straight line through the feet, which may slope).
struct Glyph {
    std::string donor;
    int w = 0;
    int h = 0;
    std::vector<int> px;
    std::vector<uint8_t> core;
    int left = 0;
    int right = 0;
    int top = 0;
    int foot = 0;
    int sit = 0;

    [[nodiscard]] int width() const { return right - left + 1; }
    int& at(int y, int x) { return px[static_cast<std::size_t>(y * w + x)]; }
    [[nodiscard]] int at(int y, int x) const { return px[static_cast<std::size_t>(y * w + x)]; }
    uint8_t& coreAt(int y, int x) { return core[static_cast<std::size_t>(y * w + x)]; }
    [[nodiscard]] bool coreAt(int y, int x) const { return core[static_cast<std::size_t>(y * w + x)] != 0; }
};

/// What the letters are read from: color.pal's 256 colours (its own 6-bit values) and the labels the
/// game has, each 82*18 palette indexes row by row. A donor the game lacks (plain Fallout 2 has no
/// RAIDERS) is simply absent; its letters fall to the next donor.
struct Source {
    std::array<std::array<uint8_t, 3>, 256> palette{};
    std::map<std::string, std::vector<uint8_t>> labels;
};

/// The labels and palette of the mounted game. Throws std::runtime_error when there is no color.pal or
/// no wm_ncr.frm (the plate) to work from.
Source loadSource(resource::GameResources& resources);

/// Every donor's letters, cut once.
class Letters {
public:
    explicit Letters(const Source& source);

    /// The letters cut from a donor (empty for one the game lacks or whose letters didn't come apart).
    [[nodiscard]] const std::map<char, Glyph>& of(const std::string& donor) const;
    /// Whether the game has the donor's label.
    [[nodiscard]] bool has(const std::string& donor) const;
    /// The donors the game lacks.
    [[nodiscard]] std::vector<std::string> missing() const;
    /// The blank plate, 82*18 palette indexes, mirrored or not.
    [[nodiscard]] const std::vector<uint8_t>& plate(bool flip) const { return flip ? _flipped : _plate; }
    /// A donor's own label as the game has it (empty if it has none).
    [[nodiscard]] const std::vector<uint8_t>& label(const std::string& donor) const;
    /// The game's palette as 8-bit RGB (index 0 is see-through in a label).
    [[nodiscard]] const std::array<std::array<uint8_t, 3>, 256>& rgb() const { return _rgb; }

private:
    std::map<std::string, std::map<char, Glyph>> _glyphs;
    std::map<std::string, std::vector<uint8_t>> _labels;
    std::vector<uint8_t> _plate;
    std::vector<uint8_t> _flipped;
    std::array<std::array<uint8_t, 3>, 256> _rgb{};
};

/// A letter a donor lacks, made from its own letters (see the file comment), or nullopt: C, U, D, Q and 0 from
/// an O, J from a U, P, B and K from an R (B from a P too), F and L from an E, I from any letter's upright, W
/// and X from a V, Z from an N.
std::optional<Glyph> madeFrom(char ch, const std::map<char, Glyph>& have);

/// The letter a style sets for ch: its donors' own or made from theirs, else (when the style borrows) the one
/// nearest in height of any label's, drawn at the style's height; nullopt when no label has or can make it.
std::optional<Glyph> letterFor(char ch, const Style& style, const Letters& letters);

/// A label: its pixels, or why it can't be set (a letter no donor has, or words too wide).
struct Label {
    bool ok = false;
    std::string error;
    std::vector<uint8_t> pixels; ///< 82*18 palette indexes, row by row
    int gap = 0;                 ///< the gap and word space it was set with, after any shrinking
    int space = 0;
};

/// The words (made capitals) set in a style on the plate.
Label render(const Letters& letters, const std::string& words, const Style& style);

/// A style for words in no style of their own: the largest of the middle, small and narrow sizes whose own
/// letters set them, its donors in a turn picked by the words; else the size that borrows the fewest letters
/// from another. nullopt when they fit none (a letter no label has or can make, or words too wide).
std::optional<Style> defaultStyle(const Letters& letters, const std::string& words);

/// A label's pixels as a one-frame FRM (version 4, 10 frames a second, no shifts).
std::vector<uint8_t> frmBytes(const std::vector<uint8_t>& pixels);

/// The CRC-32 of a buffer (zlib's), which picks the default style's turn.
uint32_t crc32(const uint8_t* data, std::size_t size);

} // namespace geck::townlabel
