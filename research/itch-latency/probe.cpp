// Linux x86-64 replay service time, measured at complete BinaryFILE frame boundaries.
#include <algorithm>
#include <array>
#include <cpuid.h>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <span>
#include <stdexcept>
#include <sys/resource.h>
#include <time.h>
#include <vector>

#include "activity.hpp"
#define ITCH_TIMED
#include "verify.hpp"

#ifdef PEER
#include <itch/parser.hpp>
#else
#include <itch50_matches.hpp>
namespace ff = study::itch50_matches;
#endif

namespace {
using U = std::uint64_t;
constexpr unsigned total = 131072;
constexpr unsigned period = 32;
#ifdef VERIFY
constexpr unsigned passes = 2;
#else
constexpr unsigned passes = period;
#endif

#ifdef STATEFUL
struct Consumer : Activity {
  Consumer() : Activity(65536) {}
  std::size_t count{};
  void match(char tag, std::uint16_t locate, U ns, std::uint32_t shares, U id) noexcept {
    ++count;
    Activity::match(tag, locate, ns, shares, id);
  }
};
#else
using Consumer = Trace;
#endif

struct Receiver {
  Consumer& t;
#ifdef PEER
  void on_execute(const itch::OrderExecuted& e) {
    t.match('E', e.hdr.locate, e.hdr.timestamp, e.shares, e.match);
  }
  void on_execute_price(const itch::OrderExecutedPrice& e) {
    t.match('C', e.hdr.locate, e.hdr.timestamp, e.shares, e.match);
  }
  void on_trade(const itch::Trade& e) {
    t.match('P', e.hdr.locate, e.hdr.timestamp, e.shares, e.match);
  }
#else
  template <class Event> feedforge::flow operator()(const Event& e) noexcept {
    constexpr auto tag = static_cast<char>(Event::source_discriminator);
    if constexpr (tag == 'P')
      t.match(tag, e.stock_locate.value, e.timestamp.value, e.shares.value, e.match_number.value);
    else
      t.match(tag, e.stock_locate.value, e.timestamp.value, e.executed_shares.value,
              e.match_number.value);
    return feedforge::flow::continue_;
  }
#endif
};

struct Window {
  Bytes bytes;
  unsigned frames, events;
};

// Keep the identical entry point in timed, unbracketed and pressure scans.
[[gnu::noinline]] bool replay(Window w, Consumer& state) {
  Receiver receiver{state};
  const auto previous = state.count;
#ifdef PEER
  const auto r = itch::parse(w.bytes, receiver);
  return r.consumed == w.bytes.size() && !r.end_of_session && !r.unknown && !r.malformed &&
         r.messages == w.frames && state.count - previous == w.events;
#else
  const auto r = ff::replay_binary_file(w.bytes, receiver);
  return r.status == feedforge::replay_status::incomplete && r.bytes_consumed == w.bytes.size() &&
         r.frames_seen == w.frames && r.events_emitted == w.events &&
         r.known_messages_skipped == w.frames - w.events && !r.unknown_messages_skipped &&
         state.count - previous == w.events;
#endif
}

std::vector<Window> index(Bytes tape, unsigned width) {
  std::vector<Window> windows;
  for (unsigned i = 0; i < total / width; ++i) {
    const auto start = tape;
    unsigned callbacks = 0;
    for (unsigned j = 0; j < width; ++j) {
      if (tape.size() < 3)
        throw std::runtime_error("truncated prefix");
      const auto n = 256U * std::to_integer<unsigned>(tape[0]) + std::to_integer<unsigned>(tape[1]);
      if (n == 0 || n > tape.size() - 2)
        throw std::runtime_error("invalid payload size");
      const auto t = std::to_integer<unsigned>(tape[2]);
      callbacks += t == 'E' || t == 'C' || t == 'P';
      tape = tape.subspan(n + 2);
    }
    windows.push_back({start.first(start.size() - tape.size()), width, callbacks});
  }
  if (!tape.empty())
    throw std::runtime_error("extra input");
  return windows;
}

struct Stamp {
  U tick;
  unsigned cpu;
};

inline Stamp now() {
  unsigned lo, hi, aux;
  asm volatile("rdtscp\n\tlfence" : "=a"(lo), "=d"(hi), "=c"(aux) : : "memory");
  return {static_cast<U>(hi) << 32 | lo, aux};
}

U wall() {
  timespec t{};
  if (clock_gettime(CLOCK_MONOTONIC_RAW, &t))
    throw std::runtime_error("clock");
  return static_cast<U>(t.tv_sec) * 1000000000U + t.tv_nsec;
}

void calibrate(unsigned cpu) {
  for (int i = 0; i < 3; ++i) {
    const auto t = wall();
    const auto a = now();
    const timespec pause{0, 3000000};
    if (nanosleep(&pause, nullptr))
      throw std::runtime_error("calibration interrupted");
    const auto b = now();
    const auto dt = wall() - t;
    if (a.cpu != cpu || b.cpu != cpu || b.tick <= a.tick)
      throw std::runtime_error("unstable TSC");
    if (i)
      std::cout << ',';
    std::cout << '[' << b.tick - a.tick << ',' << dt << ']';
  }
}

// One read in every line of a separate 2 MiB buffer, outside the timestamp pair.
// This is a reproducible competing data access pattern, with no assumed eviction rate.
struct alignas(64) Line {
  U word;
};
static_assert(sizeof(Line) == 64);

[[gnu::noinline]] void sweep(std::span<const Line> lines) {
  U sum = 0;
  for (const auto& line : lines)
    sum += line.word;
  asm volatile("" : : "r"(sum) : "memory");
}

enum Mode : unsigned { timed, plain, empty, pressure };
struct Timing {
  U ticks{};
  unsigned bad{};
};

template <Mode M>
void scan(std::span<const Window> windows, Consumer& state, Timing* out, unsigned cpu,
          std::span<const Line> lines, unsigned pass) {
#ifndef STATEFUL
  state.words = {};
#endif
  state.count = 0;
  for (std::size_t i = 0; i < windows.size(); ++i) {
    const auto w = windows[i];
    if constexpr (M == pressure) {
      if ((i + pass) % period == 0)
        sweep(lines);
    }
    // Force the same precomputed descriptor to be ready at both boundaries.
    asm volatile(""
                 :
                 : "r"(w.bytes.data()), "r"(w.bytes.size()), "r"(w.frames), "r"(w.events)
                 : "memory");
    Stamp a{};
    if constexpr (M != plain)
      a = now();
    const bool ok = M == empty || replay(w, state);
    asm volatile("" : : "r"(ok), "r"(&state) : "memory");
    if constexpr (M != plain) {
      const auto b = now();
      out[i] = {b.tick - a.tick,
                (a.cpu ^ cpu) | (b.cpu ^ cpu) | static_cast<unsigned>(b.tick < a.tick)};
    }
    if (!ok)
      throw std::runtime_error("bad status, consumption or event count");
  }
}

using Hist = std::map<U, U>;

void emit(const char* key, const Hist& hist) {
  std::cout << ",\"" << key << "\":[";
  bool comma = false;
  for (auto [v, n] : hist) {
    if (comma)
      std::cout << ',';
    std::cout << '[' << v << ',' << n << ']';
    comma = true;
  }
  std::cout << ']';
}

rusage usage() {
  rusage r{};
  if (getrusage(RUSAGE_THREAD, &r))
    throw std::runtime_error("getrusage");
  return r;
}

void result(Consumer& state) {
  std::cout << '[' << state.count;
#ifdef STATEFUL
  std::cout << ',' << state.digest();
#else
  for (auto word : state.words)
    std::cout << ',' << word;
#endif
  std::cout << ']';
}

void run(const char* path, unsigned width, unsigned phase, bool compete) {
  std::ifstream file(path, std::ios::binary);
  constexpr auto size = total * 36U;
  std::vector<std::byte> bytes(size + 63);
  void* start = bytes.data();
  std::size_t capacity = bytes.size();
  if (!std::align(64, size, start, capacity) || !file.read(static_cast<char*>(start), size) ||
      file.peek() != EOF)
    throw std::runtime_error("tape size");
  const auto windows = index(Bytes{static_cast<const std::byte*>(start), size}, width);
  const auto n = windows.size();
  std::vector<Timing> bracket(n * passes), timer(n * passes), stress(compete ? n * passes : 0);
  std::vector<Line> lines(compete ? 32768 : 0);
  for (std::size_t i = 0; i < lines.size(); ++i)
    lines[i].word = i + 1;
  Consumer measured{}, baseline{}, dummy{};
  const auto cpu = now().cpu;
  std::cout << "{\"aux\":" << cpu << ",\"pre\":[";
  calibrate(cpu);

  scan<plain>(windows, baseline, nullptr, cpu, {}, 0);
  scan<empty>(windows, dummy, timer.data(), cpu, {}, 0);
  scan<timed>(windows, measured, bracket.data(), cpu, {}, 0);

  std::array<std::array<U, passes>, 3> elapsed{};
  const auto before = usage();
  for (unsigned i = 0; i < passes; ++i) {
    for (unsigned j = 0; j < 3; ++j) {
      const auto mode = (phase + i + j) % 3;
      const auto t = wall();
      if (mode == timed)
        scan<timed>(windows, measured, bracket.data() + i * n, cpu, {}, i);
      else if (mode == plain)
        scan<plain>(windows, baseline, nullptr, cpu, {}, i);
      else
        scan<empty>(windows, dummy, timer.data() + i * n, cpu, {}, i);
      elapsed[mode][i] = wall() - t;
    }
  }
  const auto after = usage();

  // Run the separate interference experiment last to preserve the ordinary scans.
  if (compete) {
    scan<pressure>(windows, dummy, stress.data(), cpu, lines, 0);
    for (unsigned i = 0; i < passes; ++i)
      scan<pressure>(windows, dummy, stress.data() + i * n, cpu, lines, i);
  }
  const auto end = usage();
  std::cout << "],\"post\":[";
  calibrate(cpu);
  std::cout << "],\"output\":[";
  result(measured);
  std::cout << ',';
  result(baseline);
  if (compete) {
    std::cout << ',';
    result(dummy);
  }
  std::cout << "],\"context\":[" << after.ru_nivcsw - before.ru_nivcsw << ','
            << end.ru_nivcsw - after.ru_nivcsw << "],\"faults\":["
            << after.ru_minflt - before.ru_minflt << ',' << end.ru_minflt - after.ru_minflt
            << "],\"elapsed\":[";
  for (const auto& group : elapsed) {
    if (&group != &elapsed.front())
      std::cout << ',';
    std::cout << '[';
    for (const auto& v : group)
      std::cout << (&v == &group.front() ? "" : ",") << v;
    std::cout << ']';
  }
  std::cout << ']';

  Hist all, overhead, selected, skipped, first, next, rest;
  for (std::size_t i = 0; i < bracket.size(); ++i) {
    if (bracket[i].bad || timer[i].bad || (compete && stress[i].bad))
      throw std::runtime_error("clock changed");
    const auto tick = bracket[i].ticks;
    ++all[tick];
    ++overhead[timer[i].ticks];
    ++(windows[i % n].events ? selected : skipped)[tick];
    if (compete) {
      const auto offset = (i % n + i / n) % period;
      ++(offset == 0 ? first : offset == 1 && i % n != 0 ? next : rest)[stress[i].ticks];
    }
  }
  emit("windows", all);
  emit("clock", overhead);
  if (!skipped.empty()) {
    emit("with", selected);
    emit("without", skipped);
  }
  if (compete) {
    emit("first", first);
    emit("next", next);
    emit("rest", rest);
  }
  std::cout << "}\n";
}
} // namespace

int main(int argc, char** argv) {
  unsigned a, b, c, d;
  if (argc != 5 || !__get_cpuid(0x80000001, &a, &b, &c, &d) || !(d & (1U << 27)))
    throw std::runtime_error("need RDTSCP and tape, width, phase, interference");
  const auto width = std::stoul(argv[2]);
  if (width != 16 && width != 64 && width != 256)
    throw std::runtime_error("invalid width");
  run(argv[1], width, std::stoul(argv[3]), std::stoul(argv[4]) != 0);
}
