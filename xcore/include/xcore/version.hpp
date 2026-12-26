#pragma once

#include <string_view>

namespace xcore {

/// This library's version, "major.minor.patch", as its CMakeLists.txt declares it: wl-xgaze's own.
std::string_view version() noexcept;

/// The git commit of wl-xgaze that this library was built from, 40 letters and digits, with "-dirty" after them if anything in that checkout had
/// changed; "not known" outside a checkout of wl-xgaze, never the commit of a project that this one lies in. Many commits share a version.
std::string_view commit() noexcept;

}  // namespace xcore
