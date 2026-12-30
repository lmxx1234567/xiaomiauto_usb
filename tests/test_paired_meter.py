import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

from sim.paired_meter import StreamMeter


class TestStreamMeter(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name) / "meter"

    def meter(self, quota=100, period="2020-01"):
        value = StreamMeter(self.root, period, quota)
        self.addCleanup(value.close)
        return value

    def test_exact_quota_persistent_and_no_refund(self):
        one = self.meter()
        self.assertTrue(one.reserve(40, 60))
        self.assertFalse(one.reserve(1, 0))
        reopened = self.meter()
        self.assertEqual(reopened.usage(), (40, 60))
        self.assertFalse(reopened.reserve(0, 1))

    def test_lower_limit_cannot_erase_existing_charge(self):
        self.assertTrue(self.meter().reserve(40, 20))
        limited = self.meter(10)
        self.assertFalse(limited.reserve(0, 0))
        self.assertEqual(limited.usage(), (40, 20))

    def test_rollover_and_clock_rollback(self):
        first = self.meter()
        self.assertTrue(first.reserve(40, 60))
        second = self.meter(period="2020-02")
        self.assertTrue(second.reserve(5, 5))
        with self.assertRaises(ValueError):
            first.reserve(1, 1)
        self.assertEqual(second.usage(), (5, 5))

    def test_committed_reservation_survives_abrupt_process_exit(self):
        code = ("import os,sys; from sim.paired_meter import StreamMeter; "
                "m=StreamMeter(sys.argv[1], '2020-01', 100); "
                "assert m.reserve(31, 69); os._exit(0)")
        subprocess.run([sys.executable, "-c", code, str(self.root)], check=True)
        self.assertEqual(self.meter().usage(), (31, 69))
        self.assertFalse(self.meter().reserve(1, 0))

    def test_competing_sessions_cannot_overbook(self):
        self.meter()  # initialize schema
        gate = threading.Barrier(2)
        outcomes, errors = [], []
        def worker():
            try:
                meter = StreamMeter(self.root, "2020-01", 100)
                try:
                    gate.wait(timeout=5)
                    outcomes.append(meter.reserve(30, 30))
                finally:
                    meter.close()
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
            self.assertFalse(t.is_alive())
        self.assertFalse(errors)
        self.assertEqual(sorted(outcomes), [False, True])
        self.assertEqual(self.meter().usage(), (30, 30))

    def test_invalid_reservations_do_not_mutate(self):
        meter = self.meter()
        for v in (-1, True, 2**63, 1.5):
            with self.assertRaises(ValueError):
                meter.reserve(0, v)
        self.assertEqual(meter.usage(), (0, 0))

    def test_read_only_ledger_never_reports_reservation(self):
        meter = self.meter()
        meter.db.execute("PRAGMA query_only=ON")
        with self.assertRaises(sqlite3.OperationalError):
            meter.reserve(1, 1)
        self.assertEqual(meter.usage(), (0, 0))


if __name__ == "__main__":
    unittest.main()
