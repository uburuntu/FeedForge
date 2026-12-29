// Deterministic replay properties. Compile once per projection and emitter.
// Only the system under test reads generated metadata. The model reads original
// wire bytes, including the prefix that may span several push calls.
#include "itch50_oracle.hpp"
#include "verify.hpp"

#ifdef ITCH_MATCHES
#include <itch50_matches.hpp>
namespace ff = study::itch50_matches;
constexpr std::string_view selected = "ECP";
#else
#include <feedforge/generated/nasdaq/itch50_order_events.hpp>
namespace ff = feedforge::generated::nasdaq::itch50_order_events;
constexpr std::string_view selected = "AFECXDUP";
#endif

#include <random>
#include <stdexcept>

namespace ref = feedforge_reference::itch50;
using Summary = feedforge::replay_summary;
using Status = feedforge::replay_status;
using Error = feedforge::framing_errc;
using View = std::string_view;

Bytes bytes(View s) { return std::as_bytes(std::span{s.data(), s.size()}); }

std::string frame(View payload) {
  if (payload.size() > 65535)
    throw std::length_error("BinaryFILE frame too large");
  std::string result{static_cast<char>(payload.size() >> 8), static_cast<char>(payload.size())};
  if (!payload.empty())
    result.append(payload);
  return result;
}

// Serialize decoded values with the same exact-width writer as peer preflight.
// Every field is compared, including padded text, independent of struct layout.
struct Sink {
  std::size_t stop;
  Trace out{};

  template <class Event> feedforge::flow operator()(const Event& e) noexcept {
    constexpr char tag = static_cast<char>(Event::source_discriminator);
    out.header(tag, e.stock_locate.value, e.timestamp.value);
    if constexpr (requires { e.order_reference_number; })
      out.put(3, e.order_reference_number.value, 8);
    if constexpr (tag == 'U') {
      out.put(3, e.original_order_reference_number.value, 8);
      out.replace(e.new_order_reference_number.value, e.shares.value, e.price.raw);
    } else if constexpr (requires { e.stock; }) {
      out.details(e.buy_sell_indicator.raw[0], e.shares.value, {e.stock.raw.data(), 8},
                  e.price.raw);
      if constexpr (tag == 'F')
        out.text<std::uint32_t>(8, {e.attribution.raw.data(), 4});
    } else if constexpr (tag == 'P') {
      out.put(3, e.shares.value, 4);
    } else if constexpr (tag == 'E' || tag == 'C') {
      out.put(4, e.executed_shares.value, 4);
    } else if constexpr (tag == 'X') {
      out.put(4, e.cancelled_shares.value, 4);
    }
    if constexpr (requires { e.match_number; })
      out.put(5, e.match_number.value, 8);
    if constexpr (requires { e.printable; })
      out.priced(e.printable.raw[0], e.execution_price.raw);
    return out.count == stop ? feedforge::flow::stop : feedforge::flow::continue_;
  }
};

// Advance from the last committed boundary using the entire available prefix.
// No state is needed for a partial frame, unlike the implementation under test.
struct Model {
  std::size_t stop;
  std::size_t capacity;
  Summary result{Status::incomplete};
  std::string events{};
  bool marker{};

  void error(Error reason) {
    result.status = Status::framing_error;
    result.framing_error = reason;
    result.error_offset = result.bytes_consumed;
  }

  void advance(View input, bool final) {
    if (result.status != Status::incomplete)
      return;
    while (result.bytes_consumed < input.size()) {
      if (marker)
        return error(Error::trailing_data_after_end_marker);
      const auto rest = input.substr(result.bytes_consumed);
      if (rest.size() < 2) {
        if (final)
          error(Error::truncated_length_prefix);
        return;
      }
      const auto size = ref::read_unsigned(bytes(rest), 0, 2).value;
      if (size > capacity)
        return error(Error::insufficient_scratch);
      if (rest.size() - 2 < size) {
        if (final)
          error(Error::truncated_payload);
        return;
      }
      result.bytes_consumed += 2 + size;
      if (!size) {
        marker = true;
        continue;
      }

      ++result.frames_seen;
      const auto payload = rest.substr(2, size);
      const auto d = ref::classify(bytes(payload));
      if (d.status != ref::decode_status::emitted) {
        result.status = Status::decode_error;
        result.error_offset = result.bytes_consumed - size;
        result.decode_error = {d.expected_size ? feedforge::decode_status::invalid_message_size
                                               : feedforge::decode_status::unknown_message_type,
                               d.message_type, d.expected_size, d.actual_size};
        return;
      }
      if (selected.find(payload.front()) == View::npos) {
        ++result.known_messages_skipped;
        continue;
      }
      // Drop the tracking number. E/C carry quantity and match consecutively.
      events.append(payload.substr(0, 3));
#ifdef ITCH_MATCHES
      events.append(payload.substr(5, 6));
      if (payload.front() == 'P') {
        events.append(payload.substr(20, 4));
        events.append(payload.substr(36, 8));
      } else {
        events.append(payload.substr(19, 12));
      }
#else
      events.append(payload.substr(5));
#endif
      if (++result.events_emitted == stop) {
        result.status = Status::stopped;
        return;
      }
    }
    if (final && marker)
      result.status = Status::complete;
  }
};

// Compare every member, including defaulted error fields. Never read padding.
auto fields(const Summary& r) {
  const auto& d = r.decode_error;
  return std::array<std::uint64_t, 12>{static_cast<unsigned>(r.status),
                                       r.frames_seen,
                                       r.events_emitted,
                                       r.known_messages_skipped,
                                       r.unknown_messages_skipped,
                                       r.bytes_consumed,
                                       r.error_offset,
                                       static_cast<unsigned>(r.framing_error),
                                       static_cast<unsigned>(d.status),
                                       std::to_integer<unsigned>(d.message_type),
                                       d.expected_size,
                                       d.actual_size};
}

void verify(const Model& expected, const Summary& actual, const Sink& sink, View stage,
            std::size_t offset) {
  if (fields(expected.result) == fields(actual) && sink.out.valid &&
      sink.out.count == actual.events_emitted &&
      std::ranges::equal(expected.events, sink.out.bytes))
    return;
  std::cerr << stage << " at " << offset << " bytes, stop " << expected.stop << ", scratch "
            << expected.capacity << "\nexpected:";
  for (auto n : fields(expected.result))
    std::cerr << ' ' << n;
  std::cerr << "\nobserved:";
  for (auto n : fields(actual))
    std::cerr << ' ' << n;
  const auto mismatch = std::ranges::mismatch(expected.events, sink.out.bytes);
  std::cerr << "\ncallback bytes (expected/observed): " << expected.events.size() << '/'
            << sink.out.bytes.size()
            << ", common prefix: " << mismatch.in1 - expected.events.begin() << '\n';
  throw std::runtime_error("replay summary or callback bytes differ from model");
}

// Keep binary data in the subprocess pipe only. Include summaries and exact
// callback bytes from both APIs for the independent comparison against switch.
void record(const Summary& result, const Sink& sink) {
  std::cout << "case ";
  for (auto value : fields(result))
    std::cout << value << ' ';
  std::cout << sink.out.bytes.size() << '\n';
  if (!sink.out.bytes.empty())
    std::cout.write(sink.out.bytes.data(), static_cast<std::streamsize>(sink.out.bytes.size()));
}

struct Suite {
  std::array<std::string, 256> payloads;
  std::size_t cases{}, partitions{}, pushes{};
  std::mt19937 splits{0x53504c54U};
  static constexpr std::size_t maximum = 65535;

  Suite() {
    for (const auto& layout : ref::message_layouts) {
      auto& data = payloads[std::to_integer<unsigned>(layout.discriminator)];
      data.resize(layout.size);
      if (!std::cin.read(data.data(), layout.size) || bytes(data).front() != layout.discriminator)
        throw std::runtime_error("fixture differs from the independent ITCH layout");
    }
    if (std::cin.peek() != std::char_traits<char>::eof())
      throw std::runtime_error("unexpected extra fixture bytes");
  }

  void stream(View input, std::size_t stop, std::size_t capacity, auto next_width) {
    ++partitions;
    std::array<std::byte, maximum> scratch;
    Sink sink{stop};
    ff::chunked_replayer<Sink> replay{std::span{scratch}.first(capacity), sink};
    Model model{stop, capacity};
    std::string transient{input};
    std::size_t pos{};
    auto step = [&](Bytes chunk) {
      ++pushes;
      const auto returned = replay.push(chunk);
      verify(model, returned, sink, "push", pos);
      verify(model, replay.summary(), sink, "summary", pos);
    };
    verify(model, replay.summary(), sink, "initial", pos);
    step({});
    while (pos != input.size()) {
      const auto n = std::min(input.size() - pos, next_width(pos));
      auto current = std::span{transient}.subspan(pos, n);
      pos += n;
      model.advance(input.substr(0, pos), false);
      step(std::as_bytes(current));
      // Force partial payloads and split prefixes to outlive the caller's data.
      std::ranges::fill(current, '\0');
      step({});
    }
    model.advance(input, true);
    const auto result = replay.finish();
    verify(model, result, sink, "finish", pos);
    record(result, sink);
    // Even an incomplete finish is sticky. Offer another valid selected event.
    const auto extra = frame(payloads['E']);
    step(bytes(extra));
    verify(model, replay.finish(), sink, "second finish", pos);
  }

  void test(View input, std::size_t stop = 0, bool all_cuts = false) {
    ++cases;
    Model model{stop, maximum};
    model.advance(input, true);
    Sink sink{stop};
    std::string data{input};
    const auto result = ff::replay_binary_file(bytes(data), sink);
    verify(model, result, sink, "one-shot", input.size());
    if (data != input)
      throw std::runtime_error("replay mutated its input");
    record(result, sink);

    stream(input, stop, maximum, [](auto) { return maximum + 2; });
    stream(input, stop, maximum, [](auto) { return std::size_t{1}; });
    stream(input, stop, maximum, [&](auto) { return std::size_t{1} + splits() % 47; });
    if (all_cuts) {
      for (std::size_t cut = 1; cut < input.size(); ++cut)
        stream(input, stop, maximum, [cut](auto pos) { return pos == 0 ? cut : maximum; });
    }
  }

  void run() {
    std::string session;
    for (const auto& layout : ref::message_layouts)
      session += frame(payloads[std::to_integer<unsigned>(layout.discriminator)]);
    const auto end = frame({});
    session += end;
    // Every truncation, every two-part split, and every possible callback stop.
    for (std::size_t n = 0; n < session.size(); ++n)
      test(View{session}.substr(0, n));
    test(session, 0, true);
    for (std::size_t stop = 1; stop <= selected.size() + 1; ++stop)
      test(session, stop);
    test(end);
    test(end + end, 0, true);
    test(session + frame(payloads['E']), 0, true);

    const auto lead = frame(payloads['S']) + frame(payloads['E']);
    const auto tail = frame(payloads['C']) + end;
    for (unsigned tag = 0; tag < payloads.size(); ++tag) {
      const auto& p = payloads[tag];
      if (p.empty()) {
        test(lead + frame(std::string(1, static_cast<char>(tag))) + tail);
        continue;
      }
      // Cover both selected and skipped bad lengths. A prior stop must win.
      for (const auto& bad : {p.substr(0, p.size() - 1), p + "!"}) {
        const auto input = lead + frame(bad) + tail;
        test(input);
        test(input, 1);
      }
      // Exercise a rejected prefix at a nonzero offset and the exact capacity.
      const auto input = frame(payloads['S']) + frame(p) + end;
      for (auto capacity : {p.size() - 1, p.size()})
        stream(input, 0, capacity, [](auto) { return std::size_t{1}; });
    }
    stream(end, 0, 0, [](auto) { return std::size_t{1}; });
    test(lead + std::string("\xff\xff", 2));
    test(frame(std::string(maximum, 'A')) + tail);

    // Fixed engine and explicit modulus keep generation independent of the STL's
    // distribution implementations. Vary all field bytes but preserve the tag.
    std::mt19937 rng{0x49544348U};
    for (unsigned trial = 0; trial < 192; ++trial) {
      std::string data;
      for (auto remaining = 1 + rng() % 32; remaining; --remaining) {
        const auto& layout = ref::message_layouts[rng() % ref::message_layouts.size()];
        auto payload = payloads[std::to_integer<unsigned>(layout.discriminator)];
        for (std::size_t i = 1; i < payload.size(); ++i)
          payload[i] = static_cast<char>(rng() & 255U);
        data += frame(payload);
      }
      if (trial % 3 == 0)
        data += end;
      if (trial % 3 == 1)
        data.resize(rng() % data.size());
      test(data, rng() % 5);
    }
    std::cout << "\n"
              << cases << " one-shot cases, " << partitions << " chunk schedules, " << pushes
              << " pushes per strategy.\n";
  }
};

int main() {
  Suite suite;
  try {
    suite.run();
    return std::cout ? 0 : 1;
  } catch (const std::exception& e) {
    std::cerr << "case " << suite.cases << ", partition " << suite.partitions << ": " << e.what()
              << '\n';
    return 1;
  }
}
