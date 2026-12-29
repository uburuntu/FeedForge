#include "verify.hpp"
#include <itch/parser.hpp>
#include <type_traits>
#include <variant>

bool replay(Bytes input, std::size_t frames, Trace& t) {
    using namespace itch;
    Parser parser;
    std::size_t delivered = 0;
    auto visit = [&]<class T>(const T& e) {
        if constexpr (std::is_same_v<T, OrderReplaceMessage>) {
            t.begin(e.message_type, e.stock_locate, e.timestamp, e.original_order_reference_number);
            t.replace(e.new_order_reference_number, e.shares, e.price);
        } else if constexpr (std::is_same_v<T, AddOrderMessage> ||
                             std::is_same_v<T, AddOrderMPIDAttributionMessage> ||
                             std::is_same_v<T, NonCrossTradeMessage>) {
            t.begin(e.message_type, e.stock_locate, e.timestamp, e.order_reference_number);
            t.details(e.buy_sell_indicator, e.shares, {e.stock, 8}, e.price);
            if constexpr (std::is_same_v<T, AddOrderMPIDAttributionMessage>) t.text({e.attribution, 4}, 4);
            if constexpr (std::is_same_v<T, NonCrossTradeMessage>) t.put(e.match_number, 8);
        } else if constexpr (std::is_same_v<T, OrderExecutedMessage> ||
                             std::is_same_v<T, OrderExecutedWithPriceMessage>) {
            t.begin(e.message_type, e.stock_locate, e.timestamp, e.order_reference_number);
            t.execution(e.executed_shares, e.match_number);
            if constexpr (std::is_same_v<T, OrderExecutedWithPriceMessage>)
                t.priced(e.printable, e.execution_price);
        } else if constexpr (std::is_same_v<T, OrderCancelMessage> || std::is_same_v<T, OrderDeleteMessage>) {
            t.begin(e.message_type, e.stock_locate, e.timestamp, e.order_reference_number);
            if constexpr (std::is_same_v<T, OrderCancelMessage>) t.put(e.cancelled_shares, 4);
        }
    };
    MessageCallback cb = [&](const Message& msg) {
        ++delivered;
        std::visit(visit, msg);
    };
    parser.parse(input, cb);
    return delivered == frames && !parser.unknown_message_count() && !parser.malformed_message_count();
}
