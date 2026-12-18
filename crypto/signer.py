
import hashlib
import hmac
import secrets
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


MLDSA_PUBLIC_KEY_BYTES = 1_312
MLDSA_SECRET_KEY_BYTES = 2_560
MLDSA_SIGNATURE_BYTES = 2_420


class ECDSASigner:
    name = "ECDSA"

    def generate_keypair(self):
        private_key = ec.generate_private_key(ec.SECP256K1())

        public = private_key.public_key().public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.CompressedPoint
        )

        private = private_key.private_numbers().private_value.to_bytes(
            32, "big"
        )

        return public, private

    def sign(self, private_key, message):
        key = ec.derive_private_key(
            int.from_bytes(private_key, "big"),
            ec.SECP256K1()
        )

        return key.sign(
            message,
            ec.ECDSA(hashes.SHA256())
        )

    def verify(self, public_key, message, signature):
        try:
            key = ec.EllipticCurvePublicKey.from_encoded_point(
                ec.SECP256K1(),
                public_key
            )

            key.verify(
                signature,
                message,
                ec.ECDSA(hashes.SHA256())
            )

            return True

        except (InvalidSignature, ValueError, TypeError):
            return False


class MLDSASigner:
    name = "ML-DSA-44"
    NATIVE_MODE = "Native liboqs (Hardware/C)"
    SIMULATED_MODE = "Simulated ML-DSA-44 (Fallback)"

    def __init__(self):
        try:
            import oqs
            enabled = oqs.get_enabled_sig_mechanisms()
        except (ImportError, OSError, RuntimeError):
            self.oqs = None
            self.mode = self.SIMULATED_MODE
        else:
            if "ML-DSA-44" in enabled:
                self.oqs = oqs
                self.mode = self.NATIVE_MODE
            else:
                self.oqs = None
                self.mode = self.SIMULATED_MODE

    def generate_keypair(self):
        if self.oqs is None:
            time.sleep(0.002)
            seed = secrets.token_bytes(32)
            public = hashlib.shake_256(b"ML-DSA-44 public" + seed).digest(
                MLDSA_PUBLIC_KEY_BYTES
            )
            private = seed + hashlib.shake_256(
                b"ML-DSA-44 secret" + seed
            ).digest(MLDSA_SECRET_KEY_BYTES - len(seed))
            return public, private

        with self.oqs.Signature("ML-DSA-44") as signer:
            public = signer.generate_keypair()
            private = signer.export_secret_key()

        return bytes(public), bytes(private)

    def sign(self, private_key, message):
        if self.oqs is None:
            if len(private_key) != MLDSA_SECRET_KEY_BYTES:
                raise ValueError("Invalid simulated ML-DSA-44 secret key.")
            time.sleep(0.001)
            public = hashlib.shake_256(
                b"ML-DSA-44 public" + private_key[:32]
            ).digest(MLDSA_PUBLIC_KEY_BYTES)
            return _mock_signature(public, message)

        with self.oqs.Signature(
            "ML-DSA-44",
            secret_key=private_key
        ) as signer:
            return bytes(signer.sign(message))

    def verify(self, public_key, message, signature):
        if self.oqs is None:
            if (
                len(public_key) != MLDSA_PUBLIC_KEY_BYTES
                or len(signature) != MLDSA_SIGNATURE_BYTES
            ):
                return False
            time.sleep(0.001)
            return hmac.compare_digest(
                signature, _mock_signature(public_key, message)
            )

        try:
            with self.oqs.Signature("ML-DSA-44") as signer:
                return bool(
                    signer.verify(message, signature, public_key)
                )
        except (ValueError, RuntimeError):
            return False


def _mock_signature(public_key, message):
    """Create a deterministic, explicitly non-cryptographic mock signature."""
    digest = hmac.new(public_key, message, hashlib.sha256).digest()
    return hashlib.shake_256(digest).digest(MLDSA_SIGNATURE_BYTES)


def mldsa_mode():
    """Return whether ML-DSA-44 uses native liboqs or the simulated fallback."""
    return MLDSASigner().mode


def get_signer(algorithm):
    name = algorithm.upper().replace("_", "-")

    if name == "ECDSA":
        return ECDSASigner()

    if name in ("ML-DSA", "ML-DSA-44"):
        return MLDSASigner()

    raise ValueError(f"Unknown algorithm: {algorithm}")
