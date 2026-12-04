#include <catch2/catch_test_macros.hpp>

#include <cctype>
#include <map>
#include <set>
#include <string>
#include <unordered_set>
#include <vector>

#include "format/map/Map.h"
#include "ui/tools/EraserBrushTool.h"
#include "ui/tools/RoadBrushTool.h"
#include "ui/tools/SprayTool.h"

using namespace geck;

namespace {

constexpr auto EMPTY = static_cast<uint16_t>(Map::EMPTY_TILE);

// ---------------------------------------------------------------- the road brush, on a map held in memory

// Tile ids: "roadNN" is 1000 + NN; nothing else (the Restoration Project's road10b and the like) is listed.
int fakeTileId(const std::string& name) {
    if (name.size() == 6 && name.rfind("road", 0) == 0 && std::isdigit(static_cast<unsigned char>(name[4]))
        && std::isdigit(static_cast<unsigned char>(name[5]))) {
        return 1000 + std::stoi(name.substr(4));
    }
    return -1;
}

uint16_t roadTile(int n) {
    return static_cast<uint16_t>(1000 + n);
}

struct RoadHarness {
    std::vector<uint16_t> floor = std::vector<uint16_t>(10000, EMPTY);
    int strokesBegun = 0;
    int strokesEnded = 0;
    int writes = 0;
    RoadBrushTool tool{ RoadBrushTool::Host{
        // a world position's x names the square directly, so a test can aim at any square
        .resolveTile = [](sf::Vector2f p) -> std::optional<int> {
            const int t = static_cast<int>(p.x);
            return t >= 0 && t < 10000 ? std::optional<int>(t) : std::nullopt;
        },
        .tileAt = [this](int t) { return floor[static_cast<size_t>(t)]; },
        .setTile = [this](int t, uint16_t id) {
            floor[static_cast<size_t>(t)] = id;
            ++writes; },
        .tileIdByName = [](const std::string& name) { return fakeTileId(name); },
        .beginStroke = [this](const std::string&) { ++strokesBegun; },
        .endStroke = [this]() { ++strokesEnded; },
        .sizeChanged = {},
    } };

    RoadHarness() {
        REQUIRE(tool.loadTiles());
    }
    uint16_t at(int col, int row) const { return floor[static_cast<size_t>(row * 100 + col)]; }
    void lay(int c0, int r0, int c1, int r1) {
        std::set<int> add;
        for (int r = r0; r <= r1; ++r) {
            for (int c = c0; c <= c1; ++c) {
                add.insert(r * 100 + c);
            }
        }
        tool.layRoad(add);
    }
};

ToolMouseEvent at(int tileIndex, std::optional<sf::Mouse::Button> button = sf::Mouse::Button::Left) {
    ToolMouseEvent e;
    e.worldPos = { static_cast<float>(tileIndex), 0.f };
    e.tileIndex = tileIndex;
    e.button = button;
    return e;
}

bool isSide(uint16_t id, int a, int b) {
    return id == roadTile(a) || id == roadTile(b);
}

} // namespace

TEST_CASE("The road brush lays Fallout 2's corners, sides and middle by which sides have road", "[brush][road]") {
    RoadHarness h;
    h.lay(40, 40, 44, 44);
    // N is row-1 (a square's top-left edge), E col-1 (top-right), S row+1, W col+1
    CHECK(h.at(40, 40) == roadTile(25)); // N + E open: the NE corner
    CHECK(h.at(44, 40) == roadTile(22)); // N + W: NW
    CHECK(h.at(40, 44) == roadTile(28)); // E + S: SE
    CHECK(h.at(44, 44) == roadTile(31)); // S + W: SW
    CHECK(isSide(h.at(42, 40), 23, 24)); // N side
    CHECK(isSide(h.at(40, 42), 26, 27)); // E side
    CHECK(isSide(h.at(42, 44), 29, 30)); // S side
    CHECK(isSide(h.at(44, 42), 32, 33)); // W side
    CHECK(h.at(42, 42) == roadTile(2));  // the middle
    CHECK(h.at(39, 42) == EMPTY);        // nothing outside the road
}

TEST_CASE("The road brush turns a corner with Fallout 2's bend tiles and joins new road to old", "[brush][road]") {
    RoadHarness h;
    h.lay(40, 30, 42, 50);               // a road along the rows
    CHECK(isSide(h.at(40, 40), 26, 27)); // its E edge, before the crossing road comes
    h.lay(30, 39, 50, 41);               // a road across it, laid as a second stroke
    // the old road's edge where the new one crosses it is road all round now: the middle
    CHECK(h.at(40, 40) == roadTile(2));
    // the four bends: road on all four sides and one corner without it; the tile has dirt at that vertex
    CHECK(h.at(40, 39) == roadTile(19)); // NE corner empty (col-1, row-1): dirt at the top vertex
    CHECK(h.at(42, 39) == roadTile(16)); // NW (col+1, row-1): the left vertex
    CHECK(h.at(40, 41) == roadTile(10)); // SE (col-1, row+1): the right vertex
    CHECK(h.at(42, 41) == roadTile(13)); // SW (col+1, row+1): the bottom vertex
}

TEST_CASE("The road brush fills a gap one square wide beside its stroke", "[brush][road]") {
    RoadHarness h;
    std::set<int> add;
    for (int r = 40; r <= 41; ++r) {
        for (const int c : { 40, 41, 43, 44 }) { // two strips with column 42 between them
            add.insert(r * 100 + c);
        }
    }
    h.tool.layRoad(add);
    CHECK(h.at(42, 40) != EMPTY);
    CHECK(h.at(42, 41) != EMPTY);
}

TEST_CASE("A road stroke is one undo batch, its brush is size + 1 squares, and [ ] size it", "[brush][road]") {
    RoadHarness h;
    CHECK(h.tool.size() == 2);
    CHECK(h.tool.footprint(50, 50).size() == 9);
    h.tool.onKeyPressed(ToolKeyEvent{ .code = sf::Keyboard::Key::RBracket, .modifiers = {} });
    CHECK(h.tool.size() == 3);
    CHECK(h.tool.footprint(50, 50).size() == 16);
    for (int i = 0; i < 10; ++i) {
        h.tool.onKeyPressed(ToolKeyEvent{ .code = sf::Keyboard::Key::LBracket, .modifiers = {} });
    }
    CHECK(h.tool.size() == RoadBrushTool::MIN_SIZE);

    // the hover ghosts the brush's squares
    const auto ghost = h.tool.buildPreview(at(5050, std::nullopt));
    CHECK(ghost.floorTiles.size() == 4);

    REQUIRE(h.tool.onMousePressed(at(5050)));
    h.tool.onMouseMoved(at(5055, std::nullopt));
    h.tool.onMouseMoved(at(5060, std::nullopt));
    REQUIRE(h.tool.onMouseReleased(at(5060)));
    CHECK(h.strokesBegun == 1);
    CHECK(h.strokesEnded == 1);
    // a quick drag leaves no holes: the line between the dabs is road too
    for (int c = 50; c <= 60; ++c) {
        INFO(c);
        CHECK(h.at(c, 50) != EMPTY);
    }
    // laying the same road again changes nothing
    const int writes = h.writes;
    h.lay(50, 50, 61, 51);
    CHECK(h.writes == writes);
}

TEST_CASE("The road brush won't run without Fallout 2's road tiles", "[brush][road]") {
    RoadBrushTool tool(RoadBrushTool::Host{
        .resolveTile = {},
        .tileAt = {},
        .setTile = {},
        .tileIdByName = [](const std::string& name) { return name == "road22" ? -1 : fakeTileId(name); },
        .beginStroke = {},
        .endStroke = {},
        .sizeChanged = {},
    });
    std::vector<std::string> missing;
    CHECK_FALSE(tool.loadTiles(&missing));
    CHECK(missing == std::vector<std::string>{ "road22" });
    CHECK_FALSE(tool.onMousePressed(at(5050)));
}

// ---------------------------------------------------------------- the spray

TEST_CASE("The spray puts its count on free hexes in reach, never stacking, one stroke one batch", "[brush][spray]") {
    std::vector<std::pair<uint32_t, int>> placed;
    int begun = 0;
    int ended = 0;
    SprayTool tool(SprayTool::Host{
                       .hexAt = [](sf::Vector2f) { return 1000; },
                       .hexesNear = [](sf::Vector2f, float) { return std::vector<int>{ 10, 11, 12, 13, 14 }; },
                       .occupied = [](const std::vector<int>&) { return std::unordered_set<int>{ 11 }; },
                       .place = [&placed](uint32_t pid, int hex) {
            placed.emplace_back(pid, hex);
            return true; },
                       .beginStroke = [&begun](const std::string&) { ++begun; },
                       .endStroke = [&ended]() { ++ended; },
                       .settingsChanged = {},
                   },
        /*seed*/ 7);

    // nothing to spray yet: the press is not taken
    CHECK_FALSE(tool.onMousePressed(at(0)));
    tool.setObject(0x02000123, 0x02000456);
    REQUIRE(tool.onMousePressed(at(0)));
    CHECK(placed.size() == 3);
    tool.dab({ 0.f, 0.f }); // a second dab: only one free hex is left in reach
    CHECK(placed.size() == 4);
    tool.dab({ 0.f, 0.f });
    CHECK(placed.size() == 4);
    tool.onMouseReleased(at(0));
    CHECK(begun == 1);
    CHECK(ended == 1);
    std::set<int> hexes;
    for (const auto& [pid, hex] : placed) {
        CHECK(pid == 0x02000123u);
        CHECK(hex != 11);
        hexes.insert(hex);
    }
    CHECK(hexes.size() == placed.size());

    // [ ] the spread, Shift with them how many
    tool.onKeyPressed(ToolKeyEvent{ .code = sf::Keyboard::Key::RBracket, .modifiers = {} });
    CHECK(tool.spread() == 5);
    tool.onKeyPressed(ToolKeyEvent{ .code = sf::Keyboard::Key::LBracket, .modifiers = { .shift = true } });
    CHECK(tool.count() == 2);
    // the hover: the piece under the cursor and the reach marked
    ToolMouseEvent hover = at(0, std::nullopt);
    hover.hexIndex = 1000;
    const auto spec = tool.buildPreview(hover);
    REQUIRE(spec.objects.size() == 1);
    CHECK(spec.objects[0].frmPid == 0x02000456u);
    CHECK(spec.markHexes.size() == 5);
    CHECK_FALSE(spec.markErase);
}

// ---------------------------------------------------------------- the eraser brush

TEST_CASE("The eraser brush erases each hex in reach once a stroke, and [ ] size it", "[brush][eraser]") {
    std::vector<int> asked;
    float lastRadius = 0.f;
    int begun = 0;
    int ended = 0;
    EraserBrushTool tool(EraserBrushTool::Host{
        .hexesNear = [&lastRadius](sf::Vector2f centre, float radius) {
            lastRadius = radius;
            const int c = static_cast<int>(centre.x);
            return std::vector<int> { c, c + 1, c + 2 }; },
        .eraseAtHexes = [&asked](const std::vector<int>& hexes) {
            asked.insert(asked.end(), hexes.begin(), hexes.end());
            return static_cast<int>(hexes.size()) * 2; // two objects on each
        },
        .beginStroke = [&begun](const std::string&) { ++begun; },
        .endStroke = [&ended]() { ++ended; },
        .sizeChanged = {},
    });

    REQUIRE(tool.onMousePressed(at(100)));
    tool.onMouseMoved(at(101, std::nullopt)); // overlaps: only hex 103 is new
    tool.onMouseMoved(at(101, std::nullopt));
    REQUIRE(tool.onMouseReleased(at(101)));
    CHECK(asked == std::vector<int>{ 100, 101, 102, 103 });
    CHECK(tool.erasedThisStroke() == 8);
    CHECK(begun == 1);
    CHECK(ended == 1);

    const float before = tool.radius();
    tool.onKeyPressed(ToolKeyEvent{ .code = sf::Keyboard::Key::RBracket, .modifiers = {} });
    CHECK(tool.radius() > before);
    const auto spec = tool.buildPreview(at(100, std::nullopt));
    CHECK(spec.markHexes.size() == 3);
    CHECK(spec.markErase);
    CHECK(lastRadius == tool.radius());
}
