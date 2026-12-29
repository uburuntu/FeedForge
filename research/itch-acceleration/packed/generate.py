#!/usr/bin/env python3
"""Specialize the checked table headers in a separate research build directory."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
from textwrap import indent

ORDERS = Path("feedforge/generated/nasdaq/itch50_order_events.hpp")
MATCHES = Path("itch50_matches.hpp")
PINS = {
    ORDERS: "ea96e15de0a31df78d626c769c840759b38e20f3a956ed0e95ad8bcede3f3cd4",
    MATCHES: "1217f04c0e42751e0309a8035fd8961311daaac859ca025aa6de7bd654704078",
}
VARIANTS = ("split", "simd", "hint", "both")

# Replace two adjacent fields in each already size-checked handler. Orders
# consume the reference following the timestamp. Matches omit that field.
LOCATE = r"        event\.stock_locate = [^\n]+;\n"
STAMP = r"        event\.timestamp = [^\n]+;\n"
REFERENCE = r"        event\.(?P<ref>(?:original_)?order_reference_number) = [^\n]+;\n"

SPLIT = """static_assert(expected_size >= 11U);
std::uint16_t first;
std::uint32_t last;
std::memcpy(&first, payload.data() + 5U, sizeof(first));
std::memcpy(&last, payload.data() + 7U, sizeof(last));
event.timestamp = feedforge::timestamp_ns{
    (static_cast<std::uint64_t>(__builtin_bswap16(first)) << 32U) | __builtin_bswap32(last)};
"""

HINT = """    if (available > 512U)
      __builtin_prefetch(input.data() + position + 512U, 0, 3);
"""


def packed(order_field):
    """PSHUFB uses source byte indices in little-endian destination order."""
    start = 3 if order_field else 0
    # Byte offsets within the original payload, including its tag.
    clock = list(range(10, 4, -1))
    second = list(range(18, 10, -1)) if order_field else [2, 1]

    def indices(offsets):
        lane = [offset - start for offset in offsets]
        if not all(0 <= i < 16 for i in lane):
            raise ValueError("projected field outside 16-byte window")
        # Setting bit 7 requests a zero byte, including both high timestamp bytes.
        return ", ".join(map(str, lane + [-1] * (8 - len(lane))))

    code = f"""static_assert(expected_size >= {start + 16}U);
__m128i wire;
std::memcpy(&wire, payload.data() + {start}U, sizeof(wire));
const __m128i mask = _mm_setr_epi8({indices(clock)},
                                   {indices(second)});
const __m128i unpacked = _mm_shuffle_epi8(wire, mask);
event.timestamp = feedforge::timestamp_ns{{
    static_cast<std::uint64_t>(_mm_cvtsi128_si64(unpacked))}};
"""
    if order_field:
        return code + f"""event.{order_field} = feedforge::order_reference_number{{
    static_cast<std::uint64_t>(_mm_cvtsi128_si64(_mm_srli_si128(unpacked, 8)))}};
"""
    return code + """event.stock_locate = feedforge::stock_locate{
    static_cast<std::uint16_t>(_mm_extract_epi16(unpacked, 4))};
"""


def transform(source, path, lane):
    if lane not in VARIANTS or path not in PINS:
        raise ValueError("unexpected packed variant")
    vector = lane in ("simd", "both")
    if vector:
        source = source.replace("#include <array>", "#include <tmmintrin.h>\n#include <array>", 1)
    if vector or lane == "split":
        pattern = STAMP
        if vector:
            pattern = STAMP + REFERENCE if path == ORDERS else LOCATE + STAMP

        def specialize(match):
            code = packed(match.groupdict().get("ref")) if vector else SPLIT
            # Only specialize the portable profile used by this replay build.
            # Preserve custom profiles and their field-load order verbatim.
            return ("        if constexpr (std::is_same_v<Implementation, "
                    "feedforge::profile::portable_checked>) {\n"
                    + indent(code, "          ") + "        } else {\n"
                    + indent(match.group(), "  ") + "        }\n")

        source, count = re.subn(pattern, specialize, source)
        if count != (8 if path == ORDERS else 3):
            raise ValueError("unexpected generated field sequence")
    if lane in ("hint", "both"):
        pos = "    const std::size_t frame_offset = position;\n"
        if source.count(pos) != 1:
            raise ValueError("expected one BinaryFILE cursor")
        source = source.replace(pos, HINT + pos)
    return f"// Research build {lane}, Linux x86-64 with SSSE3.\n" + source


def generate(headers: Path, out: Path):
    sources = {}
    for path, checksum in PINS.items():
        data = (headers / "table" / path).read_bytes()
        if sha256(data).hexdigest() != checksum:
            raise ValueError(f"unexpected table header {path}")
        sources[path] = data.decode("utf-8")
    out.mkdir(parents=True, exist_ok=False)
    for lane in VARIANTS:
        for path, source in sources.items():
            target = out / lane / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(transform(source, path, lane), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headers", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    generate(args.headers, args.out)
