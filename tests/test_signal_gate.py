from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from bench.signal_replay import run
from xiaomiauto_usb.daemon import SIGNALS, SignalFile
from xiaomiauto_usb.manifest import MAX_CHUNK
from xiaomiauto_usb.policy import decide
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.signal_gate import SignalGate, Thresholds
from xiaomiauto_usb.worker import iteration
from sim.model import encode,manifest


class TestSignalGate(unittest.TestCase):
    def test_trace_replays_real_worker(self):
        trace=Path(__file__).resolve().parents[1]/"scenarios/signals.json"
        with TemporaryDirectory() as root:
            report=run(root,json.loads(trace.read_text()))
            self.assertEqual(report["restored_bytes"],786432)
            self.assertTrue(any(r["mode"]=="throttle" for r in report["rows"]))
            self.assertTrue(all(not r["connections"] for r in report["rows"] if r["mode"]=="defer"))

    def test_untrusted_metrics_and_time_rollback(self):
        g=SignalGate(Thresholds(2,5,70,10,5,128))
        sample=dict.fromkeys(SIGNALS,True)|dict(temperature_c=45,flush_p99_ms=4,link_mbps=2)
        self.assertEqual(decide(g.update(1,sample),1000).bytes,0)
        self.assertEqual(decide(g.update(2,sample),1000).bytes,128)
        self.assertEqual(g.update(1,sample),{})
        self.assertEqual(decide(g.update(3,sample),1000).bytes,0)
        self.assertEqual(decide(g.update(4,sample|{"temperature_c":10**1000}),1000).bytes,0)
        with self.assertRaises(ValueError):
            Thresholds(0,5,70,10,5,128)

    def test_signal_file_validation(self):
        with TemporaryDirectory() as root:
            path=Path(root)/"signals"
            for budget in (None,True,-1,"128"):
                path.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|dict(observed_at_unix=time.time(),payload_budget_bytes=budget)))
                self.assertEqual(decide(SignalFile(path,15)(),1000).reason,"unknown_payload_budget")
            path.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|dict(observed_at_unix=time.time(),payload_budget_bytes=128)))
            self.assertEqual(decide(SignalFile(path,15)(),1000).bytes,128)

    def test_shrinking_budget_pauses_before_next_frame(self):
        with TemporaryDirectory() as root:
            root=Path(root)
            view=root/"view"; event=view/"e"; event.mkdir(parents=True)
            data=b"a"*(MAX_CHUNK*2)
            (event/"x.mp4").write_bytes(data)
            (event/"manifest.json").write_bytes(encode(manifest("e",{"x.mp4":data})))
            q=Queue(root/"queue")
            try:
                q.observe(view,"one"); q.observe(view,"two")
                signals=dict.fromkeys(SIGNALS,True)|dict(payload_budget_bytes=MAX_CHUNK*2)
                @contextmanager
                def connect():
                    with local_transport(root/"nas") as real:
                        class Shrink:
                            def request(self,frame):
                                reply=real.request(frame)
                                if json.loads(frame)["op"]=="put":
                                    signals["payload_budget_bytes"]=128
                                return reply
                        yield Shrink()
                report=iteration(q,lambda:signals,lambda:nullcontext(None),connect,
                                 quota=10000000,reserve=0,max_chunks=2)
                self.assertEqual(report["transfer"],"hold_budget_changed")
                self.assertEqual(report["policy"]["mode"],"defer")
                self.assertEqual(q.status()["usage"][0]["payload_attempted"],MAX_CHUNK)
                report=iteration(q,lambda:signals,lambda:nullcontext(None),lambda:local_transport(root/"nas"),
                                 quota=10000000,reserve=0,max_chunks=2)
                self.assertEqual(report["policy"]["mode"],"throttle")
                self.assertEqual(q.status()["usage"][0]["payload_attempted"],MAX_CHUNK+128)
            finally:
                q.db.close()
