// SPDX-License-Identifier: AGPL-3.0-or-later
#include "doctest.h"

#include "support.h"

using namespace blade_test;

namespace {

constexpr float LOAD_A = 10.0f;

// The shift a LOAD_A neighbour gives way `way`, which is on its arm's crosstalk fraction.
float shift_a(int way) {
  return -(way % 2 == 0 ? CROSSTALK_FRACTION_EVEN : CROSSTALK_FRACTION_ODD) * LOAD_A;
}

// Sets way `way` live at 12 V carrying LOAD_A, and way `way` − 2's sensor to its crosstalk with no
// current of its own.
void load_neighbour(Sweep &s, int way) {
  set_volts(s, way, 12.0f);
  set_amps(s, way, LOAD_A);
  set_amps(s, way - 2, shift_a(way - 2));
}

}  // namespace

TEST_CASE("a way reads 0 A with only its chin-side neighbour's crosstalk on its sensor") {
  int way = 0;
  SUBCASE("odd arm") { way = 5; }
  SUBCASE("even arm") { way = 6; }
  Core core;
  Sweep s = all_live();
  load_neighbour(s, way + 2);
  Readings r = core.on_sweep(s);
  CHECK(std::fabs(r.way[way - 1].current_a) < 0.0005f);
  CHECK(r.way[way + 1].current_a == doctest::Approx(LOAD_A));
}

TEST_CASE("a zero taken beside a loaded neighbour equals one taken beside an idle one") {
  int way = 0;
  SUBCASE("odd arm") { way = 5; }
  SUBCASE("even arm") { way = 6; }
  Core core;
  Sweep s = all_live();
  load_neighbour(s, way + 2);
  set_volts(s, way, 0.0f);
  run(core, s, 0, ZERO_DONE_MS);
  REQUIRE(core.record(way - 1).zero.taken);
  CHECK(std::fabs(core.record(way - 1).zero.mv - NOMINAL_ZERO_MV) < 0.01f);

  // Live again, beside the neighbour loaded and then idle.
  set_volts(s, way, 12.0f);
  s.now_ms = ZERO_DONE_MS + SWEEP_MS;
  CHECK(std::fabs(core.on_sweep(s).way[way - 1].current_a) < 0.0005f);
  Sweep idle = all_live();
  idle.now_ms = s.now_ms + SWEEP_MS;
  CHECK(std::fabs(core.on_sweep(idle).way[way - 1].current_a) < 0.0005f);
}

TEST_CASE("ways 11 and 12 take no correction") {
  Core core;
  Sweep s = all_live();
  for (int way = 1; way <= WAYS; way++) set_amps(s, way, LOAD_A);
  Readings r = core.on_sweep(s);
  CHECK(r.way[10].current_a == doctest::Approx(LOAD_A));
  CHECK(r.way[11].current_a == doctest::Approx(LOAD_A));
}

TEST_CASE("the correction follows the neighbour's published current") {
  Core core;
  Sweep s = all_live();
  SUBCASE("a dead neighbour's offset counts for nothing") {
    set_volts(s, 7, 0.0f);
    set_amps(s, 7, LOAD_A);
  }
  SUBCASE("an over-range neighbour below 2 V counts") {
    load_neighbour(s, 7);
    set_volts(s, 7, 0.0f);
    s.sense_clipped[6] = true;
  }
  SUBCASE("a trimmed neighbour counts as trimmed, and the way's own trim scales its shift") {
    core.set_gain_trim(7, 1.1f);
    core.set_gain_trim(5, 0.9f);
    set_amps(s, 8, LOAD_A / 1.1f);
    set_amps(s, 6, shift_a(6) / 0.9f);
  }
  Readings r = core.on_sweep(s);
  CHECK(std::fabs(r.way[4].current_a) < 0.0005f);
  CHECK(std::fabs(r.way[5].current_a) < 0.0005f);
}
