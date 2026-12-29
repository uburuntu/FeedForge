#include "skip.hpp"
#include "wide.hpp"

#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <vector>

using Wire = std::vector<std::byte>;
using Status = feedforge::replay_status;

struct Sink {
  unsigned events{};
  template <class Event> feedforge::flow operator()(const Event& e) noexcept {
    if (Event::source_discriminator != std::byte{'E'} || e.stock_locate.value != 0x1234)
      std::abort();
    ++events;
    return feedforge::flow::continue_;
  }
};

void require(bool value) {
  if (!value)
    throw std::runtime_error("policy mismatch");
}

void append(Wire& data, unsigned tag, unsigned size) {
  data.push_back(std::byte(size >> 8));
  data.push_back(std::byte(size & 255));
  if (size) {
    const auto at = data.size();
    data.resize(at + size);
    data[at] = std::byte(tag);
    if (tag == 'E') {
      data[at + 1] = std::byte{0x12};
      data[at + 2] = std::byte{0x34};
    }
  }
}

template <class Replay> void test(Replay replay, bool extended) {
  Wire data;
  append(data, 'A', 36);
  append(data, 0, 1);
  append(data, 'E', 31);
  append(data, 255, 292);
  append(data, '?', 255);
  if (extended) {
    append(data, 'a', 1);
    append(data, 'b', 255);
    append(data, 'c', 256);
    append(data, 'd', 292);
    append(data, 'e', 65535);
  }
  append(data, 'D', 19);
  const unsigned skipped = extended ? 7 : 2;
  const auto prefix = data.size();
  auto run = [&](Status status, unsigned frames) {
    Sink sink{};
    const auto r = replay(data, sink);
    require(r.status == status && r.frames_seen == frames && r.events_emitted == 1 &&
            sink.events == 1 && r.known_messages_skipped == skipped &&
            r.unknown_messages_skipped == 3);
    return r;
  };
  append(data, 0, 0);
  require(run(Status::complete, skipped + 4).bytes_consumed == data.size());

  auto wrong = [&](unsigned tag, unsigned expected, unsigned actual) {
    data.resize(prefix);
    append(data, tag, actual);
    const auto consumed = data.size();
    // Keep enough input for the guarded loop even on a short alias.
    append(data, 'E', 31);
    append(data, '?', 512);
    const auto r = run(Status::decode_error, skipped + 5);
    const auto& e = r.decode_error;
    require(r.bytes_consumed == consumed && r.error_offset == prefix + 2 &&
            e.status == feedforge::decode_status::invalid_message_size &&
            e.message_type == std::byte(tag) && e.expected_size == expected &&
            e.actual_size == actual);
  };
  wrong('A', 36, 292);
  wrong('E', 31, 287);
  if (extended) {
    wrong('a', 1, 257);
    wrong('b', 255, 65535);
    wrong('c', 256, 255);
    wrong('d', 292, 36);
    wrong('e', 65535, 255);
  }

  data.resize(prefix);
  append(data, '?', 65535);
  data.pop_back();
  const auto r = run(Status::framing_error, skipped + 4);
  require(r.bytes_consumed == prefix && r.error_offset == prefix &&
          r.framing_error == feedforge::framing_errc::truncated_payload);
}

int main() {
  test(study::itch50_matches::replay_binary_file<Sink>, false);
  test(study::wide_matches::replay_binary_file<Sink>, true);
  std::cout << "policy checks passed\n";
}
