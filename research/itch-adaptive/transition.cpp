// The included test's main has an implicit return only when used as main.
// Keep that function uncalled. Reuse its standalone oracle and sink checks.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#define main unused_sparse_test_main
#include "../itch-sparse/guard.cpp"
#undef main
#pragma GCC diagnostic pop

namespace {

constexpr std::size_t tile_size = 8192;
constexpr std::size_t phase = 16 * tile_size;

// Both patterns have a 47-byte suffix (S, E) with a callback ending exactly
// at the tile boundary. Its replacements P and H,B move the next prefix by
// one byte either way, including a prefix split across a nominal byte window.
struct Pattern {
  std::string_view tags;
  std::array<unsigned, 3> counts;
};
constexpr Pattern sparse{"SBI", {88, 89, 97}}, dense{"ECP", {67, 69, 72}};

void tile(Wire data, bool hot) {
  const auto pattern = hot ? dense : sparse;
  auto left = pattern.counts;
  std::size_t end{};
  for (unsigned i = 0; i < std::ranges::max(pattern.counts); ++i)
    for (std::size_t t = 0; t < left.size(); ++t)
      if (left[t]) {
        end = append(data, end, pattern.tags[t]);
        --left[t];
      }
  end = append(data, append(data, end, 'S'), 'E');
  if (end != tile_size)
    throw std::runtime_error("tiling drift");
}

void inaccessible(Wire bytes, bool poison) {
#ifdef ASAN_POISON_MEMORY_REGION
  if (poison)
    ASAN_POISON_MEMORY_REGION(bytes.data(), bytes.size());
  else
    ASAN_UNPOISON_MEMORY_REGION(bytes.data(), bytes.size());
#else
  (void)bytes;
  (void)poison;
#endif
}

void terminal_case(Wire data, std::size_t tail, std::size_t stop = 0) {
  inaccessible(data.subspan(tail), true);
  check(data, stop);
  inaccessible(data.subspan(tail), false);
}

struct LateChange {
  Sink sink{0, nullptr, {}};
  Wire future;
  std::size_t when;
  std::size_t offset;
  std::byte replacement;
  bool changed{};

  template <class E> feedforge::flow operator()(const E& e) noexcept {
    const auto result = sink(e);
    if (sink.events.size() == when) {
      inaccessible(future, false);
      future[offset] = replacement;
      changed = true;
    }
    return result;
  }
};

void mutate(Wire data, std::size_t cut, std::size_t when, std::size_t offset, std::byte value) {
  ++cases;
  auto future = data.subspan(cut);
  // Only the suffix can change. Frame-at-a-time replay of the changed
  // bytes gives the same prefix and the required post-callback behavior.
  const auto old = future[offset];
  future[offset] = value;
  Sink model{0, nullptr, {}};
  const auto expected = reference(data, model);
  future[offset] = old;
  LateChange actual{{0, nullptr, {}}, future, when, offset, value};
  inaccessible(future, true);
  const auto got = ff::replay_binary_file(data, actual);
  inaccessible(future, false);
  future[offset] = old;
  if (!actual.changed || fields(expected) != fields(got) || model.events != actual.sink.events)
    throw std::runtime_error("future read or mutation lost across callback");
}

void edge(Wire data, std::size_t pos, std::size_t next_event) {
  // Exercise a selected E, skipped I and the 257-byte skip-loop threshold.
  auto end = append(data, pos, 'E');
  for (unsigned i = 0; i < 6; ++i)
    end = append(data, end, 'I');
  for (unsigned extent : {0U, 1U, 2U, 3U, 32U, 33U, 34U, 84U, 85U, 255U, 256U, 257U, 258U}) {
    auto exact = std::make_unique<std::byte[]>(pos + extent);
    std::copy_n(data.data(), pos + extent, exact.get());
    check({exact.get(), pos + extent});
  }
  terminal_case(data, pos + 33, next_event);
  auto f = data.subspan(pos);
  f[2] = std::byte{255};
  terminal_case(data, pos + 33);
  f[2] = ref::octet('P'); // known selected, wrong length
  terminal_case(data, pos + 33);
  f[2] = ref::octet('B'); // known skipped, wrong length
  terminal_case(data, pos + 33);
  prefix(f, 256 + 19); // same low byte as a valid B
  terminal_case(data, pos + 277);
  prefix(f, 0);
  check(data.first(pos + 2));
  terminal_case(data, pos + 2);
}

void phases(bool first_hot) {
  std::vector<std::byte> bytes(phase * 3 + 512);
  Wire data{bytes};
  for (std::size_t pos = 0; pos < 3 * phase; pos += tile_size)
    tile(data.subspan(pos, tile_size), (pos / phase == 1) != first_hot);
  check(data.first(3 * phase));
  // Go backwards so each test can rewrite the suffix without invalidating
  // an earlier prefix. There are at least 512 writable bytes after each cut.
  for (unsigned n : {48U, 32U, 16U, 8U, 4U, 2U, 1U}) {
    const auto cut = n * tile_size;
    const auto base = cut - 47;
    Sink s{0, nullptr, {}};
    const auto count = reference(data.first(base), s).events_emitted;
    const auto after_add = append(data, cut, 'A');
    auto next = append(data, after_add, 'E');
    for (unsigned i = 0; i < 12; ++i)
      next = append(data, next, 'B');
    prefix(data.subspan(next), 0);
    auto slice = data.first(next + 2);
    mutate(slice, cut, count + 1, 0, std::byte{1});
    mutate(slice, cut, count + 1, 1, std::byte{0});
    mutate(slice, cut, count + 1, 2, std::byte{255});
    mutate(slice, cut, count + 1, 2, ref::octet('C'));
    mutate(slice, cut, count + 1, after_add - cut + 3, std::byte{0x67});

    slice = data.first(cut + 512);
    edge(slice, cut, count + 2);
    edge(slice, append(data, base, 'P'), count + 2);
    edge(slice, append(data, append(data, base, 'H'), 'B'), count + 1);
  }
}

void uninterrupted() {
  std::vector<std::byte> bytes(3 * phase + 512);
  Wire data{bytes};
  std::size_t pos{};
  while (pos < 3 * phase)
    pos = append(data, pos, 'B');
  const auto end = append(data, pos, 'E');
  check(data.first(end + 2));
  terminal_case(data, end, 1);
}

} // namespace

int main() {
  phases(false);
  phases(true);
  uninterrupted();
  std::cout << cases << " transition checks passed\n";
}
