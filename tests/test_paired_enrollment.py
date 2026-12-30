import dataclasses
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

from sim.paired_enrollment import Binding, EnrollmentStore, Pair
from sim.paired_transport import Mode


def opaque():
    return secrets.token_hex(16)


class TestEnrollmentStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "enrollment"
        self.binding = Binding("device", "receiver", Mode.SUBNET, "endpoint")
        self.store = self.reopen()
        self.pair_id, self.attempt = opaque(), opaque()

    def reopen(self):
        current = EnrollmentStore(self.root)
        self.addCleanup(current.close)
        return current

    def activate(self, invite, now=11, **kwargs):
        return self.store.activate_verified(invite, kwargs.get("binding", self.binding),
            kwargs.get("pair_id", self.pair_id), kwargs.get("attempt", self.attempt), now)

    def test_issue_and_atomic_activation_exact_retry(self):
        invite = self.store.issue(self.binding, 10, 20)
        self.assertIsNone(self.store.issue(self.binding, 10, 20))
        self.assertIsNone(self.store.reconcile_verified(self.pair_id, self.binding))
        pair = self.activate(invite)
        self.assertEqual(pair.generation, 1)
        self.assertEqual(self.activate(invite), pair)
        self.assertTrue(self.store.authorized(pair))
        self.assertIsNone(self.store.issue(self.binding, 11, 20))
        self.assertIsNone(self.activate(invite, attempt=opaque()))
        self.assertIsNone(self.activate(invite, pair_id=opaque()))

    def test_exact_scope_and_protocol_never_change(self):
        invite = self.store.issue(self.binding, 10, 20)
        for changes in ({"device":"other"}, {"receiver":"other"},
                        {"mode":Mode.APPROVED_LAN}, {"destination":"other"}):
            wrong = dataclasses.replace(self.binding, **changes)
            self.assertIsNone(self.activate(invite, binding=wrong))
        with self.assertRaises(ValueError):
            self.activate(invite, binding=dataclasses.replace(self.binding, version=2))
        self.assertIsNotNone(self.activate(invite))

    def test_expired_invitation_cannot_be_activated_or_reopened_by_clock_rollback(self):
        invite = self.store.issue(self.binding, 10, 2)
        self.assertIsNone(self.activate(invite, 12))
        with self.assertRaises(ValueError):
            self.activate(invite, 11)
        replacement = self.store.issue(self.binding, 12, 20)
        self.assertNotEqual(invite, replacement)
        self.assertIsNone(self.activate(invite, 13))
        self.assertIsNotNone(self.activate(replacement, 13))

    def test_cancel_pending_remains_cancelled_after_reopen(self):
        invite = self.store.issue(self.binding, 10, 20)
        self.assertTrue(self.store.cancel(invite, 11))
        self.assertFalse(self.store.cancel(invite, 11))
        self.assertIsNone(self.reopen().activate_verified(invite, self.binding, self.pair_id,
                                                         self.attempt, 11))
        self.assertIsNotNone(self.store.issue(self.binding, 11, 20))

    def test_lost_activation_ack_reconciles_after_expiry_and_reopen(self):
        invite = self.store.issue(self.binding, 10, 2)
        pair = self.activate(invite)
        current = self.reopen()
        self.assertIsNone(current.activate_verified(invite, self.binding, self.pair_id,
                                                    self.attempt, 12))
        self.assertEqual(current.reconcile_verified(self.pair_id, self.binding), pair)
        self.assertIsNone(current.reconcile_verified(self.pair_id,
                          dataclasses.replace(self.binding, destination="other")))

    def test_revoked_generation_and_retired_invitation_never_reactivate(self):
        invite = self.store.issue(self.binding, 10, 20)
        first = self.activate(invite)
        current = self.reopen()
        self.assertTrue(current.revoke(first))
        self.assertFalse(self.store.authorized(first))
        self.assertIsNone(self.activate(invite))
        self.assertIsNone(current.reconcile_verified(first.identifier, self.binding))
        second_invite = current.issue(self.binding, 12, 20)
        self.assertIsNone(current.activate_verified(second_invite,self.binding,first.identifier,opaque(),13))
        second = current.activate_verified(second_invite,self.binding,opaque(),opaque(),13)
        self.assertEqual(second.generation, 2)
        self.assertFalse(current.revoke(first))
        self.assertFalse(current.authorized(first))
        self.assertTrue(current.authorized(second))
        self.assertFalse(current.authorized(dataclasses.replace(second,generation=1)))
        self.assertFalse(current.authorized(dataclasses.replace(second,binding=dataclasses.replace(
            self.binding,destination="other"))))

    def test_two_devices_same_path_do_not_share_pair_generation(self):
        other = dataclasses.replace(self.binding, device="other")
        first = self.activate(self.store.issue(self.binding,10,20))
        second_invite = self.store.issue(other,11,20)
        self.assertIsNone(self.activate(second_invite, pair_id=opaque()))
        self.assertIsNone(self.activate(second_invite, binding=other))
        second = self.activate(second_invite,binding=other,pair_id=opaque())
        self.assertEqual(second.generation,1)
        self.assertTrue(self.store.authorized(first))
        self.assertTrue(self.store.authorized(second))
        self.assertIsNone(self.store.reconcile_verified(first.identifier,other))
        self.assertTrue(self.store.revoke(first))
        self.assertTrue(self.store.authorized(second))

    def test_competing_activations_one_wins(self):
        invite = self.store.issue(self.binding,10,20)
        barrier = threading.Barrier(2)
        results, errors = [], []
        def worker():
            try:
                store = EnrollmentStore(self.root)
                try:
                    barrier.wait(timeout=5)
                    results.append(store.activate_verified(invite,self.binding,opaque(),opaque(),11))
                finally:
                    store.close()
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
            self.assertFalse(t.is_alive())
        self.assertFalse(errors)
        winners = [p for p in results if p is not None]
        self.assertEqual(len(winners), 1)
        self.assertTrue(self.store.authorized(winners[0]))

    def test_atomic_activation_survives_process_exit_without_ack(self):
        invite = self.store.issue(self.binding,10,20)
        code = ("import os,sys; from sim.paired_enrollment import Binding,EnrollmentStore; "
                "from sim.paired_transport import Mode; e=EnrollmentStore(sys.argv[1]); "
                "b=Binding('device','receiver',Mode.SUBNET,'endpoint'); "
                "assert e.activate_verified(sys.argv[2],b,sys.argv[3],sys.argv[4],11); os._exit(0)")
        subprocess.run([sys.executable,"-c",code,str(self.root),invite,self.pair_id,self.attempt],check=True)
        self.assertEqual(self.activate(invite),Pair(self.pair_id,1,self.binding))
        self.assertTrue(self.reopen().authorized(Pair(self.pair_id,1,self.binding)))

    def test_failure_between_pair_insert_and_invite_retire_rolls_back(self):
        invite = self.store.issue(self.binding,10,20)
        self.store.db.execute("""CREATE TRIGGER simulated_failure BEFORE UPDATE ON invitations
                              WHEN NEW.state='retired' BEGIN SELECT RAISE(ABORT,'fixture'); END""")
        self.store.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.activate(invite)
        self.assertIsNone(self.reopen().reconcile_verified(self.pair_id,self.binding))
        self.store.db.execute("DROP TRIGGER simulated_failure")
        self.store.db.commit()
        self.assertEqual(self.activate(invite).generation,1)

    def test_stale_and_noninteger_generation_cannot_authorize_or_revoke(self):
        pair = self.activate(self.store.issue(self.binding,10,20))
        for generation in (True, 0, 2, 1.0):
            wrong = dataclasses.replace(pair,generation=generation)
            self.assertFalse(self.store.authorized(wrong))
            if generation == 2:
                self.assertFalse(self.store.revoke(wrong))
            else:
                with self.assertRaises(ValueError):
                    self.store.revoke(wrong)
        self.assertTrue(self.store.authorized(pair))


if __name__ == "__main__":
    unittest.main()
