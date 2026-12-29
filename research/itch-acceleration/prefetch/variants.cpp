#include "variants.hpp"

// Retain the prior scan exactly as the baseline, including its field observer.
// Compile this translation unit once for each decoder, assigning separate
// namespaces and SCAN_NAMEs, as in the footprint study.
#include "../../itch-performance/footprint/scan.cpp"

namespace {
template <std::size_t Distance, int Locality>
[[gnu::always_inline]] inline Result hinted(const Slot* slots,
                                            std::span<const std::uint32_t> order) {
  study::itch50_matches::decoder decoder;
  Observer observer;
  for (std::size_t i = 0; i < order.size(); ++i) {
    // Do not even construct an address beyond the end of either array. Each
    // index is in range because the caller permutes exactly [0, slot_count).
    if (order.size() - i > Distance) {
      const auto* future = slots + order[i + Distance];
      if constexpr (Locality < 0) {
        // Force the same look-ahead index read and address calculation but
        // neither load from the slot nor hint. This may alter register pressure.
        __asm__ __volatile__("" : : "r"(future));
      } else {
        __builtin_prefetch(future, 0, Locality);
      }
    }
    const auto& slot = slots[order[i]];
    const auto r = decoder.decode_one(std::span{slot.payload}.first(slot.length), observer);
    if (r.status != feedforge::decode_status::known_unselected_skipped &&
        r.status != feedforge::decode_status::emitted)
      return {0, ~std::size_t{}};
  }
  return observer.result;
}
} // namespace

#define DEFINE_SCAN(base, suffix, distance, locality)                                              \
  Result base##_##suffix(const Slot* slots, std::span<const std::uint32_t> order) {                \
    return hinted<distance, locality>(slots, order);                                               \
  }
PREFETCH_VARIANTS(DEFINE_SCAN, SCAN_NAME)
#undef DEFINE_SCAN
