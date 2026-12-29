#include "readers.hpp"
#include "verify.hpp"

// Keep an isolated symbol for inspecting compiler lowering. The hot loop
// directly instantiates read(), avoiding a function call per field.
extern "C" [[gnu::noinline]] std::uint64_t timestamp_once(const std::byte* p) noexcept {
  return tick::read<tick::Reader::READER>(p);
}

extern "C" [[gnu::noinline]] std::uint64_t timestamp_walk(const std::byte* p) noexcept {
  std::uint64_t sum{};
  for (std::size_t i = 0; i < 256; ++i)
    sum += tick::read<tick::Reader::READER>(p + 64 * i);
  return sum;
}

auto prepare(Trace& trace) {
  return [&trace](Bytes input, std::size_t frames) {
    if (frames != 256 || input.size() != 257 * 64)
      return false;
    const auto offset = std::to_integer<unsigned>(input.back());
    if (offset >= 64)
      return false;
    trace.words[0] = timestamp_walk(input.data() + offset);
    trace.count = frames;
    return true;
  };
}

#include "driver.hpp"
