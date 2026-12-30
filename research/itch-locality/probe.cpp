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

#include "updates.hpp"
using Bytes = std::span<const std::byte>;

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

template <Path P> struct Receiver {
  Sink<P> t;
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

// Fixed and adaptive callers enter the exact same compiled kernels.
template <Path P> [[gnu::noinline]] bool replay(Window w, State& state) {
  Receiver<P> receiver{{state}};
  const auto previous = state.activity.count;
#ifdef PEER
  const auto r = itch::parse(w.bytes, receiver);
  return r.consumed == w.bytes.size() && !r.end_of_session && !r.unknown && !r.malformed &&
         r.messages == w.frames && state.activity.count - previous == w.events;
#else
  const auto r = ff::replay_binary_file(w.bytes, receiver);
  receiver.t.finish();
  return r.status == feedforge::replay_status::incomplete && r.bytes_consumed == w.bytes.size() &&
         r.frames_seen == w.frames && r.events_emitted == w.events &&
         r.known_messages_skipped == w.frames - w.events && !r.unknown_messages_skipped &&
         state.activity.count - previous == w.events;
#endif
}

template <Path P> bool dispatch(Window w, State& state) {
  if constexpr (P == Path::sample || P == Path::guard || P == Path::batch) {
    if (state.prefix.choose<P == Path::guard>(w.bytes)) {
      constexpr Path path = P == Path::sample ? Path::hint16 : Path::stage;
      return replay<path>(w, state);
    }
    return replay<Path::direct>(w, state);
  } else {
    return replay<P>(w, state);
  }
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

enum Mode : unsigned { timed, plain, empty };
struct Timing {
  U ticks{};
  unsigned bad{};
  bool deferred{};
};

template <Path P, Mode M>
void scan(std::span<const Window> windows, State& state, Timing* out, unsigned cpu) {
  state.activity.count = 0;
  for (std::size_t i = 0; i < windows.size(); ++i) {
    const auto w = windows[i];
    asm volatile(""
                 :
                 : "r"(w.bytes.data()), "r"(w.bytes.size()), "r"(w.frames), "r"(w.events)
                 : "memory");
    Stamp a{};
    if constexpr (M != plain)
      a = now();
    const bool ok = M == empty || dispatch<P>(w, state);
    asm volatile("" : : "r"(ok), "r"(&state) : "memory");
    if constexpr (M != plain) {
      const auto b = now();
      const bool route = P == Path::hint16 || P == Path::stage || state.prefix.deferred;
      out[i] = {b.tick - a.tick,
                (a.cpu ^ cpu) | (b.cpu ^ cpu) | static_cast<unsigned>(b.tick < a.tick), route};
    }
    if (!ok)
      throw std::runtime_error("invalid status, consumption or callback count");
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

void result(const State& state) {
  std::cout << '[' << state.activity.count << ',' << state.activity.digest() << ']';
}

template <Path P> int run(const char* path, unsigned phase, const char* groups) {
  constexpr unsigned width = 64;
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
  std::vector<Timing> bracket(n * passes), timer(n * passes);
  State measured{}, baseline{}, dummy{};
  const auto cpu = now().cpu;
  std::cout << "{\"aux\":" << cpu << ",\"pre\":[";
  calibrate(cpu);
  scan<P, plain>(windows, baseline, nullptr, cpu);
  scan<P, empty>(windows, dummy, timer.data(), cpu);
  scan<P, timed>(windows, measured, bracket.data(), cpu);
  std::array<std::array<U, passes>, 3> elapsed{};
  const auto before = usage();
  for (unsigned i = 0; i < passes; ++i) {
    for (unsigned j = 0; j < 3; ++j) {
      const auto mode = (phase + i + j) % 3;
      const auto t = wall();
      if (mode == timed)
        scan<P, timed>(windows, measured, bracket.data() + i * n, cpu);
      else if (mode == plain)
        scan<P, plain>(windows, baseline, nullptr, cpu);
      else
        scan<P, empty>(windows, dummy, timer.data() + i * n, cpu);
      elapsed[mode][i] = wall() - t;
    }
  }
  const auto after = usage();

  std::cout << "],\"post\":[";
  calibrate(cpu);
  std::cout << "],\"output\":[";
  result(measured);
  std::cout << ',';
  result(baseline);
  std::cout << "],\"context\":" << after.ru_nivcsw - before.ru_nivcsw
            << ",\"faults\":" << after.ru_minflt - before.ru_minflt << ",\"elapsed\":[";
  for (const auto& group : elapsed) {
    if (&group != &elapsed.front())
      std::cout << ',';
    std::cout << '[';
    for (const auto& v : group)
      std::cout << (&v == &group.front() ? "" : ",") << v;
    std::cout << ']';
  }
  std::cout << ']';

  // Only read offline regime labels after the measurements. Preserve
  // the route of every measured call independently from its time.
  std::ifstream labels(groups, std::ios::binary);
  std::vector<char> group(n);
  if (!labels.read(group.data(), n) || labels.peek() != EOF)
    throw std::runtime_error("labels");
  Hist all, clock;
  std::array<Hist, 4> cells;
  std::cout << ",\"routes\":\"";
  unsigned bits = 0;
  for (std::size_t i = 0; i < bracket.size(); ++i) {
    if (bracket[i].bad || timer[i].bad)
      throw std::runtime_error("clock changed");
    const auto tick = bracket[i].ticks;
    ++all[tick];
    ++clock[timer[i].ticks];
    ++cells.at(static_cast<unsigned>(group[i % n]))[tick];
    bits = bits * 2 + bracket[i].deferred;
    if (i % 4 == 3) {
      std::cout << "0123456789abcdef"[bits];
      bits = 0;
    }
  }
  std::cout << '"';
  emit("windows", all);
  emit("clock", clock);
  constexpr const char* names[] = {"hot", "wide", "enter_hot", "enter_wide"};
  for (unsigned i = 0; i < 4; ++i)
    if (!cells[i].empty())
      emit(names[i], cells[i]);
  std::cout << "}\n";
  return 0;
}
} // namespace

int main(int argc, char** argv) {
  unsigned a, b, c, d;
  if (argc != 5 || !__get_cpuid(0x80000001, &a, &b, &c, &d) || !(d & (1U << 27)))
    throw std::runtime_error("need RDTSCP and tape, path, scan phase, labels");
  const std::string lane(argv[2]);
  const auto phase = std::stoul(argv[3]);
  if (lane == "direct")
    return run<Path::direct>(argv[1], phase, argv[4]);
#if !defined(PEER) && !defined(RUN)
  if (lane == "hint16")
    return run<Path::hint16>(argv[1], phase, argv[4]);
  if (lane == "stage")
    return run<Path::stage>(argv[1], phase, argv[4]);
  if (lane == "sample")
    return run<Path::sample>(argv[1], phase, argv[4]);
  if (lane == "guard")
    return run<Path::guard>(argv[1], phase, argv[4]);
  if (lane == "batch")
    return run<Path::batch>(argv[1], phase, argv[4]);
#endif
  throw std::runtime_error("unknown policy");
}
