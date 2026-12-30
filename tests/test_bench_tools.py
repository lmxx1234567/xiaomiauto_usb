import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from bench.prepare_image import prepare
from bench.storage_plan import snapshot_commands,release_commands,remount_commands,resume_publish_commands
from bench.usb_plan import commands,teardown_commands,LEGACY_GADGET
from xiaomiauto_usb.identity import GADGET_NAME,PRODUCT_NAME
from bench.host_benchmark import BENCH_USB,usb_identity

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
            self.assertIn("mkdir /sys/kernel/config/usb_gadget/"+GADGET_NAME,up)
            self.assertIn("test ! -e "+LEGACY_GADGET,up)
            self.assertIn("printf %s '"+PRODUCT_NAME+"' > strings/0x409/product",up)
            self.assertIn("printf bench-only > strings/0x409/serialnumber",up)
            self.assertIn('test "$(cat strings/0x409/serialnumber)" = bench-only',down)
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

    def test_fixed_media_opt_in_keeps_safety_and_fua(self):
        with tempfile.TemporaryDirectory() as d:
            image=Path(d)/"disposable.img";image.touch()
            default=commands(image,"dummy-udc")
            fixed=commands(image,"dummy-udc",fixed_media=True)
            self.assertEqual(fixed,[line.replace("printf 1 > functions/mass_storage.0/lun.0/removable",
                                                "printf 0 > functions/mass_storage.0/lun.0/removable")
                                    for line in default])
            self.assertIn("printf 0 > functions/mass_storage.0/lun.0/nofua",fixed)
            down=teardown_commands(image,"dummy-udc",fixed_media=True)
            self.assertIn('test "$(cat functions/mass_storage.0/lun.0/removable)" = 0',down)
            self.assertFalse(any("test -z" in line or "forced_eject" in line for line in down))
            self.assertIn('test "$(cat functions/mass_storage.0/lun.0/removable)" = 1',
                          teardown_commands(image,"dummy-udc"))
            for plan in (fixed,down):
                subprocess.run(["sh","-n"],input="set -eu\n"+"\n".join(plan),text=True,check=True)
            with self.assertRaises(ValueError):
                commands(image,"../bad",fixed_media=True)

    def test_product_name_does_not_weaken_disposable_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for attr,value in zip(("idVendor","idProduct","serial","product"),BENCH_USB):
                (root/attr).write_text(value)
            (root/"speed").write_text("5000")
            self.assertEqual(usb_identity(root)["speed_mbps"],5000)
            # Production or arbitrary device serials cannot authorize a test write.
            (root/"serial").write_text("production-device")
            with self.assertRaises(ValueError):
                usb_identity(root)
            (root/"serial").write_text("bench-only")
            (root/"product").write_text("different-device")
            with self.assertRaises(ValueError):
                usb_identity(root)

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
