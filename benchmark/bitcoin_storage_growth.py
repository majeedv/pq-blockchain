
import csv
import json
import platform
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from chain.blockchain import Blockchain
from chain.storage import BlockchainStorage
from benchmark.bitcoin_replay import validate_bitcoin_dataset
from crypto.signer import get_signer, mldsa_mode


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATASET_PATH = PROJECT_ROOT / "data" / "bitcoin_transactions_10k.csv"

RESULTS_PATH = (
    PROJECT_ROOT
    / "data"
    / "bitcoin_full_dataset_benchmark_orin"
    / "storage_growth.csv"
)

ALGORITHMS = ("ECDSA", "ML-DSA-44")


def build_message(row):
    """Use the same canonical message as the Bitcoin replay workflow."""

    payload = {
        "btc_tx_hash": row["btc_tx_hash"],
        "block_number": int(row["block_number"]),
        "input_count": int(row["input_count"]),
        "output_count": int(row["output_count"]),
        "input_value": float(row["input_value"]),
        "output_value": float(row["output_value"]),
        "fee": float(row["fee"]),
        "raw_tx_bytes": int(row["raw_tx_bytes"]),
    }

    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def run_storage_experiment(dataset, algorithm):
    """Build, store, reload and validate a dataset-backed blockchain."""

    print(f"\nStarting storage experiment: {algorithm}")

    signer = get_signer(algorithm)

    # Use a fresh temporary SQLite database for each algorithm.
    with tempfile.TemporaryDirectory() as temp_folder:

        database_path = Path(temp_folder) / "blockchain.db"
        storage = BlockchainStorage(database_path)

        # Automatically creates and stores the genesis block.
        blockchain = Blockchain(storage=storage)

        total_signature_bytes = 0
        total_public_key_bytes = 0
        signature_sizes = []
        public_key_sizes = []

        transaction_count = 0
        source_blocks = 0

        grouped = dataset.groupby("block_number", sort=True)

        for block_number, block_rows in grouped:

            # Match the dashboard: one keypair per source block.
            public_key, private_key = signer.generate_keypair()

            ledger_transactions = []

            for _, row in block_rows.iterrows():

                message = build_message(row)

                signature = signer.sign(private_key, message)

                if not signer.verify(public_key, message, signature):
                    raise RuntimeError(
                        f"Signature verification failed for "
                        f"{row['btc_tx_hash']} using {algorithm}"
                    )

                public_key_hex = public_key.hex()
                signature_hex = signature.hex()

                # Match the transaction metadata used in app/backend.py.
                ledger_transaction = {
                    "sender": "Bitcoin_Dataset",
                    "receiver": "Blockchain_Ledger",
                    "amount": float(row["output_value"]),
                    "nonce": transaction_count + 1,
                    "timestamp": str(int(row["block_timestamp_unix"])),
                    "algorithm": algorithm,
                    "public_key": public_key_hex,
                    "signature": signature_hex,
                    "source": "Bitcoin Dataset",
                    "btc_tx_hash": row["btc_tx_hash"],
                    "source_block_number": int(block_number),
                    "input_count": int(row["input_count"]),
                    "output_count": int(row["output_count"]),
                    "input_value": float(row["input_value"]),
                    "output_value": float(row["output_value"]),
                    "fee": float(row["fee"]),
                    "raw_tx_bytes": int(row["raw_tx_bytes"]),
                    "signature_count": int(row["input_count"]),
                    "estimated_signature_overhead_bytes": (
                        int(row["input_count"])
                        * (len(signature) + len(public_key))
                    ),
                }

                ledger_transactions.append(ledger_transaction)

                total_signature_bytes += len(signature)
                total_public_key_bytes += len(public_key)

                signature_sizes.append(len(signature))
                public_key_sizes.append(len(public_key))

                transaction_count += 1

            # One local blockchain block per original Bitcoin block.
            blockchain.add_block(ledger_transactions)

            source_blocks += 1

            print(
                f"{algorithm}: processed source block "
                f"{block_number} ({transaction_count} transactions)"
            )

        # Check the in-memory chain.
        if not blockchain.is_chain_valid():
            raise RuntimeError("In-memory blockchain validation failed.")

        # Reload from SQLite and validate the restored chain.
        loaded_chain = storage.load_chain()

        restored_blockchain = Blockchain()
        restored_blockchain.chain = loaded_chain

        chain_valid = restored_blockchain.is_chain_valid()

        if not chain_valid:
            raise RuntimeError("Reloaded blockchain validation failed.")

        database_size_bytes = storage.get_database_size_bytes()

        result = {
            "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
            "algorithm": algorithm,
            "transaction_count": transaction_count,
            "source_block_count": source_blocks,
            "block_count_including_genesis": len(loaded_chain),
            "database_size_bytes": database_size_bytes,
            "database_size_kb": round(database_size_bytes / 1024, 3),
            "database_size_mb": round(
                database_size_bytes / (1024 * 1024), 3
            ),
            "mean_signature_bytes": round(
                sum(signature_sizes) / len(signature_sizes), 3
            ),
            "mean_public_key_bytes": round(
                sum(public_key_sizes) / len(public_key_sizes), 3
            ),
            "total_signature_bytes": total_signature_bytes,
            "total_public_key_bytes": total_public_key_bytes,
            "python_version": platform.python_version(),
            "operating_system": platform.platform(),
            "mldsa_mode": mldsa_mode(),
            "chain_valid": chain_valid,
        }

        print(
            f"{algorithm}: {transaction_count} transactions, "
            f"{database_size_bytes} database bytes, "
            f"valid={chain_valid}"
        )

        return result


def main():

    print("Loading Bitcoin dataset...")

    dataset = pd.read_csv(DATASET_PATH)

    validate_bitcoin_dataset(dataset)

    if len(dataset) != 10050:
        raise ValueError(
            f"Expected 10050 transactions, found {len(dataset)}."
        )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)

    if RESULTS_PATH.exists():
        raise FileExistsError(
            f"{RESULTS_PATH} already exists. "
            "Move or rename it before running again."
        )

    results = []

    for algorithm in ALGORITHMS:
        results.append(
            run_storage_experiment(dataset, algorithm)
        )

    fieldnames = list(results[0].keys())

    # Exclusive creation prevents accidental overwriting.
    with RESULTS_PATH.open(
        "x", newline="", encoding="utf-8"
    ) as csv_file:

        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(results)

    print("\nStorage experiment completed.")
    print(f"Results saved to: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
