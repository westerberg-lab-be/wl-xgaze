"""The shared layer, `xcore/` (docs/xcore.md): moved unchanged, needing nothing of the tracker, and building by itself."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import xcore_moved

ROOT = Path(__file__).resolve().parent.parent
XCORE = ROOT / "xcore"
#: The commit that moved the files: a moved file has been changed since, for a reason (docs/xcore.md).
MOVED_AT = "dc8ec4c31c03049536c0e7a00c47e9c000b7f3e0"


def _code() -> list[Path]:
    return sorted(p for p in XCORE.rglob("*") if p.suffix in (".hpp", ".cpp"))


def _version(cmake: Path, project: str) -> str:
    declared = re.search(rf"^project\({project} VERSION (\S+)", cmake.read_text(encoding="utf-8"), re.M)
    assert declared, f"{cmake} declares no version of {project}"
    return declared[1]


def test_the_moved_files_differ_only_in_names():
    base = re.search(r"Branch point: `([0-9a-f]{40})`", (ROOT / "docs" / "xcore.md").read_text(encoding="utf-8"))
    assert base, "docs/xcore.md does not say which commit the files were cut from"
    if subprocess.run(["git", "cat-file", "-e", f"{base[1]}^{{commit}}"], cwd=ROOT, capture_output=True).returncode != 0:
        assert os.environ.get("WLXE_REQUIRE_HISTORY") != "1", "WLXE_REQUIRE_HISTORY=1 and the branch point is not in this checkout"
        pytest.skip("a checkout without history: the files before the move are not here")
    assert xcore_moved.faults(base[1], MOVED_AT) == []


def test_xcore_includes_nothing_of_the_tracker():
    assert len(_code()) >= len(xcore_moved.PAIRS)
    for path in _code():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not re.match(r"\s*#\s*include\b", line):
                continue
            where = f"{path.relative_to(ROOT)}: {line}"
            if line == '#include "xcore_commit.inc"':  # made at every build by xcore's own cmake/commit.cmake
                assert path == XCORE / "src" / "version.cpp", where
                continue
            quoted, system = re.match(r'#include "(xcore/\w+\.hpp)"$', line), re.match(r"#include <([\w./+]+)>$", line)
            assert quoted or system, where
            if quoted:
                assert (XCORE / "include" / quoted[1]).is_file(), where
            else:
                assert not system[1].startswith(("xgaze", "xeyes", ".", "/")), where


def test_xcore_and_xgaze_versions_are_one():
    assert _version(XCORE / "CMakeLists.txt", "wl_xcore") == _version(ROOT / "CMakeLists.txt", "wl_xgaze")
    assert 'XCORE_VERSION="${PROJECT_VERSION}"' in (XCORE / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "return XCORE_VERSION;" in (XCORE / "src" / "version.cpp").read_text(encoding="utf-8")


CONSUMER = """\
cmake_minimum_required(VERSION 3.28)
project(consumer LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_SCAN_FOR_MODULES OFF)
add_subdirectory(xcore)
add_executable(consumer main.cpp)
target_link_libraries(consumer PRIVATE xcore::xcore xcore::toml xcore::json xcore::cppzmq)
if(TARGET xgaze)
  message(FATAL_ERROR "the tracker is here")
endif()
"""


@pytest.mark.long
def test_xcore_builds_alone(tmp_path):
    """A copy of the folder, with nothing of this repository beside it: by itself, and in a program that includes every header."""
    cmake = shutil.which("cmake")
    assert cmake, "no cmake"
    generator = ["-G", "Ninja"] if shutil.which("ninja") else []
    shutil.copytree(XCORE, tmp_path / "xcore", ignore=shutil.ignore_patterns("build*"))
    headers = sorted(p.name for p in (XCORE / "include" / "xcore").glob("*.hpp"))
    (tmp_path / "CMakeLists.txt").write_text(CONSUMER)
    (tmp_path / "main.cpp").write_text(
        "".join(f'#include "xcore/{name}"\n' for name in headers)
        + "#include <cstdio>\n"
        "int main() {\n"
        "  zmq::context_t context;\n"
        '  xcore::ConsoleSocket console(context, "tcp://127.0.0.1:*");\n'
        "  xcore::SteppedClock clock(5);\n"
        "  xcore::real_clock();\n"
        '  std::printf("%s, commit %s %d", std::string(xcore::version()).c_str(), std::string(xcore::commit()).c_str(), static_cast<int>(clock.now()));\n'
        "}\n"
    )
    for source, build in ((tmp_path / "xcore", tmp_path / "alone"), (tmp_path, tmp_path / "consumer")):
        for command in ([cmake, "-S", source, "-B", build, *generator], [cmake, "--build", build, "--parallel", "3"]):
            done = subprocess.run(command, capture_output=True, text=True)
            assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-4000:]
    assert list((tmp_path / "alone").glob("libxcore.*"))
    said = subprocess.run([tmp_path / "consumer" / "consumer"], capture_output=True, text=True, check=True)
    assert said.stdout == f"{_version(XCORE / 'CMakeLists.txt', 'wl_xcore')}, commit not known 5"


# Its commit ----------------------------------------------------------------------------------------------------------------------------

SCRIPT = XCORE / "cmake" / "commit.cmake"
NOT_KNOWN = "not known"


def _run(*command, says: int = 0, **more) -> subprocess.CompletedProcess:
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True, **more)
    assert done.returncode == says, done.stdout[-4000:] + done.stderr[-4000:]
    return done


def _git(folder: Path, *command) -> str:
    return _run("git", "-c", "user.name=a", "-c", "user.email=none", "-c", "commit.gpgsign=false", *command, cwd=folder).stdout.strip()


def _committed(folder: Path) -> str:
    """Makes the folder a checkout of its own with all that is in it, and gives its commit."""
    _git(folder, "init", "-q")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", folder.name)
    return _git(folder, "rev-parse", "HEAD")


def _ours(folder: Path) -> Path:
    """As much of this repository as says whose it is, with no `.git`."""
    (folder / "xcore").mkdir(parents=True)
    for name in ("CMakeLists.txt", "xcore/CMakeLists.txt", ".gitignore"):
        shutil.copy(ROOT / name, folder / name)
    (folder / "docs.md").write_text("one\n")
    return folder


def _found(checkout: Path, out: Path, **env) -> str:
    """What `commit.cmake` writes for that checkout's `xcore/`. It never fails: whatever goes wrong, the build goes on."""
    done = _run("cmake", f"-DSOURCE={checkout / 'xcore'}", f"-DOUT={out}", "-P", SCRIPT, env={**os.environ, **env})
    assert (done.stdout, done.stderr) == ("", ""), "nothing is said in the middle of a build"
    [said] = re.findall(r'^#define XCORE_COMMIT "(.*)"$', out.read_text(encoding="utf-8"), re.M)
    return said


def test_xcores_commit_is_its_checkouts_and_dirty_when_anything_there_changed(tmp_path):
    ours, out = _ours(tmp_path / "ours"), tmp_path / "out.inc"
    commit = _committed(ours)
    assert re.fullmatch("[0-9a-f]{40}", commit) and _found(ours, out) == commit
    written = out.stat().st_mtime_ns
    assert _found(ours, out) == commit and out.stat().st_mtime_ns == written, "written again for nothing, and so built again"
    for change, back in ((lambda: (ours / "docs.md").write_text("two\n"), lambda: _git(ours, "checkout", "-q", ".")),
                         (lambda: (ours / "xcore" / "new.hpp").write_text("\n"), lambda: (ours / "xcore" / "new.hpp").unlink()),
                         (lambda: (ours / "docs.md").unlink(), lambda: _git(ours, "checkout", "-q", "."))):
        change()
        assert _found(ours, out) == f"{commit}-dirty"
        back()
        assert _found(ours, out) == commit
    # Whatever this person's git is told to leave out.
    _git(ours, "config", "status.showUntrackedFiles", "no")
    (ours / "xcore" / "new.hpp").write_text("\n")
    assert _found(ours, out) == f"{commit}-dirty"
    _git(ours, "add", ".")
    _git(ours, "commit", "-q", "-m", "new")
    assert _found(ours, out) == _git(ours, "rev-parse", "HEAD") != commit
    tree = tmp_path / "a second tree"  # whose .git is a file, and with spaces in its name
    _git(ours, "worktree", "add", "-q", "--detach", tree)
    assert _found(tree, out) == _git(ours, "rev-parse", "HEAD")


def test_another_projects_commit_is_never_named(tmp_path):
    """Our files lie in its checkout, and git walks up to it. Neither its commit nor its changes are ours."""
    other, out = tmp_path / "other", tmp_path / "out.inc"
    ours = _ours(other / "build" / "_deps" / "wl_xgaze-src")
    (other / "theirs.txt").write_text("theirs\n")
    (other / ".gitignore").write_text("build/\n")
    theirs = _committed(other)
    assert _git(ours, "rev-parse", "HEAD") == theirs, "git does walk up"
    assert _found(ours, out) == NOT_KNOWN
    # The same where it holds our files itself: a copy, whose commits say nothing of ours.
    (other / ".gitignore").unlink()
    held = _committed(other)
    assert held != theirs and _found(ours, out) == NOT_KNOWN
    # And where the copy is of `xcore/` alone, at its own top.
    shutil.copytree(ours / "xcore", other / "xcore")
    (other / "CMakeLists.txt").write_text("project(other)\n")
    _committed(other)
    assert _found(other, out) == NOT_KNOWN
    # Or lies at the top of a repository that does not hold it.
    top = _ours(tmp_path / "top")
    _git(top, "init", "-q")
    _git(top, "commit", "-q", "--allow-empty", "-m", "theirs")
    assert _found(top, out) == NOT_KNOWN
    # With a checkout of our own there: ours, whatever changes in the other's.
    commit = _committed(ours)
    (other / "theirs.txt").write_text("changed\n")
    (other / "new.txt").write_text("new\n")
    assert _found(ours, out) == commit
    # And whatever repository a hook that builds is running for.
    for hook in ({"GIT_DIR": str(other / ".git")}, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}, {"GIT_INDEX_FILE": str(tmp_path / "none")},
                 {"GIT_COMMON_DIR": str(other / ".git")}):
        assert _found(ours, out, **hook) == commit, hook


def test_where_git_says_nothing_the_commit_is_not_known(tmp_path):
    """No checkout, no commit yet, no git, or a git that will not look: never a commit without its word on what changed, either."""
    ours, out = _ours(tmp_path / "ours"), tmp_path / "out.inc"
    assert _found(ours, out) == NOT_KNOWN
    _git(ours, "init", "-q")
    assert _found(ours, out) == NOT_KNOWN, "no commit yet"
    _git(ours, "add", ".")
    _git(ours, "commit", "-q", "-m", "one")
    commit = _git(ours, "rev-parse", "HEAD")
    refuses = {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    asked = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ours, env={**os.environ, **refuses}, capture_output=True, text=True)
    assert asked.returncode == 128 and "dubious ownership" in asked.stderr
    assert _found(ours, out, **refuses) == NOT_KNOWN
    no_git = tmp_path / "bin"
    no_git.mkdir()
    (no_git / "cmake").symlink_to(shutil.which("cmake"))
    assert shutil.which("git", path=str(no_git)) is None
    assert _found(ours, out, PATH=str(no_git)) == NOT_KNOWN
    # A git that names the commit and then cannot say what changed.
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "git").write_text(f'#!/bin/sh\nfor word; do [ "$word" = status ] && exit 128; done\nexec "{shutil.which("git")}" "$@"\n')
    (broken / "git").chmod(0o755)
    assert _found(ours, out, PATH=f"{broken}:{os.environ['PATH']}") == NOT_KNOWN
    # No network is asked for: a remote that nobody answers for changes nothing. No commit is fetched where a checkout has only a part of its own.
    seen, says = tmp_path / "seen", tmp_path / "says"
    says.mkdir()
    (says / "git").write_text(f'#!/bin/sh\necho "lazy=$GIT_NO_LAZY_FETCH $*" >> "{seen}"\nexec "{shutil.which("git")}" "$@"\n')
    (says / "git").chmod(0o755)
    assert _found(ours, out, PATH=f"{says}:{os.environ['PATH']}", GIT_NO_LAZY_FETCH="0") == commit
    asked = seen.read_text().splitlines()
    assert len(asked) == 4 and all(line.startswith("lazy=1 ") for line in asked), asked
    # Nor is the program run that this checkout names as its watcher of files.
    ran = tmp_path / "ran"
    (says / "watcher").write_text(f'#!/bin/sh\ntouch "{ran}"\nexit 1\n')
    (says / "watcher").chmod(0o755)
    _git(ours, "config", "core.fsmonitor", str(says / "watcher"))
    assert _found(ours, out) == commit and not ran.exists()
    _git(ours, "status")
    assert ran.exists(), "git would have run it, so the test before this one says something"
    _git(ours, "config", "--unset", "core.fsmonitor")
    _git(ours, "remote", "add", "origin", "https://127.0.0.1:9/nowhere.git")
    assert _found(ours, out, GIT_ALLOW_PROTOCOL="none") == commit


OTHER = """\
cmake_minimum_required(VERSION 3.28)
project(other LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_SCAN_FOR_MODULES OFF)
include(FetchContent)
FetchContent_Declare(wl_xgaze GIT_REPOSITORY "@ours@" GIT_TAG @commit@ SOURCE_SUBDIR xcore)
FetchContent_MakeAvailable(wl_xgaze)
add_executable(other main.cpp)
target_link_libraries(other PRIVATE xcore::xcore)
"""


def _says(build: Path) -> str:
    done = _run("cmake", "--build", build, "--target", "other", "--parallel", "3")
    said = _run(build / "other").stdout
    assert said.startswith("wl-xgaze simulated 0.0.1, commit "), said
    return said.removeprefix("wl-xgaze simulated 0.0.1, commit ").strip(), re.findall(r"Building CXX object \S*?([\w.]+)\.o\b", done.stdout)


@pytest.mark.long
def test_xcore_built_by_another_project_names_its_own_commit(tmp_path):
    """As both other projects have it: `FetchContent` with `SOURCE_SUBDIR xcore` at a pinned commit, in the build folder inside that project's checkout."""
    ours, other = tmp_path / "ours", tmp_path / "other"
    ours.mkdir()
    shutil.copytree(XCORE, ours / "xcore")
    for name in ("CMakeLists.txt", ".gitignore"):
        shutil.copy(ROOT / name, ours / name)
    commit = _committed(ours)
    other.mkdir()
    (other / "CMakeLists.txt").write_text(OTHER.replace("@ours@", str(ours)).replace("@commit@", commit))
    (other / "main.cpp").write_text("""\
#include <cstdio>
#include "xcore/camera.hpp"
int main() {
  const xcore::CameraReport is = xcore::simulated_report({});
  std::printf("%s %s %s", is.maker->c_str(), is.model->c_str(), is.firmware->c_str());
}
""")
    (other / ".gitignore").write_text("build/\n")
    theirs, build = _committed(other), other / "build"
    deps = Path(os.environ.get("XGAZE_BUILD", ROOT / "build")).resolve() / "_deps"
    have = [f"-DFETCHCONTENT_SOURCE_DIR_{name.upper()}={deps / f'{name}-src'}" for name in ("tomlplusplus", "nlohmann_json", "libzmq", "cppzmq")
            if (deps / f"{name}-src").is_dir()]
    _run("cmake", "-S", other, "-B", build, "-G", "Ninja", *have)
    said, compiled = _says(build)
    assert said == commit != theirs and "version.cpp" in compiled
    assert _says(build) == (commit, []), "nothing had changed, and something was compiled"
    # Their changes are not ours, and compile nothing of ours.
    (other / "new.txt").write_text("new\n")
    _git(other, "commit", "-q", "--allow-empty", "-m", "another")
    assert _says(build) == (commit, [])
    # Ours are, at the next build and with nothing configured again; and only the one file that has the commit is compiled.
    fetched = build / "_deps" / "wl_xgaze-src"
    (fetched / "LICENSE").write_text("changed\n")
    assert _says(build) == (f"{commit}-dirty", ["version.cpp"])
    (fetched / "LICENSE").unlink()
    assert _says(build) == (commit, ["version.cpp"])
    # Without a repository of ours git walks up to theirs, and is not believed.
    shutil.rmtree(fetched / ".git")
    assert _git(fetched, "rev-parse", "HEAD") == _git(other, "rev-parse", "HEAD")
    assert _says(build) == (NOT_KNOWN, ["version.cpp"])
