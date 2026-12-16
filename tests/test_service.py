
from wallet.wallet import Wallet
from wallet.transaction import Transaction
from chain.service import BlockchainService


def create_signed_transaction(sender, receiver, amount, nonce):
    transaction = Transaction(
        sender=sender.wallet_id,
        receiver=receiver.wallet_id,
        amount=amount,
        nonce=nonce,
        timestamp="2026-11-30T10:00:00+00:00",
        algorithm="ECDSA",
        public_key="",
        signature=""
    )
    return sender.sign_transaction(transaction)


def create_service(tmp_path):
    database_path = tmp_path / "test_blockchain.db"
    service = BlockchainService(db_path=database_path)

    alice = Wallet("Alice", balance=100)
    bob = Wallet("Bob", balance=50)

    service.register_wallet(alice)
    service.register_wallet(bob)

    return service, alice, bob, database_path


def test_valid_ecdsa_transaction_is_saved(tmp_path):
    service, alice, bob, database_path = create_service(tmp_path)

    transaction = create_signed_transaction(alice, bob, 30, 1)
    success, message, block = service.submit_transaction(transaction)

    assert success is True
    assert block is not None
    assert block.index == 1
    assert alice.balance == 70
    assert bob.balance == 80
    assert alice.nonce == 1
    assert len(service.get_transaction_records()) == 1
    assert service.verify_chain() is True
    assert database_path.exists()


def test_tampered_transaction_is_rejected(tmp_path):
    service, alice, bob, _ = create_service(tmp_path)

    transaction = create_signed_transaction(alice, bob, 30, 1)
    transaction.amount = 60

    success, message, block = service.submit_transaction(transaction)

    assert success is False
    assert message == "Signature verification failed."
    assert block is None
    assert alice.balance == 100
    assert bob.balance == 50
    assert alice.nonce == 0
    assert len(service.get_transaction_records()) == 0


def test_transaction_survives_database_reload(tmp_path):
    service, alice, bob, database_path = create_service(tmp_path)

    transaction = create_signed_transaction(alice, bob, 25, 1)
    success, _, _ = service.submit_transaction(transaction)

    assert success is True

    reloaded_service = BlockchainService(db_path=database_path)

    assert reloaded_service.verify_chain() is True

    records = reloaded_service.get_transaction_records()
    assert len(records) == 1
    assert records[0]["amount"] == 25
    assert records[0]["signature"] == transaction.signature
    assert records[0]["public_key"] == transaction.public_key


def test_bulk_transaction_submission(tmp_path):
    service, alice, bob, _ = create_service(tmp_path)

    first = create_signed_transaction(alice, bob, 10, 1)
    second = create_signed_transaction(alice, bob, 20, 2)

    results = service.submit_bulk_transactions([first, second])

    assert len(results) == 2
    assert results[0][0] is True
    assert results[1][0] is True
    assert alice.balance == 70
    assert bob.balance == 80
    assert alice.nonce == 2
    assert len(service.get_transaction_records()) == 2
    assert service.verify_chain() is True


def test_database_size_is_available(tmp_path):
    service, alice, bob, database_path = create_service(tmp_path)

    transaction = create_signed_transaction(alice, bob, 10, 1)
    success, _, _ = service.submit_transaction(transaction)

    assert success is True
    assert service.get_database_size() > 0
    assert database_path.exists()



def test_valid_mldsa_transaction_is_saved(tmp_path):
    service, alice, bob, database_path = create_service(tmp_path)

    transaction = Transaction(
        sender=alice.wallet_id,
        receiver=bob.wallet_id,
        amount=30,
        nonce=1,
        timestamp="2026-11-30T10:00:00+00:00",
        algorithm="ML-DSA-44",
        public_key="",
        signature=""
    )

    transaction = alice.sign_transaction(transaction)

    success, message, block = service.submit_transaction(transaction)

    assert success is True
    assert message == "Transaction successfully committed."
    assert block is not None
    assert block.index == 1

    assert alice.balance == 70
    assert bob.balance == 80
    assert alice.nonce == 1

    records = service.get_transaction_records()

    assert len(records) == 1
    assert records[0]["algorithm"] == "ML-DSA-44"
    assert records[0]["public_key"] == transaction.public_key
    assert records[0]["signature"] == transaction.signature

    reloaded_service = BlockchainService(db_path=database_path)

    assert reloaded_service.verify_chain() is True

    reloaded_records = reloaded_service.get_transaction_records()

    assert len(reloaded_records) == 1
    assert reloaded_records[0]["signature"] == transaction.signature

def test_bulk_submission_continues_after_failed_transaction(tmp_path):
    service, alice, bob, _ = create_service(tmp_path)

    first = create_signed_transaction(alice, bob, 10, 1)

    failed = create_signed_transaction(alice, bob, 20, 2)
    failed.amount = 25  # Tamper with the signed transaction.

    third = create_signed_transaction(alice, bob, 30, 2)

    results = service.submit_bulk_transactions(
        [first, failed, third]
    )

    assert len(results) == 3

    assert results[0][0] is True
    assert results[1][0] is False
    assert results[2][0] is True

    assert alice.balance == 60
    assert bob.balance == 90
    assert alice.nonce == 2

    assert len(service.get_transaction_records()) == 2
    assert service.verify_chain() is True