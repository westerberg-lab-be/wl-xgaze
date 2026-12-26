# Writes OUT with the commit that xcore, in the folder SOURCE, is built from: at every build, and the file only when that differs, so nothing is
# built again for it. "-dirty": something in our own checkout had changed, or was new. **"not known" wherever git does not say so of a checkout of
# ours**: it is not installed, refuses the folder, or finds no repository there. Nothing here stops a build, asks a network, or is printed.
cmake_minimum_required(VERSION 3.28)

# Git by the folder it runs in alone: a hook that starts a build has the first ones set, for another repository. No commit is fetched for this, and
# no file watcher is started, which would keep the build waiting.
set(GIT ${CMAKE_COMMAND} -E env --unset=GIT_DIR --unset=GIT_WORK_TREE --unset=GIT_INDEX_FILE --unset=GIT_COMMON_DIR GIT_NO_LAZY_FETCH=1 GIT_TERMINAL_PROMPT=0
        GIT_OPTIONAL_LOCKS=0 git -c core.fsmonitor=false)
function(git OUTPUT)
  execute_process(COMMAND ${GIT} ${ARGN} WORKING_DIRECTORY "${SOURCE}" RESULT_VARIABLE failed OUTPUT_VARIABLE said OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET
                  TIMEOUT 60)
  set(${OUTPUT} "${said}" PARENT_SCOPE)
  if(NOT "${failed}" STREQUAL "0")
    set(all_said FALSE PARENT_SCOPE)
  endif()
endfunction()

# Git walks up from the folder to the first repository, which may be another project's that our files lie in. It is ours if `xcore/` lies at its top,
# beside wl-xgaze's own CMakeLists.txt, and it holds the file that builds xcore.
set(all_said TRUE)
git(where rev-parse --show-prefix)
git(held ls-files --error-unmatch CMakeLists.txt)
git(commit rev-parse --verify HEAD)
git(changed status --porcelain --untracked-files=normal)
set(top "")
if(EXISTS "${SOURCE}/../CMakeLists.txt")
  file(READ "${SOURCE}/../CMakeLists.txt" top)
endif()
if(NOT all_said OR NOT "${where}" STREQUAL "xcore/" OR NOT "${top}" MATCHES "project\\(wl_xgaze ")
  set(commit "not known")
elseif(NOT "${changed}" STREQUAL "")
  string(APPEND commit "-dirty")
endif()

set(text "#define XCORE_COMMIT \"${commit}\"\n")
set(was "")
if(EXISTS "${OUT}")
  file(READ "${OUT}" was)
endif()
if(NOT "${was}" STREQUAL "${text}")
  file(WRITE "${OUT}" "${text}")
endif()
