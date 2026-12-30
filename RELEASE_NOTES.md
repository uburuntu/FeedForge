# FeedForge v1.2.0

FeedForge can now choose whether to inline the generated replay visitor
using the code your C++ compiler produced for your callback. The decision
happens at build time. There are no new runtime branches, counters or
calibration passes.

## Choose a policy

For a partial `replay_checked` pipeline with shared loads, such as
[the matches example](https://github.com/uburuntu/FeedForge/blob/v1.2.0/pipelines/matches.toml),
choose one of three modes.

| Policy | `feedforge_generate()` | `feedforgec compile` |
|---|---|---|
| Keep ordinary v1.1 generation | Omit both options | Omit both options |
| Request inlining of the generated visitor | `INLINE_VISITOR` | `--inline-visitor` |
| Inspect the optimized consumer first | `VISITOR_PROBE matches_probe` | `--visitor-symbols visitor.nm` |

The probe compiles one extra translation unit. It looks for an outlined
visitor in one unambiguous replay instantiation and otherwise keeps the
ordinary header. Use a native Linux ELF64 single-configuration build,
GNU `nm` and an optimized non-LTO object. Use the same final header across
your program. A symbol alone cannot prove a speedup. Compare your actual
sink and input mix before adopting a policy.

[CMake walkthrough](https://github.com/uburuntu/FeedForge/blob/v1.2.0/docs/adoption.md#choosing-a-replay-visitor) · [CLI recipe](https://github.com/uburuntu/FeedForge/blob/v1.2.0/docs/compiler-cli.md#choose-from-the-consumer-object)

## What we measured

The adaptive builds reproduced the complete v1.1 executables for uniform
arithmetic on Clang 19 and GCC 14. They reproduced the forced-inline
executables for Clang's two larger callbacks. GCC kept ordinary generation
in all three cases.

On fully selected synthetic Clang inputs the varied and stateful callbacks
used 20.0% and 32.4% less time than v1.1 in the median paired comparison,
and 13.7% and 21.5% less than itch-book. Neither callback cleared the
strict lead criteria against both controls. Six of eight uniform cases
missed the 5% timing target even with identical executables. The shared
x86-64 VM recorded 36–38% stolen CPU time. Treat these as exploratory
throughput results. They cannot establish individual event latency.

[Chart and trade-offs](https://github.com/uburuntu/FeedForge/tree/v1.2.0/research/itch-visitor) · [All sessions](https://github.com/uburuntu/FeedForge/blob/v1.2.0/research/itch-visitor/RESULTS.md) · [Raw data](https://github.com/uburuntu/FeedForge/blob/v1.2.0/research/itch-visitor/measurements.zip)

## Compatibility and verification

- The C++23 host compiler still emits C++20 headers. Both bundled
  headers keep `portable_checked`. Schema, pipeline and FFIR formats,
  runtime API epoch 1 revision 1 and the minimum runtime requirements
  for both profiles are unchanged.
- Rebuild consumers after upgrading. FeedForge provides source compatibility
  within the 1.x series and makes no binary ABI guarantee.
- Download the two `feedforge-v1.2.0-source` archives and `SHA256SUMS`
  from the release assets. Run `sha256sum -c SHA256SUMS` in that directory.

[Compatibility](https://github.com/uburuntu/FeedForge/blob/v1.2.0/docs/compatibility.md) · [Previous release](https://github.com/uburuntu/FeedForge/releases/tag/v1.1.0) · [Full changes](https://github.com/uburuntu/FeedForge/compare/v1.1.0...v1.2.0)
