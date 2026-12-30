#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <type_traits>

// Keep single-use keys from evicting *all* evidence of repeated visits.
// Only a hit in the ordinary table can refresh the protected table.
template <bool Protect> struct Retained {
  using Tags = std::array<std::uint8_t, 512>;
  struct Empty {};
  Tags recent{};
  [[no_unique_address]] std::conditional_t<Protect, Tags, Empty> promoted{};
  bool deferred{};

  bool choose(std::span<const std::byte> bytes) noexcept {
    return deferred = deferred ? inspect<true>(bytes) : inspect<false>(bytes);
  }

private:
  template <bool Stage> bool inspect(std::span<const std::byte> bytes) noexcept {
    unsigned hits = 0;
    for (unsigned i = 0; i < (Stage ? 5u : 16u); ++i) {
      if (bytes.size() < 5)
        return false;
      const auto word = [](const std::byte* p) {
        return (std::to_integer<unsigned>(p[0]) << 8) | std::to_integer<unsigned>(p[1]);
      };
      const auto n = word(bytes.data());
      const auto kind = std::to_integer<char>(bytes[2]);
      if (n < 3 || n + 2 > bytes.size() || (kind != 'E' && kind != 'C' && kind != 'P'))
        return false;

      const auto key = word(bytes.data() + 3);
      const auto slot = key & 511;
      const auto tag = static_cast<std::uint8_t>((key >> 9) + 1);
      const bool repeat = recent[slot] == tag;
      recent[slot] = tag;
      bool hit = repeat;
      if constexpr (Protect) {
        if (repeat)
          promoted[slot] = tag;
        if constexpr (Stage)
          hit = repeat || promoted[slot] == tag;
      }

      // A single immediate repeat keeps the direct path cheap. After a miss
      // at position one, require two hits in the rest of the direct prefix.
      if constexpr (!Stage)
        if (i == 0 && hit)
          return false;
      hits += hit;
      if (hits >= 2)
        return false;
      if constexpr (Stage)
        if (i + 1 - hits == 4)
          return true;
      bytes = bytes.subspan(n + 2);
    }
    return true;
  }
};
