import dataclasses
import json
import unittest

from sim.wifi_onboarding import MAX_ATTEMPTS, WINDOW, Onboarding, Restored, State
from sim.wifi_portal import BAD_WRITES_PER_SESSION, MAX_BODY, Portal, Request


class TestPortal(unittest.TestCase):
    def setUp(self):
        self.model=Onboarding()
        self.portal=Portal(self.model,"setup.example")
        self.payload={"ssid":"synthetic-network","security":"wpa2-personal",
                      "password":"fixture-passphrase","hidden":False}
        self.open(1)

    def open(self,now):
        operation=self.model.begin(now)
        self.model.complete(operation.token,True,now+1)
        self.session,self.csrf=self.portal.open_verified_session()

    def request(self,**changes):
        request=Request("POST","/candidate","setup.example","http://setup.example",
                        self.session,self.csrf,"application/json",json.dumps(self.payload).encode())
        return dataclasses.replace(request,**changes)

    def call(self,now=3,ingress=True,**changes):
        return self.portal.handle(self.request(**changes),now,ingress_proven=ingress)

    def test_valid_candidate_handoff_invalidates_session_and_never_serializes_secret(self):
        response=self.call()
        self.assertEqual(response.status,202)
        self.assertEqual(response.operation.state,State.CLOSE_AP)
        self.assertEqual(response.candidate.password,self.payload["password"])
        self.assertEqual(response.candidate.ssid,self.payload["ssid"])
        self.assertEqual(json.loads(response.response),{"state":"handoff"})
        self.assertIn(("Cache-Control","no-store"),response.headers)
        self.assertNotIn(self.payload["password"],repr(response))
        self.assertNotIn(self.payload["password"],repr(self.request()))
        self.assertNotIn(self.payload["password"],repr(response.candidate))
        self.assertEqual(self.call(now=4).status,410)
        self.assertEqual(self.model.attempts,1)
        self.assertIsNone(self.portal.open_verified_session())

    def test_other_interface_host_session_and_nonboolean_ingress_denied(self):
        for request,ingress in ((self.request(),False),(self.request(),1),
                (self.request(host="setup.example.attacker"),True),
                (self.request(session="wrong"),True),(self.request(session=None),True)):
            with self.subTest():
                result=self.portal.handle(request,3,ingress_proven=ingress)
                self.assertEqual(result.status,403)
                self.assertIsNone(result.candidate)
        self.assertEqual(self.model.attempts,0)
        self.assertTrue(self.model.portal_open)

    def test_exact_origin_and_csrf_required_for_write(self):
        for changes in ({"origin":None},{"origin":"http://setup.example:80"},
                        {"origin":"https://setup.example"},{"csrf":None},{"csrf":"wrong"}):
            result=self.call(**changes)
            self.assertEqual(result.status,403)
            self.assertIsNone(result.operation)
        self.assertEqual(self.model.attempts,0)

    def test_status_is_read_only_no_saved_password_or_cross_origin(self):
        result=self.call(method="GET",path="/status",origin=None,body=b"")
        self.assertEqual(result.status,200)
        self.assertEqual(result.response,b'{"state":"ready"}')
        self.assertEqual(self.call(method="GET",path="/status",body=b"",
                                  origin="http://other.example").status,403)
        self.assertEqual(self.call(method="GET",path="/candidate",body=b"").status,404)
        self.assertEqual(self.model.attempts,0)

    def test_body_size_duplicate_and_bad_schema_rejected(self):
        duplicate=b'{"ssid":"one","ssid":"two","security":"wpa2-personal","password":"fixture-passphrase","hidden":false}'
        for body in (b"x"*(MAX_BODY+1),duplicate,b"[]",b"not-json",b"\xff",
                     json.dumps(self.payload|{"extra":1}).encode()):
            result=self.call(body=body)
            self.assertEqual(result.status,400)
            self.assertIsNone(result.candidate)
            self.assertEqual(result.response,b'{"state":"invalid"}')
        self.assertEqual(self.model.attempts,0)

    def test_security_ssid_and_passphrase_bounds(self):
        for payload in (self.payload|{"ssid":"x"*33},self.payload|{"ssid":"\n"},
                        self.payload|{"security":"open"},self.payload|{"password":"short"},
                        self.payload|{"security":"wpa3-personal","password":"a"*64},
                        self.payload|{"hidden":1}):
            self.assertEqual(self.call(body=json.dumps(payload).encode()).status,400)
        self.assertEqual(self.call(content_type="text/plain").status,415)
        self.assertEqual(self.model.attempts,0)

    def test_hidden_utf8_network_and_wpa2_hex_psk(self):
        body=json.dumps(self.payload|{"ssid":"模拟热点","hidden":True,"password":"f"*64}).encode()
        result=self.call(body=body)
        self.assertEqual(result.status,202)
        self.assertTrue(result.candidate.hidden)
        self.assertEqual(result.candidate.ssid,"模拟热点")

    def test_invalid_write_budget_bounded_without_consuming_association_attempts(self):
        for _ in range(BAD_WRITES_PER_SESSION):
            self.assertEqual(self.call(body=b"{}").status,400)
        self.assertEqual(self.call().status,429)
        self.assertEqual(self.model.attempts,0)
        self.assertIsNone(self.portal.open_verified_session())

    def test_window_expiry_returns_restore_operation_even_unauthenticated(self):
        result=self.call(now=1+WINDOW,ingress=False,session=None)
        self.assertEqual(result.status,410)
        self.assertEqual(result.operation.state,State.RESTORE)
        self.assertIsNone(result.candidate)
        self.assertEqual(self.model.attempts,0)

    def test_failed_candidate_requires_new_session_and_original_window(self):
        deadline=self.model.window_end
        first=self.call()
        associate=self.model.complete(first.operation.token,True,4)
        restore=self.model.complete(associate.token,False,5)
        prepare=self.model.complete(restore.token,True,6,restored=Restored(False,False))
        self.model.complete(prepare.token,True,7)
        self.assertEqual(self.call(now=8).status,410)
        old_session=self.session
        self.session,self.csrf=self.portal.open_verified_session()
        self.assertNotEqual(self.session,old_session)
        self.assertEqual(self.model.window_end,deadline)
        self.assertEqual(self.call(now=9,session=old_session).status,403)
        self.assertEqual(self.call(now=9).status,202)
        self.assertEqual(self.model.attempts,2)

    def test_three_failed_associations_exhaust_original_window(self):
        now=3
        deadline=self.model.window_end
        for attempt in range(MAX_ATTEMPTS):
            handoff=self.call(now=now)
            self.assertEqual(handoff.status,202)
            associate=self.model.complete(handoff.operation.token,True,now+1)
            restore=self.model.complete(associate.token,False,now+2)
            prepare=self.model.complete(restore.token,True,now+3,restored=Restored(False,False))
            if attempt+1<MAX_ATTEMPTS:
                self.model.complete(prepare.token,True,now+4)
                self.session,self.csrf=self.portal.open_verified_session()
                now+=5
            else:
                self.assertIsNone(prepare)
        self.assertEqual(self.model.attempts,MAX_ATTEMPTS)
        self.assertEqual(self.model.window_end,deadline)
        self.assertEqual(self.model.state,State.OFFLINE)
        self.assertIsNone(self.portal.open_verified_session())
        self.assertEqual(self.call(now=now+4).status,410)

    def test_reboot_invalidates_portal_and_session(self):
        self.model.reboot(3,False)
        self.assertEqual(self.call(now=4).status,410)
        self.assertIsNone(self.portal.open_verified_session())


if __name__=="__main__":
    unittest.main()
