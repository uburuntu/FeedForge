#include "readers.hpp"

#include <memory>
#include <random>
#include <stdexcept>

void test(std::byte* bytes, std::uint64_t value) {
  for (unsigned i = 0; i < 6; ++i)
    bytes[i] = std::byte((value >> (8 * (5 - i))) & 255);
  using enum tick::Reader;
  if (tick::read<stock>(bytes) != value || tick::read<split42>(bytes) != value ||
      tick::read<split24>(bytes) != value || tick::read<overlap44>(bytes) != value)
    throw std::runtime_error("48-bit read differs");
}

int main() {
  // ASan red zones immediately before and after the six valid bytes.
  auto edge = std::make_unique<std::byte[]>(6);
  constexpr std::uint64_t mask = (1ULL << 48) - 1;
  test(edge.get(), 0);
  test(edge.get(), mask);
  for (unsigned i = 0; i != 48; ++i) {
    test(edge.get(), 1ULL << i);
    test(edge.get(), mask ^ (1ULL << i));
  }
  alignas(64) std::byte line[64 + 5]{};
  std::mt19937_64 random(0x49544348);
  for (unsigned i = 0; i != 65536; ++i) {
    auto value = random() & mask;
    test(edge.get(), value);
    test(line + (i % 64), value);
  }
}
