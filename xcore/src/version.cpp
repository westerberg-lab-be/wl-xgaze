#include "xcore/version.hpp"

// XCORE_COMMIT: cmake/commit.cmake writes it at every build.
#include "xcore_commit.inc"

namespace xcore {

std::string_view version() noexcept { return XCORE_VERSION; }

std::string_view commit() noexcept { return XCORE_COMMIT; }

}  // namespace xcore
