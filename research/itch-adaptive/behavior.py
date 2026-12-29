"""Replay the two dispatch decisions on valid synthetic tags, without wire files."""
from functools import cache

from compilers import REFS
from corpus import MATCHES, MIXES, ORDERS, check, tag_order
from reference import _SIZES
import regimes

WIDTH = {chr(tag): 2 + size for tag, size in _SIZES.items()}
SELECTION = {"matches": MATCHES, "orders": ORDERS}


def cases():
    return [(proj, case) for proj in SELECTION for case, entry in REFS.items()
            if proj in entry and case not in ("order8", "shared22", "coverage23")]


@cache
def _tags(case):
    """Recreate only the tag order. Grouping follows corpus.mixed in blocks of 128."""
    if case in regimes.PHASE:
        return "".join(regimes.arrange(case, tag_order(regimes.SPARSE, regimes.HALF),
                                       tag_order(regimes.DENSE, regimes.HALF)))
    if case.endswith("-grouped"):
        tags = _tags(case.removesuffix("-grouped") + "-shuffled")
        return "".join("".join(sorted(tags[i:i + 128])) for i in range(0, len(tags), 128))
    size = REFS[case]["matches"]["reference"]["frames"]
    if case.endswith("-shuffled"):
        mix = MIXES[case.removesuffix("-shuffled")]
    else:
        seed = 0x535041525345 if case == "flat" else 0x5357454550
        mix = dict(types=REFS[case]["types"], messages=size, seed=seed)
    return "".join(tag_order(mix, size))


def model(proj, case):
    """Count scan entries (including empty scans), fast skips and active windows."""
    selected = SELECTION[proj]
    ref = REFS[case][proj]["reference"]
    tags = _tags(case)
    last = ref["bytes"] - 257
    phase = regimes.PHASE.get(case)
    offset = end = frames = emits = total = 0
    run_probes = run_skipped = window_probes = window_skipped = 0
    windows = sparse_windows = changes = sparse_frames = wrong = 0
    sparse = previous_skip = False

    for index, tag in enumerate(tags):
        if offset >= end:
            # The first window is dense. The next window owns the first frame
            # starting at or beyond the target, even if the prior scan ran long.
            next_sparse = bool(frames and emits <= frames // 8)
            changes += sparse != next_sparse
            sparse = next_sparse
            windows += 1
            sparse_windows += sparse
            frames = emits = 0
            end = offset + 8192

        skip = tag not in selected
        following = offset + WIDTH[tag]
        # One probe after the first ordinary skip of each contiguous run,
        # even when its successor is selected. All later eligible skips hit.
        if skip:
            if previous_skip:
                run_skipped += offset <= last
            else:
                run_probes += following <= last

        if sparse:
            sparse_frames += 1
            if offset <= last:
                window_probes += frames == 0 or not previous_skip
                window_skipped += skip
        if phase:
            expected_sparse = (index // phase) % 2 == (1 if case == "fall" else 0)
            wrong += sparse != expected_sparse

        frames += 1
        emits += not skip
        total += not skip
        offset = following
        previous_skip = skip

    check((len(tags), offset, total) == (ref["frames"], ref["bytes"], ref["events"]),
          f"Model input drift for {proj}/{case}")
    return dict(
        run=dict(probes=run_probes, skipped=run_skipped, windows=0, sparse_windows=0,
                 changes=0, sparse_frames=0, wrong_phase_frames=0),
        window=dict(probes=window_probes, skipped=window_skipped, windows=windows,
                    sparse_windows=sparse_windows, changes=changes, sparse_frames=sparse_frames,
                    wrong_phase_frames=wrong))
