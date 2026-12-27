// The recorder's two promises: nothing here waits for a disk, and what could not be written is counted, told and
// shown. What the files say is tests/test_files.py's.
#include "xgaze/record.hpp"

#include <gtest/gtest.h>
#include <nlohmann/json.hpp>
#include <sys/resource.h>
#include <sys/stat.h>

#include <algorithm>
#include <cerrno>
#include <csignal>
#include <cstring>
#include <filesystem>
#include <functional>
#include <numeric>
#include <sstream>
#include <string>
#include <thread>
#include <tuple>
#include <vector>

#include "allocations.hpp"
#include "feed.hpp"
#include "folder.hpp"
#include "record_files.hpp"
#include "roomy.hpp"
#include "rows.hpp"

namespace xgaze {
namespace {

using namespace std::chrono_literals;
namespace fs = std::filesystem;

constexpr int kSmall = 32;

/// A recorder fed at 1000/s of simulated time, with small pictures.
struct Rig {
  SteppedClock clock{1'000'000'000};
  Recorder recorder;
  Feed feed;
  explicit Rig(const Folder& folder, RecordLimits limits = roomy(), Keep keep = Keep::full, const struct Setup& setup = plain_setup(1000, kSmall, kSmall),
               LabClock lab = nullptr)
      : recorder(folder.places(), setup, keep, std::move(limits), clock, std::move(lab)), feed(recorder, clock, 1000, kSmall, kSmall) {}
  void pulses(std::uint64_t from, std::uint64_t to) {
    for (std::uint64_t p = from; p < to; ++p) {
      while (recorder.behind()) std::this_thread::sleep_for(1ms);
      feed.pulse(p, 'g', 'g');
    }
  }
  bool end() {
    recorder.close();
    while (!recorder.wait(1s)) {
    }
    return recorder.closed();
  }
};

bool comes(const std::function<bool()>& there) {
  for (int ms = 0; ms < 20'000; ++ms) {
    if (there()) return true;
    std::this_thread::sleep_for(1ms);
  }
  return false;
}

/// Opens once, for good.
class Gate {
 public:
  void open() { open_.store(true), open_.notify_all(); }
  void pass() const { open_.wait(false); }

 private:
  std::atomic<bool> open_{false};
};

TEST(Recorder, a_whole_session_is_written_and_closed) {
  const Folder folder;
  Rig rig(folder);
  rig.pulses(0, 3000);
  EXPECT_TRUE(rig.end());
  const auto counts = rig.recorder.counts();
  EXPECT_EQ(counts.rows, 3000U);
  EXPECT_EQ(counts.rows_lost + counts.patches_lost + counts.notes_lost + counts.not_noted, 0U);
  for (const auto& eye : counts.eyes) {
    EXPECT_EQ(eye.images, 3000U);
    EXPECT_EQ(eye.lost, 0U);
  }
  EXPECT_EQ(rig.recorder.trouble(), "");
}

/// Version 2's bytes in the row that version 1 kept free: each is where the page says, and the row is as long as it was.
TEST(Recorder, the_row_is_440_bytes_and_each_new_byte_is_where_the_page_says) {
  ASSERT_EQ(bytes_of_row<Row>(), 440U);
  Row row;
  row.time_of = Eye::right, row.in_doubt = {17, 18};
  row.eyes[0].found.flags = 1, row.eyes[1].found.flags = 2;
  std::vector<std::byte> bytes(440);
  pack_row(row, bytes);
  const std::string page = text(fs::path(XGAZE_TESTS) / "../docs/contracts/xgaze-files.md");
  // The column, where the row has it, where its table begins, and the byte it has here.
  for (const auto& [name, on_page, at, base, is] : {std::tuple{"time_of", "time_of", 83U, 0U, 2U}, {"left_in_doubt", "left_in_doubt", 84U, 0U, 17U},
                                                    {"right_in_doubt", "right_in_doubt", 85U, 0U, 18U}, {"left_found_flags", "found_flags", 263U, 88U, 1U},
                                                    {"right_found_flags", "found_flags", 439U, 264U, 2U}}) {
    EXPECT_EQ(RowsOnDisk::offset(name), at) << name;
    EXPECT_EQ(std::to_integer<unsigned>(bytes[at]), is) << name;
    EXPECT_NE(page.find("\n| " + std::to_string(at - base) + " | u8 | `" + on_page + "` |"), std::string::npos) << name;
  }
  EXPECT_EQ(std::to_integer<unsigned>(bytes[86]) + std::to_integer<unsigned>(bytes[87]), 0U) << "kept free";
  EXPECT_NE(page.find("\n| 86 | u8 × 2 | `reserved` |"), std::string::npos);
  // As a row begins: no image, no time, nothing found.
  pack_row(Row{}, bytes);
  EXPECT_EQ(std::to_integer<unsigned>(bytes[83]), 0U);
  EXPECT_EQ(std::to_integer<unsigned>(bytes[84]), 254U);
  EXPECT_EQ(std::to_integer<unsigned>(bytes[85]), 254U);
  EXPECT_EQ(std::to_integer<unsigned>(bytes[263]) + std::to_integer<unsigned>(bytes[439]), 0U);
}

/// An image whose arrival is not known is named only where no other came: `time_of` is 0 where none came, and nowhere else.
TEST(Recorder, a_row_without_a_sample_names_an_image_that_came_though_its_arrival_is_not_known) {
  const Folder folder;
  Rig rig(folder);
  struct Case {
    std::optional<std::int64_t> left, right;
    unsigned is;
  };
  const std::vector<Case> cases{{5, 7, 1}, {7, 5, 2}, {5, 5, 1}, {0, 7, 2}, {7, 0, 1}, {0, 0, 1}, {0, std::nullopt, 1}, {std::nullopt, 0, 2}, {std::nullopt, std::nullopt, 0}, {5, 7, 1}};
  for (std::uint64_t k = 0; k < cases.size(); ++k) {
    for (const auto& [eye, arrived] : {std::pair{Eye::left, cases[k].left}, {Eye::right, cases[k].right}}) {
      if (!arrived) continue;
      ImageHeader header;
      header.pulse = header.frame = k, header.eye = eye, header.arrived_ns = *arrived == 0 ? 0 : 1'000'000'000 + *arrived;
      rig.recorder.came(eye, header, Recorder::kNoPlace, {0, 1});
    }
  }
  ASSERT_TRUE(rig.end());
  const RowsOnDisk rows(folder.session());
  ASSERT_EQ(rows.size(), cases.size());
  for (std::size_t k = 0; k < cases.size(); ++k) {
    EXPECT_EQ(rows.at<std::uint8_t>(k, "time_of"), cases[k].is) << k;
    EXPECT_EQ(rows.at<std::int64_t>(k, "lab_ns") != 0, cases[k].left.value_or(0) + cases[k].right.value_or(0) != 0) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "left_in_doubt"), cases[k].left ? 255 : 254) << k;
    EXPECT_EQ(rows.at<std::uint8_t>(k, "right_in_doubt"), cases[k].right ? 255 : 254) << k;
  }
}

/// **The program never waits for the disk**: here every thread of the recorder stands still, as at a drive that
/// does not answer, and the caller goes on through far more than there is memory for. If it waited, this would
/// never end.
TEST(Recorder, the_caller_goes_on_though_every_writer_stands_still) {
  const Folder folder;
  Gate gate;
  RecordLimits limits = roomy();
  limits.images_s = 0.1;
  limits.at_thread_start = [&] { gate.pass(); };
  Rig rig(folder, limits);
  constexpr std::uint64_t kPulses = 20'000;
  for (std::uint64_t p = 0; p < kPulses; ++p) rig.feed.pulse(p, 'g', 'g');
  bool room = true;
  for (int k = 0; k < 1000; ++k) room = rig.recorder.event({.event = "still"});
  for (int k = 0; k < 2000; ++k) rig.recorder.exchange({});
  EXPECT_FALSE(room);
  const auto held = rig.recorder.counts();
  EXPECT_GT(held.eyes[0].lost, kPulses / 2);
  EXPECT_GT(held.not_noted, 0U);
  EXPECT_GT(held.notes_lost, 0U);
  EXPECT_GT(held.exchanges_lost, 0U);
  EXPECT_TRUE(rig.recorder.behind());
  gate.open();
  EXPECT_TRUE(rig.end());
  const auto counts = rig.recorder.counts();
  EXPECT_EQ(nlohmann::json::parse(text(folder.session() / "live.json")).at("closed").at("notes_lost"), counts.notes_lost);
  for (const auto& eye : counts.eyes) EXPECT_EQ(eye.images + eye.lost, kPulses) << "every image is in the video or counted";
  const std::string events = text(folder.session() / "events.jsonl");
  for (const char* said : {"\"video_lost\"", "\"not_noted\"", "\"notes_lost\"", "\"exchanges_lost\""}) {
    EXPECT_NE(events.find(said), std::string::npos) << said;
  }
}

/// Review New-3: a camera's thread tells of a count the rows never come to. Its line waits no more than 2 s, and is written while the
/// recording goes on.
TEST(Recorder, a_note_of_a_count_the_rows_never_reach_waits_no_more_than_2_s) {
  const Folder folder;
  Rig rig(folder);
  rig.pulses(0, 10);
  ASSERT_TRUE(rig.recorder.event({.event = "held", .eye = Eye::left, .pulse = 3, .start = rig.feed.counting.start + 5}));
  rig.pulses(10, 1'500);
  const auto said = [&] { return text(folder.session() / "events.jsonl").find("\"event\":\"held\"") != std::string::npos; };
  EXPECT_FALSE(said()) << "1.5 s: it may still come";
  rig.pulses(1'500, 3'000);
  EXPECT_TRUE(comes(said));
  EXPECT_TRUE(rig.end());
}

TEST(Recorder, the_callers_side_allocates_nothing) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.at_thread_start = [] { leave_this_thread_out(); };
  Rig rig(folder, limits, Keep::condensed);
  rig.pulses(0, 10);
  const std::size_t before = allocations();
  for (std::uint64_t p = 10; p < 10'000; ++p) {
    rig.feed.pulse(p, p % 100 == 0 ? 'd' : 'g', p % 70 == 0 ? 'l' : p % 50 == 0 ? 'b' : 'g');
    if (p % 500 == 0) {
      rig.recorder.event({.event = "temperature", .why = "a reading", .value = 41.5});
      rig.recorder.setting("p4_min_snr", Eye::left, "8", "10", "a test", p);
      rig.recorder.condense("a test");
      rig.recorder.keep_all("a test");
      rig.recorder.stop_video("a test");
      rig.recorder.exchange({});
    }
    rig.recorder.counts();
  }
  EXPECT_EQ(allocations(), before);
  EXPECT_TRUE(rig.end());
}

/// A limit on the size of any file stands in for a full disk: writes stop in the middle of a row, and go on
/// once there is room.
class FullDisk {
 public:
  explicit FullDisk(rlim_t bytes) {
    std::signal(SIGXFSZ, SIG_IGN);
    getrlimit(RLIMIT_FSIZE, &was_);
    const rlimit now{bytes, was_.rlim_max};
    setrlimit(RLIMIT_FSIZE, &now);
  }
  ~FullDisk() { room(); }
  void room() const { setrlimit(RLIMIT_FSIZE, &was_); }

 private:
  rlimit was_{};
};

TEST(Recorder, a_disk_that_fills_costs_only_what_did_not_fit) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.retry_s = 0.01;
  const FullDisk disk(200'001);  // 490 rows and some; 186 images and some
  Rig rig(folder, limits);
  rig.pulses(0, 3000);
  ASSERT_TRUE(comes([&] { return rig.recorder.trouble().find("live.bin: ") != std::string::npos; }));
  const auto told = [&] { return text(folder.session() / "events.jsonl").find("\"cannot_write\",\"file\":\"live.bin\"") != std::string::npos; };
  EXPECT_TRUE(comes(told));
  EXPECT_NE(rig.recorder.trouble().find("video of the left eye"), std::string::npos);
  EXPECT_EQ(fs::file_size(folder.session() / "live.bin"), 200'001U);
  EXPECT_EQ(rig.recorder.counts().rows_lost, 0U) << "they wait in memory for room";
  EXPECT_GT(rig.recorder.counts().eyes[0].lost, 0U);
  disk.room();
  rig.pulses(3000, 6000);
  EXPECT_TRUE(rig.end());
  const auto counts = rig.recorder.counts();
  EXPECT_EQ(counts.rows, 6000U);
  EXPECT_EQ(fs::file_size(folder.session() / "live.bin"), 6000U * bytes_of_row<Row>());
  for (const auto& eye : counts.eyes) EXPECT_EQ(eye.images + eye.lost, 6000U);
  EXPECT_EQ(rig.recorder.trouble(), "");
  for (const auto& file : fs::directory_iterator(folder.storage() / "video")) {
    if (file.path().extension() == ".ximg") {
      EXPECT_EQ(file.file_size() % (kImageHeaderBytes + kSmall * kSmall), 0U) << file.path();
    }
  }
  const std::string events = text(folder.session() / "events.jsonl");
  EXPECT_NE(events.find("\"writing_again\",\"file\":\"live.bin\""), std::string::npos);
  EXPECT_NE(events.find("\"video_lost\""), std::string::npos);
}

TEST(Recorder, a_disk_that_stays_full_ends_the_writing_and_is_not_called_whole) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.retry_s = 0.01;
  const FullDisk disk(100'000);
  Rig rig(folder, limits);
  rig.pulses(0, 2000);
  EXPECT_FALSE(rig.end());
  const auto counts = rig.recorder.counts();
  EXPECT_EQ(counts.rows, 100'000 / bytes_of_row<Row>());
  EXPECT_EQ(counts.rows + counts.rows_lost, 2000U);
  EXPECT_EQ(text(folder.session() / "live.json").find("\"closed\": {"), std::string::npos);
}

TEST(Recorder, a_storage_that_vanishes_leaves_the_rows) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.retry_s = 0.01;
  limits.minute_s = 0.5;  // so that some files were finished before
  Rig rig(folder, limits);
  rig.pulses(0, 2000);
  rig.feed.settled(folder.session().string());
  // The writer may make a file in it meanwhile, and the throwing overload then throws (XY-058): taken away until it is gone.
  for (int tries = 0; tries < 100 && fs::exists(folder.at / "storage"); ++tries) {
    std::error_code error;
    fs::remove_all(folder.at / "storage", error);
  }
  ASSERT_FALSE(fs::exists(folder.at / "storage"));
  rig.pulses(2000, 6000);
  EXPECT_FALSE(rig.end()) << "not everything is there, and it may not say so";
  const auto counts = rig.recorder.counts();
  EXPECT_EQ(counts.rows, 6000U);
  EXPECT_EQ(counts.rows_lost, 0U);
  for (const auto& eye : counts.eyes) {
    EXPECT_EQ(eye.images, 0U) << "the finished files went with the folder";
    EXPECT_EQ(eye.lost, 6000U);
  }
  EXPECT_NE(rig.recorder.trouble(), "");
  const std::string events = text(folder.session() / "events.jsonl");
  EXPECT_NE(events.find("\"video_lost\""), std::string::npos);
  EXPECT_NE(text(folder.session() / "live.json").find("\"closed\": {"), std::string::npos) << "the rows are whole";
}

TEST(Recorder, a_session_folder_that_vanishes_leaves_the_video) {
  const Folder folder;
  Rig rig(folder);
  rig.pulses(0, 1000);
  fs::remove_all(folder.at / "session");
  ASSERT_TRUE(comes([&] { return rig.recorder.counts().rows_lost > 0; }));
  EXPECT_NE(rig.recorder.trouble().find("live.bin: the file was removed"), std::string::npos);
  rig.pulses(1000, 3000);
  EXPECT_FALSE(rig.end());
  const auto counts = rig.recorder.counts();
  EXPECT_EQ(counts.rows, 0U);
  EXPECT_EQ(counts.rows_lost, 3000U);
  for (const auto& eye : counts.eyes) EXPECT_EQ(eye.images, 3000U);
}

/// What the tracker says of an image, a measurement and a sample, one by one.
struct Words {
  Recorder& to;
  static ImageHeader header(Eye eye, std::uint64_t pulse) {
    ImageHeader out;
    out.eye = eye, out.frame = out.pulse = pulse, out.arrived_ns = static_cast<std::int64_t>(pulse + 1) * 1'000'000;
    return out;
  }
  void came(Eye eye, std::uint64_t pulse, Recorder::Counting counting) const {
    to.came(eye, header(eye, pulse), Recorder::kNoPlace, counting);
  }
  void measured(Eye eye, std::uint64_t pulse, Recorder::Counting counting) const {
    to.measured(eye, header(eye, pulse), counting, Feed::found(pulse), Feed::judged('g', pulse), Feed::patches(pulse));
  }
  void sample(std::uint64_t pulse, Recorder::Counting counting) const {
    live::Sample out;
    out.pulse = pulse;
    to.sample(out, counting, 14, {}, Sent::sent);
  }
};

/// The rig's clock was another: the run number changes while the pulses go on, and images of the pulses to come have
/// been told of already. Each row keeps its images and has the run its sample was sent with.
TEST(Recorder, a_run_that_changes_while_the_pulses_go_on_takes_their_images_along) {
  const Folder folder;
  Rig rig(folder);
  const Words tell{rig.recorder};
  const Recorder::Counting before{0, 11}, after{0, 12}, over{1, 13};
  for (std::uint64_t p = 0; p < 13; ++p) {
    for (const Eye eye : {Eye::left, Eye::right}) tell.came(eye, p, before);
  }
  for (std::uint64_t p = 0; p < 13; ++p) {
    tell.measured(Eye::left, p, p <= 10 ? before : after);
    if (p != 9) tell.measured(Eye::right, p, p <= 10 ? before : after);
    tell.sample(p, p < 10 ? before : after);
  }
  tell.measured(Eye::right, 9, after);  // too late, of a pulse from before
  tell.came(Eye::left, 5, over);
  tell.sample(5, over);
  EXPECT_TRUE(rig.end());

  const RowsOnDisk rows(folder.session());
  ASSERT_EQ(rows.size(), 14U) << "one row a pulse";
  for (std::size_t k = 0; k < 13; ++k) {
    EXPECT_EQ(rows.at(k, "pulse"), k);
    EXPECT_EQ(rows.at(k, "run"), k < 10 ? 11U : 12U) << k;
    EXPECT_EQ(rows.at(k, "restarts"), 0U) << k;
    EXPECT_EQ(rows.at(k, "sent"), 1U) << k;
    for (const char* name : {"left_came", "right_came"}) EXPECT_EQ(rows.at(k, name), 1U) << k;
    for (const char* name : {"left_judged_fine_mark", "right_judged_fine_mark"}) EXPECT_EQ(rows.at(k, name), 0U) << k;
  }
  EXPECT_EQ(rows.at(13, "pulse"), 5U);
  EXPECT_EQ(rows.at(13, "run"), 13U);
  EXPECT_EQ(rows.at(13, "restarts"), 1U);
  EXPECT_EQ(rig.recorder.counts().not_noted, 0U);
  const std::string events = text(folder.session() / "events.jsonl");
  EXPECT_NE(events.find(R"("run":12,"pulse":10,"event":"run","why":"the rig's clock turned out to be another")"), std::string::npos) << events;
  EXPECT_NE(events.find(R"("run":13,"pulse":5,"event":"run","why":"the pulse count started over")"), std::string::npos) << events;
}

/// One camera was silent and its next image is told of far ahead, so it waits; then the count starts over. It belongs
/// to the old count, which is not gone back to.
TEST(Recorder, what_waits_far_ahead_goes_before_a_count_that_starts_over) {
  const Folder folder;
  Rig rig(folder);
  const Words tell{rig.recorder};
  for (std::uint64_t p = 0; p < 10; ++p) tell.came(Eye::left, p, {0, 1}), tell.sample(p, {0, 1});
  tell.came(Eye::left, 5000, {0, 1});
  for (std::uint64_t p = 0; p < 10; ++p) tell.came(Eye::right, p, {1, 2}), tell.sample(p, {1, 2});
  EXPECT_TRUE(rig.end());
  const RowsOnDisk rows(folder.session());
  ASSERT_EQ(rows.size(), 5011U);
  EXPECT_EQ(rows.at(5000, "pulse"), 5000U);
  EXPECT_EQ(rows.at(5000, "left_came"), 1U);
  for (std::size_t k = 0; k < rows.size(); ++k) ASSERT_EQ(rows.at(k, "restarts"), k > 5000) << k;
}

/// The lines of events.jsonl that say how the two eyes stand to each other.
std::vector<nlohmann::json> compared(const Folder& folder) {
  std::vector<nlohmann::json> out;
  std::istringstream lines(text(folder.session() / "events.jsonl"));
  for (std::string line; std::getline(lines, line);) {
    nlohmann::json one = nlohmann::json::parse(line);
    if (one.at("event") == "eyes_compared") out.push_back(std::move(one));
  }
  return out;
}

/// Nothing here can prove that the two eyes stand on one trigger, so each count says from its first row on that it is not known: the first
/// one, one that starts over, and one of a single row. The first row is the one in the file, though an image before it was told of later.
TEST(Recorder, a_count_begins_not_known) {
  const Folder folder;
  Rig rig(folder);
  const Words tell{rig.recorder};
  tell.came(Eye::right, 105, {0, 11});
  tell.came(Eye::left, 103, {0, 11});
  for (std::uint64_t p = 106; p < 1000; ++p) tell.came(Eye::left, p, {0, 11}), tell.came(Eye::right, p, {0, 11});
  tell.came(Eye::left, 7, {1, 12});
  for (std::uint64_t p = 0; p < 1000; ++p) tell.came(Eye::right, p, {2, 13}), tell.sample(p, {2, p < 500 ? 13U : 14U});  // another run is no other count
  ASSERT_TRUE(rig.end());
  const RowsOnDisk rows(folder.session());
  const auto lines = compared(folder);
  ASSERT_EQ(lines.size(), 3U);
  const std::array<std::uint64_t, 3> first{103, 7, 0};
  for (std::size_t count = 0; count < 3; ++count) {
    const nlohmann::json& line = lines[count];
    EXPECT_EQ(line.at("restarts"), count);
    EXPECT_EQ(line.at("first"), first[count]);
    EXPECT_EQ(line.at("run"), 11 + count);
    EXPECT_EQ(line.at("state"), "not known");
    for (const char* none : {"behind", "triggers", "by", "suspected_behind", "suspected_triggers"}) EXPECT_TRUE(line.at(none).is_null()) << none;
    EXPECT_NE(line.at("why").get<std::string>().find("nothing here can prove"), std::string::npos);
    std::size_t row = 0;
    while (row < rows.size() && rows.at(row, "restarts") != count) ++row;
    ASSERT_LT(row, rows.size());
    EXPECT_EQ(rows.at(row, "pulse"), first[count]) << "the first row in the file";
  }
}

/// A line about a count that has no row would have a reader refuse the whole recording: a count whose rows a full disk took has none, and one
/// that lost only its first rows begins at the first row there is.
TEST(Recorder, a_count_whose_first_rows_were_lost_begins_at_the_first_there_is) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.retry_s = 0.01;
  const FullDisk disk(100'000);
  Rig rig(folder, limits);
  const Words tell{rig.recorder};
  const auto images = [&](std::uint64_t from, std::uint64_t to, Recorder::Counting counting) {
    for (std::uint64_t p = from; p < to; ++p) {
      if (p % 2000 == 0) std::this_thread::sleep_for(10ms);  // the words on the way have less room than the rows
      tell.came(Eye::left, p, counting);
    }
  };
  // 100,000 bytes are on the drive and 16 MiB wait in memory: 38,357 rows of 440 bytes. All after them are lost, until there is room.
  images(0, 45'000, {0, 1});
  images(0, 500, {1, 2});
  images(0, 500, {2, 3});
  ASSERT_TRUE(comes([&] { return rig.recorder.counts().rows_lost > 45'500 - 38'357; })) << rig.recorder.counts().rows_lost;
  disk.room();
  ASSERT_TRUE(comes([&] { return rig.recorder.trouble().empty(); }));
  images(500, 2000, {2, 3});
  rig.end();
  const RowsOnDisk rows(folder.session());
  std::vector<std::pair<std::uint64_t, std::uint64_t>> begins, said;
  for (std::size_t row = 0; row < rows.size(); ++row) {
    const std::uint64_t count = rows.at(row, "restarts");
    if (begins.empty() || begins.back().first != count) begins.emplace_back(count, rows.at(row, "pulse"));
  }
  for (const auto& line : compared(folder)) said.emplace_back(line.at("restarts"), line.at("first"));
  EXPECT_EQ(said, begins);
  ASSERT_EQ(begins.size(), 2U);
  EXPECT_EQ(begins[1].first, 2U) << "the count between lost every row";
  EXPECT_GT(begins[1].second, 0U);
}

TEST(Recorder, every_exchange_of_times_is_kept_from_a_thread_of_its_own) {
  const Folder folder;
  Rig rig(folder);
  std::thread asking([&] {
    for (std::uint32_t k = 0; k < 3000; ++k) {
      rig.recorder.exchange({.sequence = k, .sent = 1, .received = 2, .answered = 3, .came = 4});
      if (k % 500 == 499) std::this_thread::sleep_for(20ms);
    }
  });
  rig.pulses(0, 2000);
  asking.join();
  EXPECT_TRUE(rig.end());
  const auto counts = rig.recorder.counts();
  EXPECT_EQ(counts.exchanges + counts.exchanges_lost, 3000U);
  EXPECT_GE(counts.exchanges, 1000U);
  EXPECT_EQ(fs::file_size(folder.session() / "exchanges.bin"), counts.exchanges * bytes_of_row<ExchangeRow>());
}

/// Or a condensed session would fill the disk as a full one does, until its end.
TEST(Recorder, condensed_lets_go_while_the_session_runs) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.start_s = 1, limits.end_s = 2, limits.for_now_s = 0.5;
  struct Setup setup = plain_setup(1000, kSmall, kSmall);
  setup.condensed.audit_every_s = 0;  // the stretch each minute goes by the calendar: `condensed_keeps_the_same_images_whatever_the_eyes_do`
  Rig rig(folder, limits, Keep::condensed, setup);
  rig.pulses(0, 20'000);
  // Kept: the first second, the last two, and at most one file that is partly older and one half decided; and one image in 100.
  EXPECT_TRUE(comes([&] {
    const auto counts = rig.recorder.counts();
    return counts.rows > 19'000 && counts.eyes[0].images < 4700 && counts.eyes[1].images < 4700;
  })) << rig.recorder.counts().eyes[0].images;
  EXPECT_TRUE(rig.end());
  for (const auto& eye : rig.recorder.counts().eyes) {
    EXPECT_EQ(eye.images, 3000U + 190);  // one in 100 of all after the first second, in files of their own, the last two seconds' twice
    EXPECT_EQ(eye.lost, 0U);
  }
}

/// A camera of 10 bits (PI 2026-12-13, G2): its video as it sent it, its patches as 16 bits each, and the files say so.
TEST(Recorder, a_deeper_camera_keeps_every_bit) {
  const Folder folder;
  struct Setup setup = plain_setup(1000, kSmall, kSmall);
  for (auto& eye : setup.eyes) eye.camera.bits = 10, eye.camera.pixel_format = PixelFormat::mono10p;
  setup.eyes[1].camera.bits = 12, setup.eyes[1].camera.pixel_format = PixelFormat::mono16;
  SteppedClock clock{1'000'000'000};
  Recorder recorder(folder.places(), setup, Keep::full, roomy(), clock);
  Feed left(recorder, clock, 1000, kSmall, kSmall, PixelFormat::mono10p, 10);
  for (std::uint64_t p = 0; p < 300; ++p) left.pulse(p, 'g', 'd');
  Feed right(recorder, clock, 1000, kSmall, kSmall, PixelFormat::mono16, 12);
  for (std::uint64_t p = 300; p < 600; ++p) right.pulse(p, 'd', 'g');
  // A patch's pixel of more than 8 bits.
  ImageHeader header;
  header.eye = Eye::left, header.pulse = 600, header.width = header.height = kSmall, header.bits = 10, header.format = PixelFormat::mono10p;
  Patches patches = Feed::patches(600);
  patches.p4.pixels[1] = 0x3A5;
  recorder.measured(Eye::left, header, left.counting, Feed::found(600), Feed::judged('g', 600), patches);
  recorder.close();
  while (!recorder.wait(1s)) {
  }
  ASSERT_TRUE(recorder.closed());
  EXPECT_EQ(recorder.counts().eyes[0].images, 300U);
  EXPECT_EQ(recorder.counts().eyes[1].images, 300U);
  const auto stored = nlohmann::json::parse(text(folder.session() / "live.json"));
  const auto& about = stored["patches"];
  EXPECT_EQ(about["bits"], (nlohmann::json{{"left", 10}, {"right", 12}}));
  for (const auto& column : about["columns"]) {
    const std::string name = column["name"];
    if (name.ends_with("_p1") || name.ends_with("_p4")) {
      EXPECT_EQ(column["type"], "u16") << name;
    }
  }
  const std::size_t record = about["bytes"];
  const std::string bytes = text(folder.session() / "patches.bin");
  ASSERT_EQ(bytes.size() % record, 0U);
  bool seen = false;
  for (const auto& column : about["columns"]) {
    if (column["name"] != "left_p4") continue;
    const std::size_t offset = column["offset"];
    const std::size_t last = bytes.size() - record;  // the row of pulse 600
    std::uint16_t value = 0;
    std::memcpy(&value, bytes.data() + last + offset + 2, 2);
    EXPECT_EQ(value, 0x3A5);
    seen = true;
  }
  EXPECT_TRUE(seen);
  for (const auto& [eye, size] : {std::pair<std::string, std::size_t>{"left", 72 + 32 * 32 * 10 / 8}, {"right", 72 + 32 * 32 * 2}}) {
    const std::string video = text(folder.storage() / "video" / (eye + "-0001.ximg"));
    ASSERT_EQ(video.size(), 300 * size) << eye;
    const auto first = unpack_image_header(std::as_bytes(std::span(video)));
    ASSERT_TRUE(first);
    EXPECT_EQ(first->bits, eye == "left" ? 10 : 12);
  }
  const auto live = nlohmann::json::parse(text(folder.session() / "live.json"));
  EXPECT_EQ(live["eyes"]["left"]["camera"]["pixel_format"], "mono10p");
}

/// The pulses of the images in that eye's files, `every` or the rest, of what is kept for good.
std::vector<std::uint64_t> kept_pulses(const fs::path& storage, const std::string& eye, bool every) {
  std::vector<std::uint64_t> out;
  for (const auto& one : fs::directory_iterator(storage / "video")) {
    const std::string name = one.path().filename().string();
    if (one.path().extension() != ".ximg" || !name.starts_with(eye + "-") || name.starts_with(eye + "-every-") != every) continue;
    if (text(fs::path(one.path()).replace_extension(".json")).find("\"kept\": \"yes\"") == std::string::npos) continue;
    const std::string bytes = text(one.path());
    for (std::size_t at = 0; at < bytes.size(); at += kImageHeaderBytes + kSmall * kSmall) {
      const auto header = unpack_image_header(std::as_bytes(std::span(bytes)).subspan(at));
      EXPECT_TRUE(header);
      if (header) out.push_back(header->pulse);
    }
  }
  std::sort(out.begin(), out.end());
  return out;
}

/// The audits' first pulses, as the events tell of them.
std::vector<std::uint64_t> audits(const fs::path& session, std::uint64_t pulses) {
  std::vector<std::uint64_t> out;
  std::istringstream lines(text(session / "events.jsonl"));
  for (std::string line; std::getline(lines, line);) {
    const auto event = nlohmann::json::parse(line);
    if (event["event"] != "audit") continue;
    EXPECT_EQ(event["pulses"], pulses);
    out.push_back(event["pulse"]);
  }
  return out;
}

/// **The same pulses for both eyes, and none chosen by what the tracker sees** (PI 2026-12-13): one image in 100, and a stretch
/// at the start of each so long of the lab's clock. Two sessions on the same clock, one with the eyes well and one with blinks
/// and lost P4s that differ between the eyes, keep the same stretches; and each eye's image of every 100th pulse, where nothing
/// else kept it.
TEST(Recorder, condensed_keeps_the_same_images_whatever_the_eyes_do) {
  RecordLimits limits = roomy();
  limits.start_s = 0.5, limits.end_s = 0.5, limits.for_now_s = 0.5, limits.around_s = 0.05;
  struct Setup setup = plain_setup(1000, kSmall, kSmall);
  setup.condensed = {.every_ms = 100, .audit_s = 0.3, .audit_every_s = 2};
  // The lab's clock 1.7 s into a stretch of 2 s at the first pulse: the first audit is 0.3 s in.
  const LabClock lab = [](std::int64_t ns) { return LabTime{ns - 2'000'000'000 + 1'000 * 2'000'000'000LL + 1'700'000'000, 1000}; };
  struct Kept {
    std::vector<std::uint64_t> audits;
    std::array<std::vector<std::uint64_t>, 2> kept, every;
  };
  const auto session = [&](const std::function<std::array<char, 2>(std::uint64_t)>& eyes) {
    const Folder folder;
    Rig rig(folder, limits, Keep::condensed, setup, lab);
    for (std::uint64_t p = 0; p < 7000; ++p) {
      while (rig.recorder.behind()) std::this_thread::sleep_for(1ms);
      const auto [left, right] = eyes(p);
      rig.feed.pulse(p, left, right);
    }
    EXPECT_TRUE(rig.end());
    Kept out{audits(folder.session(), 300), {}, {}};
    for (std::size_t k = 0; k < 2; ++k) {
      out.kept[k] = kept_pulses(folder.storage(), k == 0 ? "left" : "right", false);
      out.every[k] = kept_pulses(folder.storage(), k == 0 ? "left" : "right", true);
    }
    return out;
  };
  const Kept well = session([](std::uint64_t) { return std::array{'g', 'g'}; });
  const Kept not_well = session([](std::uint64_t p) {
    return std::array{p % 700 < 40 ? 'b' : 'g', p % 900 > 850 ? '4' : p % 1300 < 30 ? 'b' : 'g'};
  });
  EXPECT_EQ(well.audits, (std::vector<std::uint64_t>{300, 2300, 4300, 6300}));
  EXPECT_EQ(not_well.audits, well.audits);
  const auto has = [](const std::vector<std::uint64_t>& all, std::uint64_t pulse) { return std::binary_search(all.begin(), all.end(), pulse); };
  for (const Kept* one : {&well, &not_well}) {
    for (std::size_t k = 0; k < 2; ++k) {
      for (const std::uint64_t first : one->audits) {
        for (std::uint64_t p = first; p < first + 300; ++p) ASSERT_TRUE(has(one->kept[k], p)) << "eye " << k << ", pulse " << p;
      }
      for (std::uint64_t p = 0; p < 7000; p += 100) ASSERT_TRUE(has(one->kept[k], p) || has(one->every[k], p)) << "eye " << k << ", pulse " << p;
      for (const std::uint64_t p : one->every[k]) EXPECT_EQ(p % 100, 0U) << p;
    }
  }
  // Well, only those that nothing else kept: after the first part and outside the stretches.
  EXPECT_EQ(well.every[0], well.every[1]);
  EXPECT_FALSE(has(well.every[0], 300));
  EXPECT_TRUE(has(well.every[0], 1000));
  EXPECT_FALSE(has(well.kept[0], 1000));
  EXPECT_EQ(well.kept[0], well.kept[1]);
}

/// Of these files, how many this program has open: each descriptor looked at once. On Linux by its name in /proc, not by the
/// descriptor itself: the recorder's threads open and close theirs meanwhile, and ThreadSanitizer takes a look at a descriptor
/// that another thread opens or closes for a race (the CI's long job runs this test under it; the Mac's runs do not).
int open_here(const std::vector<fs::path>& paths) {
  std::vector<std::pair<dev_t, ino_t>> open;
#ifdef __linux__
  for (const fs::directory_entry& fd : fs::directory_iterator("/proc/self/fd")) {
    struct stat one{};
    if (::stat(fd.path().c_str(), &one) == 0) open.emplace_back(one.st_dev, one.st_ino);
  }
#else
  for (int fd = 0; fd < 4096; ++fd) {
    struct stat one{};
    if (::fstat(fd, &one) == 0) open.emplace_back(one.st_dev, one.st_ino);
  }
#endif
  int out = 0;
  for (const fs::path& path : paths) {
    struct stat file{};
    out += ::stat(path.c_str(), &file) == 0 && std::find(open.begin(), open.end(), std::pair{file.st_dev, file.st_ino}) != open.end();
  }
  return out;
}
bool open_here(const fs::path& path) { return open_here(std::vector{path}) == 1; }

/// A file that takes nothing more is closed as soon as that is known, not at the session's end: a drive may hold room for a file
/// that is open, and on a full one the rows were refused with room that only the end gave back (P57). Patches once the rows
/// measured before they stopped are written, and video, every file of it, once it has stopped.
TEST(Recorder, what_takes_nothing_more_is_closed_at_once) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.start_s = 0.2, limits.end_s = 0.2, limits.for_now_s = 0.1, limits.around_s = 0.05;
  struct Setup setup = plain_setup(1000, kSmall, kSmall);
  setup.condensed = {.every_ms = 100, .audit_s = 0, .audit_every_s = 0};
  Rig rig(folder, limits, Keep::condensed, setup);
  rig.pulses(0, 1000);
  const fs::path patches = folder.session() / "patches.bin", live = folder.session() / "live.bin";
  const auto video_open = [&](bool every) {
    std::vector<fs::path> files;
    for (const auto& one : fs::directory_iterator(folder.storage() / "video")) {
      const bool is_every = one.path().filename().string().find("-every-") != std::string::npos;
      if (one.path().extension() == ".ximg" && (!every || is_every)) files.push_back(one.path());
    }
    return open_here(files);
  };
  ASSERT_TRUE(open_here(patches));
  ASSERT_TRUE(comes([&] { return video_open(true) == 2; })) << video_open(true) << " files kept so often open: one for each eye";
  // The stop is taken once what was given before it is, and the rows are written some hundreds of pulses behind the newest: with
  // them the patches, and the images' fates.
  rig.recorder.stop_patches("a test");
  rig.feed.settled(folder.session().string());
  rig.pulses(1000, 2000);
  rig.feed.settled(folder.session().string());
  EXPECT_TRUE(comes([&] { return !open_here(patches); })) << "the patches have stopped";
  EXPECT_TRUE(open_here(live));
  EXPECT_EQ(video_open(true), 2) << "the video goes on";
  rig.recorder.stop_video("a test");
  rig.feed.settled(folder.session().string());
  rig.pulses(2000, 3000);
  rig.feed.settled(folder.session().string());
  EXPECT_TRUE(comes([&] { return video_open(false) == 0; })) << video_open(false) << " video files still open after the video stopped";
  EXPECT_TRUE(open_here(live));
  EXPECT_TRUE(rig.end());
  EXPECT_EQ(rig.recorder.trouble(), "");
  const std::string events = text(folder.session() / "events.jsonl");
  const std::size_t from = events.find("\"from_row\":");
  ASSERT_NE(from, std::string::npos);
  EXPECT_EQ(rig.recorder.counts().patches, std::stoull(events.substr(from + 11))) << "each row measured before the stop has its patches";
  EXPECT_EQ(rig.recorder.counts().rows, 3000U);
}

/// A drive as the test's ext4 was found to be near full (P57): a write with more than its room is refused whole, and smaller
/// ones go in until the room is gone.
std::size_t drive_room = 0;
int drive_writes = 0;
std::pair<std::size_t, int> refuses_whole(int fd, std::span<const std::byte> bytes) noexcept {
  ++drive_writes;
  if (bytes.size() > drive_room) return {0, ENOSPC};
  drive_room -= bytes.size();
  return write_to(fd, bytes);
}

/// What a write of whole rows had refused goes again row by row, to within one row of the drive's room, and the row the drive
/// refuses is not tried again until the log's next turn: the rows end where the room does, and each is whole.
TEST(Log, a_refused_write_goes_again_row_by_row_to_the_last_of_the_room) {
  const Folder folder;
  constexpr std::size_t kRow = 440;
  const std::string row(kRow, 'r');
  {
    Log log(folder.at, "live.bin", kRow, 1 << 20, 0.001);
    log.keep();
    log.writes_with(refuses_whole);
    drive_room = 100'000, drive_writes = 0;
    for (int k = 0; k < 1000; ++k) ASSERT_TRUE(log.put(row));
    EXPECT_TRUE(log.pump());
    EXPECT_EQ(log.items(), 100'000 / kRow) << "every row the room has";
    EXPECT_LT(drive_room, kRow);
    EXPECT_EQ(drive_writes, 1 + 100'000 / kRow + 1) << "the write refused whole, each row that went in, and the one refused";
    EXPECT_EQ(log.error(), ENOSPC);
    std::this_thread::sleep_for(10ms);
    EXPECT_FALSE(log.pump()) << "no room is no room";
    EXPECT_EQ(drive_writes, 1 + 100'000 / kRow + 1 + 2) << "on its next turn: the write, and its first row";
    log.finish();
    EXPECT_EQ(log.lost(), 1000 - 100'000 / kRow);
  }
  EXPECT_EQ(fs::file_size(folder.at / "live.bin"), 100'000 / kRow * kRow);
}

/// Rows and patches go to one drive, and rows wait for no patch: each has its own queue and its own writing thread, so a drive that stands still
/// for patches alone keeps no row.
TEST(Recorder, rows_go_on_while_patches_cannot_be_written) {
  const Folder folder;
  std::atomic<bool> stands{true};
  std::atomic<int> tried{0};
  RecordLimits limits = roomy();
  limits.before_write = [&](const std::string& file) {
    if (file != "patches.bin") return;
    ++tried;
    while (stands) std::this_thread::sleep_for(1ms);
  };
  Rig rig(folder, limits);
  rig.pulses(0, 3000);
  EXPECT_TRUE(comes([&] { return tried > 0 && fs::file_size(folder.session() / "live.bin") > 2000 * sizeof(Row); }));
  EXPECT_EQ(fs::file_size(folder.session() / "patches.bin"), 0U);
  stands = false;
  EXPECT_TRUE(rig.end());
  EXPECT_EQ(rig.recorder.counts().rows, 3000U);
  EXPECT_EQ(rig.recorder.counts().patches, 3000U) << "what waited is written once the drive answers";
  EXPECT_EQ(rig.recorder.counts().rows_lost + rig.recorder.counts().patches_lost, 0U);
}

/// And patches make way while rows wait in number: a slow drive is then the rows' own.
TEST(Log, one_that_gives_way_writes_nothing_while_the_other_has_much_waiting) {
  const Folder folder;
  constexpr std::size_t kRow = 1024, kRoom = 64 * kRow;
  const std::string row(kRow, 'r');
  std::vector<std::string> written;
  Log rows(folder.at, "live.bin", kRow, kRoom, 0.001), patches(folder.at, "patches.bin", kRow, kRoom, 0.001);
  for (Log* const log : {&rows, &patches}) log->keep(), log->told_before_writing([&](const std::string& file) { written.push_back(file); });
  patches.gives_way_to(rows);
  for (int k = 0; k < 9; ++k) ASSERT_TRUE(rows.put(row));  // more than an eighth of its room
  ASSERT_TRUE(patches.put(row));
  std::this_thread::sleep_for(10ms);
  patches.pump();
  EXPECT_TRUE(written.empty()) << "patches went before rows that wait";
  EXPECT_EQ(patches.owed(), kRow) << "and nothing is lost by it";
  rows.pump();
  patches.pump();
  EXPECT_EQ(written, (std::vector<std::string>{"live.bin", "patches.bin"}));
  rows.finish(), patches.finish();
  EXPECT_EQ(rows.lost() + patches.lost(), 0U);
  EXPECT_EQ(patches.items(), 1U);
}

/// At the end too, and never for good: where the drive refuses the rows, patches have their turn after a while.
TEST(Log, one_that_gives_way_is_whole_at_the_end) {
  const Folder folder;
  constexpr std::size_t kRow = 1024, kRoom = 64 * kRow;
  const std::string row(kRow, 'r');
  Log rows(folder.at, "live.bin", kRow, kRoom, 0.001), patches(folder.at, "patches.bin", kRow, kRoom, 0.001);
  rows.keep(), patches.keep();
  patches.gives_way_to(rows);
  for (int k = 0; k < 60; ++k) ASSERT_TRUE(rows.put(row) && patches.put(row));
  patches.finish();  // and nobody writes the rows
  EXPECT_EQ(patches.items(), 60U);
  EXPECT_EQ(patches.lost(), 0U);
  EXPECT_EQ(rows.owed(), 60 * kRow);
}

/// A drive that takes one row in each write, and a while for it.
std::pair<std::size_t, int> one_row_slowly(int fd, std::span<const std::byte> bytes) noexcept {
  std::this_thread::sleep_for(2ms);
  return write_to(fd, bytes.first(std::min<std::size_t>(bytes.size(), 1024)));
}
std::pair<std::size_t, int> refuses_all(int, std::span<const std::byte>) noexcept { return {0, EIO}; }

/// At the end the rows have as long as the drive goes on taking them, however slowly: only a drive that takes nothing ends it.
TEST(Log, a_close_waits_for_a_slow_drive_that_goes_on) {
  const Folder folder;
  constexpr std::size_t kRow = 1024;
  const std::string row(kRow, 'r');
  Log rows(folder.at, "live.bin", kRow, 256 * kRow, 0.02), refused(folder.at, "events.jsonl", kRow, 256 * kRow, 0.02);
  rows.keep(), refused.keep();
  rows.writes_with(one_row_slowly), refused.writes_with(refuses_all);
  for (int k = 0; k < 200; ++k) ASSERT_TRUE(rows.put(row) && refused.put(row));
  rows.finish();  // 400 ms at the least, and the limit without a write is 60
  EXPECT_EQ(rows.lost(), 0U);
  EXPECT_TRUE(rows.whole());
  refused.finish();
  EXPECT_EQ(refused.lost(), 200U) << "and it does end";
}

/// Video that hangs at the close costs no sum of the rows' and patches': those are closed first, and the rest when the drive answers.
TEST(Recorder, video_that_hangs_at_the_close_keeps_no_rows_open) {
  const Folder folder;
  std::atomic<bool> stands{false};
  RecordLimits limits = roomy();
  limits.retry_s = 0.05;
  limits.refuse_video = [&](Eye, std::uint64_t) {
    while (stands) std::this_thread::sleep_for(1ms);
    return false;
  };
  Rig rig(folder, limits);
  rig.pulses(0, 500);
  stands = true;
  rig.pulses(500, 600);
  rig.recorder.close();
  const auto closed = [&] {
    const Json about = Json::parse(text(folder.session() / "live.json"), nullptr, false);
    return about.is_object() && about["closed"].is_object() ? about["closed"] : Json();
  };
  EXPECT_TRUE(comes([&] { return !closed().is_null(); }));
  const Json said = closed();
  if (!said.is_null()) {
    for (const char* const file : {"live.bin", "events.jsonl", "settings.jsonl", "exchanges.bin", "patches.bin"}) EXPECT_TRUE(said[file].is_object()) << file;
    EXPECT_EQ(said["rows"], 600);
    EXPECT_EQ(said["patches"], 600);
  }
  EXPECT_FALSE(rig.recorder.wait(0s)) << "the video is not there yet";
  EXPECT_NE(text(folder.session() / "events.jsonl").find("\"event\":\"video_unfinished\""), std::string::npos);
  stands = false;
  EXPECT_TRUE(rig.end()) << "it came after all, and all of it";
  EXPECT_EQ(rig.recorder.counts().eyes[0].images + rig.recorder.counts().eyes[0].lost, 600U);
  EXPECT_TRUE(Json::parse(text(folder.storage() / "storage.json"))["closed"].is_object());
}

/// The video drive goes in the middle of a recording. Rows and patches go on to its end, and are closed with their sums.
/// Nor does one that goes on, but slowly: the rows wait ten retries for it in all, and all of the video comes after them.
TEST(Recorder, video_that_is_slow_at_the_close_keeps_no_rows_open_and_is_all_there) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.retry_s = 0.02;
  std::atomic<bool> slow{false};
  limits.refuse_video = [&](Eye, std::uint64_t) {
    if (slow) std::this_thread::sleep_for(20ms);
    return false;
  };
  Rig rig(folder, limits);
  rig.pulses(0, 500);
  slow = true;
  rig.pulses(500, 600);
  rig.recorder.close();
  EXPECT_TRUE(comes([&] { return text(folder.session() / "live.json").find("\"patches_lost\"") != std::string::npos; }));
  EXPECT_FALSE(rig.recorder.wait(0s)) << "the rows waited for all of the video";
  EXPECT_TRUE(rig.end());
  for (const auto& eye : rig.recorder.counts().eyes) {
    EXPECT_EQ(eye.images, 600U);
    EXPECT_EQ(eye.lost, 0U);
  }
}

TEST(Recorder, a_video_drive_lost_during_a_recording_costs_no_row_and_no_patch) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.one_drive = false, limits.retry_s = 0.05;
  Rig rig(folder, limits);
  rig.pulses(0, 1000);
  rig.feed.settled(folder.session().string());
  // The writer may make a file in it meanwhile, and the throwing overload then throws (XY-058): taken away until it is gone.
  for (int tries = 0; tries < 100 && fs::exists(folder.at / "storage"); ++tries) {
    std::error_code error;
    fs::remove_all(folder.at / "storage", error);
  }
  ASSERT_FALSE(fs::exists(folder.at / "storage"));
  rig.pulses(1000, 3000);
  EXPECT_FALSE(rig.end()) << "the video is not whole";
  const Json said = Json::parse(text(folder.session() / "live.json"))["closed"];
  ASSERT_TRUE(said.is_object());
  EXPECT_EQ(said["rows"], 3000);
  EXPECT_EQ(said["patches"], 3000);
  EXPECT_EQ(said["patches_lost"], 0);
  EXPECT_EQ(said["patches.bin"]["bytes"], fs::file_size(folder.session() / "patches.bin"));
}

/// Not only when the next image kept for now is written: after the last of those may come images kept for good, near a loss,
/// and then no video at all. What was kept for now and was older than the session's last part by then held the drive until
/// the session ended, and measurements that had found no room found it only then (XY-070).
TEST(Recorder, condensed_lets_go_whatever_comes_after) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.start_s = 0.2, limits.end_s = 0.5, limits.for_now_s = 0.1, limits.around_s = 0.05;
  struct Setup setup = plain_setup(1000, kSmall, kSmall);
  setup.condensed = {.every_ms = 0, .audit_s = 0, .audit_every_s = 0};  // nothing kept for good but the first part and near a loss
  Rig rig(folder, limits, Keep::condensed, setup);
  rig.pulses(0, 2000);  // kept for now from 0.2 s on, the last of it to 1949
  for (std::uint64_t p = 2000; p < 3000; ++p) {  // a second of blinks, kept for good: twice the last part
    while (rig.recorder.behind()) std::this_thread::sleep_for(1ms);
    rig.feed.pulse(p, 'b', 'b');
  }
  const auto for_now = [&] {
    int files = 0;
    for (const auto& one : fs::directory_iterator(folder.storage() / "video")) {
      files += one.path().extension() == ".json" && text(one.path()).find("\"kept\": \"for now\"") != std::string::npos;
    }
    return files;
  };
  // Once images half a second past the last kept for now are written, none of that is in the session's last part.
  EXPECT_TRUE(comes([&] {
    const auto counts = rig.recorder.counts();
    return counts.eyes[0].images >= 200 + 500 && counts.eyes[1].images >= 200 + 500 && for_now() == 0;
  })) << for_now() << " files kept for now, with " << rig.recorder.counts().eyes[0].images << " images in the left eye's video";
  EXPECT_TRUE(rig.end());
  std::vector<std::uint64_t> kept(200);
  std::iota(kept.begin(), kept.end(), 0);
  for (std::uint64_t p = 1950; p < 3000; ++p) kept.push_back(p);  // and those just before the first blink
  EXPECT_EQ(kept_pulses(folder.storage(), "left", false), kept);
  EXPECT_EQ(kept_pulses(folder.storage(), "right", false), kept);
  for (const auto& eye : rig.recorder.counts().eyes) {
    EXPECT_EQ(eye.images, kept.size());
    EXPECT_EQ(eye.lost, 0U);
  }
}

/// As above, on a drive with no room for video: the images kept for good near the loss are all refused. Each still shows how far
/// the session has come, and what lets go of the files kept for now is what gives the next write its room (XY-070).
TEST(Recorder, condensed_lets_go_though_the_drive_refuses) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.start_s = 0.2, limits.end_s = 0.5, limits.for_now_s = 0.1, limits.around_s = 0.05, limits.retry_s = 0.001;
  limits.refuse_video = [](Eye, std::uint64_t pulse) { return pulse >= 1950; };  // all that is kept for good near the blinks
  struct Setup setup = plain_setup(1000, kSmall, kSmall);
  setup.condensed = {.every_ms = 0, .audit_s = 0, .audit_every_s = 0};
  Rig rig(folder, limits, Keep::condensed, setup);
  rig.pulses(0, 2000);
  for (std::uint64_t p = 2000; p < 3000; ++p) {
    while (rig.recorder.behind()) std::this_thread::sleep_for(1ms);
    rig.feed.pulse(p, 'b', 'b');
  }
  const auto for_now = [&] {
    int files = 0;
    for (const auto& one : fs::directory_iterator(folder.storage() / "video")) {
      files += one.path().extension() == ".json" && text(one.path()).find("\"kept\": \"for now\"") != std::string::npos;
    }
    return files;
  };
  EXPECT_TRUE(comes([&] {
    const auto counts = rig.recorder.counts();
    return counts.eyes[0].lost >= 500 && counts.eyes[1].lost >= 500 && for_now() == 0;
  })) << for_now() << " files kept for now, with " << rig.recorder.counts().eyes[0].lost << " of the left eye's images refused";
  rig.end();
  std::vector<std::uint64_t> kept(200);
  std::iota(kept.begin(), kept.end(), 0);
  for (const char* eye : {"left", "right"}) EXPECT_EQ(kept_pulses(folder.storage(), eye, false), kept) << eye;
  for (const auto& eye : rig.recorder.counts().eyes) {
    EXPECT_EQ(eye.images, 200U);
    EXPECT_EQ(eye.lost, 1050U);
  }
}

/// At the edge: a session that ends exactly the last part after the last image of a file kept for now. That image is the first of
/// the last part, so the file stays, cut to it, though every image after it lets go of what lies wholly before the last part.
TEST(Recorder, condensed_keeps_the_first_image_of_the_last_part) {
  const Folder folder;
  RecordLimits limits = roomy();
  limits.start_s = 0.2, limits.end_s = 0.5, limits.for_now_s = 0.1, limits.around_s = 0.05;
  struct Setup setup = plain_setup(1000, kSmall, kSmall);
  setup.condensed = {.every_ms = 0, .audit_s = 0, .audit_every_s = 0};
  Rig rig(folder, limits, Keep::condensed, setup);
  rig.pulses(0, 2599);  // the session ends at 2599; its last part begins at 2099, the last image of the file of 2000 to 2099
  EXPECT_TRUE(rig.end());
  std::vector<std::uint64_t> kept(200);
  std::iota(kept.begin(), kept.end(), 0);
  for (std::uint64_t p = 2099; p < 2599; ++p) kept.push_back(p);
  for (const char* eye : {"left", "right"}) EXPECT_EQ(kept_pulses(folder.storage(), eye, false), kept) << eye;
  for (const auto& eye : rig.recorder.counts().eyes) {
    EXPECT_EQ(eye.images, kept.size());
    EXPECT_EQ(eye.lost, 0U);
  }
}

TEST(Recorder, left_without_a_word_it_still_closes) {
  const Folder folder;
  {
    Rig rig(folder);
    rig.pulses(0, 500);
  }
  EXPECT_EQ(fs::file_size(folder.session() / "live.bin"), 500U * bytes_of_row<Row>());
  EXPECT_NE(text(folder.session() / "live.json").find("\"closed\": {"), std::string::npos);
}

TEST(Recorder, notes_come_from_any_thread) {
  const Folder folder;
  Rig rig(folder);
  std::atomic<std::uint64_t> taken{0};
  std::vector<std::thread> threads;
  for (int k = 0; k < 4; ++k) {
    threads.emplace_back([&] {
      for (int n = 0; n < 2000; ++n) taken += rig.recorder.event({.event = "note", .value = static_cast<double>(n)});
    });
  }
  rig.pulses(0, 1000);
  for (std::thread& thread : threads) thread.join();
  EXPECT_TRUE(rig.end());
  EXPECT_EQ(taken + rig.recorder.counts().notes_lost, 8000U);
  const std::string events = text(folder.session() / "events.jsonl");
  std::uint64_t there = 0;
  for (std::size_t at = 0; (at = events.find("\"event\":\"note\"", at)) != std::string::npos; ++at) ++there;
  EXPECT_EQ(there, taken);
}

TEST(Recorder, a_word_too_long_for_its_place_is_refused_and_counted) {
  const Folder folder;
  Rig rig(folder);
  EXPECT_TRUE(rig.recorder.event({.event = std::string(64, 'x')}));
  EXPECT_FALSE(rig.recorder.event({.event = std::string(65, 'x')}));
  EXPECT_TRUE(rig.recorder.event({.event = "x", .why = std::string(Recorder::kMostWords, 'x')}));
  EXPECT_FALSE(rig.recorder.event({.event = "x", .why = std::string(Recorder::kMostWords + 1, 'x')}));
  EXPECT_FALSE(rig.recorder.setting("x", Eye::left, "1", std::string(201, '1'), "a test"));
  EXPECT_EQ(rig.recorder.counts().notes_lost, 3U);
  EXPECT_TRUE(rig.end());
  // A reader goes by this number: a line that is lost may have said that what was proven of the two eyes holds no longer.
  EXPECT_EQ(nlohmann::json::parse(text(folder.session() / "live.json")).at("closed").at("notes_lost"), 3);
  EXPECT_FALSE(rig.recorder.event({.event = "after the end"}));
}

TEST(Patches, are_cut_around_what_was_found_and_stay_inside_the_image) {
  constexpr int kWide = 100, kHigh = 60;
  std::vector<std::uint8_t> pixels(kWide * kHigh);
  for (std::size_t k = 0; k < pixels.size(); ++k) pixels[k] = static_cast<std::uint8_t>(k % 251);
  Found found;
  found.p1 = {50.4, 29.6};
  Patches out;
  cut(out, pixels, kWide, kHigh, found);
  EXPECT_EQ(out.p1.at, (std::array<std::int16_t, 2>{38, 18}));
  EXPECT_EQ(out.p4.at, (std::array<std::int16_t, 2>{-1, -1})) << "nothing found, nothing cut";
  for (int row = 0; row < kPatch; ++row) {
    for (int column = 0; column < kPatch; ++column) {
      ASSERT_EQ(out.p1.pixels[static_cast<std::size_t>(row * kPatch + column)],
                pixels[static_cast<std::size_t>((18 + row) * kWide + 38 + column)]);
    }
  }
  found.p1 = {2, 1}, found.p4 = {98.9, 58.9};
  cut(out, pixels, kWide, kHigh, found);
  EXPECT_EQ(out.p1.at, (std::array<std::int16_t, 2>{0, 0}));
  EXPECT_EQ(out.p4.at, (std::array<std::int16_t, 2>{kWide - kPatch, kHigh - kPatch}));
  found.p1 = {-5, 1};
  cut(out, pixels, kWide, kHigh, found);
  EXPECT_EQ(out.p1.at[0], -1) << "outside the image";
  cut(out, std::span(pixels).first(20 * 100), kWide, 20, found);
  EXPECT_EQ(out.p4.at[0], -1) << "an image smaller than a patch";
}

/// From an image of 10 bits a pixel, packed: each of the patch's pixels with every one of its bits.
TEST(Patches, keep_every_bit_of_a_deeper_image) {
  constexpr int kWide = 101, kHigh = 61;  // a row is not a whole number of bytes
  std::vector<std::uint16_t> values(kWide * kHigh);
  for (std::size_t k = 0; k < values.size(); ++k) values[k] = static_cast<std::uint16_t>((k * 37 + k / kWide) % 1024);
  ImageHeader header;
  header.width = kWide, header.height = kHigh, header.bits = 10, header.format = PixelFormat::mono10p;
  std::vector<std::uint8_t> pixels(pixel_bytes(header));
  lay_out(values, PixelFormat::mono10p, pixels);
  Found found;
  found.p1 = {50.4, 29.6}, found.p4 = {100, 60};
  Patches out;
  cut(out, pixels, header, found);
  ASSERT_EQ(out.p1.at, (std::array<std::int16_t, 2>{38, 18}));
  ASSERT_EQ(out.p4.at, (std::array<std::int16_t, 2>{kWide - kPatch, kHigh - kPatch}));
  for (const auto* patch : {&out.p1, &out.p4}) {
    for (int row = 0; row < kPatch; ++row) {
      for (int column = 0; column < kPatch; ++column) {
        ASSERT_EQ(patch->pixels[static_cast<std::size_t>(row * kPatch + column)],
                  values[static_cast<std::size_t>((patch->at[1] + row) * kWide + patch->at[0] + column)]);
      }
    }
  }
  cut(out, std::span(pixels).first(pixels.size() - 1), header, found);
  EXPECT_EQ(out.p1.at[0], -1) << "an image of the wrong size";
}

TEST(LabTime, follows_the_clock_it_was_made_for) {
  SteppedClock clock(5'000);
  const LabClock lab = lab_time(clock);
  const std::int64_t at = lab(5'000).ns;
  EXPECT_GT(at, 1'700'000'000'000'000'000);
  EXPECT_EQ(lab(6'000).ns - at, 1'000);
  EXPECT_EQ(lab(5'000).error_ns, live::kErrorUnknown);
}

}  // namespace
}  // namespace xgaze
