#include "verify.hpp"
#include <itch/overlay.hpp>

auto prepare(Trace& t) {
  using namespace itch::overlay;
  ViewCallback cb = [&t](const MessageView& v) {
#ifdef ITCH_MATCHES
    switch (v.type()) {
    case 'C':
    case 'E': {
      // Both wire layouts have the same prefix, but use their native typed views.
      if (v.type() == 'E') {
        const OrderExecutedView e{v.data(), v.size()};
        t.match('E', e.stock_locate(), e.timestamp(), e.executed_shares(), e.match_number());
      } else {
        const OrderExecutedWithPriceView e{v.data(), v.size()};
        t.match('C', e.stock_locate(), e.timestamp(), e.executed_shares(), e.match_number());
      }
      break;
    }
    case 'P': {
      const NonCrossTradeView e{v.data(), v.size()};
      t.match('P', e.stock_locate(), e.timestamp(), e.shares(), e.match_number());
      break;
    }
    }
#else
    const auto start = [&](std::uint64_t ref) {
      t.begin(v.type(), v.stock_locate(), v.timestamp(), ref);
    };
    switch (v.type()) {
    case 'A':
    case 'F': {
      const AddOrderView e{v.data(), v.size()};
      start(e.order_reference_number());
      t.details(e.buy_sell_indicator(), e.shares(), e.stock(), e.price());
      // No F-specific accessor in this revision. The library has verified
      // the 40-byte minimum. Use its generic big-endian accessor for MPID.
      if (v.type() == 'F')
        t.put(8, e.read<std::uint32_t>(36), 4);
      break;
    }
    case 'E': {
      const OrderExecutedView e{v.data(), v.size()};
      start(e.order_reference_number());
      t.execution(e.executed_shares(), e.match_number());
      break;
    }
    case 'C': {
      const OrderExecutedWithPriceView e{v.data(), v.size()};
      start(e.order_reference_number());
      t.execution(e.executed_shares(), e.match_number());
      t.priced(e.printable(), e.execution_price());
      break;
    }
    case 'X': {
      const OrderCancelView e{v.data(), v.size()};
      start(e.order_reference_number());
      t.put(4, e.cancelled_shares(), 4);
      break;
    }
    case 'D': {
      const OrderDeleteView e{v.data(), v.size()};
      start(e.order_reference_number());
      break;
    }
    case 'U': {
      const OrderReplaceView e{v.data(), v.size()};
      start(e.original_order_reference_number());
      t.replace(e.new_order_reference_number(), e.shares(), e.price());
      break;
    }
    case 'P': {
      const NonCrossTradeView e{v.data(), v.size()};
      start(e.order_reference_number());
      t.details(e.buy_sell_indicator(), e.shares(), e.stock(), e.price());
      t.put(8, e.match_number(), 8);
      break;
    }
    }
#endif
  };
  return [cb](Bytes input, std::size_t frames) { return for_each_message(input, cb) == frames; };
}

#include "driver.hpp"
