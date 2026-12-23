"""Bounded cooperative prototype worker; hardware adapters remain external.

The signals provider must supply fresh independent observations. The default
is unknown (no staging or upload). Freshness and calibration are responsibilities of the hardware adapter.
"""
from .policy import decide
from .manifest import MAX_CHUNK

_CAPTURE = ("power","snapshot_safe","recording_headroom","thermal_headroom")

def capture_allowed(signals):
    return all(signals.get(name) is True for name in _CAPTURE)

def iteration(queue, signals, snapshots, connect, *, quota, reserve, max_chunks=1, profile=None):
    """Process at most one immutable view and a bounded transfer tick.

    snapshots() returns a context manager yielding (path, id). It owns the
    isolated view lifecycle. Do not obtain a view while recording is pressured.
    connect() returns a context manager; it is not called on a policy hold.
    Signals must be recomputed after staging, before opening a connection.
    """
    before=signals()
    capture=None
    if capture_allowed(before):
        with snapshots() as snapshot:
            if snapshot is not None:
                path,ident=snapshot
                capture=queue.observe(path,ident,reserve=reserve,profile=profile)
    current=signals()
    decision=decide(current,max_chunks * MAX_CHUNK)
    if not decision.bytes:
        result=queue.transfer(None,quota=quota,allow=False,reason=decision.reason)
    elif not queue.has_pending():
        result=queue.transfer(None,quota=quota,allow=False,reason="idle")
    else:
        def permit():
            return decide(signals(),max_chunks * MAX_CHUNK).reason
        # Recheck after queue recovery and before establishing a network session.
        ready=permit()
        if ready != "ready":
            result=queue.transfer(None,quota=quota,allow=False,reason=ready)
        else:
            with connect() as transport:
                result=queue.transfer(transport,quota=quota,allow=True,max_chunks=max_chunks,permit=permit)
    return {"capture":capture,"transfer":result}
