
"""
Blockchain service layer.

Connects:
- Naima's wallet and transaction validation
- Majeed's ECDSA signing interface
- Nikita's blockchain and SQLite storage
- Orin's benchmarking functions
"""

from pathlib import Path

from wallet.validation import validate_transaction

from .blockchain import Blockchain
from .storage import BlockchainStorage


class BlockchainService:

    def __init__(self, db_path=None):
        """
        Initialise persistent blockchain storage.

        Default database:
        project_root/data/blockchain.db
        """

        self.storage = BlockchainStorage(db_path)
        self.blockchain = Blockchain(storage=self.storage)

        # Registered wallet objects, indexed by wallet ID.
        self.wallets = {}

    def register_wallet(self, wallet):
        """Register a wallet so its transactions can be validated."""

        if not hasattr(wallet, "wallet_id"):
            raise ValueError("Invalid wallet object.")

        self.wallets[wallet.wallet_id] = wallet

    @staticmethod
    def _transaction_to_dict(transaction):
        """
        Convert a signed Transaction object into a dictionary.

        Include the signature and public key in the stored record.
        """

        if not hasattr(transaction, "to_dict"):
            raise ValueError("Transaction must provide to_dict().")

        data = transaction.to_dict()

        data["public_key"] = transaction.public_key
        data["signature"] = transaction.signature

        return data

    def submit_transaction(self, tx):
        """
        Validate and submit one signed transaction.

        Returns:
            (True, message, block) on success
            (False, message, None) on rejection
        """

        sender = self.wallets.get(tx.sender)
        receiver = self.wallets.get(tx.receiver)

        if sender is None:
            return False, "Sender wallet is not registered.", None

        if receiver is None:
            return False, "Receiver wallet is not registered.", None

        # Validate ownership, balance, nonce and signature.
        is_valid, message = validate_transaction(
            sender,
            receiver,
            tx
        )

        if not is_valid:
            return False, message, None

        try:
            transaction_data = self._transaction_to_dict(tx)

            # Create and persist a block containing the signed transaction.
            block = self.blockchain.add_block([transaction_data])

        except Exception as error:
            return False, f"Blockchain storage failed: {error}", None

        # Update wallet balances only after successful database storage.
        sender.balance -= tx.amount
        receiver.balance += tx.amount
        sender.nonce = tx.nonce

        return True, "Transaction successfully committed.", block

    def submit_bulk_transactions(self, txs):
        """
        Submit multiple transactions sequentially.

        Returns one result for each submitted transaction.
        """

        results = []

        for tx in txs:
            result = self.submit_transaction(tx)
            results.append(result)

        return results

    def get_database_size(self):
        """Return the SQLite database file size in bytes."""

        return self.storage.get_database_size_bytes()

    def get_database_size_kb(self):
        """Return the SQLite database file size in kilobytes."""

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
            for transaction in block.transactions:
                records.append(transaction)

        return records

    def get_blockchain(self):
        """Return the current blockchain."""

        return self.blockchain.chain
