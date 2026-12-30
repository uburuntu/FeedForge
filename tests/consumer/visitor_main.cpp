#include <feedforge/generated/matches.hpp>

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

struct counting_sink {
  std::uint64_t total{};

  template <class Event> feedforge::flow operator()(const Event& event) noexcept {
    total += event.match_number.value;
    return feedforge::flow::continue_;
  }
};

feedforge::replay_summary TEST_REPLAY(std::span<const std::byte> input, counting_sink& sink) {
  return feedforge::generated::nasdaq::itch50_matches::replay_binary_file(input, sink);
}

int main() {
  // An execution with match number 7 followed by the BinaryFILE end marker.
  std::array<std::byte, 35U> input{};
  input[1] = std::byte{31};
  input[2] = std::byte{'E'};
  input[32] = std::byte{7};
  counting_sink sink;
  const auto result = TEST_REPLAY(input, sink);
  return result.status == feedforge::replay_status::complete && sink.total == 7U ? 0 : 1;
}
