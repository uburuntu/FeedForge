"""Validate one complete run and summarize its paired, scheduled process medians."""
from math import exp, log
from statistics import median, quantiles

from corpus import MASK, check, splitmix64
from preflight import LANES
from schedule import schedule


MODES = {
    "smoke": dict(sessions=1, target_ns=2_000_000, warmups=1, samples=3, floor_ns=1_000_000),
    "pilot": dict(sessions=3, target_ns=15_000_000, warmups=2, samples=5, floor_ns=7_500_000),
    "study": dict(sessions=3, target_ns=100_000_000, warmups=5, samples=15, floor_ns=50_000_000),
}


def positive(value):
    return type(value) is int and 0 < value <= MASK


def validate(row, slot, config, *, allow_zero_events=False):
    check(isinstance(row, dict), f"{slot} invalid row")
    for key in ("session", "block", "position", "frames", "bytes", "passes"):
        check(positive(row.get(key)), f"{slot} invalid {key}")
    events = row.get("events")
    check(type(events) is int and (positive(events) or (allow_zero_events and events == 0)),
          f"{slot} invalid events")
    check((row["session"], row["block"], row["position"], row.get("lane")) == slot,
          f"{slot} out of schedule")
    check(row["events"] <= row["frames"], f"{slot} excess events")
    words = row.get("words")
    check(isinstance(words, list) and len(words) == 4
          and all(type(w) is int and 0 <= w <= MASK for w in words), f"{slot} invalid words")

    calibration = row.get("calibration")
    check(isinstance(calibration, list) and calibration, f"{slot} missing calibration")
    for i, step in enumerate(calibration):
        check(isinstance(step, list) and len(step) == 2 and all(map(positive, step))
              and step[0] == 1 << i, f"{slot} invalid calibration step")
        check((step[1] >= config["target_ns"]) == (i == len(calibration) - 1),
              f"{slot} calibration must stop at first target")
    check(calibration[-1][0] == row["passes"], f"{slot} passes differ from calibration")
    for key in ("warmups", "samples"):
        times = row.get(key)
        check(isinstance(times, list) and len(times) == config[key] and all(map(positive, times)),
              f"{slot} invalid {key}")


def mad(values, center):
    return median(abs(x - center) for x in values)


def process_time(row, config, warnings):
    """Apply quality flags to measured batch durations while retaining every batch."""
    times = row["samples"]
    center = median(times)
    where = f"session {row['session']} block {row['block']} {row['lane']}"
    low = sum(t <= config["floor_ns"] for t in times)
    if low:
        warnings.append(f"{where} has {low}/{len(times)} samples at or below the floor")
    if 20 * mad(times, center) > center:
        warnings.append(f"{where} MAD/median exceeds 5%")
    # Inclusive linear interpolation at ranks 0.05*(n-1) and 0.95*(n-1).
    cuts = quantiles(times, n=20, method="inclusive")
    if 5 * (cuts[-1] - cuts[0]) > center:
        warnings.append(f"{where} p95–p05 span exceeds 20% of the median")
    return center / (row["passes"] * row["frames"])


def sessions(values):
    return [values[i:i + 6] for i in range(0, len(values), 6)]


def paired(ff, book):
    # Each list has exactly one process per block, in the validated schedule order.
    logs = [log(x / y) for x, y in zip(ff, book, strict=True)]
    ratio = exp(median(logs))
    groups = sessions(logs)
    interval = None
    if len(groups) == 3:
        rng = splitmix64(20261229)
        estimates = sorted(exp(median(group[next(rng) % 6] for group in groups for _ in range(6)))
                           for _ in range(20_000))
        interval = [estimates[499], estimates[19499]]
    return dict(ratio=ratio, reduction_pct=100 * (1 - ratio),
                session_ratios=[exp(median(group)) for group in groups], ci95=interval)


def summarize(rows, mode):
    """Return descriptive rates and the ff/book ratio for one case and projection."""
    check(isinstance(mode, str) and mode in MODES, "unknown analysis mode")
    config = MODES[mode]
    slots = [(s, b, pos, lane) for s, b, *lanes in schedule() if s <= config["sessions"]
             for pos, lane in enumerate(lanes, 1)]
    check(isinstance(rows, list) and len(rows) == len(slots), "incomplete or excess schedule")
    times = {lane: [] for lane in LANES}
    warnings = []
    for slot, row in zip(slots, rows, strict=True):
        validate(row, slot, config)
        for key in ("frames", "bytes", "events", "words"):
            check(row[key] == rows[0][key], f"{slot} mismatched {key}")
        times[row["lane"]].append(process_time(row, config, warnings))

    frames, size, events = rows[0]["frames"], rows[0]["bytes"], rows[0]["events"]
    lanes = {}
    for lane, values in times.items():
        center = median(values)
        lanes[lane] = dict(ns_per_frame=center, frames_per_second=1e9 / center,
                           gb_per_second=size / frames / center,
                           mad_pct=100 * mad(values, center) / center,
                           session_ns_per_frame=list(map(median, sessions(values))))
    return dict(mode=mode, frames=frames, bytes=size, events=events, emit_fraction=events / frames,
                lanes=lanes, paired=paired(times["ff"], times["book"]), warnings=warnings)
