#pragma once

#include <inttypes.h>
#include "util/Constants.h"

namespace geck {

class Tile {
private:
    uint16_t _floor;
    uint16_t _roof;

public:
    Tile(uint16_t floor, uint16_t roof);

    uint16_t getFloor() const;
    uint16_t getRoof() const;

    /// The whole word the map file has: the id with the game's marks in its top four bits (0x1000: this roof
    /// is not drawn, as over part of Fallout 1's Gun Runners). What is saved, so the marks are kept.
    uint16_t floorWord() const { return _floor; }
    uint16_t roofWord() const { return _roof; }

    void setFloor(uint16_t newFloor);
    void setRoof(uint16_t newRoof);
};

} // namespace geck
