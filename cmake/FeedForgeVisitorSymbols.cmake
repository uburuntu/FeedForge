cmake_minimum_required(VERSION 3.25)

list(LENGTH OBJECT _count)
if(NOT _count EQUAL 1)
  message(FATAL_ERROR "VISITOR_PROBE requires exactly one object file")
endif()
file(READ "${OBJECT}" _magic LIMIT 5 HEX)
file(STRINGS "${OBJECT}" _lto REGEX "[.]gnu[.]lto_|[.]llvm[.]lto" LIMIT_COUNT 1)
if(NOT _magic STREQUAL "7f454c4602" OR _lto)
  message(FATAL_ERROR "VISITOR_PROBE requires a non-LTO ELF64 object: ${OBJECT}")
endif()
execute_process(
  COMMAND "${NM}" -S -C --defined-only "${OBJECT}"
  OUTPUT_FILE "${REPORT}.tmp"
  COMMAND_ERROR_IS_FATAL ANY
)
file(RENAME "${REPORT}.tmp" "${REPORT}")
