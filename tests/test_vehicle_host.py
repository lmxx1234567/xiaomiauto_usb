"""Independent safety and end-to-end regression for vehicle host writer."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from bench.vehicle_host import movie_parts, remove_owned, simulate, source_probe, synthetic_movie, rolling_maximum, verify_report
from bench.vehicle_host_replay import replay
from xiaomiauto_usb.micam import probe_duration


class VehicleHost(unittest.TestCase):
    def test_rolling_max_is_not_min_or_partial(self):
        self.assertIsNone(rolling_maximum([1]*59))
        self.assertAlmostEqual(rolling_maximum([0]+[2_000_000]*60),2)

    def test_ram_probe_has_distinct_evidence(self):
        report=source_probe(16)
        self.assertEqual(report["bytes"],16*1024*1024)
        self.assertGreater(report["MB_s"],0)
        self.assertIn("not USB",report["evidence"])

    def test_retention_refuses_external_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            event=root/"event"
            event.mkdir()
            leaf=event/"test"
            leaf.write_bytes(b"a")
            st=leaf.stat()
            fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
            try:
                # Foreign file under the same name but altered length.
                leaf.write_bytes(b"valuable")
                with self.assertRaises(ValueError):
                    remove_owned(fd,"event",{"test":(st.st_dev,st.st_ino,st.st_size)})
                self.assertEqual(leaf.read_bytes(),b"valuable")
            finally:
                os.close(fd)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_bounded_writer_and_late_index(self):
        prefix,index=synthetic_movie()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            block=b"a"*1024**2
            full=b"".join(movie_parts(prefix,index,block,100_000,"complete",False))
            partial=b"".join(movie_parts(prefix,index,block,100_000,"partial",True))
            self.assertEqual(len(full),100_000)
            self.assertEqual(len(partial),100_000-len(index))
            self.assertNotEqual(hashlib.sha256(full).digest(),hashlib.sha256(partial).digest())
            path=root/"clip.mp4"
            path.write_bytes(full)
            self.assertAlmostEqual(probe_duration(path),1)
            path.write_bytes(partial)
            with self.assertRaises(Exception):
                probe_duration(path)

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
    def test_nonempty_fixture_and_total_cap_reject_without_writes(self):
        opts=dict(fixture=True,rate=.1,seconds=1,events=1,segments=1,retention=1,
                  close_delay=0,incomplete_every=0,reserve_mib=64,max_total_mib=1)
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            root=base/"xiaomiauto-host-fixture"
            root.mkdir()
            data=root/"existing"
            data.write_bytes(b"preserve")
            with self.assertRaises(ValueError):
                simulate(root,**opts)
            self.assertEqual(list(root.iterdir()),[data])
            self.assertEqual(data.read_bytes(),b"preserve")
            data.unlink()
            with self.assertRaises(ValueError):
                simulate(root,**(opts|{"events":20}))
            self.assertEqual(list(root.iterdir()),[])
            alias=base/"alias"
            alias.symlink_to(root,target_is_directory=True)
            with self.assertRaises(ValueError):
                simulate(alias,**opts)
            self.assertEqual(list(root.iterdir()),[])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_closed_events_only_restored_after_retention_and_outage(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/"run"
            report=replay(out)
            self.assertEqual(report["complete_sentry_events"],3)
            self.assertEqual(report["partial_sentry_events_held"],1)
            self.assertEqual(report["restored_files"],15)
            self.assertGreater(report["source_rotated_events"],0)
            self.assertIn("hold_hotspot",report["transfer_ticks"])
            self.assertEqual(report["queue"]["pending"],0)
            self.assertEqual(report["retained_source_readback"]["files_verified"],20)
            capture=out/"xiaomiauto-host-fixture"
            leaf=next(capture.rglob("*.mp4"))
            with leaf.open("r+b") as stream:
                stream.write(b"BAD")
            with self.assertRaises(ValueError):
                verify_report(capture,out/"trace.jsonl",fixture=True)
