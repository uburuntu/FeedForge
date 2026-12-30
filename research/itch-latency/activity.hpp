#pragma once

#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <vector>

// One direct-indexed row per possible stock locate. The three message families
// stay separate because this projection cannot decide what is printable.
struct Activity {
private:
  struct alignas(64) Row {
    std::uint64_t executions{}, executed_shares{};
    std::uint64_t priced{}, priced_shares{};
    std::uint64_t trades{}, traded_shares{};
    std::uint64_t last_ns{}, last_match{};
  };
  static_assert(sizeof(Row) == 64);
  std::vector<Row> rows_;

public:
  explicit Activity(std::size_t slots) {
    if (slots != 65536)
      throw std::invalid_argument("Activity requires the entire 16-bit locate domain");
    rows_.resize(slots);
  }

  void match(char tag, std::uint16_t locate, std::uint64_t ns, std::uint32_t shares,
             std::uint64_t id) noexcept {
    auto& row = rows_[locate];
    switch (tag) {
    case 'E':
      ++row.executions;
      row.executed_shares += shares;
      break;
    case 'C':
      ++row.priced;
      row.priced_shares += shares;
      break;
    case 'P':
      ++row.trades;
      row.traded_shares += shares;
      break;
    default:
      return;
    }
    row.last_ns = ns;
    row.last_match = id;
  }

  // Outside the timed interval. Fold integer values in a fixed order, independent
  // of the host byte order and the object representation.
  [[nodiscard]] std::uint64_t digest() const noexcept {
    std::uint64_t value = 0xcbf29ce484222325ULL;
    const auto add = [&](std::uint64_t word) { value = (value ^ word) * 0x100000001b3ULL; };
    for (const auto& row : rows_) {
      add(row.executions);
      add(row.executed_shares);
      add(row.priced);
      add(row.priced_shares);
      add(row.trades);
      add(row.traded_shares);
      add(row.last_ns);
      add(row.last_match);
    }
    return value;
  }
};
