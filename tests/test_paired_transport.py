import unittest

from sim.paired_transport import Mode, Path, ReceiverModel, SenderModel, tag


class TestPairing(unittest.TestCase):
    def setUp(self):
        self.path = Path(Mode.SUBNET, b"synthetic-endpoint", 1)
        self.key = b"K" * 32
        self.pair = b"synthetic-pair"
        self.client_nonce = b"C" * 32
        self.server_nonce = b"S" * 32
        self.receiver = ReceiverModel(self.pair, self.key, self.path.mode, self.path.destination)
        self.sender = SenderModel(self.path, self.pair, self.key, self.client_nonce)

    def connect(self):
        challenge = self.receiver.challenge(self.path, self.pair, self.client_nonce, self.server_nonce)
        proof = self.sender.accept(self.path, challenge)
        self.assertIsNotNone(proof)
        self.assertIsNone(self.sender.request(self.path, b"fixture"))
        authorized = self.receiver.authorize(self.path, self.server_nonce, proof)
        self.assertTrue(self.sender.activate(self.path, authorized))

    def test_mutual_proof_and_response_binding(self):
        self.assertIsNone(self.sender.request(self.path, b"fixture"))
        self.connect()
        for _ in range(2):
            frame = b"fixture"
            seq, proof = self.sender.request(self.path, frame)
            result, mac = self.receiver.receive(self.path, self.server_nonce, seq, frame, proof)
            self.assertTrue(self.sender.acknowledge(self.path, result, mac))
        self.assertEqual(self.receiver.received, 2)

    def test_untrusted_route_presenting_same_endpoint(self):
        wrong = Path(Mode.APPROVED_LAN, self.path.destination, 1)
        self.assertIsNone(self.receiver.challenge(wrong, self.pair, self.client_nonce, self.server_nonce))
        self.connect()
        self.assertIsNone(self.sender.request(wrong, b"fixture"))
        self.assertIsNone(self.sender.request(self.path, b"fixture"))
        self.assertEqual(self.receiver.received, 0)

    def test_route_generation_change_requires_new_session(self):
        self.connect()
        seq, proof = self.sender.request(self.path, b"fixture")
        changed = Path(self.path.mode, self.path.destination, 2)
        self.assertIsNone(self.receiver.receive(changed, self.server_nonce, seq, b"fixture", proof))
        self.assertIsNone(self.receiver.receive(self.path, self.server_nonce, seq, b"fixture", proof))
        self.assertFalse(self.sender.acknowledge(changed, b"fixture", b"wrong"))
        self.assertEqual(self.receiver.received, 0)

    def test_wrong_pair_key_and_identity(self):
        self.assertIsNone(self.receiver.challenge(self.path, b"wrong", self.client_nonce, self.server_nonce))
        challenge = self.receiver.challenge(self.path, self.pair, self.client_nonce, self.server_nonce)
        wrong = SenderModel(self.path, self.pair, b"W" * 32, self.client_nonce)
        self.assertIsNone(wrong.accept(self.path, challenge))
        self.assertIsNone(wrong.request(self.path, b"fixture"))
        self.assertFalse(self.receiver.authorize(self.path, self.server_nonce, challenge.proof))
        self.assertEqual(self.receiver.received, 0)

    def test_replay_challenge_and_request(self):
        self.connect()
        self.assertIsNone(self.receiver.challenge(self.path, self.pair, self.client_nonce, self.server_nonce))
        seq, proof = self.sender.request(self.path, b"fixture")
        frame = b"fixture"
        response = self.receiver.receive(self.path, self.server_nonce, seq, frame, proof)
        self.assertIsNotNone(response)
        self.assertIsNone(self.receiver.receive(self.path, self.server_nonce, seq, frame, proof))
        self.assertEqual(self.receiver.received, 1)

    def test_frame_tamper_closes_session(self):
        self.connect()
        seq, proof = self.sender.request(self.path, b"fixture")
        self.assertIsNone(self.receiver.receive(self.path, self.server_nonce, seq, b"altered", proof))
        self.assertIsNone(self.receiver.receive(self.path, self.server_nonce, seq, b"fixture", proof))
        self.assertEqual(self.receiver.received, 0)

    def test_forged_ack_is_not_accepted(self):
        self.connect()
        seq, proof = self.sender.request(self.path, b"fixture")
        result, mac = self.receiver.receive(self.path, self.server_nonce, seq, b"fixture", proof)
        self.assertFalse(self.sender.acknowledge(self.path, b"different", mac))
        self.assertIsNone(self.sender.request(self.path, b"fixture"))

    def test_revocation_before_or_during_session(self):
        self.connect()
        self.receiver.revoke()
        seq, proof = self.sender.request(self.path, b"fixture")
        self.assertIsNone(self.receiver.receive(self.path, self.server_nonce, seq, b"fixture", proof))
        self.assertIsNone(self.receiver.challenge(self.path, self.pair, self.client_nonce, b"X" * 32))

    def test_forged_authorization_blocks_payload(self):
        challenge = self.receiver.challenge(self.path, self.pair, self.client_nonce, self.server_nonce)
        self.sender.accept(self.path, challenge)
        self.assertFalse(self.sender.activate(self.path, challenge.proof))
        self.assertIsNone(self.sender.request(self.path, b"fixture"))
        self.assertIsNone(self.sender.accept(self.path, challenge))

    def test_two_devices_behind_same_route_have_distinct_pairing(self):
        other_pair, other_key = b"other-pair", b"O" * 32
        other = ReceiverModel(other_pair, other_key, self.path.mode, self.path.destination)
        self.assertIsNone(other.challenge(self.path, self.pair, self.client_nonce, self.server_nonce))
        challenge = other.challenge(self.path, other_pair, self.client_nonce, self.server_nonce)
        wrong = SenderModel(self.path, other_pair, self.key, self.client_nonce)
        self.assertIsNone(wrong.accept(self.path, challenge))
        self.assertEqual(other.received, 0)

    def test_lost_response_requires_fresh_mutual_proof(self):
        self.connect()
        seq, proof = self.sender.request(self.path, b"fixture")
        old_result, old_mac = self.receiver.receive(self.path, self.server_nonce, seq, b"fixture", proof)
        self.assertIsNone(self.sender.request(self.path, b"fixture"))
        self.sender.close()
        self.assertIsNone(self.sender.request(self.path, b"fixture"))
        fresh = SenderModel(self.path, self.pair, self.key, b"N" * 32)
        fresh_nonce = b"T" * 32
        challenge = self.receiver.challenge(self.path, self.pair, fresh.client_nonce, fresh_nonce)
        auth = self.receiver.authorize(self.path, fresh_nonce, fresh.accept(self.path, challenge))
        self.assertTrue(fresh.activate(self.path, auth))
        fresh_seq, fresh_proof = fresh.request(self.path, b"fixture")
        self.assertNotEqual(proof, fresh_proof)
        self.assertFalse(fresh.acknowledge(self.path, old_result, old_mac))

    def test_roles_and_transcript_boundaries(self):
        self.assertNotEqual(tag(self.key, b"server-proof", b"ab", b"c"),
                            tag(self.key, b"client-proof", b"ab", b"c"))
        self.assertNotEqual(tag(self.key, b"request", b"ab", b"c"),
                            tag(self.key, b"request", b"a", b"bc"))


if __name__ == "__main__":
    unittest.main()
