#include <catch2/catch_test_macros.hpp>

#include <QFile>
#include <QString>

#include <string>

#include "ui/dialogs/FillParams.h"

using namespace geck;

TEST_CASE("A fill script's param and choice lines become the Fill dialog's controls", "[fill][params]") {
    const QString source = QStringLiteral(
        "-- name: Test\n"
        "-- param: trees | Trees (per thousand hexes) | 0 | 50 | 6\n"
        "--param:rocks|Rocks|0|100|15\n"
        "-- choice: ground | Paint the ground | Yes; No\n"
        "-- param: clamped | Clamped | 0 | 10 | 99\n"
        "-- param: broken | Missing its default | 0 | 10\n"
        "-- param: 9bad | Bad key | 0 | 10 | 1\n"
        "-- param: upside | Min above max | 10 | 0 | 5\n"
        "-- choice: empty | No options | ;  ; \n"
        "-- param: trees | Declared twice | 0 | 1 | 1\n"
        "local x = 1 -- param: inline | Not at the start | 0 | 1 | 1\n");
    const auto params = parseFillParams(source);
    REQUIRE(params.size() == 4);

    CHECK(params[0].kind == FillParam::Kind::Slider);
    CHECK(params[0].key == QStringLiteral("trees"));
    CHECK(params[0].label == QStringLiteral("Trees (per thousand hexes)"));
    CHECK(params[0].minimum == 0);
    CHECK(params[0].maximum == 50);
    CHECK(params[0].value == 6);

    CHECK(params[1].key == QStringLiteral("rocks"));
    CHECK(params[1].value == 15);

    CHECK(params[2].kind == FillParam::Kind::Choice);
    CHECK(params[2].key == QStringLiteral("ground"));
    CHECK(params[2].choices == QStringList{ QStringLiteral("Yes"), QStringLiteral("No") });

    // a default outside its range is pulled into it
    CHECK(params[3].key == QStringLiteral("clamped"));
    CHECK(params[3].value == 10);
}

TEST_CASE("The bundled generator and building fills declare their controls", "[fill][params]") {
    auto paramsOf = [](const char* name) {
        QFile file(QString::fromStdString(std::string(GECK_SCRIPTS_DIR) + "/fills/" + name + ".luau"));
        REQUIRE(file.open(QIODevice::ReadOnly));
        return parseFillParams(QString::fromUtf8(file.readAll()));
    };
    auto find = [](const std::vector<FillParam>& params, const char* key) -> const FillParam* {
        for (const auto& p : params) {
            if (p.key == QLatin1String(key)) {
                return &p;
            }
        }
        return nullptr;
    };

    const auto desert = paramsOf("desert_generator");
    for (const char* key : { "smooth", "patch", "trees", "rocks", "brush", "grass", "cactus", "junk", "clump", "limit" }) {
        const FillParam* p = find(desert, key);
        INFO(key);
        REQUIRE(p != nullptr);
        CHECK(p->kind == FillParam::Kind::Slider);
    }
    REQUIRE(find(desert, "ground") != nullptr);
    CHECK(find(desert, "ground")->kind == FillParam::Kind::Choice);

    const auto building = paramsOf("building");
    const FillParam* style = find(building, "style");
    REQUIRE(style != nullptr);
    CHECK(style->kind == FillParam::Kind::Choice);
    CHECK(style->choices.size() >= 5);
    REQUIRE(find(building, "variant") != nullptr);
    REQUIRE(find(building, "roof") != nullptr);
}
