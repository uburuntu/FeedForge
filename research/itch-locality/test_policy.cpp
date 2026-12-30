#include "updates.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
using Bytes = std::vector<std::byte>;

void check(bool ok, const char* why) {
  if (!ok)
    throw std::runtime_error(why);
}

void append(Bytes& out, unsigned key, char tag) {
  const auto length = tag == 'E' ? 31u : tag == 'C' ? 36u : 44u;
  const auto start = out.size();
  out.resize(start + length + 2);
  out[start + 1] = std::byte(length);
  out[start + 2] = std::byte(tag);
  out[start + 3] = std::byte(key >> 8);
  out[start + 4] = std::byte(key & 255);
}

Bytes burst(unsigned first, unsigned n) {
  Bytes out;
  for (unsigned i = 0; i < n; ++i)
    append(out, first + i, "ECP"[i % 3]);
  return out;
}

template <bool Guard, bool Deferred = false> void truncations() {
  constexpr unsigned budget = Guard && !Deferred ? 16 : 3;
  const auto full = burst(1, budget);
  for (std::size_t n = 0; n < full.size(); ++n) {
    // Allocate exactly n bytes so an out-of-bounds read crosses an ASan red zone.
    const Bytes truncated(full.begin(), full.begin() + n);
    Prefix p;
    p.deferred = Deferred;
    check(!p.choose<Guard>(truncated) && !p.deferred, "short prefix deferred");
    check(!p.recent[budget], "sampled an incomplete frame");
  }
  Prefix p;
  p.deferred = Deferred;
  check(p.choose<Guard>(full) && p.deferred, "exact fit failed");
}

void prefix_cases() {
  truncations<false>();
  truncations<true>();
  truncations<true, true>();
  for (const auto length : {0, 1, 2, 0xffff}) {
    auto bad = burst(1, 64);
    bad[0] = std::byte(length >> 8);
    bad[1] = std::byte(length & 255);
    Prefix p;
    check(!p.choose<false>(bad) && !p.recent[1], "malformed frame trained predictor");
  }
  auto skip = burst(1, 64);
  skip[33 + 2] = std::byte{'A'};
  Prefix p;
  check(!p.choose<false>(skip) && p.recent[1] && !p.recent[2] && !p.recent[3],
        "did not stop at first skip");

  Bytes collision;
  append(collision, 0, 'E');
  append(collision, 512, 'C');
  append(collision, 65535, 'P');
  check(p.choose<false>(collision) && p.recent[0] == 2 && p.recent[511] == 128,
        "slot alias counted as an exact hit");
  check(!p.choose<false>(burst(512, 3)) && p.recent[1] == 1 && !p.deferred,
        "hit did not stop sampling");
  auto duplicate = burst(80, 1);
  append(duplicate, 80, 'P');
  append(duplicate, 81, 'C');
  check(!p.choose<false>(duplicate) && !p.recent[81], "intra-window hit was ignored");

  Prefix guard;
  check(guard.choose<true>(burst(0, 64)) && guard.recent[15] && !guard.recent[16],
        "cold guard should probe 16 frames");
  check(guard.choose<true>(burst(32, 64)) && guard.recent[34] && !guard.recent[35],
        "deferred guard should probe three frames");
  check(guard.choose<true>(burst(15, 64)) && guard.recent[17],
        "one hit should keep guard deferred");
  auto two_hits = burst(0, 2);
  append(two_hits, 55, 'P');
  check(!guard.choose<true>(two_hits) && guard.recent[55],
        "two hits should switch guard to direct and still train on frame three");
  auto late_hit = burst(64, 15);
  append(late_hit, 34, 'C');
  check(!guard.choose<true>(late_hit) && !guard.deferred, "guard missed hit at probe 16");
  check(guard.choose<true>(burst(128, 64)), "guard did not return to deferred mode");
  auto short_run = burst(256, 8);
  short_run[33 + 38 + 2] = std::byte{'A'};
  check(!guard.choose<true>(short_run) && !guard.deferred && !guard.recent[258],
        "guard ignored a skipped frame in a deferred burst");
}

template <Path P> void window(State& state, Activity& reference, std::size_t n) {
  Sink<P> sink{state};
  const auto before = state.activity.count;
  constexpr std::array<std::uint16_t, 6> keys{65535, 0, 65535, 512, 0, 0};
  for (std::size_t i = 0; i < n; ++i) {
    const auto key = keys[i % keys.size()];
    const auto tag = "ECP"[(before + i) % 3];
    const auto shares = static_cast<std::uint32_t>(0xffffffffu - i);
    const auto ns = (std::uint64_t{1} << 48) - 1 - i;
    const auto id = UINT64_MAX - before - i;
    reference.match(tag, key, ns, shares, id);
    sink.match(tag, key, ns, shares, id);
  }
  check(state.activity.count == before + n, "incorrect event count before finish");
  const auto expected = reference.digest();
  for (int drain = 0; drain < 2; ++drain) {
    sink.finish();
    check(state.activity.count == before + n && state.activity.digest() == expected,
          "incorrect or repeated deferred update");
  }
}

void transitions() {
  State state;
  Activity reference(65536);
  // Carry the same rows and counts across all six directed transitions.
  for (const auto n : {0, 1, 15, 16, 17, 63, 64, 65, 129, 4097}) {
    window<Path::direct>(state, reference, n);
    window<Path::hint16>(state, reference, n);
    window<Path::stage>(state, reference, n);
    window<Path::direct>(state, reference, n);
    window<Path::stage>(state, reference, n);
    window<Path::hint16>(state, reference, n);
  }
}
} // namespace

int main() {
  prefix_cases();
  transitions();
  std::cout << "Prefix checks and 60 shared-state windows passed\n";
}
