#pragma once

#include <cstdint>
#include <optional>
#include <string>

/// How long the drives still last, and what is given up as they fill (the design, §7; version 2 of the files, §23): first what full video
/// has over condensed, then video, then patches, then the outline of the pupil. **Measurements never.** Each drive is judged by its own
/// room: video by the one it goes to, patches and the outline by the measurements' drive, where they lie. If both are one, all of it is
/// judged by that one, in that order.
namespace xcore {

/// How much video is kept. From full to condensed at any time; never back, for what was let go is gone.
enum class Keep : std::uint8_t { full, condensed };

/// At which point each step is taken. All are settings (`space_...` in the settings file, `include/xgaze/setup.hpp`).
struct SpaceLimits {
  double warn_hours = 1;         ///< less than this left: said, and written down
  double condense_minutes = 10;  ///< less full video than this left: condensed from then on
  double patches_hours = 4;      ///< one drive for all: video stops when only so many hours of patches fit beside what is kept for the rest,
  double rows_hours = 8;         ///< and so many of rows alone; patches stop when only those do, on whichever drive the measurements are
  double condensed_part = 0.21;  ///< of full video, kept by condensed near losses, at the start and at the end. ASSUMED: 10 blinks a minute, 1.25 s kept for each (the design, §3.6). `Space::Needs::condensed_more` is on top
  double look_s = 1;             ///< how often the drives are looked at
  double outline_hours = 4;      ///< patches stop with room for so many hours of the outline beside the rows'. Nothing while no outline is written: its setting comes with it (Task 12 of version 2 of the files)

  bool operator==(const SpaceLimits&) const = default;
};

/// What may still be written to the drive a folder is on, in bytes; nothing if the folder is not there. **A Mac's drive with nothing
/// left says less than nothing, which reads as more than any drive holds**: that is none.
std::optional<std::uint64_t> room_in(const std::string& folder);

/// What is kept, each by itself: with two drives video and patches stop independently.
struct StillKept {
  bool video = true;       ///< whether any is kept,
  Keep how = Keep::full;   ///< and how, as long as it is
  bool patches = true;
  bool outline = true;     ///< of the pupil

  bool operator==(const StillKept&) const = default;
};

/// What both of them keep.
StillKept both(const StillKept& one, const StillKept& other) noexcept;

/// One word for a console's summary (`Space::state`). **It cannot say two things, and its numbers are no order: compare it with `==` only, and
/// ask `StillKept` what is kept.** Of what the room took, the first of these wins: `no_patches`, `no_video`, `condensed`, `low`. So
/// `no_patches` says nothing of video, which may go on where it has a drive of its own; and the outline has no word.
enum class SpaceState : std::uint8_t { enough, low, condensed, no_video, no_patches };

/// The drives at one moment: the one that video goes to, and the one with the measurements.
///
/// **Video on several drives has a `Space` for each**, with `one_drive` false: its own `needs.video` and `storage_bytes`, and the same
/// `session_bytes` in all, each with the whole need of the rows (and of patches and the outline, if there are any). They then say the same of
/// the measurements' drive, and each its own of video. None of those video drives may be the measurements' own: nobody would count what the
/// others write there. **Several streams of video on one drive are one `Space`**: their needs are added up, or each would count the same room as
/// its own.
///
/// **Look at each drive on a thread of its own.** Asking a drive that stands still may never come back, and must not keep what is due for the
/// others: the measurements' above all. And volumes that share one pool (APFS, LVM thin, ZFS) look like two drives, while what one takes the other
/// has no more: set `one_drive` for them by hand.
///
/// **Never condensed**, for video that has no smaller form: `condense_minutes` 0, `condensed_part` 1, and `for_now` and `condensed_more` 0. `how`
/// then turns only at the moment when video stops, and both kinds have the same hours.
struct Space {
  /// What a session writes, in bytes a second, and what condensed video has on the drive only for now, in bytes. **What needs nothing is
  /// never given up.**
  struct Needs {
    double video = 0, patches = 0, rows = 0;
    double for_now = 0;
    bool one_drive = true;  ///< whether measurements go where video goes
    /// Of full video, what condensed keeps whatever the eye does: one image so often, and a stretch each minute (`Setup::Condensed`).
    /// It comes on top of `SpaceLimits::condensed_part`, and all of it is never more than full video.
    double condensed_more = 0;
    double outline = 0;     ///< the pupil's outline, beside the measurements. 0 until it is written (Task 12)
  };
  Needs needs;
  SpaceLimits limits;
  double storage_bytes = 0;     ///< free where video goes
  double session_bytes = 0;     ///< free where measurements go; not looked at with `one_drive`
  double for_now_there = 0;     ///< of `needs.for_now`, what is written already
  StillKept kept = {};          ///< what is kept now, whoever let the rest go: a person or the room

  // For whoever keeps count of what the room took so far (`xgaze::Recorder::space` does). Nothing here changes them.
  StillKept room_left = {};     ///< what the room left; what a person let go still stands in it as kept
  bool was_low = false;         ///< whether `video_low` or `session_low` was said
  SpaceState state() const noexcept;

  /// `kept`, less what this room calls to give up now. Never more: what was let go is gone.
  StillKept allows() const noexcept;
  /// What this room leaves of everything, for `room_left`: as if nothing had been let go, and condensed only where the room asks for it.
  StillKept room_leaves() const noexcept;

  /// Until video would have to stop, if it is kept like this: by the drive it goes to.
  double video_hours(Keep keep) const noexcept;
  /// Until the measurements' drive has no room for one row more, if everything there goes on as in `kept` and is given up as it comes
  /// due. **After that rows are lost.** Infinity if nothing is written there.
  double session_hours() const noexcept;
  /// The lesser of the two.
  double hours_left(Keep keep) const noexcept;

  /// Whether video, as it is kept, lasts less than `limits.warn_hours`, or has something to give up now. False once it has stopped.
  bool video_low() const noexcept;
  /// Whether the measurements' drive lasts less than that. A warning of its own: lost rows are worse than lost video.
  bool session_low() const noexcept;

  /// Of full video, what condensed keeps in all.
  double condensed_share() const noexcept;

 private:
  double where_rows_go() const noexcept;
  double kept_for_rows() const noexcept;
  double kept_for_outline() const noexcept;
  double kept_for_the_rest() const noexcept;
};

}  // namespace xcore
