#pragma once

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <limits>
#include <memory>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>

#include "xgaze/camera.hpp"
#include "xgaze/clock.hpp"
#include "xgaze/finder.hpp"
#include "xgaze/lab_clock.hpp"
#include "xgaze/live.hpp"
#include "xgaze/hardware.hpp"
#include "xgaze/setup.hpp"
#include "xgaze/space.hpp"

/// The files a session leaves, by `docs/contracts/xgaze-files.md`: one row for every image pulse, what was
/// refused and why, small patches around P1 and P4, and the video. `wl_xgaze/files.py` reads them.
namespace xgaze {

/// **One version for every file of a session**, in both places: `live.json`, `storage.json`, the videos' descriptions and what `xgaze-copy` writes.
/// Whoever sees one of them alone knows by it whether it knows the rest.
inline constexpr int kFilesVersion = 2;
/// Which additions this program could write, in `live.json`: goes up by 1 with each release that adds an event, a key, a column or a flag bit.
/// No reader refuses one that it does not know.
inline constexpr int kFilesRevision = 1;
/// What a session's own folder is called, wherever it lies.
inline constexpr const char* kSessionFolder = "xgaze";

/// What stops a recording from being set up. Once it runs, nothing throws.
struct RecordError : std::runtime_error {
  using std::runtime_error::runtime_error;
};

/// Where the files go. **Two places**: what is listed as done when a session ends may not change afterward, and
/// video does (it is compressed and moved). None has a default.
///
/// **Each recording of a session has a folder of its own in both, always**, also when there is only one: `1/`, `2/`...
struct Places {
  std::string session;       ///< the session's `xgaze/` folder, which holds them
  std::string storage_name;  ///< what the files call the storage root. Its place on this PC is in no file
  std::string storage_root;  ///< that root here. It must be there: a drive that is not mounted is not made up
  std::string storage_path;  ///< this session's own folder under that root, which holds them too
  std::string session_id = {};  ///< as whoever runs the session calls it: a folder copied to the wrong place then shows. Empty: not stated
  std::string animal = {};      ///< likewise
  /// Which eyes see the screen: "both", or "left" or "right" when a filter a person placed covers the other. Empty: not stated.
  std::string viewing = {};
  std::uint32_t number = 0;     ///< which recording of the session this is. 0: the next one, `next_recording`
};
/// The number after the highest there is in either place; 1 in a new session. Throws `RecordError` where none can be: for one,
/// where another session's recordings are.
std::uint32_t next_recording(const Places& places);
/// Throws `RecordError` where the session's folder, here or under the storage root, holds a recording, or a file beside the recordings, of a
/// version that this program does not know, or one that could not be read or does not say. **For a person's start and wl-xcon's `open` only**: neither
/// `next_recording` nor `Recorder` asks it, since a session that goes on after an automatic restart comes to them too (welfare item 1).
void refuse_unknown(const Places& places);

struct RecordLimits {
  double minute_s = 60;        ///< a video file's longest
  double start_s = 120;        ///< condensed: the first and the last of a session that are kept,
  double end_s = 120;
  double around_s = 0.5;       ///< and what is kept on each side of a blink or a lost stretch
  double for_now_s = 10;       ///< condensed: the longest file that is kept only until it is older than `end_s`
  double pad_before_ms = 50;   ///< the padded blink mark
  double pad_after_ms = 80;
  double fill_s = 10;          ///< the longest stretch without any image that gets its empty rows
  double images_s = 1;         ///< the video held in memory for a slow drive, for each eye
  double retry_s = 1;          ///< how long after a write that failed the next is tried
  /// The free bytes of the drive a folder is on; nothing if that cannot be told. For tests. `nullptr`: the system's word.
  std::function<std::optional<std::uint64_t>(const std::string& folder)> free_bytes = nullptr;
  /// How the lab's clock stands. For tests. `nullptr`: `lab_clock_state`.
  std::function<LabClockState()> lab_clock = nullptr;
  /// Called by each thread of the recorder as it starts. For its priority and cores, and for tests.
  std::function<void()> at_thread_start = nullptr;
  /// Whether the drive refuses this image of that eye's video, as a full one would. For tests: a drive that is full for the video
  /// alone. `nullptr`: the drive's own word.
  std::function<bool(Eye eye, std::uint64_t pulse)> refuse_video = nullptr;
  /// Called before each write to live.bin, patches.bin and the other files beside them, by the thread that writes, with the file's name.
  /// For tests: a drive that is slow, or stands still. `nullptr`: nothing.
  std::function<void(const std::string& file)> before_write = nullptr;
  /// Whether video goes to the drive that the measurements are on. For tests: two drives with one. None: as the system says.
  std::optional<bool> one_drive = std::nullopt;
};

/// 24 x 24 pixels around each reflection that was found, **every bit of them**: as many as the camera's pixels have.
inline constexpr int kPatch = 24;
struct Patches {
  struct One {
    std::array<std::int16_t, 2> at{-1, -1};  ///< the image's column and row of its first pixel; -1 none
    std::array<std::uint16_t, kPatch * kPatch> pixels{};  ///< each pixel's value, of the camera's bits
  };
  One p1, p4;
};
/// Cut from the image they were found in, as the camera sent it (`header.format`). Near the image's edge, the nearest patch that
/// lies inside it.
void cut(Patches& out, std::span<const std::uint8_t> pixels, const ImageHeader& header, const Found& found) noexcept;
/// The same of a picture of one byte a pixel.
void cut(Patches& out, std::span<const std::uint8_t> pixels, int width, int height, const Found& found) noexcept;

/// What a session of these cameras writes, as if measurements went to the drive that video goes to.
Space::Needs needs_of(const Setup& setup, const RecordLimits& limits);

/// What became of a sample.
enum class Sent : std::uint8_t { none = 0, sent = 1, not_taken = 2, refused = 3 };

/// Writes one session. **Nothing here waits for a disk**: each call hands over to threads of the recorder's own,
/// allocates nothing, and what there is no room for is counted, written down as an event, and shown. A disk that
/// fills or a folder that vanishes ends the writing there, and nothing else.
///
/// **As a drive fills it gives up the least first**, by `Setup::space`: it says so, full video becomes condensed, video stops,
/// then patches. Each is an event. The rows go on to the last byte. Patches lie beside the rows, so with two drives a full video drive
/// stops video alone, and a full measurements' drive patches alone.
///
/// **Rows never wait for patches**, though both go to one drive. Each has its own queue and its own writing thread, so what waits of
/// patches stands before no row; and while more than an eighth of the rows' queue waits, no write of patches is begun. A drive too slow for both
/// loses patches, which is counted and said.
///
/// Until it has written its last it has a lock on the storage's folders, which ends with the program however that ends:
/// `xgaze-copy` keeps away from a recording as long as it is there.
class Recorder {
 public:
  struct EyeCounts {
    std::uint64_t images = 0;  ///< in the video now; condensed lets some go
    std::uint64_t lost = 0;    ///< images that should be in it and are not
  };
  /// All but the first of each are 0 in a whole recording.
  struct Counts {
    std::uint64_t rows = 0;
    std::uint64_t rows_lost = 0;
    std::uint64_t patches = 0;
    std::uint64_t patches_lost = 0;
    std::uint64_t exchanges = 0;  ///< of times with the rig
    std::uint64_t exchanges_lost = 0;
    std::array<EyeCounts, 2> eyes;
    std::uint64_t notes_lost = 0;  ///< events and settings' changes
    std::uint64_t not_noted = 0;   ///< images, measurements and samples that came to no row
  };

  /// Makes the recording's two folders and opens the files. Throws `RecordError` if it cannot. **A recording that is there
  /// already, closed or not, is never opened to write again:** this one has another number. One that could not begin leaves
  /// nothing behind, and so uses up no number.
  /// `clock` is the program's, on which every `arrived_ns` is. `lab` left out is `lab_time(clock)`; it is called from
  /// several threads. `hardware` is what the cameras, the eye box and this PC say of themselves: left out, the files say that nothing is
  /// known of them.
  Recorder(const Places& places, const Setup& setup, Keep keep, RecordLimits limits = {}, Clock& clock = real_clock(),
           LabClock lab = nullptr, Hardware hardware = {});
  /// Closes, and waits.
  ~Recorder();
  Recorder(const Recorder&) = delete;
  Recorder& operator=(const Recorder&) = delete;

  static constexpr std::uint64_t kNoPlace = std::numeric_limits<std::uint64_t>::max();

  /// An image, for the video. From the thread that receives that eye's. Gives its place there, for `came`.
  std::uint64_t image(Eye eye, const ImageHeader& header, std::span<const std::uint8_t> pixels) noexcept;

  // From one thread, the one that pairs, in the order things happen.
  /// Which count of pulses something belongs to, and the run number samples carry now. **The two are not the same:**
  /// a count that starts over is a new run, and so is a rig's clock that turns out to be another, while the pulses go on.
  struct Counting {
    std::uint32_t start = 0;  ///< rises each time the pulse count starts over
    std::uint32_t run = 0;    ///< 0: this count is not being paired
  };
  /// That image belongs to this pulse of that count.
  void came(Eye eye, const ImageHeader& header, std::uint64_t place, Counting counting) noexcept;
  /// What was found in it, in time or not, before its sample if in time.
  void measured(Eye eye, const ImageHeader& header, Counting counting, const Found& found, const live::EyeSample& judged,
                const Patches& patches) noexcept;
  /// When a sample was, beside what it says itself. All but `sent_ns` are on the program's clock.
  struct SampleTimes {
    std::int64_t sent_ns = 0;     ///< as the message said it
    std::int64_t at_ns = 0;       ///< the moment of its `mid_ns`
    std::int64_t sent_pc_ns = 0;
    std::optional<CameraClock::Middle> middle = std::nullopt;  ///< of the exposure, if this PC can tell it
    Eye time_of = Eye::not_stated;  ///< whose image `at_ns` is of. Not of `middle`, which may be the other eye's where `at_ns` is an arrival
  };
  /// A sample as it was sent.
  void sample(const live::Sample& sample, Counting counting, std::uint32_t settings, const SampleTimes& times,
              Sent sent) noexcept;
  /// Something was not handed over for want of room on the way here.
  void not_noted() noexcept;

  // From one thread, the one that asks the rig the time.
  /// An exchange of times: with them all, the rig's time of every row can be worked out again.
  void exchange(const TimeExchange& exchange) noexcept;

  // From any thread.
  struct Note {
    std::string_view event;                ///< a name: letters, digits and underscores
    std::string_view why = {};             ///< in words
    double value = kNotFound;
    Eye eye = Eye::not_stated;
    std::optional<std::uint64_t> pulse = std::nullopt;  ///< left out: the newest row's
    std::string_view who = {};             ///< a person, if one did it
    std::optional<std::uint64_t> count = std::nullopt;  ///< how many, where an event stands for several
    std::int64_t at_ns = 0;  ///< when, on the recorder's clock, for one told later than it happened; 0: now
    /// The count `pulse` is of (`Counting::start`), for a note from a camera's thread, which can be ahead of the rows or behind
    /// them: its `run` is that count's. None: the rows' run when it is written.
    std::optional<std::uint32_t> start = std::nullopt;
  };
  /// The most bytes of words that an event takes: room for the longest sentence of `src/watch.hpp`, whole.
  static constexpr std::size_t kMostWords = 800;
  /// Whether there was room for it: 64 bytes of name, `kMostWords` of words.
  bool event(const Note& note) noexcept;
  /// One eye's images that came incomplete within up to a second, for one line of the files (src/incomplete.hpp).
  struct IncompleteImages {
    std::uint64_t count = 0;
    std::optional<std::uint64_t> after = std::nullopt;   ///< the pulse of the last whole image before the first of them; none: none came in this count
    std::optional<std::uint64_t> before = std::nullopt;  ///< of the first whole one after the last of them; none: not come yet, or of another count
    std::uint64_t last = 0;                              ///< of the last whole one before the last of them; 0: none came in this count
    std::optional<std::uint32_t> start = std::nullopt;   ///< the count of these pulses, as `Note::start`; none: no whole image has come at all, or nobody knows
    std::string_view why = {};                           ///< what the camera said of the first of them
    std::int64_t at_ns = 0;                              ///< when that one came
  };
  /// Whether there was room for it. What is longer than `kMostWords` of the camera's words is cut.
  bool incomplete(Eye eye, const IncompleteImages& images) noexcept;
  /// A setting's change, `was` and `is` as JSON. `who` is a person or "automatic". `pulse` is the first it holds for,
  /// `number` what the rows call the settings from there on.
  bool setting(std::string_view name, Eye eye, std::string_view was, std::string_view is, std::string_view who,
               std::optional<std::uint64_t> pulse = std::nullopt, std::optional<std::uint32_t> number = std::nullopt) noexcept;
  /// From now on condensed. False if there was no room to say so; ask again.
  bool condense(std::string_view who) noexcept;
  /// Never back: false, and an event says that it was asked.
  bool keep_all(std::string_view who) noexcept;
  /// No more video, or no more patches: measurements go on. The files say from which pulse, and why.
  bool stop_video(std::string_view why) noexcept;
  bool stop_patches(std::string_view why) noexcept;

  /// Asks for the end: everything handed over is written, then the files are closed.
  void close() noexcept;
  /// Waits, at most so long, for that. Whether the recording has ended.
  bool wait(std::chrono::nanoseconds longest) noexcept;
  /// Whether it ended with every file closed in order. What was lost before is in `counts`.
  bool closed() const noexcept;

  /// Which of the session's recordings this is.
  std::uint32_t number() const noexcept;
  Counts counts() const noexcept;
  /// What is kept from now on, whether a person let the rest go or the recorder itself did.
  StillKept kept() const noexcept;
  /// The lines of events.jsonl that say what was given up, or is about to be, and by whom: space_low, condensed, video_stopped,
  /// patches_stopped, measurements_low. In order, each there once.
  std::vector<std::string> given_up() const;
  /// What cannot be written now and why, for a person; empty when all is well.
  std::string trouble() const;
  /// How long the drives last, as they were last looked at; and at once, before anything is recorded. `kept` is `kept()`, and `room_left`
  /// what the drives' room left, with what is due now.
  Space space() const noexcept;
  /// The measurements' drive, as last seen: whether the session's folder is there, and how long the drive has owed an answer. Never waits.
  struct DriveSeen {
    bool there = true;
    double quiet_s = 0;
  };
  DriveSeen rows_drive() const noexcept;
  /// In step only: whether a simulation that runs faster than the disk should wait a little.
  bool behind() const noexcept;

 private:
  struct Work;
  std::unique_ptr<Work> work_;
};

}  // namespace xgaze
