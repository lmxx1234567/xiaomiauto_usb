"""Bounded cooperative prototype worker; hardware adapters remain external.

The signals provider must supply fresh independent observations. The default
is unknown (no staging or upload). Freshness and calibration are responsibilities of the hardware adapter.
"""
from .policy import decide
from .manifest import MAX_CHUNK
from .timing import phase

_CAPTURE = ("power","snapshot_safe","recording_headroom","thermal_headroom")

def capture_allowed(signals):
    return all(signals.get(name) is True for name in _CAPTURE)

def iteration(queue, signals, snapshots, connect, *, quota, reserve, max_chunks=1, profile=None, large_chunks=False, binary_frames=False, wide_binary=False):
    """Process at most one immutable view and a bounded transfer tick.

    snapshots() returns a context manager yielding (path, id). It owns the
    isolated view lifecycle. Do not obtain a view while recording is pressured.
    connect() returns a context manager; it is not called on a policy hold.
    Signals must be recomputed after staging, before opening a connection.
    """
    before=signals()
    capture=None
    if capture_allowed(before):
        with phase(queue.timing, "capture_window"), snapshots() as snapshot:
            if snapshot is not None:
                path,ident=snapshot
                with phase(queue.timing, "observe"):
                    capture=queue.observe(path,ident,reserve=reserve,profile=profile)
    current=signals()
    maximum=max_chunks * MAX_CHUNK
    decision=decide(current,maximum)
    policy={"mode":"defer" if not decision.bytes else ("throttle" if decision.bytes<maximum else "allow"),
            "reason":decision.reason if not decision.bytes or decision.bytes==maximum else "payload_budget",
            "payload_bytes":decision.bytes}
    if not decision.bytes:
        result=queue.transfer(None,quota=quota,allow=False,reason=decision.reason)
    elif not queue.has_pending():
        result=queue.transfer(None,quota=quota,allow=False,reason="idle")
    else:
        # Recheck before network session and every frame. If the allowed
        # payload shrinks during a tick, defer immediately; next tick uses it.
        ready=decide(signals(),maximum)
        if not ready.bytes:
            result=queue.transfer(None,quota=quota,allow=False,reason=ready.reason)
            policy={"mode":"defer","reason":ready.reason,"payload_bytes":0}
        else:
            budget=min(decision.bytes,ready.bytes)
            policy={"mode":"throttle" if budget<maximum else "allow",
                    "reason":"payload_budget" if budget<maximum else "ready","payload_bytes":budget}
            def permit():
                current=decide(signals(),maximum)
                if not current.bytes:
                    return current.reason
                if current.bytes < budget:
                    return "hold_budget_changed"
                return "ready"
            with phase(queue.timing, "upload_window"), connect() as transport:
                result=queue.transfer(transport,quota=quota,allow=True,max_chunks=max_chunks,
                                      permit=permit,payload_limit=budget,large_chunks=large_chunks,
                                      binary_frames=binary_frames,wide_binary=wide_binary)
    if result.startswith(("hold_","unknown_")) or result in ("budget_empty","capture_deferred"):
        policy={"mode":"defer","reason":result,"payload_bytes":0}
    return {"capture":capture,"transfer":result,"policy":policy}
