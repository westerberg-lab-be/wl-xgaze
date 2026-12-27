#pragma once

#include <cstdint>
#include <optional>

#include "xgaze/camera.hpp"
#include "xgaze/record.hpp"

namespace xgaze {

/// **One eye's images that came incomplete, gathered into one line for up to a second of them** (`image_incomplete`,
/// `docs/contracts/xgaze-files.md`), so that a bad cable cannot flood the file. On that eye's receiving thread, between the camera and the
/// samples: a few numbers of fixed size, which ask for no memory and wait for nobody. **The counts of the lines add up to the images.**
///
/// Such an image has no pulse that anybody may rely on. So a line says between which whole images they came.
class Incomplete {
 public:
  using Line = Recorder::IncompleteImages;
  /// How long after the first of its images a line is due.
  static constexpr std::int64_t kLongestNs = 1'000'000'000;

  /// One came so. Ask `tick` first, or a line could hold more than its second.
  void broken(const Broken& image, std::int64_t now) noexcept {
    if (line_.count++ == 0) line_.after = last_, line_.start = start_, line_.why = image.why, line_.at_ns = now;
    line_.before.reset();
    line_.last = last_.value_or(0);
  }
  /// A whole one came, of that count of pulses. The line that it ends, if it ends one: that second is over, or the count is another. Where the
  /// pulses went on under another number, this eye was numbered wrongly before: then nobody can say of which count the line is.
  std::optional<Line> whole(std::uint64_t pulse, std::uint32_t start, std::int64_t now) noexcept {
    std::optional<Line> ended;
    if (start_ && *start_ != start) ended = over();
    if (ended && pulse > *last_) ended->start.reset();
    start_ = start, last_ = pulse;
    if (line_.count > 0) {
      line_.start = start;
      if (!line_.before) line_.before = pulse;
    }
    return ended ? ended : tick(now);
  }
  /// The line that is due by now, if one is.
  std::optional<Line> tick(std::int64_t now) noexcept {
    return line_.count > 0 && now - line_.at_ns >= kLongestNs ? over() : std::nullopt;
  }
  /// What there is, due or not: the recording ends.
  std::optional<Line> over() noexcept {
    if (line_.count == 0) return std::nullopt;
    const Line out = line_;
    line_ = {};
    return out;
  }
  /// What there is belongs to no recording.
  void forget() noexcept { line_ = {}; }

 private:
  Line line_;  // of none, while its count is 0
  std::optional<std::uint64_t> last_;   // the last whole image's pulse
  std::optional<std::uint32_t> start_;  // and its count
};

}  // namespace xgaze
