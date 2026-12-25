"""Synthetic vehicle-side USB writer; never writes a raw device or real footage.

MiCam layout is a *candidate*, not a reconstruction of YU7 firmware.  A
dedicated Bench gadget exFAT mount or a new empty fixture directory is required.
All recording files are owned by this invocation. Reports go to stdout (host).
"""
import argparse
from collections import defaultdict, deque
from datetime import datetime, timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import struct
import stat
import subprocess
import time

from bench.host_benchmark import verify_usb_mount, rolling_minimum

MIB = 1024 * 1024
VIEWS = ("Front", "Back", "LeftBack", "RightBack")
CATEGORIES = ("RecentClips", "Savedclips", "SentryClips")
PRESETS = {
    # Encoded payload is a 1-second synthetic movie + a valid ISO-BMFF free box.
    # Rate and segment duration model storage traffic, not real footage bitrate.
    "smoke": dict(rate=0.5, seconds=1, events=4, segments=1, retention=2,
                  close_delay=0.01, incomplete_every=4),
    "nominal": dict(rate=4, seconds=60, events=6, segments=1, retention=2,
                    close_delay=0.5, incomplete_every=0),
    "stress": dict(rate=25, seconds=60, events=6, segments=1, retention=2,
                   close_delay=1, incomplete_every=0),
}
BASE_DATE = datetime(2026, 1, 1)
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW


def percentile(samples, percentile):
    return sorted(samples)[math.ceil(len(samples) * percentile) - 1] if samples else None


def rolling_maximum(bins, seconds=60):
    if len(bins) < seconds:
        return None
    window = maximum = sum(bins[:seconds])
    for i in range(seconds, len(bins)):
        window += bins[i] - bins[i-seconds]
        maximum = max(maximum, window)
    return maximum / seconds / 1_000_000


def synthetic_movie():
    # Generate offline before any write measurement or mount access.
    # A seekable normal MP4 has its moov box last, unlike fragmented output.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="xiaomiauto-host-src-") as folder:
        path = Path(folder) / "sample.mp4"
        subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "color=c=black:s=160x120:r=10", "-t", "1",
             "-c:v", "mpeg4", str(path)], check=True, timeout=30)
        movie = path.read_bytes()
    offset = 0
    while offset + 8 <= len(movie):
        size, kind = struct.unpack_from(">I4s", movie, offset)
        if size < 8 or offset + size > len(movie):
            raise ValueError("unexpected synthetic MP4 box")
        if kind == b"moov":
            if offset + size != len(movie):
                raise ValueError("synthetic MP4 index must be last")
            return movie[:offset], movie[offset:]
        offset += size
    raise ValueError("synthetic MP4 missing last moov")


def corpus(seed=271828):
    return random.Random(seed).randbytes(4*MIB)


def source_probe(amount_mib=256):
    if not 16 <= amount_mib <= 1024:
        raise ValueError("source probe must be 16–1024 MiB")
    block = corpus()
    remaining = amount_mib*MIB
    digest = hashlib.sha256()
    start = time.monotonic()
    while remaining:
        part = memoryview(block)[:min(remaining, len(block))]
        digest.update(part)
        remaining -= len(part)
    elapsed = time.monotonic()-start
    return {"evidence": "RAM source + SHA256 only; not USB throughput",
            "bytes": amount_mib*MIB, "elapsed_seconds": elapsed,
            "MB_s": amount_mib*MIB/elapsed/1_000_000,
            "sha256": digest.hexdigest()}


def movie_parts(prefix, index, block, total, key, incomplete):
    """Yield exact-size MP4 with a deterministic free (padding) box and late moov."""
    unique = hashlib.sha256(key.encode()).digest()
    padding = total - len(prefix) - len(index) - 8
    if padding < len(unique) or padding + 8 >= 2**32:
        raise ValueError("clip size outside synthetic MP4 bounds")
    yield prefix + struct.pack(">I4s", padding + 8, b"free") + unique
    remaining = padding - len(unique)
    while remaining:
        part = memoryview(block)[:min(remaining, MIB)]
        yield part
        remaining -= len(part)
    if not incomplete:
        yield index


class Journal:
    def __init__(self, emit):
        self.start = time.monotonic()
        self.emit = emit
        self.bytes = 0
        self.bins = defaultdict(int)
        self.flushes = []

    def now(self):
        return time.monotonic()-self.start

    def log(self, kind, **values):
        row = {"kind": kind, "relative_seconds": round(self.now(), 6), **values}
        self.emit(row)

    def write(self, fd, data, digest):
        data = memoryview(data)
        while data:
            n = os.write(fd, data)
            if n <= 0:
                raise OSError("short recording write")
            digest.update(data[:n])
            self.bytes += n
            self.bins[int(self.now())] += n
            data = data[n:]

    def sync(self, fd):
        start = time.monotonic()
        os.fsync(fd)
        self.flushes.append((time.monotonic()-start)*1000)

    def summary(self, elapsed):
        bins = [self.bins[i] for i in range(int(elapsed))]
        return {"payload_bytes_including_sidecars": self.bytes,
                "elapsed_seconds": elapsed,
                "average_buffered_submission_MB_s": self.bytes/elapsed/1_000_000,
                "one_second_bytes_complete_bins": bins,
                "minimum_rolling_60s_buffered_MB_s": rolling_minimum(bins),
                "maximum_rolling_60s_buffered_MB_s": rolling_maximum(bins),
                "fsync_samples": len(self.flushes),
                "fsync_p95_ms": percentile(self.flushes, .95),
                "fsync_p99_ms": percentile(self.flushes, .99),
                "fsync_max_ms": max(self.flushes, default=None),
                "physical_qualification": False}


def new_dir(parent, name):
    os.mkdir(name, 0o700, dir_fd=parent)
    return os.open(name, DIR, dir_fd=parent)


def reserve_check(root_fd, required, reserve):
    usage = os.fstatvfs(root_fd)
    if usage.f_bavail*usage.f_frsize < required+reserve:
        raise OSError("insufficient recording space/reserve; stop rather than delete unknown data")


def remove_owned(parent, name, files):
    # No tree recursion, no aliases, no cleanup of files outside our inventory.
    event = os.open(name, DIR, dir_fd=parent)
    try:
        if set(os.listdir(event)) != set(files):
            raise ValueError("unexpected event contents: retention refuses deletion")
        for leaf in files:
            current = os.stat(leaf, dir_fd=event, follow_symlinks=False)
            if not stat.S_ISREG(current.st_mode) or (current.st_dev,current.st_ino,current.st_size)!=files[leaf]:
                raise ValueError("recording identity changed: retention refuses deletion")
        for leaf in files:
            os.unlink(leaf, dir_fd=event)
        os.fsync(event)
    finally:
        os.close(event)
    os.rmdir(name, dir_fd=parent)
    os.fsync(parent)


def simulate(root, *, fixture, rate, seconds, events, segments, retention,
             close_delay, incomplete_every, reserve_mib, max_total_mib,
             views=VIEWS, categories=CATEGORIES, emit=lambda x: None):
    if (not math.isfinite(rate) or not 0.05 <= rate <= 250
            or type(seconds) is not int or not 1 <= seconds <= 300
            or type(events) is not int or not 1 <= events <= 1000
            or type(segments) is not int or not 1 <= segments <= 20
            or type(retention) is not int or not 1 <= retention <= events
            or not math.isfinite(close_delay) or not 0 <= close_delay <= 60
            or type(incomplete_every) is not int or not 0 <= incomplete_every <= events
            or type(reserve_mib) is not int or not 64 <= reserve_mib <= 1048576
            or type(max_total_mib) is not int or not 1 <= max_total_mib <= 1048576):
        raise ValueError("invalid bounded simulator configuration")
    if (not views or len(views) != len(set(views)) or not set(views)<=set(VIEWS)
            or not categories or not set(categories)<=set(CATEGORIES)):
        raise ValueError("unsupported camera/category")
    if events*segments*(seconds+len(views)*close_delay) > 86400:
        raise ValueError("one invocation limited to 24h")
    total = int(rate * 1_000_000 * seconds / len(views))
    if total > 1024*MIB or total*len(views)*events*segments + events*256 > max_total_mib*MIB:
        raise ValueError("per-clip or total write cap exceeded")
    prefix, index = synthetic_movie()
    block = corpus()
    if total < len(prefix)+len(index)+40:
        raise ValueError("requested per-view payload too small")
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("root must be an existing real directory")
    root = root.resolve(strict=True)
    root_fd = os.open(root, DIR)
    opened = []
    try:
        if os.listdir(root_fd) or (fixture and root.name != "xiaomiauto-host-fixture"):
            raise ValueError("requires empty disposable root (fixture: xiaomiauto-host-fixture)")
        initial_stat = os.fstat(root_fd)
        identity = None if fixture else verify_usb_mount(root, root_fd)

        def guard():
            visible = root.stat()
            if (visible.st_dev, visible.st_ino) != (initial_stat.st_dev, initial_stat.st_ino):
                raise ValueError("recording mount replaced")
            if not fixture and verify_usb_mount(root,root_fd) != identity:
                raise ValueError("USB gadget identity changed")

        guard()
        micam = new_dir(root_fd, "MiCam")
        opened.append(micam)
        category_fds = {}
        for cat in CATEGORIES:
            category_fds[cat] = new_dir(micam, cat)
            opened.append(category_fds[cat])
        os.fsync(micam)
        os.fsync(root_fd)
        records = {c: deque() for c in CATEGORIES}
        probe = source_probe()
        journal = Journal(emit)
        journal.log("start", evidence="local fixture" if fixture else "dedicated USB bench (physical/virtual unclassified)",
                    negotiated_mbps=None if fixture else identity[2],
                    rate_MB_s=rate, segment_write_seconds=seconds, views=list(views),
                    categories=list(categories), source_probe=probe)
        complete = partial = rotated = 0
        for event_no in range(events):
            guard()
            category = categories[event_no % len(categories)]
            parent = category_fds[category]
            name = f"event-{event_no+1:06d}"
            broken = bool(incomplete_every and (event_no+1)%incomplete_every==0)
            # Annotate synthetic hotspot state, no privileged network change.
            journal.log("event_start", event=name, category=category,
                        synthetic_hotspot_available=event_no % 4 != 1,
                        synthetic_vehicle_mode="sentry" if category=="SentryClips" else "driving",
                        incomplete_requested=broken)
            reserve_check(root_fd,total*len(views)*segments+256,reserve_mib*MIB)
            event = new_dir(parent, name)
            files = {}
            try:
                for segment_no in range(segments):
                    guard()
                    stamp = (BASE_DATE + timedelta(seconds=(event_no*segments+segment_no)*seconds)).strftime("%Y-%m-%d_%H-%M-%S")
                    active = []
                    start = time.monotonic()
                    written_before = journal.bytes
                    try:
                        for v in views:
                            leaf = f"{stamp}_{v}.mp4"
                            is_partial = broken and segment_no==segments-1 and v==views[-1]
                            fd = os.open(leaf, NEW, 0o600, dir_fd=event)
                            parts = iter(movie_parts(prefix,index,block,total,f"{name}/{leaf}",is_partial))
                            active.append([leaf, fd, parts, hashlib.sha256(), is_partial, 0])
                        # One chunk per active camera per sweep; before the moov
                        # all files have final names but no readable stream index.
                        while True:
                            progress = False
                            for entry in active:
                                try:
                                    part = next(entry[2])
                                except StopIteration:
                                    continue
                                progress = True
                                # Delay the last index separately; simulate late
                                # close/writeback while other cameras progress.
                                if part is index and close_delay:
                                    time.sleep(close_delay)
                                journal.write(entry[1], part, entry[3])
                                entry[5] += len(part)
                                desired = start + (journal.bytes-written_before)/(rate*1_000_000)
                                wait = desired-time.monotonic()
                                if wait > 0:
                                    time.sleep(wait)
                            if not progress:
                                break
                        for leaf, fd, _, digest, is_partial, size in active:
                            journal.sync(fd)
                            files[leaf] = {"sha256":digest.hexdigest(),"bytes":size,
                                           "closed":not is_partial}
                    finally:
                        for entry in active:
                            os.close(entry[1])
                    journal.sync(event)
                    journal.log("segment_finished", event=name, category=category,
                                segment=segment_no+1, bytes=journal.bytes-written_before,
                                file_index_complete=not (broken and segment_no==segments-1))
                side = json.dumps({"synthetic":True,"event":name},sort_keys=True).encode()
                fd = os.open("loc.json", NEW, 0o600, dir_fd=event)
                dig = hashlib.sha256()
                try:
                    journal.write(fd,side,dig)
                    journal.sync(fd)
                finally:
                    os.close(fd)
                files["loc.json"]={"sha256":dig.hexdigest(),"bytes":len(side),"closed":True}
                journal.sync(event)
                identities = {}
                for leaf in files:
                    st = os.stat(leaf, dir_fd=event, follow_symlinks=False)
                    identities[leaf] = (st.st_dev,st.st_ino,st.st_size)
            finally:
                os.close(event)
            journal.sync(parent)
            if broken:
                partial += 1
            else:
                complete += 1
                records[category].append((name,identities))
            journal.log("event_partial" if broken else "event_closed",
                        event=name, category=category, inventory=files)
            guard()
            while len(records[category]) > retention:
                old, leaves = records[category].popleft()
                remove_owned(parent,old,leaves)
                rotated += 1
                journal.log("retention_rotated", category=category, event=old)
        elapsed = journal.now()
        report = journal.summary(elapsed)
        journal.log("summary", **report, complete_events=complete,
                    partial_events=partial, rotated_events=rotated,
                    limit_MB_s=rate, evidence="synthetic recording workload; use direct-I/O host-benchmark for T02")
        return report
    finally:
        for fd in reversed(opened):
            os.close(fd)
        os.close(root_fd)


def verify_report(root, report, *, fixture):
    """Validate retained complete/partial bytes after clean unmount/remount.

    The journal is an independent host inventory. Rotation may remove only
    previously reported events. Never trust journal names as filesystem paths.
    This is a read-only operation and cannot prove that an unflushed write
    survived an actual power interruption.
    """
    retained={}
    summary=None
    last_kind=None
    report=Path(report)
    if report.is_symlink() or not report.is_file() or report.stat().st_size>64*MIB:
        raise ValueError("invalid independent host journal")
    with report.open() as stream:
        for line in stream:
            item=json.loads(line)
            kind=item.get("kind")
            last_kind=kind
            if kind=="summary":
                summary=item
                continue
            if kind not in ("event_closed","event_partial","retention_rotated"):
                continue
            category,event=item.get("category"),item.get("event")
            if category not in CATEGORIES or not isinstance(event,str) or not re.fullmatch(r"event-[0-9]{6}",event):
                raise ValueError("invalid journal event")
            key=(category,event)
            if kind=="retention_rotated":
                if key not in retained:
                    raise ValueError("rotation of unknown event")
                del retained[key]
                continue
            inv=item.get("inventory")
            if key in retained or not isinstance(inv,dict) or not inv or len(inv)>81:
                raise ValueError("invalid journal inventory")
            for name,entry in inv.items():
                if not (name=="loc.json" or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}_(Front|Back|LeftBack|RightBack)\.mp4",name)):
                    raise ValueError("invalid journal filename")
                if (not isinstance(entry,dict) or type(entry.get("bytes")) is not int
                        or not 0<entry["bytes"]<=1024*MIB
                        or not isinstance(entry.get("sha256"),str)
                        or not re.fullmatch(r"[0-9a-f]{64}",entry["sha256"])):
                    raise ValueError("invalid journal digest")
            retained[key]=inv
    if last_kind!="summary" or not summary:
        raise ValueError("journal ended before completed run; inspect durable close rows separately")
    root=Path(root)
    if root.is_symlink() or not root.is_dir() or (fixture and root.name!="xiaomiauto-host-fixture"):
        raise ValueError("invalid disposable root")
    root=root.resolve(strict=True)
    rfd=os.open(root,DIR)
    count=amount=0
    try:
        identity=None if fixture else verify_usb_mount(root,rfd)
        if set(os.listdir(rfd))!={"MiCam"}:
            raise ValueError("unexpected root inventory")
        mfd=os.open("MiCam",DIR,dir_fd=rfd)
        try:
            if set(os.listdir(mfd))!=set(CATEGORIES):
                raise ValueError("unexpected MiCam categories")
            for cat in CATEGORIES:
                cfd=os.open(cat,DIR,dir_fd=mfd)
                try:
                    if set(os.listdir(cfd))!={evt for c,evt in retained if c==cat}:
                        raise ValueError("event inventory mismatch")
                    for (c,evt),inv in retained.items():
                        if c!=cat:
                            continue
                        efd=os.open(evt,DIR,dir_fd=cfd)
                        try:
                            if set(os.listdir(efd))!=set(inv):
                                raise ValueError("file inventory mismatch")
                            for leaf,wanted in inv.items():
                                fd=os.open(leaf,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=efd)
                                try:
                                    st=os.fstat(fd)
                                    if not stat.S_ISREG(st.st_mode) or st.st_size!=wanted["bytes"]:
                                        raise ValueError("file size/type mismatch")
                                    digest=hashlib.sha256()
                                    while chunk:=os.read(fd,MIB):
                                        digest.update(chunk)
                                    if digest.hexdigest()!=wanted["sha256"]:
                                        raise ValueError("file digest mismatch")
                                    amount+=st.st_size
                                    count+=1
                                finally:
                                    os.close(fd)
                        finally:
                            os.close(efd)
                finally:
                    os.close(cfd)
        finally:
            os.close(mfd)
        if not fixture and verify_usb_mount(root,rfd)!=identity:
            raise ValueError("USB gadget identity changed")
        return {"evidence":"retained bytes matched independent host journal; remount is operator action",
                "files_verified":count,"bytes_verified":amount,"retained_events":len(retained),
                "physical_qualification":False}
    finally:
        os.close(rfd)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--mount",type=Path,help="empty, writable XIAOMBENCH exFAT gadget volume")
    group.add_argument("--fixture-dir",type=Path,help="empty xiaomiauto-host-fixture directory")
    group.add_argument("--source-probe",action="store_true",help="RAM-only source + hash speed")
    p.add_argument("--confirm-disposable",action="store_true")
    p.add_argument("--verify-report",type=Path,help="read-only compare retained files to completed JSONL journal")
    p.add_argument("--profile",choices=PRESETS,default="smoke")
    p.add_argument("--rate",type=float,help="aggregate decimal MB/s")
    p.add_argument("--seconds",type=int,help="per-segment nominal write duration")
    p.add_argument("--events",type=int)
    p.add_argument("--segments",type=int)
    p.add_argument("--retention",type=int,help="complete event folders retained per category")
    p.add_argument("--close-delay",type=float)
    p.add_argument("--incomplete-every",type=int,help="leave last camera index missing every N events")
    p.add_argument("--views",nargs="+",choices=VIEWS,default=VIEWS)
    p.add_argument("--categories",nargs="+",choices=CATEGORIES,default=CATEGORIES)
    p.add_argument("--reserve-mib",type=int,default=1024)
    p.add_argument("--max-total-mib",type=int,default=16384)
    a = p.parse_args()
    if a.source_probe:
        if a.verify_report:
            p.error("--source-probe cannot verify a journal")
        print(json.dumps(source_probe()),flush=True)
        return
    if not a.confirm_disposable:
        p.error("--confirm-disposable required; existing recordings are not allowed")
    if a.verify_report:
        print(json.dumps(verify_report(a.mount or a.fixture_dir,a.verify_report,fixture=a.fixture_dir is not None)),flush=True)
        return
    opts = {name:getattr(a,name) if getattr(a,name) is not None else default
            for name,default in PRESETS[a.profile].items()}
    simulate(a.mount or a.fixture_dir, fixture=a.fixture_dir is not None,
             views=a.views,categories=a.categories,reserve_mib=a.reserve_mib,
             max_total_mib=a.max_total_mib,
             emit=lambda row:print(json.dumps(row,sort_keys=True),flush=True),**opts)


if __name__ == "__main__":
    main()
