#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <iterator>
#include <span>
#include <string>
#include <string_view>
#include <vector>

using Bytes = std::span<const std::byte>;

// Every adapter uses the same field mapping for the byte-exact reference and
// the timed observer. Indices are positions within the projected event.
struct Trace {
  std::size_t count{};
  std::size_t delivered{}; // The eager parser exposes no frame count.
  std::string unknown;
  bool valid{true};

#ifdef ITCH_TIMED
  std::array<std::uint64_t, 4> words{};

  void put(unsigned index, std::uint64_t value, unsigned) {
    auto& lane = words[index % 4];
    lane = std::rotl(lane, 13) + value + 1;
  }

  template <class UInt> void text(unsigned index, std::string_view view) {
    // The fixed widths are checked in the separate exact-trace build.
    UInt value;
    std::memcpy(&value, view.data(), sizeof(value));
    if constexpr (std::endian::native == std::endian::little)
      value = std::byteswap(value);
    put(index, value, sizeof(value));
  }
#else
  std::vector<char> bytes;
  void put(unsigned, std::uint64_t value, unsigned width) {
    for (unsigned i = width; i != 0; --i)
      bytes.push_back(static_cast<char>((value >> (8 * (i - 1))) & 255));
    if (width < 8 && (value >> (8 * width)) != 0)
      valid = false;
  }
  template <class UInt> void text(unsigned, std::string_view view) {
    if (view.size() != sizeof(UInt))
      valid = false;
    bytes.insert(bytes.end(), view.begin(), view.end());
  }
#endif

  void header(char type, std::uint16_t locate, std::uint64_t ns) {
    ++count;
    put(0, static_cast<unsigned char>(type), 1);
    put(1, locate, 2);
    put(2, ns, 6);
  }
  void match(char type, std::uint16_t locate, std::uint64_t ns, std::uint32_t shares,
             std::uint64_t id) {
    header(type, locate, ns);
    put(3, shares, 4);
    put(4, id, 8);
  }
  void begin(char type, std::uint16_t locate, std::uint64_t ns, std::uint64_t ref) {
    header(type, locate, ns);
    put(3, ref, 8);
  }
  void details(char side, std::uint32_t shares, std::string_view symbol, std::uint64_t price) {
    put(4, static_cast<unsigned char>(side), 1);
    put(5, shares, 4);
    text<std::uint64_t>(6, symbol);
    put(7, price, 4);
  }
  void execution(std::uint32_t shares, std::uint64_t id) {
    put(4, shares, 4);
    put(5, id, 8);
  }
  void priced(char printable, std::uint64_t price) {
    put(6, static_cast<unsigned char>(printable), 1);
    put(7, price, 4);
  }
  void replace(std::uint64_t next, std::uint32_t shares, std::uint64_t price) {
    put(4, next, 8);
    put(5, shares, 4);
    put(6, price, 4);
  }
};
