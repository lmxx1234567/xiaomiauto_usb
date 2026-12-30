"""Offline staging and persistent transfer/accounting state."""
import base64
import contextlib
import datetime as dt
import fcntl
import json
import os
import select
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from .manifest import (MANIFEST, MAX_CHUNK, LARGE_CHUNK, WIDE_BINARY_CHUNK, checked_path, digest, ident, inspect, load,
                       sync_dir, sync_tree, verify, write_file, unique_object)
from .receiver import MAX_FRAME, LARGE_FRAME
from .framing import encode_request, MAX_HEADER, PREFIX, VERSION as BINARY_VERSION
from .session import ReusableSession
from .snapshot_mount import PinnedView, SnapshotMountUnavailable
from .timing import MAX_EVENT_PROOFS, phase

class Queue:
    def __init__(self, root):
        self.timing = None
        self._media_probe_cache = None
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.spool = self.root / "spool"
        self.spool.mkdir(exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.root / "queue.sqlite", timeout=30)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS events (
            device TEXT, event TEXT, hash TEXT, created REAL, state TEXT,
            PRIMARY KEY(device,event));
          CREATE TABLE IF NOT EXISTS observations (
            device TEXT, event TEXT, hash TEXT, view TEXT,
            PRIMARY KEY(device,event));
          CREATE TABLE IF NOT EXISTS usage (
            period TEXT PRIMARY KEY, payload INTEGER, framed INTEGER,
            reserved INTEGER);
          CREATE TABLE IF NOT EXISTS status (key TEXT PRIMARY KEY,value TEXT);
          CREATE TABLE IF NOT EXISTS unarchived (
            device TEXT, event TEXT, hash TEXT, reason TEXT,
            PRIMARY KEY(device,event,hash));
        """)
        self.db.commit()
        sync_dir(self.root)

    @contextlib.contextmanager
    def locked(self, role="other"):
        with (self.root / ".lock").open("a") as lock:
            with phase(self.timing, role+"_lock_wait"):
                fcntl.flock(lock, fcntl.LOCK_EX)
            with phase(self.timing, role+"_lock_held"):
                yield

    def _set(self, key, val):
        self.db.execute("INSERT OR REPLACE INTO status VALUES (?,?)", (key,str(val)))

    def _recover(self):
        """Reconcile durable spools without silently replacing any event."""
        for device in self.spool.iterdir():
            if not device.is_dir() or device.is_symlink():
                continue
            ident(device.name)
            for event in device.iterdir():
                if event.name.startswith(".incoming-"):
                    shutil.rmtree(event)
                    sync_dir(device)
                    continue
                ident(event.name)
                row = self.db.execute("SELECT hash,state FROM events WHERE device=? AND event=?",
                                      (device.name,event.name)).fetchone()
                try:
                    body, obj = load(event)
                    if (obj["device"],obj["event"]) != (device.name,event.name):
                        raise ValueError("wrong spool identity")
                    h = digest(body)
                    if row and row[0] != h:
                        raise ValueError("spool conflict")
                    if row and row[1] == "verified":
                        shutil.rmtree(event)
                        sync_dir(device)
                    elif not row:
                        verify(event, body)
                        self.db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                                        (device.name,event.name,h,time.time(),"pending"))
                except (ValueError,OSError):
                    self._set("warning","invalid_spool")
        for device,event in self.db.execute("SELECT device,event FROM events WHERE state='pending'"):
            if not (self.spool/device/event).is_dir():
                self._set("warning","missing_pending_data")
        self.db.commit()

    def observe(self, view, snapshot_id, *, reserve=0, profile=None,
                _bench_before_apply=None, _scan_ready=None, _scan_check=None,
                _priority_stage=False, _scan_done=None):
        """Observe immutable synthetic or explicitly profiled candidate views.
        Two different identifiers with identical validated manifests are required.
        Candidate layout is experimental and never automatically selected.
        """
        ident(snapshot_id)
        pinned = view if isinstance(view,PinnedView) else None
        def check_pinned():
            if pinned is not None:
                try:
                    pinned.check()
                except SnapshotMountUnavailable:
                    if self._media_probe_cache is not None:
                        self._media_probe_cache.clear()
                    raise
        check_pinned()
        view = Path(view)
        # Reuse only successful probe results for full SHA-verified media in
        # distinct, verified immutable views on the opt-in priority scanner.
        cache = None
        if _priority_stage and profile is not None and pinned is not None:
            from .micam import MediaProbeCache
            if self._media_probe_cache is None:
                self._media_probe_cache = MediaProbeCache()
            cache = self._media_probe_cache
        if reserve < 0:
            raise ValueError("negative reserve")
        if (view.resolve().is_relative_to(self.root.resolve()) or
                self.root.resolve().is_relative_to(view.resolve())):
            raise ValueError("source and destination must be disjoint")
        counts = dict(staged=0, held=0, conflict=0)
        timing = self.timing
        staged_payload = 0
        pending_proofs = []
        dropped_proofs = 0
        def proof(kind, h, payload):
            nonlocal dropped_proofs
            if timing is not None and timing.proof_key is not None:
                if len(pending_proofs) < MAX_EVENT_PROOFS:
                    pending_proofs.append((kind,h,payload))
                else:
                    dropped_proofs += 1
        unknown_layout = False
        def folders():
            nonlocal unknown_layout
            if profile is not None:
                from .micam import discover
                try:
                    with phase(timing, "discover"):
                        return discover(pinned if pinned is not None else view,profile)
                except SnapshotMountUnavailable:
                    if cache is not None:
                        cache.clear()
                    raise
                except (ValueError,OSError):
                    unknown_layout = True
                    return []
            return sorted(view.iterdir())

        def scan(entries):
            from .micam import event_manifest
            for folder in entries:
                check_pinned()
                if folder.is_symlink() or not folder.is_dir():
                    yield None
                    continue
                try:
                    if profile is not None:
                        if cache is not None:
                            body,obj = event_manifest(folder,profile,timing=timing,_probe_cache=cache)
                        elif timing is None:
                            body,obj = event_manifest(folder,profile)
                        else:
                            body,obj = event_manifest(folder,profile,timing=timing)
                    else:
                        with phase(timing, "fixture_verify"):
                            body,obj = load(folder)
                            verify(folder, body)
                        if obj["event"] != folder.name:
                            raise ValueError("event directory mismatch")
                except SnapshotMountUnavailable:
                    if cache is not None:
                        cache.clear()
                    raise
                except (ValueError,OSError):
                    check_pinned()
                    yield None
                    continue
                check_pinned()
                yield folder,body,obj

        seen = set()

        def apply(entry):
            nonlocal staged_payload
            check_pinned()
            if entry is None:
                counts["held"] += 1
                return
            folder,body,obj = entry
            d,e = obj["device"],obj["event"]
            h = digest(body)
            seen.add((d,e))
            changed=self.db.execute("""UPDATE unarchived SET reason='source_missing'
                                      WHERE device=? AND event=? AND hash<>? AND reason='space_pressure'""",(d,e,h))
            if changed.rowcount:
                self._set("warning","possible_source_gap")
            existing = self.db.execute("SELECT hash FROM events WHERE device=? AND event=?", (d,e)).fetchone()
            if existing:
                if existing[0] != h:
                    counts["conflict"] += 1
                    self._set("warning","event_id_conflict")
                return
            previous = self.db.execute("SELECT hash,view FROM observations WHERE device=? AND event=?", (d,e)).fetchone()
            self.db.execute("INSERT OR REPLACE INTO observations VALUES (?,?,?,?)",(d,e,h,snapshot_id))
            payload = sum(f["bytes"] for f in obj["files"])
            if not previous or previous[0] != h or previous[1] == snapshot_id:
                counts["held"] += 1
                proof("observed",h,payload)
                return
            total = payload + len(body)
            if shutil.disk_usage(self.spool).free < total + reserve:
                counts["held"] += 1
                self._set("warning","space_pressure")
                self.db.execute("INSERT OR REPLACE INTO unarchived VALUES (?,?,?,?)",
                                (d,e,h,"space_pressure"))
                proof("observed",h,payload)
                return
            parent = self.spool / d
            parent.mkdir(exist_ok=True, mode=0o700)
            with phase(timing, "stage_parent_sync"):
                sync_dir(self.spool)
            tmp = parent / (".incoming-" + e)
            final = parent / e
            with phase(timing, "stage_copy"):
                shutil.copytree(folder,tmp,symlinks=True)
            if profile is not None:
                # Only the independent spool receives our generated manifest.
                with phase(timing, "stage_manifest"):
                    write_file(tmp / MANIFEST,body)
            with phase(timing, "stage_spool_verify"):
                verify(tmp,body)
            with phase(timing, "stage_file_fsync"):
                for p in tmp.rglob("*"):
                    if p.is_file():
                        with p.open("rb") as f:
                            os.fsync(f.fileno())
            with phase(timing, "stage_dir_fsync"):
                sync_tree(tmp)
            check_pinned()
            with phase(timing, "stage_rename_parent_sync"):
                tmp.rename(final)
                sync_dir(parent)
            self.db.execute("INSERT INTO events VALUES (?,?,?,?,?)",(d,e,h,time.time(),"pending"))
            self.db.execute("DELETE FROM unarchived WHERE device=? AND event=? AND hash=?",(d,e,h))
            counts["staged"] += 1
            staged_payload += total-len(body)
            proof("staged",h,payload)

        def finish():
            check_pinned()
            if unknown_layout:
                self.db.execute("DELETE FROM observations WHERE device=?",(profile.device,))
                self._set("warning","unknown_candidate_layout")
                counts["held"] += 1
                return
            # Require consecutive valid observations, not just any two scans.
            for d,e in self.db.execute("SELECT device,event FROM observations").fetchall():
                if (d,e) not in seen and (profile is None or d == profile.device):
                    self.db.execute("DELETE FROM observations WHERE device=? AND event=?",(d,e))
                    changed=self.db.execute("""UPDATE unarchived SET reason='source_missing'
                                              WHERE device=? AND event=? AND reason='space_pressure'""",(d,e))
                    if changed.rowcount:
                        self._set("warning","possible_source_gap")

        def commit():
            nonlocal staged_payload, dropped_proofs
            check_pinned()
            with phase(timing, "observe_commit"):
                self.db.commit()
            if timing is not None and staged_payload:
                timing.count("staged_payload_bytes",staged_payload)
                if _priority_stage and "first_stage_commit_mono_ns" not in timing.fields:
                    timing.stamp("first_stage_commit")
                timing.stamp("stage_commit")
            if timing is not None:
                for kind,h,payload in pending_proofs:
                    timing.event(kind,h,payload)
                if dropped_proofs:
                    timing.count("event_proofs_dropped",dropped_proofs)
            pending_proofs.clear()
            dropped_proofs = 0
            staged_payload = 0

        def recover():
            if _bench_before_apply is not None:
                _bench_before_apply()
            with phase(timing, "observe_recover"):
                self._recover()

        def prepare(entries):
            nonlocal manifest_bytes
            iterator = scan(entries)
            for _ in entries:
                with phase(timing, "bench_pure_scan"):
                    if _scan_check is not None:
                        _scan_check()
                    entry = next(iterator)
                    if _scan_check is not None:
                        _scan_check()
                    if entry is not None:
                        manifest_bytes += len(entry[1])
                    if manifest_bytes > 16*1024*1024:
                        raise ValueError("bench scan exceeds bounded result size")
                yield entry

        if _priority_stage:
            if profile is None or _bench_before_apply is None:
                raise ValueError("priority stage requires a prepared candidate scan")
            if _scan_check is not None:
                _scan_check()
            entries = folders()
            if len(entries) > 256:
                raise ValueError("bench scan exceeds bounded result size")
            # Existing event identities are an ordering hint only. Never infer
            # equality from a path, size, mtime, or a previous manifest.
            from .micam import event_key
            early, late = [], []
            for folder in entries:
                try:
                    key = event_key(folder,profile)
                except ValueError:
                    early.append(folder)  # still rejected by full validation
                    continue
                existing = self.db.execute("SELECT 1 FROM events WHERE device=? AND event=?",
                                           (profile.device,key)).fetchone()
                (late if existing else early).append(folder)
            manifest_bytes = 0

            @contextlib.contextmanager
            def applying(*, release=True):
                if _scan_ready is not None:
                    _scan_ready()
                try:
                    with self.locked("observe"):
                        # Roll back only this transaction on error. A durable
                        # spool rename remains recoverable by the normal path.
                        with self.db:
                            recover()
                            yield
                            commit()
                finally:
                    if release and _scan_done is not None:
                        _scan_done()

            for entry in prepare(early):
                if entry is None:
                    counts["held"] += 1
                    continue
                with applying():
                    apply(entry)
            prepared = list(prepare(late))
            # Missing/invalid observation cleanup and cursor eligibility
            # occur only after every candidate in this pinned view is scanned.
            # Keep stage priority through the caller's cursor commit, just
            # as in the original prepared scheduler.
            with applying(release=False):
                for entry in prepared:
                    apply(entry)
                finish()
            return counts

        # Opt-in prepared observation: pure immutable-view validation outside
        # the metadata lock. Recovery, stage and database operations use the
        # original lock; the caller pins the view until commit.
        prepared = None
        if _bench_before_apply is not None:
            prepared = []
            manifest_bytes = 0
            with phase(timing, "bench_pure_scan"):
                if _scan_check is not None:
                    _scan_check()
                for entry in scan(folders()):
                    if _scan_check is not None:
                        _scan_check()
                    if entry is not None:
                        manifest_bytes += len(entry[1])
                    if len(prepared) >= 256 or manifest_bytes > 16*1024*1024:
                        raise ValueError("bench scan exceeds bounded result size")
                    prepared.append(entry)
            if _scan_ready is not None:
                _scan_ready()
        with self.locked("observe"):
            try:
                recover()
                for entry in scan(folders()) if prepared is None else prepared:
                    apply(entry)
                finish()
                commit()
            except SnapshotMountUnavailable:
                self.db.rollback()
                raise
        return counts

    def _period(self, period):
        if not period:
            period = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")
        if len(period) != 7 or dt.date.fromisoformat(period+"-01").strftime("%Y-%m") != period:
            raise ValueError("invalid accounting month")
        newest = self.db.execute("SELECT MAX(period) FROM usage").fetchone()[0]
        if newest and period < newest:
            raise ValueError("accounting clock rollback")
        return period

    def _request(self, transport, req, period, quota, overhead, *, binary_frames=False, wide_binary=False):
        timing = self.timing
        with phase(timing, "request_prepare"):
            if binary_frames:
                frame = encode_request(req,wide_binary=wide_binary)
                payload = len(req["data"]) if req["op"]=="put" else 0
            else:
                frame = json.dumps(req,separators=(",",":")).encode()+b"\n"
                payload = len(base64.b64decode(req["data"])) if req["op"] == "put" else 0
        # Conservative application-level accounting. Physical/tunnel bytes must
        # be measured separately before vehicle qualification.
        reserved = len(frame)+overhead
        used = self.db.execute("SELECT reserved FROM usage WHERE period=?",(period,)).fetchone()
        if (used[0] if used else 0) + reserved > quota:
            return {"state":"quota"}
        self.db.execute("""INSERT INTO usage VALUES (?,?,?,?) ON CONFLICT(period)
                         DO UPDATE SET payload=payload+excluded.payload,
                         framed=framed+excluded.framed,reserved=reserved+excluded.reserved""",
                        (period,payload,len(frame),reserved))
        with phase(timing, "precharge_commit"):
            self.db.commit()  # charge before transmission; a crash cannot reset budget
        if timing is not None:
            timing.count("charged_payload_bytes",payload)
            timing.count("charged_frame_bytes",len(frame))
            timing.count("charged_reserved_bytes",reserved)
        with phase(timing, "request"), phase(timing, "request_"+req["op"]):
            result = transport.request(frame)
        if binary_frames and (not isinstance(result,dict) or type(result.get("binary_version")) is not int or
                              result["binary_version"] != BINARY_VERSION):
            return {"state":"transport_error"}
        return result

    def transfer(self, transport, *, quota, overhead=4096, period=None,
                 max_chunks=16, allow=False, reason="policy_unknown", permit=None,
                 payload_limit=None, large_chunks=False, binary_frames=False, wide_binary=False):
        if (type(wide_binary) is not bool or (wide_binary and not (binary_frames is True and large_chunks is True))):
            raise ValueError("wide binary requires explicit binary and large-chunk opt-in")
        if type(binary_frames) is not bool or type(max_chunks) is not int or min(quota,overhead,max_chunks) < 0 or (payload_limit is not None and
                (type(payload_limit) is not int or payload_limit <= 0)):
            raise ValueError("invalid limits")
        timing = self.timing
        with self.locked("transfer"):
            with phase(timing, "transfer_recover"):
                self._recover()
            period = self._period(period)
            def done(state):
                self._set("hold",state)
                with phase(timing, "transfer_state_commit"):
                    self.db.commit()
                return state
            if not allow:
                return done(reason)
            row = self.db.execute("""SELECT device,event,hash FROM events WHERE
                                  state='pending' ORDER BY created,device,event LIMIT 1""").fetchone()
            if not row:
                return done("idle")
            d,e,h = row
            def quarantine(state):
                self.db.execute("UPDATE events SET state='quarantined' WHERE device=? AND event=?",(d,e))
                self._set("warning",state)
                return done(state)
            path = self.spool / d / e
            try:
                with phase(timing, "transfer_spool_inspect"):
                    body,obj = inspect(path)
            except (ValueError,OSError):
                return quarantine("invalid_spool")
            if digest(body) != h:
                return quarantine("conflict")
            encoded = base64.b64encode(body).decode()
            reusable = (isinstance(transport,ReusableSession) and transport.reuse_status
                        and permit is not None)
            checkpoint_key = (h,period,quota,overhead,max_chunks,payload_limit,
                              large_chunks,binary_frames,wide_binary)
            using_cached_status = False
            def call(op, **args):
                if permit is not None:
                    hold=permit()
                    if hold != "ready":
                        return {"state":hold}
                if using_cached_status and transport.status_epoch() != epoch:
                    return {"state":"capture_deferred"}
                return self._request(transport,dict(op=op,manifest=encoded,**args),period,quota,overhead,
                                     binary_frames=binary_frames,wide_binary=wide_binary)
            def receipt(res):
                if res.get("receipt") != h:
                    return done("invalid_receipt")
                self.db.execute("UPDATE events SET state='verified' WHERE device=? AND event=?",(d,e))
                self._set("last_verified",time.time())
                with phase(timing, "receipt_commit"):
                    self.db.commit()
                if timing is not None:
                    payload = sum(f["bytes"] for f in obj["files"])
                    timing.count("verified_receipt_payload_bytes",payload)
                    timing.stamp("receipt_commit")
                    timing.event("verified",h,payload)
                with phase(timing, "receipt_cleanup"):
                    shutil.rmtree(path)
                    sync_dir(path.parent)
                return done("verified")
            try:
                epoch = transport.status_epoch() if reusable else None
                res = transport.take_status(checkpoint_key) if reusable else None
                if res is None:
                    res = call("status")
                else:
                    hold=permit()
                    if hold != "ready":
                        return done(hold)
                    if transport.status_epoch() != epoch:
                        res = call("status")
                    else:
                        using_cached_status = True
                        if timing is not None:
                            timing.count("status_reused",1)
                if res["state"] == "receipt":
                    return receipt(res)
                if res["state"] == "conflict":
                    return quarantine("conflict")
                if res["state"] != "pending":
                    return done(res["state"])
                # Exact allowlist; absent, malformed, unsupported, or
                # disabled capability cannot increase the legacy chunk size.
                advertised = res.get("max_chunk_bytes")
                chunk_size = MAX_CHUNK
                if type(advertised) is int and large_chunks is True:
                    if advertised == LARGE_CHUNK:
                        chunk_size = LARGE_CHUNK
                    elif advertised == WIDE_BINARY_CHUNK and wide_binary:
                        chunk_size = WIDE_BINARY_CHUNK
                offsets = res["offsets"]
                if reusable and (not isinstance(offsets,dict) or
                        set(offsets) != {f["name"] for f in obj["files"]} or
                        any(type(offsets[f["name"]]) is not int or
                            not 0 <= offsets[f["name"]] <= f["bytes"] for f in obj["files"])):
                    return done("invalid_offset")
                if reusable:
                    offsets = dict(offsets)
                chunks = 0
                # The legacy count is ALSO an invariant byte budget, not a
                # multiplier for the newly negotiated frame size.
                remaining = max_chunks * MAX_CHUNK
                if payload_limit is not None:
                    remaining = min(remaining,payload_limit)
                for f in obj["files"]:
                    name = f["name"]
                    off = offsets[name]
                    if type(off) is not int or not 0 <= off <= f["bytes"]:
                        return done("invalid_offset")
                    with checked_path(path,name).open("rb") as src:
                        src.seek(off)
                        while off < f["bytes"]:
                            if chunks >= max_chunks or remaining == 0:
                                result=done("partial")
                                # Only a successful bounded partial with exact
                                # durable PUT acknowledgements is reusable. Any
                                # policy/transport/offset error consumes the old
                                # checkpoint and leaves no replacement.
                                if reusable and chunks and permit() == "ready":
                                    transport.remember_status(epoch,checkpoint_key,offsets,chunk_size)
                                return result
                            size = min(chunk_size,f["bytes"]-off,remaining)
                            with phase(timing, "spool_read"):
                                data = src.read(size)
                            if not data:
                                return done("source_changed")
                            with phase(timing, "payload_encode"):
                                encoded_data=data if binary_frames else base64.b64encode(data).decode()
                            reply = call("put",name=name,offset=off,data=encoded_data)
                            if reply["state"] == "conflict":
                                return quarantine("conflict")
                            if reply["state"] != "offset":
                                return done(reply["state"])
                            if type(reply.get("offset")) is not int or reply["offset"] != off + len(data):
                                return done("offset_changed")
                            off += len(data)
                            if reusable:
                                offsets[name] = off
                            if timing is not None:
                                timing.count("put_ack_payload_bytes",len(data))
                            chunks += 1
                            remaining -= len(data)
                reply = call("commit")
                if reply["state"] == "conflict":
                    return quarantine("conflict")
                if reply["state"] == "corrupt":
                    # The NAS rejected a hash. Recheck the local immutable spool
                    # once to distinguish local damage from a bad remote part.
                    try:
                        verify(path,body)
                    except (ValueError,OSError):
                        return quarantine("invalid_spool")
                return receipt(reply) if reply["state"] == "receipt" else done(reply["state"])
            except (OSError,ValueError,KeyError,TypeError,EOFError):
                return done("transport_error")

    def has_pending(self):
        with self.locked("pending"):
            with phase(self.timing, "pending_recover"):
                self._recover()
            return self.db.execute("SELECT 1 FROM events WHERE state='pending' LIMIT 1").fetchone() is not None

    def status(self):
        with self.locked("status"):
            self._recover()
            pending,oldest = self.db.execute("SELECT COUNT(*),MIN(created) FROM events WHERE state='pending'").fetchone()
            return dict(pending=pending,oldest_pending_age_seconds=max(0,time.time()-oldest) if oldest is not None else None,
                        verified=self.db.execute("SELECT COUNT(*) FROM events WHERE state='verified'").fetchone()[0],
                        quarantined=self.db.execute("SELECT COUNT(*) FROM events WHERE state='quarantined'").fetchone()[0],
                        unarchived_space_pressure=self.db.execute("SELECT COUNT(*) FROM unarchived WHERE reason='space_pressure'").fetchone()[0],
                        possible_source_gaps=self.db.execute("SELECT COUNT(*) FROM unarchived WHERE reason='source_missing'").fetchone()[0],
                        free_bytes=shutil.disk_usage(self.spool).free,
                        status=dict(self.db.execute("SELECT key,value FROM status")),
                        usage=[dict(zip(("period","payload_attempted","framed_request_bytes","reserved_bytes"),r))
                               for r in self.db.execute("SELECT * FROM usage ORDER BY period")])

class ProcessTransport:
    """One subprocess per transfer tick. SSH is optional; no shell interpolation."""
    def __init__(self, argv, env=None, *, wide_binary=False):
        self.max_request = PREFIX.size + MAX_HEADER + WIDE_BINARY_CHUNK if wide_binary is True else LARGE_FRAME
        self.process = subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL,env=env)
    def request(self, frame):
        if len(frame) > self.max_request:
            raise ValueError("oversized request")
        p = self.process
        deadline = time.monotonic()+30
        def available(read, write):
            left = deadline-time.monotonic()
            if left <= 0:
                raise TimeoutError("receiver timeout")
            r,w,_ = select.select(read,write,[],left)
            if not (r or w):
                raise TimeoutError("receiver timeout")
        fd = p.stdin.fileno()
        os.set_blocking(fd, False)
        remaining = memoryview(frame)
        while remaining:
            available([], [fd])
            try:
                remaining = remaining[os.write(fd,remaining):]
            except BlockingIOError:
                continue
        fd = p.stdout.fileno()
        os.set_blocking(fd,False)
        data = bytearray()
        while not data.endswith(b"\n"):
            available([fd],[])
            try:
                block = os.read(fd,min(65536,MAX_FRAME+1-len(data)))
            except BlockingIOError:
                continue
            if not block:
                raise EOFError("receiver disconnected")
            data.extend(block)
            if len(data)>MAX_FRAME:
                raise ValueError("oversized response")
        return json.loads(data,object_pairs_hook=unique_object)
    def close(self):
        p = self.process
        try:
            p.stdin.close()
        finally:
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            except BaseException:
                # If termination interrupts a normal close, reap the child
                # before propagating the interruption to the daemon.
                if p.poll() is None:
                    p.kill()
                    p.wait()
                raise
            finally:
                p.stdout.close()
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.close()

def local_transport(root, *, large_chunks=False):
    args = [sys.executable,"-P","-m","xiaomiauto_usb","serve",str(root)]
    if large_chunks is True:
        args.append("--large-chunks")
    return ProcessTransport(args,
                            env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1])})

def ssh_transport(host, known_hosts, identity, user, port=22, *, wide_binary=False):
    # Host/user are configuration, never taken from a manifest.
    import re
    if not re.fullmatch(r"[A-Za-z0-9._:-]+",host) or host.startswith("-") or not re.fullmatch(r"[A-Za-z0-9_-]+",user):
        raise ValueError("invalid SSH destination")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("invalid SSH port")
    return ProcessTransport(["ssh","-F","/dev/null","-T","-p",str(port),"-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
                             "-o","UserKnownHostsFile="+str(known_hosts),"-o","GlobalKnownHostsFile=/dev/null",
                             "-o","IdentitiesOnly=yes","-o","IdentityAgent=none","-o","ClearAllForwardings=yes",
                             "-o","ControlMaster=no","-o","ControlPath=none","-o","ControlPersist=no",
                             "-o","PasswordAuthentication=no","-o","KbdInteractiveAuthentication=no",
                             "-o","ConnectTimeout=8","-o","ServerAliveInterval=5",
                             "-o","ServerAliveCountMax=2","-i",str(identity),"-l",user,host],wide_binary=wide_binary)
