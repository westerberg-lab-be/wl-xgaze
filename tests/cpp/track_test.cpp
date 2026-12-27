// The path with its threads: images in, samples on a socket. What each piece does alone is tested beside it.
#include "xgaze/track.hpp"

#include <gtest/gtest.h>

#include <atomic>
#include <cstring>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include "folder.hpp"
#include "hand_rig.hpp"
#include "plain_eye.hpp"
#include "roomy.hpp"
#include "rows.hpp"
#include "socket_pair.hpp"

namespace xgaze {
namespace {

using namespace std::chrono_literals;
using live::Mark;
using live::Sample;

TEST(Tracker, the_newest_image_first) {
  // The clock stands still, so no eye is late for the time this takes. Both finders are held at image 0, and again at the
  // newest until image 0's sample is out: one that had both found before the other had its first would make that one late.
  SteppedClock still(7'000 * kMs);
  Gate gate, first_is_out;
  std::atomic<int> held{0};
  Rig rig({.clock = still, .before_finding = [&](Eye, std::uint64_t pulse) {
             if (pulse == 0) ++held, gate.pass();
             else first_is_out.pass();
           }});
  const AtTheEnd opened{gate}, and_this{first_is_out};
  const Picture old = eye(), newest = eye(230, 150);
  rig.both(0, 1 * kMs, old);
  ASSERT_TRUE(comes([&] { return held >= 2; }));
  for (std::uint64_t pulse = 1; pulse <= 5; ++pulse) rig.both(pulse, static_cast<std::int64_t>(pulse + 1) * kMs, pulse == 5 ? newest : old);
  ASSERT_TRUE(comes([&] { return rig.images(Eye::left) >= 6 && rig.images(Eye::right) >= 6; }));
  gate.open();

  const auto first = rig.message();
  ASSERT_TRUE(first);
  ASSERT_EQ(first->samples[0].pulse, 0U);
  first_is_out.open();
  const auto next = rig.message();
  ASSERT_TRUE(next);
  const Sample& sample = next->samples[0];
  EXPECT_EQ(sample.pulse, 5U);
  EXPECT_EQ(sample.gap, 4);
  EXPECT_EQ(sample.mid_ns, 6 * kMs);
  ASSERT_EQ(sample.left.fine_mark, Mark::good);
  EXPECT_NEAR(sample.left.p1[0], 224.6, 0.1) << "the newest image's own pixels";
  EXPECT_NEAR(sample.right.p1[1], 177.5, 0.1);
  rig.end();
  const auto counts = rig.tracker->counts();
  EXPECT_EQ(counts.eyes[0].late, 4U);
  EXPECT_EQ(counts.eyes[1].late, 4U);
  EXPECT_EQ(counts.send.sent, 2U);
}

TEST(Tracker, one_eye_passed_over_is_late_and_the_other_goes_on) {
  SteppedClock still(7'000 * kMs);
  Gate gate;
  std::atomic<int> held{0};
  std::atomic<std::uint64_t> left_at{0};
  Rig rig({.clock = still, .before_finding = [&](Eye eye, std::uint64_t pulse) {
             if (eye == Eye::left) left_at = pulse;
             if (eye == Eye::right && pulse == 0) ++held, gate.pass();
           }});
  const AtTheEnd opened{gate};
  const Picture picture = eye();
  rig.right->give(0, kMs, picture);
  ASSERT_TRUE(comes([&] { return held >= 1; }));
  for (std::uint64_t pulse = 1; pulse <= 3; ++pulse) rig.right->give(pulse, kMs, picture);
  ASSERT_TRUE(comes([&] { return rig.images(Eye::right) >= 4; }));
  for (std::uint64_t pulse = 1; pulse <= 3; ++pulse) {
    rig.left->give(pulse, kMs, picture);
    ASSERT_TRUE(comes([&] { return left_at == pulse; })) << "taken up, or the next would pass it over";
    if (pulse == 1) continue;
    const auto message = rig.message();  // each is let go as the left eye's next comes
    ASSERT_TRUE(message);
    EXPECT_EQ(message->samples[0].pulse, pulse - 1);
    EXPECT_EQ(message->samples[0].left.fine_mark, Mark::good);
    EXPECT_EQ(message->samples[0].right.fine_mark, Mark::late);
    EXPECT_EQ(message->samples[0].flags, live::kArrivalTime);
  }
  gate.open();
  const auto both = rig.message();
  ASSERT_TRUE(both);
  EXPECT_EQ(both->samples[0].pulse, 3U);
  EXPECT_EQ(both->samples[0].right.fine_mark, Mark::good);
  EXPECT_EQ(both->samples[0].flags, live::kArrivalTime | live::kInStep);
  EXPECT_EQ(both->samples[0].error_ns, live::kErrorUnknown);
  rig.end();
  EXPECT_EQ(rig.tracker->counts().eyes[1].late, 3U) << "two passed over, and image 0 measured too late";
  EXPECT_EQ(rig.tracker->counts().eyes[0].late, 0U);
}

/// In step, an image waits for the sample before it, so none is passed over however slow a finder is.
TEST(Tracker, in_step_nothing_is_passed_over) {
  SteppedClock clock;
  Rig rig({.in_step = true, .clock = clock, .before_finding = [](Eye eye, std::uint64_t) {
             if (eye == Eye::right) std::this_thread::sleep_for(3ms);
           }});
  const Picture picture = eye();
  const auto read = [&](std::uint64_t pulse) {
    const auto message = rig.message();
    ASSERT_TRUE(message) << pulse;
    const Sample& sample = message->samples[0];
    EXPECT_EQ(sample.pulse, pulse);
    EXPECT_EQ(sample.gap, 0);
    EXPECT_EQ(sample.mid_ns, static_cast<std::int64_t>(pulse) * kMs);
    EXPECT_GE(message->sent_ns, sample.mid_ns);
    EXPECT_EQ(sample.left.fine_mark, pulse == 7 ? Mark::no_image : Mark::good) << pulse;
    EXPECT_EQ(sample.right.fine_mark, pulse == 12 ? Mark::late : pulse == 15 ? Mark::no_image : Mark::good) << pulse;
    EXPECT_EQ(sample.barcode, pulse == 7 ? live::Barcode::unknown : live::Barcode::high);
  };
  for (std::uint64_t pulse = 1; pulse <= 20; ++pulse) {
    if (pulse != 7) rig.left->give(pulse, static_cast<std::int64_t>(pulse) * kMs, picture, live::Barcode::high);
    // Image 12 of the right eye takes half a millisecond longer to come, which is too long.
    if (pulse != 15) rig.right->give(pulse, static_cast<std::int64_t>(pulse) * kMs + (pulse == 12 ? kMs / 2 : 0), picture);
    if (pulse > 1) {
      ASSERT_NO_FATAL_FAILURE(read(pulse - 1));  // as they are given: the socket holds few (`SocketPair`)
    }
  }
  ASSERT_NO_FATAL_FAILURE(read(20));
  rig.end();
  const auto counts = rig.tracker->counts();
  EXPECT_EQ(counts.eyes[0].late, 0U);
  EXPECT_EQ(counts.eyes[1].late, 1U);
}

/// From image 11 on nothing in the images says which of two spots is P1. The eye that missed no image follows it by its place in the image
/// before; the one that missed image 11 has no such place, and says so rather than follow either (`Judge::p1_held`).
TEST(Tracker, p1_s_place_is_not_carried_over_a_missed_image) {
  SteppedClock clock;
  Rig rig({.in_step = true, .clock = clock});
  const Picture one = eye(), two = two_alike();
  const auto read = [&](std::uint64_t pulse) {
    const auto message = rig.message();
    ASSERT_TRUE(message) << pulse;
    const Sample& sample = message->samples[0];
    EXPECT_EQ(sample.pulse, pulse);
    EXPECT_EQ(sample.right.coarse_mark, Mark::good) << pulse;
    EXPECT_EQ(sample.left.coarse_mark, pulse < 11 ? Mark::good : pulse == 11 ? Mark::no_image : Mark::p1_lost) << pulse;
  };
  for (std::uint64_t pulse = 1; pulse <= 16; ++pulse) {
    const auto at = static_cast<std::int64_t>(pulse) * kMs;
    if (pulse != 11) rig.left->give(pulse, at, pulse < 11 ? one : two);
    rig.right->give(pulse, at, pulse < 11 ? one : two);
    if (pulse > 1) {
      ASSERT_NO_FATAL_FAILURE(read(pulse - 1));  // as they are given: the socket holds few (`SocketPair`)
    }
  }
  ASSERT_NO_FATAL_FAILURE(read(16));
  rig.end();
  EXPECT_EQ(rig.tracker->counts().eyes[0].p1_two, 5U);
  EXPECT_EQ(rig.tracker->counts().eyes[1].p1_two, 0U);
}

/// A recorder for two cameras of the test's own, its video stopped at once: each image is 136 kB.
struct Recorded {
  Folder folder;
  SteppedClock clock;
  Recorder recorder{folder.places(), setup(), Keep::full, roomy(), clock};
  static Setup setup() {
    Setup out;
    for (auto& eye : out.eyes) eye.camera = at_rate();
    return out;
  }
  /// Each row's run and pulse, and whether either eye's image came.
  struct Row {
    std::uint32_t run;
    std::uint64_t pulse;
    bool left, right;
    Sent sent;
  };
  void end() {
    recorder.close();
    while (!recorder.wait(1s)) {
    }
    EXPECT_TRUE(recorder.closed());
  }
  std::vector<Row> rows() {
    end();
    const RowsOnDisk there(folder.session());
    std::vector<Row> out;
    for (std::size_t k = 0; k < there.size(); ++k) {
      out.push_back({there.at<std::uint32_t>(k, "run"), there.at(k, "pulse"), there.at(k, "left_came") == 1,
                     there.at(k, "right_came") == 1, there.at<Sent>(k, "sent")});
    }
    return out;
  }
};

/// The design's §4.4, where samples carry arrivals: which eye's image `mid_ns` and `lab_ns` are of, in every row.
TEST(Tracker, time_of_names_the_eye_whose_arrival_it_is) {
  Recorded to;
  Rig rig({.in_step = true, .clock = to.clock, .recorder = &to.recorder});
  const Picture picture = eye();
  constexpr std::int64_t kNone = -1, kLate = kMs / 2;  // so late is too late for the sample
  struct Case {
    std::int64_t left, right;  // how long after the pulse each arrives
    unsigned is;
  };
  const std::vector<Case> cases{{0, 0, 1}, {0, 100'000, 1}, {100'000, 0, 2}, {0, kNone, 1}, {kNone, 0, 2}, {0, kLate, 1}, {kLate, 0, 2}, {kNone, kNone, 0}, {0, 0, 1}};
  for (std::size_t k = 0; k < cases.size(); ++k) {
    const std::uint64_t pulse = k + 1;
    const std::int64_t at = static_cast<std::int64_t>(pulse) * kMs;
    if (cases[k].left != kNone) rig.left->give(pulse, at + cases[k].left, picture);
    if (cases[k].right != kNone) rig.right->give(pulse, at + cases[k].right, picture);
  }
  rig.end();
  to.end();
  const RowsOnDisk rows(to.folder.session());
  ASSERT_EQ(rows.size(), cases.size());
  for (std::size_t k = 0; k < cases.size(); ++k) {
    const auto of = rows.at<std::uint8_t>(k, "time_of");
    EXPECT_EQ(of, cases[k].is) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "sent") != 0, cases[k].is != 0) << k;
    EXPECT_EQ(rows.at<std::int64_t>(k, "mid_ns"), of == 0 ? 0 : rows.at<std::int64_t>(k, of == 1 ? "left_arrived_ns" : "right_arrived_ns")) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "left_in_doubt"), cases[k].left == kNone ? 254 : 255) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "right_in_doubt"), cases[k].right == kNone ? 254 : 255) << k;
  }
}

/// And where the right eye's images arrive first and are measured too late, or neither eye's are measured at all.
TEST(Tracker, time_of_does_not_name_an_image_that_was_measured_too_late_for_its_sample) {
  Recorded to;
  Gate gate;
  std::atomic<int> held{0};
  std::atomic<std::uint64_t> left_at{0};
  Rig rig({.clock = to.clock, .before_finding = [&](Eye eye, std::uint64_t pulse) {
             if (eye == Eye::left) left_at = pulse;
             if (eye == Eye::right && pulse == 1) ++held, gate.pass();
           }, .recorder = &to.recorder});
  const AtTheEnd opened{gate};
  const Picture picture = eye();
  rig.right->give(1, kMs, picture);
  ASSERT_TRUE(comes([&] { return held >= 1; }));
  for (std::uint64_t pulse = 2; pulse <= 6; ++pulse) rig.right->give(pulse, static_cast<std::int64_t>(pulse) * kMs, picture);
  ASSERT_TRUE(comes([&] { return rig.images(Eye::right) >= 6; }));
  for (std::uint64_t pulse = 1; pulse <= 3; ++pulse) {
    rig.left->give(pulse, static_cast<std::int64_t>(pulse) * kMs + 100'000, picture);
    ASSERT_TRUE(comes([&] { return left_at == pulse; }));
    if (pulse > 1) {
      ASSERT_TRUE(rig.message());  // the one before is let go as this one comes
    }
  }
  rig.left->give(6, 6 * kMs + 100'000, picture);  // 4 and 5 were the right's alone, and passed over: no sample
  ASSERT_TRUE(comes([&] { return left_at == 6; }));
  gate.open();
  rig.end();
  to.end();
  const RowsOnDisk rows(to.folder.session());
  ASSERT_EQ(rows.size(), 6U);
  for (std::size_t k = 0; k < 3; ++k) {
    ASSERT_EQ(rows.at<std::uint8_t>(k, "right_came"), 1) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "right_fine_mark"), static_cast<std::uint8_t>(Mark::late)) << k;
    EXPECT_LT(rows.at<std::int64_t>(k, "right_arrived_ns"), rows.at<std::int64_t>(k, "left_arrived_ns")) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "time_of"), 1) << k;
    EXPECT_EQ(rows.at<std::int64_t>(k, "mid_ns"), rows.at<std::int64_t>(k, "left_arrived_ns")) << k;
  }
  for (std::size_t k = 3; k < 5; ++k) {
    EXPECT_EQ(rows.at<std::uint8_t>(k, "sent"), 0) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "time_of"), 2) << k;
    EXPECT_EQ(rows.at<std::int64_t>(k, "mid_ns"), 0) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "right_found_flags"), 0) << "nobody looked";
  }
}

/// The right eye sees one P1; the left has two spots alike from the first image on. With P4 hidden nothing tells them apart, and to 0.5 mm P4
/// tells nothing when it is in view either (the numpy finder's own test, and XY-122's, is in tests/test_finder.py).
TEST(Tracker, two_spots_alike_set_bit_0_and_give_no_signal) {
  Recorded to;
  Rig rig({.in_step = true, .clock = to.clock, .recorder = &to.recorder});
  const Picture one = eye();
  struct Case {
    double mm;
    bool p4;
  };
  std::vector<Case> cases;
  for (const double way : {1.0, -1.0}) {
    for (const double mm : {0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0}) {
      cases.push_back({way * mm, false});
      if (mm <= 0.5) cases.push_back({way * mm, true});
    }
  }
  const Picture nothing(kWide * kHigh, 20);
  std::uint64_t pulse = 0;
  for (const Case& now : cases) {
    // A picture without an eye between them, so that no spot is followed from the one before.
    for (const bool there : {false, true}) {
      ++pulse;
      const std::int64_t at = static_cast<std::int64_t>(pulse) * kMs;
      const bool late = there && pulse % 4 == 0;  // what an image that comes too late showed is said too
      rig.left->give(pulse, at + (late ? kMs / 2 : 0), there ? eye(200, 170, 7000, now.p4 ? 90 : 0, now.mm * 1000 / kUm) : nothing);
      rig.right->give(pulse, at, one);
    }
  }
  rig.end();
  to.end();
  const RowsOnDisk rows(to.folder.session());
  ASSERT_EQ(rows.size(), 2 * cases.size());
  for (std::size_t k = 0; k < rows.size(); ++k) {
    const Case& now = cases[k / 2];
    const bool there = k % 2 == 1;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "left_found_flags"), there ? 1 : 0) << now.mm << " " << now.p4;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "right_found_flags"), 0) << k;
    if (!there) continue;
    for (const char* const mark : {"left_fine_mark", "left_coarse_mark", "left_judged_fine_mark", "left_judged_coarse_mark"}) {
      EXPECT_NE(rows.at<std::uint8_t>(k, mark), static_cast<std::uint8_t>(Mark::good)) << mark << " " << now.mm << " " << now.p4;
    }
    for (const char* const none : {"left_fine_x", "left_coarse_x", "left_refused_fine_x", "left_refused_coarse_x", "left_found_p1_x", "left_found_p4_x"}) {
      EXPECT_TRUE(std::isnan(rows.at<float>(k, none))) << none << " " << now.mm << " " << now.p4;
    }
  }
}

/// P1 hidden at once, and a spot at its place that fills no pixel, with P4 as bright as before.
TEST(Tracker, a_dim_spot_sets_bit_1) {
  Recorded to;
  Rig rig({.in_step = true, .clock = to.clock, .recorder = &to.recorder});
  const Picture seen = eye(), dim = eye(200, 170, 140);
  for (std::uint64_t pulse = 1; pulse <= 10; ++pulse) {
    rig.left->give(pulse, static_cast<std::int64_t>(pulse) * kMs, seen);
    rig.right->give(pulse, static_cast<std::int64_t>(pulse) * kMs, pulse <= 4 ? seen : dim);
  }
  rig.end();
  to.end();
  const RowsOnDisk rows(to.folder.session());
  ASSERT_EQ(rows.size(), 10U);
  for (std::size_t k = 0; k < rows.size(); ++k) {
    EXPECT_EQ(rows.at<std::uint8_t>(k, "left_found_flags"), 0) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "right_found_flags"), k < 4 ? 0 : 2) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "right_judged_coarse_mark"), static_cast<std::uint8_t>(k < 4 ? Mark::good : Mark::p1_lost)) << k;
  }
}

TEST(Tracker, a_pulse_count_that_starts_over_is_a_new_run) {
  SteppedClock clock;
  Rig rig({.in_step = true, .clock = clock});
  const Picture picture = eye();
  std::int64_t at = 0;
  std::vector<std::pair<std::uint32_t, std::uint64_t>> got;
  for (const std::uint64_t pulse : {900, 901, 3, 4, 2}) rig.both(pulse, at += kMs, picture);
  for (int k = 0; k < 5; ++k) {
    const auto message = rig.message();
    ASSERT_TRUE(message);
    got.emplace_back(message->run, message->samples[0].pulse);
    EXPECT_EQ(message->samples[0].right.fine_mark, Mark::good);
    EXPECT_EQ(message->samples[0].gap, 0);
  }
  EXPECT_EQ(got[0], std::pair(kRun, std::uint64_t{900}));
  EXPECT_EQ(got[1], std::pair(kRun, std::uint64_t{901}));
  EXPECT_EQ(got[2].second, 3U);
  EXPECT_EQ(got[3].second, 4U);
  EXPECT_EQ(got[4].second, 2U);
  EXPECT_NE(got[2].first, kRun);
  EXPECT_EQ(got[2].first, got[3].first);
  EXPECT_NE(got[4].first, got[3].first);
  EXPECT_NE(got[4].first, kRun);
  rig.end();
  EXPECT_EQ(rig.tracker->counts().new_runs, 2U);
  EXPECT_EQ(rig.tracker->counts().send.refused, 0U);
}

TEST(Tracker, the_rows_start_over_with_the_run_and_no_image_goes_untold) {
  Recorded to;
  Rig rig({.in_step = true, .clock = to.clock, .recorder = &to.recorder});
  const Picture picture = eye();
  std::int64_t at = 0;
  for (const std::uint64_t pulse : {900, 901, 901, 3, 4, 2}) rig.both(pulse, at += kMs, picture);  // 901 twice
  rig.end();
  const auto rows = to.rows();
  ASSERT_EQ(rows.size(), 5U);
  const std::array<std::uint64_t, 5> pulses{900, 901, 3, 4, 2};
  for (std::size_t k = 0; k < 5; ++k) {
    EXPECT_EQ(rows[k].pulse, pulses[k]);
    EXPECT_TRUE(rows[k].left && rows[k].right) << pulses[k];
  }
  EXPECT_EQ(rows[0].run, kRun);
  EXPECT_EQ(rows[1].run, kRun);
  EXPECT_EQ(rows[2].run, rows[3].run);
  EXPECT_NE(rows[2].run, kRun);
  EXPECT_NE(rows[4].run, rows[3].run);
  const auto counts = to.recorder.counts();
  for (const auto& eye : counts.eyes) EXPECT_EQ(eye.images, 6U) << "the image that repeats a count is in the video";
  EXPECT_EQ(counts.not_noted + counts.rows_lost, 0U);
}

TEST(Tracker, a_row_says_what_became_of_its_sample) {
  Recorded to;
  Rig rig({.in_step = true, .clock = to.clock, .recorder = &to.recorder});
  const Picture picture = eye();
  const int room = 8192;  // a few messages; how much a system gives unasked differs
  ASSERT_EQ(setsockopt(rig.cable.give(), SOL_SOCKET, SO_SNDBUF, &room, sizeof room), 0);
  const auto nonsense = static_cast<live::Barcode>(9);  // which no message may carry, and no image of a video
  rig.left->give(1, kMs, picture, nonsense);
  rig.right->give(1, kMs, picture, nonsense);
  for (std::uint64_t pulse = 2; pulse < 60; ++pulse) rig.both(pulse, static_cast<std::int64_t>(pulse) * kMs, picture);
  rig.end();  // nobody read a single message: the socket filled up
  std::array<std::uint64_t, 4> count{};
  for (const auto& row : to.rows()) ++count.at(static_cast<std::size_t>(row.sent));
  const auto counts = rig.tracker->counts().send;
  EXPECT_EQ(count[static_cast<std::size_t>(Sent::none)], 0U);
  EXPECT_EQ(count[static_cast<std::size_t>(Sent::sent)], counts.sent);
  EXPECT_EQ(count[static_cast<std::size_t>(Sent::not_taken)], counts.full + counts.failed);
  EXPECT_EQ(count[static_cast<std::size_t>(Sent::refused)], counts.refused);
  EXPECT_EQ(counts.refused, 1U);
  EXPECT_GT(counts.sent, 0U);
  EXPECT_GT(counts.full, 0U);
  for (const auto& eye : to.recorder.counts().eyes) EXPECT_EQ(eye.lost, 1U);
}

TEST(Tracker, images_that_belong_to_no_run_are_counted_in_the_events) {
  Recorded to;
  Rig rig({.in_step = true, .clock = to.clock, .recorder = &to.recorder});
  const Picture picture = eye();
  to.recorder.stop_video("a test");
  // The left's count slips once, which starts a run; the right's does not fall, and is left out until the two number alike again.
  for (std::uint64_t pulse = 900; pulse < 1000; ++pulse) {
    rig.left->give(pulse == 902 ? 3 : pulse, static_cast<std::int64_t>(pulse) * kMs, picture);
    rig.right->give(pulse, static_cast<std::int64_t>(pulse) * kMs, picture);
  }
  rig.end();
  std::size_t left = 0, right = 0, sent = 0;
  for (const auto& row : to.rows()) left += row.left, right += row.right, sent += row.sent == Sent::sent;
  const std::string events = text(to.folder.session() / "events.jsonl");
  std::uint64_t left_out = 0;
  for (std::size_t at = 0; (at = events.find("\"no_row\",\"eye\":\"right\",\"count\":", at)) != std::string::npos;) {
    at = events.find("count", at) + 7;
    left_out += std::stoull(events.substr(at));
  }
  EXPECT_EQ(left, 100U);
  EXPECT_EQ(sent, rig.tracker->counts().send.sent) << "a sample waits for long here, and has its row all the same";
  EXPECT_GT(right, 30U);
  EXPECT_LT(right, 100U);
  EXPECT_GE(left_out, 100 - right);
  EXPECT_LE(left_out, 101 - right) << "the first believed again may have been told of before";
  // One had its row and was then found when its run was no longer believed: nothing more than that goes unsaid.
  EXPECT_LE(to.recorder.counts().not_noted, 1U);
}

/// Otherwise one wrong count from one camera would cost the other eye for the rest of the day. With the next image the two number alike again.
TEST(Tracker, one_wrong_count_does_not_cost_the_other_eye_for_good) {
  SteppedClock clock;
  // Both images of 902's moment come at once. The left one, with the wrong count, is heard of first here: the other way round the
  // right eye's 902 would still belong to the old count, and all would be one pulse later.
  std::atomic<const Tracker*> running{nullptr};
  Rig rig({.in_step = true, .clock = clock, .before_finding = [&](Eye eye, std::uint64_t pulse) {
             if (eye == Eye::right && pulse == 902) comes([&] { return running && running.load()->counts().new_runs == 1; });
           }});
  running = rig.tracker.get();
  const Picture picture = eye();
  int both = 0, last_alone = 0;
  for (std::uint64_t k = 0; k < 100; ++k) {
    // Read as they are given, for the socket holds few. What the wrong count's sample waits for is the next image.
    for (std::uint64_t pulse = 900 + k; pulse <= (k == 2 ? 903 : 900 + k) && k != 3; ++pulse) {
      rig.left->give(pulse == 902 ? 3 : pulse, static_cast<std::int64_t>(pulse) * kMs, picture);
      rig.right->give(pulse, static_cast<std::int64_t>(pulse) * kMs, picture);
    }
    const auto message = rig.message();
    ASSERT_TRUE(message) << k;
    const Sample& sample = message->samples[0];
    // From count 3 to 903 is a gap to the left eye's judge: its first value after it waits for the next to agree.
    EXPECT_EQ(sample.left.fine_mark, sample.pulse == 903 ? Mark::not_believable : Mark::good) << sample.pulse;
    if (sample.right.fine_mark == Mark::good) {
      ++both;
    } else {
      last_alone = static_cast<int>(sample.pulse);
    }
  }
  rig.end();
  EXPECT_EQ(last_alone, 3) << "902 of the right eye is of the old count";
  EXPECT_EQ(both, 100 - 1);
  EXPECT_EQ(rig.tracker->counts().new_runs, 1U);
  EXPECT_EQ(rig.tracker->counts().eyes[1].late, 1U);
}

/// Where nobody knows when an image came, nobody can say of which count it is. After 64 images, which is more than are ever on their way, the
/// eye is believed all the same.
TEST(Tracker, without_arrivals_an_eye_is_believed_again_after_64_images) {
  Rig rig({});
  const Picture picture = eye();
  std::uint64_t given = 0;
  const auto both = [&](std::uint64_t left, std::uint64_t right) {
    rig.left->give(left, 0, picture), rig.right->give(right, 0, picture);
    ++given;
    const auto done = [&](std::size_t eye) {
      std::uint64_t marked = 0;
      for (const auto& of : {rig.tracker->counts().eyes[eye].fine}) for (std::size_t mark = 0; mark < of.size(); ++mark) marked += of[mark];
      return marked;
    };
    // One sample a pulse of the left's, which is never behind.
    ASSERT_TRUE(comes([&] { return done(0) >= given; })) << left;
    while (rig.cable.take()) {
    }
  };
  for (std::uint64_t pulse = 900; pulse < 902; ++pulse) both(pulse, pulse);
  both(3, 902);
  for (std::uint64_t pulse = 903; pulse < 903 + 63 && !HasFatalFailure(); ++pulse) both(pulse, pulse);
  const std::uint64_t late = rig.tracker->counts().eyes[1].late;
  EXPECT_GE(late, 63U);
  for (std::uint64_t pulse = 966; pulse < 1000 && !HasFatalFailure(); ++pulse) both(pulse, pulse);
  rig.end();
  EXPECT_LT(rig.tracker->counts().eyes[1].late, late + 30);
  EXPECT_EQ(rig.tracker->counts().new_runs, 1U);
}

/// A counter that stands still would otherwise be a new run a thousand times a second.
TEST(Tracker, the_same_pulse_twice_is_one_image_and_counted) {
  SteppedClock clock;
  Rig rig({.in_step = true, .clock = clock});
  const Picture picture = eye();
  rig.both(5, kMs, picture);
  rig.both(5, 2 * kMs, picture);
  rig.both(6, 3 * kMs, picture);
  rig.end();
  EXPECT_EQ(rig.message()->samples[0].mid_ns, kMs);
  EXPECT_EQ(rig.message()->samples[0].pulse, 6U);
  EXPECT_FALSE(rig.cable.take());
  EXPECT_EQ(rig.tracker->counts().eyes[0].repeated, 1U);
  EXPECT_EQ(rig.tracker->counts().new_runs, 0U);
}

TEST(Tracker, one_camera_lost_leaves_the_other_eye) {
  SteppedClock clock;
  Rig rig({.in_step = true, .clock = clock});
  const Picture picture = eye();
  rig.both(1, kMs, picture);
  rig.right->end("lost");
  for (std::uint64_t pulse = 2; pulse <= 4; ++pulse) rig.left->give(pulse, static_cast<std::int64_t>(pulse) * kMs, picture);
  for (std::uint64_t pulse = 1; pulse <= 4; ++pulse) {
    const auto message = rig.message();
    ASSERT_TRUE(message);
    EXPECT_EQ(message->samples[0].pulse, pulse);
    EXPECT_EQ(message->samples[0].left.fine_mark, Mark::good);
    EXPECT_EQ(message->samples[0].right.fine_mark, pulse == 1 ? Mark::good : Mark::no_image);
  }
  EXPECT_EQ(rig.tracker->over(Eye::right), "lost");
  EXPECT_TRUE(rig.tracker->lost(Eye::right));
  EXPECT_FALSE(rig.tracker->over(Eye::left));
  EXPECT_FALSE(rig.tracker->wait(0ms));
  rig.end();
  EXPECT_FALSE(rig.tracker->lost(Eye::left));
  EXPECT_EQ(rig.tracker->over(Eye::left), "end of file");
}

/// Stopped while one eye waits for the other, or before any image, it ends.
TEST(Tracker, stops_when_asked_whatever_it_waits_for) {
  const Picture picture = eye();
  for (const bool in_step : {true, false}) {
    for (int images = 0; images < 3; ++images) {
      SteppedClock clock;
      Rig rig({.in_step = in_step, .clock = clock});
      for (int k = 1; k <= images; ++k) rig.left->give(static_cast<std::uint64_t>(k), k * kMs, picture);
      std::this_thread::sleep_for(5ms);
      rig.tracker->stop();
      for (int tenth = 0; tenth < 300 && !rig.tracker->wait(100ms); ++tenth) {
      }
      ASSERT_TRUE(rig.tracker->wait(0ms));
      EXPECT_EQ(rig.tracker->over(Eye::right), "stopped");
    }
  }
}

TEST(Tracker, refuses_two_rates) {
  const auto made = [](double left, double right) {
    SocketPair cable;
    return Tracker({std::make_unique<HandCamera>(left), {}, {}}, {std::make_unique<HandCamera>(right), {}, {}},
                   std::make_unique<Sender>(cable.give(), live::Message{}), kRun, {});
  };
  EXPECT_THROW(made(1000, 500), std::invalid_argument);
  EXPECT_NO_THROW(made(500, 500));
}

}  // namespace
}  // namespace xgaze
