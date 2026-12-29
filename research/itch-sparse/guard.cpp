// Compare optimized one-shot replay with the public frame-at-a-time APIs.
// The independent ITCH layout also checks every standalone frame decision.
#include "../../tests/reference/itch50_oracle.hpp"

#include <algorithm>
#include <array>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <variant>
#include <vector>

#ifdef ITCH_MATCHES
#include <itch50_matches.hpp>
namespace ff = study::itch50_matches;
using Event = std::variant<ff::execution, ff::priced_execution, ff::trade>;
constexpr std::string_view selected = "ECP";
#else
#include <feedforge/generated/nasdaq/itch50_order_events.hpp>
namespace ff = feedforge::generated::nasdaq::itch50_order_events;
using Event = std::variant<ff::add_order, ff::add_order_mpid, ff::order_executed,
                           ff::order_executed_with_price, ff::trade, ff::order_delete,
                           ff::order_replace, ff::order_cancel>;
constexpr std::string_view selected = "AFECXDUP";
#endif

#ifdef __has_feature
#if __has_feature(address_sanitizer)
#define FF_GUARD_ASAN
#endif
#endif
#if defined(__SANITIZE_ADDRESS__) || defined(FF_GUARD_ASAN)
#include <sanitizer/asan_interface.h>
#endif

namespace ref = feedforge_reference::itch50;
using Status = feedforge::replay_status;
using Summary = feedforge::replay_summary;
using Decode = feedforge::decode_status;
using Frame = feedforge::frame_status;
using Wire = std::span<std::byte>;

struct Sink {
  std::size_t stop;
  std::byte* change;
  std::byte replacement;
  std::vector<Event> events{};

  template <class E> feedforge::flow operator()(const E& e) noexcept {
    events.emplace_back(e);
    if (change && events.size() == 1)
      *change = replacement;
    return events.size() == stop ? feedforge::flow::stop : feedforge::flow::continue_;
  }
};

Summary reference(Wire input, Sink& sink) {
  feedforge::binary_file_cursor cursor{input};
  Summary r{Status::incomplete};
  for (;;) {
    const auto f = cursor.next();
    r.bytes_consumed = cursor.consumed();
    if (f.status != Frame::frame) {
      if (f.status == Frame::error || !cursor.remaining().empty()) {
        r.status = Status::framing_error;
        r.error_offset = r.bytes_consumed;
        r.framing_error = f.status == Frame::error
                              ? f.error
                              : feedforge::framing_errc::trailing_data_after_end_marker;
      } else if (f.status == Frame::complete) {
        r.status = Status::complete;
      }
      return r;
    }

    ++r.frames_seen;
    const auto payload = f.frame.payload;
    const auto wire = ref::classify(payload);
    const bool emit = selected.find(std::to_integer<char>(wire.message_type)) != selected.npos;
    const auto expected = !wire.expected_size                      ? Decode::unknown_message_type
                          : wire.expected_size != wire.actual_size ? Decode::invalid_message_size
                          : !emit                             ? Decode::known_unselected_skipped
                          : sink.stop == r.events_emitted + 1 ? Decode::stopped
                                                              : Decode::emitted;
    const auto d = ff::decoder{}.decode_one(payload, sink);
    if (d.status != expected || d.expected_size != wire.expected_size ||
        d.actual_size != wire.actual_size || d.message_type != wire.message_type)
      throw std::runtime_error("standalone decoder disagrees with ITCH layout");
    if (d.is_error()) {
      r.status = Status::decode_error;
      r.error_offset = f.offset + 2;
      r.decode_error = d;
      return r;
    }
    if (!emit) {
      ++r.known_messages_skipped;
      continue;
    }
    ++r.events_emitted;
    if (d.status == Decode::stopped) {
      r.status = Status::stopped;
      return r;
    }
  }
}

auto fields(const Summary& r) {
  const auto& e = r.decode_error;
  return std::array<std::uint64_t, 12>{static_cast<unsigned>(r.status),
                                       r.frames_seen,
                                       r.events_emitted,
                                       r.known_messages_skipped,
                                       r.unknown_messages_skipped,
                                       r.bytes_consumed,
                                       r.error_offset,
                                       static_cast<unsigned>(r.framing_error),
                                       static_cast<unsigned>(e.status),
                                       std::to_integer<unsigned>(e.message_type),
                                       e.expected_size,
                                       e.actual_size};
}

std::size_t cases{};

void check(Wire input, std::size_t stop = 0, std::byte* change = nullptr,
           std::byte replacement = {}) {
  ++cases;
  const auto before = change ? *change : std::byte{};
  Sink model{stop, change, replacement};
  const auto expected = reference(input, model);
  if (change)
    *change = before;
  Sink actual{stop, change, replacement};
  const auto got = ff::replay_binary_file(input, actual);
  if (change)
    *change = before;
  if (fields(expected) != fields(got) || model.events != actual.events ||
      actual.events.size() != got.events_emitted) {
    std::cerr << "case " << cases << " input bytes " << input.size() << " stop " << stop << '\n';
    for (const auto& result : {expected, got}) {
      for (auto value : fields(result))
        std::cerr << value << ' ';
      std::cerr << '\n';
    }
    throw std::runtime_error("replay summary or ordered callbacks differ");
  }
}

void prefix(Wire input, unsigned size) {
  input[0] = std::byte(size >> 8);
  input[1] = std::byte(size & 255U);
}

void lengths() {
  // Complete and one-byte-short spans for every two-byte prefix. The high
  // byte is significant even if the low byte alone is a valid message size.
  std::array<std::byte, 65537> wire{};
  for (unsigned n = 0; n <= 65535; ++n) {
    prefix(wire, n);
    for (std::byte tag : {ref::octet('A'), ref::octet('E'), ref::octet('S'), std::byte{255}}) {
      wire[2] = tag;
      check(Wire{wire}.first(n + 2));
      check(Wire{wire}.first(n + 1));
    }
  }
  // Cross every tag with all ordinary lengths and their high-byte aliases.
  for (unsigned tag = 0; tag < 256; ++tag) {
    // Repeat on both sides of the fast-loop guard. Short exact allocations
    // alone would never reach the inner loop.
    for (unsigned n = 1; n <= 255; ++n) {
      wire[2] = std::byte(tag);
      prefix(wire, n);
      for (unsigned extent : {256U, 257U, 258U})
        check(Wire{wire}.first(extent));
    }
    for (unsigned n = 1; n <= 64; ++n) {
      auto exact = std::make_unique<std::byte[]>(n + 2);
      Wire data{exact.get(), n + 2};
      prefix(data, n);
      data[2] = std::byte(tag);
      check(data);
      wire[2] = std::byte(tag);
      for (unsigned high : {256U, 65280U}) {
        prefix(wire, high + n);
        check(Wire{wire}.first(high + n + 2));
      }
    }
  }
}

std::size_t append(Wire out, std::size_t pos, char tag) {
  const auto n = ref::find_layout(ref::octet(tag))->size;
  if (pos + 2 + n > out.size())
    throw std::runtime_error("bad fixture length");
  prefix(out.subspan(pos), n);
  out[pos + 2] = ref::octet(tag);
  for (unsigned i = 1; i < n; ++i)
    out[pos + 2 + i] = std::byte((pos * 13 + i * 37) & 255U);
  return pos + 2 + n;
}

void boundaries() {
  // Prefix and payload cuts before and after long runs of skipped records.
  std::array<std::byte, 4096> data{};
  std::size_t end{};
  for (char tag : std::string_view{"SRHYLVWKJhAFECXDUPQBINO"})
    end = append(data, end, tag);
  for (int i = 0; i < 40; ++i)
    end = append(data, end, i % 2 ? 'I' : 'B');
  end = append(data, end, 'E');
  end += 3; // zero marker, then an illegal trailing byte
  for (std::size_t n = 0; n <= end; ++n) {
    auto exact = std::make_unique<std::byte[]>(n);
    std::copy_n(data.data(), n, exact.get());
    check({exact.get(), n});
  }
  alignas(64) std::array<std::byte, 4096 + 64> lines{};
  for (std::size_t offset = 0; offset < 64; ++offset) {
    auto input = Wire{lines}.subspan(offset, end);
    std::copy_n(data.data(), end, input.data());
    // Every possible event-stop position plus out-of-reach stops.
    for (std::size_t stop = 0; stop <= 10; ++stop)
      check(input, stop);
  }
}

void callbacks() {
  std::array<std::byte, 4096> data{};
  const auto next = append(data, 0, 'E');
  const auto last = append(data, next, 'A');
  const auto end = append(data, last, 'P');
  // The callback can change the next tag, field or prefix through a mutable
  // alias. C and A have equal lengths, but only C is selected by matches.
  check(data, 0, &data[next + 2], ref::octet('C'));
  check(data, 0, &data[next + 2], std::byte{255});
  check(data, 0, &data[next + 1], std::byte{});
  check(data, 0, &data[next], std::byte{255});
  check(data, 0, &data[last + 3], std::byte{0x66});
  check(Wire{data}.first(end), 2, &data[next + 2], ref::octet('C'));
}

void terminal() {
  // Poison bytes *inside* the span after the terminal frame. No later data
  // may be inspected on sink stop, decode failure or trailing-marker error.
  std::array<std::byte, 4096> data{};
  for (int count = 0; count <= 32; ++count) {
    std::size_t pos{};
    for (int i = 0; i < count; ++i)
      pos = append(data, pos, 'B');
    for (char tag : std::string_view{"ECPS?"}) {
      [[maybe_unused]] auto tail = append(data, pos, tag == '?' ? 'E' : tag);
      if (tag == '?')
        data[pos + 2] = std::byte{255};
      if (tag == 'S') {
        prefix(Wire{data}.subspan(pos), 0);
        tail = pos + 2;
      }
      if (tag == 'P')
        data[pos + 2] = ref::octet('D'); // always wrong-sized
#ifdef ASAN_POISON_MEMORY_REGION
      ASAN_POISON_MEMORY_REGION(data.data() + tail, data.size() - tail);
#endif
      check(data, 1);
#ifdef ASAN_UNPOISON_MEMORY_REGION
      ASAN_UNPOISON_MEMORY_REGION(data.data() + tail, data.size() - tail);
#endif
    }
  }
}

int main() {
  lengths();
  boundaries();
  callbacks();
  terminal();
  std::cout << cases << " replay checks passed\n";
}
