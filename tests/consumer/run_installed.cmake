cmake_minimum_required(VERSION 3.25)

foreach(_required IN ITEMS
    FEEDFORGE_SOURCE_DIR
    FEEDFORGE_BINARY_DIR
    CONSUMER_SOURCE_DIR
    WORK_DIR
    KIND
    GENERATOR
    CXX_COMPILER)
  if(NOT DEFINED ${_required} OR "${${_required}}" STREQUAL "")
    message(FATAL_ERROR "run_installed.cmake requires ${_required}")
  endif()
endforeach()

function(run_checked description)
  execute_process(
    COMMAND ${ARGN}
    RESULT_VARIABLE _result
    OUTPUT_VARIABLE _stdout
    ERROR_VARIABLE _stderr
  )
  if(NOT _result EQUAL 0)
    message(
      FATAL_ERROR
      "${description} failed (${_result})\nstdout:\n${_stdout}\nstderr:\n${_stderr}"
    )
  endif()
endfunction()

function(run_expected_failure description expected)
  execute_process(
    COMMAND ${ARGN}
    RESULT_VARIABLE _result
    OUTPUT_VARIABLE _stdout
    ERROR_VARIABLE _stderr
  )
  if(_result EQUAL 0)
    message(FATAL_ERROR "${description} unexpectedly succeeded")
  endif()
  string(
    FIND
    "${_stdout}\n${_stderr}"
    "${expected}"
    _expected_message
  )
  if(_expected_message EQUAL -1)
    message(
      FATAL_ERROR
      "${description} did not report '${expected}'\n"
      "stdout:\n${_stdout}\nstderr:\n${_stderr}"
    )
  endif()
endfunction()

file(REMOVE_RECURSE "${WORK_DIR}")
file(MAKE_DIRECTORY "${WORK_DIR}")
set(_prefix "${WORK_DIR}/prefix")
set(_build_config_args)
if(DEFINED CONFIG AND NOT CONFIG STREQUAL "")
  list(APPEND _build_config_args --config "${CONFIG}")
endif()

if(KIND STREQUAL "canonical")
  set(_package_build "${WORK_DIR}/feedforge-build")
  set(_configure_args
      -S "${FEEDFORGE_SOURCE_DIR}"
      -B "${_package_build}"
      -G "${GENERATOR}"
      "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
      "-DCMAKE_INSTALL_PREFIX=${_prefix}"
      -DFEEDFORGE_BUILD_COMPILER=OFF
      -DFEEDFORGE_BUILD_TESTS=OFF
      -DFEEDFORGE_BUILD_EXAMPLES=OFF
      -DFEEDFORGE_BUILD_FUZZERS=OFF
      -DFEEDFORGE_BUILD_BENCHMARKS=OFF)
  if(DEFINED CONFIG AND NOT CONFIG STREQUAL "")
    list(APPEND _configure_args "-DCMAKE_BUILD_TYPE=${CONFIG}")
  endif()
  run_checked(
    "runtime-only FeedForge configure"
    "${CMAKE_COMMAND}" ${_configure_args}
  )
  run_checked(
    "runtime-only FeedForge install"
    "${CMAKE_COMMAND}" --build "${_package_build}"
    ${_build_config_args} --target install
  )

  run_expected_failure(
    "compiler-disabled feedforge_generate"
    "feedforge_generate requires FeedForge::compiler"
    "${CMAKE_COMMAND}"
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${WORK_DIR}/compiler-unavailable-build"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    "-DCMAKE_PREFIX_PATH=${_prefix}"
    -DFEEDFORGE_CONSUMER_KIND=generated
  )
elseif(KIND STREQUAL "generated")
  run_checked(
    "compiler-enabled FeedForge install"
    "${CMAKE_COMMAND}" --install "${FEEDFORGE_BINARY_DIR}"
    ${_build_config_args} --prefix "${_prefix}"
  )
  run_expected_failure(
    "ambiguous custom output"
    "OUTPUT filename must be consumer_custom.hpp"
    "${CMAKE_COMMAND}"
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${WORK_DIR}/invalid-output-build"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    "-DCMAKE_PREFIX_PATH=${_prefix}"
    -DFEEDFORGE_CONSUMER_KIND=invalid_output
  )
  run_expected_failure(
    "out-of-tree custom output"
    "OUTPUT must be inside the build tree"
    "${CMAKE_COMMAND}"
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${WORK_DIR}/unsafe-output-build"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    "-DCMAKE_PREFIX_PATH=${_prefix}"
    -DFEEDFORGE_CONSUMER_KIND=unsafe_output
  )
else()
  message(FATAL_ERROR "KIND must be canonical or generated")
endif()

foreach(_incompatible_version IN ITEMS 0.6 1.3 2)
  run_expected_failure(
    "incompatible package request ${_incompatible_version}"
    "compatible with requested version \"${_incompatible_version}\""
    "${CMAKE_COMMAND}"
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${WORK_DIR}/incompatible-version-${_incompatible_version}-build"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    "-DCMAKE_PREFIX_PATH=${_prefix}"
    "-DFEEDFORGE_REQUEST_VERSION=${_incompatible_version}"
  )
endforeach()

run_expected_failure(
  "mismatched exact package request"
  "requested version \"1.0\""
  "${CMAKE_COMMAND}"
  -S "${CONSUMER_SOURCE_DIR}"
  -B "${WORK_DIR}/incompatible-exact-version-build"
  -G "${GENERATOR}"
  "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
  "-DCMAKE_PREFIX_PATH=${_prefix}"
  -DFEEDFORGE_REQUEST_VERSION=1.0
  -DFEEDFORGE_REQUEST_EXACT=ON
)

foreach(_compatible_version IN ITEMS 1 1.0 1.1 1.2)
  set(_compatibility_build
      "${WORK_DIR}/compatible-version-${_compatible_version}-build")
  set(
    _compatibility_configure_args
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${_compatibility_build}"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    -DCMAKE_CXX_STANDARD=20
    -DCMAKE_CXX_EXTENSIONS=OFF
    "-DCMAKE_PREFIX_PATH=${_prefix}"
    "-DFEEDFORGE_REQUEST_VERSION=${_compatible_version}"
    "-DFEEDFORGE_CONSUMER_KIND=${KIND}"
  )
  if(KIND STREQUAL "canonical")
    list(
      APPEND _compatibility_configure_args
      -DFEEDFORGE_REQUIRE_COMPILER_ABSENT=ON
    )
  endif()
  if(DEFINED CONFIG AND NOT CONFIG STREQUAL "")
    list(APPEND _compatibility_configure_args "-DCMAKE_BUILD_TYPE=${CONFIG}")
  endif()
  run_checked(
    "${KIND} consumer configure with package version ${_compatible_version}"
    "${CMAKE_COMMAND}" ${_compatibility_configure_args}
  )
endforeach()

run_checked(
  "${KIND} consumer configure with exact package version 1.2.0"
  "${CMAKE_COMMAND}"
  -S "${CONSUMER_SOURCE_DIR}"
  -B "${WORK_DIR}/exact-version-1.2.0-build"
  -G "${GENERATOR}"
  "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
  -DCMAKE_CXX_STANDARD=20
  -DCMAKE_CXX_EXTENSIONS=OFF
  "-DCMAKE_PREFIX_PATH=${_prefix}"
  -DFEEDFORGE_REQUEST_VERSION=1.2.0
  -DFEEDFORGE_REQUEST_EXACT=ON
  "-DFEEDFORGE_CONSUMER_KIND=${KIND}"
)

set(_consumer_build "${WORK_DIR}/consumer-build")
set(_consumer_configure_args
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${_consumer_build}"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    -DCMAKE_CXX_STANDARD=20
    -DCMAKE_CXX_EXTENSIONS=OFF
    "-DCMAKE_PREFIX_PATH=${_prefix}"
    -DFEEDFORGE_REQUEST_VERSION=1.0.0
    "-DFEEDFORGE_CONSUMER_KIND=${KIND}")
if(KIND STREQUAL "canonical")
  list(
    APPEND _consumer_configure_args
    -DFEEDFORGE_REQUIRE_COMPILER_ABSENT=ON
  )
endif()
if(DEFINED CONFIG AND NOT CONFIG STREQUAL "")
  list(APPEND _consumer_configure_args "-DCMAKE_BUILD_TYPE=${CONFIG}")
endif()
run_checked(
  "${KIND} consumer configure"
  "${CMAKE_COMMAND}" ${_consumer_configure_args}
)
run_checked(
  "${KIND} consumer build and run"
  "${CMAKE_COMMAND}" --build "${_consumer_build}"
  ${_build_config_args} --target run-feedforge-consumer
)

if(KIND STREQUAL "generated")
  if(CMAKE_HOST_SYSTEM_NAME STREQUAL "Linux" AND CXX_POINTER_SIZE EQUAL 8 AND
     GENERATOR MATCHES "^(Ninja|Unix Makefiles)$")
    find_program(_nm nm)
    execute_process(COMMAND "${_nm}" --version OUTPUT_VARIABLE _version)
    if(_version MATCHES "^GNU nm")
      set(_probe_build "${WORK_DIR}/visitor probe")
      set(_configure_probe
        "${CMAKE_COMMAND}" -S "${CONSUMER_SOURCE_DIR}" -B "${_probe_build}" -G "${GENERATOR}"
        "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}" "-DCMAKE_PREFIX_PATH=${_prefix}"
        "-DCMAKE_NM=${_nm}" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_EXTENSIONS=OFF
        -DFEEDFORGE_CONSUMER_KIND=generated_probe
      )
      run_expected_failure(
        "conflicting visitor modes" "VISITOR_PROBE and INLINE_VISITOR are mutually exclusive"
        ${_configure_probe} -DEXTRA_VISITOR_OPTION=INLINE_VISITOR
      )
      set(_root "${_probe_build}/feedforge-generated/matches")
      foreach(_function IN ITEMS initial_replay updated_replay)
        run_checked(
          "visitor probe configure" ${_configure_probe}
          -DEXTRA_VISITOR_OPTION= "-DTEST_REPLAY=${_function}"
        )
        run_checked(
          "adaptive visitor build and run"
          "${CMAKE_COMMAND}" --build "${_probe_build}" --target run-feedforge-consumer
        )
        file(STRINGS "${_root}/probe/include/feedforge/generated/matches.hpp"
             _ordinary REGEX "const auto visit = ")
        if(NOT _ordinary)
          message(FATAL_ERROR "Probe did not compile the ordinary visitor")
        endif()
        file(READ "${_root}/probe/symbols.txt" _symbols)
        if(NOT _symbols MATCHES "${_function}")
          message(FATAL_ERROR "Missing or stale visitor probe symbols for ${_function}")
        endif()
        if(_function STREQUAL "initial_replay")
          # A flag-only change must also regenerate the final header.
          file(WRITE "${_root}/include/feedforge/generated/matches.hpp" "#error stale header")
        endif()
      endforeach()
    endif()
  endif()

  set(_legacy_consumer_build "${WORK_DIR}/consumer-legacy-build")
  set(
    _legacy_configure_args
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${_legacy_consumer_build}"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    -DCMAKE_CXX_STANDARD=20
    -DCMAKE_CXX_EXTENSIONS=OFF
    "-DCMAKE_PREFIX_PATH=${_prefix}"
    -DFEEDFORGE_CONSUMER_KIND=generated_legacy
  )
  if(DEFINED CONFIG AND NOT CONFIG STREQUAL "")
    list(APPEND _legacy_configure_args "-DCMAKE_BUILD_TYPE=${CONFIG}")
  endif()
  run_checked(
    "legacy custom output consumer configure"
    "${CMAKE_COMMAND}" ${_legacy_configure_args}
  )
  run_checked(
    "legacy custom output consumer build and run"
    "${CMAKE_COMMAND}" --build "${_legacy_consumer_build}"
    ${_build_config_args} --target run-feedforge-consumer
  )

  set(_source_generated_build
      "${WORK_DIR}/consumer-fetchcontent-generated-build")
  set(
    _source_generated_args
    -S "${CONSUMER_SOURCE_DIR}"
    -B "${_source_generated_build}"
    -G "${GENERATOR}"
    "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    -DCMAKE_CXX_STANDARD=20
    -DCMAKE_CXX_EXTENSIONS=OFF
    "-DFEEDFORGE_SOURCE_DIR=${FEEDFORGE_SOURCE_DIR}"
    -DFEEDFORGE_CONSUMER_ACQUISITION=fetchcontent
    -DFEEDFORGE_CONSUMER_KIND=generated
  )
  if(EXISTS "${FEEDFORGE_BINARY_DIR}/_deps/tomlplusplus-src/CMakeLists.txt")
    list(
      APPEND _source_generated_args
      "-DFETCHCONTENT_SOURCE_DIR_TOMLPLUSPLUS=${FEEDFORGE_BINARY_DIR}/_deps/tomlplusplus-src"
    )
  endif()
  if(DEFINED CONFIG AND NOT CONFIG STREQUAL "")
    list(APPEND _source_generated_args "-DCMAKE_BUILD_TYPE=${CONFIG}")
  endif()
  run_checked(
    "FetchContent custom generation configure"
    "${CMAKE_COMMAND}" ${_source_generated_args}
  )
  run_checked(
    "FetchContent custom generation build and run"
    "${CMAKE_COMMAND}" --build "${_source_generated_build}"
    ${_build_config_args} --target run-feedforge-consumer
  )
endif()

if(KIND STREQUAL "canonical")
  foreach(_acquisition IN ITEMS subdirectory fetchcontent)
    set(_source_consumer_build
        "${WORK_DIR}/consumer-${_acquisition}-build")
    set(
      _source_configure_args
      -S "${CONSUMER_SOURCE_DIR}"
      -B "${_source_consumer_build}"
      -G "${GENERATOR}"
      "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
      -DCMAKE_CXX_STANDARD=20
      -DCMAKE_CXX_EXTENSIONS=OFF
      "-DFEEDFORGE_SOURCE_DIR=${FEEDFORGE_SOURCE_DIR}"
      "-DFEEDFORGE_CONSUMER_ACQUISITION=${_acquisition}"
      -DFEEDFORGE_CONSUMER_KIND=canonical
      -DFEEDFORGE_REQUIRE_COMPILER_ABSENT=ON
    )
    if(DEFINED CONFIG AND NOT CONFIG STREQUAL "")
      list(APPEND _source_configure_args "-DCMAKE_BUILD_TYPE=${CONFIG}")
    endif()
    run_checked(
      "${_acquisition} canonical consumer configure"
      "${CMAKE_COMMAND}" ${_source_configure_args}
    )
    run_checked(
      "${_acquisition} canonical consumer build and run"
      "${CMAKE_COMMAND}" --build "${_source_consumer_build}"
      ${_build_config_args} --target run-feedforge-consumer
    )
  endforeach()
endif()
