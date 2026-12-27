// The lines that tell an image that came incomplete from one that never came (`image_incomplete`): how they are gathered on the receiving
// thread, and that each reaches the recording it belongs to.
#include "incomplete.hpp"

#include <gtest/gtest.h>

#include <memory>
#include <nlohmann/json.hpp>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#include "feed.hpp"
#include "folder.hpp"
#include "hand_rig.hpp"
#include "plain_eye.hpp"
#include "roomy.hpp"
#include "xgaze/track.hpp"

namespace xgaze {
namespace {

using Json = nlohmann::json;
using Pulse = std::optional<std::uint64_t>;

const Broken kTorn{{}, "a line is missing"}, kOther{{}, "another reason"};

TEST(Incomplete, one_line_for_a_run) {
  Incomplete gathers;
  EXPECT_FALSE(gathers.whole(10, 0, 10 * kMs));
  gathers.broken(kTorn, 11 * kMs), gathers.broken(kOther, 12 * kMs), gathers.broken(kTorn, 13 * kMs);
  EXPECT_FALSE(gathers.whole(14, 0, 14 * kMs)) << "it may go on";
  EXPECT_FALSE(gathers.whole(15, 0, 15 * kMs));
  EXPECT_FALSE(gathers.tick(1010 * kMs));
  const auto line = gathers.tick(1011 * kMs);
  ASSERT_TRUE(line) << "a second after the first of them, though no other came";
  EXPECT_EQ(line->count, 3U);
  EXPECT_EQ(line->after, Pulse(10));
  EXPECT_EQ(line->before, Pulse(14)) << "the first whole one, not the last";
  EXPECT_EQ(line->last, 10U);
  EXPECT_EQ(line->start, 0U);
  EXPECT_EQ(line->why, "a line is missing") << "the first one's";
  EXPECT_EQ(line->at_ns, 11 * kMs) << "when the first came";
  EXPECT_FALSE(gathers.tick(9000 * kMs)) << "told once";
  EXPECT_FALSE(gathers.over());
}

TEST(Incomplete, every_second_image_for_10_s_makes_10_lines) {
  Incomplete gathers;
  std::vector<Incomplete::Line> lines;
  const auto take = [&](const std::optional<Incomplete::Line>& line) {
    if (line) lines.push_back(*line);
  };
  for (std::uint64_t pulse = 0; pulse < 10'000; ++pulse) {
    const std::int64_t at = static_cast<std::int64_t>(pulse) * kMs;
    if (pulse % 2 == 0) {
      take(gathers.whole(pulse, 0, at));
    } else {
      take(gathers.tick(at));
      gathers.broken(kTorn, at);
    }
  }
  take(gathers.over());
  ASSERT_EQ(lines.size(), 10U);
  std::uint64_t all = 0;
  for (std::size_t k = 0; k < lines.size(); ++k) {
    all += lines[k].count;
    EXPECT_EQ(lines[k].after, Pulse(1000 * k));
    EXPECT_EQ(lines[k].last, 1000 * k + 998);
    EXPECT_EQ(lines[k].before, k < 9 ? Pulse(1000 * k + 1000) : std::nullopt) << "of the last one, none came after it";
  }
  EXPECT_EQ(all, 5'000U);
}

TEST(Incomplete, before_is_null_when_the_count_starts_over) {
  Incomplete gathers;
  gathers.whole(70, 4, 0);
  gathers.broken(kTorn, 1 * kMs);
  const auto line = gathers.whole(0, 5, 2 * kMs);
  ASSERT_TRUE(line) << "at once: a line is of one count";
  EXPECT_EQ(line->after, Pulse(70));
  EXPECT_EQ(line->before, std::nullopt);
  EXPECT_EQ(line->start, 4U);
  EXPECT_EQ(line->last, 70U);
  // Where a whole image of the old count came after them, it is known.
  gathers.broken(kTorn, 3 * kMs);
  gathers.whole(2, 5, 4 * kMs);
  const auto known = gathers.whole(0, 6, 5 * kMs);
  ASSERT_TRUE(known);
  EXPECT_EQ(known->after, Pulse(0));
  EXPECT_EQ(known->before, Pulse(2));
  EXPECT_EQ(known->start, 5U);
  // And the first of a new count has none before it: that one's number is of another count.
  gathers.whole(9, 6, 6 * kMs);
  gathers.whole(3, 7, 7 * kMs);
  gathers.broken(kTorn, 8 * kMs);
  EXPECT_EQ(gathers.over()->after, Pulse(3));
}

TEST(Incomplete, before_the_first_whole_image_there_is_no_pulse_after_which_they_came) {
  Incomplete gathers;
  gathers.broken(kTorn, 1 * kMs);
  const auto none = gathers.over();
  ASSERT_TRUE(none);
  EXPECT_EQ(std::tuple(none->after, none->before, none->last), std::tuple(Pulse(), Pulse(), 0U));
  EXPECT_FALSE(none->start) << "of what count, nobody can say yet";
  gathers.broken(kTorn, 2 * kMs);
  gathers.whole(5, 3, 3 * kMs);
  const auto line = gathers.over();
  EXPECT_EQ(std::tuple(line->after, line->before, line->start), std::tuple(Pulse(), Pulse(5), std::optional<std::uint32_t>(3)));
  gathers.broken(kTorn, 4 * kMs);
  gathers.forget();
  EXPECT_FALSE(gathers.over());
}

/// This eye had not seen a count start over, and is put right: its pulses go on, under another number.
TEST(Incomplete, a_line_from_before_a_count_was_numbered_anew_does_not_say_which_it_is) {
  Incomplete gathers;
  gathers.whole(70, 4, 0);
  gathers.broken(kTorn, 1 * kMs);
  const auto line = gathers.whole(72, 5, 2 * kMs);
  ASSERT_TRUE(line);
  EXPECT_EQ(std::tuple(line->after, line->before, line->start), std::tuple(Pulse(70), Pulse(), std::optional<std::uint32_t>()));
  gathers.broken(kTorn, 3 * kMs);
  gathers.whole(74, 5, 4 * kMs);
  EXPECT_EQ(gathers.over()->start, 5U) << "and from there on it does";
}

std::vector<Json> lines_of(const Folder& folder, int recording = 1) {
  std::vector<Json> out;
  std::istringstream lines(text(folder.at / "session/xgaze" / std::to_string(recording) / "events.jsonl"));
  for (std::string line; std::getline(lines, line);) {
    Json one = Json::parse(line);
    if (one["event"] == "image_incomplete") out.push_back(one);
  }
  return out;
}

Setup two_eyes() {
  Setup out;
  for (auto& eye : out.eyes) eye.camera = at_rate();
  return out;
}

/// Two cameras in step, and what comes of them on one clock, a millisecond an image.
struct Played {
  SteppedClock clock;
  Rig rig;
  const Picture picture = eye();
  std::int64_t at = 0;
  explicit Played(Recorder* recorder) : rig({.in_step = true, .clock = clock, .recorder = recorder}) {}
  void whole(std::uint64_t pulse) { rig.both(pulse, at += kMs, picture); }
  void left_broken(std::uint64_t pulse) { rig.left->give_broken(at += kMs, 77), rig.right->give(pulse, at, picture); }
  std::uint64_t incomplete(std::size_t eye) const { return rig.tracker->counts().eyes[eye].incomplete; }
};

/// Less than a second before the end, so nothing else would have written it; the last image of all is one of them.
TEST(IncompleteInTheFiles, the_last_line_is_written_at_the_close) {
  const Folder folder;
  SteppedClock clock;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Played played(&recorder);
  played.whole(1), played.whole(2), played.left_broken(3), played.whole(4), played.left_broken(5);
  played.rig.end();
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  const std::vector<Json> lines = lines_of(folder);
  ASSERT_EQ(lines.size(), 1U);
  EXPECT_EQ(lines[0]["eye"], "left");
  EXPECT_EQ(lines[0]["count"], 2);
  EXPECT_EQ(lines[0]["restarts"], 0);
  EXPECT_EQ(lines[0]["after"], 2);
  EXPECT_TRUE(lines[0]["before"].is_null());
  EXPECT_EQ(lines[0]["pulse"], 4) << "the last whole one before the last of them";
  EXPECT_EQ(lines[0]["why"], "a test");
  EXPECT_EQ(recorder.counts().notes_lost, 0U);
}

/// Over a count that starts over, and past a second: with every line of the eye, and the counts add up.
TEST(IncompleteInTheFiles, counts_add_up_to_images_incomplete) {
  const Folder folder;
  SteppedClock clock;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Played played(&recorder);
  const auto some = [&](std::uint64_t from, std::uint64_t to, std::uint64_t every) {
    for (std::uint64_t pulse = from; pulse < to; ++pulse) pulse % every == 0 ? played.left_broken(pulse) : played.whole(pulse);
  };
  some(1, 1500, 3);
  played.left_broken(1500);
  some(1, 200, 5);
  played.rig.end();
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  std::uint64_t all = 0;
  std::vector<Json> of_count;
  for (const Json& line : lines_of(folder)) {
    EXPECT_EQ(line["eye"], "left");
    all += line["count"].get<std::uint64_t>();
    of_count.push_back(line["restarts"]);
  }
  EXPECT_EQ(all, played.incomplete(0));
  EXPECT_EQ(all, 499U + 1U + 39U);
  EXPECT_EQ(of_count, (std::vector<Json>{0, 0, 1}));
}

/// A camera that gives nothing else for 1.3 s: a line a second, as it goes on.
TEST(IncompleteInTheFiles, nothing_but_incomplete_images_has_a_line_a_second) {
  const Folder folder;
  SteppedClock clock;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Played played(&recorder);
  played.whole(1);
  for (std::uint64_t pulse = 2; pulse <= 1301; ++pulse) played.left_broken(pulse);
  played.whole(1302);
  played.rig.end();
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  std::vector<Json> counts, before;
  for (const Json& line : lines_of(folder)) {
    counts.push_back(line["count"]), before.push_back(line["before"]);
    EXPECT_EQ(line["after"], 1);
    EXPECT_EQ(line["pulse"], 1);
  }
  EXPECT_EQ(counts, (std::vector<Json>{1000, 300}));
  EXPECT_EQ(before, (std::vector<Json>{nullptr, 1302}));
}

/// And one alone, with nothing at all after it, has its line while the recording goes on.
TEST(IncompleteInTheFiles, a_line_does_not_wait_for_the_next_image) {
  const Folder folder;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy());
  Rig rig({.recorder = &recorder});
  rig.both(1, real_clock().now(), eye());
  ASSERT_TRUE(rig.message());
  rig.left->give_broken(real_clock().now());
  EXPECT_TRUE(comes([&] { return text(folder.session() / "events.jsonl").find("image_incomplete") != std::string::npos; }));
  rig.end();
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  EXPECT_EQ(lines_of(folder).size(), 1U);
}

/// Those from before a recording, with whole images after them, are not in it; those that lie at its two ends are.
TEST(IncompleteInTheFiles, a_line_goes_to_the_recording_that_its_images_belong_to) {
  const Folder folder;
  SteppedClock clock;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Played played(nullptr);
  const auto got_to = [&](std::uint64_t images) {
    ASSERT_TRUE(comes([&] { return played.rig.images(Eye::left) + played.incomplete(0) == images && played.rig.images(Eye::right) == images; }));
  };
  played.whole(1), played.left_broken(2), played.whole(3), played.left_broken(4);
  got_to(4);
  ASSERT_TRUE(played.rig.tracker->record(&recorder));
  played.left_broken(5), played.whole(6), played.left_broken(7);
  got_to(7);
  ASSERT_TRUE(comes([&] { return played.rig.tracker->settled(); }));
  ASSERT_TRUE(played.rig.tracker->record(nullptr));
  played.whole(8), played.left_broken(9), played.whole(10);
  got_to(10);
  ASSERT_TRUE(comes([&] { return played.rig.tracker->settled(); }));
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  played.rig.end();
  std::uint64_t all = 0;
  const std::vector<Json> lines = lines_of(folder);
  for (const Json& line : lines) all += line["count"].get<std::uint64_t>();
  ASSERT_FALSE(lines.empty());
  EXPECT_EQ(all, 3U) << "4, 5 and 7: neither 2 nor 9";
  EXPECT_EQ(lines.front()["after"], 3);
  // The first whole one after it, though that one is in no recording; or none, where the recording ended before it came.
  EXPECT_TRUE(lines.back()["before"] == 8 || lines.back()["before"].is_null()) << lines.back();
  EXPECT_EQ(lines.back()["pulse"], 6);
}

/// A camera that says nothing of why, and one that says too much: the line is there.
TEST(IncompleteInTheFiles, the_words_are_the_cameras_and_never_cost_the_line) {
  const Folder folder;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy());
  const std::string longest(Recorder::kMostWords + 1, 'x');
  EXPECT_TRUE(recorder.incomplete(Eye::right, {.count = 1}));
  EXPECT_TRUE(recorder.incomplete(Eye::right, {.count = 2, .why = longest}));
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  const std::vector<Json> lines = lines_of(folder);
  ASSERT_EQ(lines.size(), 2U);
  EXPECT_EQ(lines[0]["why"], "the camera did not say why");
  EXPECT_EQ(lines[1]["why"], longest.substr(1));
  EXPECT_EQ(lines[1]["eye"], "right");
  EXPECT_TRUE(lines[1]["after"].is_null() && lines[1]["before"].is_null());
}

/// Counted by the tracker otherwise than the rows ever were: a line that does not know its count says so.
TEST(IncompleteInTheFiles, a_count_that_the_rows_never_had_is_null) {
  const Folder folder;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy());
  EXPECT_TRUE(recorder.incomplete(Eye::left, {.count = 1, .start = 9, .why = "a test"}));
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  ASSERT_EQ(lines_of(folder).size(), 1U);
  EXPECT_TRUE(lines_of(folder)[0]["restarts"].is_null());
}

/// The left has no whole image at all while the right's count starts over: of how many counts its images were, nobody knows. While there was but
/// one, it is that one.
TEST(IncompleteInTheFiles, without_a_whole_image_before_a_count_starts_over_the_count_is_null) {
  const Folder folder;
  SteppedClock clock;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Played played(&recorder);
  for (std::uint64_t pulse = 1; pulse <= 1500; ++pulse) played.left_broken(pulse);
  for (std::uint64_t pulse = 1; pulse <= 5; ++pulse) played.left_broken(pulse);
  played.whole(6), played.whole(7);
  played.rig.end();
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  const std::vector<Json> lines = lines_of(folder);
  ASSERT_EQ(lines.size(), 2U);
  EXPECT_EQ(lines[0]["restarts"], 0);
  EXPECT_TRUE(lines[0]["after"].is_null());
  EXPECT_EQ(lines[1]["count"], 505);
  EXPECT_TRUE(lines[1]["restarts"].is_null());
  EXPECT_TRUE(lines[1]["after"].is_null());
}

/// The left has no whole image of the first count, so it does not see that one start over, until after 64 images its count is believed again. A
/// line of what came broken since is after an image that was numbered before that: its count is the second, and may not be said to be the first.
TEST(IncompleteInTheFiles, a_line_after_an_image_that_was_numbered_wrongly_does_not_say_its_count) {
  const Folder folder;
  SteppedClock clock;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Played played(&recorder);
  for (std::uint64_t pulse = 1; pulse <= 3; ++pulse) played.left_broken(pulse);
  played.left_broken(1);
  ASSERT_TRUE(comes([&] { return played.rig.tracker->counts().new_runs == 1; }));
  for (std::uint64_t pulse = 2; pulse <= 66; ++pulse) played.whole(pulse);
  for (std::uint64_t pulse = 67; pulse <= 1500; ++pulse) played.left_broken(pulse);
  played.rig.end();
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  const std::vector<Json> lines = lines_of(folder);
  ASSERT_EQ(lines.size(), 2U);
  EXPECT_TRUE(lines[0]["after"].is_null());
  EXPECT_EQ(lines[1]["after"], 66);
  EXPECT_TRUE(lines[1]["restarts"].is_null()) << lines[1];
}

/// A camera's thread tells of a count before the rows have come to it: the line waits, and has that count's `restarts`.
TEST(IncompleteInTheFiles, a_line_of_a_count_ahead_of_the_rows_waits_for_them) {
  const Folder folder;
  SteppedClock clock(2'000'000'000);
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Feed feed(recorder, clock, 1000, kWide, kHigh);
  for (std::uint64_t pulse = 0; pulse < 10; ++pulse) feed.pulse(pulse, 'g', 'g');
  EXPECT_TRUE(recorder.incomplete(Eye::left, {.count = 1, .after = 2, .before = 4, .last = 2, .start = 1, .why = "a test", .at_ns = clock.now()}));
  feed.settled(folder.session());
  EXPECT_TRUE(lines_of(folder).empty());
  feed.start_over(2);
  for (std::uint64_t pulse = 0; pulse < 10; ++pulse) feed.pulse(pulse, 'g', 'g');
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  ASSERT_EQ(lines_of(folder).size(), 1U);
  EXPECT_EQ(lines_of(folder)[0]["restarts"], 1);
}

/// The left gives nothing but incomplete images as one recording ends and the next begins: it goes over without a whole one, and what it had until
/// then is the first one's.
TEST(IncompleteInTheFiles, an_eye_that_goes_over_without_a_whole_image_tells_the_recording_it_leaves) {
  const Folder folder;
  Recorder first(folder.places(), two_eyes(), Keep::full, roomy()), second(folder.places(), two_eyes(), Keep::full, roomy());
  ASSERT_EQ(second.number(), 2);
  Rig rig({.recorder = &first});
  const std::int64_t began = real_clock().now();
  const auto now = [&] { return static_cast<std::uint64_t>((real_clock().now() - began) / kMs) + 1; };
  const Picture picture = eye();
  rig.both(now(), real_clock().now(), picture);
  ASSERT_TRUE(comes([&] { return rig.images(Eye::left) == 1 && rig.images(Eye::right) == 1; }));
  rig.left->only_broken(true);
  ASSERT_TRUE(comes([&] { return rig.tracker->counts().eyes[0].incomplete > 5; }));
  ASSERT_TRUE(rig.tracker->record(&second));
  ASSERT_TRUE(comes([&] {
    rig.right->give(now(), real_clock().now(), picture);
    std::this_thread::sleep_for(5ms);
    return rig.tracker->settled();
  }));
  first.close();
  ASSERT_TRUE(first.wait(30s));
  rig.left->only_broken(false);
  rig.end();
  second.close();
  ASSERT_TRUE(second.wait(30s));
  std::uint64_t all = 0;
  for (const Json& line : lines_of(folder, 1)) all += line["count"].get<std::uint64_t>();
  EXPECT_GT(all, 5U) << "those before it went over";
  for (const Json& line : lines_of(folder, 2)) all += line["count"].get<std::uint64_t>();
  EXPECT_EQ(all, rig.tracker->counts().eyes[0].incomplete) << "and each image is in one of the two";
}

}  // namespace
}  // namespace xgaze
