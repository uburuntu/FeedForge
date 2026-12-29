// Exercise the generated API with an immovable sink that can only be called
// through an lvalue. Each callback has a different, order-dependent effect.
#include <itch50_matches.hpp>

#include <array>
#include <concepts>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <span>

namespace {
namespace ff = study::itch50_matches;
using Flow = feedforge::flow;

struct Ledger {
  explicit Ledger(char tag) : stop(tag) {}
  Ledger(const Ledger&) = delete;
  Ledger& operator=(const Ledger&) = delete;

  char stop;
  std::uint64_t value{};
  ff::trade retained{};

  Flow operator()(const ff::execution& e) & noexcept {
    value += e.executed_shares.value;
    return stop == 'E' ? Flow::stop : Flow::continue_;
  }
  Flow operator()(const ff::priced_execution& e) & noexcept {
    value *= e.match_number.value;
    return stop == 'C' ? Flow::stop : Flow::continue_;
  }
  Flow operator()(const ff::trade& e) & noexcept {
    retained = e;
    value -= e.shares.value;
    return stop == 'P' ? Flow::stop : Flow::continue_;
  }
  template <class Event> Flow operator()(const Event&&) & = delete;
};

template <class Sink>
concept Replays = requires(Sink& sink, std::span<const std::byte> data) {
  { ff::replay_binary_file(data, sink) } noexcept -> std::same_as<feedforge::replay_summary>;
};

struct Throwing {
  Flow operator()(const ff::execution&) & noexcept;
  Flow operator()(const ff::priced_execution&) &;
  Flow operator()(const ff::trade&) & noexcept;
};
struct TemporaryOnly {
  template <class Event> Flow operator()(const Event&) && noexcept;
};

static_assert(Replays<Ledger>);
static_assert(!Replays<Throwing>);
static_assert(!Replays<TemporaryOnly>);
} // namespace

int main() {
  struct Case {
    char stop;
    std::size_t consumed;
    std::size_t events;
    unsigned value;
  };
  for (auto test :
       {Case{'E', 33, 1, 7}, Case{'C', 71, 2, 35}, Case{'P', 117, 3, 27}, Case{0, 423, 3, 27}}) {
    std::array<std::byte, 423> wire{};
    wire[1] = std::byte{31};
    wire[2] = std::byte{'E'};
    wire[2 + 22] = std::byte{7};
    wire[34] = std::byte{36};
    wire[35] = std::byte{'C'};
    wire[35 + 30] = std::byte{5};
    wire[72] = std::byte{44};
    wire[73] = std::byte{'P'};
    wire[73 + 23] = std::byte{8};
    // Eight A frames before the end marker leave room for the fast loop.
    for (unsigned i = 117; i < 421; i += 38) {
      wire[i + 1] = std::byte{36};
      wire[i + 2] = std::byte{'A'};
    }
    Ledger sink{test.stop};
    const auto r = ff::replay_binary_file(wire, sink);
    wire.fill(std::byte{});
    const auto status =
        test.stop ? feedforge::replay_status::stopped : feedforge::replay_status::complete;
    if (r.status != status || r.bytes_consumed != test.consumed ||
        r.events_emitted != test.events || r.known_messages_skipped != (test.stop ? 0U : 8U) ||
        sink.value != test.value || sink.retained.shares.value != (test.events == 3 ? 8U : 0U))
      return 1;
  }
  std::cout << "4 sink checks passed\n";
}
