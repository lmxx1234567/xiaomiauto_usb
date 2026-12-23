"""Deterministic reference models. Only operate inside a new test workspace."""
import hashlib
import json
import re
import shutil
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("Invalid synthetic identifier")
    return value


def manifest(event, clips):
    return {"version": 1, "device": "demo", "event": event, "files": [
        {"name": name, "bytes": len(data), "sha256": digest(data)}
        for name, data in sorted(clips.items())
    ]}


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


class Vehicle:
    """A clip becomes eligible only after all declared views finish."""

    def __init__(self, root, video):
        self.root = root
        self.video = video
        self.open = {}

    def begin(self, event, views, kind):
        if not views or len(set(views)) != len(views) or kind not in ("sentry", "drive"):
            raise ValueError("Invalid recording")
        names = [key(view) + ".mp4" for view in views]
        folder = self.root / key(event)
        folder.mkdir()
        self.open[event] = (kind, names)
        for name in names:
            (folder / name).write_bytes(self.video[:len(self.video) // 2])

    def finish(self, event, view):
        folder = self.root / key(event)
        kind, names = self.open[event]
        name = key(view) + ".mp4"
        if name not in names:
            raise ValueError("Undeclared view")
        (folder / name).write_bytes(self.video)
        clips = {n: (folder / n).read_bytes() for n in names}
        if all(len(data) == len(self.video) for data in clips.values()):
            del self.open[event]
            if kind == "sentry":
                (folder / "manifest.json").write_bytes(encode(manifest(event, clips)))


class Receiver:
    """Reference sink. All file names come from the synthetic vehicle model."""

    def __init__(self, root):
        self.root = root
        self.staging = root / "staging"
        self.archive = root / "archive"
        self.staging.mkdir(exist_ok=True)
        self.archive.mkdir(exist_ok=True)

    def receive(self, source, limit):
        body = (source / "manifest.json").read_bytes()
        event = source.name
        final = self.archive / event
        if final.exists():
            if (final / "manifest.json").read_bytes() != body:
                return "conflict", 0
            return digest(body), 0
        dest = self.staging / event
        dest.mkdir(exist_ok=True)
        count = 0
        for item in json.loads(body)["files"]:
            name = item["name"]
            part = dest / name
            offset = part.stat().st_size if part.exists() else 0
            with (source / name).open("rb") as src, part.open("ab") as out:
                src.seek(offset)
                count += out.write(src.read(limit - count))
            if part.stat().st_size < item["bytes"]:
                return "partial", count
            if digest(part.read_bytes()) != item["sha256"]:
                part.unlink()
                return "corrupt", count
        (dest / "manifest.json").write_bytes(body)
        dest.rename(final)
        return digest(body), count


class Lab:
    """One explicit step per action. No wall clock, radios or real power control."""

    def __init__(self, root, video, receiver=Receiver, vehicle=Vehicle):
        self.root = Path(root)
        for name in ("usb", "queue", "nas", "receipts"):
            (self.root / name).mkdir()
        self.video = video
        self.vehicle = vehicle(self.root / "usb", video)
        self.receiver = receiver(self.root / "nas")
        self.signals = dict(power=True, hotspot=True, internet=True, nas=True,
                            full=False, hot=False, busy=False, quota=True)
        self.sent = 0
        self.trace = []

    def backup(self, limit, lose_ack):
        if type(limit) is not int or limit <= 0:
            raise ValueError("Expected a positive byte budget")
        if not self.signals["power"]:
            return "off"
        for flag in ("hot", "busy"):
            if self.signals[flag]:
                return flag
        queue = self.root / "queue"
        receipts = self.root / "receipts"
        conflict = False
        for path in sorted((self.root / "usb").glob("*/manifest.json")):
            event = path.parent.name
            if (receipts / event).exists():
                conflict |= (receipts / event).read_text() != digest(path.read_bytes())
                continue
            if (queue / event).exists():
                conflict |= (queue / event / "manifest.json").read_bytes() != path.read_bytes()
                continue
            shutil.copytree(path.parent, queue / event)
        for flag in ("hotspot", "internet", "nas", "quota"):
            if not self.signals[flag]:
                return "no_" + flag
        if self.signals["full"]:
            return "full"
        for source in sorted(queue.iterdir()):
            state, count = self.receiver.receive(source, limit)
            self.sent += count
            if state == "conflict":
                continue
            body = (source / "manifest.json").read_bytes()
            if state == digest(body):
                if lose_ack:
                    return "lost_ack"
                (receipts / source.name).write_text(state)
                shutil.rmtree(source)
                return "receipt"
            return state
        return "conflict" if conflict or any(queue.iterdir()) else "idle"

    def step(self, op, **args):
        result = op
        if op == "set":
            for name, value in args.items():
                if name not in self.signals or type(value) is not bool:
                    raise ValueError("Unknown signal or non-boolean value")
                self.signals[name] = value
            if not self.signals["power"]:
                self.vehicle.open.clear()
        elif op == "tick":
            result = self.backup(args.get("limit", 2**30), args.get("lose_ack", False))
        elif op == "corrupt":
            part = self.receiver.staging / key(args["event"]) / (key(args["view"]) + ".mp4")
            data = part.read_bytes()
            part.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        elif not self.signals["power"]:
            result = "off"
        elif op == "begin":
            self.vehicle.begin(args["event"], args.get("views", ["front"]), args.get("kind", "sentry"))
        elif op == "finish":
            self.vehicle.finish(args["event"], args.get("view", "front"))
        elif op == "overwrite":
            event = key(args["event"])
            shutil.rmtree(self.root / "usb" / event)
            self.vehicle.open.pop(event, None)
        else:
            raise ValueError(f"Unknown operation {op}")
        row = {"step": len(self.trace), "result": result, "sent": self.sent,
               "queued": sorted(p.name for p in (self.root / "queue").iterdir()),
               "verified": sorted(p.name for p in (self.root / "receipts").iterdir())}
        self.trace.append(row)
        return row
