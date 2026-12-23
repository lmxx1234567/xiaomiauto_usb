"""Conservative whole-interface counter ledger; not a carrier billing meter."""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class Counters:
    boot: str
    ifindex: int
    rx: int
    tx: int


def interface_name(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}",value) or value in (".",".."):
        raise ValueError("invalid interface name")
    return value


def read_counters(interface):
    """Read only kernel-provided counters; never change routes or interface state."""
    root=Path("/sys/class/net")/interface_name(interface)
    def index():
        return int((root/"ifindex").read_text())
    identity=index()
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    rx=int((root/"statistics/rx_bytes").read_text())
    tx=int((root/"statistics/tx_bytes").read_text())
    if identity != index() or boot!=Path("/proc/sys/kernel/random/boot_id").read_text().strip():
        raise ValueError("interface changed during sample")
    return Counters(boot,identity,rx,tx)


def check_period(period):
    if not isinstance(period,str) or len(period)!=7 or dt.date.fromisoformat(period+"-01").strftime("%Y-%m")!=period:
        raise ValueError("invalid accounting month")


def valid(c):
    return (isinstance(c,Counters) and isinstance(c.boot,str) and bool(c.boot) and
            all(type(x) is int and 0<=x<2**63 for x in (c.rx,c.tx,c.ifindex)) and c.ifindex>0)


class Ledger:
    """Persistent observer. Never silently discard a reset or month gap."""
    def __init__(self,path,interface,reader=read_counters):
        self.interface=interface_name(interface)
        self.reader=reader
        self.db=sqlite3.connect(path,timeout=30)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS meters(
            period TEXT PRIMARY KEY, interface TEXT, boot TEXT, ifindex INTEGER,
            rx INTEGER, tx INTEGER, used INTEGER, uncertain INTEGER)""")
        self.db.commit()

    def _sample(self):
        try:
            c=self.reader(self.interface)
            return c if valid(c) else None
        except (OSError,ValueError,TypeError):
            return None

    def poll(self,period,limit,*,guard=4194304,reconciled_used=None):
        check_period(period)
        if type(limit) is not int or not 0<=limit<2**63 or type(guard) is not int or guard<0:
            raise ValueError("invalid budget")
        if reconciled_used is not None and (type(reconciled_used) is not int or not 0<=reconciled_used<2**63):
            raise ValueError("invalid reconciled usage")
        # Serialize sample and durable updates, including simultaneous pollers.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            newest=self.db.execute("SELECT MAX(period) FROM meters").fetchone()[0]
            if newest and period<newest:
                raise ValueError("accounting clock rollback")
            row=self.db.execute("SELECT interface,boot,ifindex,rx,tx,used,uncertain FROM meters WHERE period=?",(period,)).fetchone()
            c=self._sample()
            if row and row[0]!=self.interface:
                raise ValueError("ledger is bound to a different interface")
            known=row[5] if row else 0
            state="ready"
            if row and c is not None and not row[6] and (
                    c.boot==row[1] and c.ifindex==row[2] and c.rx>=row[3] and c.tx>=row[4]):
                known+=c.rx-row[3]+c.tx-row[4]
                if known>=2**63:
                    raise ValueError("accounting overflow")
            elif row and c is not None:
                # Discontinuity must stay held even if later counters catch up.
                self.db.execute("UPDATE meters SET uncertain=1 WHERE period=?",(period,))
                state="counter_discontinuity"
            elif not row:
                state="unknown_baseline"
                if newest and c is not None:
                    prior=self.db.execute(
                        "SELECT interface,boot,ifindex,rx,tx,used,uncertain FROM meters WHERE period=?",
                        (newest,)).fetchone()
                    if (prior[0]==self.interface and not prior[6] and c.boot==prior[1] and
                            c.ifindex==prior[2] and c.rx>=prior[3] and c.tx>=prior[4]):
                        # The exact boundary sample may be missing. Charge ALL
                        # traffic since the last prior-period sample to the new
                        # period, rather than drop possible post-reset bytes.
                        known=c.rx-prior[3]+c.tx-prior[4]
                        if known>=2**63:
                            raise ValueError("accounting overflow")
                        state="ready"
            if c is None:
                state="unavailable"
            if reconciled_used is not None and c is not None:
                if reconciled_used<known:
                    raise ValueError("reconciled usage cannot decrease known bytes")
                known=reconciled_used
                state="ready"
            if state=="ready":
                self.db.execute("INSERT OR REPLACE INTO meters VALUES (?,?,?,?,?,?,?,0)",
                                (period,self.interface,c.boot,c.ifindex,c.rx,c.tx,known))
            self.db.commit()
            remaining=max(0,limit-known)
            return {"state":state,"observed_used_bytes":known if row or state=="ready" else None,
                    "remaining_bytes":remaining if state=="ready" else None,
                    "quota":state=="ready" and remaining>guard,
                    "scope":"whole-interface Rx+Tx; unrelated traffic included; not carrier billing"}
        except BaseException:
            self.db.rollback()
            raise


def utc_period():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")


class MeteredSignals:
    """An independent quota only restricts an already-permitted signal record."""
    def __init__(self,signals,ledger,limit,guard=4194304):
        self.signals,self.ledger,self.limit,self.guard=signals,ledger,limit,guard

    def __call__(self):
        result=dict(self.signals())
        report=self.ledger.poll(utc_period(),self.limit,guard=self.guard)
        if result.get("quota") is True:
            result["quota"]=report["quota"]
        return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger",type=Path,required=True)
    p.add_argument("--interface",required=True)
    p.add_argument("--limit",type=int,required=True)
    p.add_argument("--guard",type=int,default=4194304)
    p.add_argument("--reconciled-used",type=int,help="explicit confirmed/conservative total usage to establish a new baseline")
    args=p.parse_args()
    ledger=Ledger(args.ledger,args.interface)
    try:
        print(json.dumps(ledger.poll(utc_period(),args.limit,guard=args.guard,reconciled_used=args.reconciled_used),indent=2))
    finally:
        ledger.db.close()


if __name__=="__main__":
    main()
