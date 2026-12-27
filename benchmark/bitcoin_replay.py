"""Bitcoin dataset workload and post-quantum transaction overhead estimates."""

import math
import statistics
import time

import pandas as pd

from crypto.signer import MLDSA_PUBLIC_KEY_BYTES, MLDSA_SIGNATURE_BYTES, get_signer

BITCOIN_REQUIRED_COLUMNS = (
    "btc_tx_hash",
    "block_number",
    "block_timestamp_unix",
    "input_count",
    "output_count",
    "input_value",
    "output_value",
    "fee",
    "raw_tx_bytes",
)

INTEGER_COLUMNS = (
    "block_number",
    "block_timestamp_unix",
    "input_count",
    "output_count",
    "raw_tx_bytes",
)

SIGNATURE_SIZES = {
    "ECDSA": (72, 33),
    "ML-DSA-44": (MLDSA_SIGNATURE_BYTES, MLDSA_PUBLIC_KEY_BYTES),
}

BLOCK_SIZE_LIMIT_BYTES = 1_000_000
BLOCK_WEIGHT_LIMIT = 4_000_000
WEIGHT_UNITS_PER_BYTE = 4
LATENCY_SAMPLE_COUNT = 3


def validate_bitcoin_dataset(dataset: pd.DataFrame, source: str = "CSV") -> pd.DataFrame:
    """Validate and normalize the common dataset schema used by file and upload loaders."""
    missing = [column for column in BITCOIN_REQUIRED_COLUMNS if column not in dataset.columns]
    if missing:
        raise ValueError(f"{source} is missing required columns: {', '.join(missing)}.")
    if dataset.empty:
        raise ValueError(f"{source} contains no Bitcoin transactions.")

    normalized = dataset.loc[:, list(BITCOIN_REQUIRED_COLUMNS)].copy()
    hashes = normalized["btc_tx_hash"].astype("string").str.strip()
    if hashes.isna().any() or hashes.eq("").any():
        rows = (hashes.isna() | hashes.eq("")).to_numpy().nonzero()[0][:5] + 2
        raise ValueError(
            f"{source} has an empty btc_tx_hash at CSV row(s): "
            f"{', '.join(map(str, rows))}."
        )
    normalized["btc_tx_hash"] = hashes.astype(str)

    numeric_columns = (
        "block_number",
        "block_timestamp_unix",
        "input_count",
        "output_count",
        "input_value",
        "output_value",
        "fee",
        "raw_tx_bytes",
    )
    for column in numeric_columns:
        values = pd.to_numeric(normalized[column], errors="coerce")
        invalid = values.isna() | ~values.map(math.isfinite)
        if invalid.any():
            rows = invalid.to_numpy().nonzero()[0][:5] + 2
            raise ValueError(
                f"{source} has missing or non-numeric {column} value(s) at "
                f"CSV row(s): {', '.join(map(str, rows))}."
            )
        if (values < 0).any():
            raise ValueError(f"{source} contains a negative {column} value.")
        if column in INTEGER_COLUMNS and (values % 1 != 0).any():
            raise ValueError(f"{source} contains a non-integer {column} value.")
        normalized[column] = values.astype("int64" if column in INTEGER_COLUMNS else "float64")

    if (normalized["input_count"] < 1).any():
        raise ValueError(f"{source} input_count must be at least 1.")
    if (normalized["raw_tx_bytes"] < 1).any():
        raise ValueError(f"{source} raw_tx_bytes must be at least 1.")
    return normalized


def transaction_size_overhead(input_count: int, algorithm: str) -> int:
    """Return modeled public-key plus signature bytes for a Bitcoin transaction."""
    if algorithm not in SIGNATURE_SIZES:
        raise ValueError(f"Unknown signature algorithm: {algorithm}.")
    if isinstance(input_count, bool) or int(input_count) != input_count or input_count < 1:
        raise ValueError("input_count must be a positive integer.")
    signature_bytes, public_key_bytes = SIGNATURE_SIZES[algorithm]
    return int(input_count) * (signature_bytes + public_key_bytes)


def _measure_signer(algorithm: str) -> dict:
    """Measure a few operations, then use their means to estimate full-batch latency."""
    signer = get_signer(algorithm)
    samples = {"keygen": [], "sign": [], "verify": []}
    for _ in range(LATENCY_SAMPLE_COUNT):
        started = time.perf_counter_ns()
        public_key, private_key = signer.generate_keypair()
        samples["keygen"].append((time.perf_counter_ns() - started) / 1_000_000)

        message = b"Bitcoin dataset benchmark transaction"
        started = time.perf_counter_ns()
        signature = signer.sign(private_key, message)
        samples["sign"].append((time.perf_counter_ns() - started) / 1_000_000)

        started = time.perf_counter_ns()
        verified = signer.verify(public_key, message, signature)
        samples["verify"].append((time.perf_counter_ns() - started) / 1_000_000)
        if not verified:
            raise RuntimeError(f"{algorithm} benchmark signature verification failed.")

    return {
        "mode": getattr(signer, "mode", "Native ECDSA"),
        "keygen_ms_per_input": statistics.mean(samples["keygen"]),
        "sign_ms_per_input": statistics.mean(samples["sign"]),
        "verify_ms_per_input": statistics.mean(samples["verify"]),
        "sample_count": LATENCY_SAMPLE_COUNT,
    }


def _block_capacity(average_transaction_bytes: float) -> int:
    if average_transaction_bytes <= 0:
        return 0
    by_size = math.floor(BLOCK_SIZE_LIMIT_BYTES / average_transaction_bytes)
    by_weight = math.floor(
        BLOCK_WEIGHT_LIMIT / (average_transaction_bytes * WEIGHT_UNITS_PER_BYTE)
    )
    return max(0, min(by_size, by_weight))


def benchmark_bitcoin_dataset(
    dataset: pd.DataFrame,
    batch_size: int | None = 100,
    block_number: int | None = None,
    signing_algorithm: str = "ECDSA",
) -> dict:
    """Replay a selected dataset batch and compare baseline, ECDSA, and ML-DSA-44 sizes."""
    if signing_algorithm not in SIGNATURE_SIZES:
        raise ValueError(f"Unknown signature algorithm: {signing_algorithm}.")

    source = validate_bitcoin_dataset(dataset, "Bitcoin dataset")
    if block_number is not None:
        transactions = source[source["block_number"] == int(block_number)].copy()
        if transactions.empty:
            raise ValueError(f"No Bitcoin transactions found for block {block_number}.")
    else:
        if batch_size is None:
            transactions = source.copy()
        elif isinstance(batch_size, bool) or int(batch_size) != batch_size or batch_size < 1:
            raise ValueError("batch_size must be a positive integer or None.")
        else:
            transactions = source.head(int(batch_size)).copy()

    transactions = transactions.reset_index(drop=True)
    transactions["baseline_bytes"] = transactions["raw_tx_bytes"]
    for algorithm, prefix in (("ECDSA", "ecdsa"), ("ML-DSA-44", "mldsa")):
        signature_bytes, public_key_bytes = SIGNATURE_SIZES[algorithm]
        transactions[f"{prefix}_signature_overhead_bytes"] = (
            transactions["input_count"] * (signature_bytes + public_key_bytes)
        )
        transactions[f"{prefix}_total_bytes"] = (
            transactions["baseline_bytes"]
            + transactions[f"{prefix}_signature_overhead_bytes"]
        )
        transactions[f"{prefix}_bloat_pct"] = (
            transactions[f"{prefix}_signature_overhead_bytes"]
            / transactions["baseline_bytes"]
            * 100
        )
        transactions[f"{prefix}_fee_per_byte"] = (
            transactions["fee"] / transactions[f"{prefix}_total_bytes"]
        )

    transactions["baseline_fee_per_byte"] = (
        transactions["fee"] / transactions["baseline_bytes"]
    )
    transactions["mldsa_fee_density_drop_pct_vs_ecdsa"] = 0.0
    positive_ecdsa_density = transactions["ecdsa_fee_per_byte"] > 0
    transactions.loc[positive_ecdsa_density, "mldsa_fee_density_drop_pct_vs_ecdsa"] = (
        (
            transactions.loc[positive_ecdsa_density, "ecdsa_fee_per_byte"]
            - transactions.loc[positive_ecdsa_density, "mldsa_fee_per_byte"]
        )
        / transactions.loc[positive_ecdsa_density, "ecdsa_fee_per_byte"]
        * 100
    )

    total_inputs = int(transactions["input_count"].sum())
    latency_profile = _measure_signer(signing_algorithm)
    latency_profile["algorithm"] = signing_algorithm
    latency_profile["total_input_signatures"] = total_inputs
    latency_profile["estimated_keygen_ms"] = (
        latency_profile["keygen_ms_per_input"] * total_inputs
    )
    latency_profile["estimated_sign_ms"] = (
        latency_profile["sign_ms_per_input"] * total_inputs
    )
    latency_profile["estimated_verify_ms"] = (
        latency_profile["verify_ms_per_input"] * total_inputs
    )

    transactions["cumulative_input_count"] = transactions["input_count"].cumsum()
    for operation in ("keygen", "sign", "verify"):
        transactions[f"cumulative_{operation}_ms"] = (
            transactions["cumulative_input_count"]
            * latency_profile[f"{operation}_ms_per_input"]
        )
    latency_curve = transactions[
        [
            "cumulative_input_count",
            "cumulative_keygen_ms",
            "cumulative_sign_ms",
            "cumulative_verify_ms",
        ]
    ].copy()

    blocks = (
        transactions.groupby("block_number", as_index=False)
        .agg(
            transaction_count=("btc_tx_hash", "size"),
            total_inputs=("input_count", "sum"),
            baseline_bytes=("baseline_bytes", "sum"),
            ecdsa_total_bytes=("ecdsa_total_bytes", "sum"),
            mldsa_total_bytes=("mldsa_total_bytes", "sum"),
            fee=("fee", "sum"),
        )
        .sort_values("block_number")
        .reset_index(drop=True)
    )
    for prefix in ("ecdsa", "mldsa"):
        blocks[f"{prefix}_bloat_pct"] = (
            (blocks[f"{prefix}_total_bytes"] - blocks["baseline_bytes"])
            / blocks["baseline_bytes"]
            * 100
        )
        blocks[f"{prefix}_fee_per_byte"] = blocks["fee"] / blocks[f"{prefix}_total_bytes"]
    blocks["baseline_fee_per_byte"] = blocks["fee"] / blocks["baseline_bytes"]

    count = len(transactions)
    baseline_bytes = int(transactions["baseline_bytes"].sum())
    ecdsa_bytes = int(transactions["ecdsa_total_bytes"].sum())
    mldsa_bytes = int(transactions["mldsa_total_bytes"].sum())
    total_fees = float(transactions["fee"].sum())
    average_bytes = {
        "baseline": baseline_bytes / count,
        "ecdsa": ecdsa_bytes / count,
        "mldsa": mldsa_bytes / count,
    }
    aggregate_fee_density = {
        "baseline": total_fees / baseline_bytes,
        "ecdsa": total_fees / ecdsa_bytes,
        "mldsa": total_fees / mldsa_bytes,
    }
    summary = {
        "transaction_count": count,
        "unique_blocks": int(transactions["block_number"].nunique()),
        "total_inputs": total_inputs,
        "total_fees": total_fees,
        "baseline_bytes": baseline_bytes,
        "ecdsa_bytes": ecdsa_bytes,
        "mldsa_bytes": mldsa_bytes,
        "ecdsa_overhead_bytes": ecdsa_bytes - baseline_bytes,
        "mldsa_overhead_bytes": mldsa_bytes - baseline_bytes,
        "ecdsa_bloat_pct": (ecdsa_bytes - baseline_bytes) / baseline_bytes * 100,
        "mldsa_bloat_pct": (mldsa_bytes - baseline_bytes) / baseline_bytes * 100,
        "baseline_fee_per_byte": aggregate_fee_density["baseline"],
        "ecdsa_fee_per_byte": aggregate_fee_density["ecdsa"],
        "mldsa_fee_per_byte": aggregate_fee_density["mldsa"],
        "mldsa_fee_density_drop_pct_vs_ecdsa": (
            (aggregate_fee_density["ecdsa"] - aggregate_fee_density["mldsa"])
            / aggregate_fee_density["ecdsa"]
            * 100
            if aggregate_fee_density["ecdsa"]
            else 0
        ),
        "block_capacity_transactions": {
            scenario: _block_capacity(average)
            for scenario, average in average_bytes.items()
        },
        "block_capacity_reduction_pct": {
            scenario: (
                (1 - _block_capacity(average_bytes[scenario]) / _block_capacity(average_bytes["baseline"]))
                * 100
                if _block_capacity(average_bytes["baseline"])
                else 0
            )
            for scenario in ("ecdsa", "mldsa")
        },
        "block_size_limit_bytes": BLOCK_SIZE_LIMIT_BYTES,
        "block_weight_limit": BLOCK_WEIGHT_LIMIT,
        "weight_units_per_byte_assumption": WEIGHT_UNITS_PER_BYTE,
        "latency": latency_profile,
    }
    return {
        "transactions": transactions,
        "blocks": blocks,
        "latency_curve": latency_curve,
        "summary": summary,
    }


def build_workload_summary_report(
    benchmark: dict,
    dataset_source: str,
    batch_size: int | None,
    dataset_size: int,
    block_number: int | None,
    signing_algorithm: str,
    mldsa_signer_mode: str,
) -> dict:
    """Build the JSON-safe report for the current workload selection."""
    summary = benchmark["summary"]
    selected_signer_mode = (
        mldsa_signer_mode
        if signing_algorithm == "ML-DSA-44"
        else summary["latency"]["mode"]
    )
    return {
        "parameters": {
            "dataset_source": dataset_source,
            "selection": (
                "complete_block"
                if block_number is not None
                else "all_rows"
                if batch_size == dataset_size
                else "batch"
            ),
            "batch_size": batch_size,
            "dataset_size": dataset_size,
            "block_number": block_number,
            "signing_algorithm": signing_algorithm,
            "signer_mode": mldsa_signer_mode,
            "selected_signer_mode": selected_signer_mode,
            "mldsa_signer_mode": mldsa_signer_mode,
        },
        "aggregate": {
            key: summary[key]
            for key in (
                "transaction_count",
                "unique_blocks",
                "total_inputs",
                "total_fees",
                "baseline_bytes",
                "ecdsa_bytes",
                "mldsa_bytes",
                "ecdsa_overhead_bytes",
                "mldsa_overhead_bytes",
                "ecdsa_bloat_pct",
                "mldsa_bloat_pct",
            )
        },
        "latency": summary["latency"],
        "fee_density": {
            "unit": "dataset fee units per byte",
            "baseline": summary["baseline_fee_per_byte"],
            "ecdsa": summary["ecdsa_fee_per_byte"],
            "mldsa44": summary["mldsa_fee_per_byte"],
            "mldsa44_drop_pct_vs_ecdsa": summary[
                "mldsa_fee_density_drop_pct_vs_ecdsa"
            ],
        },
        "block_capacity": {
            "estimated_transactions_per_block": summary[
                "block_capacity_transactions"
            ],
            "reduction_pct_vs_baseline": summary[
                "block_capacity_reduction_pct"
            ],
            "size_limit_bytes": summary["block_size_limit_bytes"],
            "weight_limit": summary["block_weight_limit"],
            "weight_units_per_modeled_byte": summary[
                "weight_units_per_byte_assumption"
            ],
        },
    }


def build_per_block_comparison(blocks: pd.DataFrame) -> pd.DataFrame:
    """Return the stable CSV export schema for the per-block comparison."""
    return (
        blocks.rename(
            columns={
                "transaction_count": "tx_count",
                "ecdsa_total_bytes": "ecdsa_bytes",
                "mldsa_total_bytes": "mldsa44_bytes",
                "baseline_fee_per_byte": "fee_density_baseline",
                "mldsa_fee_per_byte": "fee_density_mldsa44",
            }
        )[
            [
                "block_number",
                "tx_count",
                "total_inputs",
                "baseline_bytes",
                "ecdsa_bytes",
                "mldsa44_bytes",
                "fee_density_baseline",
                "fee_density_mldsa44",
            ]
        ]
        .copy()
    )
