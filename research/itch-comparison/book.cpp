#include "verify.hpp"
#include <itch/parser.hpp>

struct Receiver {
  Trace& t;
#ifdef ITCH_MATCHES
  void on_execute(const itch::OrderExecuted& e) {
    t.match('E', e.hdr.locate, e.hdr.timestamp, e.shares, e.match);
  }
  void on_execute_price(const itch::OrderExecutedPrice& e) {
    t.match('C', e.hdr.locate, e.hdr.timestamp, e.shares, e.match);
  }
  void on_trade(const itch::Trade& e) {
    t.match('P', e.hdr.locate, e.hdr.timestamp, e.shares, e.match);
  }
#else
  void begin(char tag, const itch::Header& h, std::uint64_t ref) {
    t.begin(tag, h.locate, h.timestamp, ref);
  }
  void on_add(const itch::AddOrder& e) {
    begin(e.attributed ? 'F' : 'A', e.hdr, e.ref);
    t.details(static_cast<char>(e.side), e.shares, {e.stock.raw.data(), 8}, e.price.raw());
    if (e.attributed)
      t.text<std::uint32_t>(8, {e.mpid.raw.data(), 4});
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
    t.put(4, e.shares, 4);
  }
  void on_delete(const itch::OrderDelete& e) { begin('D', e.hdr, e.ref); }
  void on_replace(const itch::OrderReplace& e) {
    begin('U', e.hdr, e.old_ref);
    t.replace(e.new_ref, e.shares, e.price.raw());
  }
  void on_trade(const itch::Trade& e) {
    begin('P', e.hdr, e.ref);
    t.details(static_cast<char>(e.side), e.shares, {e.stock.raw.data(), 8}, e.price.raw());
    t.put(8, e.match, 8);
  }
#endif
};

auto prepare(Trace& trace) {
  return [receiver = Receiver{trace}](Bytes input, std::size_t frames) mutable {
    const auto r = itch::parse(input, receiver);
    return r.consumed == input.size() && !r.end_of_session && !r.unknown && !r.malformed &&
           r.messages == frames;
  };
}

#include "driver.hpp"
