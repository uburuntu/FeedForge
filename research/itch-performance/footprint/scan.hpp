#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

struct alignas(64) Slot {
  std::uint8_t length;
  std::array<std::byte, 63> payload;
};
static_assert(sizeof(Slot) == 64);

struct Result {
  std::uint64_t word{};
  std::size_t events{};
  bool operator==(const Result&) const = default;
};
using Scan = Result(const Slot*, std::span<const std::uint32_t>);
Scan scan_switch, scan_table;
