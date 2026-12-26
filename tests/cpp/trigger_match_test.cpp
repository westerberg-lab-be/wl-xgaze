// Which trigger an image belongs to, by its camera's own clock (trigger_match.hpp; the PI, 2026-12-21).
#include "trigger_match.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <random>
#include <utility>
#include <vector>

namespace xgaze {
namespace {

using Said = TriggerMatch::Said;
using Set = TriggerMatch::Set;
constexpr std::int64_t kPeriod = 2'000'000;  // 500 a second
constexpr std::int64_t kFrom = 77'000'000'000;
constexpr std::int64_t kHere = 5'000'000'000;  // this PC's time of trigger 0's exposure
constexpr std::int64_t kLag = 3'000'000;       // from an exposure's start to its arrival here

/// A camera on one trigger: its image of trigger `t`, counted `count` by its back end, its clock `off` ns from the truth, `late`
/// ns later to arrive.
TriggerMatch::Out image(TriggerMatch& match, std::uint64_t count, double t, std::int64_t off = 0, std::int64_t late = 0) {
  const auto at = static_cast<std::int64_t>(t * kPeriod);
  return match.take(count, kFrom + at + off, kHere + at + kLag + late);
}

/// 40 images, counts and triggers 0 to 39: enough for the quickest arrival to be known.
TriggerMatch warmed() {
  TriggerMatch match(500);
  for (std::uint64_t k = 0; k < 40; ++k) image(match, k, static_cast<double>(k));
  return match;
}

TEST(TriggerMatch, one_image_a_trigger_is_the_count) {
  TriggerMatch match(500);
  EXPECT_EQ(image(match, 40, 0).said, Said::first);
  for (std::uint64_t k = 1; k < 1'000; ++k) {
    const auto out = image(match, 40 + k, static_cast<double>(k));
    ASSERT_EQ(out.pulse, 40 + k);
    ASSERT_EQ(out.said, Said::matched);
  }
}

/// The camera did not see a trigger, so its count did not rise: the clock says two periods, the image came as soon after its
/// exposure as any, and that eye has a gap.
TEST(TriggerMatch, a_trigger_the_camera_missed_leaves_a_gap) {
  TriggerMatch match = warmed();
  EXPECT_EQ(image(match, 40, 40).pulse, 40U);
  const auto out = image(match, 41, 42);
  EXPECT_EQ(out.said, Said::matched);
  EXPECT_EQ(out.pulse, 42U);
  EXPECT_EQ(image(match, 42, 43).pulse, 43U);
}

/// Before the camera's quickest arrival is known, a clock that says more triggers than the count cannot be told from one set
/// forward: the count is taken, and said.
TEST(TriggerMatch, before_its_arrivals_are_known_a_miss_is_unsure_and_takes_the_count) {
  TriggerMatch match(500);
  image(match, 10, 0), image(match, 11, 1);
  const auto out = image(match, 12, 3);
  EXPECT_EQ(out.said, Said::unsure);
  EXPECT_EQ(out.pulse, 12U);
}

/// The camera exposed and its image was lost on the way: count and clock agree.
TEST(TriggerMatch, an_image_lost_on_the_way_is_a_gap_either_way) {
  TriggerMatch match(500);
  image(match, 10, 0);
  EXPECT_EQ(image(match, 12, 2).pulse, 12U);
  EXPECT_EQ(image(match, 13, 3).pulse, 13U);
}

/// The clock decides where count and clock differ, within a quarter of a period of a whole number of them; a count that rose
/// more than the clock (k below the count's step) is the clock's too.
TEST(TriggerMatch, the_clock_decides_within_a_quarter_period) {
  TriggerMatch match(500);
  image(match, 10, 0);
  EXPECT_EQ(image(match, 15, 1).pulse, 11U) << "the count rose by 5, the clock by 1";
  EXPECT_EQ(image(match, 16, 2.24).pulse, 12U);
  EXPECT_EQ(image(match, 17, 3.0).pulse, 13U);
  EXPECT_EQ(image(match, 18, 4.25).said, Said::matched) << "a quarter is within";
  EXPECT_EQ(image(match, 19, 5.5101).said, Said::unsure) << "just past a quarter is not";
}

/// Between whole numbers the clock cannot say: the count's step is taken, and it says so.
TEST(TriggerMatch, between_whole_periods_it_is_unsure_and_takes_the_count) {
  TriggerMatch match(500);
  image(match, 10, 0);
  const auto out = image(match, 11, 1.3);
  EXPECT_EQ(out.said, Said::unsure);
  EXPECT_EQ(out.pulse, 11U);
  EXPECT_DOUBLE_EQ(out.periods, 1.3);
  const auto next = image(match, 12, 2.3);
  EXPECT_EQ(next.said, Said::matched) << "and goes on from that image";
  EXPECT_EQ(next.pulse, 12U);
  const auto back = image(match, 13, 0);
  EXPECT_EQ(back.said, Said::clock_set) << "back: set";
  EXPECT_EQ(back.set, Set::back);
  EXPECT_EQ(image(match, 14, 0).said, Said::clock_set) << "standing still while the count rose: set";
  EXPECT_EQ(image(match, 15, 1).pulse, 15U) << "matched again from there";
}

/// A clock found set elsewhere (`CameraClock`) takes the count's step at that image.
TEST(TriggerMatch, a_clock_said_to_be_set_takes_the_count) {
  TriggerMatch match(500);
  image(match, 10, 0);
  const auto out = match.take(11, kFrom + 3 * kPeriod, kHere + kPeriod + kLag, true);
  EXPECT_EQ(out.said, Said::clock_set);
  EXPECT_EQ(out.set, Set::told);
  EXPECT_EQ(out.pulse, 11U);
}

/// A camera's clock set forward by whole periods, or by any step near a whole number of them, reads as triggers missed by its
/// clock alone: its image came that many periods sooner after its stamped exposure than the camera's quickest. It is a clock
/// set, and the count is taken (review C1 of 2026-12-21). A late image only comes later, so it never looks so.
TEST(TriggerMatch, a_clock_set_forward_is_no_missed_trigger) {
  for (const double by : {1.0, 2.0, 2.2, 7.0}) {
    TriggerMatch match = warmed();
    const auto off = static_cast<std::int64_t>(by * kPeriod);
    const auto out = image(match, 40, 40, off);
    EXPECT_EQ(out.said, Said::clock_set) << by;
    EXPECT_EQ(out.set, Set::forward) << by;
    EXPECT_EQ(out.pulse, 40U) << by;
    for (std::uint64_t k = 41; k < 100; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), off).pulse, k) << by;
  }
  TriggerMatch match = warmed();
  image(match, 40, 40, 0, kPeriod / 2);  // late, as the goldens' late images are
  EXPECT_EQ(image(match, 41, 42).pulse, 42U) << "a late image moves no floor down";
}

/// One image stamped a period late, then the clock as it was: each takes the count, and the eye stays on its triggers (M1).
TEST(TriggerMatch, one_stamp_a_period_off_shifts_nothing) {
  TriggerMatch match = warmed();
  const auto glitch = image(match, 40, 40, kPeriod * 105 / 100);
  EXPECT_EQ(glitch.said, Said::clock_set);
  EXPECT_EQ(glitch.pulse, 40U);
  const auto after = image(match, 41, 41);
  EXPECT_EQ(after.said, Said::clock_set) << "back from the glitch";
  EXPECT_EQ(after.pulse, 41U);
  for (std::uint64_t k = 42; k < 100; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k)).pulse, k);
}

/// Stamped 0.9 of a period early, an image cannot be placed; the next one's step from it looks like a miss, and is not counted as one.
TEST(TriggerMatch, one_stamp_most_of_a_period_early_shifts_nothing) {
  TriggerMatch match = warmed();
  const auto glitch = image(match, 40, 40 - 0.9);
  EXPECT_EQ(glitch.said, Said::unsure);
  EXPECT_EQ(glitch.pulse, 40U);
  const auto after = image(match, 41, 41);
  EXPECT_EQ(after.said, Said::unsure) << "1.9 periods from an image whose time was off";
  EXPECT_EQ(after.pulse, 41U);
  for (std::uint64_t k = 42; k < 100; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k)).pulse, k);
  EXPECT_EQ(image(match, 101, 101).pulse, 101U) << "and a miss after it is counted again";
}

/// A clock 500 ppm fast over a gap of 249 periods is an eighth of a period off: still within a quarter, and its arrival no sooner.
TEST(TriggerMatch, a_clock_500_ppm_off_still_places_a_249_period_gap) {
  TriggerMatch match = warmed();
  const auto out = image(match, 40, 39 + 249, static_cast<std::int64_t>(249 * 500e-6 * kPeriod));
  EXPECT_EQ(out.said, Said::matched);
  EXPECT_EQ(out.pulse, 39U + 249);
}

/// Up to 250 periods the clock places a gap; past it, it only checks the count, unless the two arrivals agree with it (I1).
TEST(TriggerMatch, after_a_long_silence_the_clock_checks_the_count_and_the_arrivals) {
  {
    TriggerMatch match = warmed();
    EXPECT_EQ(image(match, 40, 39 + 250).pulse, 39U + 250) << "250 periods: the clock";
  }
  TriggerMatch match(500);
  image(match, 10, 0);
  const auto agrees = image(match, 1'010, 1'000.5);
  EXPECT_EQ(agrees.said, Said::matched);
  EXPECT_EQ(agrees.pulse, 1'010U);
  // The camera stopped exposing for 300 triggers and its count rose by one: the arrivals agree with the clock, which is taken.
  const auto stopped = image(match, 1'011, 1'000.5 + 301);
  EXPECT_EQ(stopped.said, Said::unsure);
  EXPECT_EQ(stopped.by, TriggerMatch::Long::arrivals);
  EXPECT_EQ(stopped.pulse, 1'010U + 301);
  EXPECT_EQ(image(match, 1'012, 1'000.5 + 302).pulse, 1'010U + 302);
  // The clock was set during a silence: its 2,001 periods are not the arrivals' 1, so the count is taken.
  const auto set = match.take(1'013, kFrom + 3'302.5 * kPeriod, kHere + 1'303.5 * kPeriod + kLag);
  EXPECT_EQ(set.said, Said::unsure);
  EXPECT_EQ(set.by, TriggerMatch::Long::count);
  EXPECT_EQ(set.pulse, 1'010U + 303);
}

/// Review New-1, its probe E: the box stops for 5,500 periods (11 s at 500/s) and both counts rise by one. The left camera's clock runs
/// 300 parts per million fast against this PC's, the right's 200 slow: 1.65 periods over and 1.1 under. Both eyes are placed by this
/// PC's two arrivals, which they share, and stay on one trigger.
TEST(TriggerMatch, after_a_long_pause_in_both_eyes_they_come_to_one_trigger) {
  TriggerMatch left = warmed(), right = warmed();
  const auto offset = [](double ppm) { return static_cast<std::int64_t>(5'500 * kPeriod * ppm * 1e-6); };
  const auto l = image(left, 40, 39 + 5'500, offset(300)), r = image(right, 40, 39 + 5'500, offset(-200));
  EXPECT_EQ(l.pulse, r.pulse);
  EXPECT_EQ(l.pulse, 39U + 5'500);
  EXPECT_EQ(l.by, TriggerMatch::Long::arrivals);
  EXPECT_EQ(r.by, TriggerMatch::Long::arrivals);
  EXPECT_EQ(image(left, 41, 39 + 5'501, offset(300)).pulse, image(right, 41, 39 + 5'501, offset(-200)).pulse);
}

/// Review 2, (b): the same pause, with one eye's boundary image late. The right camera's last image before it came a whole period late,
/// which is known and taken out; or its first after it came 0.6 of a period late, which only adds. Both eyes come to one trigger.
TEST(TriggerMatch, after_a_long_pause_an_eye_whose_boundary_image_came_late_comes_to_the_same_trigger) {
  const auto offset = [](double ppm) { return static_cast<std::int64_t>(5'500 * kPeriod * ppm * 1e-6); };
  for (const auto& [before, after] : {std::pair{kPeriod, std::int64_t{0}}, std::pair{std::int64_t{0}, kPeriod * 6 / 10}}) {
    TriggerMatch left = warmed(), right = warmed();
    image(left, 40, 40), image(right, 40, 40, 0, before);
    const auto l = image(left, 41, 40 + 5'500, offset(300)), r = image(right, 41, 40 + 5'500, offset(-200), after);
    EXPECT_EQ(l.pulse, 40U + 5'500) << before << " " << after;
    EXPECT_EQ(r.pulse, 40U + 5'500) << before << " " << after;
    EXPECT_EQ(r.by, TriggerMatch::Long::arrivals) << before << " " << after;
  }
}

/// What still splits the eyes after a pause: the first image after it 0.8 of a period late is placed a trigger late, by this PC's
/// arrivals, as the other eye's is not. 32 images later its lateness is known, and it is said at that image's pulse.
TEST(TriggerMatch, an_image_after_a_pause_too_late_to_place_is_said_once_its_lateness_is_known) {
  TriggerMatch match = warmed();
  const auto boundary = image(match, 40, 39 + 5'500, 0, kPeriod * 8 / 10);
  EXPECT_EQ(boundary.pulse, 39U + 5'501) << "a trigger late";
  std::uint64_t told = 0;
  double late = 0;
  for (std::uint64_t k = 1; k <= 40; ++k) {
    const auto out = image(match, 40 + k, 39 + 5'500 + static_cast<double>(k));
    if (out.late_pulse != 0) told = out.late_pulse, late = out.late_periods;
  }
  EXPECT_EQ(told, 39U + 5'501);
  EXPECT_NEAR(late, 0.8, 0.01);
  TriggerMatch on_time = warmed();
  image(on_time, 40, 39 + 5'500, 0, kPeriod * 3 / 10);
  for (std::uint64_t k = 1; k <= 40; ++k) ASSERT_EQ(image(on_time, 40 + k, 39 + 5'500 + static_cast<double>(k)).late_pulse, 0U) << "0.3: placed right";
}

/// Review 2, (c): the image before a clock set forward by 2 periods came a period late. Taking its lateness out, this one came one
/// period after it, as the count rose: a clock set, not two missed triggers.
TEST(TriggerMatch, a_clock_set_forward_after_a_late_image_is_still_a_clock_set) {
  TriggerMatch match = warmed();
  EXPECT_EQ(image(match, 40, 40, 0, kPeriod).pulse, 40U);
  const auto step = image(match, 41, 41, 2 * kPeriod);
  EXPECT_EQ(step.said, Said::clock_set);
  EXPECT_EQ(step.set, Set::forward);
  EXPECT_EQ(step.pulse, 41U);
}

/// Without this PC's arrivals, the clock places a long silence while its drift cannot reach a quarter of a period, 500 periods at
/// 500 parts per million; past that, both eyes take the count.
TEST(TriggerMatch, without_arrivals_a_long_pause_is_the_clock_s_to_500_periods_then_the_count_s) {
  for (const double ppm : {300.0, -200.0, 500.0, -500.0}) {
    TriggerMatch match(500);
    for (std::uint64_t k = 0; k < 40; ++k) match.take(k, kFrom + static_cast<std::int64_t>(k) * kPeriod, 0);
    const auto in_reach = match.take(40, kFrom + static_cast<std::int64_t>((39 + 499 * (1 + ppm * 1e-6)) * kPeriod), 0);
    EXPECT_EQ(in_reach.pulse, 39U + 499) << ppm;
    EXPECT_EQ(in_reach.by, TriggerMatch::Long::clock) << ppm;
    const auto beyond = match.take(41, kFrom + static_cast<std::int64_t>((39 + 499 * (1 + ppm * 1e-6) + 501 * (1 + ppm * 1e-6)) * kPeriod), 0);
    EXPECT_EQ(beyond.pulse, 39U + 499 + 1) << ppm;
    EXPECT_EQ(beyond.by, TriggerMatch::Long::count) << ppm;
  }
}

/// Review New-2, its probe F: this PC stood still and 40 images came 3 periods late; the next comes on time after a trigger its camera
/// missed. It is "sooner" than those late ones, but it came 2 periods after the image before less the 3 they were late, not 1: a miss.
TEST(TriggerMatch, a_miss_after_a_run_of_late_images_is_no_clock_set) {
  TriggerMatch match = warmed();
  for (std::uint64_t k = 40; k < 80; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), 0, 3 * kPeriod).pulse, k);
  const auto miss = image(match, 80, 81);
  EXPECT_EQ(miss.said, Said::matched);
  EXPECT_EQ(miss.pulse, 81U);
}

/// XY-121, the first of three ways: the camera misses trigger 40, and its clock is set forward at the image after. The image came two
/// periods after the one before and its count rose by one, so the count does not say when it came; but no image of this camera comes
/// that soon after its exposure. Before 2026-12-25 it was read as that many triggers missed, and nothing was said.
TEST(TriggerMatch, the_clock_set_at_a_missed_trigger_is_said) {
  for (const double by : {1.0, 2.0, 2.2, 7.0}) {
    TriggerMatch match = warmed();
    const auto off = static_cast<std::int64_t>(by * kPeriod);
    const auto out = image(match, 40, 41, off);
    EXPECT_EQ(out.said, Said::clock_set) << by;
    EXPECT_EQ(out.set, Set::forward) << by;
    EXPECT_EQ(out.pulse, 40U) << by << ": the count's step, as after any clock that was set";
    for (std::uint64_t k = 41; k < 100; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k + 1), off).pulse, k) << by;
  }
}

/// The second: the image at which the clock is set forward comes late by half a period or more.
TEST(TriggerMatch, the_clock_set_with_an_image_half_a_period_late) {
  for (const auto& [by, late] : {std::pair{2.0, 0.5}, std::pair{2.0, 0.9}, std::pair{3.0, 1.2}, std::pair{2.2, 0.6}}) {
    TriggerMatch match = warmed();
    const auto off = static_cast<std::int64_t>(by * kPeriod), after = static_cast<std::int64_t>(late * kPeriod);
    const auto out = image(match, 40, 40, off, after);
    EXPECT_EQ(out.said, Said::clock_set) << by << " " << late;
    EXPECT_EQ(out.set, Set::forward) << by << " " << late;
    EXPECT_EQ(out.pulse, 40U) << by << " " << late;
    EXPECT_EQ(image(match, 41, 41, off).pulse, 41U) << by << " " << late;
  }
}

/// The same, late by so much that it hides the step: this image came no sooner than any other, and is read as one after a missed trigger.
/// The first on time after it shows that the clock was set, and it is said there, once and as what it is (`Set::hidden`). The place cannot go back.
TEST(TriggerMatch, a_step_that_a_late_image_hides_is_said_at_the_first_on_time) {
  for (const int late_ones : {1, 2, 5, 20, 32}) {
    TriggerMatch match = warmed();
    for (int k = 0; k < late_ones; ++k) {
      const auto hidden = image(match, 40 + static_cast<std::uint64_t>(k), 40 + k, kPeriod, kPeriod * 7 / 10);
      EXPECT_EQ(hidden.said, Said::matched) << late_ones << " " << k;
      EXPECT_EQ(hidden.pulse, 41U + static_cast<std::uint64_t>(k)) << late_ones << " " << k;
    }
    const auto from = 40 + static_cast<std::uint64_t>(late_ones);
    const auto seen = image(match, from, static_cast<double>(from), kPeriod);
    EXPECT_EQ(seen.said, Said::clock_set) << late_ones;
    EXPECT_EQ(seen.set, Set::hidden) << late_ones;
    EXPECT_EQ(seen.pulse, from + 1) << late_ones << ": the count's step from the image before";
    for (std::uint64_t k = from + 1; k < 400; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), kPeriod).said, Said::matched) << late_ones << " " << k;
  }
}

/// The longest a step may hide: 32 images after the one that seemed to follow a miss. After that it is not told from anything else.
TEST(TriggerMatch, a_step_hidden_for_more_than_32_images_is_not_said) {
  TriggerMatch match = warmed();
  for (std::uint64_t k = 40; k < 73; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), kPeriod, kPeriod * 7 / 10).pulse, k + 1);
  EXPECT_EQ(image(match, 73, 73, kPeriod).said, Said::matched);
}

/// The same where the caller finds the step before the match looks (`CameraClock`, for a camera whose delay is known): it is still the hidden one.
/// Before 2026-12-26 that image said only that the clock was set, and nothing that the eye stood ahead.
TEST(TriggerMatch, a_hidden_step_that_the_caller_finds_is_still_a_hidden_one) {
  TriggerMatch match = warmed();
  ASSERT_EQ(image(match, 40, 40, kPeriod, kPeriod * 12 / 10).pulse, 41U);
  const auto seen = match.take(41, kFrom + 42 * kPeriod, kHere + 41 * kPeriod + kLag, true);
  EXPECT_EQ(seen.said, Said::clock_set);
  EXPECT_EQ(seen.set, Set::hidden);
  EXPECT_EQ(seen.ahead_pulse, 0U) << "said already";
  EXPECT_EQ(seen.pulse, 42U);
}

/// Not where the clock says a trigger there that the count did not see: then it was set at this image, after a miss that may well be a real one.
TEST(TriggerMatch, a_plain_step_that_the_caller_finds_after_a_real_miss_is_no_hidden_one) {
  TriggerMatch match = warmed();
  for (std::uint64_t k = 40; k < 49; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k + 1)).pulse, k + 1);
  const auto seen = match.take(49, kFrom + 51 * kPeriod, kHere + 50 * kPeriod + kLag, true);
  EXPECT_EQ(seen.said, Said::clock_set);
  EXPECT_EQ(seen.set, Set::told);
  EXPECT_EQ(seen.pulse, 50U);
  EXPECT_EQ(seen.ahead_pulse, 41U);
  EXPECT_DOUBLE_EQ(seen.ahead_by, 1);
}

/// Whatever is found of the clock while a step may be hidden ends the search for it, so there it is said that the eye may stand ahead, from which
/// image on, and by how much at most. The place is the one it was before that was said.
TEST(TriggerMatch, what_ends_the_search_for_a_hidden_step_says_from_where_the_eye_may_stand_ahead) {
  const std::int64_t late = kPeriod * 7 / 10;
  const auto hiding = [&](std::uint64_t ones) {  // set forward by a period at trigger 40, and all of its images late since
    TriggerMatch match = warmed();
    for (std::uint64_t k = 40; k < 40 + ones; ++k) EXPECT_EQ(image(match, k, static_cast<double>(k), kPeriod, late).ahead_pulse, 0U);
    return match;
  };
  const auto expect = [](const TriggerMatch::Out& out, Said said, Set set, std::uint64_t pulse, const char* what) {
    EXPECT_EQ(out.said, said) << what;
    EXPECT_EQ(out.set, set) << what;
    EXPECT_EQ(out.pulse, pulse) << what;
    EXPECT_EQ(out.ahead_pulse, 41U) << what;
    EXPECT_DOUBLE_EQ(out.ahead_by, 1) << what;
  };
  for (const std::uint64_t ones : {1U, 5U, 32U}) {
    const std::uint64_t k = 40 + ones;
    const auto t = static_cast<double>(k);
    TriggerMatch plain = hiding(ones), told = hiding(ones), back = hiding(ones), unsure = hiding(ones), none = hiding(ones), silent = hiding(ones), agrees = hiding(ones);
    expect(image(plain, k, t, 2 * kPeriod, late), Said::clock_set, Set::forward, k + 1, "set forward again");
    EXPECT_EQ(image(plain, k + 1, t + 1, 2 * kPeriod, late).ahead_pulse, 0U) << "once";
    expect(told.take(k, kFrom + static_cast<std::int64_t>((t + 1.1) * kPeriod), kHere + static_cast<std::int64_t>(t * kPeriod) + kLag + late, true), Said::clock_set,
           Set::told, k + 1, "the caller says so, and it came too late to show the hidden step");
    expect(image(back, k, t, -2 * kPeriod, late), Said::clock_set, Set::back, k + 1, "set back");
    expect(image(unsure, k, t, kPeriod * 4 / 10, late), Said::unsure, Set::none, k + 1, "not to be placed");
    expect(none.take(k, TriggerMatch::kNoTime, kHere), Said::no_clock, Set::none, k + 1, "no time");
    expect(image(silent, k, t + 300, kPeriod, late), Said::unsure, Set::none, k + 301, "a long silence that the count did not see");
    expect(image(agrees, k + 300, t + 300, kPeriod, late), Said::matched, Set::none, k + 301, "a long silence that the count saw");
  }
}

/// Many ways to end it: a step of 1 to 3 periods that a late image hides, images late for a while, then another step, one more missed trigger, or neither.
/// The first image that is said anything of says that the eye may stand ahead, from the image that hid the step or one before it.
TEST(TriggerMatch, no_hidden_step_is_passed_over_by_what_is_found_first) {
  int by_itself = 0, by_the_way = 0;
  for (std::uint64_t session = 0; session < 3'000; ++session) {
    std::mt19937_64 rng(session + 1);
    const auto one = [&] { return static_cast<double>(rng() >> 11) * 0x1p-53; };
    TriggerMatch match = warmed();
    const double step = 1 + std::floor(one() * 3), late = step - 0.4 + 0.3 * one(), more = one() < 0.3 ? 0 : one() * 8 - 4;
    const auto ones = 1 + static_cast<std::uint64_t>(one() * 30), again = 1 + static_cast<std::uint64_t>(one() * static_cast<double>(ones));
    const bool misses = one() < 0.3;
    bool said = false;
    for (std::uint64_t k = 0; k < 40 && !said; ++k) {
      const double off = step + (k >= again ? more : 0);
      const auto t = static_cast<double>(40 + k) + (misses && k >= again ? 1 : 0);
      const auto out = image(match, 40 + k, t, static_cast<std::int64_t>(off * kPeriod), k < ones ? static_cast<std::int64_t>(late * kPeriod) : 0);
      if (k == 0) {
        ASSERT_EQ(out.said, Said::matched) << session;
        ASSERT_EQ(out.pulse, 40 + static_cast<std::uint64_t>(step)) << session;
      } else if (out.said != Said::matched) {
        said = true;
        ASSERT_TRUE(out.set == Set::hidden || out.ahead_pulse == 40 + static_cast<std::uint64_t>(step)) << session << ", image " << k;
        ++(out.set == Set::hidden ? by_itself : by_the_way);
      }
    }
    EXPECT_TRUE(said || (misses && more != 0) || more < 0) << session;
  }
  EXPECT_GT(by_itself, 500);
  EXPECT_GT(by_the_way, 500);
}

/// More than one miss: from the first image after the first of them on, and by all of them at most.
TEST(TriggerMatch, the_eye_may_stand_ahead_from_the_first_miss_of_a_run_on) {
  TriggerMatch match = warmed();
  ASSERT_EQ(image(match, 40, 41).pulse, 41U);
  for (std::uint64_t k = 41; k < 70; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k + 1)).pulse, k + 1);
  ASSERT_EQ(image(match, 70, 73).pulse, 73U);
  for (std::uint64_t k = 71; k < 100; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k + 3)).ahead_pulse, 0U);
  const auto out = image(match, 100, 103, kPeriod * 4 / 10);
  EXPECT_EQ(out.said, Said::unsure);
  EXPECT_EQ(out.ahead_pulse, 41U);
  EXPECT_DOUBLE_EQ(out.ahead_by, 3);
}

/// Nothing is pending: no miss, a miss borne out by 32 images since, or a new count, whose places owe nothing to the last one's.
TEST(TriggerMatch, a_doubt_with_no_miss_before_it_says_nothing_of_the_images_before) {
  TriggerMatch none = warmed(), old = warmed(), over = warmed();
  EXPECT_EQ(image(none, 40, 40, kPeriod * 4 / 10).ahead_pulse, 0U);
  for (std::uint64_t k = 40; k < 73; ++k) ASSERT_EQ(image(old, k, static_cast<double>(k + 1)).pulse, k + 1);
  const auto out = image(old, 73, 74, kPeriod * 4 / 10);
  EXPECT_EQ(out.said, Said::unsure);
  EXPECT_EQ(out.ahead_pulse, 0U);
  ASSERT_EQ(image(over, 40, 41).pulse, 41U);
  over.start_over();
  EXPECT_EQ(image(over, 0, 60).ahead_pulse, 0U);
  EXPECT_EQ(image(over, 1, 61, kPeriod * 4 / 10).ahead_pulse, 0U);
}

/// The third: the clock was set back 0.6 of a period, which cannot be placed (`unsure`), and forward by 1.2 a few images later.
TEST(TriggerMatch, the_clock_set_soon_after_another_set) {
  TriggerMatch match = warmed();
  const std::int64_t back = -kPeriod * 6 / 10, forward = back + kPeriod * 12 / 10;
  EXPECT_EQ(image(match, 40, 40, back).said, Said::unsure);
  for (std::uint64_t k = 41; k < 50; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), back).pulse, k);
  const auto out = image(match, 50, 50, forward);
  EXPECT_EQ(out.said, Said::clock_set);
  EXPECT_EQ(out.set, Set::forward);
  EXPECT_EQ(out.pulse, 50U);
  for (std::uint64_t k = 51; k < 100; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), forward).pulse, k);
}

/// The other side of it: triggers that were missed are still counted by the clock and nothing is said, whether the images around them are on
/// time or late, and also where they are the first on time after a run of late ones, which come "sooner" than those.
TEST(TriggerMatch, a_true_missed_trigger_is_still_one) {
  for (const int missed : {1, 2, 3, 5}) {
    for (const auto& [before, at] : {std::pair{0.0, 0.0}, std::pair{0.0, 0.9}, std::pair{0.9, 0.0}, std::pair{0.7, 0.7}, std::pair{0.0, 3.0}}) {
      TriggerMatch match = warmed();
      image(match, 40, 40, 0, static_cast<std::int64_t>(before * kPeriod));
      const auto out = image(match, 41, 41 + missed, 0, static_cast<std::int64_t>(at * kPeriod));
      EXPECT_EQ(out.said, Said::matched) << missed << " " << before << " " << at;
      EXPECT_EQ(out.pulse, 41U + static_cast<std::uint64_t>(missed)) << missed << " " << before << " " << at;
      for (std::uint64_t k = 42; k < 120; ++k) {
        const auto next = image(match, k, static_cast<double>(k) + missed);
        ASSERT_EQ(next.said, Said::matched) << missed << " " << before << " " << at << " " << k;
        ASSERT_EQ(next.pulse, k + static_cast<std::uint64_t>(missed));
      }
    }
    if (missed == 3) continue;  // as many as the periods they are late: read as a clock set forward (XY-154), below
    for (const std::uint64_t run : {40U, 200U, 600U}) {  // the run of late images: this PC stood still, and they came 3 periods late
      TriggerMatch match = warmed();
      for (std::uint64_t k = 40; k < 40 + run; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), 0, 3 * kPeriod).pulse, k);
      const auto out = image(match, 40 + run, static_cast<double>(40 + run) + missed);
      EXPECT_EQ(out.said, Said::matched) << missed << " after " << run;
      EXPECT_EQ(out.pulse, 40 + run + static_cast<std::uint64_t>(missed)) << missed << " after " << run;
    }
  }
}

/// A backlog that empties in steps: images 2 periods late, then 40 only `then` late, and the first on time comes after missed triggers. However
/// long the first step was, and so whether or not it was taken for this camera's usual time, the images on time before it are remembered.
TEST(TriggerMatch, misses_at_the_end_of_a_backlog_that_empties_in_steps_are_still_missed) {
  for (const std::uint64_t run : {255U, 256U, 257U, 600U}) {
    for (const double then : {1.0, 0.7}) {
      for (const std::uint64_t missed : {2U, 3U, 4U}) {
        TriggerMatch match = warmed();
        const std::uint64_t less = 40 + run, end = less + 40;
        for (std::uint64_t k = 40; k < end; ++k)
          ASSERT_EQ(image(match, k, static_cast<double>(k), 0, k < less ? 2 * kPeriod : static_cast<std::int64_t>(then * kPeriod)).pulse, k);
        const auto out = image(match, end, static_cast<double>(end + missed));
        EXPECT_EQ(out.said, Said::matched) << run << " " << then << " " << missed;
        EXPECT_EQ(out.pulse, end + missed) << run << " " << then << " " << missed;
      }
    }
  }
}

/// The same where it filled in steps: of two times that were each taken for the usual one, the soonest is what is remembered. And images late by
/// 0.7 of a period are late ones too, which are not taken for the usual time after 40.
TEST(TriggerMatch, misses_at_the_end_of_a_backlog_that_filled_in_steps_are_still_missed) {
  TriggerMatch match = warmed();
  for (std::uint64_t k = 40; k < 640; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), 0, k < 340 ? kPeriod : 3 * kPeriod).pulse, k);
  EXPECT_EQ(image(match, 640, 644).pulse, 644U);
  TriggerMatch by_a_part = warmed();
  for (std::uint64_t k = 40; k < 90; ++k) ASSERT_EQ(image(by_a_part, k, static_cast<double>(k), 0, kPeriod * 7 / 10).pulse, k);
  EXPECT_EQ(image(by_a_part, 90, 92).pulse, 92U);
}

/// **What no image can tell**, and so is taken for a clock set forward, and said (XY-154): images late from the first that is known, then more
/// triggers missed than they were late, and an image on time. A clock set forward at a missed trigger looks the same. The eye stands early by the
/// triggers missed. It is so from the first image of a count, after an image that was unsure and after a clock that was set.
TEST(TriggerMatch, more_misses_than_the_images_were_late_read_as_a_clock_set_where_none_on_time_is_known) {
  for (const int since : {0, 1, 2}) {
    for (const auto& [late, missed] : {std::pair{1, 2}, std::pair{1, 3}, std::pair{2, 3}, std::pair{2, 4}}) {
      TriggerMatch match = since == 0 ? TriggerMatch(500) : warmed();
      const std::int64_t off = since == 0 ? 0 : since == 1 ? -kPeriod * 6 / 10 : -7 * kPeriod;
      if (since > 0) { EXPECT_EQ(image(match, 40, 40, off, late * kPeriod).said, since == 1 ? Said::unsure : Said::clock_set); }
      const std::uint64_t from = since == 0 ? 0 : 41, end = from + 50;
      for (std::uint64_t k = from; k < end; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), off, late * kPeriod).pulse, k);
      const auto out = image(match, end, static_cast<double>(end) + missed, off);
      EXPECT_EQ(out.said, Said::clock_set) << since << " " << late << " " << missed;
      EXPECT_EQ(out.set, Set::forward) << since << " " << late << " " << missed;
      EXPECT_EQ(out.pulse, end) << since << " " << late << " " << missed;
    }
  }
}

/// A miss at the end of a run of late images, on time after it. As many triggers missed as periods they were late: the image comes when the
/// count says, and it is a clock set forward, as it was before 2026-12-25, whatever was known (XY-154). Fewer: missed triggers.
TEST(TriggerMatch, as_many_misses_as_the_images_were_late_read_as_a_clock_set) {
  for (const int late : {1, 2, 3}) {
    TriggerMatch match = warmed();
    for (std::uint64_t k = 40; k < 80; ++k) image(match, k, static_cast<double>(k), 0, late * kPeriod);
    const auto out = image(match, 80, 80 + late);
    EXPECT_EQ(out.said, Said::clock_set) << late;
    EXPECT_EQ(out.pulse, 80U) << late;
  }
  TriggerMatch fewer(500);
  for (std::uint64_t k = 0; k < 40; ++k) image(fewer, k, static_cast<double>(k), 0, kPeriod * 17 / 10);
  EXPECT_EQ(image(fewer, 40, 41).pulse, 41U) << "1.7 late and one missed: sooner than the count says";
}

/// Images that were lost on the way are in the count and are no missed triggers: only those the count did not see bound a step that may be hidden.
TEST(TriggerMatch, images_lost_on_the_way_are_no_missed_triggers) {
  TriggerMatch lost(500);
  for (std::uint64_t k = 0; k < 40; ++k) image(lost, k, static_cast<double>(k), 0, kPeriod);
  EXPECT_EQ(image(lost, 41, 41, 0, kPeriod).pulse, 41U);
  EXPECT_EQ(image(lost, 42, 42).said, Said::matched);
  TriggerMatch both(500);
  for (std::uint64_t k = 0; k < 40; ++k) image(both, k, static_cast<double>(k), 0, 2 * kPeriod);
  EXPECT_EQ(image(both, 43, 44, 0, 2 * kPeriod).pulse, 44U) << "three lost and one missed";
  EXPECT_EQ(image(both, 44, 45).said, Said::matched);
}

/// An image whose arrival is not known says nothing of how soon this camera's images come.
TEST(TriggerMatch, an_image_with_no_arrival_hides_no_clock_set) {
  TriggerMatch match = warmed();
  match.take(40, kFrom + 40 * kPeriod, 0);
  for (std::uint64_t k = 41; k < 50; ++k) image(match, k, static_cast<double>(k));
  EXPECT_EQ(image(match, 50, 51, 2 * kPeriod).said, Said::clock_set);
}

/// A miss among late images, and then the first on time, which comes sooner than any since long: by more periods than triggers were missed, so
/// no step of the clock was hidden at the miss.
TEST(TriggerMatch, a_miss_among_late_images_hides_no_clock_set) {
  // Late from the first on, so nothing sooner is known.
  TriggerMatch at_the_miss(500);
  for (std::uint64_t k = 0; k < 40; ++k) image(at_the_miss, k, static_cast<double>(k), 0, 3 * kPeriod);
  EXPECT_EQ(image(at_the_miss, 40, 41).pulse, 41U) << "on time at the miss itself: sooner than its count says, so no clock that was set";
  TriggerMatch match(500);
  for (std::uint64_t k = 0; k < 40; ++k) image(match, k, static_cast<double>(k), 0, 3 * kPeriod);
  EXPECT_EQ(image(match, 40, 41, 0, 3 * kPeriod).pulse, 41U);
  for (std::uint64_t k = 41; k < 100; ++k) {
    const auto out = image(match, k, static_cast<double>(k + 1));
    ASSERT_EQ(out.said, Said::matched) << k;
    ASSERT_EQ(out.pulse, k + 1);
  }
}

/// What was known at a miss is known for 32 images, and not past a new count or an image without a time. Late by one period from the first image
/// on, with a miss among them: the first on time after that comes sooner by as much as a hidden step would show.
TEST(TriggerMatch, what_a_miss_hid_is_asked_for_32_images_and_in_its_own_count) {
  const auto late_with_a_miss = [] {
    TriggerMatch match(500);
    for (std::uint64_t k = 0; k < 40; ++k) image(match, k, static_cast<double>(k), 0, kPeriod);
    EXPECT_EQ(image(match, 40, 41, 0, kPeriod).pulse, 41U);
    return match;
  };
  {
    TriggerMatch match = late_with_a_miss();
    for (std::uint64_t k = 41; k < 80; ++k) image(match, k, static_cast<double>(k + 1), 0, kPeriod);
    EXPECT_EQ(image(match, 80, 81).said, Said::matched);
  }
  {
    TriggerMatch match = late_with_a_miss();
    match.start_over();
    EXPECT_EQ(image(match, 0, 50).said, Said::first);
    EXPECT_EQ(image(match, 1, 51).said, Said::matched);
  }
  {
    TriggerMatch match = late_with_a_miss();
    EXPECT_EQ(match.take(41, kCameraTimeUnknown, kHere).said, Said::no_clock);
    EXPECT_EQ(image(match, 42, 43).said, Said::first);
    EXPECT_EQ(image(match, 43, 44).said, Said::matched);
  }
}

/// A trigger truly missed, and soon after it a step of two periods that a late image hides: the two together are what was counted as missed.
TEST(TriggerMatch, a_step_hidden_soon_after_a_miss_is_said_too) {
  TriggerMatch match = warmed();
  EXPECT_EQ(image(match, 40, 41).pulse, 41U);
  EXPECT_EQ(image(match, 41, 42, 2 * kPeriod, kPeriod * 17 / 10).pulse, 44U) << "read as two triggers missed";
  const auto seen = image(match, 42, 43, 2 * kPeriod);
  EXPECT_EQ(seen.said, Said::clock_set);
  EXPECT_EQ(seen.set, Set::hidden);
  // Each miss has 32 images of its own.
  TriggerMatch longer = warmed();
  EXPECT_EQ(image(longer, 40, 41).pulse, 41U);
  for (std::uint64_t k = 41; k < 60; ++k) image(longer, k, static_cast<double>(k + 1));
  for (std::uint64_t k = 60; k < 80; ++k) ASSERT_EQ(image(longer, k, static_cast<double>(k + 1), kPeriod, kPeriod * 7 / 10).pulse, k + 2);
  EXPECT_EQ(image(longer, 80, 81, kPeriod).said, Said::clock_set) << "40 images after the first miss, 20 after the second";
}

/// A run of late images so long that they were taken for this camera's usual time, and that then ended, leaves nothing behind: 4,000 images and
/// 2 periods of drift later, a clock set forward at a missed trigger is said.
TEST(TriggerMatch, a_long_run_of_late_images_that_ended_hides_no_later_step) {
  TriggerMatch match = warmed();
  const auto drift = [](std::uint64_t k) { return -static_cast<std::int64_t>(static_cast<double>(k) * 500e-6 * kPeriod); };
  for (std::uint64_t k = 40; k < 4'400; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), drift(k), k < 400 ? 3 * kPeriod : 0).pulse, k);
  const auto out = image(match, 4'400, 4'401, drift(4'401) + kPeriod);
  EXPECT_EQ(out.said, Said::clock_set);
  EXPECT_EQ(out.pulse, 4'400U);
}

/// The clock set back by a period at a missed trigger: count and clock both say one step, and the eye stands a trigger early with nothing to
/// see at the time. Its images come a period later from then on, and after 256 of them on end that is said, once, at the first one's pulse.
TEST(TriggerMatch, a_whole_period_later_for_good_is_said_once) {
  for (const int by : {1, 3}) {
    TriggerMatch match = warmed();
    int times = 0;
    for (std::uint64_t k = 40; k < 3'000; ++k) {
      const auto out = image(match, k, static_cast<double>(k) + by, -by * kPeriod, k % 10 == 0 ? kPeriod / 2 : 0);
      ASSERT_EQ(out.said, Said::matched) << k;
      ASSERT_EQ(out.pulse, k);
      if (out.later_pulse == 0) continue;
      ++times;
      EXPECT_EQ(k, 40U + TriggerMatch::kForGood - 1);
      EXPECT_EQ(out.later_pulse, 40U);
      EXPECT_NEAR(out.later_periods, by, 0.01);
    }
    EXPECT_EQ(times, 1) << by;
  }
}

/// How much later is the least of the 256, whichever of them it was; and images that came 0.4 later before are this camera's usual ones, from
/// which it is counted.
TEST(TriggerMatch, how_much_later_is_counted_from_the_usual_time_to_the_soonest_of_the_late_ones) {
  TriggerMatch match = warmed();
  for (std::uint64_t k = 40; k < 140; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), 0, kPeriod * 4 / 10).later_pulse, 0U);
  for (std::uint64_t k = 140; k < 140 + TriggerMatch::kForGood; ++k) {
    const bool last = k == 140 + TriggerMatch::kForGood - 1;
    const auto out = image(match, k, static_cast<double>(k), 0, kPeriod * (last ? 18 : 14) / 10);
    ASSERT_EQ(out.later_pulse, last ? 140U : 0U) << k;
    if (last) { EXPECT_NEAR(out.later_periods, 1.0, 0.01); }
  }
}

/// What is no such change says nothing: a run of late images that ends, images later by no whole number of periods, and a clock that drifts by
/// 500 parts per million for 20,000 images, which is 10 periods in all.
TEST(TriggerMatch, images_later_for_a_while_or_by_a_part_of_a_period_or_by_drift_say_nothing) {
  {
    TriggerMatch match = warmed();
    for (std::uint64_t k = 40; k < 2'000; ++k) {
      const bool late = k % 300 < TriggerMatch::kForGood - 1;
      ASSERT_EQ(image(match, k, static_cast<double>(k), 0, late ? kPeriod : 0).later_pulse, 0U) << k;
    }
  }
  for (const double by : {0.4, 0.6, 1.5}) {
    TriggerMatch match = warmed();
    for (std::uint64_t k = 40; k < 2'000; ++k)
      ASSERT_EQ(image(match, k, static_cast<double>(k), 0, static_cast<std::int64_t>(by * kPeriod)).later_pulse, 0U) << by << " " << k;
  }
  for (const double ppm : {500.0, -500.0}) {
    TriggerMatch match(500);
    for (std::uint64_t k = 1; k < 20'000; ++k) {
      const auto t = static_cast<double>(k);
      const auto out = image(match, k, t, static_cast<std::int64_t>(t * kPeriod * ppm * 1e-6));
      ASSERT_EQ(out.later_pulse, 0U) << ppm << " " << k;
      ASSERT_EQ(out.pulse, k) << ppm;
    }
  }
}

/// A clock found set, a silence, an image without a time or a new count ends what was known of how soon the images come, late ones on end with it.
TEST(TriggerMatch, what_ends_a_delay_ends_the_count_of_late_images) {
  for (const int what : {0, 1, 2, 3, 4}) {
    TriggerMatch match = warmed();
    for (std::uint64_t k = 40; k < 240; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k), 0, kPeriod).later_pulse, 0U);
    if (what == 0) match.take(240, kFrom - 50 * kPeriod, kHere + 241 * kPeriod + kLag);  // set back 290 periods
    if (what == 1) image(match, 240, 240 + 400, 0, kPeriod);
    if (what == 2) match.take(240, kCameraTimeUnknown, kHere);
    if (what == 3) match.start_over();
    if (what == 4) { EXPECT_EQ(match.take(640, kFrom + 640 * kPeriod, kHere + 641 * kPeriod + kLag).said, Said::matched) << "a silence the count agrees with"; }
    const double from = what == 1 ? 400 : 0;
    const std::int64_t off = what == 0 ? -290 * kPeriod : 0;
    for (std::uint64_t k = what == 4 ? 641 : 241; k < 1'000; ++k) ASSERT_EQ(image(match, k, static_cast<double>(k) + from, off, kPeriod).later_pulse, 0U) << what << " " << k;
  }
}

/// A heavy mix of faults, far above anything real: 400 sessions of 1,500 triggers with missed triggers, late images and clocks set forward
/// and back, most often at a missed trigger. An eye may come to stand on another trigger with nothing said, a slip, only where its clock
/// was set back at a missed trigger (pattern 2 of the design's §4.6), which its own data cannot show at the time, or where a clock so set
/// goes forward again: then its images only come as soon as they did before, as after a run of late ones. A clock set forward that a late
/// image hid is said within the next images.
TEST(TriggerMatch, the_heavy_mix_slips_only_by_pattern_2) {
  int pattern_2 = 0, undone = 0, hidden = 0, forward_at_a_miss = 0;
  for (std::uint64_t session = 0; session < 400; ++session) {
    std::mt19937_64 rng(session + 1);
    const auto one = [&] { return static_cast<double>(rng() >> 11) * 0x1p-53; };
    TriggerMatch match(500);
    double off = 0, was = 0, unseen = 0;  // the clock's, in periods; and how much of it was set back with no clock set or unsure image since
    std::uint64_t count = 0;
    std::int64_t place = 0, came = 0;
    std::uint64_t last_hidden = 0;
    int waiting = 0;  // so many images since a step forward that was not said
    bool missed = false;
    for (int t = 0; t < 1'500; ++t) {
      const bool miss = t > 0 && one() < 0.006;
      if (t > 0 && one() < (miss || missed ? 0.15 : 0.003)) off += (one() < 0.6 ? 1 : -1) * (session % 2 == 0 ? 0.3 + one() * 4 : 1 + std::floor(one() * 3));
      const double late = one() < 0.03 ? 0.3 + 0.9 * one() : 0.01 * one();
      if (miss) {
        missed = true;
        continue;
      }
      const double step = off - was;
      // Images come one after another: one that waits for a late one is late too.
      came = std::max(kHere + static_cast<std::int64_t>((t + late) * kPeriod) + kLag, came + 10'000);
      const auto out = match.take(count++, kFrom + static_cast<std::int64_t>((t + off) * kPeriod), came);
      const std::int64_t now = static_cast<std::int64_t>(out.pulse) - t;
      forward_at_a_miss += missed && step >= 0.75 && out.said == Said::clock_set;
      if (out.said != Said::matched) unseen = 0;
      if (waiting > 0 && out.said != Said::matched) {
        ASSERT_TRUE(out.set == Set::hidden || (out.ahead_pulse != 0 && out.ahead_pulse <= last_hidden))
            << "session " << session << ", trigger " << t << ": what was found does not say that the eye may stand ahead since pulse " << last_hidden;
      }
      if (waiting > 0) waiting = out.said != Said::matched ? 0 : waiting + 1;
      ASSERT_LE(waiting, 20) << "session " << session << ", trigger " << t << ": a clock set forward is not said";
      if (now != place && out.said == Said::matched) {
        if (step < 0 && missed) {
          ++pattern_2, unseen -= step;
        } else if (step > 0 && unseen > 0) {
          ++undone, unseen = std::max(0.0, unseen - step);
        } else if (step > 0 && late - step > -0.5) {
          ++hidden, waiting = 1, last_hidden = out.pulse;
        } else {
          FAIL() << "session " << session << ", trigger " << t << ": a slip of " << now - place << " with a step of " << step
                 << ", missed " << missed << ", late " << late;
        }
      }
      place = now, was = off, missed = false;
    }
  }
  EXPECT_GT(pattern_2, 20);
  EXPECT_GT(forward_at_a_miss, 100) << "the mix holds what the fix is for";
  EXPECT_GT(hidden, 0);
  EXPECT_LT(undone, pattern_2);
}

/// An image with no time of its camera's takes the count.
TEST(TriggerMatch, no_time_takes_the_count) {
  for (const std::int64_t none : {TriggerMatch::kNoTime, -TriggerMatch::kNoTime, kCameraTimeUnknown}) {
    TriggerMatch match(500);
    EXPECT_EQ(match.take(10, none, kHere).said, Said::no_clock);
    const auto out = match.take(12, none, kHere);
    EXPECT_EQ(out.said, Said::no_clock);
    EXPECT_EQ(out.pulse, 12U);
    EXPECT_EQ(match.wrapped(65'535, 0, none), 0U) << "no clock says that a counter went round";
    EXPECT_EQ(image(match, 13, 0).pulse, 13U) << "a time again: the count, and the clock from there";
    EXPECT_EQ(image(match, 14, 1).said, Said::matched);
    EXPECT_EQ(match.take(16, none, kHere).pulse, 16U) << "and none again";
  }
}

/// A counter of 16 or 32 bits that goes round by as many images as the clock says is no new count (M4, XY-050).
TEST(TriggerMatch, a_counter_that_goes_round_is_no_new_count) {
  TriggerMatch match(500);
  image(match, 65'534, 0), image(match, 65'535, 1);
  EXPECT_EQ(match.wrapped(65'535, 0, kFrom + 2 * kPeriod), 65'536U);
  EXPECT_EQ(match.wrapped(65'535, 2, kFrom + 4 * kPeriod), 65'536U) << "one image lost on the way";
  EXPECT_EQ(match.wrapped(65'535, 0, kFrom + 90 * kPeriod), 0U) << "the clock disagrees: a count that started over";
  EXPECT_EQ(match.wrapped(65'535, 0, kFrom), 0U) << "the clock went back with it";
  TriggerMatch wide(500);
  image(wide, 4'294'967'295, 0);
  EXPECT_EQ(wide.wrapped(4'294'967'295, 0, kFrom + kPeriod), std::uint64_t{1} << 32);
}

TEST(TriggerMatch, a_count_that_starts_over_begins_again_at_its_count) {
  TriggerMatch match = warmed();
  EXPECT_EQ(image(match, 40, 41).pulse, 41U);
  match.start_over();
  const auto out = image(match, 0, 100);
  EXPECT_EQ(out.said, Said::first);
  EXPECT_EQ(out.pulse, 0U);
  EXPECT_EQ(image(match, 1, 102).said, Said::unsure) << "its arrivals are learned again";
}

}  // namespace
}  // namespace xgaze
