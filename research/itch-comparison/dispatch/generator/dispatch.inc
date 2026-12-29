// Included inside emit_cpp.cpp's anonymous namespace in a disposable build only.
// Both strategies change partial projections. Framing and chunked replay stay stock.
#if defined(STUDY_UNIFIED) == defined(STUDY_HOT)
#error "Choose exactly one experimental emitter"
#endif
#ifdef STUDY_UNIFIED
constexpr bool study_unified = true;
#else
constexpr bool study_unified = false;
#endif

void append_delivery(std::string& output, const ffir_event_v1& event) {
  append_line(output, 4U, event.event + " event{};");
  for (const auto& field : event.fields) {
    append_field_load(output, field);
  }
  append_line(output, 4U, "if (sink(event) == feedforge::flow::stop) {");
  append_outcome(output, 5U, "stopped", "message_type", "expected_size", "actual_size");
  append_line(output, 4U, "}");
  append_outcome(output, 4U, "emitted", "message_type", "expected_size", "actual_size");
}

// A zero entry denotes unknown. All known sizes fit in 16 bits and are nonzero.
// A zero upper half denotes a checked skip. IDs 1..N are dense in FFIR order.
void append_unified(std::string& output, const ffir_v1& ir) {
  append_line(output, 2U, "static constexpr auto routes = [] {");
  append_line(output, 3U, "std::array<std::uint32_t, 256> table{};");
  append_line(output, 3U, "for (const auto& entry : pipeline_metadata::known_messages) {");
  append_line(output, 4U,
              "table[std::to_integer<unsigned char>(entry.discriminator)] = entry.size;");
  append_line(output, 3U, "}");
  const auto& events = ir.pipeline.events;
  for (std::size_t i = 0; i < events.size(); ++i) {
    append_line(output, 3U,
                "table[" + byte_literal(events[i].source_discriminator) + "] |= std::uint32_t{" +
                    std::to_string(i + 1) + "U} << 16U;");
  }
  append_line(output, 3U, "return table;");
  append_line(output, 2U, "}();");
  append_line(output, 2U, "const auto route = routes[discriminator];");
  append_line(output, 2U, "if (route == 0U) {");
  append_outcome(output, 3U,
                 ir.pipeline.unknown_messages == "skip" ? "unknown_skipped"
                                                        : "unknown_message_type",
                 "message_type", "std::uint16_t{0U}", "actual_size");
  append_line(output, 2U, "}");
  append_line(output, 2U, "const auto expected_size = static_cast<std::uint16_t>(route);");
  append_line(output, 2U, "if (actual_size != static_cast<std::size_t>(expected_size)) {");
  append_outcome(output, 3U, "invalid_message_size", "message_type", "expected_size",
                 "actual_size");
  append_line(output, 2U, "}");
  append_line(output, 2U, "switch (route >> 16U) {");
  for (std::size_t i = 0; i < events.size(); ++i) {
    append_line(output, 3U, "case " + std::to_string(i + 1) + "U: {");
    append_delivery(output, events[i]);
    append_line(output, 3U, "}");
  }
  append_line(output, 3U, "default:");
  append_outcome(output, 4U, "known_unselected_skipped", "message_type", "expected_size",
                 "actual_size");
  append_line(output, 2U, "}");
}

// Peel the same two historically frequent tags for both projections. The
// schema supplies sizes, and the projection alone determines emit vs skip.
constexpr std::array<std::uint8_t, 2> hot_tags{'A', 'D'};

bool hot_tag(std::uint8_t tag) {
  return !study_unified && std::ranges::find(hot_tags, tag) != hot_tags.end();
}

void append_hot_paths(std::string& output, const ffir_v1& ir) {
  for (const auto tag : hot_tags) {
    const auto* message = find_message(ir, tag);
    if (message == nullptr) {
      continue;
    }
    append_line(output, 2U, "if (discriminator == " + byte_literal(tag) + ") {");
    append_line(output, 3U,
                "constexpr std::uint16_t expected_size{" + std::to_string(message->size) + "U};");
    append_line(output, 3U, "if (actual_size != static_cast<std::size_t>(expected_size)) {");
    append_outcome(output, 4U, "invalid_message_size", "message_type", "expected_size",
                   "actual_size");
    append_line(output, 3U, "} else {");
    const auto event =
        std::ranges::find(ir.pipeline.events, tag, &ffir_event_v1::source_discriminator);
    if (event == ir.pipeline.events.end()) {
      append_outcome(output, 4U, "known_unselected_skipped", "message_type", "expected_size",
                     "actual_size");
    } else {
      append_delivery(output, *event);
    }
    append_line(output, 3U, "}");
    append_line(output, 2U, "}");
  }
}
