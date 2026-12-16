
import csv
import platform
import random
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from crypto.signer import get_signer
from data.bitcoin_loader import (
    load_bitcoin_transactions,
    load_transaction_messages,
)

from chain.blockchain import Blockchain
from chain.storage import BlockchainStorage


PROJECT_FOLDER = Path(__file__).resolve().parent.parent

RESULTS_FILE = (
    PROJECT_FOLDER
    / "data"
    / "storage_growth_results_repeated.csv"
)

TEST_SIZES = [100, 500, 1000, 5000, 10050]

TRANSACTIONS_PER_BLOCK = 10
REPETITIONS = 5

ALGORITHMS = ["ECDSA", "ML-DSA-44"]

random.seed(42)


def create_signed_transactions(
    number,
    algorithm,
    messages,
    transaction_hashes,
    timestamps,
    repetition_id,
):
    """Create and verify signed transaction records."""

    signer = get_signer(algorithm)

    public_key, private_key = signer.generate_keypair()

    public_key_hex = public_key.hex()

    transactions = []

    for index in range(number):

        message = messages[index]

        signature = signer.sign(private_key, message)

        if not signer.verify(public_key, message, signature):
            raise RuntimeError(
                f"{algorithm} signature verification failed "
                f"at transaction {index + 1}"
            )

        transaction = {
            "btc_tx_hash": transaction_hashes[index],
            "sender": "Simulated_Wallet_A",
            "receiver": "Simulated_Wallet_B",
            "amount": index + 1,
            "nonce": index + 1,
            "timestamp": timestamps[index],
            "algorithm": algorithm,
            "public_key": public_key_hex,
            "signature": signature.hex(),
            "message_bytes": len(message),
            "repetition_id": repetition_id,
        }

        transactions.append(transaction)

    return transactions


def run_storage_test(
    number_of_transactions,
    algorithm,
    messages,
    transaction_hashes,
    timestamps,
    repetition_id,
):
    """Measure SQLite storage growth for one experiment."""

    print(
        f"\nTesting {algorithm} | "
        f"{number_of_transactions} transactions | "
        f"Repetition {repetition_id}"
    )

    transactions = create_signed_transactions(
        number_of_transactions,
        algorithm,
        messages,
        transaction_hashes,
        timestamps,
        repetition_id,
    )

    blockchain = Blockchain()

    for start in range(
        0,
        number_of_transactions,
        TRANSACTIONS_PER_BLOCK,
    ):

        batch = transactions[
            start:start + TRANSACTIONS_PER_BLOCK
        ]

        blockchain.add_block(batch)

    with tempfile.TemporaryDirectory() as temp_folder:

        database_path = Path(temp_folder) / "blockchain.db"

        storage = BlockchainStorage(database_path)

        storage.save_chain(blockchain.chain)

        loaded_chain = storage.load_chain()

        restored_blockchain = Blockchain()
        restored_blockchain.chain = loaded_chain

        is_valid = restored_blockchain.is_chain_valid()

        if not is_valid:
            raise RuntimeError(
                f"{algorithm} blockchain validation failed."
            )

        loaded_transactions = [
            transaction
            for block in loaded_chain
            for transaction in block.transactions
        ]

        if len(loaded_transactions) != number_of_transactions:
            raise RuntimeError(
                "Transaction count mismatch after database reload."
            )

        signer = get_signer(algorithm)

        for index, transaction in enumerate(loaded_transactions):

            public_key = bytes.fromhex(
                transaction["public_key"]
            )

            signature = bytes.fromhex(
                transaction["signature"]
            )

            if not signer.verify(
                public_key,
                messages[index],
                signature,
            ):
                raise RuntimeError(
                    f"Stored signature verification failed "
                    f"at transaction {index + 1}"
                )

        size_bytes = storage.get_database_size_bytes()

        return {
            "recorded_at_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "repetition_id": repetition_id,
            "algorithm": algorithm,
            "transaction_count": number_of_transactions,
            "block_count": len(loaded_chain),
            "database_size_bytes": size_bytes,
            "database_size_kb": round(
                size_bytes / 1024, 3
            ),
            "average_database_bytes_per_transaction": round(
                size_bytes / number_of_transactions, 2
            ),
            "public_key_bytes": len(
                bytes.fromhex(
                    loaded_transactions[0]["public_key"]
                )
            ),
            "signature_bytes": len(
                bytes.fromhex(
                    loaded_transactions[0]["signature"]
                )
            ),
            "python_version": platform.python_version(),
            "operating_system": platform.platform(),
            "processor": platform.processor(),
            "chain_valid": is_valid,
            "signatures_valid": True,
        }


def main():

    print("\nECDSA vs ML-DSA-44")
    print("REPEATED CRYPTOGRAPHIC STORAGE GROWTH BENCHMARK")

    dataset = load_bitcoin_transactions()
    messages = load_transaction_messages()

    transaction_hashes = dataset[
        "btc_tx_hash"
    ].tolist()

    timestamps = [
        datetime.fromtimestamp(
            int(timestamp),
            tz=timezone.utc,
        ).isoformat()
        for timestamp in dataset[
            "block_timestamp_unix"
        ]
    ]

    if not (
        len(messages)
        == len(transaction_hashes)
        == len(timestamps)
    ):
        raise RuntimeError(
            "Dataset messages and metadata do not match."
        )

    results = []

    for repetition in range(1, REPETITIONS + 1):

        repetition_id = (
            f"repetition_{repetition}_{uuid.uuid4().hex[:8]}"
        )

        algorithm_order = ALGORITHMS.copy()
        random.shuffle(algorithm_order)

        print(
            f"\n========== REPETITION {repetition} =========="
        )

        for algorithm in algorithm_order:

            for size in TEST_SIZES:

                result = run_storage_test(
                    size,
                    algorithm,
                    messages,
                    transaction_hashes,
                    timestamps,
                    repetition_id,
                )

                results.append(result)

                print(
                    f"{algorithm}: {size} transactions | "
                    f"Database: {result['database_size_kb']} KB | "
                    f"Chain valid: {result['chain_valid']} | "
                    f"Signatures valid: {result['signatures_valid']}"
                )

        # Save completed repetitions so results are preserved
        # if a later repetition encounters an error.
        save_results(results)

    print("\n========== STORAGE BENCHMARK SUMMARY ==========")

    for algorithm in ALGORITHMS:

        for size in TEST_SIZES:

            matching = [
                result
                for result in results
                if result["algorithm"] == algorithm
                and result["transaction_count"] == size
            ]

            average_size = sum(
                result["database_size_kb"]
                for result in matching
            ) / len(matching)

            print(
                f"{algorithm} | {size} transactions | "
                f"Average database size: {average_size:.3f} KB"
            )

    print(f"\nResults saved to: {RESULTS_FILE}")
    print("\nRepeated storage benchmark completed successfully!")


def save_results(results):

    RESULTS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fieldnames = list(results[0].keys())

    with RESULTS_FILE.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as csv_file:

        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames,
        )

        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
