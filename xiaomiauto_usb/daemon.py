"""Unattended software-only service consuming externally produced safe snapshots.

A trusted provider publishes strictly increasing snapshot directories and an
atomic fresh signal record. It must never point view at a live exported volume.
The service does not touch ConfigFS, Wi-Fi configuration, mounts or car power.
"""
import argparse
import contextlib
import fcntl
import json
import re
import signal
import time
import threading
from pathlib import Path

from .manifest import MAX_CHUNK
from .micam import Profile
from .policy import decide
from .session import ReusableSession
from .queue import Queue, local_transport, ssh_transport
from .worker import capture_allowed, iteration
from .snapshot_mount import SnapshotMountUnavailable, verified_view
from .timing import TimingLog, phase

SIGNALS=("power","snapshot_safe","recording_headroom","thermal_headroom",
         "hotspot","internet","nas","quota")


class SignalFile:
    def __init__(self,path,max_age):
        self.path=Path(path)
        if not 0 < max_age <= 60:
            raise ValueError("signal freshness must be 0–60 seconds")
        self.max_age=max_age

    def __call__(self):
        try:
            if not self.path.is_file() or self.path.is_symlink() or self.path.stat().st_size > 8192:
                return {}
            doc=json.loads(self.path.read_text())
            now=time.time()
            stamp=doc["observed_at_unix"]
            if type(stamp) not in (int,float) or not 0 <= now-stamp <= self.max_age:
                return {}
            result={k:v for k in SIGNALS if type(v:=doc.get(k)) is bool}
            if "payload_budget_bytes" in doc:
                budget=doc["payload_budget_bytes"]
                result["payload_budget_bytes"]=budget if type(budget) is int and budget>=0 else None
            return result
        except (OSError,ValueError,TypeError,KeyError):
            return {}


class Inbox:
    def __init__(self,queue,root,*,kind="loop",verify=verified_view):
        if kind not in ("loop","fixture"):
            raise ValueError("explicit snapshot kind required")
        self.kind=kind
        self.verify=verify
        self.queue=queue
        self.root=Path(root)
        if (self.root.is_symlink() or not self.root.is_dir() or
            self.root.resolve().is_relative_to(queue.root.resolve()) or
            queue.root.resolve().is_relative_to(self.root.resolve())):
            raise ValueError("snapshot inbox and queue must be separate directories")

    @contextlib.contextmanager
    def next(self):
        q=self.queue
        timing=q.timing
        acquire_start=time.monotonic_ns() if timing is not None else None
        def acquired(sequence=None):
            if timing is not None:
                timing.elapsed("view_acquire",acquire_start)
                if sequence is not None:
                    timing.fields["snapshot_sequence"]=sequence
        row=q.db.execute("SELECT value FROM status WHERE key='last_snapshot_sequence'").fetchone()
        last=row[0] if row else ""
        entries=sorted(self.root.iterdir())
        unfinished=[p.name.removeprefix(".publishing-") for p in entries
                    if re.fullmatch(r"\.publishing-[0-9]{20}",p.name)
                    and p.name.removeprefix(".publishing-")>last]
        for item in entries:
            if not re.fullmatch(r"[0-9]{20}",item.name) or item.name <= last:
                continue
            if any(seq<=item.name for seq in unfinished):
                raise SnapshotMountUnavailable("snapshot_publish_incomplete")
            releasing=item/"RELEASING"
            if releasing.exists() or releasing.is_symlink():
                raise SnapshotMountUnavailable("snapshot_release_incomplete")
            view=item/"view"
            ready=item/"READY"
            if item.is_symlink() or view.is_symlink() or ready.is_symlink():
                raise ValueError("unsafe snapshot entry")
            if not item.is_dir() or not view.is_dir() or not ready.is_file():
                # Producer must publish monotonically; do not skip an unfinished
                # lower sequence and accidentally break consecutive validation.
                break
            if self.kind=="loop":
                with self.verify(item) as pinned:
                    acquired(item.name)
                    yield pinned,item.name
            else:
                marker=item/"FIXTURE"
                if (marker.is_symlink() or not marker.is_file() or
                    (item/"snapshot").exists() or (item/"snapshot").is_symlink()):
                    raise SnapshotMountUnavailable("snapshot_mount_unavailable")
                acquired(item.name)
                yield view,item.name
            # Commit only after a successful observe return. A crash before this
            # point replays the same snapshot ID; staging remains idempotent.
            with q.locked("cursor"):
                q._set("last_snapshot_sequence",item.name)
                q._set("snapshot_provider","ready")
                with phase(timing, "cursor_commit"):
                    q.db.commit()
                if timing is not None:
                    timing.stamp("cursor_commit")
            return
        if unfinished:
            raise SnapshotMountUnavailable("snapshot_publish_incomplete")
        acquired()
        yield None


def run(queue,inbox,signals,connect,*,profile,quota,reserve,poll=5,iterations=0,reuse_ssh=False,large_chunks=False,timing_log=None,parallel=False,capture_signals=None,priority_stage=False,binary_frames=False,wide_binary=False,reuse_status=False):
    if type(wide_binary) is not bool or (wide_binary and not (binary_frames is True and large_chunks is True)):
        raise ValueError("wide binary requires binary frames and large chunks")
    if type(binary_frames) is not bool or poll <= 0 or iterations < 0 or quota < 0 or reserve < 0:
        raise ValueError("invalid service limits")
    if priority_stage and (not parallel or profile is None):
        raise ValueError("priority stage requires parallel candidate scans")
    if reuse_status and not reuse_ssh:
        raise ValueError("status reuse requires the bounded persistent session")
    if parallel:
        if capture_signals is None:
            raise ValueError("parallel capture requires an independent signals provider")
        return run_parallel(queue,inbox,signals,capture_signals,connect,profile=profile,
                            quota=quota,reserve=reserve,poll=poll,iterations=iterations,
                            reuse_ssh=reuse_ssh,large_chunks=large_chunks,timing_log=timing_log,
                            priority_stage=priority_stage,binary_frames=binary_frames,wide_binary=wide_binary,
                            reuse_status=reuse_status)
    session = ReusableSession(connect,reuse_status=reuse_status) if reuse_ssh else None
    if session is not None:
        connect = session

    @contextlib.contextmanager
    def next_view():
        with inbox.next() as snapshot:
            if session is not None and snapshot is not None:
                # Never keep a transport idle while doing a potentially slow
                # scan/stage. The timer also covers delayed provider acquisition.
                with phase(queue.timing, "transport_close"):
                    session.close()
            yield snapshot

    with (queue.root/".daemon.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            i=0
            while iterations==0 or i<iterations:
                queue.timing=timing_log.begin(i+1) if timing_log is not None else None
                result=None
                try:
                    try:
                        result=iteration(queue,signals,next_view,connect,
                                         quota=quota,reserve=reserve,max_chunks=16,profile=profile,
                                         large_chunks=large_chunks,binary_frames=binary_frames,wide_binary=wide_binary)
                    except SnapshotMountUnavailable as exc:
                        reason=str(exc)
                        if reason not in ("snapshot_publish_incomplete","snapshot_release_incomplete"):
                            reason="snapshot_mount_unavailable"
                        with queue.locked("error"):
                            queue._set("warning",reason)
                            queue._set("snapshot_provider",reason)
                            queue.db.commit()
                        result={"capture":None,"transfer":reason}
                    except (OSError,ValueError):
                        # Do not log paths, credentials or source metadata.
                        with queue.locked("error"):
                            queue._set("warning","adapter_error")
                            queue.db.commit()
                        result={"capture":None,"transfer":"adapter_error"}
                    # Only a healthy partial tick can keep the authenticated process.
                    # A receipt ends the session; idle/holds/errors close it before sleep.
                    if session is not None:
                        keep = False
                        if result["transfer"] == "partial":
                            try:
                                keep = bool(decide(signals(),16*MAX_CHUNK).bytes)
                            except (OSError,ValueError):
                                pass  # unknown policy: close; next tick rechecks
                        if not keep:
                            with phase(queue.timing, "transport_close"):
                                session.close()
                finally:
                    timing,queue.timing=queue.timing,None
                    if timing_log is not None:
                        timing_log.finish(timing,result)
                # Aggregate states only, no event names or locations.
                print(json.dumps(result,separators=(",",":")),flush=True)
                i+=1
                if (iterations==0 or i<iterations) and result["transfer"] not in ("partial","verified"):
                    time.sleep(poll)

        finally:
            if session is not None:
                session.close()


class CaptureDeferred(Exception):
    """The capture gate closed; leave the current snapshot unacknowledged."""


def run_parallel(queue,inbox,signals,capture_signals,connect,*,profile,quota,reserve,
                 poll,iterations,reuse_ssh,large_chunks,timing_log,priority_stage=False,binary_frames=False,wide_binary=False,reuse_status=False):
    """Opt-in P1: one scanner, one uploader, same existing durability locks.

    Scanner owns its SQLite connection, pinned view and cursor. Uploader owns
    transport and metering. No shared transaction or mutable scan result.
    Stage priority prevents further network frames while a validated view
    awaits the metadata lock. An in-flight bounded request may finish.
    """
    stop=threading.Event()
    stage=threading.Event()
    provider_ready=threading.Event()
    wake=threading.Event()
    failures=[]
    output_lock=threading.Lock()
    session=ReusableSession(connect,reuse_status=reuse_status) if reuse_ssh else None
    if session is not None:
        connect=session

    def report(role,worker,result):
        timing,worker.timing=worker.timing,None
        if timing_log is not None:
            timing_log.finish(timing,result)
        with output_lock:
            print(json.dumps(dict(result,role=role),separators=(",",":")),flush=True)

    def begin(role,worker,i):
        worker.timing=timing_log.begin(i+1) if timing_log is not None else None
        if worker.timing is not None:
            worker.timing.fields["role"]=role

    def scan():
        scanner=None
        try:
            scanner=Queue(queue.root)
            source=Inbox(scanner,inbox.root,kind=inbox.kind,verify=inbox.verify)
            i=0

            def check():
                if stop.is_set() or not capture_allowed(capture_signals()):
                    raise CaptureDeferred()

            def prioritize():
                check()
                stage.set()
                if reuse_status and session is not None:
                    session.invalidate_status()

            def applied():
                stage.clear()
                wake.set()

            while not stop.is_set() and (iterations==0 or i<iterations):
                result={"capture":None,"transfer":"idle"}
                consumed=False
                begin("scanner",scanner,i)
                try:
                    check()
                    provider_ready.clear()
                    if reuse_status and session is not None:
                        session.invalidate_status()
                    with phase(scanner.timing,"capture_window"), source.next() as snapshot:
                        provider_ready.set()
                        wake.set()
                        if snapshot is not None:
                            path,ident=snapshot
                            with phase(scanner.timing,"observe"):
                                result["capture"]=scanner.observe(
                                    path,ident,reserve=reserve,profile=profile,
                                    _bench_before_apply=check,_scan_ready=prioritize,
                                    _scan_check=check,_priority_stage=priority_stage,
                                    _scan_done=applied)
                            consumed=True
                except CaptureDeferred:
                    provider_ready.clear()
                    if reuse_status and session is not None:
                        session.invalidate_status()
                    result["transfer"]="capture_deferred"
                except SnapshotMountUnavailable as exc:
                    provider_ready.clear()
                    if reuse_status and session is not None:
                        session.invalidate_status()
                    reason=str(exc)
                    if reason not in ("snapshot_publish_incomplete","snapshot_release_incomplete"):
                        reason="snapshot_mount_unavailable"
                    with scanner.locked("error"):
                        scanner._set("warning",reason)
                        scanner._set("snapshot_provider",reason)
                        scanner.db.commit()
                    result["transfer"]=reason
                except BaseException:
                    stop.set()
                    result["transfer"]="adapter_error"
                    raise
                finally:
                    stage.clear()
                    wake.set()
                    report("scanner",scanner,result)
                i+=1
                if not consumed:
                    stop.wait(poll)
        except BaseException as exc:
            failures.append(exc)
            stop.set()
            wake.set()
        finally:
            stage.clear()
            if scanner is not None:
                scanner.db.close()

    def permitted():
        if stop.is_set() or stage.is_set() or not provider_ready.is_set():
            return {}
        return signals()

    with (queue.root/".daemon.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        thread=threading.Thread(target=scan,name="snapshot-scanner")
        thread.start()
        try:
            i=0
            while not stop.is_set() and (iterations==0 or i<iterations):
                if stage.is_set():
                    wake.wait(min(poll,0.1))
                    wake.clear()
                    continue
                begin("uploader",queue,i)
                result=None
                try:
                    try:
                        result=iteration(queue,permitted,lambda:contextlib.nullcontext(None),connect,
                                         quota=quota,reserve=reserve,max_chunks=16,profile=profile,
                                         large_chunks=large_chunks,binary_frames=binary_frames,wide_binary=wide_binary)
                    except (OSError,ValueError):
                        with queue.locked("error"):
                            queue._set("warning","adapter_error")
                            queue.db.commit()
                        result={"capture":None,"transfer":"adapter_error"}
                    if session is not None:
                        keep=False
                        if result["transfer"]=="partial":
                            try:
                                keep=bool(decide(permitted(),16*MAX_CHUNK).bytes)
                            except (OSError,ValueError):
                                pass
                        if not keep:
                            with phase(queue.timing,"transport_close"):
                                session.close()
                finally:
                    if result is None:
                        result={"capture":None,"transfer":"adapter_error"}
                    report("uploader",queue,result)
                i+=1
                if result["transfer"] not in ("partial","verified"):
                    wake.wait(poll)
                    wake.clear()
            # Finite diagnostic runs give both roles their bounded ticks.
            if iterations and not stop.is_set():
                thread.join()
        finally:
            stop.set()
            wake.set()
            try:
                if session is not None:
                    session.close()
            finally:
                # Never release ownership while a pinned view or worker is live.
                thread.join()
        if failures:
            raise RuntimeError("parallel scanner failed") from None


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--queue",required=True)
    p.add_argument("--inbox",required=True)
    p.add_argument("--snapshot-kind",choices=("loop","fixture"),default="loop")
    p.add_argument("--signals",required=True)
    p.add_argument("--candidate-profile",required=True)
    p.add_argument("--quota",type=int,required=True)
    p.add_argument("--reserve",type=int,required=True)
    p.add_argument("--max-age",type=float,default=15)
    p.add_argument("--poll",type=float,default=5)
    p.add_argument("--iterations",type=int,default=0)
    p.add_argument("--large-chunks",action="store_true",
                   help="bench opt-in: negotiate 1 MiB chunks, same 4 MiB tick")
    p.add_argument("--parallel",action="store_true",
                   help="bench opt-in: overlap immutable scan and bounded upload ticks")
    p.add_argument("--priority-stage",action="store_true",
                   help="bench opt-in: stage new candidates before archived scans; requires --parallel")
    p.add_argument("--binary-frames",action="store_true",
                   help="bench opt-in: binary requests to an explicitly configured restricted SSH receiver")
    p.add_argument("--wide-binary",action="store_true",
                   help="bench-only: opt in to 4 MiB binary PUT, same tick budget; requires binary and large chunks")
    p.add_argument("--reuse-status",action="store_true",
                   help="bench-only: reuse exact acknowledged offsets on adjacent wide binary SSH ticks")
    p.add_argument("--timing-log",type=Path,
                   help="bench opt-in: new private bounded aggregate JSONL timing log")
    p.add_argument("--proof-key-file",type=Path,
                   help="bench opt-in: private per-run 32-byte key for event timing pseudonyms")
    p.add_argument("--meter-ledger",type=Path)
    p.add_argument("--meter-interface")
    p.add_argument("--meter-limit",type=int,help="independent interface Rx+Tx monthly limit in bytes")
    p.add_argument("--meter-guard",type=int,default=4194304)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--local")
    g.add_argument("--ssh")
    p.add_argument("--ssh-port",type=int,default=22)
    p.add_argument("--known-hosts")
    p.add_argument("--identity")
    p.add_argument("--user",default="backup")
    a=p.parse_args()
    if a.binary_frames and not a.ssh:
        p.error("--binary-frames requires an explicitly configured SSH receiver")
    if a.wide_binary and not (a.binary_frames and a.large_chunks and a.ssh):
        p.error("--wide-binary requires --binary-frames, --large-chunks and SSH")
    if a.reuse_status and not (a.wide_binary and a.binary_frames and a.large_chunks and a.ssh):
        p.error("--reuse-status requires explicit wide binary SSH mode")
    if a.priority_stage and not a.parallel:
        p.error("--priority-stage requires --parallel")
    if a.proof_key_file is not None and a.timing_log is None:
        p.error("--proof-key-file requires --timing-log")
    if a.ssh and not (a.known_hosts and a.identity):
        p.error("--ssh requires --known-hosts and --identity")
    meters=(a.meter_ledger,a.meter_interface,a.meter_limit)
    if any(v is not None for v in meters) and not all(v is not None for v in meters):
        p.error("meter-ledger, meter-interface and meter-limit must be supplied together")
    timing_log=None
    if a.timing_log is not None:
        try:
            excluded=tuple(path for path in (a.queue,a.inbox,a.local,a.signals,
                                               a.candidate_profile,a.known_hosts,
                                               a.identity,a.meter_ledger) if path is not None)
            timing_log=TimingLog(a.timing_log,excluded=excluded,proof_key_file=a.proof_key_file)
        except (OSError,ValueError):
            p.error("timing log requires a new writable file and any proof key must be a private 32-byte file outside bench paths")
    queue=Queue(a.queue)
    inbox=Inbox(queue,a.inbox,kind=a.snapshot_kind)
    signals=SignalFile(a.signals,a.max_age)
    capture_signals=signals
    ledger=None
    if a.meter_ledger is not None:
        from .interface_meter import Ledger,MeteredSignals
        ledger=Ledger(a.meter_ledger,a.meter_interface)
        signals=MeteredSignals(signals,ledger,a.meter_limit,a.meter_guard)
    def connect():
        return local_transport(a.local,large_chunks=a.large_chunks) if a.local else ssh_transport(a.ssh,a.known_hosts,a.identity,a.user,a.ssh_port,wide_binary=a.wide_binary)
    try:
        run(queue,inbox,signals,connect,profile=Profile.load(a.candidate_profile),
            quota=a.quota,reserve=a.reserve,poll=a.poll,iterations=a.iterations,reuse_ssh=bool(a.ssh),
            large_chunks=a.large_chunks,timing_log=timing_log,parallel=a.parallel,
            capture_signals=capture_signals,priority_stage=a.priority_stage,binary_frames=a.binary_frames,wide_binary=a.wide_binary,
            reuse_status=a.reuse_status)
    finally:
        if timing_log is not None:
            timing_log.close()
        if ledger is not None:
            ledger.db.close()
        queue.db.close()

def _terminate(signum, frame):
    raise SystemExit(0)


if __name__=="__main__":
    # SIGINT already raises KeyboardInterrupt. SIGTERM must also unwind the
    # daemon and close an idle or borrowed child rather than orphaning SSH.
    signal.signal(signal.SIGTERM, _terminate)
    main()
