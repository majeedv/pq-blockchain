
from crypto.signer import get_signer


class Wallet:
    def __init__(self, wallet_id, balance=0, algorithms=None):
        self.wallet_id = wallet_id
        self.balance = balance
        self.nonce = 0

        # Keep both algorithms available for existing callers unless a wallet
        # explicitly opts into one algorithm.
        self.keys = {}

        for algorithm in algorithms or ("ECDSA", "ML-DSA-44"):
            signer = get_signer(algorithm)
            public_key, private_key = signer.generate_keypair()

            self.keys[algorithm] = {
                "public_key": public_key,
                "private_key": private_key
            }

    def sign_transaction(self, transaction):
        """Sign a transaction using the selected algorithm."""

        if transaction.sender != self.wallet_id:
            raise ValueError(
                "Cannot sign a transaction for another wallet."
            )

        try:
            signer = get_signer(transaction.algorithm)
            keys = self.keys[transaction.algorithm]
        except (ValueError, RuntimeError, KeyError):
            raise ValueError("Unsupported signature algorithm.")

        signature = signer.sign(
            keys["private_key"],
            transaction.serialize()
        )

        transaction.public_key = keys["public_key"].hex()
        transaction.signature = signature.hex()

        return transaction
