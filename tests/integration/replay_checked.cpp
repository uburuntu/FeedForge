#include "reference/itch50_oracle.hpp"
#include "replay_checks.hpp"

#include <feedforge/generated/matches_inline_visitor.hpp>
#include <feedforge/generated/matches_portable_checked.hpp>
#include <feedforge/generated/matches_replay_checked.hpp>
#include <feedforge/generated/mixed_portable_checked.hpp>
#include <feedforge/generated/mixed_replay_checked.hpp>
#include <feedforge/generated/reordered_inline_visitor.hpp>
#include <feedforge/generated/reordered_portable_checked.hpp>
#include <feedforge/generated/reordered_replay_checked.hpp>

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <vector>

namespace {

namespace oracle = feedforge_reference::itch50;
using bytes = std::span<const std::byte>;
using tape = std::vector<std::byte>;

static_assert(matches_replay_checked::pipeline_metadata::profile_variant_id == "replay_checked.v1");
static_assert(matches_portable_checked::pipeline_metadata::profile_variant_id ==
              "portable_checked.v1");

// Compare every field and its position, without hashing or reading padding.
struct record {
  std::byte tag{};
  std::array<std::uint64_t, 4> fields{};
  friend bool operator==(const record&, const record&) = default;
};

struct trace {
  std::size_t stop_at{};
  std::size_t calls{};
  std::array<record, 16> events{};

  template <class Event> feedforge::flow operator()(const Event& event) noexcept {
    const auto& [first, second, third, fourth] = event;
    FEEDFORGE_CHECK(calls < events.size());
    events[calls++] = {Event::source_discriminator,
                       {first.value, second.value, third.value, fourth.value}};
    return calls == stop_at ? feedforge::flow::stop : feedforge::flow::continue_;
  }

  friend bool operator==(const trace&, const trace&) = default;
};

template <class Sink> struct comparison {
  using replay = feedforge::replay_summary (*)(bytes, Sink&) noexcept;
  replay baseline;
  replay candidate;
};

// Both full and reordered projections can share loads. Exercise each with
// the original visitor and the explicitly inlined one.
template <class Sink>
constexpr std::array comparisons{
    comparison<Sink>{matches_portable_checked::replay_binary_file<Sink>,
                     matches_replay_checked::replay_binary_file<Sink>},
    comparison<Sink>{matches_portable_checked::replay_binary_file<Sink>,
                     matches_inline_visitor::replay_binary_file<Sink>},
    comparison<Sink>{reordered_portable_checked::replay_binary_file<Sink>,
                     reordered_replay_checked::replay_binary_file<Sink>},
    comparison<Sink>{reordered_portable_checked::replay_binary_file<Sink>,
                     reordered_inline_visitor::replay_binary_file<Sink>}};

void compare(bytes input, std::size_t stop_at = 0U) {
  // Place the final available byte against the ASan redzone, even when the
  // caller passes a truncated view of a much longer tape.
  const auto storage = std::make_unique<std::byte[]>(input.size() + 1U);
  std::copy(input.begin(), input.end(), storage.get() + 1U);
  const bytes unaligned{storage.get() + 1U, input.size()};
  const auto check = [&](comparison<trace> pair) {
    trace expected{stop_at};
    trace actual{stop_at};
    const auto reference = pair.baseline(unaligned, expected);
    const auto result = pair.candidate(unaligned, actual);
    feedforge::test::check_replay_summary(result, reference);
    FEEDFORGE_CHECK(actual == expected);
  };
  for (const auto& pair : comparisons<trace>) {
    check(pair);
  }
  // Mixed field types use the ordinary per-event decoder.
  check({mixed_portable_checked::replay_binary_file<trace>,
         mixed_replay_checked::replay_binary_file<trace>});
}

void frame(tape& data, std::byte tag, std::size_t length) {
  data.push_back(static_cast<std::byte>(length >> 8U));
  data.push_back(static_cast<std::byte>(length & 255U));
  data.push_back(tag);
  for (std::size_t i = 1U; i < length; ++i) {
    data.push_back(static_cast<std::byte>((data.size() * 73U + i * 8U) & 255U));
  }
}

// Leave enough input after a probe to take the optimized loop instead of
// testing only the short-tail path.
void skips(tape& data) {
  for (unsigned i = 0U; i < 24U; ++i) {
    frame(data, std::byte{'S'}, 12U);
  }
}

void check_boundaries() {
  tape data;
  for (const auto& layout : oracle::message_layouts) {
    frame(data, layout.discriminator, layout.size);
  }
  // Dense selected events after a long run of known skips.
  skips(data);
  frame(data, std::byte{'E'}, 31U);
  frame(data, std::byte{'C'}, 36U);
  frame(data, std::byte{'P'}, 44U);
  skips(data);
  data.insert(data.end(), {std::byte{}, std::byte{}, std::byte{0xff}});
  for (std::size_t end = 0U; end <= data.size(); ++end) {
    compare(bytes{data}.first(end));
  }
  skips(data); // An end marker with substantial trailing input is still terminal.
  compare(data);
  for (unsigned stop = 1U; stop <= 6U; ++stop) {
    compare(data, stop);
  }
}

// Different work per event, with persistent writes before the stop decision.
struct activity {
  struct row {
    std::uint64_t executed{}, priced{}, traded{}, last_ns{}, sequence{};
    friend bool operator==(const row&, const row&) = default;
  };
  std::size_t stop_at{};
  std::size_t calls{};
  std::array<row, 2> rows{};

  template <class Event> feedforge::flow operator()(const Event& event) noexcept {
    FEEDFORGE_CHECK(event.stock_locate.value < rows.size());
    auto& state = rows[event.stock_locate.value];
    const auto id = event.match_number.value;
    // Field three holds shares or the tracking number for reordered events.
    const auto& [first, second, third, fourth] = event;
    if constexpr (Event::source_discriminator == std::byte{'E'}) {
      state.executed += third.value;
      state.sequence = std::rotl(state.sequence, 13) + id;
    } else if constexpr (Event::source_discriminator == std::byte{'C'}) {
      state.priced += third.value;
      state.sequence = std::rotl(state.sequence ^ id, 19);
    } else {
      state.traded += third.value;
      state.sequence = std::rotl(state.sequence + id, 5);
    }
    state.last_ns = event.timestamp.value;
    return ++calls == stop_at ? feedforge::flow::stop : feedforge::flow::continue_;
  }

  friend bool operator==(const activity&, const activity&) = default;
};

void check_stateful_resume() {
  // Revisit both locates in the fast prefix and in the ordinary short tail.
  tape data;
  skips(data);
  for (unsigned i = 0U; i < 12U; ++i) {
    const auto offset = data.size();
    const auto tag = std::array{std::byte{'E'}, std::byte{'C'}, std::byte{'P'}}[i % 3U];
    frame(data, tag, oracle::find_layout(tag)->size);
    data[offset + 3U] = std::byte{};
    data[offset + 4U] = static_cast<std::byte>(i % 2U);
  }
  for (const auto& [baseline, candidate] : comparisons<activity>) {
    activity uninterrupted;
    const auto full = baseline(data, uninterrupted);
    FEEDFORGE_CHECK(full.status == feedforge::replay_status::incomplete);
    FEEDFORGE_CHECK(uninterrupted.calls == 12U || uninterrupted.calls == 8U);
    for (std::size_t stop = 1U; stop <= uninterrupted.calls; ++stop) {
      activity expected{stop};
      activity actual{stop};
      const auto reference = baseline(data, expected);
      const auto result = candidate(data, actual);
      feedforge::test::check_replay_summary(result, reference);
      FEEDFORGE_CHECK(result.status == feedforge::replay_status::stopped);
      FEEDFORGE_CHECK(actual == expected);
      const auto rest = bytes{data}.subspan(static_cast<std::size_t>(result.bytes_consumed));
      const auto remainder = baseline(rest, expected);
      const auto tail = candidate(rest, actual);
      feedforge::test::check_replay_summary(tail, remainder);
      FEEDFORGE_CHECK(tail.status == feedforge::replay_status::incomplete);
      FEEDFORGE_CHECK(actual == expected);
      FEEDFORGE_CHECK(actual.calls == uninterrupted.calls);
      FEEDFORGE_CHECK(actual.rows == uninterrupted.rows);
    }
  }
}

template <class Baseline, class Candidate> void check_payload(bytes payload) {
  trace expected;
  trace actual;
  const auto reference = Baseline{}.decode_one(payload, expected);
  const auto result = Candidate{}.decode_one(payload, actual);
  feedforge::test::check_decode_outcome(result, reference);
  FEEDFORGE_CHECK(actual == expected);
}

void check_lengths() {
  tape prefix;
  frame(prefix, std::byte{'E'}, 31U);
  frame(prefix, std::byte{'S'}, 12U);
  frame(prefix, std::byte{'S'}, 12U);
  for (unsigned i = 0U; i < 256U; ++i) {
    const auto tag = static_cast<std::byte>(i);
    const auto* layout = oracle::find_layout(tag);
    const unsigned size = layout == nullptr ? 2U : layout->size;
    // Include the right low byte with an incorrect high byte.
    for (const auto length : {size - 1U, size, size + 1U, size + 256U}) {
      auto data = prefix;
      frame(data, tag, length);
      const auto payload = bytes{data}.last(length);
      check_payload<matches_portable_checked::decoder, matches_replay_checked::decoder>(payload);
      check_payload<matches_portable_checked::decoder, matches_inline_visitor::decoder>(payload);
      check_payload<reordered_portable_checked::decoder, reordered_replay_checked::decoder>(
          payload);
      check_payload<reordered_portable_checked::decoder, reordered_inline_visitor::decoder>(
          payload);
      check_payload<mixed_portable_checked::decoder, mixed_replay_checked::decoder>(payload);
      frame(data, std::byte{'P'}, 44U);
      skips(data);
      data.insert(data.end(), {std::byte{}, std::byte{}});
      compare(data);
      compare(data, 1U);
    }
  }
}

} // namespace

int main() {
  check_boundaries();
  check_lengths();
  check_stateful_resume();
}
