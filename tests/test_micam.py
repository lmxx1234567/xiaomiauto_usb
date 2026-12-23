"""Candidate profile regression using synthetic media, not vehicle fixtures."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from mvp.manifest import digest, verify
from mvp.micam import Profile, event_manifest
from mvp.queue import Queue, local_transport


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

    def test_profile_scope_excludes_missing_sentry(self):
        shutil.rmtree(self.event.parent)
        self.assertEqual(self.queue.observe(self.view,"one",profile=self.profile)["held"],1)
        self.assertEqual(self.queue.status()["status"]["warning"],"unknown_candidate_layout")

if __name__=="__main__":
    unittest.main()
