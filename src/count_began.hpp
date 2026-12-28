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

/// **Since when the count that one eye is in runs, told to the other eye, and only where that count surely began anew.** Both cameras share the
/// trigger, so in one count each image's arrival less its count of periods is the same moment in both eyes, but for how late an image comes and
/// for triggers its camera missed. This is that moment, by the back end's own count. **A missing row is far better than a wrong one,** so a count
/// that fell is told only if
///
/// - **it began `kLeast` periods or more after any moment that this eye's images gave before.** One count too high looks as if its count had begun
///   long ago, so the latest moment is kept, never the last. Two counts later than that by less are a slip, or nobody can tell;
/// - **its first two images both say so.** After one count too low the next is back in the old count, and so is its moment;
/// - its first image said so already. A pause in the pulses, or triggers missed later in the count, do not make a new one of it.
///
/// **The other eye's image is then of the new count if its moment lies nearer to that one's than to the old one's.** The moment is told anew with
/// every image: the trigger's period and this PC's clock drift apart by up to 500 parts per million, which over an hour is 1.8 s, and only the pulses
/// between the two eyes' images count here.
///
/// **Number and moment lie in one word**, so the other thread never reads half of a change. Nothing else is read on the strength of it.
class CountBegan {
 public:
  /// Half of it must be more than an image of the old count can be late or its count behind: 64 images may be on their way, and a silence of up to
  /// 250 periods is what the clock bridges as triggers missed (`TriggerMatch::kMostPeriods`). A trigger that started again lies further off: all of
  /// the old count, which is a session's or a setup's, and the time in which the box or the tracker began anew (`docs/contracts/eye-box.md`, 3: a
  /// running train is not changed in a session). 512 is 1 s at 500/s. No start of a real box has been timed yet.
  static constexpr double kLeast = 512;

  /// For the eye's own receiving thread: an image whose back end gave it that count, in the count of that number. Without its arrival (0) it says
  /// nothing.
  void image(std::uint32_t number, std::uint64_t count, std::int64_t arrived_ns, double period_ns) noexcept {
    const std::optional<std::int64_t> began = moment(count, arrived_ns, period_ns);
    if (!began || number >= AtOnePulse::kStarts) return;
    const bool first = number != number_;
    // One image alone may have been the one whose count was too high.
    if (first) before_ = images_ > 1 ? latest_ : std::nullopt;
    number_ = number, ++images_, latest_ = std::max(latest_.value_or(*began), *began);
    const bool after = before_ && static_cast<double>(*began - *before_) >= kLeast * period_ns;
    say_so_ = after && (first || say_so_ > 0) ? std::min(say_so_ + 1, 2) : 0;
    const std::int64_t from_us = say_so_ == 2 ? (*began - (*began - *before_) / 2) / 1000 : 0;
    word_.store(say_so_ == 2 ? std::uint64_t{number} << kBits | static_cast<std::uint64_t>(from_us + kZero) : 0, std::memory_order_release);
  }
  /// For the other eye's: the number of the count, if an image of its camera's with that count and arrival is of it, or of a later one.
  /// `count` with what was added where a counter of 16 or 32 bits went round.
  std::optional<std::uint32_t> holds(std::uint64_t count, std::int64_t arrived_ns, double period_ns) const noexcept {
    const std::uint64_t word = word_.load(std::memory_order_acquire);
    const std::optional<std::int64_t> began = moment(count, arrived_ns, period_ns);
    if (word == 0 || !began || *began / 1000 <= static_cast<std::int64_t>(word & ((std::uint64_t{1} << kBits) - 1)) - kZero) return std::nullopt;
    return static_cast<std::uint32_t>(word >> kBits);
  }

 private:
  static constexpr int kBits = 52;  // of the moment in us, 71 years; the 12 above hold `AtOnePulse::kStarts` numbers
  static constexpr std::int64_t kZero = std::int64_t{1} << (kBits - 1);

  friend class CountOfTheLast;
  /// When pulse 0 would have come. Nothing where that cannot be told.
  static std::optional<std::int64_t> moment(std::uint64_t pulse, std::int64_t arrived_ns, double period_ns) noexcept {
    const double since = static_cast<double>(pulse) * period_ns;
    constexpr std::int64_t kMost = std::int64_t{1} << 59;  // 18 years: what is further off is no time
    if (arrived_ns <= 0 || arrived_ns >= kMost || !(period_ns > 0) || !(since < static_cast<double>(kMost))) return std::nullopt;
    return arrived_ns - std::llround(since);
  }

  std::atomic<std::uint64_t> word_{0};  // 0: nothing to say
  // The eye's own thread's.
  std::uint32_t number_ = 0;
  std::uint64_t images_ = 0;
  std::optional<std::int64_t> latest_, before_;  // of all images; and of those before this count's first
  int say_so_ = 0;  // how many of this count's images, from its first on, say that it began anew: 2 are enough
};

/// **Whether an eye was away for longer than its pulses say** (`Judge::after_a_loss`), for the finding thread and for whoever reads the files again: they go by the same rule, so that both say
/// the same of an eye. `Judge` sees by itself a pulse that falls, and starts anew. An eye that went over at one no lower than its last is told by this: it has another
/// count's number, and its moment moved by the half of `kLeast` that `CountBegan::holds` asks for at the least. One that was believed again after the
/// other camera's slip has another number in the files too, but goes on where it was.
class CountOfTheLast {
 public:
  /// Each image that is judged, in order. True: it was.
  bool anew(std::uint32_t number, std::uint64_t pulse, std::int64_t arrived_ns, double period_ns) noexcept {
    const std::optional<std::int64_t> began = CountBegan::moment(pulse, arrived_ns, period_ns);
    const bool out = number != number_ && pulse >= pulse_ && began && began_ && static_cast<double>(*began - *began_) >= CountBegan::kLeast / 2 * period_ns;
    number_ = number, pulse_ = pulse, began_ = began;
    return out;
  }

 private:
  std::uint32_t number_ = 0;
  std::uint64_t pulse_ = 0;
  std::optional<std::int64_t> began_;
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
