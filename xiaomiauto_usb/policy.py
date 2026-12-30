"""Fail-closed scheduling decisions from independently observed signals."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    reason: str
    bytes: int

def decide(signals, max_bytes):
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("invalid byte budget")
    # Unknown, stale or false data cannot enable work.
    for name in ("power","snapshot_safe","recording_headroom","thermal_headroom",
                 "hotspot","internet","nas","quota"):
        val = signals.get(name)
        if val is not True:
            return Decision(("unknown_" if val is None else "hold_")+name,0)
    if "payload_budget_bytes" in signals:
        value=signals["payload_budget_bytes"]
        if type(value) is not int or value < 0:
            return Decision("unknown_payload_budget",0)
        max_bytes=min(max_bytes,value)
    if not max_bytes:
        return Decision("budget_empty",0)
    return Decision("ready",max_bytes)
