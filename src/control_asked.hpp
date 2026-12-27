#pragma once

#include <string>
#include <utility>

#include "control_shape.hpp"
#include "xcore/control_asked.hpp"

/// Moved to `xcore/include/xcore/control_asked.hpp` (`docs/xcore.md`). Its names are found here as before.
namespace xgaze {
using namespace xcore;

/// A "no" to `open` or `close` because a session is open. The answer has its name in a key of its own, `open`, beside `why`: null for one that has none.
struct AnotherIsOpen : No {
  AnotherIsOpen(const std::string& why, std::string session) : No(why), open(std::move(session)) {}
  std::string open;
};
/// A recording begun by hand may have no name, and its `open` is null: the words say then that it is open all the same.
inline const std::string kNoName = "a session without a name";
/// What `close` says to the name of a session that is not the open one: the same from the tracker and from `xgaze-run`.
inline AnotherIsOpen not_the_open_one(const std::string& open, const std::string& named) {
  return {(open.empty() ? kNoName : "session " + in_quotes(open)) + " is open, not " + in_quotes(named) + ": nothing was closed", open};
}
}  // namespace xgaze
