#include "pending.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <random>
#include <stdexcept>

int main() {
  Activity direct(65536);
  Pending queued;
  std::mt19937_64 rng(0x50454e44494e47ULL);
  constexpr std::array<std::size_t, 22> lengths{0,  1,  7,  8,  9,   15,  16,  17,   0,    31, 32,
                                                33, 63, 64, 65, 255, 256, 257, 1023, 4096, 1,  0};
  std::size_t windows{};
  for (int mode = 0; mode < 4; ++mode) {
    for (const auto n : lengths) {
      queued.count = 0;
      for (std::size_t i = 0; i < n; ++i) {
        const auto locate = static_cast<std::uint16_t>(mode == 0   ? 65535
                                                       : mode == 1 ? rng() % 3
                                                       : mode == 2 ? i % FF_DEPTH
                                                                   : rng());
        const auto tag = "ECP"[rng() % 3];
        const auto ns = rng() & 0xffffffffffffULL;
        const auto shares = static_cast<std::uint32_t>(rng());
        const auto id = rng();
        direct.match(tag, locate, ns, shares, id);
        queued.match(tag, locate, ns, shares, id);
      }
      if (queued.count != n)
        throw std::runtime_error("Incorrect callback count before drain");
      queued.finish();
      const auto expected = direct.digest();
      if (queued.count != n || queued.digest() != expected)
        throw std::runtime_error("Incorrect activity or count after drain");
      queued.finish();
      if (queued.count != n || queued.digest() != expected)
        throw std::runtime_error("Second drain changed completed window");
      ++windows;
    }
  }
  std::cout << windows << " FIFO windows passed\n";
}
