"""Fixture-only P1 experiment: one immutable-view scan alongside one upload tick.

No production daemon option, no external transport, no real mount or hardware.
The supplied queue/inbox/receiver must be disposable. The caller owns the
uploader connection in its thread; the scanner creates its own connection.
"""
import contextlib
import fcntl
import threading

from xiaomiauto_usb.daemon import Inbox
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.timing import TickTiming
from xiaomiauto_usb.worker import capture_allowed, iteration


def fixture_pair(queue, inbox_path, receiver, signals, *, profile, quota,
                 reserve=0, overlap=False):
    """Run the same one-scan/one-transfer work serially or concurrently.

    A fixture-only experiment, not a resilient daemon/scheduler. Only the
    existing pure source validation runs outside the queue lock. All recovery,
    staging, cursor updates, accounting, network requests and cleanup retain
    the original lock and transaction boundaries.
    """
    # Never share thread-bound SQLite/meter objects. A fixture supplies a
    # thread-safe, side-effect-free signal function (e.g. static test signals).
    with (queue.root/".daemon.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ready=threading.Event()
        stop=threading.Event()
        result={}
        failures=[]
        def scan():
            scanner=None
            try:
                scanner=Queue(queue.root)
                scanner.timing=TickTiming(1)
                def before_apply():
                    if stop.is_set() or not capture_allowed(signals()):
                        raise RuntimeError("fixture scan cancelled before apply")
                if capture_allowed(signals()):
                    with Inbox(scanner,inbox_path,kind="fixture").next() as item:
                        if item is not None:
                            ready.set()
                            path,ident=item
                            result["capture"]=scanner.observe(
                                path,ident,reserve=reserve,profile=profile,
                                _bench_before_apply=before_apply if overlap else None)
            except BaseException as exc:
                failures.append(exc)
                stop.set()
            finally:
                if scanner is not None:
                    result["scan_timing"]=scanner.timing.row(
                        {"capture":result.get("capture"),"transfer":"idle"})
                    scanner.db.close()
                ready.set()
        def upload():
            # If scanner fails, no new transfer requests. A request already
            # issued can finish under the existing 30 s transport timeout.
            def permitted():
                return {} if stop.is_set() else signals()
            queue.timing=TickTiming(1)
            try:
                result["upload"]=iteration(
                    queue,permitted,lambda:contextlib.nullcontext(None),
                    lambda:local_transport(receiver,large_chunks=True),
                    quota=quota,reserve=reserve,profile=profile,max_chunks=16,
                    large_chunks=True)
            finally:
                result["upload_timing"]=queue.timing.row(result.get("upload"))
                queue.timing=None
        if overlap:
            thread=threading.Thread(target=scan,name="fixture-scanner")
            thread.start()
            try:
                if not ready.wait(30):
                    raise TimeoutError("fixture scanner did not acquire a view")
                if not stop.is_set():
                    upload()
            except BaseException:
                stop.set()
                raise
            finally:
                # Do not release supervisor ownership while a worker is alive.
                thread.join()
        else:
            scan()
            if not stop.is_set():
                upload()
        if failures:
            raise failures[0]
        return result
