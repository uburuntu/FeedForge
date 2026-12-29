#include "verify.hpp"
#include <itch/parser.hpp>
#include <type_traits>
#include <variant>

auto prepare(Trace& t) {
  using namespace itch;
  auto visit = [&t]<class T>(const T& e) {
#ifdef ITCH_MATCHES
    if constexpr (std::is_same_v<T, OrderExecutedMessage> ||
                  std::is_same_v<T, OrderExecutedWithPriceMessage>)
      t.match(e.message_type, e.stock_locate, e.timestamp, e.executed_shares, e.match_number);
    if constexpr (std::is_same_v<T, NonCrossTradeMessage>)
      t.match('P', e.stock_locate, e.timestamp, e.shares, e.match_number);
#else
    if constexpr (std::is_same_v<T, OrderReplaceMessage>) {
      t.begin(e.message_type, e.stock_locate, e.timestamp, e.original_order_reference_number);
      t.replace(e.new_order_reference_number, e.shares, e.price);
    } else if constexpr (std::is_same_v<T, AddOrderMessage> ||
                         std::is_same_v<T, AddOrderMPIDAttributionMessage> ||
                         std::is_same_v<T, NonCrossTradeMessage>) {
      t.begin(e.message_type, e.stock_locate, e.timestamp, e.order_reference_number);
      t.details(e.buy_sell_indicator, e.shares, {e.stock, 8}, e.price);
      if constexpr (std::is_same_v<T, AddOrderMPIDAttributionMessage>)
        t.text<std::uint32_t>(8, {e.attribution, 4});
      if constexpr (std::is_same_v<T, NonCrossTradeMessage>)
        t.put(8, e.match_number, 8);
    } else if constexpr (std::is_same_v<T, OrderExecutedMessage> ||
                         std::is_same_v<T, OrderExecutedWithPriceMessage>) {
      t.begin(e.message_type, e.stock_locate, e.timestamp, e.order_reference_number);
      t.execution(e.executed_shares, e.match_number);
      if constexpr (std::is_same_v<T, OrderExecutedWithPriceMessage>)
        t.priced(e.printable, e.execution_price);
    } else if constexpr (std::is_same_v<T, OrderCancelMessage> ||
                         std::is_same_v<T, OrderDeleteMessage>) {
      t.begin(e.message_type, e.stock_locate, e.timestamp, e.order_reference_number);
      if constexpr (std::is_same_v<T, OrderCancelMessage>)
        t.put(4, e.cancelled_shares, 4);
    }
#endif
  };
  MessageCallback cb = [&t, visit](const Message& msg) {
    ++t.delivered;
    std::visit(visit, msg);
  };
  return [&t, cb, parser = Parser{}](Bytes input, std::size_t frames) mutable {
    parser.parse(input, cb);
    return t.delivered == frames && !parser.unknown_message_count() &&
           !parser.malformed_message_count();
  };
}

#include "driver.hpp"
