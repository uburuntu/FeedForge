"""Tests of the direct fast exit, stricter fallback, and protected reuse."""
from itertools import product
import struct
import unittest

from retained import choices, route


def frame(key, tag=b"E"):
    n = {b"E": 31, b"C": 36, b"P": 44, b"A": 36}[tag]
    return struct.pack(">HcH", n, tag, key) + bytes(n - 3)


def records(keys):
    return b"".join(frame(k, (b"E", b"C", b"P")[i % 3]) for i, k in enumerate(keys))


def window(*keys):
    return records([*keys, *([65535] * (64 - len(keys)))])


class RetainedTests(unittest.TestCase):
    def setUp(self):
        self.recent = [None] * 512
        self.promoted = [None] * 512

    def test_immediate_hit_promotes_and_stops(self):
        self.recent[511] = 65535
        self.assertFalse(route(records([65535, 0]), self.recent, self.promoted))
        self.assertEqual(self.promoted[511], 65535)
        self.assertIsNone(self.recent[0])

    def test_direct_after_first_miss(self):
        self.recent[1] = 1
        # One later repeat would have kept the original Guard direct.
        self.assertTrue(route(records(range(17)), self.recent, self.promoted))
        self.assertEqual(self.promoted[1], 1)
        self.assertEqual(self.recent[15], 15)
        self.assertIsNone(self.recent[16])
        self.assertFalse(route(records([20, 1, *range(21, 34), 2, 34]),
                               self.recent, self.promoted))
        self.assertEqual(self.promoted[2], 2)
        self.assertIsNone(self.recent[34])

    def test_stage_threshold_and_exact_exit(self):
        for votes in product((False, True), repeat=5):
            with self.subTest(votes=votes):
                recent = [None] * 512
                # Vote keys differ from miss keys so we can see the precise stop.
                recent[:5] = range(5)
                keys = [i if vote else i + 5 for i, vote in enumerate(votes)]
                promoted = [None] * 512
                stage = route(records(keys), recent, promoted, True)
                self.assertEqual(stage, sum(votes) < 2)
                n = next(i for i in range(1, 6)
                         if sum(votes[:i]) == 2 or votes[:i].count(False) == 4)
                for i, key in enumerate(keys):
                    table = promoted if votes[i] else recent
                    self.assertEqual(table[key], key if i < n else None)

    def test_recurring_keys_survive_single_aliases(self):
        # Promote 0 and 1 while leaving Stage. Two one-off aliases displace
        # them in recent, then two protected hits let us leave Stage again.
        data = (window(*range(16)) + window(0, 1)
                + window(512, 513, *range(32, 46)) + window(0, 1, 128, 129, 130))
        self.assertEqual(choices(data, 1, False), [True, False, True, True])
        self.assertEqual(choices(data, 1, True), [True, False, True, False])

    def test_direct_ignores_protection_and_updates_recent(self):
        self.promoted[:2] = [0, 1]
        self.assertTrue(route(records(range(16)), self.recent, self.promoted))
        self.recent[:2] = [512, 513]
        self.assertFalse(route(records([0, 1, 42]), self.recent, self.promoted, True))
        self.assertEqual(self.recent[:2], [0, 1])
        self.assertIsNone(self.recent[42])
        # A genuinely recurring alias can replace an older protected key.
        self.assertFalse(route(records([512, 512, 1]), self.recent, self.promoted, True))
        self.assertEqual(self.promoted[0], 512)

    def test_no_double_vote_or_sampling_past_skip(self):
        self.recent[0] = self.promoted[0] = 0
        self.assertTrue(route(records(range(5)), self.recent, self.promoted, True))
        for stop in (b"", b"\0\2E\0\x08", frame(8)[:-1], frame(8, b"A") + frame(9)):
            with self.subTest(stop=stop):
                recent = [None] * 512
                self.assertFalse(route(records(range(3)) + stop, recent, None, True))
                self.assertIsNone(recent[8])

    def test_pass_retains_history(self):
        for protect in (False, True):
            self.assertEqual(choices(window(*range(16)), 3, protect), [True, False, False])
        for args in [(0, True), (True, False), (1, "no")]:
            with self.assertRaises(ValueError):
                choices(b"", *args)


if __name__ == "__main__":
    unittest.main()
