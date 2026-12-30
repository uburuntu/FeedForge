#pragma once
#include "pending.hpp"
#include "prefix.hpp"

enum class Path { direct, hint16, stage, sample, guard, batch };

struct Update {
  std::uint64_t ns, id;
  std::uint32_t shares;
  std::uint16_t key;
  char tag;
};

// The queue in Pending is the earlier depth-16 experiment. Both buffered
// paths share the same Activity rows, regardless of how the policy switches.
struct State {
  Pending activity;
  Prefix prefix;
  std::array<Update, 64> block{};
};

template <Path P> struct Sink {
  State& state;
  std::size_t used{};

  void drain() noexcept {
    for (std::size_t i = 0; i < used; ++i) {
      const auto& u = state.block[i];
      state.activity.Activity::match(u.tag, u.key, u.ns, u.shares, u.id);
    }
    used = 0;
  }

  void match(char tag, std::uint16_t key, std::uint64_t ns, std::uint32_t shares,
             std::uint64_t id) noexcept {
    auto& a = state.activity;
    if constexpr (P == Path::direct) {
      ++a.count;
      a.Activity::match(tag, key, ns, shares, id);
    } else if constexpr (P == Path::hint16) {
      a.match(tag, key, ns, shares, id);
    } else {
      static_assert(P == Path::stage);
      a.hint(key);
      ++a.count;
      if (used == state.block.size())
        drain();
      state.block[used++] = {ns, id, shares, key, tag};
    }
  }

  void finish() noexcept {
    if constexpr (P == Path::stage)
      drain();
    if constexpr (P == Path::hint16)
      state.activity.finish();
  }
};
