#include "TownLabels.h"

#include "format/frm/Direction.h"
#include "format/frm/Frame.h"
#include "format/frm/Frm.h"
#include "format/pal/Pal.h"
#include "resource/GameResources.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <map>
#include <set>
#include <stdexcept>

namespace geck::townlabel {

namespace {

    constexpr const char* PLATE = "wm_ncr";
    constexpr int LETTERS_X0 = 25, LETTERS_X1 = 60, LETTERS_Y0 = 3, LETTERS_Y1 = 15; // wm_ncr's "NCR"
    constexpr int MARGIN_X0 = 7, MARGIN_X1 = 25; // clean plate beside them, copied over the letters
    constexpr int TEXT_X0 = 2, TEXT_X1 = 80;     // the columns the words may use
    constexpr double INK = 0.42, EDGE = 0.12, SHADE = -0.12; // a pixel's paleness against the plate
    constexpr int STROKE = 2;                                // a painted stroke with its fading edge

    // Letters faded or broken in their own label, never taken from it.
    const std::set<std::pair<std::string, char>>& poor() {
        static const std::set<std::pair<std::string, char>> list = {
            { "wm_raid", 'E' }, { "wm_raid", 'I' }, { "wm_red", 'E' }, { "wm_red", 'I' }, { "wm_hills", 'I' },
            { "wm_hills", 'L' }, { "wm_hills", 'E' }, { "wm_mltry", 'L' }, { "wm_mltry", 'E' }, { "wm_mltry", 'Y' },
            { "wm_vlt15", 'U' }, { "wm_sanfn", 'C' }, { "wm_vltct", 'C' }, { "wm_vltct", 'T' }, { "wm_gecko", 'O' },
            { "wm_reno", 'O' }, { "wm_ncr", 'R' }, { "wm_arroy", 'R' }, { "wm_abbey", 'B' }, { "wm_reno", 'W' },
            { "wm_mltry", 'M' }, { "wm_mltry", 'T' },
        };
        return list;
    }

    // The engine's colour-cycling slots, as the palette shows them at rest (fallout2-ce color cycling).
    struct Animated {
        int first;
        std::vector<std::array<uint8_t, 3>> colours;
    };
    const std::vector<Animated>& animatedSlots() {
        static const std::vector<Animated> slots = {
            { 229, { { 0, 108, 0 }, { 11, 115, 7 }, { 27, 123, 15 }, { 43, 131, 27 } } },
            { 233, { { 107, 107, 111 }, { 99, 103, 127 }, { 87, 107, 143 }, { 0, 147, 163 }, { 107, 187, 255 } } },
            { 238, { { 255, 0, 0 }, { 215, 0, 0 }, { 147, 43, 11 }, { 255, 119, 0 }, { 255, 59, 0 } } },
            { 243, { { 71, 0, 0 }, { 123, 0, 0 }, { 179, 0, 0 }, { 123, 0, 0 }, { 71, 0, 0 } } },
            { 248, { { 83, 63, 43 }, { 75, 59, 43 }, { 67, 55, 39 }, { 63, 51, 39 }, { 55, 47, 35 }, { 51, 43, 35 } } },
            { 254, { { 252, 0, 0 } } },
        };
        return slots;
    }

    using Mask = std::vector<uint8_t>; // HEIGHT*WIDTH, or a glyph's h*w

    bool maskAt(const Mask& m, int w, int y, int x) {
        return m[static_cast<std::size_t>(y * w + x)] != 0;
    }

    /// The mask and every pixel touching it.
    Mask grow(const Mask& m, int w, int h) {
        Mask out(m.size(), 0);
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                bool on = false;
                for (int dy = -1; dy <= 1 && !on; ++dy) {
                    for (int dx = -1; dx <= 1 && !on; ++dx) {
                        const int yy = y + dy, xx = x + dx;
                        on = yy >= 0 && yy < h && xx >= 0 && xx < w && maskAt(m, w, yy, xx);
                    }
                }
                out[static_cast<std::size_t>(y * w + x)] = on ? 1 : 0;
            }
        }
        return out;
    }

    /// Pixels just below, right of, or below and right of the mask.
    Mask belowRight(const Mask& m, int w, int h) {
        Mask out(m.size(), 0);
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                const bool above = y > 0 && maskAt(m, w, y - 1, x);
                const bool left = x > 0 && maskAt(m, w, y, x - 1);
                const bool diagonal = y > 0 && x > 0 && maskAt(m, w, y - 1, x - 1);
                out[static_cast<std::size_t>(y * w + x)] = (above || left || diagonal) ? 1 : 0;
            }
        }
        return out;
    }

    /// Each palette colour as a share of the way from the plate's blue (0) to the letters' lavender (1);
    /// the shadow's near black is below 0.
    std::array<double, 256> paleness(const std::array<std::array<uint8_t, 3>, 256>& rgb) {
        const double letter[3] = { 200, 200, 230 }, plate[3] = { 32, 56, 93 };
        double d[3], dd = 0;
        for (int c = 0; c < 3; ++c) {
            d[c] = letter[c] - plate[c];
            dd += d[c] * d[c];
        }
        std::array<double, 256> out{};
        for (int i = 0; i < 256; ++i) {
            double dot = 0;
            for (int c = 0; c < 3; ++c) {
                dot += (rgb[i][c] - plate[c]) * d[c];
            }
            out[i] = dot / dd;
        }
        return out;
    }

    using Segment = std::pair<int, int>; // [start, end) columns

    std::vector<Segment> pieces(const Mask& core) {
        std::vector<Segment> out;
        int x = 0;
        auto column = [&](int c) {
            for (int y = 0; y < HEIGHT; ++y) {
                if (maskAt(core, WIDTH, y, c)) {
                    return true;
                }
            }
            return false;
        };
        while (x < WIDTH) {
            if (column(x)) {
                const int s = x;
                while (x < WIDTH && column(x)) {
                    ++x;
                }
                out.emplace_back(s, x);
            } else {
                ++x;
            }
        }
        return out;
    }

    /// The pieces as count letters: drop specks at the label's edges, then join the closest pieces.
    std::optional<std::vector<Segment>> match(std::vector<Segment> segs, std::size_t count) {
        if (segs.size() > count) {
            std::vector<Segment> kept;
            for (const auto& s : segs) {
                if (!(s.second - s.first <= 2 && (s.first < 6 || s.second > WIDTH - 6))) {
                    kept.push_back(s);
                }
            }
            segs = kept;
        }
        while (segs.size() > count) {
            std::size_t best = 0;
            int bestGap = 0;
            for (std::size_t i = 0; i + 1 < segs.size(); ++i) {
                const int gap = segs[i + 1].first - segs[i].second;
                if (i == 0 || gap < bestGap) {
                    bestGap = gap;
                    best = i;
                }
            }
            segs[best] = { segs[best].first, segs[best + 1].second };
            segs.erase(segs.begin() + static_cast<std::ptrdiff_t>(best) + 1);
        }
        if (segs.size() != count) {
            return std::nullopt;
        }
        return segs;
    }

    /// Python's round(): to the nearest whole number, halves to the even one.
    int roundHalfEven(double v) {
        return static_cast<int>(std::nearbyint(v));
    }

    int floorDiv(int a, int b) {
        int q = a / b;
        if ((a % b != 0) && ((a < 0) != (b < 0))) {
            --q;
        }
        return q;
    }

    std::map<char, Glyph> cutDonor(const std::string& name, const std::string& words, const std::vector<uint8_t>& idx,
        const std::array<double, 256>& pale) {
        std::vector<double> a(idx.size());
        for (std::size_t i = 0; i < idx.size(); ++i) {
            a[i] = pale[idx[i]];
        }
        Mask core(idx.size(), 0);
        for (int y = 0; y < HEIGHT; ++y) {
            for (int x = 0; x < WIDTH; ++x) {
                const bool inside = y >= 2 && y < HEIGHT - 2 && x >= 2 && x < WIDTH - 2;
                core[static_cast<std::size_t>(y * WIDTH + x)] = (inside && a[static_cast<std::size_t>(y * WIDTH + x)] >= INK) ? 1 : 0;
            }
        }
        std::string letters;
        for (char c : words) {
            if (c != ' ') {
                letters += c;
            }
        }
        const auto segs = match(pieces(core), letters.size());
        if (!segs) {
            return {};
        }
        // the label's own line, which may slope: a letter keeps only how far it stands off that line
        const std::size_t n = segs->size();
        std::vector<double> feet(n), mids(n);
        for (std::size_t i = 0; i < n; ++i) {
            const auto [s, e] = (*segs)[i];
            int last = -1;
            for (int y = 0; y < HEIGHT; ++y) {
                for (int x = s; x < e; ++x) {
                    if (maskAt(core, WIDTH, y, x)) {
                        last = y;
                    }
                }
            }
            feet[i] = last;
            mids[i] = (s + e) / 2.0;
        }
        double slope = 0, base = feet[0];
        if (n > 1) {
            double mx = 0, my = 0;
            for (std::size_t i = 0; i < n; ++i) {
                mx += mids[i];
                my += feet[i];
            }
            mx /= static_cast<double>(n);
            my /= static_cast<double>(n);
            double sxy = 0, sxx = 0;
            for (std::size_t i = 0; i < n; ++i) {
                sxy += (mids[i] - mx) * (feet[i] - my);
                sxx += (mids[i] - mx) * (mids[i] - mx);
            }
            slope = sxy / sxx;
            base = my - slope * mx;
        }

        std::map<char, Glyph> out;
        for (std::size_t i = 0; i < n; ++i) {
            const char ch = letters[i];
            const auto [s, e] = (*segs)[i];
            int x0 = i == 0 ? s - 1 : std::max(s - 1, floorDiv((*segs)[i - 1].second + s, 2));
            int x1 = i == n - 1 ? e + 1 : std::min(e + 1, floorDiv(e + (*segs)[i + 1].first, 2));
            x0 = std::max(x0, 1);
            x1 = std::min(x1, WIDTH - 1);
            Mask own(core.size(), 0);
            for (int y = 0; y < HEIGHT; ++y) {
                for (int x = s; x < e; ++x) {
                    own[static_cast<std::size_t>(y * WIDTH + x)] = core[static_cast<std::size_t>(y * WIDTH + x)];
                }
            }
            const Mask touching = grow(own, WIDTH, HEIGHT), below = belowRight(own, WIDTH, HEIGHT);
            int firstRow = -1, lastRow = -1;
            for (int y = 0; y < HEIGHT; ++y) {
                for (int x = 0; x < WIDTH; ++x) {
                    if (maskAt(own, WIDTH, y, x)) {
                        firstRow = firstRow < 0 ? y : firstRow;
                        lastRow = y;
                    }
                }
            }
            const int y0 = std::max(firstRow - 1, 0), y1 = std::min(lastRow + 2, HEIGHT - 1);
            if (poor().count({ name, ch }) || out.count(ch)) {
                continue;
            }
            Glyph g;
            g.donor = name;
            g.w = x1 - x0;
            g.h = y1 - y0 + 1;
            g.px.assign(static_cast<std::size_t>(g.w * g.h), -1);
            g.core.assign(static_cast<std::size_t>(g.w * g.h), 0);
            int cl = -1, cr = -1, rt = -1, rb = -1;
            for (int y = y0; y <= y1; ++y) {
                for (int x = x0; x < x1; ++x) {
                    const auto k = static_cast<std::size_t>(y * WIDTH + x);
                    const bool take = own[k] || (touching[k] && a[k] >= EDGE) || (below[k] && a[k] <= SHADE);
                    if (take) {
                        g.at(y - y0, x - x0) = idx[k];
                    }
                    if (own[k]) {
                        g.coreAt(y - y0, x - x0) = 1;
                        const int gx = x - x0, gy = y - y0;
                        cl = cl < 0 ? gx : std::min(cl, gx);
                        cr = std::max(cr, gx);
                        rt = rt < 0 ? gy : std::min(rt, gy);
                        rb = std::max(rb, gy);
                    }
                }
            }
            g.left = cl;
            g.right = cr;
            g.top = rt;
            g.foot = rb;
            g.sit = roundHalfEven(lastRow - (base + slope * (s + e) / 2.0));
            out.emplace(ch, std::move(g));
        }
        return out;
    }

    /// Drop the edge and shadow pixels no longer next to the letter.
    void tidy(Glyph& g) {
        const Mask touching = grow(g.core, g.w, g.h), below = belowRight(g.core, g.w, g.h);
        for (std::size_t k = 0; k < g.px.size(); ++k) {
            if (!touching[k] && !below[k]) {
                g.px[k] = -1;
            }
        }
    }

    /// Rub out rows y0 to y1 and columns x0 to x1 of a letter (its own pixels, ends included).
    void erase(Glyph& g, int y0, int y1, int x0, int x1) {
        y0 = std::max(y0, 0);
        x0 = std::max(x0, 0);
        for (int y = y0; y <= std::min(y1, g.h - 1); ++y) {
            for (int x = x0; x <= std::min(x1, g.w - 1); ++x) {
                g.coreAt(y, x) = 0;
                g.at(y, x) = -1;
            }
        }
        tidy(g);
    }

    std::vector<uint8_t> blankPlate(const std::vector<uint8_t>& ncr, bool flip) {
        std::vector<uint8_t> px = ncr;
        for (int y = LETTERS_Y0; y < LETTERS_Y1; ++y) {
            for (int x = LETTERS_X0; x < LETTERS_X1; ++x) {
                px[static_cast<std::size_t>(y * WIDTH + x)]
                    = ncr[static_cast<std::size_t>(y * WIDTH + MARGIN_X0 + (x - LETTERS_X0) % (MARGIN_X1 - MARGIN_X0))];
            }
        }
        if (flip) {
            for (int y = 0; y < HEIGHT; ++y) {
                std::reverse(px.begin() + y * WIDTH, px.begin() + (y + 1) * WIDTH);
            }
        }
        return px;
    }

    std::string upper(const std::string& s) {
        std::string out = s;
        for (char& c : out) {
            c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        }
        return out;
    }

    std::string donorList(const Style& style) {
        std::string out;
        for (const auto& d : style.donors) {
            out += (out.empty() ? "" : ", ") + d;
        }
        return out;
    }

    struct Placed {
        std::optional<Glyph> glyph; ///< nullopt: a word space
        int x = 0;
    };

    struct Layout {
        std::vector<Placed> placed;
        std::string error;
        int gap = 0;
        int space = 0;
    };

    /// (letter, its core's left column) for each character, the line centred; an error if it won't fit.
    Layout layOut(const Letters& letters, const std::string& text, const Style& style) {
        Layout out;
        std::vector<std::optional<Glyph>> chosen;
        for (char ch : text) {
            if (ch == ' ') {
                chosen.emplace_back(std::nullopt);
                continue;
            }
            auto g = letterFor(ch, style, letters);
            if (!g) {
                out.error = std::string("no '") + ch + "' among " + donorList(style);
                return out;
            }
            chosen.emplace_back(std::move(g));
        }
        const int room = TEXT_X1 - TEXT_X0;
        for (int gap = style.gap; gap > 0; --gap) {
            for (int space = style.space; space > 2; --space) {
                int width = gap * (static_cast<int>(chosen.size()) - 1);
                for (const auto& g : chosen) {
                    width += g ? g->width() : space;
                }
                if (width <= room) {
                    int x = TEXT_X0 + floorDiv(room - width, 2);
                    for (auto& g : chosen) {
                        const int advance = (g ? g->width() : space) + gap;
                        out.placed.push_back({ std::move(g), x });
                        x += advance;
                    }
                    out.gap = gap;
                    out.space = space;
                    return out;
                }
            }
        }
        out.error = "'" + text + "' is too wide in " + (style.donors.empty() ? std::string("these") : style.donors.front()) + "'s letters";
        return out;
    }

} // namespace

const std::vector<Donor>& donors() {
    static const std::vector<Donor> list = {
        { "wm_abbey", "ABBEY", "Abbey" }, { "wm_arroy", "ARROYO", "Arroyo" }, { "wm_navar", "NAVARRO", "Navarro" },
        { "wm_enclv", "THE ENCLAVE", "The Enclave" }, { "wm_epa", "EPA", "EPA" }, { "wm_gecko", "GECKO", "Gecko" },
        { "wm_hills", "BROKEN HILLS", "Broken Hills" }, { "wm_klam", "KLAMATH", "Klamath" },
        { "wm_mltry", "M L TARY BASE", "Military Base" }, { "wm_modoc", "MODOC", "Modoc" }, { "wm_ncr", "NCR", "NCR" },
        { "wm_red", "REDDING", "Redding" }, { "wm_reno", "NEW RENO", "New Reno" },
        { "wm_sanfn", "SAN FRANCISCO", "San Francisco" }, { "wm_vlt13", "VAULT 13", "Vault 13" },
        { "wm_vlt15", "VAULT 15", "Vault 15" }, { "wm_vltct", "VAULT CITY", "Vault City" }, { "wm_raid", "RAIDERS", "Raiders" },
    };
    return list;
}

const std::vector<std::pair<std::string, std::vector<std::string>>>& sizes() {
    static const std::vector<std::pair<std::string, std::vector<std::string>>> list = {
        { "big", { "wm_gecko", "wm_modoc", "wm_epa", "wm_ncr", "wm_abbey", "wm_red" } },
        { "middle", { "wm_raid", "wm_reno", "wm_arroy", "wm_navar", "wm_vlt13", "wm_vlt15", "wm_klam" } },
        { "small", { "wm_enclv", "wm_vltct", "wm_klam", "wm_sanfn" } },
        { "narrow", { "wm_hills", "wm_mltry", "wm_sanfn" } },
    };
    return list;
}

const std::vector<std::string>& sizeDonors(const std::string& size) {
    static const std::vector<std::string> none;
    for (const auto& [name, list] : sizes()) {
        if (name == size) {
            return list;
        }
    }
    return none;
}

std::string sizeOf(const std::string& donor) {
    for (const auto& [name, list] : sizes()) {
        if (std::find(list.begin(), list.end(), donor) != list.end()) {
            return name;
        }
    }
    return {};
}

Source loadSource(resource::GameResources& resources) {
    Source source;
    const Pal* pal = nullptr;
    try {
        pal = resources.repository().load<Pal>("color.pal");
    } catch (const std::exception&) {
        pal = nullptr;
    }
    if (pal == nullptr) {
        throw std::runtime_error("The game's color.pal isn't mounted.");
    }
    for (int i = 0; i < 256; ++i) {
        const auto& c = pal->palette()[static_cast<std::size_t>(i)];
        source.palette[static_cast<std::size_t>(i)] = { c.r, c.g, c.b };
    }
    for (const auto& donor : donors()) {
        const Frm* frm = nullptr;
        try {
            frm = resources.repository().load<Frm>(std::string("art/intrface/") + donor.name + ".frm");
        } catch (const std::exception&) {
            frm = nullptr;
        }
        if (frm == nullptr || frm->directions().empty() || frm->directions().front().frames().empty()) {
            continue;
        }
        const Frame& frame = frm->directions().front().frames().front();
        if (frame.width() != WIDTH || frame.height() != HEIGHT) {
            continue;
        }
        const uint8_t* data = const_cast<Frame&>(frame).data();
        source.labels[donor.name] = std::vector<uint8_t>(data, data + WIDTH * HEIGHT);
    }
    if (!source.labels.count(PLATE)) {
        throw std::runtime_error("The game has no art/intrface/wm_ncr.frm, the label every new one is painted on.");
    }
    return source;
}

Letters::Letters(const Source& source) {
    for (int i = 0; i < 256; ++i) {
        for (int c = 0; c < 3; ++c) {
            const int v = source.palette[static_cast<std::size_t>(i)][static_cast<std::size_t>(c)];
            _rgb[static_cast<std::size_t>(i)][static_cast<std::size_t>(c)] = static_cast<uint8_t>(std::min(255, (v << 2) | (v >> 4)));
        }
    }
    for (const auto& slot : animatedSlots()) {
        for (std::size_t k = 0; k < slot.colours.size(); ++k) {
            _rgb[static_cast<std::size_t>(slot.first) + k] = slot.colours[k];
        }
    }
    const auto pale = paleness(_rgb);
    _labels = source.labels;
    for (const auto& donor : donors()) {
        const auto it = source.labels.find(donor.name);
        if (it != source.labels.end()) {
            _glyphs[donor.name] = cutDonor(donor.name, donor.words, it->second, pale);
        }
    }
    const auto ncr = source.labels.find(PLATE);
    if (ncr == source.labels.end()) {
        throw std::runtime_error("no wm_ncr.frm to paint on");
    }
    _plate = blankPlate(ncr->second, false);
    _flipped = blankPlate(ncr->second, true);
}

const std::map<char, Glyph>& Letters::of(const std::string& donor) const {
    static const std::map<char, Glyph> none;
    const auto it = _glyphs.find(donor);
    return it == _glyphs.end() ? none : it->second;
}

bool Letters::has(const std::string& donor) const {
    return _labels.count(donor) != 0;
}

std::vector<std::string> Letters::missing() const {
    std::vector<std::string> out;
    for (const auto& donor : donors()) {
        if (!has(donor.name)) {
            out.emplace_back(donor.name);
        }
    }
    return out;
}

const std::vector<uint8_t>& Letters::label(const std::string& donor) const {
    static const std::vector<uint8_t> none;
    const auto it = _labels.find(donor);
    return it == _labels.end() ? none : it->second;
}

namespace {

    /// left and right again from the core, after columns were taken away or added (top and foot stay: the
    /// foot sits the letter on the line)
    void rebound(Glyph& g) {
        int cl = -1, cr = -1;
        for (int y = 0; y < g.h; ++y) {
            for (int x = 0; x < g.w; ++x) {
                if (g.coreAt(y, x)) {
                    cl = cl < 0 ? x : std::min(cl, x);
                    cr = std::max(cr, x);
                }
            }
        }
        if (cl >= 0) {
            g.left = cl;
            g.right = cr;
        }
    }

    /// The colour most of a letter's core is painted.
    int inkOf(const Glyph& g) {
        std::map<int, int> count;
        for (std::size_t k = 0; k < g.px.size(); ++k) {
            if (g.core[k] && g.px[k] >= 0) {
                ++count[g.px[k]];
            }
        }
        int best = -1, most = 0;
        for (const auto& [v, n] : count) {
            if (n > most) {
                most = n;
                best = v;
            }
        }
        return best;
    }

    /// The row where an R's or a P's bowl closes: in the middle third, the row with most core right of the stem.
    int barOf(const Glyph& g) {
        const int from = g.top + (g.foot - g.top) / 3, to = g.top + 2 * (g.foot - g.top) / 3;
        int bar = from, most = -1;
        for (int r = from; r <= to; ++r) {
            int n = 0;
            for (int x = g.left + STROKE; x <= g.right; ++x) {
                n += g.coreAt(r, x) ? 1 : 0;
            }
            if (n > most) {
                most = n;
                bar = r;
            }
        }
        return bar;
    }

    /// Row sy of src written over row y of g: its letter and its edge, where it has them.
    void copyRow(Glyph& g, int y, const Glyph& src, int sy, int x0) {
        if (y < 0 || y >= g.h || sy < 0 || sy >= src.h) {
            return;
        }
        for (int x = std::max(x0, 0); x < std::min(g.w, src.w); ++x) {
            const int v = src.at(sy, x);
            if (v >= 0 && (g.at(y, x) < 0 || src.coreAt(sy, x))) {
                g.at(y, x) = v;
            }
            if (src.coreAt(sy, x)) {
                g.coreAt(y, x) = 1;
            }
        }
    }

    /// Row y of g emptied from column x0 on.
    void clearRow(Glyph& g, int y, int x0) {
        if (y < 0 || y >= g.h) {
            return;
        }
        for (int x = std::max(x0, 0); x < g.w; ++x) {
            g.at(y, x) = -1;
            g.coreAt(y, x) = 0;
        }
    }

    /// A letter's height: its core from top to foot (its rows may have gaps, as the label's speckle leaves them).
    int heightOf(const Glyph& g) {
        return g.foot - g.top + 1;
    }

    /// The colour a letter's shade is painted (below and right of its core), or -1 when it has none.
    int shadeOf(const Glyph& g) {
        std::map<int, int> count;
        for (int y = 1; y < g.h; ++y) {
            for (int x = 1; x < g.w; ++x) {
                if (!g.coreAt(y, x) && g.coreAt(y - 1, x - 1) && g.at(y, x) >= 0) {
                    ++count[g.at(y, x)];
                }
            }
        }
        int best = -1, most = 0;
        for (const auto& [v, n] : count) {
            if (n > most) {
                most = n;
                best = v;
            }
        }
        return best;
    }

    /// Pixel (y, x) painted as the letter's ink, with its shade below and right where nothing of the letter is.
    void ink(Glyph& g, int y, int x, int colour, int shade) {
        if (y < 0 || y >= g.h || x < 0 || x >= g.w) {
            return;
        }
        g.at(y, x) = colour;
        g.coreAt(y, x) = 1;
        if (shade >= 0 && y + 1 < g.h && x + 1 < g.w && !g.coreAt(y + 1, x + 1)) {
            g.at(y + 1, x + 1) = shade;
        }
    }

    /// The middle height of a label's letters (its own letters are all of a size; one letter's top or foot may
    /// take in a pale speck of the plate).
    int labelHeight(const std::map<char, Glyph>& have) {
        std::vector<int> heights;
        for (const auto& [ch, g] : have) {
            heights.push_back(heightOf(g));
        }
        if (heights.empty()) {
            return 0;
        }
        std::sort(heights.begin(), heights.end());
        return heights[heights.size() / 2];
    }

    /// The middle width of a label's letters (its I's left out, being a stem only).
    int labelWidth(const std::map<char, Glyph>& have) {
        std::vector<int> widths;
        for (const auto& [ch, g] : have) {
            if (ch != 'I') {
                widths.push_back(g.width());
            }
        }
        if (widths.empty()) {
            return 0;
        }
        std::sort(widths.begin(), widths.end());
        return widths[widths.size() / 2];
    }

    /// A letter drawn again fy times as tall and fx times as wide, its pixels taken nearest for nearest (they are
    /// palette indexes).
    Glyph scaled(const Glyph& s, double fy, double fx) {
        Glyph g;
        g.donor = s.donor;
        g.h = std::max(1, static_cast<int>(std::lround(s.h * fy)));
        g.w = std::max(1, static_cast<int>(std::lround(s.w * fx)));
        g.px.assign(static_cast<std::size_t>(g.w * g.h), -1);
        g.core.assign(static_cast<std::size_t>(g.w * g.h), 0);
        for (int y = 0; y < g.h; ++y) {
            const int sy = std::min(s.h - 1, static_cast<int>((y + 0.5) / fy));
            for (int x = 0; x < g.w; ++x) {
                const int sx = std::min(s.w - 1, static_cast<int>((x + 0.5) / fx));
                g.at(y, x) = s.at(sy, sx);
                g.coreAt(y, x) = s.coreAt(sy, sx) ? 1 : 0;
            }
        }
        int rt = -1, rb = -1;
        for (int y = 0; y < g.h; ++y) {
            for (int x = 0; x < g.w; ++x) {
                if (g.coreAt(y, x)) {
                    rt = rt < 0 ? y : rt;
                    rb = y;
                }
            }
        }
        g.top = std::max(rt, 0);
        g.foot = std::max(rb, 0);
        rebound(g);
        g.sit = roundHalfEven(s.sit * fy);
        tidy(g);
        return g;
    }

    /// The letters of a style's first label that the game has (its words' letters come from it first), or none.
    const std::map<char, Glyph>* styleLabel(const Style& style, const Letters& letters) {
        for (const auto& donor : style.donors) {
            if (!letters.of(donor).empty()) {
                return &letters.of(donor);
            }
        }
        return nullptr;
    }

} // namespace

std::optional<Glyph> madeFrom(char ch, const std::map<char, Glyph>& have) {
    const auto o = have.find('O');
    if (ch == 'C' && o != have.end()) {
        Glyph g = o->second;
        erase(g, g.top + STROKE, g.foot - STROKE, g.right - STROKE + 1, g.w - 1);
        return g;
    }
    if (ch == 'U' && o != have.end()) {
        Glyph g = o->second;
        erase(g, 0, g.top + STROKE - 1, g.left + STROKE, g.right - STROKE);
        return g;
    }
    if (ch == 'D' && o != have.end()) {
        Glyph g = o->second;
        // the left side upright from top to foot, its corners square: each missing pixel takes the colour of
        // the stroke beside it
        for (int y = g.top; y <= g.foot; ++y) {
            for (int x : { g.left, g.left + 1 }) {
                if (g.coreAt(y, x)) {
                    continue;
                }
                const int around[4][2] = { { y + 1, x }, { y - 1, x }, { y, x + 1 }, { y, x - 1 } };
                for (const auto& p : around) {
                    const int yy = p[0], xx = p[1];
                    if (yy >= 0 && yy < g.h && xx >= 0 && xx < g.w && g.coreAt(yy, xx)) {
                        if (x == g.left || y == g.top || y == g.foot) {
                            g.at(y, x) = g.at(yy, xx);
                            g.coreAt(y, x) = 1;
                        }
                        break;
                    }
                }
            }
        }
        tidy(g);
        return g;
    }
    if (ch == 'P' && have.count('R')) {
        Glyph g = have.at('R');
        erase(g, barOf(g) + 1, g.h - 1, g.left + STROKE, g.w - 1);
        return g;
    }
    if (ch == '0' && o != have.end()) {
        return o->second;
    }
    if (ch == 'B' && (have.count('P') || have.count('R'))) {
        // a P with its bowl again below it
        const Glyph p = have.count('P') ? have.at('P') : *madeFrom('P', have);
        Glyph g = p;
        const int bar = barOf(p), d = p.foot - bar;
        for (int y = bar + 1; y <= p.foot + 1; ++y) {
            clearRow(g, y, p.left + STROKE);
        }
        for (int y = p.foot + 1; y > bar; --y) {
            copyRow(g, y, p, y - d, p.left + STROKE);
        }
        tidy(g);
        rebound(g);
        return g;
    }
    if (ch == 'K' && have.count('R')) {
        // an R's upright and leg, the bowl given up for the leg turned upward
        const Glyph& r = have.at('R');
        Glyph g = r;
        const int bar = barOf(r), legTop = bar + 1, legFoot = r.foot;
        for (int y = 0; y <= bar; ++y) {
            clearRow(g, y, r.left + STROKE);
        }
        if (legFoot > legTop && bar > r.top) {
            for (int y = r.top; y <= bar; ++y) {
                const int sy = legFoot - (y - r.top) * (legFoot - legTop) / (bar - r.top);
                copyRow(g, y, r, sy, r.left + STROKE);
            }
        }
        tidy(g);
        rebound(g);
        return g;
    }
    if (ch == 'L' && have.count('E')) {
        Glyph g = have.at('E');
        erase(g, 0, g.foot - STROKE, g.left + STROKE, g.w - 1);
        rebound(g);
        return g;
    }
    if (ch == 'I') {
        // a stem, from a letter that stands on one: its right edge keeps the colour of the edge beside it
        for (char from : { 'L', 'E', 'F', 'P', 'R', 'D', 'B', 'K', 'N', 'H' }) {
            const auto it = have.find(from);
            if (it == have.end()) {
                continue;
            }
            const Glyph& s = it->second;
            Glyph g = s;
            const int edge = s.left + STROKE;
            int fade = -1;
            for (int y = s.top; y <= s.foot && fade < 0; ++y) {
                if (edge < s.w && !s.coreAt(y, edge) && s.at(y, edge) >= 0) {
                    fade = s.at(y, edge);
                }
            }
            const int colour = inkOf(s);
            for (int y = 0; y < g.h; ++y) {
                clearRow(g, y, edge);
                if (fade >= 0 && edge < g.w && y >= s.top && y <= s.foot) {
                    g.at(y, edge) = fade;
                }
                for (int x = s.left; x < edge && y >= s.top && y <= s.foot; ++x) {
                    if (!g.coreAt(y, x)) {
                        g.at(y, x) = colour;
                        g.coreAt(y, x) = 1;
                    }
                }
            }
            tidy(g);
            rebound(g);
            return g;
        }
    }
    if (ch == 'J' && (have.count('U') || o != have.end())) {
        // a U whose left side is cut down to the hook
        Glyph g = have.count('U') ? have.at('U') : *madeFrom('U', have);
        erase(g, 0, g.top + 2 * (g.foot - g.top) / 3, 0, g.left + STROKE - 1);
        rebound(g);
        return g;
    }
    if (ch == 'Q' && o != have.end()) {
        // an O with a short tail across its foot on the right
        Glyph g = o->second;
        const int colour = inkOf(g), shade = shadeOf(g);
        for (int k = 0; k < 3; ++k) {
            const int y = g.foot - 1 + k, x = g.right - 2 + k;
            for (int dx = 0; dx < STROKE; ++dx) {
                ink(g, y, x + dx, colour, shade);
            }
        }
        rebound(g);
        return g;
    }
    if (ch == 'X' && have.count('V')) {
        // a V pressed into the top half, and the same turned over below it
        const Glyph& v = have.at('V');
        Glyph g = v;
        const int top = v.top, foot = v.foot, mid = (top + foot) / 2;
        for (int y = top; y <= foot + 1; ++y) {
            clearRow(g, y, 0);
        }
        for (int y = top; y <= foot; ++y) {
            const int sy = y <= mid ? top + (y - top) * (foot - top) / std::max(1, mid - top)
                                    : top + (foot - y) * (foot - top) / std::max(1, foot - mid - 1);
            copyRow(g, y, v, std::min(sy, foot), 0);
        }
        tidy(g);
        rebound(g);
        return g;
    }
    if (ch == 'Z' && have.count('N')) {
        // in an N's box and colours: bars at top and foot, and the stroke from the top's right end to the foot's left
        const Glyph& n = have.at('N');
        Glyph g = n;
        for (int y = 0; y < g.h; ++y) {
            clearRow(g, y, 0);
        }
        const int colour = inkOf(n), shade = shadeOf(n), span = std::max(1, n.foot - n.top);
        const int run = std::max(0, n.right - n.left + 1 - STROKE);
        for (int y = n.top; y <= n.foot; ++y) {
            if (y < n.top + STROKE || y > n.foot - STROKE) {
                for (int x = n.left; x <= n.right; ++x) {
                    ink(g, y, x, colour, shade);
                }
            }
            const int x0 = n.left + (n.foot - y) * run / span;     // the stroke: top right to foot left
            for (int dx = 0; dx < STROKE; ++dx) {
                ink(g, y, x0 + dx, colour, shade);
            }
        }
        rebound(g);
        return g;
    }
    if (ch == 'F' && have.count('E')) {
        Glyph g = have.at('E');
        erase(g, g.foot - STROKE + 1, g.h - 1, g.left + STROKE, g.w - 1);
        return g;
    }
    if (ch == 'W' && have.count('V')) {
        const Glyph& v = have.at('V');
        const int shift = v.width() - 2;
        Glyph g = v;
        g.w = v.w + shift;
        g.px.assign(static_cast<std::size_t>(g.w * g.h), -1);
        g.core.assign(static_cast<std::size_t>(g.w * g.h), 0);
        for (int y = 0; y < v.h; ++y) {
            for (int x = 0; x < v.w; ++x) {
                g.at(y, x) = v.at(y, x);
                g.coreAt(y, x) = v.coreAt(y, x) ? 1 : 0;
            }
        }
        for (int y = 0; y < v.h; ++y) {
            for (int x = 0; x < v.w; ++x) {
                if (v.at(y, x) >= 0 && (g.at(y, x + shift) < 0 || v.coreAt(y, x))) {
                    g.at(y, x + shift) = v.at(y, x);
                    g.coreAt(y, x + shift) = (g.coreAt(y, x + shift) || v.coreAt(y, x)) ? 1 : 0;
                }
            }
        }
        g.right = v.right + shift;
        return g;
    }
    return std::nullopt;
}

std::optional<Glyph> letterFor(char ch, const Style& style, const Letters& letters) {
    for (const auto& [want, donor] : style.prefer) {
        if (want != ch) {
            continue;
        }
        const auto& have = letters.of(donor);
        if (const auto it = have.find(ch); it != have.end()) {
            return it->second;
        }
        if (auto made = madeFrom(ch, have)) {
            return made;
        }
    }
    for (const auto& donor : style.donors) {
        const auto& have = letters.of(donor);
        if (const auto it = have.find(ch); it != have.end()) {
            return it->second;
        }
    }
    for (const auto& donor : style.donors) {
        if (auto made = madeFrom(ch, letters.of(donor))) {
            return made;
        }
    }
    if (!style.borrow) {
        return std::nullopt;
    }
    // none of the style's labels has it or can make it: the nearest in height of any label's, drawn at the style's
    const auto* own = styleLabel(style, letters);
    const int height = own ? labelHeight(*own) : 0, width = own ? labelWidth(*own) : 0;
    std::optional<Glyph> best;
    int bestHeight = 0, bestWidth = 0;
    for (const auto& donor : donors()) {
        const auto& have = letters.of(donor.name);
        std::optional<Glyph> g;
        if (const auto it = have.find(ch); it != have.end()) {
            g = it->second;
        } else {
            g = madeFrom(ch, have);
        }
        const int h = labelHeight(have);
        if (g && h > 0 && (!best || std::abs(h - height) < std::abs(bestHeight - height))) {
            best = std::move(g);
            bestHeight = h;
            bestWidth = labelWidth(have);
        }
    }
    // drawn at the style's height, and as broad for its height as the style's letters are for theirs
    if (best && height > 0 && heightOf(*best) != height) {
        const double fy = static_cast<double>(height) / heightOf(*best);
        const double fx = width > 0 && bestWidth > 0 ? fy * (static_cast<double>(width) / height) / (static_cast<double>(bestWidth) / bestHeight) : fy;
        best = scaled(*best, fy, fx);
    }
    if (best) {
        best->sit = 0; // its own label's slope is no part of this one: it sits on the line
    }
    return best;
}

Label render(const Letters& letters, const std::string& words, const Style& style) {
    Label label;
    const std::string text = upper(words);
    Layout layout = layOut(letters, text, style);
    if (!layout.error.empty()) {
        label.error = layout.error;
        return label;
    }
    std::vector<const Placed*> set;
    for (const auto& p : layout.placed) {
        if (p.glyph) {
            set.push_back(&p);
        }
    }
    if (set.empty()) {
        label.error = "no letters to set";
        return label;
    }
    std::vector<int> heights;
    for (const auto* p : set) {
        heights.push_back(p->glyph->foot - p->glyph->top + 1);
    }
    std::sort(heights.begin(), heights.end());
    const std::size_t m = heights.size();
    // numpy's median, then int(): the middle one, or the mean of the middle two, cut to a whole number
    const double median = m % 2 ? heights[m / 2] : (heights[m / 2 - 1] + heights[m / 2]) / 2.0;
    const int line = floorDiv(HEIGHT + static_cast<int>(median), 2) - 1;
    label.pixels = letters.plate(style.flip);
    const int first = set.front()->x, last = set.back()->x;
    for (const auto* p : set) {
        const Glyph& g = *p->glyph;
        const int drop = last == first ? 0 : roundHalfEven(static_cast<double>(style.tilt) * (p->x - first) / (last - first));
        for (int y = 0; y < g.h; ++y) {
            for (int c = 0; c < g.w; ++c) {
                const int v = g.at(y, c);
                const int ty = line + g.sit + drop + (y - g.foot), tx = p->x + (c - g.left);
                if (v >= 0 && ty >= 1 && ty < HEIGHT - 1 && tx >= TEXT_X0 - 1 && tx <= TEXT_X1 + 1) {
                    label.pixels[static_cast<std::size_t>(ty * WIDTH + tx)] = static_cast<uint8_t>(v);
                }
            }
        }
    }
    label.ok = true;
    label.gap = layout.gap;
    label.space = layout.space;
    return label;
}

std::optional<Style> defaultStyle(const Letters& letters, const std::string& words) {
    const std::string text = upper(words);
    const uint32_t key = crc32(reinterpret_cast<const uint8_t*>(text.data()), text.size());
    auto styleOf = [&](const char* size) {
        const auto& list = sizeDonors(size);
        const std::size_t k = key % list.size();
        Style style;
        style.donors.assign(list.begin() + static_cast<std::ptrdiff_t>(k), list.end());
        style.donors.insert(style.donors.end(), list.begin(), list.begin() + static_cast<std::ptrdiff_t>(k));
        style.gap = std::string(size) == "middle" ? 3 : 2;
        return style;
    };
    // a size whose own labels set every letter first
    for (const char* size : { "middle", "small", "narrow" }) {
        Style style = styleOf(size);
        style.borrow = false;
        if (layOut(letters, text, style).error.empty()) {
            style.borrow = true;
            return style;
        }
    }
    // else the size that borrows the fewest letters from another, drawn at its height
    std::optional<Style> best;
    int fewest = 0;
    for (const char* size : { "middle", "small", "narrow" }) {
        Style style = styleOf(size);
        if (!layOut(letters, text, style).error.empty()) {
            continue;
        }
        Style own = style;
        own.borrow = false;
        int borrowed = 0;
        for (char ch : text) {
            borrowed += ch != ' ' && !letterFor(ch, own, letters) ? 1 : 0;
        }
        if (!best || borrowed < fewest) {
            best = style;
            fewest = borrowed;
        }
    }
    return best;
}

std::vector<uint8_t> frmBytes(const std::vector<uint8_t>& pixels) {
    std::vector<uint8_t> out;
    auto u16 = [&out](uint32_t v) {
        out.push_back(static_cast<uint8_t>(v >> 8));
        out.push_back(static_cast<uint8_t>(v));
    };
    auto u32 = [&](uint32_t v) {
        u16(v >> 16);
        u16(v & 0xFFFF);
    };
    u32(4);  // version
    u16(10); // frames per second
    u16(0);  // action frame
    u16(1);  // frames per direction
    for (int i = 0; i < 12; ++i) {
        u16(0); // every direction's shift, x then y
    }
    for (int i = 0; i < 6; ++i) {
        u32(0); // every direction shows the one frame
    }
    u32(12 + WIDTH * HEIGHT);
    u16(WIDTH);
    u16(HEIGHT);
    u32(WIDTH * HEIGHT);
    u16(0);
    u16(0);
    out.insert(out.end(), pixels.begin(), pixels.end());
    return out;
}

uint32_t crc32(const uint8_t* data, std::size_t size) {
    static const auto table = [] {
        std::array<uint32_t, 256> t{};
        for (uint32_t i = 0; i < 256; ++i) {
            uint32_t c = i;
            for (int k = 0; k < 8; ++k) {
                c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            }
            t[i] = c;
        }
        return t;
    }();
    uint32_t crc = 0xFFFFFFFFu;
    for (std::size_t i = 0; i < size; ++i) {
        crc = table[(crc ^ data[i]) & 0xFF] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

} // namespace geck::townlabel
