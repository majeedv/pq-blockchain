
import csv
import os
import platform
import random
import statistics
import time
import uuid

import oqs
import cryptography

from crypto.signer import get_signer
from data.bitcoin_loader import (
    load_bitcoin_transactions,
    load_transaction_messages,
)


# Algorithms to compare
ALGORITHMS = ["ECDSA", "ML-DSA-44"]

# Benchmark settings
WARMUP_RUNS = 20
KEYGEN_RUNS = 1000
BENCHMARK_SESSIONS = 5

# Reproducible algorithm-order randomisation
random.seed(42)

# Separate output file: original results remain untouched
RESULTS_FOLDER = "data"
RESULTS_FILE = os.path.join(
    RESULTS_FOLDER,
    "bitcoin_benchmark_results_repeated.csv"
)


def benchmark_algorithm(
    algorithm,
    messages,
    transaction_hashes,
    session_id,
):
    print(f"\nBenchmarking {algorithm}...")

    signer = get_signer(algorithm)
    measurements = []

    keygen_times = []
    signing_times = []
    verification_times = []

    # 1. KEY GENERATION
    print("Measuring key generation...")

    for run in range(WARMUP_RUNS + KEYGEN_RUNS):

        start = time.perf_counter_ns()
        public_key, private_key = signer.generate_keypair()
        elapsed = time.perf_counter_ns() - start

        if run >= WARMUP_RUNS:
            keygen_times.append(elapsed)

            measurements.append({
                "session_id": session_id,
                "algorithm": algorithm,
                "operation": "keygen",
                "run_id": run - WARMUP_RUNS + 1,
                "transaction_hash": "",
                "time_ns": elapsed,
                "pub_key_bytes": len(public_key),
                "priv_key_bytes": len(private_key),
                "sig_bytes": 0,
            })

    # 2. GENERATE SIMULATED WALLET KEYS
    public_key, private_key = signer.generate_keypair()

    # Warm-up signing and verification
    for message in messages[:WARMUP_RUNS]:
        signature = signer.sign(private_key, message)

        if not signer.verify(public_key, message, signature):
            raise RuntimeError(
                f"Warm-up verification failed: {algorithm}"
            )

    # 3. SIGNING
    signatures = []

    print(f"Signing {len(messages)} Bitcoin transactions...")

    for index, message in enumerate(messages, start=1):

        start = time.perf_counter_ns()
        signature = signer.sign(private_key, message)
        elapsed = time.perf_counter_ns() - start

        signing_times.append(elapsed)
        signatures.append(signature)

        measurements.append({
            "session_id": session_id,
            "algorithm": algorithm,
            "operation": "signing",
            "run_id": index,
            "transaction_hash": transaction_hashes[index - 1],
            "time_ns": elapsed,
            "pub_key_bytes": len(public_key),
            "priv_key_bytes": len(private_key),
            "sig_bytes": len(signature),
        })

    # 4. VERIFICATION
    print(f"Verifying {len(messages)} signatures...")

    for index, (message, signature) in enumerate(
        zip(messages, signatures),
        start=1,
    ):

        start = time.perf_counter_ns()

        valid = signer.verify(
            public_key,
            message,
            signature,
        )

        elapsed = time.perf_counter_ns() - start

        if not valid:
            raise RuntimeError(
                f"Signature verification failed: "
                f"{algorithm}, transaction {index}"
            )

        verification_times.append(elapsed)

        measurements.append({
            "session_id": session_id,
            "algorithm": algorithm,
            "operation": "verification",
            "run_id": index,
            "transaction_hash": transaction_hashes[index - 1],
            "time_ns": elapsed,
            "pub_key_bytes": len(public_key),
            "priv_key_bytes": len(private_key),
            "sig_bytes": len(signature),
        })

    return {
        "session_id": session_id,
        "algorithm": algorithm,
        "measurements": measurements,
        "keygen_times": keygen_times,
        "signing_times": signing_times,
        "verification_times": verification_times,
        "public_key_bytes": len(public_key),
        "private_key_bytes": len(private_key),
        "signature_bytes": len(signatures[0]),
    }


def save_results(results):

    os.makedirs(RESULTS_FOLDER, exist_ok=True)

    fieldnames = [
        "session_id",
        "algorithm",
        "operation",
        "run_id",
        "transaction_hash",
        "time_ns",
        "pub_key_bytes",
        "priv_key_bytes",
        "sig_bytes",
        "machine",
        "library_version",
    ]

    with open(
        RESULTS_FILE,
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )

        writer.writeheader()

        for result in results:

            algorithm = result["algorithm"]

            if algorithm == "ML-DSA-44":
                library_version = oqs.oqs_python_version()
            else:
                library_version = cryptography.__version__

            for measurement in result["measurements"]:
                writer.writerow({
                    **measurement,
                    "machine": platform.platform(),
                    "library_version": library_version,
                })

    print(f"\nResults saved to: {RESULTS_FILE}")


def print_summary(results):

    print("\n========== BENCHMARK SUMMARY ==========")

    for result in results:

        print(f"\nSession: {result['session_id']}")
        print(f"Algorithm: {result['algorithm']}")

        for operation in [
            "keygen",
            "signing",
            "verification",
        ]:

            values = result[f"{operation}_times"]

            print(f"\n{operation}:")
            print("  Measurements:", len(values))
            print("  Median:", statistics.median(values), "ns")
            print(
                "  Mean:",
                round(statistics.mean(values), 2),
                "ns",
            )

        print("\n  Public key:", result["public_key_bytes"], "bytes")
        print("  Private key:", result["private_key_bytes"], "bytes")
        print("  Signature:", result["signature_bytes"], "bytes")


def main():

    print("ECDSA vs ML-DSA-44")
    print("BITCOIN TRANSACTION WORKLOAD")
    print(f"Independent sessions: {BENCHMARK_SESSIONS}")

    transactions = load_bitcoin_transactions()
    messages = load_transaction_messages()

    transaction_hashes = transactions["btc_tx_hash"].tolist()

    if len(messages) != len(transaction_hashes):
        raise RuntimeError(
            "Transaction messages and hashes do not match."
        )

    print("Transactions loaded:", len(messages))
    print("Key generation runs per algorithm:", KEYGEN_RUNS)
    print("Warm-up runs:", WARMUP_RUNS)

    all_results = []

    for session_number in range(1, BENCHMARK_SESSIONS + 1):

        session_id = (
            f"session_{session_number}_"
            f"{uuid.uuid4().hex[:8]}"
        )

        print("\n" + "=" * 60)
        print(f"STARTING SESSION {session_number}/{BENCHMARK_SESSIONS}")
        print("Session ID:", session_id)
        print("=" * 60)

        session_algorithms = ALGORITHMS.copy()
        random.shuffle(session_algorithms)

        print("Algorithm order:", session_algorithms)

        for algorithm in session_algorithms:

            result = benchmark_algorithm(
                algorithm,
                messages,
                transaction_hashes,
                session_id,
            )

            all_results.append(result)

        # Save after every completed session.
        # This protects completed sessions if a later session fails.
        save_results(all_results)

        print(f"\nSession {session_number} completed.")

    print_summary(all_results)

    print("\nAll benchmark sessions completed successfully!")


if __name__ == "__main__":
    main()
