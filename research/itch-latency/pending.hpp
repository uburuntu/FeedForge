#pragma once

#include "activity.hpp"

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>

// Buffer selected events only. Every window must call finish() before its
// closing timestamp, including windows that delivered no callbacks.
struct Pending final : Activity {
private:
  static constexpr std::size_t depth = FF_DEPTH;
  static_assert(std::has_single_bit(depth));
  static_assert(FF_HINT == 0 || FF_HINT == 1);

  struct Update {
    std::uint64_t ns, id;
    std::uint32_t shares;
    std::uint16_t locate;
    char tag;
  };

  std::array<Update, depth> fifo_{};
  std::size_t issued_{};

  void apply(const Update& u) noexcept { Activity::match(u.tag, u.locate, u.ns, u.shares, u.id); }

public:
  Pending() : Activity(65536) {}
  std::size_t count{};

  void match(char tag, std::uint16_t locate, std::uint64_t ns, std::uint32_t shares,
             std::uint64_t id) noexcept {
#if FF_HINT
    Activity::hint(locate);
#endif
    ++count;
    auto& slot = fifo_[issued_ & (depth - 1)];
    if (issued_ >= depth)
      apply(slot);
    slot = {ns, id, shares, locate, tag};
    ++issued_;
  }

  void finish() noexcept {
    // If the queue wrapped, its oldest unprocessed item is at issued_ % depth.
    for (auto i = issued_ > depth ? issued_ - depth : 0; i < issued_; ++i)
      apply(fifo_[i & (depth - 1)]);
    issued_ = 0;
  }
};
