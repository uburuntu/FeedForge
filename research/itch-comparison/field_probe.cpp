// Compile this *same* translation unit twice with either generation of
// itch50_matches.hpp. Use the identical observer in both compilations.
#include "itch50_matches.hpp"

#include <bit>
#include <cstddef>
#include <cstdint>
#include <span>

struct Observer {
    std::uint64_t sum{};
    template<class Event>
    feedforge::flow operator()(const Event& e) noexcept {
        constexpr char type = static_cast<char>(Event::source_discriminator);
        const auto quantity = [&] {
            if constexpr (type == 'P') return e.shares.value;
            else return e.executed_shares.value;
        }();
        sum = std::rotl(sum, 7) + e.timestamp.value + e.stock_locate.value;
        sum ^= std::rotl(e.match_number.value, 11) ^ (std::uint64_t{quantity} << 8) ^ type;
        return feedforge::flow::continue_;
    }
};

// No clocks, input generation, external data, or per-event calls across a
// library boundary. The whole-buffer observer makes all four fields live.
extern "C" std::uint64_t observe(const std::byte* data, std::size_t size, std::uint64_t* count) {
    Observer o;
    const auto r = study::itch50_matches::replay_binary_file(std::span{data, size}, o);
    *count = r.events_emitted;
    return r.status == feedforge::replay_status::incomplete && r.bytes_consumed == size
               ? o.sum : ~std::uint64_t{};
}
