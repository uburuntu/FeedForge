# Why does an unselected record cost so much?

Only 27,474 of the 1,048,576 frames in the synthetic December mix reach the E/C/P consumer. Reading the timestamp faster cannot remove work on the other 1,021,102 records. Both parsers still need to recognize skipped tags and check their exact lengths.

## Follow the indirect jump

The generated switch dispatches selected tags to their field readers. A second switch handles the remaining sizes. In the [previous comparison](../itch-acceleration/README.md) the linked GCC 14.2 replay uses a table of **code offsets** for that fallback. It reads a signed offset, adds the base and jumps to the tag-specific size check. Clang 19.1 merges dispatch into one indirect jump for all tags.

[itch-book's wire_length](https://github.com/groovg/itch-book/blob/b502b002abf650760b79c010b3ae3a8f82896ae8/include/itch/messages.hpp#L18-L46) is also a C++ switch. It returns a number. GCC lowers that to an unsigned range check and a **byte lookup** spanning tags A through h. Clang checks the range and a tag bitset and compares against a table of 64-bit lengths. Both compilers can eliminate unused callbacks. Neither linked itch-book replay takes an indirect branch in these two inputs.

The following are simulations of the three controls from the earlier comparison. We ran the same executables through [mechanism.py](mechanism.py) on both permutations. The columns on the right are **modeled indirect misses per 1,000 input frames**. Ir counts executed guest instructions per frame. Bi counts indirect branches per frame.

| Compiler | Replay | Ir | Bi | Shuffled | Grouped |
|---|---|---:|---:|---:|---:|
| GCC | Switch | 41.59 | 0.974 | 584.77 | 40.70 |
| GCC | Size table | 34.80 | 0 | 0 | 0 |
| GCC | itch-book | 31.87 | 0 | 0 | 0 |
| Clang | Switch | 36.79 | 1.000 | 620.68 | 51.82 |
| Clang | Size table | 39.43 | 0 | 0 | 0 |
| Clang | itch-book | 37.01 | 0 | 0 | 0 |

With GCC, the single jump at offset 0xfa inside the original replay executes exactly once per skipped frame. With Clang, the jump at offset 0xdb executes once per frame. Grouping the same records by tag within 128-frame blocks leaves the dynamic instruction and indirect branch counts unchanged and makes the next jump target much easier for the simulator to predict. The corresponding native gap narrows. Clang's size-table build even executes *more* instructions than the original. This combination supports the dispatch explanation. The simulated misses do not establish how many cycles this processor lost.

## Why a size table still leaves work

The fallback table avoids the indirect branch, but the decoder first tests the selected tags. It must distinguish an unknown type from a length mismatch. In GCC's table lowering the common skip path separately tests the lookup result for zero and then compares it to the payload length. The linked itch-book code compares the lengths first. It only needs to distinguish malformed and unknown on a mismatch. On the December input GCC performs 8.93 conditional branches per frame for the fallback table and 7.95 for itch-book.

An alternative is to encode the exact size **only for known unselected tags**. After the bounds and end-marker checks, a nonzero frame length matching that entry proves that this record is safe to skip. Zero entries route selected and unknown messages to the existing decoder. All mismatches still need full error handling. The order of reads matters because a callback may stop the stream or modify a later record before the next iteration.

## Reproduce the attribution

Use the unstripped Linux x86-64 executables from a local build, GNU binutils and Valgrind 3.24. For the earlier comparison, from this directory after its build:

```sh
b=../itch-acceleration/results/build
python3 mechanism.py --bin "$b/packed" --inputs "$b/inputs" --out results/controls --jobs 3
python3 -c 'import mechanism as m; m.verify(m.Path("results/controls"))'
```

Use a fresh output directory. Add paths with `--lanes switch table book ...` and change the binary filename template with `--pattern` when needed. The script checks the input digest, counts and four observer words. Each invocation makes three full calls to the same replay function, comprising the untimed check, one calibration and one sample. Discard the instrumented durations. Each profile must reconcile the inclusive costs of the three matching call edges with both the summary and total event counts. Per-frame rates divide those totals by 3,145,728. Callgrind's branch model has different predictor state and capabilities from a physical CPU.

The output contains the linked replay assembly, instruction-level profiles with local paths and process IDs removed, and `mechanism.json`. Static counts describe the replay symbol itself. Dynamic totals include callees. The `sites` array attributes indirect events inside the symbol by linked address. A missing or ambiguous standalone symbol produces an unavailable row. The offline verifier recomputes metrics from those files without invoking any executable under test.
