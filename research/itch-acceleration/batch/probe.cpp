#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cstring>
#include <immintrin.h>
#include <iostream>
#include <itch50_matches.hpp>
#include <stdexcept>
#include <vector>

using U = std::uint64_t;
using B = unsigned char;
constexpr std::size_t width = 31;

struct Event {
  U locate, timestamp, shares, match;
  bool operator==(const Event&) const = default;
};
static_assert(sizeof(Event) == 32);

struct Sink {
  Event* out;
  template <class T> feedforge::flow operator()(const T& e) noexcept {
    if constexpr (T::source_discriminator == std::byte{'E'}) {
      *out = {e.stock_locate.value, e.timestamp.value, e.executed_shares.value,
              e.match_number.value};
      return feedforge::flow::continue_;
    }
    return feedforge::flow::stop;
  }
};

// Shared preconditions: disjoint byte input and initialized Event output.
// Failure invalidates the entire output. No promise on the committed prefix.
inline bool fits(std::size_t bytes, std::size_t cap) {
  return bytes % width == 0 && bytes / width <= cap;
}

extern "C" [[gnu::noinline]] bool generated(const B* p, std::size_t bytes, Event* out,
                                            std::size_t cap) {
  if (!fits(bytes, cap))
    return false;
  for (auto left = bytes; left; left -= width, p += width, ++out) {
    Sink sink{out};
    const auto status = study::itch50_matches::decoder{}
                            .decode_one(std::as_bytes(std::span{p, width}), sink)
                            .status;
    if (status != feedforge::decode_status::emitted)
      return false;
  }
  return true;
}

template <class T> inline U read_be(const B* p) {
  T x;
  std::memcpy(&x, p, sizeof x);
  return std::byteswap(x); // x86-64
}

inline Event direct(const B* p) {
  using S = std::uint16_t;
  using I = std::uint32_t;
  return {read_be<S>(p + 1), (read_be<S>(p + 5) << 32) | read_be<I>(p + 7), read_be<I>(p + 19),
          read_be<U>(p + 23)};
}

extern "C" [[gnu::noinline]] bool scalar(const B* p, std::size_t bytes, Event* out,
                                         std::size_t cap) {
  if (!fits(bytes, cap))
    return false;
  for (auto left = bytes; left; left -= width, p += width, ++out) {
    if (*p != 'E')
      return false;
    *out = direct(p);
  }
  return true;
}

// Each load stays inside a single payload. Byte 15 belongs to both halves.
inline __m128i load(const B* p) {
  __m128i v;
  std::memcpy(&v, p, sizeof v);
  return v;
}

inline __m128i first() {
  return _mm_setr_epi8(2, 1, -1, -1, -1, -1, -1, -1, 10, 9, 8, 7, 6, 5, -1, -1);
}

inline __m128i last() {
  return _mm_setr_epi8(7, 6, 5, 4, -1, -1, -1, -1, 15, 14, 13, 12, 11, 10, 9, 8);
}

extern "C" [[gnu::noinline, gnu::target("ssse3")]]
bool ssse3(const B* p, std::size_t bytes, Event* out, std::size_t cap) {
  if (!fits(bytes, cap))
    return false;
  for (auto left = bytes; left; left -= width, p += width, ++out) {
    if (*p != 'E')
      return false;
    const auto a = _mm_shuffle_epi8(load(p), first());
    const auto b = _mm_shuffle_epi8(load(p + 15), last());
    struct Pair {
      __m128i head, tail;
    };
    const Pair event{a, b};
    static_assert(sizeof(event) == sizeof(Event));
    std::memcpy(out, &event, sizeof event);
  }
  return true;
}

extern "C" [[gnu::noinline, gnu::target("avx2")]]
bool avx2(const B* p, std::size_t bytes, Event* out, std::size_t cap) {
  if (!fits(bytes, cap))
    return false;
  const auto a = _mm256_broadcastsi128_si256(first());
  const auto b = _mm256_broadcastsi128_si256(last());
  for (; bytes >= 2 * width; bytes -= 2 * width, p += 2 * width, out += 2) {
    if (p[0] != 'E' || p[width] != 'E')
      return false;
    // Each 128-bit lane belongs to a different execution.
    const auto head = _mm256_shuffle_epi8(_mm256_set_m128i(load(p + width), load(p)), a);
    const auto tail = _mm256_shuffle_epi8(_mm256_set_m128i(load(p + width + 15), load(p + 15)), b);
    const auto lo = _mm256_permute2x128_si256(head, tail, 0x20);
    const auto hi = _mm256_permute2x128_si256(head, tail, 0x31);
    std::memcpy(out, &lo, 32);
    std::memcpy(out + 1, &hi, 32);
  }
  if (bytes) {
    if (*p != 'E')
      return false;
    *out = direct(p);
  }
  return true;
}

using Kernel = decltype(&scalar);
constexpr std::array<Kernel, 4> kernels{generated, scalar, ssse3, avx2};
constexpr std::array names{"generated", "scalar", "ssse3", "avx2"};

U next(U& seed) {
  auto x = (seed += 0x9e3779b97f4a7c15ULL);
  x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
  x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
  return x ^ (x >> 31);
}

void fill(B* p, std::size_t count) {
  U seed = 0xabc123;
  for (std::size_t i = 0; i < count; ++i, p += width) {
    *p = 'E';
    for (std::size_t k = 1; k < width; ++k)
      p[k] = static_cast<B>(next(seed));
  }
}

void check(bool ok) {
  if (!ok)
    throw std::runtime_error("batch mismatch");
}

U verify(const B* p, const std::vector<Event>& out) {
  U hash = 0;
  for (auto e : out) {
    auto read = [p](int offset, int n) {
      U v = 0;
      for (int j = 0; j < n; ++j)
        v = v * 256 + p[offset + j];
      return v;
    };
    check(*p == 'E' && e == Event{read(1, 2), read(5, 6), read(19, 4), read(23, 8)});
    for (U x : {e.locate, e.timestamp, e.shares, e.match})
      hash = std::rotl(hash, 17) ^ x;
    p += width;
  }
  return hash;
}

void test() {
  for (auto f : kernels) {
    check(f(nullptr, 0, nullptr, 0));
    for (std::size_t n : {1, 2, 3, 7, 15, 16, 17, 31, 32, 33, 127, 128, 129}) {
      for (std::size_t offset = 0; offset < 64; ++offset) {
        std::vector<B> input(n * width + offset);
        B* p = input.data() + offset;
        fill(p, n);
        std::vector<Event> out(n);
        const auto bytes = n * width;
        check(f(p, bytes, out.data(), n));
        verify(p, out);
        check(!f(p, bytes - 1, out.data(), n));
        check(!f(p, bytes, out.data(), n - 1));
        for (auto i : {std::size_t{0}, n / 2, n - 1}) {
          p[i * width] = 'A';
          check(!f(p, bytes, out.data(), n));
          p[i * width] = 'E';
        }
      }
    }
  }
}

[[gnu::noinline]] U time_batch(Kernel f, const B* input, std::vector<Event>& out, U repeats) {
  const auto start = std::chrono::steady_clock::now();
  for (U i = 0; i < repeats; ++i) {
    check(f(input, out.size() * width, out.data(), out.size()));
    asm volatile("" ::"r"(out.data()) : "memory");
  }
  return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now() -
                                                              start)
      .count();
}

int main(int argc, char** argv) {
  if (!__builtin_cpu_supports("avx2") || !__builtin_cpu_supports("ssse3"))
    throw std::runtime_error("batch study requires AVX2 and SSSE3");
  if (argc == 1) {
    test();
    return 0;
  }
  check(argc == 3);
  std::size_t n = std::stoull(argv[1]);
  check(n >= 1 && n <= (1U << 20));
  std::vector<B> input(n * width);
  std::vector<Event> out(n);
  fill(input.data(), n);
  for (char c : std::string_view(argv[2])) {
    auto index = static_cast<std::size_t>(c - '0');
    const auto f = kernels.at(index);
    std::fill(out.begin(), out.end(), Event{});
    check(f(input.data(), input.size(), out.data(), n));
    const auto expected = verify(input.data(), out);
    std::cout << "{\"lane\":\"" << names[index] << "\",\"observer\":" << expected
              << ",\"calibration\":[";
    U repeats = 1;
    while (true) {
      auto elapsed = time_batch(f, input.data(), out, repeats);
      if (repeats > 1)
        std::cout << ',';
      std::cout << elapsed;
      if (elapsed >= 2000000)
        break;
      repeats *= 2;
    }
    std::cout << "],\"passes\":" << repeats << ",\"samples\":[";
    for (unsigned i = 0; i < 3; ++i) {
      if (i)
        std::cout << ',';
      std::cout << time_batch(f, input.data(), out, repeats);
    }
    check(verify(input.data(), out) == expected);
    std::cout << "]}\n";
  }
}
