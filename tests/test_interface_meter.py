import os
import socket
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from xiaomiauto_usb.interface_meter import Counters, Ledger, MeteredSignals, read_counters, utc_period


class TestInterfaceMeter(unittest.TestCase):
    def test_restarts_reset_and_month_boundary(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"ledger"
            x=[Counters("boot",2,100,200)]
            reader=lambda _:x[0]
            period="2026-01"
            limit=1000
            ledger=Ledger(path,"test",reader)
            self.assertFalse(ledger.poll(period,limit,guard=0)["quota"])
            self.assertTrue(ledger.poll(period,limit,guard=0,reconciled_used=500)["quota"])
            ledger.db.close()
            x[0]=Counters("boot",2,120,230)
            ledger=Ledger(path,"test",reader)
            self.assertEqual(ledger.poll(period,limit,guard=0)["observed_used_bytes"],550)
            x[0]=Counters("boot",2,140,700)
            self.assertFalse(ledger.poll(period,limit,guard=0)["quota"])
            x[0]=Counters("other",2,1,1)
            self.assertEqual(ledger.poll(period,limit,guard=0)["state"],"counter_discontinuity")
            x[0]=Counters("boot",2,1000,1000)
            self.assertFalse(ledger.poll(period,limit,guard=0)["quota"])
            with self.assertRaises(ValueError):
                ledger.poll(period,limit,guard=0,reconciled_used=0)
            self.assertFalse(ledger.poll("2026-02",limit,guard=0)["quota"])
            self.assertTrue(ledger.poll("2026-02",limit,guard=0,reconciled_used=0)["quota"])
            with self.assertRaises(ValueError):
                ledger.poll(period,limit,guard=0)
            ledger.db.close()

    def test_rollover_counts_entire_gap_and_resumes(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"db"
            c=[Counters("boot",2,100,100)]
            ledger=Ledger(path,"test",lambda _:c[0])
            ledger.poll("2026-01",1000,guard=0,reconciled_used=950)
            c[0]=Counters("boot",2,120,140)
            self.assertFalse(ledger.poll("2026-01",1000,guard=0)["quota"])
            c[0]=Counters("boot",2,130,150)
            new=ledger.poll("2026-02",1000,guard=0)
            self.assertEqual(new["observed_used_bytes"],20)
            self.assertTrue(new["quota"])
            ledger.db.close()

    def test_meter_only_restricts_other_quota(self):
        with TemporaryDirectory() as d:
            c=[Counters("boot",1,10,10)]
            ledger=Ledger(Path(d)/"db","test",lambda _:c[0])
            p=utc_period()
            ledger.poll(p,1000,guard=0,reconciled_used=0)
            known=MeteredSignals(lambda:{"quota":False},ledger,1000,0)
            self.assertFalse(known()["quota"])
            permit=MeteredSignals(lambda:{"quota":True},ledger,1000,0)
            self.assertTrue(permit()["quota"])
            c[0]=Counters("boot",1,1010,10)
            self.assertFalse(permit()["quota"])
            ledger.db.close()

    def test_actual_loopback_kernel_bytes(self):
        if not (Path("/sys/class/net/lo/statistics/rx_bytes").is_file()):
            if os.environ.get("GITHUB_ACTIONS")=="true":
                self.fail("hosted Linux CI must expose loopback counters")
            self.skipTest("kernel interface counters unavailable on this development host")
        with TemporaryDirectory() as d:
            ledger=Ledger(Path(d)/"db","lo")
            period=utc_period()
            ledger.poll(period,2**40,guard=0,reconciled_used=0)
            # Isolated UDP loopback, no networking changes or outside traffic.
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as receiver,socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sender:
                receiver.bind(("127.0.0.1",0))
                receiver.settimeout(2)
                data=b"x"*4096
                sender.sendto(data,receiver.getsockname())
                self.assertEqual(receiver.recv(8192),data)
            r=ledger.poll(period,2**40,guard=0)
            self.assertGreaterEqual(r["observed_used_bytes"],8192)
            self.assertTrue(r["quota"])
            ledger.db.close()
