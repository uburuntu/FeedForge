#include "verify.hpp"
#ifdef ALL_FIELDS
#include <feedforge/generated/nasdaq/itch50_all.hpp>
namespace ff = feedforge::generated::nasdaq::itch50_all;
#else
#include <feedforge/generated/nasdaq/itch50_order_events.hpp>
namespace ff = feedforge::generated::nasdaq::itch50_order_events;
#endif

struct Receiver {
    Trace& t;
    template<class Event>
    feedforge::flow operator()(const Event& e) noexcept {
        constexpr char tag = static_cast<char>(Event::source_discriminator);
        if constexpr (std::string_view("AFECXDUP").find(tag) != std::string_view::npos) {
            if constexpr (tag == 'U') {
                t.begin(tag, e.stock_locate.value, e.timestamp.value, e.original_order_reference_number.value);
                t.replace(e.new_order_reference_number.value, e.shares.value, e.price.raw);
            } else {
                t.begin(tag, e.stock_locate.value, e.timestamp.value, e.order_reference_number.value);
                if constexpr (tag == 'A' || tag == 'F' || tag == 'P') {
                    t.details(e.buy_sell_indicator.raw[0], e.shares.value, {e.stock.raw.data(), 8}, e.price.raw);
                    if constexpr (tag == 'F') t.text({e.attribution.raw.data(), 4}, 4);
                    if constexpr (tag == 'P') t.put(e.match_number.value, 8);
                } else if constexpr (tag == 'E' || tag == 'C') {
                    t.execution(e.executed_shares.value, e.match_number.value);
                    if constexpr (tag == 'C') t.priced(e.printable.raw[0], e.execution_price.raw);
                } else if constexpr (tag == 'X') {
                    t.put(e.cancelled_shares.value, 4);
                }
            }
        }
        return feedforge::flow::continue_;
    }
};

bool replay(Bytes input, std::size_t frames, Trace& trace) {
    Receiver receiver{trace};
    const auto r = ff::replay_binary_file(input, receiver);
#ifdef ALL_FIELDS
    const auto delivered = frames;
#else
    const auto delivered = trace.count;
#endif
    return r.status == feedforge::replay_status::incomplete && r.bytes_consumed == input.size() &&
           r.frames_seen == frames && r.events_emitted == delivered &&
           r.known_messages_skipped == frames - delivered && !r.unknown_messages_skipped;
}
