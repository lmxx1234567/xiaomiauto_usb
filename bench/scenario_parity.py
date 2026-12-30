"""Replay unchanged reference scenarios through isolated real queue/receivers."""
import argparse
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

from xiaomiauto_usb.loopback import Server, Transport
from xiaomiauto_usb.manifest import digest, hash_file, load
from xiaomiauto_usb.policy import decide
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.receiver import Receiver
from sim.model import Lab, Vehicle, key

ROOT = Path(__file__).resolve().parents[1]
PERIOD = "2026-01"


class RecordedTransport:
    """Only inject synthetic faults at explicit scenario boundaries."""
    def __init__(self, transport, *, full=False, lose_ack=False):
        self.transport = transport
        self.full = full
        self.lose_ack = lose_ack
        self.lost = False
        self.sent = 0
        self.calls = []

    def request(self, frame):
        req = json.loads(frame)
        op = req["op"]
        if self.full:
            assert op == "status"
            res = {"state":"full"}  # explicit fault, not real ENOSPC
        else:
            res = self.transport.request(frame)
        row = {"op":op, "state":res["state"]}
        if op == "status" and res["state"] == "pending":
            row["offsets"] = res["offsets"]
        if op == "put":
            size = len(base64.b64decode(req["data"]))
            row.update(name=req["name"], offset=req["offset"], bytes=size,
                       reply_offset=res.get("offset"))
            if res["state"] == "offset" and res["offset"] == req["offset"] + size:
                self.sent += size
        self.calls.append(row)
        if self.lose_ack and op == "commit" and res["state"] == "receipt":
            self.lost = True
            # Receipt really exists in archive; drop it before queue sees it.
            # Kill only our isolated child (or close only our loopback socket).
            if hasattr(self.transport, "process"):
                self.transport.process.kill()
                self.transport.process.wait()
            else:
                self.transport.sock.shutdown(2)
            raise EOFError("injected lost receipt after durable commit")
        return res


class RealLab:
    def __init__(self, root, payload, adapter):
        self.root = root
        self.usb = root / "usb"
        self.usb.mkdir()
        self.vehicle = Vehicle(self.usb, payload)
        self.signals = dict(power=True, hotspot=True, internet=True, nas=True,
                            full=False, hot=False, busy=False, quota=True)
        self.adapter = adapter
        self.sent = 0
        self.trace = []
        self.details = []
        self.nas = root / "nas"
        Receiver(self.nas)
        self.expected = {}

    @contextmanager
    def connect(self):
        if self.adapter == "subprocess":
            with local_transport(self.nas) as t:
                yield t
        else:
            with Server(self.nas) as server:
                thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval":0.01})
                thread.start()
                try:
                    with Transport(server.server_address[1]) as t:
                        yield t
                finally:
                    server.shutdown()
                    thread.join()

    def backup(self, q, limit, lose_ack):
        signals = dict(power=self.signals["power"], snapshot_safe=True,
                       recording_headroom=not self.signals["busy"],
                       thermal_headroom=not self.signals["hot"],
                       **{name:self.signals[name] for name in ("hotspot","internet","nas","quota")})
        decision = decide(signals, limit)
        early = {"hold_power":"off", "hold_recording_headroom":"busy", "hold_thermal_headroom":"hot"}
        # Reference prioritizes hot over busy, unlike actual policy. These
        # original scenarios do not combine them; preserve explicit semantics.
        if decision.reason in early:
            raw = q.transfer(None, quota=2**32, period=PERIOD, reason=decision.reason)
            return early[raw], {"raw":raw, "calls":[]}
        # Reference tick represents a stable completed recording. Materialize
        # two distinct closed synthetic directory views; no live filesystem.
        for n in (1,2):
            view = self.root / f"snapshot-{len(self.trace)}-{n}"
            shutil.copytree(self.usb, view)
            q.observe(view, f"s{len(self.trace)}-{n}")
            shutil.rmtree(view)
        if decision.reason != "ready":
            raw = q.transfer(None, quota=2**32, period=PERIOD, reason=decision.reason)
            return raw.replace("hold_", "no_"), {"raw":raw, "calls":[]}
        if not q.has_pending():
            return "full" if self.signals["full"] else "idle", {"raw":"idle", "calls":[]}
        with self.connect() as t:
            recorder = RecordedTransport(t, full=self.signals["full"], lose_ack=lose_ack)
            raw = q.transfer(recorder, quota=2**32, period=PERIOD, allow=True,
                             max_chunks=2**20, payload_limit=limit)
        self.sent += recorder.sent
        result = "lost_ack" if recorder.lost and raw == "transport_error" else (
            "receipt" if raw == "verified" else raw)
        return result, {"raw":raw,"calls":recorder.calls,"injected_full":self.signals["full"],
                        "lost_receipt":recorder.lost}

    def step(self, op, **args):
        q = Queue(self.root / "queue")  # reopen durable state every action
        result, detail = op, {}
        try:
            if op == "set":
                self.signals.update(args)
                if not self.signals["power"]:
                    self.vehicle.open.clear()
            elif op == "tick":
                result, detail = self.backup(q, args.get("limit",2**30), args.get("lose_ack",False))
            elif op == "corrupt":
                part = self.nas/"staging"/"demo"/key(args["event"])/(key(args["view"])+".mp4")
                data = part.read_bytes()
                part.write_bytes(bytes([data[0]^1])+data[1:])
            elif not self.signals["power"]:
                result = "off"
            elif op == "begin":
                self.vehicle.begin(args["event"],args.get("views",["front"]),args.get("kind","sentry"))
            elif op == "finish":
                self.vehicle.finish(args["event"],args.get("view","front"))
                path = self.usb / key(args["event"])
                if (path/"manifest.json").exists():
                    body,obj = load(path)
                    self.expected[obj["event"]] = (digest(body), {f["name"]:f["sha256"] for f in obj["files"]})
            elif op == "overwrite":
                event = key(args["event"])
                shutil.rmtree(self.usb/event)
                self.vehicle.open.pop(event,None)
            else:
                raise ValueError("unknown scenario action")
            rows = q.db.execute("SELECT event,state FROM events ORDER BY event").fetchall()
            row = {"step":len(self.trace),"result":result,"sent":self.sent,
                   "queued":[e for e,s in rows if s=="pending"],
                   "verified":[e for e,s in rows if s=="verified"]}
            detail["usage"] = q.status()["usage"]
            self.trace.append(row)
            self.details.append(detail)
            return row
        finally:
            q.db.close()

    def restore(self):
        restored = {}
        for event in self.trace[-1]["verified"]:
            target = self.root / ("restored-"+event)
            h = Receiver(self.nas).restore("demo",event,target)
            want_hash, want_files = self.expected[event]
            assert h == want_hash
            checked = {p.relative_to(target).as_posix():hash_file(p) for p in target.rglob("*")
                       if p.is_file() and p.name != "manifest.json"}
            assert checked == want_files
            restored[event] = {"receipt":h,"files":checked}
        actual = self.nas/"archive"/"demo"
        archived = sorted(p.name for p in actual.iterdir()) if actual.exists() else []
        assert archived == sorted(restored)
        return restored


def run(root, steps, payload):
    root = Path(root)
    ref_path = root/"reference"
    ref_path.mkdir()
    reference = Lab(ref_path, payload)
    for step in steps:
        params = dict(step)
        expected = params.pop("expect",{})
        row = reference.step(**params)
        for field,value in expected.items():
            assert row[field] == value, (row,field,value)
    results = {}
    for adapter in ("subprocess","tcp"):
        path = root/adapter
        path.mkdir()
        actual = RealLab(path,payload,adapter)
        for step, expected in zip(steps,reference.trace):
            params = {k:v for k,v in step.items() if k != "expect"}
            got = actual.step(**params)
            assert got == expected, (adapter,expected,got)
        results[adapter] = {"trace":actual.trace,"detail":actual.details,"restored":actual.restore()}
        assert actual.trace == reference.trace
    assert results["subprocess"]["restored"] == results["tcp"]["restored"]
    for event, evidence in results["subprocess"]["restored"].items():
        reference_archive = reference.receiver.archive/event
        assert digest((reference_archive/"manifest.json").read_bytes()) == evidence["receipt"]
        assert all(hash_file(reference_archive/name) == sha for name,sha in evidence["files"].items())
    return {"reference":reference.trace,"adapters":results,
            "scope":"synthetic MP4/bytes; full response injected; actual subprocess/TCP I/O, queue and restore"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", nargs="*", type=Path)
    args = parser.parse_args()
    for scenario in args.scenario or [ROOT/"scenarios/recovery.json",ROOT/"scenarios/integrity.json"]:
        with tempfile.TemporaryDirectory(prefix="xiaom-parity-") as temp:
            root = Path(temp)
            clip = root/"pattern.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=10",
                            "-t","1","-c:v","mpeg4","-threads","1",str(clip)],check=True)
            print(json.dumps({"scenario":scenario.name,**run(root,json.loads(scenario.read_text()),clip.read_bytes())},
                             separators=(",",":")))


if __name__ == "__main__":
    main()
