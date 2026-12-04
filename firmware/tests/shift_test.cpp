// SPDX-License-Identifier: AGPL-3.0-or-later
#include "doctest.h"

#include "support.h"

using namespace blade_test;

namespace {

// A board-wide shift of Vout on every sensor of an arm: 1 mV reads as about 23 mA uncorrected.
constexpr float SHIFT_MV = 1.0f;

// Every sense line on `way`'s arm moved by `mv` of Vout.
void shift_arm(Sweep &s, int way, float mv) {
  for (int other = way % 2 == 0 ? 2 : 1; other <= WAYS; other += 2) {
    bool even_arm = other % 2 == 0;
    s.sense_mv[other - 1] += even_arm ? mv * EVEN_ARM_DIVIDER : mv;
  }
}

// Every way live at 12 V with no load but `dead_a` and `dead_b`, which are dead.
Sweep live_but(int dead_a, int dead_b) {
  Sweep s = all_live();
  set_volts(s, dead_a, 0.0f);
  set_volts(s, dead_b, 0.0f);
  return s;
}

}  // namespace

TEST_CASE("a live way reads 0 A when its whole arm shifts, while the arm has a dead way") {
  int way = 0, dead_a = 0, dead_b = 0;
  SUBCASE("odd arm") { way = 5, dead_a = 1, dead_b = 3; }
  SUBCASE("even arm") { way = 6, dead_a = 2, dead_b = 4; }
  Core core;
  Sweep s = live_but(dead_a, dead_b);
  run(core, s, 0, ZERO_DONE_MS);
  REQUIRE(core.record(dead_a - 1).zero.taken);

  shift_arm(s, way, SHIFT_MV);
  Readings r = run(core, s, ZERO_DONE_MS + SWEEP_MS, ZERO_DONE_MS + 3 * SWEEP_MS);
  CHECK(std::fabs(r.way[way - 1].current_a) < 0.0005f);
  CHECK(r.shift_mv[way % 2 == 0 ? 1 : 0] == doctest::Approx(SHIFT_MV));
  CHECK(r.shift_mv[way % 2 == 0 ? 0 : 1] == 0.0f);
}

TEST_CASE("a zero taken while the arm is shifted is stored without the shift") {
  Core core;
  Sweep s = live_but(1, 3);
  run(core, s, 0, ZERO_DONE_MS);
  shift_arm(s, 5, SHIFT_MV);
  set_volts(s, 5, 0.0f);
  uint32_t pulled_ms = ZERO_DONE_MS + SWEEP_MS;
  run(core, s, pulled_ms, pulled_ms + ZERO_DONE_MS);
  REQUIRE(core.record(4).zero.taken);
  CHECK(core.record(4).zero.mv == doctest::Approx(NOMINAL_ZERO_MV).epsilon(1e-6));
}

TEST_CASE("one dead way's own drift doesn't move its arm") {
  Core core;
  Sweep s = all_live();
  for (int way : {1, 3, 9}) set_volts(s, way, 0.0f);
  run(core, s, 0, ZERO_DONE_MS);
  s.sense_mv[2] += 2 * SHIFT_MV;
  Readings r = run(core, s, ZERO_DONE_MS + SWEEP_MS, ZERO_DONE_MS + 3 * SWEEP_MS);
  CHECK(std::fabs(r.way[4].current_a) < 0.0005f);
}

TEST_CASE("a dead way whose fuse goes in stops counting towards its arm's shift") {
  Core core;
  Sweep s = live_but(1, 3);
  run(core, s, 0, ZERO_DONE_MS);
  set_volts(s, 1, 12.0f);
  set_amps(s, 1, 5.0f);
  Readings r = run(core, s, ZERO_DONE_MS + SWEEP_MS, ZERO_DONE_MS + 3 * SWEEP_MS);
  CHECK(std::fabs(r.way[4].current_a) < 0.0005f);
  CHECK(r.way[0].current_a == doctest::Approx(5.0f));
}

TEST_CASE("an arm keeps its last shift once it has no dead way") {
  Core core;
  Sweep s = live_but(1, 3);
  run(core, s, 0, ZERO_DONE_MS);
  shift_arm(s, 5, SHIFT_MV);
  run(core, s, ZERO_DONE_MS + SWEEP_MS, ZERO_DONE_MS + 3 * SWEEP_MS);
  set_volts(s, 1, 12.0f);
  set_volts(s, 3, 12.0f);
  Readings r = run(core, s, ZERO_DONE_MS + 4 * SWEEP_MS, ZERO_DONE_MS + 6 * SWEEP_MS);
  for (int way : {1, 3, 5}) CHECK(std::fabs(r.way[way - 1].current_a) < 0.0005f);
}

TEST_CASE("a dead way over range stops showing the shift") {
  Core core;
  Sweep s = live_but(1, 3);
  run(core, s, 0, ZERO_DONE_MS);
  set_amps(s, 1, 5.0f);
  s.sense_clipped[0] = true;
  Readings r = run(core, s, ZERO_DONE_MS + SWEEP_MS, ZERO_DONE_MS + 3 * SWEEP_MS);
  CHECK(std::fabs(r.way[4].current_a) < 0.0005f);
}

TEST_CASE("the shift's level carries over a reboot through the stored zeros") {
  FakeStorage flash;
  Core before;
  before.start(flash);
  Sweep s = live_but(1, 3);
  set_volts(s, 5, 0.0f);
  run(before, s, 0, ZERO_DONE_MS);
  REQUIRE(flash.has_way(5));
  set_volts(s, 5, 12.0f);
  run(before, s, ZERO_DONE_MS + SWEEP_MS, ZERO_DONE_MS + 3 * SWEEP_MS);

  // The board reboots while the arm is shifted.
  Core after;
  after.start(flash);
  shift_arm(s, 5, SHIFT_MV);
  Readings r = run(after, s, 0, ZERO_DEAD_MS + 3 * SWEEP_MS);
  CHECK(std::fabs(r.way[4].current_a) < 0.0005f);
  CHECK(r.shift_mv[0] == doctest::Approx(SHIFT_MV));
}

TEST_CASE("a dead way's own drift that its tempco explains doesn't move its arm") {
  // Way 1 drifts 2 mA/K, as its confident tempco says; way 5, live, doesn't drift.
  constexpr float TEMPCO_MA_PER_K = 2.0f;
  constexpr float WARMER_K = 10.0f;
  FakeStorage flash;
  Tempco tempco{TEMPCO_MA_PER_K, TEMPCO_CONFIDENT_SAMPLES, {TEMPCO_MA_PER_K, TEMPCO_MA_PER_K, TEMPCO_MA_PER_K}, 0};
  REQUIRE(tempco.applied_ma_per_k() == TEMPCO_MA_PER_K);
  flash.put_way(1, WayRecord{{true, NOMINAL_ZERO_MV, VBE_AT_25C_MV, 0}, tempco});
  flash.put_way(5, WayRecord{{true, NOMINAL_ZERO_MV, VBE_AT_25C_MV, 0}});
  Core core;
  core.start(flash);
  Sweep s = live_but(1, 1);
  run(core, s, 0, ZERO_DONE_MS);

  // Warmer by WARMER_K, past the Vbe smoothing: way 1's Vout rises by its tempco's drift.
  set_diode_c(s, DIODE_EVEN_ARM, ROOM_C + WARMER_K);
  s.sense_mv[0] += TEMPCO_MA_PER_K * WARMER_K * GAIN_MV_PER_A / 1000.0f;
  Readings r = run(core, s, ZERO_DONE_MS + SWEEP_MS, ZERO_DONE_MS + 10 * VBE_SMOOTHING_MS);
  CHECK(std::fabs(r.way[4].current_a) < 0.0005f);
  CHECK(std::fabs(r.shift_mv[0]) < 0.01f);
}
