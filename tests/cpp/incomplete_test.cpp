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

/// A camera that gives nothing else for 2.5 s: a line a second, as it goes on.
TEST(IncompleteInTheFiles, nothing_but_incomplete_images_has_a_line_a_second) {
  const Folder folder;
  SteppedClock clock;
  Recorder recorder(folder.places(), two_eyes(), Keep::full, roomy(), clock);
  Played played(&recorder);
  played.whole(1);
  for (std::uint64_t pulse = 2; pulse <= 2501; ++pulse) played.left_broken(pulse);
  played.whole(2502);
  played.rig.end();
  recorder.close();
  ASSERT_TRUE(recorder.wait(30s));
  std::vector<Json> counts, before;
  for (const Json& line : lines_of(folder)) {
    counts.push_back(line["count"]), before.push_back(line["before"]);
    EXPECT_EQ(line["after"], 1);
    EXPECT_EQ(line["pulse"], 1);
  }
  EXPECT_EQ(counts, (std::vector<Json>{1000, 1000, 500}));
  EXPECT_EQ(before, (std::vector<Json>{nullptr, nullptr, 2502}));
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

}  // namespace
}  // namespace xgaze
