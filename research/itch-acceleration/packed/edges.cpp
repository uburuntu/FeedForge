// ASan puts red zones immediately around each exact-size allocation.
#include "itch50_oracle.hpp"

#ifdef ITCH_MATCHES
#include <itch50_matches.hpp>
namespace ff = study::itch50_matches;
constexpr std::string_view selected = "ECP";
#else
#include <feedforge/generated/nasdaq/itch50_order_events.hpp>
namespace ff = feedforge::generated::nasdaq::itch50_order_events;
constexpr std::string_view selected = "AFECXDUP";
#endif

#include <memory>
#include <stdexcept>

namespace ref = feedforge_reference::itch50;
using Status = feedforge::decode_status;

struct Sink {
  std::span<const std::byte> wire{};
  unsigned count{};
  bool valid{true};

  template <class Event> feedforge::flow operator()(const Event& event) noexcept {
    ++count;
    if (!wire.empty()) {
      valid &= event.stock_locate.value == ref::read_unsigned(wire, 1, 2).value;
      valid &= event.timestamp.value == ref::read_unsigned(wire, 5, 6).value;
      if constexpr (requires { event.order_reference_number; })
        valid &= event.order_reference_number.value == ref::read_unsigned(wire, 11, 8).value;
      if constexpr (requires { event.original_order_reference_number; })
        valid &=
            event.original_order_reference_number.value == ref::read_unsigned(wire, 11, 8).value;
    }
    return feedforge::flow::continue_;
  }
};

void payload(std::span<std::byte> wire, const ref::message_layout& layout, unsigned seed) {
  for (std::size_t i = 0; i < wire.size(); ++i)
    wire[i] = std::byte((seed + 113 * i) & 255U);
  if (!wire.empty())
    wire[0] = layout.discriminator;
  Sink sink{wire};
  auto result = ff::decoder{}.decode_one(wire, sink);
  const bool included = selected.find(std::to_integer<char>(layout.discriminator)) != selected.npos;
  const auto expected = wire.empty()                 ? Status::empty_payload
                        : wire.size() != layout.size ? Status::invalid_message_size
                        : included                   ? Status::emitted
                                                     : Status::known_unselected_skipped;
  if (result.status != expected || !sink.valid ||
      sink.count != unsigned(expected == Status::emitted))
    throw std::runtime_error("payload edge mismatch");
}

void prefetch_boundary(std::size_t length, unsigned d, unsigned x, unsigned e, unsigned a) {
  auto data = std::make_unique<std::byte[]>(length);
  std::size_t pos{};
  auto append = [&](char tag, unsigned count) {
    const auto size = ref::find_layout(ref::octet(tag))->size;
    while (count--) {
      if (pos + 2U + size > length)
        throw std::runtime_error("bad frame count");
      data[pos + 1] = std::byte(size);
      data[pos + 2] = ref::octet(tag);
      pos += 2 + size;
    }
  };
  append('D', d);
  append('X', x);
  append('E', e);
  append('A', a);
  Sink sink;
  auto r = ff::replay_binary_file({data.get(), length}, sink);
  if (pos != length || r.bytes_consumed != length || r.frames_seen != d + x + e + a ||
      r.status != feedforge::replay_status::incomplete ||
      r.events_emitted != (selected.size() == 3 ? e : d + x + e + a))
    throw std::runtime_error("prefetch boundary mismatch");
}

int main() {
  alignas(64) std::array<std::byte, 64 + ref::maximum_message_size> lines{};
  for (const auto& layout : ref::message_layouts) {
    for (unsigned n = 0; n <= 64; ++n) {
      auto exact = std::make_unique<std::byte[]>(n);
      payload({exact.get(), n}, layout, n);
    }
    for (unsigned offset = 0; offset < 64; ++offset)
      payload({lines.data() + offset, layout.size}, layout, offset);
  }
  prefetch_boundary(511, 20, 1, 2, 0);
  prefetch_boundary(512, 22, 2, 0, 0);
  prefetch_boundary(513, 19, 0, 0, 3);
}
