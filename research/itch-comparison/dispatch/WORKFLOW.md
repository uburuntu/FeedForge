# Audit the dispatch experiment

[Results](README.md) · [Sampling protocol](PROTOCOL.md) · [C++ replay test](conformance/replay.cpp) · [Offline verifier](evidence.py)

Start at the root of the [staged v1.0 study](../../README.md#verify-the-v10-studies) with Python 3.11 or newer. These commands use the standard library.

```sh
cd research/itch-comparison
python3 dispatch/lab.py verify
```

The [Linux baseline](baseline/linux-x86_64.zip) contains the original plan, 2,200 raw process records, summary and checksums from [the collection revision](https://github.com/uburuntu/FeedForge/tree/2b69524249f77acf287f4013cec5abd94ff7662f). The four files are unchanged. The ZIP excludes binaries, disassembly, Callgrind profiles and generated traffic.

The verifier checks the inputs, source and header fingerprints, compiler flags, validation results, process order, observer words, calibration and measured batches. It rebuilds all 220 estimates and their warnings, renders [the sweep](../../../assets/selectivity.svg) and [all strategies](strategies.svg) in a temporary directory and compares both with Git. The printed table includes both projections at both historical tag frequencies.

**Read the paired ratio carefully.** On the GCC December orders control the table had a lower median time, yet it took less time in just three of ten paired blocks. The paired ratio was 1.038. Which block a run belonged to matters on this noisy VM. See [all five builds](README.md#all-five-builds) for dispersion and the identical-binary control.

## Check the decoder

A faster decoder must report the same events, errors, offsets and early stops. For a local correctness run, use Git with GitHub access and a C++23 toolchain with ASan and UBSan. On Linux set `CXX` to GCC 14 or a suitable Clang with a recent standard library. On native Apple silicon the runner selects AppleClang through `xcrun`. Use a new work path.

```sh
python3 -m unittest -q
python3 -m unittest discover -s dispatch -q
python3 dispatch/lab.py check --work results/check --jobs 2
```

The build fetches pinned toml++, creates eight headers in isolation and checks all 20 input files. The generated-input unit test skipped by discovery runs here. No benchmark samples are retained.

| Check | What a failure would mean |
|---|---|
| [Independent C++20 model](conformance/replay.cpp) | The observed callbacks or replay state disagree with a model that rereads the original input prefix. |
| [Cross-strategy transcripts](conformance/check.py) | The ordered bytes or summary fields differ from the stock switch or the [GCC and Clang reference](baseline/conformance.json). |
| [Outcome matrix](build.py) | A combination of tag, payload length and consumer decision gave the wrong result, including a skipped record with a bad length. |
| [Replay traces and observer](../reference.py) | The sanitizer trace, zero-allocation probe or optimized observer failed on at least one applicable input. |

Per compiler the C++20 test exercises **10,172 one-shot cases, 43,036 chunk schedules and 7,790,368 push calls** across four strategies and two projections. It includes every truncation and two-part split of a fixture session, deterministic random payloads, empty pushes, scratch limits and calls after finish. The 12 summary fields and accumulated callback bytes are checked after every push. The harness overwrites each chunk immediately so retaining a view into the caller's data can break the test. The fifth treatment changes a compiler flag on the stock header and participates in the separate 110 build/workload checks.

To repeat only the C++ replay tests after a check, reuse the generated headers.

```sh
python3 dispatch/conformance/check.py --headers results/check/headers --jobs 2
```

## Collect on an M5

This is an exploratory replication. The question is whether the 512-byte lookup still helps sparse traffic on AppleClang and what happens to broad order flow. Preserve losses and noisy runs. No M5 measurement is included in this checkout.

Run these commands from `research/itch-comparison` in a [clean historical worktree](../../README.md#repeat-a-historical-collection). Use native arm64 Python 3.11+, recent Xcode command line tools with C++23 `std::expected`, Git and network access to the pinned dependencies. Connect AC power, turn off Low Power Mode and close busy applications. Keep the laptop on a hard surface and leave it idle throughout. The command reads power settings and leaves them unchanged.

```sh
caffeinate -i python3 dispatch/lab.py m5 --work results/m5 --jobs 2
python3 dispatch/lab.py verify results/m5/FeedForge-M5-evidence.zip --require-peers
python3 dispatch/lab.py compare --apple results/m5/FeedForge-M5-evidence.zip --out results/review
```

All compilation precedes timing. Each timed suite starts after five idle minutes. The pilot uses foreground scheduling with macOS choosing the cores. It makes no assumptions about performance core residency or frequency.

| Experiment | Schedule | Evidence |
|---|---|---|
| Dispatch | 22 workloads × 10 blocks × 5 builds | 1,100 process records and 440 power snapshots |
| [Six decoder paths](../README.md) | 8 workloads × 3 sessions × 6 blocks × 6 paths | 864 process records and 288 snapshots |
| [Field order](../codegen.py) | Narrow, wide and reordered | Observer check and three assembly listings |

The dispatch collector generates the full two-compiler order before selecting Clang. This preserves the exact 1,100-slot subsequence and all position and predecessor balances. Calibration, warmups, observer and treatment flags follow the [Linux protocol](PROTOCOL.md#sampling). The peer experiment keeps its own source revisions and protocol. Neither suite includes a hardware-counter session.

The collector requires a new work directory. Keep interrupted attempts and record the reason before restarting from the beginning. It never replaces a failed process or drops a slow block. If peers fail, the runner attempts to save a dispatch-only ZIP and exits with status 2. An explicit `--dispatch-only` omits the peer and field-order stages. For that ZIP omit `--require-peers`. The supplementary field check can fail independently and is recorded in `NOTES.md`.

## Review the evidence

`verify` and `compare` accept a ZIP directly. They never execute code from the archive. They check manifest coverage and rebuild the reported estimates. Checksums provide consistency checks. They cannot prove that an experiment happened or authenticate a sender. To test the decoder itself use `check`. Run the verifier at the same study revision as collection.

- **`report.md`** shows the controls and both input orders at all nine selection rates. A value of 0.80 means 20% less time than the switch within that host, workload and toolchain.
- **`comparison.csv`** contains all 330 estimates, including controls, ties, dispersion and counts of flagged processes. A process can trigger several warnings. All its measurements still contribute.
- **`peers/report.md`** lives inside a full ZIP. Review the six paths separately. Compare emitted event counts and identical input hashes before comparing throughput.
- **`dispatch/plan.json`** links each executable to its [Mach-O section hash](macho.py), tool reports and static branch sites. A missing replay span can indicate inlining or ambiguous symbols. Spans may include padding. Hardware branch misses cannot be inferred from these counts.

The ZIP excludes executables, generated streams and dependency trees. The exporter filters power records and checks for home paths. Inspect `NOTES.md` and the exported files before sharing. Record outside interference, battery transitions and unavailable readings separately. Missing thermal readings remain unknown.

A Linux VM and an OS-scheduled laptop differ in processor, compiler, runtime and operating system. Interpret changes in the table's **within-host** paired effect. These sustained, in-memory measurements cannot establish message-level tail latency or a portable dispatch threshold.
