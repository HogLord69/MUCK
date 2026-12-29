#include <catch2/catch_test_macros.hpp>

#include <cstdint>
#include <string_view>
#include <vector>

#include "format/lst/Lst.h"
#include "reader/lst/LstReader.h"
#include "support/Fixtures.h"

using namespace geck;

namespace {
std::vector<uint8_t> bytesOf(std::string_view s) {
    return std::vector<uint8_t>(s.begin(), s.end());
}
} // namespace

TEST_CASE("LstReader trims comments, normalizes slashes, lowercases and skips blanks", "[lst]") {
    const std::string content = "ART/items/KNIFE.FRM ; a knife\r\n" // trailing comment + CRLF
                                "art\\scenery\\TREE.frm\n"          // backslashes -> forward slashes, LF
                                "; a full-line comment\n"           // leading ';' -> whole line is a comment -> skipped
                                "   \n"                             // whitespace only -> skipped
                                "\n"                                // blank -> skipped
                                "PLAIN.frm";                        // last line, no trailing newline

    LstReader reader;
    auto lst = reader.openFile("synthetic.lst", bytesOf(content));

    REQUIRE(lst != nullptr);
    const auto& list = lst->list();
    REQUIRE(list.size() == 3);
    CHECK(list[0] == "art/items/knife.frm");
    CHECK(list[1] == "art/scenery/tree.frm");
    CHECK(list[2] == "plain.frm");
}

TEST_CASE("LstReader captures the ';' comment per entry, dropping '#' metadata", "[lst]") {
    const std::string content = "obj_dude.int    ; Player script.                # local_vars=7\r\n" // comment + '#' meta + CRLF
                                "zclrat.int      ; Generic lesser rat            # local_vars=5\n"
                                "plain.int\n"                           // no comment
                                "; full-line comment\n"                 // skipped (no entry)
                                "spaced.int   ;   padded comment   \n"; // trimmed both ends

    LstReader reader;
    auto lst = reader.openFile("synthetic.lst", bytesOf(content));
    REQUIRE(lst != nullptr);

    const auto& list = lst->list();
    const auto& comments = lst->comments();
    REQUIRE(list.size() == 4);
    REQUIRE(comments.size() == list.size()); // aligned 1:1 with the entries

    CHECK(comments[0] == "Player script."); // '#' metadata dropped, trimmed; case preserved
    CHECK(comments[1] == "Generic lesser rat");
    CHECK(comments[2].empty());             // plain.int has no comment
    CHECK(comments[3] == "padded comment"); // interior preserved, ends trimmed
}

TEST_CASE("LstReader at() indexes entries from zero", "[lst]") {
    LstReader reader;
    auto lst = reader.openFile("x.lst", bytesOf("first.frm\nsecond.frm\n"));

    REQUIRE(lst != nullptr);
    REQUIRE(lst->list().size() == 2);
    CHECK(lst->at(0) == "first.frm");
    CHECK(lst->at(1) == "second.frm");
}

TEST_CASE("LstReader returns an empty list for an empty file", "[lst]") {
    LstReader reader;
    auto lst = reader.openFile("empty.lst", std::vector<uint8_t>{});

    REQUIRE(lst != nullptr);
    CHECK(lst->list().empty());
}

TEST_CASE("LstReader parses a real scenery.lst fixture", "[lst]") {
    LstReader reader;
    auto lst = reader.openFile(geck::test::dataPath("scenery.lst"));

    REQUIRE(lst != nullptr);
    const auto& list = lst->list();
    REQUIRE(list.size() == 7);
    CHECK(list.front() == "chr5000.frm");
    CHECK(list.back() == "tum1000.frm");
}

TEST_CASE("LstReader takes a list with comments in another alphabet", "[lst]") {
    // The first line of Fallout: Nevada's scripts.lst, in the Windows Cyrillic code page. Refused as "not a
    // text file", it threw out of the Scripts panel and took the editor down with any Nevada map.
    const std::string content = "obj_dude.int    ; \xd1\xea\xf0\xe8\xef\xf2 \xe3\xe5\xf0\xee\xff      # local_vars=10\r\n"
                                "Test0.int       ; Used to Test Scripts\r\n";
    LstReader reader;
    auto lst = reader.openFile("scripts.lst", bytesOf(content));
    REQUIRE(lst != nullptr);
    REQUIRE(lst->list().size() == 2);
    CHECK(lst->list()[0] == "obj_dude.int");
    CHECK(lst->list()[1] == "test0.int");
}

TEST_CASE("LstReader reads a file name in an old code page as DatReader does", "[lst]") {
    LstReader reader;
    auto lst = reader.openFile("critters.lst", bytesOf("nmrobea\xf1,11,1\r\n"));
    REQUIRE(lst != nullptr);
    CHECK(lst->at(0) == "nmrobea\xc3\xb1,11,1");
}
