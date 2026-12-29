#pragma once

#include <feedforge/profile/portable_checked.hpp>

#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace tick {
template <class T> inline std::uint64_t big(const std::byte* src) noexcept {
  T word;
  std::memcpy(&word, src, sizeof(word));
  static_assert(std::endian::native == std::endian::little ||
                std::endian::native == std::endian::big);
  if constexpr (std::endian::native == std::endian::little)
    word = std::byteswap(word);
  return word;
}

enum class Reader { stock, split42, split24, overlap44 };

template <Reader R> inline std::uint64_t read(const std::byte* p) noexcept {
  if constexpr (R == Reader::stock)
    return feedforge::profile::portable_checked::load_unsigned<6>(p);
  if constexpr (R == Reader::split42)
    return (big<std::uint32_t>(p) << 16) | big<std::uint16_t>(p + 4);
  if constexpr (R == Reader::split24)
    return (big<std::uint16_t>(p) << 32) | big<std::uint32_t>(p + 2);
  // Duplicated bits 16..31 agree. Both loads are inside [p,p+6).
  return (big<std::uint32_t>(p) << 16) | big<std::uint32_t>(p + 2);
}

#ifdef READER
struct Implementation {
  static constexpr std::string_view variant_id = "research.timestamp";
  template <std::size_t N> static std::uint64_t load_unsigned(const std::byte* p) noexcept {
    if constexpr (N == 6)
      return read<Reader::READER>(p);
    else
      return feedforge::profile::portable_checked::load_unsigned<N>(p);
  }
};
#endif
} // namespace tick
