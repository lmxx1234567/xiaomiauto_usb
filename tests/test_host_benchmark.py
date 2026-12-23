import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from bench.host_benchmark import completed_seconds,rolling_minimum,benchmark

class TestHostBenchmark(unittest.TestCase):
    def test_real_completion_counts_and_rolling_windows(self):
        # 61 complete seconds with 1 MiB in seconds 0..59 except an idle gap.
        rows=[f"{i*1000+100},1,1,1048576,0" for i in range(60) if i!=10]
        bins=completed_seconds(rows,61000,1,59*1048576)
        self.assertEqual(bins[10],0)
        self.assertEqual(len(bins),61)
        self.assertAlmostEqual(rolling_minimum(bins),58*1048576/60e6)
        self.assertIsNone(rolling_minimum(bins[:59]))
        with self.assertRaises(ValueError):
            completed_seconds(rows,61000,1,60*1048576)
        with self.assertRaises(ValueError):
            completed_seconds(["0,2,1,1048576,0"],1000,1,1048576)
        with self.assertRaises(ValueError):
            completed_seconds(["100,1,0,1048576,0"],1000,1,1048576)

    def test_refuses_nonempty_fixture_and_arbitrary_non_usb_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"xiaomiauto-bench-fixture"
            root.mkdir()
            (root/"important").write_text("do not touch")
            with self.assertRaises(ValueError):
                benchmark(root,fixture=True,size_mib=128,runtime=3,flush_count=1,reserve_mib=64)
            self.assertEqual((root/"important").read_text(),"do not touch")
            with patch("bench.host_benchmark.shutil.which",return_value="fio"), \
                 patch("bench.host_benchmark.subprocess.run") as fake:
                fake.return_value.stdout="fio-3.36"
                with self.assertRaises(ValueError):
                    benchmark(root,fixture=False,size_mib=128,runtime=3,flush_count=1,reserve_mib=64)
            self.assertEqual(list(root.iterdir()),[root/"important"])
