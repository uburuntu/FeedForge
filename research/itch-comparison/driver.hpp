// Include after the adapter's prepare() definition.
#pragma once

#ifdef ITCH_TIMED
#include "timing.hpp"
#else
int main(int argc, char** argv) {
  if (argc != 3)
    return 2;
  auto frames = std::stoull(argv[1]);
  auto events = std::stoull(argv[2]);
  std::ios::sync_with_stdio(false);
  const std::vector<char> data{std::istreambuf_iterator<char>{std::cin}, {}};
  const auto original = data;
  Trace trace;
  trace.bytes.reserve(data.size());
  auto replay = prepare(trace);
  if (!replay(std::as_bytes(std::span{data}), frames) || data != original || !trace.valid ||
      trace.count != events) {
    std::cerr << "Replay, input integrity, field width or event count mismatch\n";
    return 1;
  }
  std::cout.write(trace.bytes.data(), static_cast<std::streamsize>(trace.bytes.size()));
  if (!std::cout)
    return 2;
  if (!trace.unknown.empty()) {
    std::cerr << "unsupported " << trace.unknown << '\n';
    return 3;
  }
  return 0;
}
#endif
