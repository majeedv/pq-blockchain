
"""
Blockchain service layer.

Connects wallet validation, transaction signing,
blockchain management and SQLite storage.
"""

from wallet.validation import validate_transaction

from .blockchain import Blockchain
from .storage import BlockchainStorage


class BlockchainService:

    def __init__(self, db_path=None):
        """Initialise persistent blockchain storage."""

        self.storage = BlockchainStorage(db_path)
        self.blockchain = Blockchain(storage=self.storage)
        self.wallets = {}

    def register_wallet(self, wallet):
        """Register a wallet for transaction validation."""

        if not hasattr(wallet, "wallet_id"):
            raise ValueError("Invalid wallet object.")

        self.wallets[wallet.wallet_id] = wallet

    @staticmethod
    def _transaction_to_dict(transaction):
        """Convert a signed transaction into a dictionary."""

        if not hasattr(transaction, "to_dict"):
            raise ValueError("Transaction must provide to_dict().")

        data = transaction.to_dict()
        data["public_key"] = transaction.public_key
        data["signature"] = transaction.signature

        return data

    def submit_transaction(self, tx):
        """Validate, process and store one signed transaction."""

        sender = self.wallets.get(tx.sender)
        receiver = self.wallets.get(tx.receiver)

        if sender is None:
            return False, "Sender wallet is not registered.", None

        if receiver is None:
            return False, "Receiver wallet is not registered.", None

        is_valid, message = validate_transaction(
            sender, receiver, tx
        )

        if not is_valid:
            return False, message, None

        try:
            transaction_data = self._transaction_to_dict(tx)
            block = self.blockchain.add_block([transaction_data])

        except Exception as error:
            return False, f"Blockchain storage failed: {error}", None

        # Update balances only after successful storage.
        sender.balance -= tx.amount
        receiver.balance += tx.amount
        sender.nonce = tx.nonce

        return True, "Transaction successfully committed.", block

    def submit_bulk_transactions(self, txs):
        """Submit transactions independently without stopping the batch."""

        results = []

        for tx in txs:
            try:
                result = self.submit_transaction(tx)
            except Exception as error:
                result = (
                    False,
                    f"Unexpected error: {error}",
                    None
                )

            results.append(result)

        return results

    def get_database_size(self):
        return self.storage.get_database_size_bytes()

    def get_database_size_kb(self):
        return self.storage.get_database_size_kb()

    def verify_chain(self):
        """Reload and verify the persisted blockchain."""

        original_chain = self.blockchain.chain

        try:
            self.blockchain.chain = self.storage.load_chain()
            return self.blockchain.is_chain_valid()
        finally:
            self.blockchain.chain = original_chain

    def get_transaction_records(self):
        """Return all stored transaction dictionaries."""

        records = []

        for block in self.storage.load_chain():
            records.extend(block.transactions)

        return records

    def get_blockchain(self):
        """Return the current blockchain."""

        return self.blockchain.chain
