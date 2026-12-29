// Included only by the disposable research compiler.
#define FF_SKIP_STYLE 3
#include "../itch-sparse/skip.inc"

constexpr bool share_loads = FF_DENSE_STYLE != 1;
constexpr bool native_loads = FF_DENSE_STYLE != 2;

// A narrow lowering rule, independent of the schema's spelling and tag values.
// Fields are already validated to lie within their source message.
bool uniform_matches(const ffir_v1& ir) {
  const auto& events = ir.pipeline.events;
  if (events.size() != 3U)
    return false;
  constexpr logical_kind kinds[]{logical_kind::stock_locate, logical_kind::timestamp_ns,
                                 logical_kind::share_count, logical_kind::match_number};
  constexpr unsigned widths[]{2U, 6U, 4U, 8U};
  for (const auto& e : events) {
    const auto msg = std::ranges::find(ir.schema.messages, e.source_discriminator,
                                       &ffir_message_v1::discriminator);
    if (msg == ir.schema.messages.end() || msg->size > 255U || e.fields.size() != 4U ||
        e.fields[2].offset == 0U)
      return false;
    for (unsigned i = 0; i < 4U; ++i) {
      const auto& f = e.fields[i];
      if (f.physical != physical_kind::unsigned_integer || f.logical != kinds[i] ||
          f.width != widths[i] || (i < 2U && f.offset != events.front().fields[i].offset))
        return false;
    }
  }
  return true;
}

void append_loads(std::string& output, const ffir_event_v1& e, unsigned depth) {
  const auto read = [](unsigned width, const std::string& offset) {
    const auto name = native_loads ? "be" + std::to_string(8U * width)
                                   : "feedforge::profile::portable_checked::load_unsigned<" +
                                         std::to_string(width) + "U>";
    return name + "(body + " + offset + ")";
  };
  const auto timestamp = e.fields[1].offset;
  const auto quantity = share_loads ? "r.quantity" : std::to_string(e.fields[2].offset);
  const auto match = share_loads ? "r.match" : std::to_string(e.fields[3].offset);
  append_line(output, depth,
              "const feedforge::stock_locate loc{static_cast<std::uint16_t>(" +
                  read(2, std::to_string(e.fields[0].offset)) + ")};");
  append_line(output, depth,
              "const feedforge::timestamp_ns ts{(std::uint64_t(" +
                  read(4, std::to_string(timestamp)) + ") << 16U) | " +
                  read(2, std::to_string(timestamp + 4U)) + "};");
  append_line(output, depth,
              "const feedforge::share_count q{static_cast<std::uint32_t>(" + read(4, quantity) +
                  ")};");
  append_line(output, depth, "const feedforge::match_number m{" + read(8, match) + "};");
}

void append_dense(std::string& output, const ffir_v1& ir) {
  if (!uniform_matches(ir))
    return;
  append_skip_lengths(output, ir);
  if constexpr (native_loads) {
    for (const auto width : {16, 32, 64}) {
      const auto n = std::to_string(width);
      append_line(output, 1U, "const auto be" + n + " = [](const std::byte* p) noexcept {");
      append_line(output, 2U, "std::uint" + n + "_t v;");
      append_line(output, 2U, "std::memcpy(&v, p, sizeof v);");
      append_line(output, 2U, "if constexpr (std::endian::native == std::endian::little)");
      append_line(output, 3U, "v = __builtin_bswap" + n + "(v);");
      append_line(output, 2U, "return v;");
      append_line(output, 1U, "};");
    }
  }
  // Zero length means fallback. Zero quantity offset means known and unselected.
  output += R"(  struct route { std::uint8_t length, quantity, match, spare; };
  static constexpr auto routes = [] {
    std::array<route, 256> arr{};
    for (const auto& msg : pipeline_metadata::known_messages) {
      if (msg.size <= 255U)
        arr[std::to_integer<unsigned char>(msg.discriminator)].length =
            static_cast<std::uint8_t>(msg.size);
    }
)";
  const auto& events = ir.pipeline.events;
  for (const auto& e : events) {
    const auto idx = "arr[" + byte_literal(e.source_discriminator) + "]";
    append_line(output, 2U, idx + ".quantity = " + std::to_string(e.fields[2].offset) + "U;");
    append_line(output, 2U, idx + ".match = " + std::to_string(e.fields[3].offset) + "U;");
  }
  output += R"(    return arr;
  }();

  if (input.size() >= 257U && input.size() <= static_cast<std::size_t>(PTRDIFF_MAX)) {
    const auto* p = input.data();
    const auto* last = p + (input.size() - 257U);
    std::size_t frames = 0, events = 0;
    while (p <= last) {
      const auto n = std::to_integer<unsigned char>(p[1]);
      if (n == 0U || p[0] != std::byte{0}) [[unlikely]]
        break;
      const auto tag = std::to_integer<unsigned char>(p[2]);
      const auto r = routes[tag];
      if (r.length != n) [[unlikely]]
        break;
      const auto* body = p + 2;
      p += 2U + n;
      ++frames;
      if (r.quantity == 0U) {
        while (p <= last) {
          const auto low = std::to_integer<unsigned char>(p[1]);
          if (low == 0U || p[0] != std::byte{0}) [[unlikely]]
            break;
          if (low != skip_lengths[std::to_integer<unsigned char>(p[2])]) [[unlikely]]
            break;
          p += low + 2U;
          ++frames;
        }
        continue;
      }
      ++events;
)";
  if constexpr (share_loads)
    append_loads(output, events.front(), 3U);
  append_line(output, 3U, "feedforge::flow result;");
  append_line(output, 3U, "switch (tag) {");
  for (const auto& e : events) {
    // A nonzero quantity offset proves membership in this exhaustive set.
    append_line(output, 4U,
                &e == &events.back() ? "default: {"
                                     : "case " + byte_literal(e.source_discriminator) + ": {");
    if constexpr (!share_loads)
      append_loads(output, e, 5U);
    append_line(output, 5U, e.event + " event{loc, ts, q, m};");
    append_line(output, 5U, "result = sink(event);");
    append_line(output, 5U, "break;");
    append_line(output, 4U, "}");
  }
  output += R"(      }
      if (result == feedforge::flow::stop) {
        summary.frames_seen = frames;
        summary.events_emitted = events;
        summary.known_messages_skipped = frames - events;
        summary.bytes_consumed = static_cast<std::size_t>(p - input.data());
        summary.status = feedforge::replay_status::stopped;
        return summary;
      }
    }
    position = static_cast<std::size_t>(p - input.data());
    summary.frames_seen = frames;
    summary.events_emitted = events;
    summary.known_messages_skipped = frames - events;
  }
)";
}
