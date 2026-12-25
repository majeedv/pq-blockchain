"""
Full Bitcoin Dataset Cryptographic Benchmark
Algorithms: ECDSA and ML-DSA-44

Measures:
- Key generation: one keypair per block
- Signing: one signature per transaction
- Verification: one verification per transaction

Uses the same transaction message construction and key lifecycle
as benchmark.bitcoin_replay.replay_bitcoin_block().
"""

import csv
import json
import statistics
import time
from pathlib import Path

import numpy as np
import pandas as pd

from crypto.signer import get_signer, mldsa_mode
from benchmark.bitcoin_replay import validate_bitcoin_dataset


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATASET_PATH = PROJECT_ROOT / "data" / "bitcoin_transactions_10k.csv"

OUTPUT_DIR = (
    PROJECT_ROOT
    / "data"
    / "bitcoin_full_dataset_benchmark_orin"
)

RAW_RESULTS_PATH = OUTPUT_DIR / "raw_measurements.csv"
SUMMARY_PATH = OUTPUT_DIR / "summary.csv"

ALGORITHMS = ("ECDSA", "ML-DSA-44")

PASSES = 5
WARMUP_RUNS = 20

BOOTSTRAP_RUNS = 1000
BOOTSTRAP_BATCH_SIZE = 20

EXPECTED_TRANSACTIONS = 10050


# --------------------------------------------------
# BUILD THE TRANSACTION MESSAGE
# --------------------------------------------------

def build_message(row):
    """
    Reproduce the JSON message used by replay_bitcoin_block().
    """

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


# --------------------------------------------------
# TIMING FUNCTION
# --------------------------------------------------

def measure(operation):
    """Measure one operation in nanoseconds."""

    start = time.perf_counter_ns()
    result = operation()
    elapsed = time.perf_counter_ns() - start

    return result, elapsed


# --------------------------------------------------
# WARM-UP
# --------------------------------------------------

def warm_up(signer, messages):
    """
    Perform exactly 20 warm-up runs for each operation.

    The messages contain:
    (block_number, transaction_hash, message_bytes)
    """

    # Exactly 20 key-generation warm-ups.
    for _ in range(WARMUP_RUNS):
        signer.generate_keypair()

    # Generate a keypair for signing and verification warm-ups.
    public_key, private_key = signer.generate_keypair()

    # Exactly 20 signing and verification warm-ups.
    for i in range(WARMUP_RUNS):

        # Extract message bytes, not the complete tuple.
        message = messages[i % len(messages)][2]

        signature = signer.sign(private_key, message)

        if not signer.verify(public_key, message, signature):
            raise RuntimeError("Warm-up verification failed.")


# --------------------------------------------------
# BOOTSTRAP CONFIDENCE INTERVAL
# --------------------------------------------------

def bootstrap_median_ci(values):
    """
    Calculate a percentile-based 95% bootstrap confidence interval
    for the median.

    Resampling is performed in batches to limit memory usage.
    """

    values = np.asarray(values, dtype=np.float64)

    if len(values) == 0:
        raise ValueError("Cannot calculate CI from empty data.")

    rng = np.random.default_rng(42)
    bootstrap_medians = []

    remaining = BOOTSTRAP_RUNS

    while remaining > 0:

        batch_size = min(BOOTSTRAP_BATCH_SIZE, remaining)

        indices = rng.integers(
            0,
            len(values),
            size=(batch_size, len(values)),
        )

        samples = values[indices]

        medians = np.median(samples, axis=1)

        bootstrap_medians.extend(medians.tolist())

        remaining -= batch_size

    lower = float(np.percentile(bootstrap_medians, 2.5))
    upper = float(np.percentile(bootstrap_medians, 97.5))

    return lower, upper


# --------------------------------------------------
# RUN ONE ALGORITHM
# --------------------------------------------------

def run_algorithm(algorithm, messages, block_numbers, writer):
    """Benchmark one algorithm across the complete dataset."""

    print()
    print("=" * 55)
    print(f"Starting {algorithm}")
    print("=" * 55)

    signer = get_signer(algorithm)

    warm_up(signer, messages)

    print(f"{algorithm}: warm-up completed.")

    for pass_number in range(1, PASSES + 1):

        print(
            f"{algorithm}: starting pass "
            f"{pass_number}/{PASSES}"
        )

        # One keypair per block, matching the replay workflow.
        block_keys = {}

        # Measure key generation once for each unique block.
        for block_number in block_numbers:

            keypair, elapsed = measure(
                signer.generate_keypair
            )

            block_keys[block_number] = keypair

            writer.writerow({
                "algorithm": algorithm,
                "operation": "key_generation",
                "pass_number": pass_number,
                "block_number": block_number,
                "transaction_hash": "",
                "time_ns": elapsed,
            })

        # One signature and one verification per transaction.
        for block_number, transaction_hash, message in messages:

            public_key, private_key = block_keys[block_number]

            signature, sign_time = measure(
                lambda: signer.sign(private_key, message)
            )

            writer.writerow({
                "algorithm": algorithm,
                "operation": "signing",
                "pass_number": pass_number,
                "block_number": block_number,
                "transaction_hash": transaction_hash,
                "time_ns": sign_time,
            })

            verified, verify_time = measure(
                lambda: signer.verify(
                    public_key,
                    message,
                    signature,
                )
            )

            if not verified:
                raise RuntimeError(
                    f"Verification failed for {transaction_hash} "
                    f"using {algorithm}."
                )

            writer.writerow({
                "algorithm": algorithm,
                "operation": "verification",
                "pass_number": pass_number,
                "block_number": block_number,
                "transaction_hash": transaction_hash,
                "time_ns": verify_time,
            })

        print(
            f"{algorithm}: completed pass "
            f"{pass_number}/{PASSES}"
        )


# --------------------------------------------------
# ANALYSE RAW RESULTS
# --------------------------------------------------

def create_summary():
    """Generate descriptive statistics and bootstrap CIs."""

    print()
    print("Generating summary statistics...")

    raw_data = pd.read_csv(RAW_RESULTS_PATH)

    summary_rows = []

    for algorithm in ALGORITHMS:

        for operation in (
            "key_generation",
            "signing",
            "verification",
        ):

            subset = raw_data[
                (raw_data["algorithm"] == algorithm)
                & (raw_data["operation"] == operation)
            ]

            values = subset["time_ns"].dropna().to_numpy()

            if len(values) == 0:
                continue

            ci_lower, ci_upper = bootstrap_median_ci(values)

            summary_rows.append({
                "algorithm": algorithm,
                "operation": operation,
                "measurement_count": len(values),
                "mean_ns": float(np.mean(values)),
                "median_ns": float(np.median(values)),
                "std_dev_ns": float(np.std(values, ddof=1))
                if len(values) > 1 else 0.0,
                "min_ns": float(np.min(values)),
                "max_ns": float(np.max(values)),
                "median_95ci_lower_ns": ci_lower,
                "median_95ci_upper_ns": ci_upper,
            })

    summary_df = pd.DataFrame(summary_rows)

    summary_df.to_csv(SUMMARY_PATH, index=False)

    print()
    print("SUMMARY")
    print(summary_df.to_string(index=False))

    print()
    print(f"Summary saved to: {SUMMARY_PATH}")


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("=" * 60)
    print("FULL BITCOIN DATASET BENCHMARK")
    print("=" * 60)

    # Prevent accidental overwriting of previous results.
    if OUTPUT_DIR.exists():
        raise FileExistsError(
            f"\nOutput folder already exists:\n{OUTPUT_DIR}\n\n"
            "Inspect the folder before running again. "
            "Do not delete previous results automatically."
        )

    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATASET_PATH}"
        )

    # Confirm native ML-DSA-44 mode.
    current_mode = mldsa_mode()

    print(f"ML-DSA-44 mode: {current_mode}")

    if current_mode != "Native liboqs (Hardware/C)":
        raise RuntimeError(
            "Native liboqs mode was not detected. "
            "Stopping to avoid benchmarking the mock implementation."
        )

    # Load and validate dataset.
    dataset = pd.read_csv(DATASET_PATH)

    dataset = validate_bitcoin_dataset(dataset)

    if len(dataset) != EXPECTED_TRANSACTIONS:
        raise ValueError(
            f"Expected {EXPECTED_TRANSACTIONS} transactions, "
            f"but found {len(dataset)}."
        )

    # Build dataset-derived messages.
    messages = [
        (
            int(row["block_number"]),
            str(row["btc_tx_hash"]),
            build_message(row),
        )
        for _, row in dataset.iterrows()
    ]

    block_numbers = sorted(
        dataset["block_number"].astype(int).unique().tolist()
    )

    print(f"Transactions: {len(messages)}")
    print(f"Unique blocks: {len(block_numbers)}")
    print(f"Algorithms: {', '.join(ALGORITHMS)}")
    print(f"Measured passes: {PASSES}")
    print(f"Warm-up runs per operation: {WARMUP_RUNS}")

    # Create a new output folder only after validation.
    OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

    fieldnames = [
        "algorithm",
        "operation",
        "pass_number",
        "block_number",
        "transaction_hash",
        "time_ns",
    ]

    # Exclusive creation prevents overwriting an existing CSV.
    with RAW_RESULTS_PATH.open(
        "x",
        newline="",
        encoding="utf-8",
    ) as csv_file:

        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames,
        )

        writer.writeheader()

        for algorithm in ALGORITHMS:

            run_algorithm(
                algorithm,
                messages,
                block_numbers,
                writer,
            )

            # Ensure completed measurements are flushed to disk.
            csv_file.flush()

    print()
    print("Both algorithms completed successfully.")

    create_summary()

    print()
    print("=" * 60)
    print("BENCHMARK FINISHED")
    print("=" * 60)
    print(f"Raw results: {RAW_RESULTS_PATH}")
    print(f"Summary: {SUMMARY_PATH}")


if __name__ == "__main__":
    main()