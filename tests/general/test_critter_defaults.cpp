#include <catch2/catch_test_macros.hpp>

#include "format/map/ItemDefaults.h"

// A newly placed critter takes its hit points from its proto, as the engine
// gives them when it makes one: the game reads a map's critters as they are,
// and one saved with none is called "the remains of" when looked at.

using geck::MapObject;
using geck::Pro;

namespace {
Pro critterPro(uint32_t hitPoints, uint32_t bonus) {
    Pro pro{ std::filesystem::path("test.pro") };
    pro.header.PID = 0x010002BC; // a critter
    pro.critterData.maxHitPoints = hitPoints;
    pro.critterData.bonusHealthPoints = bonus;
    return pro;
}
} // namespace

TEST_CASE("A placed critter has its proto's hit points", "[critter][defaults]")
{
    const Pro pro = critterPro(37, 13);
    MapObject o;
    REQUIRE(o.current_hp == 0u);

    geck::applyProtoDefaults(o, pro);
    REQUIRE(o.current_hp == 50u);
}

TEST_CASE("Critter defaults leave other kinds alone", "[critter][defaults]")
{
    Pro item{ std::filesystem::path("test.pro") };
    item.header.PID = 0x00000023; // an item
    item.setObjectSubtypeId(static_cast<unsigned int>(Pro::ITEM_TYPE::AMMO));
    item.ammoData.quantity = 24;
    item.critterData.maxHitPoints = 99; // the bytes a critter's hit points would be in

    MapObject o;
    geck::applyProtoDefaults(o, item);
    REQUIRE(o.current_hp == 0u);
    REQUIRE(o.ammo == 24u);
}
