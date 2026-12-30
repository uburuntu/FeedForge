#pragma once

#include <string>
#include <string_view>

namespace feedforge::compiler {

// GNU nm -S -C --defined-only on one optimized, non-LTO Linux object.
// An unrecognized layout is never a reason to request stronger inlining.
[[nodiscard]] inline bool outlined_visitor(std::string_view report,
                                           const std::string_view cpp_namespace) {
  constexpr std::string_view summary = "feedforge::replay_summary ";
  constexpr std::string_view call =
      "::{lambda(unsigned char, std::byte const*, feedforge::profile::detail::replay_route)#1}"
      "::operator()(unsigned char, std::byte const*, feedforge::profile::detail::replay_route) "
      "const";
  const auto prefix = std::string(cpp_namespace) + "::replay_binary_file<";
  std::string_view outer, route, visitor;
  while (!report.empty()) {
    const auto end = report.find('\n');
    auto line = report.substr(0, end);
    report.remove_prefix(end == report.npos ? report.size() : end + 1U);
    if (line.ends_with('\r')) {
      line.remove_suffix(1U);
    }
    // Two 16-digit hexadecimal fields, symbol class and demangled name.
    if (line.size() < 37U || line[16] != ' ' || line[33] != ' ' || line[35] != ' ') {
      continue;
    }
    constexpr std::string_view hex = "0123456789abcdefABCDEF";
    if (line.substr(0, 16).find_first_not_of(hex) != line.npos ||
        line.substr(17, 16).find_first_not_of(hex) != line.npos ||
        line.substr(17, 16) == "0000000000000000") {
      continue;
    }
    const char kind = line[34];
    line.remove_prefix(36);
    const bool function = kind == 'W' || kind == 'T' || kind == 't';
    if (function && line.starts_with(summary)) {
      line.remove_prefix(summary.size());
      if (line.starts_with(prefix)) {
        if (!outer.empty()) {
          return false;
        }
        outer = line;
      }
    } else if (line.starts_with(prefix)) {
      if ((kind == 'V' || kind == 'u' || kind == 'r') && line.ends_with("::routes")) {
        if (!route.empty()) {
          return false;
        }
        route = line.substr(0, line.size() - std::string_view{"::routes"}.size());
      } else if (function && line.ends_with(call)) {
        if (!visitor.empty()) {
          return false;
        }
        visitor = line.substr(0, line.size() - call.size());
      }
    }
  }
  return !outer.empty() && outer == route && outer == visitor;
}

} // namespace feedforge::compiler
