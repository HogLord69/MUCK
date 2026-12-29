#include "ui/rendering/GraphicsConnection.h"

#include <SFML/Graphics/Texture.hpp>

namespace geck {

void openGraphicsConnection() {
    // An empty texture holds the connection. Never deleted, as Object's blank texture isn't: at exit the graphics
    // driver may be gone before the program's static objects are.
    [[maybe_unused]] static const auto* const held = new sf::Texture();
}

} // namespace geck
