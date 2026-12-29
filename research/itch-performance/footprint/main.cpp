#include "scan.hpp"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;
using Index = std::uint32_t;
using Tile = std::array<Slot, 256>;

namespace {
void require(bool ok) {
  if (!ok)
    throw std::runtime_error("invalid layout, tile or observation");
}

Result touch(const Slot* slots, std::span<const Index> order) {
  std::uint64_t sum{};
  for (auto index : order) {
    const auto& s = slots[index];
    sum += s.length + std::to_integer<unsigned>(s.payload[0]);
  }
  return {sum, 0};
}

void trial(const Tile& tile, unsigned kib, unsigned seed, std::string order, Result decode,
           Result access) {
  const auto count = static_cast<std::size_t>(kib) * 1024 / sizeof(Slot);
  require(kib >= 16 && kib <= 131072 && count % tile.size() == 0);
  std::vector<Slot> slots(count);
  std::vector<Index> indices(count);
  std::iota(indices.begin(), indices.end(), 0U);
  if (seed) {
    std::mt19937 rng(seed);
    for (auto i = count - 1; i > 0; --i)
      std::swap(indices[i], indices[rng() % (i + 1)]);
  }
  std::uint64_t mapping{};
  for (std::size_t i = 0; i < count; ++i) {
    slots[indices[i]] = tile[i % tile.size()];
    mapping = mapping * 257 + indices[i];
  }
  // Check order and exact bytes before timing. Every benchmark has the same
  // contiguous index-vector read, including linear traversal.
  auto check = [&] {
    for (std::size_t i = 0; i < count; ++i)
      require(std::memcmp(&slots[indices[i]], &tile[i % tile.size()], sizeof(Slot)) == 0);
  };
  check();
  const auto repeats = std::max<std::size_t>(1, (1UL << 19) / count);
  std::cout << kib << ' ' << seed << ' ' << order << ' ' << mapping << ' ' << repeats;
  for (char code : order) {
    require(code == 's' || code == 't' || code == 'r');
    Scan* scan = code == 's' ? scan_switch : code == 't' ? scan_table : touch;
    const auto target = code == 'r' ? access : decode;
    Result observed{};
    auto batch = [&](std::size_t passes) {
      const auto start = Clock::now();
      for (std::size_t i = 0; i < passes; ++i) {
        // The call boundary is once per pass. No LTO. The compiler barrier
        // also protects the local read-only control against loop hoisting.
        __asm__ __volatile__("" : : "r"(slots.data()), "r"(indices.data()) : "memory");
        observed = scan(slots.data(), indices);
        __asm__ __volatile__("" : : "m"(observed) : "memory");
        require(observed == target);
      }
      return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
    };
    const auto warm = batch(std::max<std::size_t>(repeats / 4, 1));
    std::cout << ' ' << observed.word << ' ' << observed.events << ' ' << warm;
    for (int sample = 0; sample < 3; ++sample)
      std::cout << ' ' << batch(repeats);
  }
  check();
  std::cout << '\n' << std::flush;
}
} // namespace

int main(int argc, char** argv) {
  require(argc == 2);
  std::ifstream input(argv[1], std::ios::binary);
  std::array<Tile, 6> tiles;
  require(static_cast<bool>(input.read(reinterpret_cast<char*>(tiles.data()), sizeof(tiles))));
  require(input.peek() == std::char_traits<char>::eof());
  for (const auto& tile : tiles)
    for (const auto& slot : tile)
      require(slot.length > 0 && slot.length <= slot.payload.size());
  unsigned tile{}, kib{}, seed{};
  Result decode{}, access{};
  std::string order;
  while (std::cin >> tile >> kib >> seed >> order >> decode.word >> decode.events >> access.word)
    trial(tiles.at(tile), kib, seed, order, decode, access);
  return std::cin.eof() && std::cout ? 0 : 1;
}
