#pragma once

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <optional>

#include "at_one_pulse.hpp"

/// **Which count of pulses an eye is in, where it did not see that count begin** (XY-165). An eye sees its camera's count start over only as a
/// number below its own last one. With no whole image before, or away until the new count has passed that number, it sees nothing. The other
/// eye's thread knows better, and says so here. Ours. Two receiving threads and the pairing one; nothing waits, allocates or goes round.
namespace xgaze {

/// **Since when the count that one eye is in runs, told to the other eye.** Both cameras share the trigger, so in one count each image's
/// arrival less its count of periods is the same moment in both eyes, but for how late an image comes. In the count before, that moment
/// was earlier: by the time from that count's beginning to this one's, which the eye that saw the count fall measures from its own images
/// before and after. **The other eye's image is of the new count if its moment lies nearer to that one's than to the old one's.** So there is no
/// number to choose: an image of the old count is taken for one of the new only if it came late by more than half of all the time between
/// the two counts' beginnings, and one of the new for an old one only if the other eye's newest did. Later than the new count's beginning has no limit: a
/// pause in the pulses or a missed trigger makes it so, and the old count is further off still.
///
/// The moment is told anew with every image. The trigger's period and this PC's clock drift apart by up to 500 parts per million, which over an
/// hour is 1.8 s, and only the pulses between the two eyes' images count here.
///
/// **Number and moment lie in one word**, so the other thread never reads half of a change. Nothing else is read on the strength of it.
class CountBegan {
 public:
  /// For the eye's own receiving thread: its image of that place in the count of that number. Without its arrival (0) it says nothing.
  void image(std::uint32_t number, std::uint64_t pulse, std::int64_t arrived_ns, double period_ns) noexcept {
    const std::optional<std::int64_t> began = moment(pulse, arrived_ns, period_ns);
    if (!began || number >= AtOnePulse::kStarts) return;
    if (number != number_) between_ns_ = last_ ? std::max<std::int64_t>(0, *began - *last_) : 0;
    number_ = number, last_ = began;
    const std::int64_t from_us = (*began - between_ns_ / 2) / 1000;
    word_.store(std::uint64_t{number} << kBits | static_cast<std::uint64_t>(from_us + kZero), std::memory_order_release);
  }
  /// For the other eye's: the number of the count, if an image of its camera's with that count and arrival is of it, or of a later one.
  std::optional<std::uint32_t> holds(std::uint64_t count, std::int64_t arrived_ns, double period_ns) const noexcept {
    const std::uint64_t word = word_.load(std::memory_order_acquire);
    const std::optional<std::int64_t> began = moment(count, arrived_ns, period_ns);
    if (word == 0 || !began || *began / 1000 <= static_cast<std::int64_t>(word & ((std::uint64_t{1} << kBits) - 1)) - kZero) return std::nullopt;
    return static_cast<std::uint32_t>(word >> kBits);
  }

 private:
  static constexpr int kBits = 52;  // of the moment in us, 71 years; the 12 above hold `AtOnePulse::kStarts` numbers
  static constexpr std::int64_t kZero = std::int64_t{1} << (kBits - 1);

  /// When pulse 0 would have come. Nothing where that cannot be told.
  static std::optional<std::int64_t> moment(std::uint64_t pulse, std::int64_t arrived_ns, double period_ns) noexcept {
    const double since = static_cast<double>(pulse) * period_ns;
    constexpr std::int64_t kMost = std::int64_t{1} << 59;  // 18 years: what is further off is no time
    if (arrived_ns <= 0 || arrived_ns >= kMost || !(period_ns > 0) || !(since < static_cast<double>(kMost))) return std::nullopt;
    return arrived_ns - std::llround(since);
  }

  std::atomic<std::uint64_t> word_{0};  // 0: nothing said yet
  // The eye's own thread's.
  std::uint32_t number_ = 0;
  std::optional<std::int64_t> last_;
  std::int64_t between_ns_ = 0;  // from the beginning of the count before to this one's
};

/// **The number of the count that one eye is in**, the shared one's: how many times its receiving thread saw a new count, and how many more the pairing
/// thread added, when it believed the eye again. Both in one word: else the two could each add what the other has just added, and the eye would be a
/// count ahead of everybody.
class CountNumber {
 public:
  /// The number, for an image that came when the receiving thread had seen so many.
  std::uint32_t of(std::uint32_t seen) const noexcept { return seen + static_cast<std::uint32_t>(word_.load(std::memory_order_acquire)); }

  /// The receiving thread's: its count fell. How many it has seen now.
  std::uint32_t fell() noexcept { return static_cast<std::uint32_t>(word_.fetch_add(kSeen, std::memory_order_acq_rel) >> 32) + 1; }
  /// The receiving thread's: over to the count of that number, which is a later one. How many it has seen now, or nothing where the pairing
  /// thread came first; then the next image asks again.
  std::optional<std::uint32_t> go_over(std::uint32_t to) noexcept {
    std::uint64_t word = word_.load(std::memory_order_acquire);
    const auto added = static_cast<std::uint32_t>(word);
    if (static_cast<std::uint32_t>(word >> 32) + added >= to) return std::nullopt;
    const std::uint32_t seen = to - added;
    if (!word_.compare_exchange_strong(word, seen * kSeen | added, std::memory_order_acq_rel, std::memory_order_acquire)) return std::nullopt;
    return seen;
  }
  /// The pairing thread's: images that came when so many had been seen are of the count of that number after all. Not where the receiving thread has seen
  /// another since: what comes now has its number.
  bool believe(std::uint32_t seen, std::uint32_t is) noexcept {
    std::uint64_t word = word_.load(std::memory_order_acquire);
    return word >> 32 == seen && word_.compare_exchange_strong(word, seen * kSeen | (is - seen), std::memory_order_acq_rel, std::memory_order_acquire);
  }

 private:
  static constexpr std::uint64_t kSeen = std::uint64_t{1} << 32;
  std::atomic<std::uint64_t> word_{0};
};

}  // namespace xgaze
