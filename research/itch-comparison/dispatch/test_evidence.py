"""Offline evidence checks with in-memory archives and synthetic ten-block timings."""
from copy import deepcopy
from io import BytesIO
import math
from pathlib import Path
import stat
import sys
import unittest
import warnings
from zipfile import BadZipFile, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence as E


def archive(entries):
    """Construct ZIP fixtures independently of the evidence writer, retaining duplicates."""
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    buf.seek(0)
    return buf


class ArchiveTests(unittest.TestCase):
    def test_round_trip_and_corruption(self):
        files = {"dispatch/raw.jsonl": b'{"passes":2}\n', "NOTES.md": b"test evidence"}
        buf = BytesIO()
        E.write_zip(buf, files)
        self.assertEqual(E.read_zip(buf), files)
        with self.assertRaises(BadZipFile):
            E.read_zip(BytesIO(buf.getvalue()[:20]))
        # Replace stored content without updating the ZIP CRC.
        stored = archive([*files.items(), ("SHA256SUMS", E.checksums(files))])
        damaged = stored.getvalue().replace(b"test evidence", b"lost evidence")
        with self.assertRaises(BadZipFile):
            E.read_zip(BytesIO(damaged))

    def test_manifest_exact_coverage(self):
        files = {"dispatch/raw.jsonl": b"original"}
        manifest = ("SHA256SUMS", E.checksums(files))
        for entries in ([*files.items()], [("dispatch/raw.jsonl", b"changed"), manifest],
                        [*files.items(), ("unlisted", b"x"), manifest], [manifest],
                        [*files.items(), ("SHA256SUMS", manifest[1] * 2)]):
            with self.subTest(entries=entries), self.assertRaisesRegex(ValueError, "manifest"):
                E.read_zip(archive(entries))

    def test_noncanonical_and_duplicate_members(self):
        link = ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name in ("/root", "a/../b", "./file", "a//b", "a\\b", "folder/", "x\ny",
                     link, "RAW", "raw"):
            with self.subTest(name=name), warnings.catch_warnings():
                warnings.filterwarnings("ignore", "Duplicate name:", UserWarning)
                with self.assertRaisesRegex(ValueError, "ZIP member"):
                    E.read_zip(archive([("raw", b"original"), (name, b"extra")]))

    def test_member_limit(self):
        with self.assertRaisesRegex(ValueError, "size limit"):
            E.read_zip(archive((str(i), b"") for i in range(2049)))


CASE = "sweep-00262-shuffled"
KEY = f"clang/matches/{CASE}"


def experiment():
    slots = [s for s in E.clang_slots() if s[1] == CASE]
    ref = dict(frames=1_000_000, bytes=36_000_000, events=26_200, words=[3, 5, 7, 11])
    inputs = {CASE: dict(sha256="input-hash", matches=dict(reference=ref))}
    binaries = {f"clang-matches-{v}": dict(sha256=f"binary-{v}") for v in E.B.LANES}
    plan = dict(config=E.S.CONFIG.copy(), seed=E.S.SEED, scripts=E.S.scripts(),
                build=dict(inputs=inputs, binaries=binaries))
    rows = []
    for slot in slots:
        # Marginal medians tie. Pairing gives 0.75 for five blocks and 1.125 for five.
        times = (6, 18) if slot[5] == "table" else (8, 16)
        ns = times[slot[3] > 5] * 1_000_000
        rows.append(dict(**E.S.identity(plan, slot), **deepcopy(ref), passes=2,
                         calibration=[[1, 4_000_000], [2, 8_000_000]],
                         warmups=[ns] * 2, samples=[ns] * 5))
    return plan, rows, slots


class ReconstructionTests(unittest.TestCase):
    def test_filtered_schedule_and_snapshots(self):
        slots = E.clang_slots()
        self.assertEqual(len(slots), 1100)
        self.assertEqual(slots[0], ("clang", CASE, "matches", 1, 1, "unified"))
        self.assertEqual({s[0] for s in slots}, {"clang"})
        snapshots = [dict(case=case, projection=p, block=block, phase=phase,
                          session=1, utc="2026-01-01T00:00:00Z")
                     for _, case, p, block, _, _ in slots[::5] for phase in ("before", "after")]
        self.assertEqual(len(snapshots), 440)
        E.check_snapshots(snapshots, slots)
        for bad in (snapshots[:-1], snapshots + snapshots[:1], snapshots[::-1],
                    [dict(snapshots[0], utc=""), *snapshots[1:]]):
            with self.assertRaises(ValueError):
                E.check_snapshots(bad, slots)

    def test_reduction_and_quality_flags(self):
        plan, rows, slots = experiment()
        result = E.reconstruct(plan, rows, slots)[KEY]
        self.assertEqual(result["warnings"], [])
        table = result["lanes"]["table"]
        self.assertEqual(table["ns_per_frame"], 6.0)
        self.assertEqual(table["relative_mad"], 0.5)
        self.assertEqual(table["pairs"], [0.75] * 5 + [1.125] * 5)
        self.assertEqual(table["faster_pairs"], 5)
        self.assertAlmostEqual(table["paired_ratio"], math.sqrt(0.75 * 1.125))
        rows[0]["samples"][0] = 3_000_000
        noisy = E.reconstruct(plan, rows, slots)[KEY]
        self.assertTrue(any("floor" in warning for warning in noisy["warnings"]))
        self.assertEqual(noisy["lanes"], result["lanes"])

    def test_reject_changed_observer_identity_or_time(self):
        plan, rows, slots = experiment()
        changes = dict(words=[3, 5, 7, 12], events=26_201, bytes=35_999_999, input="changed",
                       executable="changed", passes=1, samples=[0] * 5, warmups=[],
                       calibration=[[1, 3_000_000], [2, 5_999_999]])
        for key, value in changes.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                E.reconstruct(plan, [dict(rows[0], **{key: value}), *rows[1:]], slots)
        for attr in ("seed", "config", "scripts"):
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                E.reconstruct({**plan, attr: None}, rows, slots)

    def test_incomplete_or_duplicate_block(self):
        plan, rows, slots = experiment()
        for bad_rows, bad_slots in ((rows[:-1], slots), (rows[:-5], slots[:-5]),
                                    (rows[:5] + rows, slots[:5] + slots)):
            with self.assertRaises(ValueError):
                E.reconstruct(plan, bad_rows, bad_slots)

    def test_only_paired_ratio_permits_libm_roundoff(self):
        summary = E.reconstruct(*experiment())
        table = summary[KEY]["lanes"]["table"]
        observed = deepcopy(summary)
        observed[KEY]["lanes"]["table"]["paired_ratio"] = math.nextafter(table["paired_ratio"], 1)
        E.check_summary(observed, summary)
        for field, value in (("paired_ratio", table["paired_ratio"] * (1 + 1e-10)),
                             ("paired_ratio", math.nan), ("faster_pairs", 6),
                             ("ns_per_frame", math.nextafter(6.0, 7)),
                             ("pairs", [math.nextafter(0.75, 1), *table["pairs"][1:]])):
            observed = deepcopy(summary)
            observed[KEY]["lanes"]["table"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                E.check_summary(observed, summary)


if __name__ == "__main__":
    unittest.main()
