#pragma once

#include <SFML/Graphics/Color.hpp>
#include <SFML/Graphics/Sprite.hpp>

#include <cstdint>
#include <memory>
#include <vector>

namespace geck {

class Object;

/// What a tool wants ghosted under the cursor, in engine terms (tile ids, PIDs, hex
/// positions) — never SFML draws. Tools return this from ITool::buildPreview(); the host
/// lowers it to sprites via pattern::buildTileSprite / pattern::buildSpriteObject with
/// the standard ghost alpha, so plugin tools (which cannot construct sprites) and native
/// tools share one preview channel and one art pipeline.
struct ToolPreviewSpec {
    struct Tile {
        int tileIndex = -1;
        uint16_t tileId = 0;
        /// The tile the square would lose (an eraser's hover): drawn tinted red, over everything.
        bool erase = false;
    };
    struct PlacedObject {
        uint32_t frmPid = 0;
        int hex = -1;
        uint32_t direction = 0;
    };

    std::vector<Tile> floorTiles;
    std::vector<PlacedObject> objects;
    std::vector<Tile> roofTiles;
    /// The hexes a brush covers (an eraser's or a spray's reach), drawn as tinted hexes over everything.
    std::vector<int> markHexes;
    bool markErase = false; ///< the marked hexes lose what is on them: red, else the editor's highlight

    [[nodiscard]] bool empty() const {
        return floorTiles.empty() && objects.empty() && roofTiles.empty() && markHexes.empty();
    }
};

/// The lowered, drawable form of a ToolPreviewSpec: the host resolves art and builds the
/// sprites; RenderingEngine just draws them (between the object layer and the roofs). The
/// overlay (the tiles an eraser would take away) is drawn after the roofs, so a roof marked
/// for erasing is not hidden by itself.
struct ToolPreview {
    std::vector<sf::Sprite> floorTiles;
    std::vector<std::shared_ptr<Object>> objects;
    std::vector<sf::Sprite> roofTiles;
    std::vector<sf::Sprite> overlay;
    std::vector<int> markHexes; ///< drawn after the overlay, as tinted hexes
    sf::Color markColor;

    [[nodiscard]] bool empty() const {
        return floorTiles.empty() && objects.empty() && roofTiles.empty() && overlay.empty() && markHexes.empty();
    }

    void clear() {
        floorTiles.clear();
        objects.clear();
        roofTiles.clear();
        overlay.clear();
        markHexes.clear();
    }
};

} // namespace geck
