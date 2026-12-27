#include "xcore/space.hpp"

#include <algorithm>
#include <filesystem>
#include <limits>

namespace xcore {
namespace {
constexpr double kHour = 3600;

/// In hours. What nothing is written to never fills.
double lasts(double bytes, double a_second) noexcept {
  return a_second > 0 ? std::max(0.0, bytes) / a_second / kHour : std::numeric_limits<double>::infinity();
}
}

std::optional<std::uint64_t> room_in(const std::string& folder) {
  std::error_code error;
  const auto is = std::filesystem::space(folder, error);
  if (error) return std::nullopt;
  return is.available > is.capacity ? 0 : is.available;
}

StillKept both(const StillKept& one, const StillKept& other) noexcept {
  return {.video = one.video && other.video,
          .how = one.how == Keep::full && other.how == Keep::full ? Keep::full : Keep::condensed,
          .patches = one.patches && other.patches,
          .outline = one.outline && other.outline};
}

SpaceState Space::state() const noexcept {
  if (!room_left.patches) return SpaceState::no_patches;
  if (!room_left.video) return SpaceState::no_video;
  if (room_left.how == Keep::condensed) return SpaceState::condensed;
  return was_low ? SpaceState::low : SpaceState::enough;
}

double Space::where_rows_go() const noexcept { return needs.one_drive ? storage_bytes : session_bytes; }

// With less than this there: no outline, no patches, no video.
double Space::kept_for_rows() const noexcept { return needs.rows * limits.rows_hours * kHour; }
double Space::kept_for_outline() const noexcept { return kept_for_rows() + needs.outline * limits.outline_hours * kHour; }
double Space::kept_for_the_rest() const noexcept {
  // On a drive of its own video has nobody to make room for: it stops a minute before it would be cut, with room to say what it holds.
  return needs.one_drive ? kept_for_outline() + needs.patches * limits.patches_hours * kHour : 60 * needs.video;
}

double Space::condensed_share() const noexcept { return std::min(1.0, limits.condensed_part + needs.condensed_more); }

double Space::video_hours(Keep keep) const noexcept {
  const bool full = keep == Keep::full;
  const double writes = needs.video * (full ? 1 : condensed_share()) + (needs.one_drive ? needs.patches + needs.outline + needs.rows : 0);
  const double to_come = full ? 0 : std::max(0.0, needs.for_now - for_now_there);
  return lasts(storage_bytes - kept_for_the_rest() - to_come, writes);
}

double Space::session_hours() const noexcept {
  double room = where_rows_go(), hours = 0;
  double writes = needs.rows + (kept.outline ? needs.outline : 0) + (kept.patches ? needs.patches : 0);
  if (needs.one_drive && kept.video && needs.video > 0) {
    hours = video_hours(kept.how);
    room = std::min(room, kept_for_the_rest());
  }
  const auto until = [&](double floor, double its) {  // what is given up there, and what it writes until then
    if (room > floor) hours += lasts(room - floor, writes), room = floor;
    writes -= its;
  };
  if (kept.patches && needs.patches > 0) until(kept_for_outline(), needs.patches);
  if (kept.outline && needs.outline > 0) until(kept_for_rows(), needs.outline);
  return hours + lasts(room, needs.rows);
}

double Space::hours_left(Keep keep) const noexcept {
  const double hours = video_hours(keep);
  return needs.one_drive ? hours : std::min(hours, session_hours());  // one drive: video stops first there
}

StillKept Space::allows() const noexcept {
  StillKept out = kept;
  if (needs.video > 0 && storage_bytes < kept_for_the_rest()) out.video = false;
  if (needs.patches > 0 && where_rows_go() < kept_for_outline()) out.patches = false;
  if (needs.outline > 0 && where_rows_go() < kept_for_rows()) out.outline = false;
  if (needs.video > 0 && (!out.video || video_hours(Keep::full) * 60 < limits.condense_minutes)) out.how = Keep::condensed;
  return out;
}

StillKept Space::room_leaves() const noexcept {
  Space all = *this;
  all.kept = {.how = kept.how};
  StillKept out = all.allows();
  if (kept.how == Keep::condensed) out.how = Keep::full;  // a person's word, or taken before: not this room's
  return out;
}

bool Space::video_low() const noexcept {
  if (!kept.video || needs.video <= 0) return false;
  const StillKept now = allows();
  return now.video != kept.video || now.how != kept.how || video_hours(kept.how) < limits.warn_hours;
}

bool Space::session_low() const noexcept { return session_hours() < limits.warn_hours; }

}  // namespace xcore
