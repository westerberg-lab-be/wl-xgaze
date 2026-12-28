// The camera's count starts over, and one eye has no whole image just then (XY-165): it goes over to the new count with its first whole
// image, in the live samples and in the files, and nobody goes over who should not.
#include <gtest/gtest.h>

#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "../../src/count_began.hpp"
#include "folder.hpp"
#include "hand_rig.hpp"
#include "plain_eye.hpp"
#include "roomy.hpp"
#include "rows.hpp"
#include "xgaze/record_again.hpp"
#include "xgaze/track.hpp"

namespace xgaze {
namespace {

using live::Mark;

/// One count of pulses: a letter a pulse for each eye, its image whole (w) or incomplete (b).
struct Count {
  std::string left, right;
  std::int64_t gap = 0;  ///< periods without a pulse before it. From one count's beginning to the next's: `CountBegan::kLeast` or more
};

std::string times(char letter, std::size_t many) { return std::string(many, letter); }

/// Two cameras on one trigger, a pulse at a time: the next is given when both have taken this one. So one eye's threads never run ahead of
/// the other's, and each test says itself what happens in what order.
struct Played {
  static constexpr std::int64_t kStart = 5'000 * kMs;
  Folder folder;
  SteppedClock clock{kStart};
  std::unique_ptr<Recorder> recorder;
  std::unique_ptr<Rig> rig;
  const Picture picture = eye();
  double ppm = 0;  ///< how much longer the trigger's period is than the cameras' files say, by this PC's clock
  std::vector<live::Message> messages;
  std::array<std::uint64_t, 2> given{};
  bool together = true;
  /// Off where one eye is left out, its count not being the other's: in step the other then holds its image until one of this eye's is of its count
  /// again, or this eye ends, for only they bring the time on. So the images are given ahead, as files have them. A live session's clock goes on by
  /// itself (`live_an_eye_waits_for_no_other_that_is_left_out`).
  bool one_at_a_time = true;

  static Setup setup() {
    Setup out;
    for (auto& eye : out.eyes) eye.camera = at_rate();
    return out;
  }
  explicit Played(bool recorded_from_the_start = true, bool video = false) {
    recorder = std::make_unique<Recorder>(folder.places(), setup(), Keep::full, roomy(), clock);
    if (!video) recorder->stop_video("a test");
    rig = std::make_unique<Rig>(Tracker::Options{.in_step = true, .clock = clock, .recorder = recorded_from_the_start ? recorder.get() : nullptr});
  }
  std::int64_t arrives(std::int64_t place) const {
    return kStart + std::llround(static_cast<double>(place * kMs) * (1 + ppm * 1e-6));
  }
  void read() {
    while (const auto message = rig->cable.take()) messages.push_back(*message);
  }
  std::uint64_t taken(std::size_t eye) const {
    const auto counts = rig->tracker->counts();
    return counts.eyes[eye].images + counts.eyes[eye].incomplete;
  }
  void give(std::size_t eye, char letter, std::uint64_t pulse, std::int64_t place, std::int64_t late_ns = 0, const Picture* other = nullptr) {
    HandCamera& camera = eye == 0 ? *rig->left : *rig->right;
    if (letter == 'w') camera.give(pulse, arrives(place) + late_ns, other ? *other : picture, live::Barcode::unknown, place * kMs);
    else camera.give_broken(arrives(place) + late_ns);
    ++given[eye];
  }
  void both_have_them() {
    if (!one_at_a_time) return read();
    // Else one eye waits for an image of the other's that is not taken for one of its pulse. The rest is then given all the same, to see what comes of it.
    const auto had = [&] { return taken(0) >= given[0] && taken(1) >= given[1]; };
    for (int ms = 0; together && !had(); ++ms) {
      if (ms == 10'000) ADD_FAILURE() << "the two eyes no longer go together", together = false;
      std::this_thread::sleep_for(1ms);
    }
    read();
  }
  /// Plays the counts; `before` is called ahead of each pulse.
  void play(const std::vector<Count>& counts, const std::function<void(std::size_t count, std::uint64_t pulse)>& before = {}) {
    std::int64_t place = 0;
    for (std::size_t count = 0; count < counts.size(); ++count) {
      const Count& one = counts[count];
      place += one.gap;
      for (std::uint64_t pulse = 0; pulse < one.left.size(); ++pulse, ++place) {
        if (before) before(count, pulse);
        give(0, one.left[pulse], pulse, place), give(1, one.right[pulse], pulse, place);
        ASSERT_NO_FATAL_FAILURE(both_have_them()) << count << " " << pulse;
      }
    }
  }
  void end() {
    rig->left->end("end of file"), rig->right->end("end of file");
    for (int ms = 0; ms < 30'000 && !rig->tracker->wait(1ms); ++ms) read();  // the socket holds few
    ASSERT_TRUE(rig->tracker->wait(0ms)) << "it never ended";
    read();
    recorder->close();
    ASSERT_TRUE(recorder->wait(30s));
  }

  /// One image of each eye a place, 400 places or as many as said, with the count that its back end gives it there; -1: it came incomplete, and was not counted. The
  /// right eye's comes 50 us later. From place `ahead` on they are given ahead.
  void counted(const std::function<std::int64_t(std::int64_t)>& left, const std::function<std::int64_t(std::int64_t)>& right, std::int64_t ahead,
               std::int64_t places = 400) {
    for (std::int64_t place = 0; place < places; ++place) {
      one_at_a_time = place < ahead;
      const std::int64_t l = left(place), r = right(place);
      give(0, l < 0 ? 'b' : 'w', static_cast<std::uint64_t>(l), place);
      give(1, r < 0 ? 'b' : 'w', static_cast<std::uint64_t>(r), place, 50'000);
      ASSERT_NO_FATAL_FAILURE(both_have_them()) << place;
    }
  }
  /// Rows that say of two images that they are of one pulse, and they are not: the cameras' clocks tell.
  std::size_t wrong_pairs() const {
    const RowsOnDisk there(folder.session());
    std::size_t wrong = 0;
    for (std::size_t k = 0; k < there.size(); ++k) {
      wrong += there.at(k, "left_came") == 1 && there.at(k, "right_came") == 1 &&
               there.at<std::int64_t>(k, "left_camera_ns") != there.at<std::int64_t>(k, "right_camera_ns");
    }
    return wrong;
  }

  /// The samples and the rows say of every pulse from `count`, `pulse` on what was played: whose image came, under its own count and pulse.
  void says_the_truth(const std::vector<Count>& counts, std::size_t recorded_count = 0, std::uint64_t recorded_pulse = 0) {
    // Of the runs, in order, each is a count.
    std::map<std::uint32_t, std::size_t> runs;
    std::map<std::pair<std::size_t, std::uint64_t>, std::array<Mark, 2>> sent;
    for (const live::Message& message : messages) {
      const std::size_t count = runs.try_emplace(message.run, runs.size()).first->second;
      EXPECT_TRUE(sent.try_emplace({count, message.samples[0].pulse}, std::array{message.samples[0].left.coarse_mark, message.samples[0].right.coarse_mark}).second);
    }
    std::map<std::pair<std::size_t, std::uint64_t>, std::array<bool, 2>> rows;
    const RowsOnDisk there(folder.session());
    for (std::size_t k = 0; k < there.size(); ++k) {
      rows[{there.at<std::uint32_t>(k, "restarts") + recorded_count, there.at(k, "pulse")}] = {there.at(k, "left_came") == 1, there.at(k, "right_came") == 1};
    }
    std::size_t wrong_samples = 0, wrong_rows = 0, extra = 0;
    std::string first;
    for (std::size_t count = 0; count < counts.size(); ++count) {
      const std::array<const std::string*, 2> eyes{&counts[count].left, &counts[count].right};
      for (std::uint64_t pulse = 0; pulse < eyes[0]->size(); ++pulse) {
        const std::array<bool, 2> whole{(*eyes[0])[pulse] == 'w', (*eyes[1])[pulse] == 'w'};
        const auto sample = sent.find({count, pulse});
        const auto row = rows.find({count, pulse});
        const bool in_the_files = std::pair(count, pulse) >= std::pair(recorded_count, recorded_pulse);
        for (std::size_t eye = 0; eye < 2; ++eye) {
          const bool came = sample != sent.end() && sample->second[eye] != Mark::no_image && sample->second[eye] != Mark::late;
          if (came != whole[eye]) ++wrong_samples;
          const bool in_row = row != rows.end() && row->second[eye];
          if (in_the_files && in_row != whole[eye]) ++wrong_rows;
          if (first.empty() && (came != whole[eye] || (in_the_files && in_row != whole[eye])))
            first = "count " + std::to_string(count) + ", pulse " + std::to_string(pulse) + (eye == 0 ? ", left" : ", right");
        }
      }
    }
    for (const auto& [at, came] : rows) extra += at.first >= counts.size() || at.second >= counts[at.first].left.size();
    EXPECT_EQ(wrong_samples, 0U) << "the first wrong: " << first;
    EXPECT_EQ(wrong_rows, 0U) << "the first wrong: " << first;
    EXPECT_EQ(extra, 0U) << "rows of pulses that never were";
    EXPECT_EQ(rig->tracker->counts().new_runs, counts.size() - 1);
    EXPECT_EQ(text(folder.session() / "events.jsonl").find("\"no_row\""), std::string::npos);
  }
};

TEST(TrackerCounts, an_eye_with_no_whole_image_in_the_old_count_is_in_the_new_one_from_its_first) {
  const std::vector<Count> counts{{times('w', 30), times('b', 30)}, {times('w', 120), times('b', 5) + times('w', 115), 520}};
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  ASSERT_NO_FATAL_FAILURE(played.end());
  played.says_the_truth(counts);
}

/// The camera's clock goes on, so without the other eye the silence reads as 570 triggers missed.
TEST(TrackerCounts, an_eye_that_comes_back_at_a_higher_number_is_in_the_new_count) {
  const std::vector<Count> counts{{times('w', 520), times('w', 10) + times('b', 510)}, {times('w', 160), times('b', 50) + times('w', 110), 10}};
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  ASSERT_NO_FATAL_FAILURE(played.end());
  played.says_the_truth(counts);
  EXPECT_EQ(text(played.folder.session() / "events.jsonl").find("trigger_unsure"), std::string::npos);
}

/// Its first image after is the one numbered as its last before: that is no image twice.
TEST(TrackerCounts, an_eye_that_comes_back_at_the_same_number_is_in_the_new_count) {
  const std::vector<Count> counts{{times('w', 60), times('w', 10) + times('b', 50)}, {times('w', 40), times('b', 9) + times('w', 31), 500}};
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  ASSERT_NO_FATAL_FAILURE(played.end());
  played.says_the_truth(counts);
  EXPECT_EQ(played.rig->tracker->counts().eyes[1].repeated, 0U);
}

TEST(TrackerCounts, counts_that_started_over_more_than_once_are_all_passed) {
  const std::vector<Count> counts{{times('w', 40), times('w', 5) + times('b', 35)},
                                  {times('w', 60), times('b', 60), 10},
                                  {times('w', 50), times('b', 50), 30},
                                  {times('w', 60), times('b', 20) + times('w', 40), 505},
                                  {times('b', 12) + times('w', 40), times('w', 52), 5}};
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  ASSERT_NO_FATAL_FAILURE(played.end());
  played.says_the_truth(counts);
}

/// A tenth of a second without a whole image, and an eye goes over to a change that the other has reached.
TEST(TrackerCounts, a_recording_begun_before_its_first_whole_image_loses_none_of_that_eye) {
  const std::vector<Count> counts{{times('w', 30), times('b', 30)}, {times('w', 220), times('b', 130) + times('w', 90), 520}};
  Played played(false);
  std::optional<std::uint64_t> from;
  ASSERT_NO_FATAL_FAILURE(played.play(counts, [&](std::size_t count, std::uint64_t pulse) {
    if (count == 1 && pulse == 10) from = played.rig->tracker->record(played.recorder.get());
  }));
  ASSERT_NO_FATAL_FAILURE(played.end());
  ASSERT_EQ(from, 10U);
  played.says_the_truth(counts, 1, 10);
  EXPECT_EQ(played.rig->tracker->counts().eyes[1].late, 0U);
}

TEST(TrackerCounts, nor_does_a_change_of_settings_before_it) {
  const std::vector<Count> counts{{times('w', 30), times('b', 30)}, {times('w', 220), times('b', 130) + times('w', 90), 520}};
  Played played;
  std::optional<std::uint64_t> from;
  ASSERT_NO_FATAL_FAILURE(played.play(counts, [&](std::size_t count, std::uint64_t pulse) {
    if (count == 1 && pulse == 10) from = played.rig->tracker->change({.find = {}, .judge = {}, .number = 8});
  }));
  ASSERT_NO_FATAL_FAILURE(played.end());
  ASSERT_EQ(from, 10U);
  played.says_the_truth(counts);
  EXPECT_EQ(played.messages.back().settings, 8U);
  EXPECT_EQ(played.rig->tracker->counts().eyes[1].late, 0U);
}

/// The trigger's period is 500 ppm longer than the files say, the most this code allows for: at pulse 1600 the count and this PC's clock are
/// 0.8 ms apart. The eye goes over, and nobody says that the cameras started on different triggers.
TEST(TrackerCounts, late_in_a_count_whose_clock_runs_off_too) {
  const std::vector<Count> counts{{times('w', 40), times('b', 40)}, {times('w', 1700), times('b', 1600) + times('w', 100), 520}};
  Played played;
  played.ppm = 500;
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  ASSERT_NO_FATAL_FAILURE(played.end());
  played.says_the_truth(counts);
  EXPECT_NE(played.messages.back().samples[0].flags & live::kInStep, 0);
  EXPECT_EQ(played.rig->tracker->counts().apart, 0U);
}

/// Its camera missed 3 triggers while it was away, so its count is 3 behind. It is in the new count all the same, and that the two do not go
/// together is seen once 32 images of each have come since.
TEST(TrackerCounts, one_that_missed_triggers_meanwhile_is_not_called_together) {
  Played played;
  const std::vector<Count> counts{{times('w', 40), times('b', 40)}, {times('w', 100), times('b', 100), 520}};
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  for (std::int64_t k = 0; k < 60; ++k) {
    played.give(0, 'w', static_cast<std::uint64_t>(100 + k), 660 + k), played.give(1, 'w', static_cast<std::uint64_t>(97 + k), 660 + k);
    ASSERT_NO_FATAL_FAILURE(played.both_have_them());
  }
  ASSERT_NO_FATAL_FAILURE(played.end());
  EXPECT_EQ(played.rig->tracker->counts().new_runs, 1U);
  EXPECT_GT(played.rig->tracker->counts().apart, 0U);
}

// Where nobody goes over -----------------------------------------------------------------------------------------------------

/// Images of the old count that this PC takes up only after the other eye's new count has begun, and that came late besides, by almost half of
/// what lies between the two counts' beginnings. The eye then sees its own count fall. Gone over before, it would begin a third run.
TEST(TrackerCounts, an_eye_that_is_merely_late_stays_until_its_own_count_falls) {
  for (const bool seen_before : {true, false}) {
    Played played;
    const std::vector<Count> old{{times('w', 20), times(seen_before ? 'w' : 'b', 20)}};
    ASSERT_NO_FATAL_FAILURE(played.play(old));
    played.give(0, 'w', 20, 20), played.give(0, 'w', 21, 21);
    // The new count begins 600 periods after the old one did. The right eye's from 20 on are still on their way.
    played.give(1, seen_before ? 'w' : 'b', 20, 20), played.give(1, 'b', 21, 21), played.give(1, 'b', 22, 22);
    for (std::int64_t k = 0; k < 3; ++k) {
      played.give(0, 'w', static_cast<std::uint64_t>(k), 600 + k), played.give(1, 'b', static_cast<std::uint64_t>(k), 600 + k);
      ASSERT_NO_FATAL_FAILURE(played.both_have_them());
    }
    played.give(1, 'w', 23, 23, 290 * kMs);
    ASSERT_NO_FATAL_FAILURE(played.both_have_them());
    for (std::int64_t k = 10; k < 40; ++k) {
      played.give(0, 'w', static_cast<std::uint64_t>(k), 600 + k), played.give(1, 'w', static_cast<std::uint64_t>(k), 600 + k);
      ASSERT_NO_FATAL_FAILURE(played.both_have_them());
    }
    ASSERT_NO_FATAL_FAILURE(played.end());
    EXPECT_EQ(played.rig->tracker->counts().new_runs, 1U) << seen_before;
    const live::Sample last = played.messages.back().samples[0];
    EXPECT_EQ(last.pulse, 39U);
    EXPECT_EQ(last.left.coarse_mark, Mark::good);
    EXPECT_EQ(last.right.coarse_mark, Mark::good);
  }
}

/// One count too high in one eye, and then its count falls: no count began anew. The other eye, whose camera had missed triggers before, stays on its
/// own pulses until it is believed again, and keeps what it knows of them. Gone over, it would stand so many triggers beside the first for good.
TEST(TrackerCounts, one_count_too_high_shifts_nobody) {
  for (const std::int64_t missed : {0, 1, 3}) {
    Played played;
    ASSERT_NO_FATAL_FAILURE(played.counted([](std::int64_t place) { return place == 100 ? 5000 : place; },
                                           [&](std::int64_t place) { return place < 50 ? place : place < 50 + missed ? -1 : place - missed; }, 102));
    ASSERT_NO_FATAL_FAILURE(played.end());
    EXPECT_EQ(played.wrong_pairs(), 0U) << missed;
    // Its image of place 101 besides, if that is measured after the 5000 was sent and before the left's count is seen to fall.
    const std::uint64_t late = played.rig->tracker->counts().eyes[1].late;
    EXPECT_TRUE(late == 64 || late == 65) << late << ", " << missed;
    EXPECT_EQ(played.rig->tracker->counts().new_runs, 1U) << missed;
  }
}

/// The left's count goes back by 2 and stays there: that shifts it against the right for good, and nothing says so but the two clocks. No count
/// began anew, so the right waits its 64 images, and that is all.
TEST(TrackerCounts, a_small_slip_that_stays_carries_nobody_over) {
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.counted([](std::int64_t place) { return place < 100 ? place : place - 2; }, [](std::int64_t place) { return place; }, 100));
  ASSERT_NO_FATAL_FAILURE(played.end());
  EXPECT_EQ(played.rig->tracker->counts().eyes[1].late, 64U);
}

/// One count too low, long after the count began, in a camera whose clock goes on: by that clock its images are then 4, 5, 6 (XY-169), as if a count
/// had begun just now. Its back end's count is back where it was with the next image, so nobody goes over.
TEST(TrackerCounts, one_count_too_low_carries_nobody_over) {
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.counted([](std::int64_t place) { return place == 600 ? 3 : place; }, [](std::int64_t place) { return place; }, 600, 760));
  ASSERT_NO_FATAL_FAILURE(played.end());
  EXPECT_EQ(played.rig->tracker->counts().eyes[1].late, 64U);
}

/// Two counts whose beginnings lie nearer than `CountBegan::kLeast`: a slip could look like it, so the eye that did not see it stays, as long as
/// its own number does not fall. Its images are then missing for a while, and none is in a row of another pulse's.
TEST(TrackerCounts, nobody_goes_over_to_a_count_that_began_too_soon_after_the_last) {
  for (const std::int64_t gap : {450, 475}) {
    Played played;
    const std::vector<Count> counts{{times('w', 40), times('w', 10) + times('b', 30)}, {times('w', 60), times('b', 20) + times('w', 40), gap}};
    const bool over = 40 + gap >= static_cast<std::int64_t>(CountBegan::kLeast);
    ASSERT_NO_FATAL_FAILURE(played.play(counts, [&](std::size_t count, std::uint64_t pulse) {
      if (!over && count == 1 && pulse == 20) played.one_at_a_time = false;
    }));
    ASSERT_NO_FATAL_FAILURE(played.end());
    EXPECT_EQ(played.messages.back().samples[0].right.coarse_mark == Mark::good, over) << gap;
    if (over) played.says_the_truth(counts);
    EXPECT_EQ(played.wrong_pairs(), 0U) << gap;
  }
}

/// By this PC's own clock, as in a session: while the right eye is left out, after one wrong count or a slip of the left's, each image of the left's
/// is sent before its next one comes.
TEST(TrackerCounts, live_an_eye_waits_for_no_other_that_is_left_out) {
  for (const bool slip : {false, true}) {
    Rig rig({});
    const Picture picture = eye();
    for (std::int64_t place = 0; place < 150 && !HasFailure(); ++place) {
      const auto count = static_cast<std::uint64_t>(place < 100 ? place : slip ? place - 2 : place == 100 ? 5000 : place);
      const auto pulse = static_cast<std::uint64_t>(slip && place >= 100 ? place - 2 : place);
      const std::int64_t arrived = (1000 + place) * kMs;
      rig.left->give(count, arrived, picture, live::Barcode::unknown, place * kMs);
      rig.right->give(static_cast<std::uint64_t>(place), arrived, picture, live::Barcode::unknown, place * kMs);
      for (;;) {
        const auto message = rig.message();
        ASSERT_TRUE(message) << "nothing sent for 10 s at place " << place << ", " << slip;
        const live::Sample& sample = message->samples[0];
        // The one wrong count is placed by the camera's clock (trigger_match.hpp): it shows in the next image, whose count falls.
        // While both eyes are in, either may be the late one here; from place 102 on only the left's images are in any sample.
        if (sample.pulse == pulse && (place < 102 || sample.left.coarse_mark == Mark::good)) break;
      }
    }
    rig.end();
    EXPECT_EQ(rig.tracker->counts().new_runs, 1U) << slip;
  }
}

/// The right eye is back in the new count 3 pulses above its last, and was away for more than half a second: one more image must agree, as after every
/// loss of 10 ms (welfare item 3; A8). In one count 3 pulses are 3 ms, and its first image is good. Reading the video again says the same.
TEST(TrackerCounts, the_judge_takes_going_over_for_a_loss) {
  for (const std::int64_t gap : {520, 0}) {  // 0: the same count goes on
    Played played(true, true);
    std::vector<Count> counts{{times('w', 40), times('w', 10) + times('b', 2) + times('w', 28)}};
    if (gap > 0) counts = {{times('w', 40), times('w', 10) + times('b', 30)}, {times('w', 40), times('b', 12) + times('w', 28), gap}};
    ASSERT_NO_FATAL_FAILURE(played.play(counts));
    ASSERT_NO_FATAL_FAILURE(played.end());
    played.says_the_truth(counts);
    std::map<std::uint64_t, Mark> marks;
    for (const live::Message& message : played.messages) {
      if (gap == 0 || message.run != played.messages[0].run) marks[message.samples[0].pulse] = message.samples[0].right.coarse_mark;
    }
    EXPECT_EQ(marks[12], gap > 0 ? Mark::not_believable : Mark::good) << gap;
    EXPECT_EQ(marks[13], Mark::good) << gap;

    const RetrackCounts again = read_again({.session = played.folder.session().string(), .storage = played.folder.storage().string(), .settings = "", .say = nullptr});
    EXPECT_EQ(again.eyes[1].video, again.eyes[1].came) << gap;
    const std::string rows = text(std::filesystem::path(again.folder) / "rows.bin");
    const RowsOnDisk live(played.folder.session());
    const std::size_t bytes = rows.size() / live.size(), mark = RowsOnDisk::offset("right_judged_coarse_mark").value();
    std::size_t other = 0;
    for (std::size_t k = 0; k < live.size(); ++k) {
      other += live.at(k, "right_came") == 1 && static_cast<unsigned char>(rows[k * bytes + mark]) != live.at(k, "right_judged_coarse_mark");
    }
    EXPECT_EQ(other, 0U) << gap;
  }
}

TEST(TrackerCounts, both_that_start_over_at_once_begin_one_run_each_time) {
  const std::vector<Count> counts{{times('w', 30), times('w', 30)}, {times('w', 7), times('w', 7), 3}, {times('w', 40), times('w', 40), 300}, {times('w', 3), times('w', 3), 1}, {times('w', 9), times('w', 9), 1}};
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  ASSERT_NO_FATAL_FAILURE(played.end());
  played.says_the_truth(counts);
}

TEST(TrackerCounts, one_eye_alone_goes_by_its_own_count) {
  const std::vector<Count> counts{{times('w', 30), times('b', 30)}, {times('w', 30), times('b', 30), 20}, {times('w', 30), times('b', 30), 400}};
  Played played;
  ASSERT_NO_FATAL_FAILURE(played.play(counts));
  ASSERT_NO_FATAL_FAILURE(played.end());
  played.says_the_truth(counts);
}

/// The pulses stop for 200 periods and go on in the same count, one eye away from shortly before, once until the pause ends and once for longer. The two stay on one
/// trigger, and no run begins.
TEST(TrackerCounts, a_pause_in_the_pulses_is_no_new_count) {
  for (const std::int64_t back_at : {40, 55}) {
    Played played;
    for (std::int64_t k = 0; k < 80; ++k) {
      const std::int64_t place = k < 40 ? k : k + 200;
      played.give(0, 'w', static_cast<std::uint64_t>(k), place), played.give(1, k < 35 || k >= back_at ? 'w' : 'b', static_cast<std::uint64_t>(k), place);
      ASSERT_NO_FATAL_FAILURE(played.both_have_them());
    }
    ASSERT_NO_FATAL_FAILURE(played.end());
    EXPECT_EQ(played.rig->tracker->counts().new_runs, 0U);
    const live::Sample last = played.messages.back().samples[0];
    EXPECT_EQ(last.pulse, 279U);
    EXPECT_EQ(last.left.coarse_mark, Mark::good);
    EXPECT_EQ(last.right.coarse_mark, Mark::good);
  }
}

// The two pieces alone ----------------------------------------------------------------------------------------------------

/// Two counts, whose beginnings lie 1000 ms apart: an image is of the one whose beginning it fits better.
TEST(TrackerCounts, an_image_is_of_the_count_whose_beginning_its_arrival_fits_better) {
  constexpr double kPeriod = 1e6;
  constexpr std::int64_t kOld = 7'000 * kMs, kNew = kOld + 1000 * kMs;
  CountBegan began;
  EXPECT_EQ(began.holds(0, kOld, kPeriod), std::nullopt) << "nothing said yet";
  for (std::uint64_t pulse = 0; pulse < 390; ++pulse) began.image(0, pulse, kOld + static_cast<std::int64_t>(pulse) * kMs, kPeriod);
  const auto late = [&](std::int64_t count_began, std::uint64_t pulse, std::int64_t ns) {
    return began.holds(pulse, count_began + static_cast<std::int64_t>(pulse) * kMs + ns, kPeriod);
  };
  began.image(1, 2, kNew + 2 * kMs, kPeriod);
  EXPECT_EQ(late(kNew, 50, 0), std::nullopt) << "one image alone may have a wrong count";
  began.image(1, 3, kNew + 3 * kMs, kPeriod);
  EXPECT_EQ(late(kNew, 50, 0), 1U);
  EXPECT_EQ(late(kNew, 50, -499 * kMs), 1U);
  EXPECT_EQ(late(kNew, 50, 3'600'000 * kMs), 1U) << "a pause is no reason to stay behind";
  EXPECT_EQ(late(kOld, 389, 0), std::nullopt);
  EXPECT_EQ(late(kOld, 389, 499 * kMs), std::nullopt);
  EXPECT_EQ(late(kOld, 389, 501 * kMs), 1U);
  EXPECT_EQ(began.holds(50, 0, kPeriod), std::nullopt) << "nobody knows when it came";
  EXPECT_EQ(began.holds(std::uint64_t{1} << 63, kNew, kPeriod), std::nullopt);
  began.image(1, 4, 0, kPeriod);  // nor is anything said by one of whose arrival nobody knows
  EXPECT_EQ(late(kNew, 50, 0), 1U);
  EXPECT_EQ(late(kOld, 389, 499 * kMs), std::nullopt);
}

/// What is no new count: nobody is told to go over, however far from this eye's beginning an image lies.
TEST(TrackerCounts, a_slip_or_one_wrong_count_says_nothing_to_the_other_eye) {
  constexpr double kPeriod = 1e6;
  constexpr std::int64_t kStart = 7'000 * kMs;
  /// The counts a back end gives, one a period; each that falls has another number.
  const auto told = [&](const std::function<std::uint64_t(std::int64_t)>& count, const std::function<std::int64_t(std::int64_t)>& place = {}) {
    CountBegan began;
    std::uint32_t number = 0;
    std::size_t times_told = 0;
    for (std::int64_t k = 0; k < 3000; ++k) {
      if (k > 0 && count(k) < count(k - 1)) ++number;
      const std::int64_t at = kStart + (place ? place(k) : k) * kMs;
      began.image(number, count(k), at, kPeriod);
      times_told += began.holds(0, at, kPeriod).has_value();
    }
    return times_told;
  };
  const auto usual = [](std::int64_t k) { return static_cast<std::uint64_t>(k); };
  EXPECT_EQ(told(usual), 0U);
  EXPECT_EQ(told([](std::int64_t k) { return static_cast<std::uint64_t>(k < 1000 ? k : k - 1000); }), 1999U) << "and this is one";
  for (const std::int64_t wrong : {0, 1, 100, 2000}) {
    EXPECT_EQ(told([&](std::int64_t k) { return static_cast<std::uint64_t>(k == wrong ? 9000 : k); }), 0U) << "too high: " << wrong;
    EXPECT_EQ(told([&](std::int64_t k) { return static_cast<std::uint64_t>(k == wrong ? 3 : k); }), 0U) << "too low: " << wrong;
  }
  EXPECT_EQ(told([](std::int64_t k) { return static_cast<std::uint64_t>(k < 1000 ? k : k - 511); }), 0U);
  EXPECT_EQ(told([](std::int64_t k) { return static_cast<std::uint64_t>(k < 1000 ? k : k - 2); }, [](std::int64_t k) { return k < 1500 ? k : k + 5000; }), 0U)
      << "a slip, and later a pause";
}

/// Reading the files again, an eye that was believed again has another number too, and goes on where it was.
TEST(TrackerCounts, only_an_eye_that_went_over_to_a_new_count_was_away) {
  constexpr double kPeriod = 1e6;
  CountOfTheLast last;
  EXPECT_FALSE(last.anew(0, 100, 1100 * kMs, kPeriod)) << "the first of all";
  EXPECT_FALSE(last.anew(0, 101, 5000 * kMs, kPeriod)) << "a pause";
  EXPECT_FALSE(last.anew(1, 165, 5064 * kMs, kPeriod)) << "believed again";
  EXPECT_TRUE(last.anew(2, 170, 6000 * kMs, kPeriod));
  EXPECT_FALSE(last.anew(2, 171, 6001 * kMs, kPeriod));
  EXPECT_FALSE(last.anew(3, 5, 7000 * kMs, kPeriod)) << "a pulse that falls the judge sees itself";
}

TEST(TrackerCounts, a_number_is_not_raised_twice) {
  CountNumber number;
  EXPECT_EQ(number.go_over(2), 2U);
  EXPECT_EQ(number.go_over(2), std::nullopt);
  EXPECT_FALSE(number.believe(0, 2)) << "its images have the number since";
  EXPECT_EQ(number.of(2), 2U);
  EXPECT_TRUE(number.believe(2, 5));
  EXPECT_EQ(number.of(2), 5U);
  EXPECT_EQ(number.go_over(5), std::nullopt);
  EXPECT_EQ(number.fell(), 3U);
  EXPECT_EQ(number.of(3), 6U);
  EXPECT_EQ(number.go_over(8), 5U);
  EXPECT_EQ(number.of(5), 8U);
}

/// The receiving thread goes over as the pairing thread believes the eye again: one of them does.
TEST(TrackerCounts, a_number_is_not_raised_twice_by_two_threads) {
  CountNumber number;
  std::atomic<std::uint32_t> seen{0}, to{0}, answered{0};
  constexpr std::uint32_t kTimes = 20'000;
  std::thread pairing([&] {
    for (std::uint32_t k = 1; k <= kTimes; ++k) {
      while (to.load() < k) std::this_thread::yield();
      number.believe(seen.load(), k);
      answered.store(k);
    }
  });
  std::uint32_t wrong = 0;
  for (std::uint32_t k = 1; k <= kTimes; ++k) {
    to.store(k);
    if (const auto now = number.go_over(k)) seen.store(*now);
    while (answered.load() < k) std::this_thread::yield();
    wrong += number.of(seen.load()) != k;
  }
  pairing.join();
  EXPECT_EQ(wrong, 0U);
}

}  // namespace
}  // namespace xgaze
