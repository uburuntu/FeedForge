#ifndef FEEDFORGE_PROFILE_REPLAY_CHECKED_HPP
#define FEEDFORGE_PROFILE_REPLAY_CHECKED_HPP

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <span>
#include <string_view>
#include <type_traits>

#include <feedforge/flow.hpp>
#include <feedforge/result.hpp>
#include <feedforge/wire/load_big_endian.hpp>

namespace feedforge::profile {

struct replay_checked {
  static constexpr std::string_view variant_id = "replay_checked.v1";

  // No alignment, type-punning or padding assumptions. In particular, a
  // six-byte field at the end of a record never licenses an eight-byte load.
  template <std::size_t Width>
    requires wire::supported_unsigned_width<Width>
  [[nodiscard]] static constexpr std::uint64_t load_unsigned(const std::byte* first) noexcept {
    if constexpr (Width == 6U) {
      return (load_unsigned<4>(first) << 16U) | load_unsigned<2>(first + 4U);
    } else {
#if defined(__GNUC__) || defined(__clang__)
      if (!std::is_constant_evaluated()) {
        if constexpr (Width == 2U || Width == 4U || Width == 8U) {
          using value_type =
              std::conditional_t<Width == 2U, std::uint16_t,
                                 std::conditional_t<Width == 4U, std::uint32_t, std::uint64_t>>;
          value_type v{};
          std::memcpy(&v, first, sizeof v);
          if constexpr (std::endian::native == std::endian::big) {
            return v;
          } else if constexpr (Width == 2U) {
            return __builtin_bswap16(v);
          } else if constexpr (Width == 4U) {
            return __builtin_bswap32(v);
          } else {
            return __builtin_bswap64(v);
          }
        }
      }
#endif
      return wire::load_unsigned<Width>(first);
    }
  }
};

namespace detail {

// The compiler emits these entries only for validated, uniform integer
// projections. Length zero delegates to the ordinary checked decoder.
struct replay_route {
  std::uint8_t length{};
  bool selected{};
  std::array<std::uint8_t, 2> offsets{};
};

template <class Visit>
[[nodiscard]] FEEDFORGE_FORCE_INLINE std::size_t
replay_prefix(std::span<const std::byte> input, const std::array<replay_route, 256>& routes,
              const std::array<std::uint8_t, 256>& skips, replay_summary& summary,
              Visit visit) noexcept {
  // Every iteration has room for the largest short frame, including its
  // prefix. Never advance past a marker, long message or length mismatch.
  constexpr std::size_t window = 2U + 255U;
  if (input.size() < window || input.size() > static_cast<std::size_t>(PTRDIFF_MAX)) {
    return 0U;
  }
  const auto* p = input.data();
  const auto* last = p + (input.size() - window);
  std::size_t frames{}, emitted{};
  while (p <= last) {
    const auto length = std::to_integer<std::uint8_t>(p[1]);
    if (length == 0U || p[0] != std::byte{0}) [[unlikely]] {
      break;
    }
    const auto tag = std::to_integer<std::uint8_t>(p[2]);
    const auto route = routes[tag];
    if (length != route.length) [[unlikely]] {
      break;
    }
    const auto* body = p + 2;
    p += 2U + length;
    ++frames;
    if (!route.selected) {
      // Once a skip is observed, only consult the smaller skip table until
      // the first frame that needs full routing. Selected entries are zero.
      while (p <= last) {
        const auto low = std::to_integer<std::uint8_t>(p[1]);
        if (low == 0U || p[0] != std::byte{0} ||
            low != skips[std::to_integer<std::uint8_t>(p[2])]) {
          break;
        }
        p += 2U + low;
        ++frames;
      }
      continue;
    }
    ++emitted;
    if (visit(tag, body, route) == flow::stop) {
      summary.status = replay_status::stopped;
      summary.bytes_consumed = static_cast<std::size_t>(p - input.data());
      break;
    }
  }
  summary.frames_seen = frames;
  summary.events_emitted = emitted;
  summary.known_messages_skipped = frames - emitted;
  return static_cast<std::size_t>(p - input.data());
}

} // namespace detail
} // namespace feedforge::profile

#endif // FEEDFORGE_PROFILE_REPLAY_CHECKED_HPP
