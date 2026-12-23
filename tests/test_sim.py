import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sim.model import Lab


class TestLab(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.payload = bytes(range(200))
        self.lab = Lab(self.root, self.payload)
        self.step = self.lab.step
        self.archive = self.root / "nas/archive"

    def record(self, event="test", view="front"):
        self.step("begin", event=event, views=[view])
        self.step("finish", event=event, view=view)

    def test_blocked_transfer(self):
        self.record()
        for flag in self.lab.signals:
            with self.subTest(flag=flag):
                original = self.lab.signals[flag]
                self.step("set", **{flag: not original})
                self.assertEqual(self.step("tick")["sent"], 0)
                self.assertFalse(any(self.archive.iterdir()))
                self.step("set", **{flag: original})
        self.assertEqual(self.step("tick")["verified"], ["test"])

    def test_resume_and_lost_receipt(self):
        self.record()
        self.step("tick", limit=42)
        self.assertFalse(any(self.archive.iterdir()))
        self.step("overwrite", event="test")
        self.step("set", power=False)
        self.step("set", power=True)
        self.assertEqual(self.step("tick", lose_ack=True)["verified"], [])
        self.assertEqual(self.step("tick")["verified"], ["test"])
        self.assertEqual(self.step("tick")["sent"], 200)
        self.assertEqual((self.archive / "test/front.mp4").read_bytes(), self.payload)
        body = (self.archive / "test/manifest.json").read_bytes()
        self.assertEqual((self.root / "receipts/test").read_text(), hashlib.sha256(body).hexdigest())

    def test_multi_view_and_power_cut(self):
        self.step("begin", event="partial", views=["front", "back"])
        self.step("finish", event="partial")
        self.assertEqual(self.step("tick")["verified"], [])
        self.step("set", power=False)
        self.step("set", power=True)
        self.record("next")
        self.assertEqual(self.step("tick")["verified"], ["next"])

    def test_reused_event_id(self):
        self.record()
        self.step("tick")
        self.step("overwrite", event="test")
        self.record(view="different")
        self.assertEqual(self.step("tick")["result"], "conflict")
        self.assertFalse((self.archive / "test/different.mp4").exists())

    def test_corruption(self):
        self.record()
        self.step("tick", limit=10)
        self.step("corrupt", event="test", view="front")
        self.assertEqual(self.step("tick")["result"], "corrupt")
        self.assertFalse(any(self.archive.iterdir()))
        self.assertEqual(self.step("tick")["verified"], ["test"])

    def test_invalid_id(self):
        with self.assertRaises(ValueError):
            self.record("../outside")
