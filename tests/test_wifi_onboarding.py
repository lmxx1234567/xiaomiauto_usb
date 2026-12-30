import unittest

from sim.wifi_onboarding import MAX_ATTEMPTS, WINDOW, Onboarding, Restored, State


class TestOnboarding(unittest.TestCase):
    def setUp(self):
        self.model = Onboarding()
        self.now = 0

    def finish(self, success=True, restored=None):
        self.now += 1
        if restored is None and self.model.state is State.RESTORE and success:
            restored = Restored(self.model.verified, self.model.verified)
        return self.model.complete(self.model.operation.token, success, self.now, restored=restored)

    def open_portal(self):
        self.model.begin(self.now)
        self.assertEqual(self.model.state, State.PREPARE_AP)
        self.assertFalse(self.model.portal_open)
        self.finish()
        self.assertTrue(self.model.portal_open)

    def attempt(self):
        self.model.submit(self.now)
        for step in (State.CLOSE_AP, State.ASSOCIATE, State.DHCP, State.VALIDATE, State.COMMIT):
            self.assertEqual(self.model.state, step)
            self.assertFalse(self.model.portal_open)
            self.assertFalse(self.model.network_validated)
            self.finish()

    def test_success_requires_explicit_selected_path_and_commit(self):
        self.open_portal()
        self.attempt()
        self.assertTrue(self.model.verified)
        self.assertTrue(self.model.network_validated)
        self.assertFalse(self.model.portal_open)
        self.assertIsNone(self.model.submit(self.now))

    def test_each_failure_preserves_previous_and_reopens_bounded_portal(self):
        for fail_at in (State.CLOSE_AP, State.ASSOCIATE, State.DHCP, State.VALIDATE, State.COMMIT):
            with self.subTest(fail_at=fail_at):
                self.model = Onboarding()
                self.model.reboot(self.now, durable_verified=True)
                self.finish()
                self.open_portal()
                self.model.submit(self.now)
                while self.model.state is not fail_at:
                    self.finish()
                self.finish(False)
                self.assertTrue(self.model.verified)
                self.assertEqual(self.model.state, State.RESTORE)
                self.assertFalse(self.model.network_validated)
                self.finish()
                self.finish()
                self.assertTrue(self.model.portal_open)
                self.model.cancel(self.now)
                self.finish()
                self.assertTrue(self.model.network_validated)

    def test_attempt_budget_is_not_reset_by_fallback(self):
        self.open_portal()
        for _ in range(MAX_ATTEMPTS):
            self.model.submit(self.now)
            self.finish()
            self.finish(False)
            self.finish()
            if self.model.operation:
                self.finish()
        self.assertEqual(self.model.state, State.OFFLINE)
        self.assertEqual(self.model.attempts, MAX_ATTEMPTS)

    def test_setup_window_expiry_wins_over_late_success(self):
        self.open_portal()
        self.now = WINDOW - 1
        self.model.submit(self.now)
        old = self.model.operation
        replacement = self.model.complete(old.token, True, WINDOW)
        self.assertEqual(replacement.state, State.RESTORE)
        self.assertIsNone(self.model.complete(old.token, True, WINDOW))
        self.now = WINDOW
        self.finish()
        self.assertEqual(self.model.state, State.OFFLINE)

    def test_phase_timeout_and_stale_result(self):
        self.open_portal()
        self.model.submit(self.now)
        self.finish()
        stale = self.model.operation
        self.now = stale.deadline
        recovery = self.model.tick(self.now)
        self.assertEqual(recovery.state, State.RESTORE)
        self.assertIsNone(self.model.complete(stale.token, True, self.now))
        self.finish()
        self.finish()
        self.assertTrue(self.model.portal_open)

    def test_reboot_uses_only_durable_selection(self):
        for durable in (False, True):
            for phase in (State.PREPARE_AP, State.PORTAL, State.CLOSE_AP, State.ASSOCIATE,
                          State.DHCP, State.VALIDATE, State.COMMIT):
                with self.subTest(durable=durable, phase=phase):
                    self.model = Onboarding()
                    self.model.begin(self.now)
                    while self.model.state is not phase:
                        if self.model.portal_open:
                            self.model.submit(self.now)
                        else:
                            self.finish()
                    previous = self.model.operation
                    self.model.reboot(self.now, durable)
                    if previous:
                        self.assertIsNone(self.model.complete(previous.token, True, self.now))
                    self.finish()
                    self.assertEqual(self.model.network_validated, durable)
                    self.assertFalse(self.model.portal_open)
                    self.assertEqual(self.model.verified, durable)

    def test_ap_setup_failed_does_not_loop(self):
        self.model.begin(self.now)
        self.finish(False)
        self.assertEqual(self.model.state, State.RESTORE)
        self.finish()
        self.assertEqual(self.model.state, State.OFFLINE)

    def test_rollback_timeout_and_failure_fail_closed(self):
        for timeout in (False, True):
            self.model = Onboarding()
            self.open_portal()
            self.model.cancel(self.now)
            if timeout:
                self.now = self.model.operation.deadline
                self.model.tick(self.now)
            else:
                self.finish(False)
            self.assertEqual(self.model.state, State.FAULT)
            self.assertFalse(self.model.network_validated)
            self.assertFalse(self.model.portal_open)
            self.assertIsNone(self.model.begin(self.now))

    def test_idle_portal_expires_and_duplicate_submission_ignored(self):
        self.open_portal()
        self.model.submit(self.now)
        self.assertIsNone(self.model.submit(self.now))
        self.finish(False)
        self.finish()
        self.finish()
        self.now = WINDOW
        self.assertEqual(self.model.tick(self.now).state, State.RESTORE)
        self.finish()
        self.assertEqual(self.model.state, State.OFFLINE)

    def test_cancel_disables_retry(self):
        self.open_portal()
        self.model.submit(self.now)
        self.finish(False)
        self.model.cancel(self.now)
        self.finish()
        self.assertEqual(self.model.state, State.OFFLINE)

    def test_hotspot_outage_never_opens_portal(self):
        self.open_portal()
        self.attempt()
        self.model.link_lost(self.now)
        self.assertFalse(self.model.network_validated)
        self.assertFalse(self.model.portal_open)
        self.model.reconnect(self.now)
        self.finish()
        self.assertTrue(self.model.network_validated)
        self.assertFalse(self.model.portal_open)

    def test_previous_profile_can_be_unavailable_without_reopening_ap(self):
        self.model.reboot(self.now, durable_verified=True)
        self.finish(restored=Restored(True, False))
        self.assertTrue(self.model.verified)
        self.assertEqual(self.model.state, State.OFFLINE)
        self.assertFalse(self.model.portal_open)

    def test_commit_acknowledgment_lost_reconciles_durable_selection(self):
        self.open_portal()
        self.model.submit(self.now)
        while self.model.state is not State.COMMIT:
            self.finish()
        self.now = self.model.operation.deadline
        self.model.tick(self.now)
        self.finish(restored=Restored(True, True, candidate_committed=True))
        self.assertTrue(self.model.network_validated)
        self.assertFalse(self.model.portal_open)

    def test_time_is_monotonic(self):
        self.model.tick(10)
        with self.assertRaises(ValueError):
            self.model.tick(9)
