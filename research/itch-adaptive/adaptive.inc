// Included in a temporary compiler after the size-table patch.
// Reuse the existing sparse table and checked pointer loop verbatim for runs.
#define FF_SKIP_STYLE 3
#include "../itch-sparse/skip.inc"

constexpr bool use_window = FF_USE_WINDOW != 0;
constexpr auto terminal_return = use_window ? "return true;" : "return summary;";

void append_adaptive_start(std::string& output, const ffir_v1& ir) {
  append_skip_lengths(output, ir);
  if (!use_window) {
    append_line(output, 1U, "for (;;) {");
    return;
  }
  // A window owns frame starts. Use the entire span for framing and callbacks.
  // Each specialization has a fixed policy throughout the inner loop.
  output += R"(  const auto block = [&]<bool scan>(std::size_t end) noexcept {
    do {
      if constexpr (scan) {
        if (input.size() - position >= 257U &&
            input.size() <= static_cast<std::size_t>(PTRDIFF_MAX)) {
          const auto* p = input.data() + position;
          const auto bound = input.size() - 257U;
          const auto* last = input.data() + (bound < end ? bound : end - 1U);
          std::size_t skipped{};
          while (p <= last) {
            const auto low = std::to_integer<unsigned char>(p[1]);
            const auto high = std::to_integer<unsigned char>(p[0]);
            if (low == 0U || high != 0U) [[unlikely]]
              break;
            if (skip_lengths[std::to_integer<unsigned char>(p[2])] != low) [[unlikely]]
              break;
            p += 2U + static_cast<std::size_t>(low);
            ++skipped;
          }
          summary.frames_seen += skipped;
          summary.known_messages_skipped += skipped;
          position = static_cast<std::size_t>(p - input.data());
          if (position >= end)
            break;
        }
      }
)";
}

void append_adaptive_end(std::string& output) {
  if (!use_window) {
    append_line(output, 1U, "}");
    return;
  }
  output += R"(    } while (position < end);
    return false;
  };

  bool sparse = false;
  for (;;) {
    const auto first = summary.frames_seen;
    const auto emitted = summary.events_emitted;
    const auto left = input.size() - position;
    const auto end = position + (left < 8192U ? left : 8192U);
    if (sparse ? block.template operator()<true>(end)
               : block.template operator()<false>(end))
      return summary;
    sparse = summary.events_emitted - emitted <= (summary.frames_seen - first) / 8U;
  }
)";
}

void indent_adaptive_body(std::string& output, std::size_t start) {
  const auto body = output.substr(start);
  output.resize(start);
  bool newline = true;
  for (const char ch : body) {
    if (newline && ch != '\n')
      output += "  ";
    output += ch;
    newline = ch == '\n';
  }
}
