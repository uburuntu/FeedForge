# How to share a projection and keep the callback types

The [matches pipeline](../itch-comparison/narrow.toml) asks for four values from three ITCH messages. Two fields stay put and two move. The timestamp occupies six bytes, so each record needs **five** scalar reads.

| Source | Payload | Locate | Time | Shares | Match | Callback |
|---|---:|---:|---:|---:|---:|---|
| Order Executed · E | 31 | 1 | 5 | 19 | 23 | `execution` |
| Order Executed With Price · C | 36 | 1 | 5 | 19 | 23 | `priced_execution` |
| Trade · P | 44 | 1 | 5 | 20 | 36 | `trade` |

Offsets are zero-based within the payload. Two prefix bytes precede the tag. The [hand-authored E fixture](../../tests/fixtures/itch50/13_order_executed.toml) gives locate 258, timestamp 84,281,096 ns, 34 shares and match number 51.

## The compiler's decision

The [study patch](dense.patch) inserts one emitter call into the partial-selection branch of `append_replay`. It runs in a temporary copy of `feedforgec` with the earlier [size lookup](../itch-comparison/probe/lookup.patch). [The rule](dense.inc) checks the resolved fields in the compiler's intermediate representation. It requires three events with the same four ordered unsigned logical types and widths, common locate and timestamp offsets, nonzero share offsets and source sizes that fit in one byte. Validated fields fit entirely inside those payloads. Neither the benchmark sink nor any knowledge of the input distribution enters code generation.

The compiler builds two read-only tables. The first uses four bytes per possible tag, including one spare byte to give entries a four-byte stride. Its **length** is zero for unknown or wide types. For short known types, zero **quantity offset** means unselected. Selected types carry both variable offsets. A separate 256-byte table contains only the lengths of short unselected messages. This lets the inner skip loop avoid extracting the larger route for each discarded record.

- **Split** branches to a typed arm first. Each arm reads the fields at constants, using `memcpy` into an unsigned integer with byte swapping on little-endian hosts.
- **Shared** reads the common representation before the switch. Two offsets come from the tag's route. It uses the portable profile's byte-at-a-time source expression.
- **Fused** combines Shared's placement with Split's fixed-size copies and swaps. All three form the unsigned 48-bit timestamp from a 32-bit high part widened before shifting and a 16-bit low part. They require neither SIMD nor padding beyond the field.

The selected path constructs a named local of the correct event type and invokes the original sink with that lvalue. The compiler may share more work if the inlined overloads are alike. It remains free to generate different branches when they differ. The generic decoder still handles the rest of the span after the fast prefix.

## What makes the prefix safe?

1. Enter only if the input size is representable by `ptrdiff_t` and at least 257 bytes remain. Check the same end pointer in both loops. No prefix byte or tag is touched when the bound fails.
2. Require a zero high byte, a nonzero low byte and the exact length for that tag before committing the frame. Any accepted step advances by at most 2 + 255 bytes. This proves both completeness and the legality of computing the next pointer, including the one-past position. A nonzero high byte cannot alias a shorter message.
3. The unselected arm consumes a proven skip, then checks for a run of additional skips with the second table. A miss leaves the next frame untouched. The outer loop sees it again. A selected frame goes directly to the field reads. Only a positive quantity offset can reach the three-way switch. Its default arm is the last selected event.
4. Every committed frame contributes one skip or one callback. The difference between committed frames and delivered events therefore gives the skip count. On `stop`, return immediately with the position after the delivered frame. Neither loop speculates across a callback in the C++ control flow. The callback can change later bytes through another reference.
5. The first tail, marker, wide, unknown or mismatched prefix transfers the remainder to the existing decoder with the committed position and counts. The fast prefix never resumes. The original framing errors, unknown-message policy, consumption and error offsets still apply. Short spans get no acceleration. A valid wide record near the start can also erase nearly all benefit.

## Evidence and boundaries

Each GCC and Clang build checked every candidate against the [frame cursor](../itch-sparse/GUARDS.md), [state changes and mutations](../itch-adaptive/TRANSITION.md), [independent field oracle](FIELDS.md) and [noncopyable sink](sink.cpp). The [policy test](../itch-sparse/policy.py) adds 1, 255, 256, 292 and 65,535-byte payloads, changes unknown messages to skip and verifies byte-identical output on all-selected schemas. The broad orders projection stays byte-identical to the table control. Only whole-span replay receives the new loop. Standalone and chunked decoding keep their previous implementations.

The [builder](emit.py) also checks ordered traces, observer digests, sanitizers and allocation probes. The timed peer comparison covers valid streams. FeedForge's error and stop tests assess its own API contract. Varying unrequested bytes can catch dependence on their values, but cannot prove that a machine-code load never fetches an unused byte.

Before promoting the experiment to the public compiler, generalize eligibility and name handling, decide how to account for the extra tables and larger replay code, provide portable byte swaps beyond these two compilers and test on another architecture. Alternative headers share the same include guard, metadata and namespace as the original. Select one per executable.

## Reading the measured machine code

The [profile archive](profiles.zip) contains GNU objdump listings for the **timed binaries**. Each file begins with the linked address and size of the replay symbol. Use the following offsets as addresses within those particular executables. The early part of Clang's FeedForge symbol also has a generic fallback switch. Counting all the branches in the function would mix that switch with the prefix.

| Build | Where to look | Selected path in this build |
|---|---|---|
| Clang · itch-book | `3b03–3b84` | P, E and C tests choose constants before a common block of five loads. Two stores to the stack have corresponding reloads at `3be0` and `3bf2`. |
| Clang · Split | `3f98` and `3fa2` | Comparisons followed by conditional jumps choose the offsets for the two variable fields. |
| Clang · Shared | `3ff8` and `4005` | Conditional moves select the tag contribution. The six timestamp bytes and eight match bytes are assembled from individual loads. |
| Clang · Fused | `3f0f–3f3b` and `3f85–3f9b` | Five field loads and two conditional moves. The selector introduces no jump between the three selected arms. |
| GCC · Fused | `41c9` and `41d3` | Two comparisons followed by conditional jumps. The C++ source is the same as Clang's. |

For example, the linked Clang prefix has the following sequence, with the instruction bytes omitted. The [consumer](../itch-comparison/verify.hpp) adds one to each value. P is `0x50`, so `0x51` is the default contribution. E uses `0x46`. A second comparison handles C.

```asm
3f85: cmp    $0x45,%rdx
3f89: mov    $0x51,%eax
3f8e: mov    $0x46,%ecx
3f93: cmove  %rcx,%rax
3f97: cmp    $0x43,%rdx
3f9b: cmove  %r12,%rax
```

From this directory, inspect the actual excerpt with `unzip -p profiles.zip clang-matches-fused-timed.asm | sed -n '/3f85:/,/3f9b:/p'`. The loop still branches on framing, length and selection. The result depends on what the compiler can see through the sink. Neither the emitted C++ nor the API requires the compiler to pick conditional moves.

The change relative to itch-book involves control flow, table accesses, cursor updates and register allocation. Both paths load the four requested fields efficiently. An instruction count or a simulated miss count alone cannot assign time savings to a particular instruction.

### A different consumer brings the branches back

In the [follow-up](CONSUMER.md), E keeps the original arithmetic, C uses XOR and rotate, and P uses addition and rotate. The five loads in the Clang Fused prefix still appear at `4002–402b`. This time there are two jumps immediately after the common work.

```asm
4040: cmp    $0x45,%rdi
4044: je     3f60
404a: cmp    $0x43,%edi
404d: jne    40e0
```

These addresses refer to `clang-matches-varied_fused-timed` from the separate callback run. Its digest is in `consumer.zip` under `plan.json`. Rebuild the callback comparison using the [replication instructions](README.md#optional-follow-ups), then inspect the symbol in your output. Addresses can change with the toolchain.

```sh
objdump -d -C --no-show-raw-insn results/new-consumer/clang-matches-varied_fused-timed |
    grep -A1 -E 'cmp.*\$0x4[35],'
```
