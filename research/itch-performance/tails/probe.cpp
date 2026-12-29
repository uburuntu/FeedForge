// Linux x86-64 only. The two timestamp boundaries include no framing, allocation or binning.
#include <array>
#include <bit>
#include <cpuid.h>
#include <fstream>
#include <iostream>
#include <itch50_matches.hpp>
#include <map>
#include <stdexcept>
#include <sys/resource.h>
#include <time.h>
#include <vector>

using U = std::uint64_t;
using Payload = std::span<const std::byte>;
namespace ff = study::itch50_matches;
constexpr std::size_t count = 131072;
constexpr std::size_t passes = 4;

struct Stamp {
  U tick;
  unsigned cpu;
};

inline Stamp now() {
  unsigned low, high, aux;
  asm volatile("rdtscp\n\tlfence" : "=a"(low), "=d"(high), "=c"(aux) : : "memory");
  return {static_cast<U>(high) << 32 | low, aux};
}

U wall() {
  timespec ts{};
  if (clock_gettime(CLOCK_MONOTONIC_RAW, &ts))
    throw std::runtime_error("clock_gettime");
  return static_cast<U>(ts.tv_sec) * 1000000000 + ts.tv_nsec;
}

void calibrate(unsigned cpu) {
  for (int i = 0; i < 3; ++i) {
    auto t0 = wall();
    const auto a = now();
    const timespec pause{0, 5000000};
    if (nanosleep(&pause, nullptr))
      throw std::runtime_error("interrupted clock calibration");
    const auto b = now();
    auto t1 = wall();
    if (a.cpu != cpu || b.cpu != cpu || b.tick <= a.tick)
      throw std::runtime_error("unstable TSC");
    if (i)
      std::cout << ',';
    std::cout << '[' << b.tick - a.tick << ',' << t1 - t0 << ']';
  }
}

struct Sink {
  U value{};
  template <class E> feedforge::flow operator()(const E& e) noexcept {
    constexpr auto tag = static_cast<char>(E::source_discriminator);
    const auto qty = [&] {
      if constexpr (tag == 'P')
        return e.shares.value;
      else
        return e.executed_shares.value;
    }();
    value = e.match_number.value ^ std::rotl(static_cast<U>(e.timestamp.value), 13) ^
            (static_cast<U>(qty) << 17) ^ (static_cast<U>(e.stock_locate.value) << 42) ^
            static_cast<U>(tag);
    return feedforge::flow::continue_;
  }
};

template <bool Empty> inline U observe(Payload p) {
  // Force the payload descriptor into registers, even in the empty control.
  asm volatile("" : : "r"(p.data()), "r"(p.size()) : "memory");
  U word{};
  if constexpr (!Empty) {
    Sink sink{};
    const auto r = ff::decoder{}.decode_one(p, sink);
    word = sink.value ^ static_cast<U>(r.status);
  }
  asm volatile("" : : "r"(word) : "memory");
  return word;
}

struct Sample {
  U ticks;
  unsigned changed;
};

template <bool Empty, bool Timed>
[[gnu::noinline]] U scan(const std::vector<Payload>& frames, Sample* samples, unsigned cpu) {
  U result = 0;
  for (auto payload : frames) {
    Stamp a{};
    if constexpr (Timed)
      a = now();
    const auto value = observe<Empty>(payload);
    if constexpr (Timed) {
      const auto b = now();
      *samples++ = {b.tick - a.tick,
                    (a.cpu ^ cpu) | (b.cpu ^ cpu) | static_cast<unsigned>(b.tick < a.tick)};
    }
    result = std::rotl(result, 9) + value;
  }
  return result;
}

void histogram(const char* key, const std::map<U, U>& hist) {
  std::cout << ",\"" << key << "\":[";
  bool first = true;
  for (auto [tick, n] : hist) {
    if (!first)
      std::cout << ',';
    first = false;
    std::cout << '[' << tick << ',' << n << ']';
  }
  std::cout << ']';
}

int main(int argc, char** argv) {
  unsigned a, b, c, d;
  if (argc != 3 || !__get_cpuid(0x80000001, &a, &b, &c, &d) || !(d & (1U << 27)))
    throw std::runtime_error("need data, order and RDTSCP");
  std::ifstream file(argv[1], std::ios::binary);
  std::vector<std::byte> data(count * 36);
  if (!file.read(reinterpret_cast<char*>(data.data()), data.size()) || file.peek() != EOF)
    throw std::runtime_error("input size");
  std::vector<Payload> frames;
  Payload rest{data};
  while (!rest.empty()) {
    if (rest.size() < 2)
      throw std::runtime_error("prefix");
    const auto n = std::to_integer<unsigned>(rest[0]) * 256 + std::to_integer<unsigned>(rest[1]);
    if (!n || n > rest.size() - 2)
      throw std::runtime_error("frame");
    frames.push_back(rest.subspan(2, n));
    rest = rest.subspan(n + 2);
  }
  if (frames.size() != count)
    throw std::runtime_error("count");
  const unsigned cpu = now().cpu;
  const auto phase = std::stoul(argv[2]);
  std::vector<Sample> test(passes * count), empty(passes * count);
  std::cout << "{\"aux\":" << cpu << ",\"before\":[";
  calibrate(cpu);
  U expected = scan<false, false>(frames, nullptr, cpu);
  if (scan<false, true>(frames, test.data(), cpu) != expected ||
      scan<true, true>(frames, empty.data(), cpu))
    throw std::runtime_error("warmup mismatch");

  // Rotate whole passes. No random selection, classification or histogram update in the hot loop.
  rusage pre{}, post{};
  std::array<std::array<U, passes>, 3> elapsed{};
  if (getrusage(RUSAGE_THREAD, &pre))
    throw std::runtime_error("getrusage");
  for (std::size_t i = 0; i < passes; ++i) {
    for (std::size_t j = 0; j < 3; ++j) {
      const auto kind = (phase + i + j) % 3;
      const auto begin = wall();
      U observed;
      if (kind == 0)
        observed = scan<false, true>(frames, test.data() + i * count, cpu);
      else if (kind == 1)
        observed = scan<true, true>(frames, empty.data() + i * count, cpu);
      else
        observed = scan<false, false>(frames, nullptr, cpu);
      elapsed[kind][i] = wall() - begin;
      if (observed != (kind == 1 ? 0 : expected))
        throw std::runtime_error("observer");
    }
  }
  if (getrusage(RUSAGE_THREAD, &post))
    throw std::runtime_error("getrusage");
  std::cout << "],\"after\":[";
  calibrate(cpu);
  std::cout << "],\"observer\":" << expected
            << ",\"involuntary\":" << post.ru_nivcsw - pre.ru_nivcsw
            << ",\"faults\":" << post.ru_minflt - pre.ru_minflt << ",\"pass_ns\":[";
  for (auto& group : elapsed) {
    if (&group != &elapsed.front())
      std::cout << ',';
    std::cout << '[';
    for (auto& t : group) {
      if (&t != &group.front())
        std::cout << ',';
      std::cout << t;
    }
    std::cout << ']';
  }
  std::cout << ']';
  std::map<U, U> base, selected, skipped;
  for (std::size_t i = 0; i < test.size(); ++i) {
    if (test[i].changed || empty[i].changed)
      throw std::runtime_error("TSC_AUX change or invalid interval");
    ++base[empty[i].ticks];
    const auto tag = static_cast<char>(frames[i % count].front());
    ++(tag == 'E' || tag == 'C' || tag == 'P' ? selected : skipped)[test[i].ticks];
  }
  histogram("empty", base);
  histogram("selected", selected);
  histogram("skipped", skipped);
  std::cout << "}\n";
}
