"""Calibratable fail-closed observation filter, independent of vehicle I/O."""
from dataclasses import dataclass
import math

NAMES=("power","snapshot_safe","recording_headroom","thermal_headroom",
       "hotspot","internet","nas","quota")


def number(value):
    if type(value) not in (float,int):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True)
class Thresholds:
    # Explicitly selected by the operator from measured traces; no car defaults.
    ready_samples: int
    max_gap_s: float
    max_temperature_c: float
    max_flush_p99_ms: float
    weak_link_mbps: float
    weak_payload_bytes: int

    def __post_init__(self):
        if not (type(self.ready_samples) is int and 1 <= self.ready_samples <= 100 and
                number(self.max_gap_s) and 0 < self.max_gap_s <= 60 and
                number(self.max_temperature_c) and -40 <= self.max_temperature_c <= 100 and
                number(self.max_flush_p99_ms) and self.max_flush_p99_ms > 0 and
                number(self.weak_link_mbps) and self.weak_link_mbps > 0 and
                type(self.weak_payload_bytes) is int and self.weak_payload_bytes > 0):
            raise ValueError("invalid threshold configuration")


class SignalGate:
    """Negative/missing measurements hold immediately; recovery needs samples.

    Each update is a new complete observation, never a delta. Lock metadata
    cannot create a signal or change an existing decision. Restart loses
    readiness rather than resurrecting a prior permit.
    """
    def __init__(self, config):
        self.config=config
        self.last=None
        self.counts=dict.fromkeys(NAMES,0)

    def update(self, now, sample):
        if not number(now) or now<0 or (self.last is not None and now<=self.last):
            self.last=None
            self.counts=dict.fromkeys(NAMES,0)
            return {}
        if self.last is not None and now-self.last>self.config.max_gap_s:
            self.counts=dict.fromkeys(NAMES,0)
        self.last=now
        values={k:sample.get(k) if type(sample.get(k)) is bool else None for k in NAMES}
        for signal,metric,cap in (
                ("thermal_headroom","temperature_c",self.config.max_temperature_c),
                ("recording_headroom","flush_p99_ms",self.config.max_flush_p99_ms)):
            measured=sample.get(metric)
            if values[signal] is not False:
                if not number(measured) or (metric=="flush_p99_ms" and measured<0):
                    values[signal]=None
                elif measured>cap:
                    values[signal]=False
        result={}
        for k,v in values.items():
            if v is True:
                self.counts[k]=min(self.config.ready_samples,self.counts[k]+1)
                result[k]=self.counts[k]>=self.config.ready_samples
            else:
                self.counts[k]=0
                if v is False:
                    result[k]=False
        link=sample.get("link_mbps")
        if not number(link) or link<0:
            result["payload_budget_bytes"]=None
        elif link==0:
            result["payload_budget_bytes"]=0
        elif link<self.config.weak_link_mbps:
            result["payload_budget_bytes"]=self.config.weak_payload_bytes
        # Strong link omits the optional cap; worker still has its normal limit.
        return result
