// Compare decode_one outcomes across all byte values, including unknown tags,
// and every payload length up to 64 (over the maximum for this schema).
#include <array>
#include <cstddef>
#include <iostream>
#include <span>

#ifdef ITCH_MATCHES
#include "itch50_matches.hpp"
namespace ff = study::itch50_matches;
#else
#include <feedforge/generated/nasdaq/itch50_order_events.hpp>
namespace ff = feedforge::generated::nasdaq::itch50_order_events;
#endif

int main() {
  ff::decoder decoder;
  std::array<std::byte, 64> payload{};
  for (auto flow : {feedforge::flow::continue_, feedforge::flow::stop}) {
    for (unsigned tag = 0; tag < 256; ++tag) {
      payload[0] = static_cast<std::byte>(tag);
      for (std::size_t n = 0; n <= payload.size(); ++n) {
        unsigned calls{};
        auto sink = [&](const auto&) noexcept {
          ++calls;
          return flow;
        };
        const auto r = decoder.decode_one(std::span{payload}.first(n), sink);
        std::cout << static_cast<unsigned>(r.status) << ' '
                  << std::to_integer<unsigned>(r.message_type) << ' ' << r.expected_size << ' '
                  << r.actual_size << ' ' << calls << '\n';
      }
    }
  }
  return std::cout ? 0 : 1;
}
