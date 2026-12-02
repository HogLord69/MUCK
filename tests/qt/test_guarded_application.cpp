#include <catch2/catch_test_macros.hpp>

#include "ui/core/GuardedApplication.h"

#include <new>
#include <stdexcept>

TEST_CASE("An exception out of an event handler is caught, not left to end the program", "[qt][guard]") {
    QString problem;

    // a handler that runs through gives its own answer and no problem
    CHECK(geck::GuardedApplication::guard([]() { return true; }, &problem));
    CHECK_FALSE(geck::GuardedApplication::guard([]() { return false; }, &problem));
    CHECK(problem.isEmpty());

    // the memory for the next frame refused: what ended gecko when another program had taken it all
    CHECK_FALSE(geck::GuardedApplication::guard([]() -> bool { throw std::bad_alloc(); }, &problem));
    CHECK(problem == "out of memory");
    const QString told = geck::GuardedApplication::warningFor(problem);
    CHECK(told.contains("still running"));
    CHECK(told.contains("Save your map"));

    problem.clear();
    CHECK_FALSE(geck::GuardedApplication::guard([]() -> bool { throw std::out_of_range("vector subscript"); }, &problem));
    CHECK(problem == "vector subscript");
    CHECK(geck::GuardedApplication::warningFor(problem).contains("vector subscript"));

    problem.clear();
    CHECK_FALSE(geck::GuardedApplication::guard([]() -> bool { throw 7; }, &problem));
    CHECK(problem == "an unknown error");
}
