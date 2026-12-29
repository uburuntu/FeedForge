#include "scan.hpp"
#include "itch50_matches.hpp"

namespace {
struct Observer {
  Result result{};
  template <class Event> feedforge::flow operator()(const Event& e) noexcept {
    constexpr char tag = static_cast<char>(Event::source_discriminator);
    std::uint64_t quantity{};
    if constexpr (tag == 'P')
      quantity = e.shares.value;
    else
      quantity = e.executed_shares.value;
    const auto token = e.match_number.value ^ e.timestamp.value ^
                       (static_cast<std::uint64_t>(e.stock_locate.value) << 48) ^ (quantity << 8) ^
                       tag;
    result.word = 257 * result.word + token;
    ++result.events;
    return feedforge::flow::continue_;
  }
};
} // namespace

// The two generated headers have the same namespace. Compile one TU per
// strategy, with distinct namespaces and the same table-independent ABI.
Result SCAN_NAME(const Slot* slots, std::span<const std::uint32_t> order) {
  study::itch50_matches::decoder decoder;
  Observer observer;
  for (auto index : order) {
    const auto& slot = slots[index];
    const auto r = decoder.decode_one(std::span{slot.payload}.first(slot.length), observer);
    if (r.status != feedforge::decode_status::known_unselected_skipped &&
        r.status != feedforge::decode_status::emitted)
      return {0, ~std::size_t{}};
  }
  return observer.result;
}
