// Include only in the disposable study compiler, inside emit_cpp.cpp's anonymous namespace.
#if FF_SKIP_STYLE < 1 || FF_SKIP_STYLE > 3
#error "Select 1 (gate), 2 (offset) or 3 (cursor)"
#endif

// Zero always means "let the original decoder decide". In particular, selected
// messages sharing their length with an unselected message cannot be skipped.
void append_skip_lengths(std::string& output, const ffir_v1& ir) {
  append_line(output, 1U, "static constexpr auto skip_lengths = [] {");
  append_line(output, 2U, "std::array<std::uint8_t, 256> sizes{};");
  for (const auto& m : ir.schema.messages) {
    if (m.size <= 255U &&
        std::ranges::find(ir.pipeline.events, m.discriminator,
                          &ffir_event_v1::source_discriminator) == ir.pipeline.events.end()) {
      append_line(output, 2U,
                  "sizes[" + byte_literal(m.discriminator) + "] = " + std::to_string(m.size) +
                      "U;");
    }
  }
  append_line(output, 2U, "return sizes;");
  append_line(output, 1U, "}();");
}

// Gate only after the usual zero-marker and complete-frame checks.
void append_skip_gate(std::string& output) {
  if constexpr (FF_SKIP_STYLE == 1) {
    output += R"(    const auto tag = std::to_integer<unsigned char>(input[position + 2U]);
    if (skip_lengths[tag] == payload_size) {
      position += 2U + static_cast<std::size_t>(payload_size);
      ++summary.frames_seen;
      ++summary.known_messages_skipped;
      continue;
    }
)";
  }
}

// Admit only nonempty, complete, short messages in the inner loop. A miss
// leaves the current prefix untouched for the original checked decoder.
void append_skip_run(std::string& output) {
  if constexpr (FF_SKIP_STYLE == 1) {
    return;
  }
  if constexpr (FF_SKIP_STYLE == 3) {
    output += R"(    if (input.size() - position >= 257U &&
        input.size() <= static_cast<std::size_t>(PTRDIFF_MAX)) {
      const auto* p = input.data() + position;
      const auto* last = input.data() + (input.size() - 257U);
      std::size_t skipped{};
      while (p <= last) {
)";
  } else {
    output += R"(    {
      std::size_t skipped{};
      while (input.size() - position >= 257U) {
        const auto* p = input.data() + position;
)";
  }
  output += R"(        const auto low = std::to_integer<unsigned char>(p[1]);
        const auto high = std::to_integer<unsigned char>(p[0]);
        if (low == 0U || high != 0U) [[unlikely]]
          break;
        if (skip_lengths[std::to_integer<unsigned char>(p[2])] != low) [[unlikely]]
          break;
)";
  if constexpr (FF_SKIP_STYLE == 3) {
    append_line(output, 4U, "p += 2U + static_cast<std::size_t>(low);");
  } else {
    append_line(output, 4U, "position += 2U + static_cast<std::size_t>(low);");
  }
  output += R"(        ++skipped;
      }
      summary.frames_seen += skipped;
      summary.known_messages_skipped += skipped;
)";
  if constexpr (FF_SKIP_STYLE == 3) {
    append_line(output, 3U, "position = static_cast<std::size_t>(p - input.data());");
  }
  append_line(output, 2U, "}");
}
