import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from bench.prepare_image import prepare
from bench.storage_plan import snapshot_commands,release_commands,remount_commands,resume_publish_commands
from bench.usb_plan import commands,teardown_commands

class TestBenchTools(unittest.TestCase):
    def test_new_image_only_and_format_target(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"disposable.img"
            calls=[]
            prepare(p,128,run=lambda argv,**kw:calls.append(argv))
            self.assertEqual(p.stat().st_size,128*1048576)
            self.assertEqual(calls,[["mkfs.exfat","-n","XIAOMBENCH",str(p)]])
            with self.assertRaises(FileExistsError):
                prepare(p,128,run=lambda *a,**kw:self.fail("would reformat"))
            self.assertEqual(p.stat().st_size,128*1048576)

    def test_usb_and_snapshot_plans_are_syntax_checked_and_never_execute(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source";source.mkdir()
            image=source/"disposable.img";image.touch()
            inbox=root/"inbox";inbox.mkdir()
            up=commands(image,"dummy-udc")
            down=teardown_commands(image,"dummy-udc")
            snap=snapshot_commands(image,inbox,"00000000000000000001")
            self.assertIn("printf 0 > functions/mass_storage.0/lun.0/nofua",up)
            self.assertTrue(any("fsck.exfat -n" in line for line in snap))
            self.assertTrue(any("findmnt -n -T" in line and "-o UUID" in line for line in snap))
            self.assertFalse(any("stat -c %d" in line for line in snap))
            self.assertTrue(any("loop,ro,nosuid,nodev,noexec" in line for line in snap))
            self.assertTrue(any("mv -T" in line for line in snap))
            self.assertEqual(list(inbox.iterdir()),[])
            for plan in (up,down,snap):
                subprocess.run(["sh","-n"],input="set -eu\n"+"\n".join(plan),text=True,check=True)
            with self.assertRaises(ValueError):
                snapshot_commands(image,source,"00000000000000000001")
            with self.assertRaises(ValueError):
                commands(image,"../escape")

    def test_release_only_consumed_published_view(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            snap=root/"00000000000000000002"
            (snap/"snapshot").mkdir(parents=True)
            (snap/"snapshot/disposable.img").touch()
            (snap/"view").mkdir()
            (snap/"READY").touch()
            with self.assertRaises(ValueError):
                release_commands(root,snap.name,"00000000000000000001")
            cmds=release_commands(root,snap.name,snap.name)
            subprocess.run(["sh","-n"],input="set -eu\n"+"\n".join(cmds),text=True,check=True)
            self.assertTrue((snap/"READY").exists())

    def test_remount_plan_requires_isolated_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            item=root/"00000000000000000001"
            (item/"snapshot").mkdir(parents=True)
            (item/"view").mkdir()
            (item/"READY").touch()
            with self.assertRaises(ValueError):
                remount_commands(root,item.name)
            (item/"snapshot/disposable.img").touch()
            plan=remount_commands(root,item.name)
            self.assertTrue(any("fsck.exfat -n" in line for line in plan))
            self.assertTrue(any("xiaomiauto-usb snapshot-check" in line for line in plan))
            subprocess.run(["sh","-n"],input="set -eu\n"+"\n".join(plan),text=True,check=True)


    def test_release_after_interruption_and_unpublished_sequence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source";source.mkdir()
            image=source/"disposable.img";image.touch()
            inbox=root/"inbox";inbox.mkdir()
            one="00000000000000000001";two="00000000000000000002"
            stage=inbox/(".publishing-"+one)
            (stage/"snapshot").mkdir(parents=True)
            (stage/"snapshot/disposable.img").touch()
            with self.assertRaises(ValueError):
                snapshot_commands(image,inbox,two)
            plan=resume_publish_commands(inbox,one)
            self.assertTrue(any("fsck.exfat -n" in line for line in plan))
            self.assertTrue(any("mv -T" in line for line in plan))
            subprocess.run(["sh","-n"],input="set -eu\n"+"\n".join(plan),text=True,check=True)
            # Simulate crash after the consumed subvolume was deleted.
            item=inbox/two;item.mkdir()
            (item/"RELEASING").touch();(item/"READY").touch();(item/"view").mkdir()
            cmds=release_commands(inbox,two,two)
            subprocess.run(["sh","-n"],input="set -eu\n"+"\n".join(cmds),text=True,check=True)
            self.assertTrue(any("test -f" in line and "RELEASING" in line for line in cmds))
            self.assertTrue((item/"READY").is_file())
