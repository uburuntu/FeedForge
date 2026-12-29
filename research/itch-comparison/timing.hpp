// Included after the adapter's prepare(Trace&). Link escape.cpp without LTO.
#pragma once

#include <array>
#include <charconv>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <vector>

namespace measurement {
using Words = std::array<std::uint64_t, 4>;
void escape(const std::byte* input, const Words& words, std::size_t count, bool ok) noexcept;

#ifdef ITCH_ALLOC_CHECK
void start_probe() noexcept;
std::size_t finish_probe() noexcept;
#endif

std::size_t number(std::string_view arg) {
  std::size_t value{};
  const auto end = arg.data() + arg.size();
  const auto result = std::from_chars(arg.data(), end, value);
  if (result.ec != std::errc{} || result.ptr != end)
    throw std::invalid_argument("expected an unsigned decimal integer");
  return value;
}

std::vector<std::byte> read_input(const char* path) {
  std::ifstream file(path, std::ios::binary | std::ios::ate);
  const std::streamoff size = file.tellg();
  if (size <= 0 || !std::in_range<std::streamsize>(size) || !std::in_range<std::size_t>(size) ||
      static_cast<std::size_t>(size) > std::vector<std::byte>{}.max_size() - 63)
    throw std::runtime_error("missing, empty or oversized input");
  std::vector<std::byte> data(static_cast<std::size_t>(size));
  file.seekg(0);
  if (!file.read(reinterpret_cast<char*>(data.data()), static_cast<std::streamsize>(size)) ||
      file.peek() != std::char_traits<char>::eof() || file.bad())
    throw std::runtime_error("short read or input size changed");
  return data;
}

void numbers(const auto& values) {
  std::cout << '[';
  for (std::size_t i = 0; i < values.size(); ++i)
    std::cout << (i ? "," : "") << values[i];
  std::cout << ']';
}

int run(int argc, char** argv) {
  if (argc != 7)
    throw std::invalid_argument("expected INPUT_PATH FRAMES EVENTS CALIBRATION_NS WARMUPS SAMPLES");
  const auto frames = number(argv[2]);
  const auto events = number(argv[3]);
  const auto target = number(argv[4]);
  const auto warmups = number(argv[5]);
  const auto samples = number(argv[6]);
  if (!frames || events > frames)
    throw std::invalid_argument("inconsistent frame or event count");
#ifndef ITCH_ALLOC_CHECK
  if (!target || !samples)
    throw std::invalid_argument("calibration duration and sample count must be positive");
#endif
  // Bound accidental runaway invocations, including the probe's unused schedule.
  if (target > 60'000'000'000ULL || warmups > 10'000 || samples > 10'000)
    throw std::invalid_argument("schedule exceeds 60 s calibration or 10000 batches per phase");

  // The caller has already verified this exact markerless fragment. Copying it
  // to a 64-byte boundary also touches each input page before the first replay.
  const auto original = read_input(argv[1]);
  std::vector<std::byte> storage(original.size() + 63);
  void* base = storage.data();
  auto available = storage.size();
  if (!std::align(64, original.size(), base, available))
    throw std::runtime_error("input alignment failed");
  std::memcpy(base, original.data(), original.size());
  const Bytes input{static_cast<const std::byte*>(base), original.size()};
  const auto check_input = [&] {
    if (std::memcmp(input.data(), original.data(), input.size()) != 0)
      throw std::runtime_error("replay mutated the input");
  };

  Trace trace;
  auto replay = prepare(trace);
  const auto pass = [&] {
    trace = Trace{};
    const bool ok =
        replay(input, frames) && trace.valid && trace.unknown.empty() && trace.count == events;
    escape(input.data(), trace.words, trace.count, ok);
    if (!ok)
      throw std::runtime_error("replay status, coverage or event count mismatch");
  };

#ifdef ITCH_ALLOC_CHECK
  start_probe();
  pass();
  const auto allocations = finish_probe();
  check_input();
  std::cout << "{\"allocations\":" << allocations << "}\n";
#else
  pass();
  check_input();
  const auto expected = trace.words;
  const auto batch = [&](std::size_t passes) {
    using namespace std::chrono;
    const auto start = steady_clock::now();
    for (std::size_t i = 0; i < passes; ++i) {
      pass();
      if (trace.words != expected)
        throw std::runtime_error("observer changed between passes");
    }
    const auto elapsed = duration_cast<nanoseconds>(steady_clock::now() - start).count();
    check_input();
    if (elapsed <= 0)
      throw std::runtime_error("nonpositive elapsed time");
    return static_cast<std::uint64_t>(elapsed);
  };

  std::size_t passes = 1;
  std::vector<std::pair<std::size_t, std::uint64_t>> calibration;
  std::vector<std::uint64_t> warm(warmups), measured(samples);
  for (;;) {
    const auto elapsed = batch(passes);
    calibration.emplace_back(passes, elapsed);
    if (elapsed >= target)
      break;
    if (passes > std::numeric_limits<std::size_t>::max() / 2)
      throw std::overflow_error("calibration pass count overflow");
    passes *= 2;
  }
  for (auto& elapsed : warm)
    elapsed = batch(passes);
  for (auto& elapsed : measured)
    elapsed = batch(passes);

  // Preserve sub-floor observations. The study validator decides eligibility.
  std::cout << "{\"frames\":" << frames << ",\"bytes\":" << input.size() << ",\"events\":" << events
            << ",\"words\":";
  numbers(expected);
  std::cout << ",\"calibration\":[";
  for (const auto& [n, ns] : calibration)
    std::cout << (n == 1 ? "" : ",") << '[' << n << ',' << ns << ']';
  std::cout << "],\"passes\":" << passes << ",\"warmups\":";
  numbers(warm);
  std::cout << ",\"samples\":";
  numbers(measured);
  std::cout << "}\n";
#endif
  return std::cout.flush() ? 0 : 1;
}
} // namespace measurement

int main(int argc, char** argv) try {
  return measurement::run(argc, argv);
} catch (const std::exception& e) {
  std::cerr << "ITCH replay failed: " << e.what() << '\n';
  return 1;
}
