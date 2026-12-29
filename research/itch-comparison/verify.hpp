// Correctness only. These writes and the extra copy must stay out of any timer.
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <iterator>
#include <span>
#include <string>
#include <string_view>
#include <vector>

using Bytes = std::span<const std::byte>;

// Reconstruct the bytes of a projected record using only fields delivered by
// the decoder. Keep the tag, 48-bit timestamp, raw decimals and padded text.
// The sole omitted payload field is the two-byte tracking number.
struct Trace {
    std::vector<char> bytes;
    std::size_t count{};
    std::string unknown;
    bool valid{true};

    void put(std::uint64_t value, unsigned width) {
        for (unsigned i = width; i != 0; --i) {
            bytes.push_back(static_cast<char>((value >> (8 * (i - 1))) & 255));
        }
        if (width < 8 && (value >> (8 * width)) != 0) valid = false;
    }
    void text(std::string_view view, std::size_t width) {
        if (view.size() != width) valid = false;
        bytes.insert(bytes.end(), view.begin(), view.end());
    }
    void begin(char type, std::uint16_t locate, std::uint64_t ns, std::uint64_t ref) {
        ++count;
        bytes.push_back(type);
        put(locate, 2);
        put(ns, 6);
        put(ref, 8);
    }
    void details(char side, std::uint32_t shares, std::string_view symbol, std::uint64_t price) {
        bytes.push_back(side);
        put(shares, 4);
        text(symbol, 8);
        put(price, 4);
    }
    void execution(std::uint32_t shares, std::uint64_t match) {
        put(shares, 4);
        put(match, 8);
    }
    void priced(char printable, std::uint64_t price) {
        bytes.push_back(printable);
        put(price, 4);
    }
    void replace(std::uint64_t next, std::uint32_t shares, std::uint64_t price) {
        put(next, 8);
        put(shares, 4);
        put(price, 4);
    }
};

bool replay(Bytes input, std::size_t frames, Trace& trace);

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    auto frames = std::stoull(argv[1]);
    auto events = std::stoull(argv[2]);
    std::ios::sync_with_stdio(false);
    const std::vector<char> data{std::istreambuf_iterator<char>{std::cin}, {}};
    const auto original = data;
    Trace trace;
    trace.bytes.reserve(data.size());
    if (!replay(std::as_bytes(std::span{data}), frames, trace) || data != original ||
        !trace.valid || trace.count != events) {
        std::cerr << "Replay, input integrity, field width or event count mismatch\n";
        return 1;
    }
    std::cout.write(trace.bytes.data(), static_cast<std::streamsize>(trace.bytes.size()));
    if (!std::cout) return 2;
    if (!trace.unknown.empty()) {
        std::cerr << "unsupported " << trace.unknown << '\n';
        return 3;
    }
    return 0;
}
