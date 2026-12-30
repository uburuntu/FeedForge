"""Boundary cases for the independent prefetch routing reference."""
import struct
import unittest

from routing import choices, route


def frame(key, tag="E"):
    length = {"E": 31, "C": 36, "P": 44, "A": 36}[tag]
    return struct.pack(">HcH", length, tag.encode(), key) + bytes(length - 3)


def records(keys):
    return b"".join(map(frame, keys))


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.table = [None] * 512

    def test_exact_key_and_early_exit(self):
        # Three locates alias the same slot. Only an exact match counts.
        data = frame(0) + frame(512, "C") + frame(1024, "P") + frame(3)
        self.assertTrue(route(data, self.table, "sample"))
        self.assertEqual(self.table, [1024] + [None] * 511)
        self.assertFalse(route(records([1024, 2, 3]), self.table, "sample"))
        self.assertIsNone(self.table[2])
        self.assertFalse(route(records([65535, 65535, 4]), self.table, "sample"))
        self.assertEqual(self.table[511], 65535)
        self.assertIsNone(self.table[4])

    def test_truncated_and_unselected(self):
        first = frame(8)
        stops = [b"", b"\0", b"\0\0E\0\1", b"\0\2E\0\1", frame(1)[:-1], frame(1, "A")]
        for stop in stops:
            with self.subTest(stop=stop):
                table = [None] * 512
                self.assertFalse(route(first + stop, table, "sample"))
                self.assertEqual(table[8], 8)
                self.assertIsNone(table[1])
        # No look-through on an unselected event even if more frames follow.
        self.assertFalse(route(frame(1, "A") + records(range(16)), self.table, "guard"))
        self.assertEqual(self.table, [None] * 512)

    def test_guard_budget(self):
        self.assertFalse(route(records(range(15)), self.table, "guard"))
        self.assertFalse(route(records([*range(20, 35), 0]), self.table, "guard"))
        self.assertTrue(route(records(range(40, 57)), self.table, "guard"))
        self.assertEqual(self.table[55], 55)
        self.assertIsNone(self.table[56])
        self.assertTrue(route(records([60, 61, 62, 0]), self.table, "guard", True))
        self.assertTrue(route(records([63, 64, 60]), self.table, "guard", True))
        self.assertFalse(route(records([63, 60, 65, 66]), self.table, "guard", True))
        self.assertEqual(self.table[65], 65)
        self.assertIsNone(self.table[66])

    def test_guard_majority(self):
        for mask in range(8):
            with self.subTest(mask=mask):
                table = [None] * 512
                for key in range(3):
                    if mask & (1 << key):
                        table[key] = key
                self.assertEqual(route(records(range(4)), table, "guard", True),
                                 mask.bit_count() < 2)
                self.assertEqual(table[:4], [0, 1, 2, None])
        # A missing or skipped third frame vetoes deferral independent of votes.
        for tail in (b"", frame(7, "A"), frame(7)[:-1]):
            table = [None] * 512
            self.assertFalse(route(records([1, 2]) + tail, table, "guard", True))
            self.assertIsNone(table[7])

    def test_phase_changes_and_pass_wrap(self):
        wide = records(range(64))
        # Cold guard scans 16 in the first wide burst, then only three.
        second = records([20, 21, 22, 0] + [1] * 60)
        hot = records([1] * 64)
        mixed = records([80, 81, 82, 0] + [2] * 60)
        data = wide + second + hot + mixed
        self.assertEqual(choices(data, 2, "guard"), [True, True, False, False] + [False] * 4)
        self.assertEqual(choices(data, 2, "sample"), [True, True, False, True] + [False] * 4)

    def test_invalid_stream_or_config(self):
        for stream in [b"\0", b"\0\0", records(range(63)), records(range(64))[:-1]]:
            with self.assertRaises(ValueError):
                choices(stream, 1, "sample")
        for passes in [0, -1, True, 2.5]:
            with self.assertRaises(ValueError):
                choices(b"", passes, "guard")
        with self.assertRaises(ValueError):
            choices(b"", 1, "unknown")
        with self.assertRaises(ValueError):
            route(b"", [], "sample")


if __name__ == "__main__":
    unittest.main()
