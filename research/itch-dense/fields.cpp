// Construct wire bytes from independent numeric values. Neither decode_one
// nor the shared benchmark observer participates in this oracle.
#include <itch50_matches.hpp>

#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <span>
#include <stdexcept>
#include <string_view>

namespace {
namespace ff = study::itch50_matches;
using Status = feedforge::replay_status;
using Flow = feedforge::flow;
using Wire = std::span<std::byte>;

struct Values {
  char tag;
  std::uint16_t locate;
  std::uint64_t timestamp;
  std::uint32_t shares;
  std::uint64_t match;
  bool operator==(const Values&) const = default;
};

constexpr std::uint64_t max_time = 0xffff'ffff'ffffULL;
constexpr std::string_view tags = "ECP";

struct Sink {
  std::span<const Values> expected;
  bool stop;
  std::size_t count{};
  bool good{true};

  Flow accept(const Values& actual) noexcept {
    if (count >= expected.size() || actual != expected[count])
      good = false;
    ++count;
    return stop && count == expected.size() ? Flow::stop : Flow::continue_;
  }

  Flow operator()(const ff::execution& e) noexcept {
    return accept({'E', e.stock_locate.value, e.timestamp.value, e.executed_shares.value,
                   e.match_number.value});
  }
  Flow operator()(const ff::priced_execution& e) noexcept {
    return accept({'C', e.stock_locate.value, e.timestamp.value, e.executed_shares.value,
                   e.match_number.value});
  }
  Flow operator()(const ff::trade& e) noexcept {
    return accept(
        {'P', e.stock_locate.value, e.timestamp.value, e.shares.value, e.match_number.value});
  }
};

std::size_t checks{};

void check(Wire data, std::span<const Values> expected, Status status, std::size_t skipped,
           std::size_t consumed, feedforge::decode_outcome error = {}) {
  ++checks;
  Sink sink{expected, status == Status::stopped};
  const auto result = ff::replay_binary_file(data, sink);
  const auto& fault = result.decode_error;
  const auto offset = error.is_error() ? consumed - error.actual_size : 0;
  const auto seen = expected.size() + skipped + error.is_error();
  if (!sink.good || sink.count != expected.size() || result.status != status ||
      result.frames_seen != seen || result.events_emitted != expected.size() ||
      result.known_messages_skipped != skipped || result.unknown_messages_skipped != 0 ||
      result.bytes_consumed != consumed || result.error_offset != offset ||
      result.framing_error != feedforge::framing_errc{} || fault.status != error.status ||
      fault.message_type != error.message_type || fault.expected_size != error.expected_size ||
      fault.actual_size != error.actual_size) {
    std::cerr << "Case " << checks << ", expected events " << expected.size() << ", received "
              << sink.count << '\n';
    throw std::runtime_error("projected value, typed callback or replay summary changed");
  }
}

void put(Wire field, std::uint64_t n) {
  for (std::size_t i = field.size(); i > 0; --i) {
    field[i - 1] = std::byte(n & 0xffU);
    n >>= 8;
  }
  if (n != 0)
    throw std::runtime_error("fixture overflow");
}

constexpr std::uint16_t length(char tag) {
  return tag == 'E' ? 31 : tag == 'P' ? 44 : 36; // C and A
}

std::size_t write(Wire wire, Values v, unsigned salt = 0) {
  const auto n = length(v.tag);
  put(wire.first(2), n);
  auto p = wire.subspan(2, n);
  p[0] = std::byte(v.tag);
  for (unsigned i = 1; i < n; ++i)
    p[i] = std::byte(((i * 37U + 19U) ^ salt) & 255U);
  put(p.subspan(1, 2), v.locate);
  put(p.subspan(5, 6), v.timestamp);
  put(p.subspan(v.tag == 'P' ? 20 : 19, 4), v.shares);
  put(p.subspan(v.tag == 'P' ? 36 : 23, 8), v.match);
  return 2U + n;
}

// bit == 160 exercises the uniform all-zero or all-one value.
Values pattern(char tag, unsigned bit, bool invert) {
  Values v{tag, 0, 0, 0, 0};
  if (bit < 16)
    v.locate = static_cast<std::uint16_t>(1U << bit);
  else if (bit < 64)
    v.timestamp = 1ULL << (bit - 16);
  else if (bit < 96)
    v.shares = 1U << (bit - 64);
  else if (bit < 160)
    v.match = 1ULL << (bit - 96);
  if (invert) {
    v.locate ^= 0xffffU;
    v.timestamp ^= max_time;
    v.shares ^= 0xffff'ffffU;
    v.match ^= 0xffff'ffff'ffff'ffffULL;
  }
  return v;
}

Values anchor(char tag, unsigned i) {
  return {tag, static_cast<std::uint16_t>(0x8123U + i), 0x89ab'cdef'0123ULL + i, 0x89ab'cdefU + i,
          0xfedc'ba98'7654'3210ULL + i};
}

void walking_bits(Wire wire) {
  for (char tag : tags) {
    // Enough following frames to exercise a bounded hot loop, plus a marker.
    std::array<Values, 9> seq{};
    const auto first = 2U + length(tag);
    std::size_t end = first;
    for (unsigned i = 1; i < seq.size(); ++i) {
      seq[i] = anchor(tags[i % 3], i);
      end += write(wire.subspan(end), seq[i]);
    }
    put(wire.subspan(end, 2), 0);
    auto data = wire.first(end + 2);
    for (unsigned bit = 0; bit <= 160; ++bit)
      for (bool invert : {false, true}) {
        seq[0] = pattern(tag, bit, invert);
        for (unsigned salt : {0U, 255U}) {
          write(wire, seq[0], salt);
          check(data, seq, Status::complete, 0, data.size());
          check(data, std::span{seq}.first(1), Status::stopped, 0, first);
        }
      }
  }
}

void triples(Wire wire) {
  // A and C use identical payload bytes except for the discriminator.
  for (char a : tags)
    for (char b : tags)
      for (char c : tags) {
        std::array seq{anchor(a, 1), anchor(b, 2), anchor(c, 3)};
        std::array<std::size_t, 3> stops{};
        std::size_t end{};
        for (unsigned i = 0; i < 2; ++i)
          end += write(wire.subspan(end), anchor('A', 1));
        for (unsigned i = 0; i < seq.size(); ++i) {
          end += write(wire.subspan(end), seq[i]);
          stops[i] = end;
        }
        for (unsigned i = 0; i < 8; ++i)
          end += write(wire.subspan(end), anchor('A', 3));
        auto data = wire.first(end);
        check(data, seq, Status::incomplete, 10, end);
        for (std::size_t i = 0; i < seq.size(); ++i)
          check(data, std::span{seq}.first(i + 1), Status::stopped, 2, stops[i]);
      }
}

void invalid_sizes(Wire wire) {
  std::array seq{anchor('C', 1)};
  auto start = write(wire, seq[0]);
  for (unsigned i = 0; i < 2; ++i)
    start += write(wire.subspan(start), anchor('A', 1));
  for (char tag : std::string_view{"ECPA"}) {
    const unsigned n = length(tag);
    for (unsigned bad : {1U, n - 1, n + 1, n + 256, n == 31 ? 36U : 31U, n == 44 ? 36U : 44U}) {
      put(wire.subspan(start, 2), bad);
      wire[start + 2] = std::byte(tag);
      const auto consumed = start + 2 + bad;
      // Filler is inside the span, including for the one-byte payload.
      check(wire, seq, Status::decode_error, 2, consumed,
            {feedforge::decode_status::invalid_message_size, std::byte(tag), length(tag), bad});
    }
  }
}
} // namespace

int main() {
  alignas(64) std::array<std::byte, 1024> storage{};
  for (unsigned i = 0; i < 64; ++i) {
    auto wire = Wire{storage}.subspan(i);
    walking_bits(wire);
    triples(wire);
    invalid_sizes(wire);
  }
  std::cout << checks << " field checks passed\n";
}
