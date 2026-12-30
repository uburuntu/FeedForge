#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

// A hint only. The decoder always checks the original span, starting at byte zero.
struct Prefix {
  // A 9-bit index and a 7-bit tag identify an exact 16-bit locate.
  // Offset tags by one to reserve zero for an empty slot.
  std::array<std::uint8_t, 512> recent{};
  bool deferred{};

  template <bool Guard> bool choose(std::span<const std::byte> bytes) noexcept {
    if constexpr (Guard) {
      // Hysteresis. Confirm reuse before leaving the buffered path.
      // On the direct path, allow an unfamiliar hot set time to repeat.
      if (deferred)
        return deferred = inspect<3, true>(bytes);
      return deferred = inspect<16, false>(bytes);
    }
    return deferred = inspect<3, false>(bytes);
  }

private:
  template <unsigned probes, bool Confirm> bool inspect(std::span<const std::byte> bytes) noexcept {
    unsigned hits = 0;
    for (unsigned i = 0; i < probes; ++i) {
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
      auto& slot = recent[key & 511];
      const auto value = static_cast<std::uint8_t>((key >> 9) + 1);
      if constexpr (Confirm)
        hits += slot == value;
      else if (slot == value)
        return false;
      slot = value;
      bytes = bytes.subspan(n + 2);
    }
    return hits < 2;
  }
};
