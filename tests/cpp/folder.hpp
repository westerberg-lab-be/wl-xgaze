#pragma once

#include <gtest/gtest.h>
#include <unistd.h>

#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>

#include "xgaze/record.hpp"

namespace xgaze {

/// Added to the name of the folders that this thread makes: for a test with several threads, each with a folder.
inline thread_local std::string folder_of_thread;

/// A folder of its own for each test, gone afterward.
struct Folder {
  std::filesystem::path at = std::filesystem::temp_directory_path() / ("xgaze-record-" + std::to_string(getpid()) + "-" +
                                             ::testing::UnitTest::GetInstance()->current_test_info()->name() + folder_of_thread);
  Folder() {
    std::filesystem::remove_all(at);
    std::filesystem::create_directories(at / "storage");
  }
  ~Folder() {
    std::error_code ignored;
    std::filesystem::remove_all(at, ignored);
  }
  Places places() const { return {(at / "session/xgaze").string(), "eyes", (at / "storage").string(), "one"}; }
  /// The session's first recording.
  std::filesystem::path session() const { return at / "session/xgaze/1"; }
  std::filesystem::path storage() const { return at / "storage/one/1"; }
};

inline std::string text(const std::filesystem::path& path) {
  std::ifstream in(path, std::ios::binary);
  return {std::istreambuf_iterator<char>(in), {}};
}

}  // namespace xgaze
