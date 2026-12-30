"""Opt-in, bounded, best-effort daemon timing. Never a durability record."""
import contextlib
import json
import os
from pathlib import Path
import sys
import threading
import time

MAX_LOG_BYTES = 32 * 1024 * 1024

# Results from the protocol and policy are not trusted diagnostic strings.
_RESULTS = frozenset((
    "partial", "verified", "idle", "quota", "conflict", "corrupt",
    "full", "error", "transport_error", "adapter_error", "invalid_spool",
    "invalid_receipt", "invalid_offset", "offset_changed", "source_changed",
    "snapshot_mount_unavailable", "snapshot_publish_incomplete",
    "snapshot_release_incomplete", "budget_empty", "policy_unknown",
    "hold_budget_changed", "unknown_payload_budget", "capture_deferred",
)) | frozenset(prefix + name for prefix in ("hold_", "unknown_") for name in (
    "power", "snapshot_safe", "recording_headroom", "thermal_headroom",
    "hotspot", "internet", "nas", "quota",
))


class TickTiming:
    def __init__(self, tick):
        self.tick = tick
        self.start_mono_ns = time.monotonic_ns()
        self.start_unix_ns = time.time_ns()
        self.phases = {}
        self.counters = {}
        self.fields = {}

    def count(self, key, amount):
        self.counters[key] = self.counters.get(key, 0) + amount

    def elapsed(self, name, start):
        entry = self.phases.setdefault(name, {"ns": 0, "count": 0})
        entry["ns"] += time.monotonic_ns() - start
        entry["count"] += 1

    def stamp(self, name):
        self.fields[name + "_mono_ns"] = time.monotonic_ns()
        self.fields[name + "_unix_ns"] = time.time_ns()

    def row(self, result):
        # Only known fixed states; never copy arbitrary remote reply text.
        state = result.get("transfer") if result is not None else "interrupted"
        if state != "interrupted" and (not isinstance(state, str) or state not in _RESULTS):
            state = "other"
        capture = result.get("capture") if result is not None else None
        counts = ({k: capture[k] for k in ("staged", "held", "conflict")
                   if type(capture.get(k)) is int} if isinstance(capture, dict) else None)
        return {"version": 1, "tick": self.tick,
                "start_mono_ns": self.start_mono_ns, "end_mono_ns": time.monotonic_ns(),
                "start_unix_ns": self.start_unix_ns, "end_unix_ns": time.time_ns(),
                "transfer": state, "capture": counts,
                "phases": self.phases, "counters": self.counters, **self.fields}


@contextlib.contextmanager
def phase(timing, name):
    if timing is None:
        yield
        return
    start = time.monotonic_ns()
    try:
        yield
    finally:
        timing.elapsed(name, start)


class TimingLog:
    """One private JSON line per tick, no fsync/rotation or live-path writes.

    Open failure is a configuration error; later failures disable diagnostics
    rather than affecting capture/transfer. Only a new file is accepted.
    """
    def __init__(self, path, *, excluded=(), max_bytes=MAX_LOG_BYTES):
        path = Path(path)
        parent = path.parent.resolve(strict=True)
        destination = parent / path.name
        if any(destination.is_relative_to(Path(root).resolve()) for root in excluded):
            raise ValueError("timing log must be outside queue/inbox/receiver")
        self.fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        self._lock = threading.RLock()
        self.max_bytes = max_bytes
        self.written = 0

    def begin(self, tick):
        return TickTiming(tick) if self.fd is not None else None

    def finish(self, timing, result):
        with self._lock:
            self._finish(timing, result)

    def _finish(self, timing, result):
        if self.fd is None or timing is None:
            return
        try:
            row = json.dumps(timing.row(result), separators=(",", ":")).encode() + b"\n"
            if self.written + len(row) > self.max_bytes:
                self._disable()
                return
            remaining = memoryview(row)
            while remaining:
                n = os.write(self.fd, remaining)
                if n <= 0:
                    raise OSError("short timing log write")
                remaining = remaining[n:]
                self.written += n
        except (OSError, ValueError, TypeError):
            self._disable()

    def _disable(self):
        self.close()
        # Fixed diagnostic, no path or private error detail.
        try:
            print("timing log disabled (limit or write error)", file=sys.stderr)
        except OSError:
            pass

    def close(self):
        with self._lock:
            fd, self.fd = self.fd, None
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
