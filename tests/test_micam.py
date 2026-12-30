"""Candidate profile regression using synthetic media, not vehicle fixtures."""
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from xiaomiauto_usb.manifest import digest, hash_file, verify
from xiaomiauto_usb.micam import Profile, event_manifest, probe_duration
from xiaomiauto_usb.queue import Queue, local_transport


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required for candidate media tests")
class TestMiCam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=tempfile.TemporaryDirectory()
        cls.clip=Path(cls.fixture.name)/"sample.mp4"
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i",
                        "testsrc2=size=160x120:rate=10","-t","1","-c:v","mpeg4",str(cls.clip)],
                       check=True)
        cls.profile=Profile.load("contracts/examples/micam-candidate-profile.json")

    @classmethod
    def tearDownClass(cls):
        cls.fixture.cleanup()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.view=self.root/"view"
        self.event=self.view/"MiCam"/"SentryClips"/"event-001"
        self.event.mkdir(parents=True)
        self.queue=Queue(self.root/"queue")
        self.nas=self.root/"nas"
        for segment in ("2026-01-01_01-00-00","2026-01-01_01-01-00"):
            for camera in self.profile.views:
                shutil.copyfile(self.clip,self.event/f"{segment}_{camera}.mp4")
        (self.event/"loc.json").write_text('{"synthetic":true}')
        # Drive and manual clips outside SentryClips are not scanned.
        for category in ("RecentClips","Savedclips"):
            other=self.view/"MiCam"/category/"drive-001"
            other.mkdir(parents=True)
            shutil.copyfile(self.clip,other/"2026-01-01_01-00-00_LeftBack.mp4")

    def tearDown(self):
        self.queue.db.close()
        self.temp.cleanup()

    def test_candidate_multisegment_end_to_end(self):
        body,obj=event_manifest(self.event,self.profile)
        self.assertEqual(len(obj["files"]),9)
        self.assertEqual(self.queue.observe(self.view,"snap1",profile=self.profile)["held"],1)
        second=self.root/"view2"
        shutil.copytree(self.view,second)
        self.assertEqual(self.queue.observe(second,"snap2",profile=self.profile)["staged"],1)
        self.assertFalse((self.event/"manifest.json").exists())
        self.assertFalse((second/"MiCam/SentryClips/event-001/manifest.json").exists())
        with local_transport(self.nas) as t:
            self.assertEqual(self.queue.transfer(t,quota=10000000,allow=True,max_chunks=1),"partial")
        with local_transport(self.nas) as t:
            self.assertEqual(self.queue.transfer(t,quota=10000000,allow=True),"verified")
        archived=self.nas/"archive"/obj["device"]/obj["event"]
        self.assertEqual(verify(archived),body)
        self.assertEqual(digest(verify(archived)), digest(body))
        for src in self.event.iterdir():
            self.assertEqual((archived/src.name).read_bytes(),src.read_bytes())

    def test_incomplete_group_and_unknown_flat(self):
        (self.event/"2026-01-01_01-01-00_Back.mp4").unlink()
        shutil.copyfile(self.clip,self.event.parent/"2026-01-01_01-00-00_Front.mp4")
        self.assertEqual(self.queue.observe(self.view,"one",profile=self.profile)["held"],2)
        self.assertEqual(self.queue.observe(self.view,"two",profile=self.profile)["staged"],0)

    def test_corrupt_and_unknown_sidecar(self):
        bad=self.event/"2026-01-01_01-00-00_Back.mp4"
        bad.write_bytes(b"not a video")
        self.assertEqual(self.queue.observe(self.view,"one",profile=self.profile)["held"],1)
        shutil.copyfile(self.clip,bad)
        (self.event/"unknown.dat").write_bytes(b"unknown")
        self.assertEqual(self.queue.observe(self.view,"two",profile=self.profile)["held"],1)

    def test_changed_content_requires_two_new_observations(self):
        self.assertEqual(self.queue.observe(self.view,"one",profile=self.profile)["held"],1)
        (self.event/"loc.json").write_text('{"synthetic":false}')
        self.assertEqual(self.queue.observe(self.view,"two",profile=self.profile)["held"],1)
        self.assertEqual(self.queue.observe(self.view,"three",profile=self.profile)["staged"],1)
        (self.event/"loc.json").write_text('{"synthetic":true}')
        self.assertEqual(self.queue.observe(self.view,"four",profile=self.profile)["conflict"],1)

    def test_incomplete_inventory_or_bad_media_never_hashes_payload(self):
        # A mixed live snapshot can contain most bytes of an unclosed event.
        # The early negative filters may not build a partial manifest.
        last=self.event/"2026-01-01_01-01-00_RightBack.mp4"
        with patch("xiaomiauto_usb.micam.hash_file",side_effect=AssertionError("ineligible hash")):
            last.unlink()
            with self.assertRaisesRegex(ValueError,"missing expected camera"):
                event_manifest(self.event,self.profile)
            shutil.copyfile(self.clip,last)
            last.write_bytes(b"not a closed video")
            with self.assertRaisesRegex(ValueError,"invalid media"):
                event_manifest(self.event,self.profile)
            shutil.copyfile(self.clip,last)
            (self.event/"unexpected.bin").write_bytes(b"extra")
            with self.assertRaisesRegex(ValueError,"unknown file type"):
                event_manifest(self.event,self.profile)

    def test_full_candidate_still_probes_and_hashes_every_file(self):
        probes=[]
        def probe(path):
            probes.append(path.name)
            return probe_duration(path)
        with patch("xiaomiauto_usb.micam.hash_file",wraps=hash_file) as hashed:
            body,obj=event_manifest(self.event,self.profile,probe=probe)
        self.assertEqual(len(probes),8)
        self.assertEqual(hashed.call_count,9)
        for f in obj["files"]:
            path=self.event/f["name"]
            self.assertEqual(f["bytes"],path.stat().st_size)
            self.assertEqual(f["sha256"],hash_file(path))
        self.assertEqual(self.queue.observe(self.view,"one",profile=self.profile)["held"],1)
        second=self.root/"independent"
        shutil.copytree(self.view,second)
        self.assertEqual(self.queue.observe(second,"two",profile=self.profile)["staged"],1)
        # No metadata/manifest cache: even an already-staged event is hashed
        # in a new independent view so same-name changes cannot be hidden.
        third=self.root/"third"
        shutil.copytree(self.view,third)
        with patch("xiaomiauto_usb.micam.hash_file",wraps=hash_file) as hashed:
            self.assertEqual(self.queue.observe(third,"three",profile=self.profile)["staged"],0)
        self.assertEqual(hashed.call_count,9)
        spool=self.queue.spool/obj["device"]/obj["event"]
        self.assertEqual(verify(spool),body)

    def test_invalid_intervening_view_breaks_consecutive_validation(self):
        second=self.root/"partial"
        third=self.root/"complete3"
        fourth=self.root/"complete4"
        for path in (second,third,fourth):
            shutil.copytree(self.view,path)
        (second/"MiCam/SentryClips/event-001/2026-01-01_01-00-00_Back.mp4").unlink()
        self.assertEqual(self.queue.observe(self.view,"one",profile=self.profile)["held"],1)
        self.assertEqual(self.queue.observe(second,"two",profile=self.profile)["held"],1)
        self.assertEqual(self.queue.observe(third,"three",profile=self.profile)["held"],1)
        self.assertEqual(self.queue.status()["pending"],0)
        self.assertEqual(self.queue.observe(fourth,"four",profile=self.profile)["staged"],1)

    def test_same_name_same_size_and_mtime_changed_content_conflicts(self):
        body,obj=event_manifest(self.event,self.profile)
        self.queue.observe(self.view,"one",profile=self.profile)
        second=self.root/"second"
        shutil.copytree(self.view,second)
        self.assertEqual(self.queue.observe(second,"two",profile=self.profile)["staged"],1)
        third=self.root/"changed"
        shutil.copytree(self.view,third)
        sidecar=third/"MiCam/SentryClips/event-001/loc.json"
        before=sidecar.stat()
        sidecar.write_text('{"synthetic":null}')
        os.utime(sidecar,ns=(before.st_atime_ns,before.st_mtime_ns))
        self.assertEqual(sidecar.stat().st_size,before.st_size)
        self.assertEqual(sidecar.stat().st_mtime_ns,before.st_mtime_ns)
        with patch("xiaomiauto_usb.micam.hash_file",wraps=hash_file) as hashed:
            self.assertEqual(self.queue.observe(third,"three",profile=self.profile)["conflict"],1)
        self.assertEqual(hashed.call_count,9)
        spool=self.queue.spool/obj["device"]/obj["event"]
        self.assertEqual(verify(spool),body)
        with local_transport(self.nas) as t:
            self.assertEqual(self.queue.transfer(t,quota=10000000,allow=True),"verified")
        self.assertEqual(verify(self.nas/"archive"/obj["device"]/obj["event"]),body)

    def test_bench_prepared_candidate_full_proof_and_reused_name(self):
        def observe(path,seq):
            return self.queue.observe(path,seq,profile=self.profile,
                                      _bench_before_apply=lambda:None)
        body,obj=event_manifest(self.event,self.profile)
        self.assertEqual(observe(self.view,"one")["held"],1)
        second=self.root/"second"
        shutil.copytree(self.view,second)
        self.assertEqual(observe(second,"two")["staged"],1)
        third=self.root/"changed"
        shutil.copytree(self.view,third)
        sidecar=third/"MiCam/SentryClips/event-001/loc.json"
        before=sidecar.stat()
        sidecar.write_text('{"synthetic":null}')
        os.utime(sidecar,ns=(before.st_atime_ns,before.st_mtime_ns))
        self.assertEqual(sidecar.stat().st_size,before.st_size)
        self.assertEqual(sidecar.stat().st_mtime_ns,before.st_mtime_ns)
        with patch("xiaomiauto_usb.micam.hash_file",wraps=hash_file) as hashed:
            self.assertEqual(observe(third,"three")["conflict"],1)
        self.assertEqual(hashed.call_count,9)
        self.assertEqual(verify(self.queue.spool/obj["device"]/obj["event"]),body)

    def test_bench_prepared_unknown_layout_clears_only_its_proof(self):
        def observe(path,seq):
            return self.queue.observe(path,seq,profile=self.profile,
                                      _bench_before_apply=lambda:None)
        self.assertEqual(observe(self.view,"one")["held"],1)
        missing=self.root/"missing"
        missing.mkdir()
        self.assertEqual(observe(missing,"two")["held"],1)
        self.assertEqual(self.queue.status()["status"]["warning"],"unknown_candidate_layout")
        third=self.root/"third"
        fourth=self.root/"fourth"
        shutil.copytree(self.view,third)
        shutil.copytree(self.view,fourth)
        self.assertEqual(observe(third,"three")["held"],1)
        self.assertEqual(observe(fourth,"four")["staged"],1)

    def test_profile_scope_excludes_missing_sentry(self):
        shutil.rmtree(self.event.parent)
        self.assertEqual(self.queue.observe(self.view,"one",profile=self.profile)["held"],1)
        self.assertEqual(self.queue.status()["status"]["warning"],"unknown_candidate_layout")

if __name__=="__main__":
    unittest.main()
