#include "verify.hpp"
#include <itch/decoder.hpp>

struct Receiver : itch::NullHandler {
    Trace& t;
    explicit Receiver(Trace& trace) : t(trace) {}
    void on_unknown(std::uint8_t tag, Bytes) {
        t.unknown.push_back(static_cast<char>(tag));
    }
    void begin(char tag, const itch::Header& h, std::uint64_t ref) {
        t.begin(tag, h.stock_locate, h.timestamp, ref);
    }
    void on_add_order(const itch::AddOrder& e) {
        begin('A', e.hdr, e.order_ref);
        t.details(e.side, e.shares, e.stock, e.price.raw);
    }
    void on_add_order_mpid(const itch::AddOrderMpid& e) {
        begin('F', e.hdr, e.order_ref);
        t.details(e.side, e.shares, e.stock, e.price.raw);
        t.text(e.attribution, 4);
    }
    void on_order_executed(const itch::OrderExecuted& e) {
        begin('E', e.hdr, e.order_ref);
        t.execution(e.executed_shares, e.match_number);
    }
    void on_order_executed_with_price(const itch::OrderExecutedWithPrice& e) {
        begin('C', e.hdr, e.order_ref);
        t.execution(e.executed_shares, e.match_number);
        t.priced(e.printable, e.price.raw);
    }
    void on_order_cancel(const itch::OrderCancel& e) {
        begin('X', e.hdr, e.order_ref);
        t.put(e.cancelled_shares, 4);
    }
    void on_order_delete(const itch::OrderDelete& e) { begin('D', e.hdr, e.order_ref); }
    void on_order_replace(const itch::OrderReplace& e) {
        begin('U', e.hdr, e.original_order_ref);
        t.replace(e.new_order_ref, e.shares, e.price.raw);
    }
    void on_trade(const itch::TradeNonCross& e) {
        begin('P', e.hdr, e.order_ref);
        t.details(e.side, e.shares, e.stock, e.price.raw);
        t.put(e.match_number, 8);
    }
};

bool replay(Bytes input, std::size_t frames, Trace& trace) {
    Receiver receiver{trace};
    const auto r = itch::Decoder{receiver}.decode_bulk(input);
    return r.stop == itch::FrameStop::CleanEof && !r.limit_reached && !r.length_mismatch &&
           r.bytes_consumed == input.size() && r.frames == frames &&
           r.unknown_type == trace.unknown.size() && r.messages + r.unknown_type == frames;
}
