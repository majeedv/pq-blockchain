
import unittest
from unittest.mock import patch

from crypto.signer import (
    MLDSA_PUBLIC_KEY_BYTES,
    MLDSA_SECRET_KEY_BYTES,
    MLDSA_SIGNATURE_BYTES,
    MLDSASigner,
    get_signer,
)


class TestECDSA(unittest.TestCase):

    def setUp(self):
        self.signer = get_signer("ECDSA")
        self.public, self.private = self.signer.generate_keypair()

    def test_valid_signature(self):
        message = b"Hello blockchain"
        signature = self.signer.sign(self.private, message)

        self.assertTrue(
            self.signer.verify(self.public, message, signature)
        )

    def test_tampered_transaction(self):
        message = b"Alice pays Bob 5"
        signature = self.signer.sign(self.private, message)

        self.assertFalse(
            self.signer.verify(
                self.public,
                b"Alice pays Bob 500",
                signature
            )
        )

    def test_wrong_public_key(self):
        message = b"Test message"
        signature = self.signer.sign(self.private, message)

        other_public, _ = self.signer.generate_keypair()

        self.assertFalse(
            self.signer.verify(other_public, message, signature)
        )


class TestMLDSA(unittest.TestCase):

    def setUp(self):
        try:
            self.signer = get_signer("ML-DSA-44")
        except (RuntimeError, ImportError) as error:
            self.skipTest(str(error))

        self.public, self.private = self.signer.generate_keypair()

    def test_valid_signature(self):
        message = b"Hello blockchain"
        signature = self.signer.sign(self.private, message)

        self.assertTrue(
            self.signer.verify(self.public, message, signature)
        )

    def test_tampered_transaction(self):
        message = b"Alice pays Bob 5"
        signature = self.signer.sign(self.private, message)

        self.assertFalse(
            self.signer.verify(
                self.public,
                b"Alice pays Bob 500",
                signature
            )
        )


class TestSimulatedMLDSA(unittest.TestCase):

    def test_fallback_has_realistic_sizes_and_round_trips(self):
        with patch.dict("sys.modules", {"oqs": None}):
            signer = MLDSASigner()

        self.assertEqual(signer.mode, MLDSASigner.SIMULATED_MODE)
        public, private = signer.generate_keypair()
        message = b"Simulated transaction"
        signature = signer.sign(private, message)

        self.assertEqual(len(public), MLDSA_PUBLIC_KEY_BYTES)
        self.assertEqual(len(private), MLDSA_SECRET_KEY_BYTES)
        self.assertEqual(len(signature), MLDSA_SIGNATURE_BYTES)
        self.assertTrue(signer.verify(public, message, signature))
        self.assertFalse(signer.verify(public, message + b"!", signature))

    def test_fallback_signature_is_deterministic_for_same_message(self):
        with patch.dict("sys.modules", {"oqs": None}):
            signer = MLDSASigner()

        public, private = signer.generate_keypair()
        first = signer.sign(private, b"same input")
        second = signer.sign(private, b"same input")

        self.assertEqual(first, second)
        self.assertFalse(signer.verify(public[:-1], b"same input", first))


if __name__ == "__main__":
    unittest.main()
