#include "verify.hpp"
#include <itch/parser.hpp>

struct Receiver {
    Trace& t;
    void begin(char tag, const itch::Header& h, std::uint64_t ref) {
        t.begin(tag, h.locate, h.timestamp, ref);
    }
    void on_add(const itch::AddOrder& e) {
        begin(e.attributed ? 'F' : 'A', e.hdr, e.ref);
        t.details(static_cast<char>(e.side), e.shares, {e.stock.raw.data(), 8}, e.price.raw());
        if (e.attributed) t.text({e.mpid.raw.data(), 4}, 4);
    }
    void on_execute(const itch::OrderExecuted& e) {
        begin('E', e.hdr, e.ref);
        t.execution(e.shares, e.match);
    }
    void on_execute_price(const itch::OrderExecutedPrice& e) {
        begin('C', e.hdr, e.ref);
        t.execution(e.shares, e.match);
        t.priced(e.printable ? 'Y' : 'N', e.price.raw());
    }
    void on_cancel(const itch::OrderCancel& e) {
        begin('X', e.hdr, e.ref);
        t.put(e.shares, 4);
    }
    void on_delete(const itch::OrderDelete& e) { begin('D', e.hdr, e.ref); }
    void on_replace(const itch::OrderReplace& e) {
        begin('U', e.hdr, e.old_ref);
        t.replace(e.new_ref, e.shares, e.price.raw());
    }
    void on_trade(const itch::Trade& e) {
        begin('P', e.hdr, e.ref);
        t.details(static_cast<char>(e.side), e.shares, {e.stock.raw.data(), 8}, e.price.raw());
        t.put(e.match, 8);
    }
};

bool replay(Bytes input, std::size_t frames, Trace& trace) {
    Receiver receiver{trace};
    const auto r = itch::parse(input, receiver);
    return r.consumed == input.size() && !r.end_of_session && !r.unknown && !r.malformed &&
           r.messages == frames;
}
