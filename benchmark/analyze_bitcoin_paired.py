
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon


# --------------------------------------------------
# Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "bitcoin_full_dataset_benchmark_orin"
    / "raw_measurements.csv"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "bitcoin_full_dataset_benchmark_orin"
    / "paired_statistical_summary.csv"
)

ALGORITHMS = ["ECDSA", "ML-DSA-44"]
OPERATIONS = ["key_generation", "signing", "verification"]

BOOTSTRAP_RUNS = 10000
RANDOM_SEED = 42


# --------------------------------------------------
# Bootstrap confidence interval
# --------------------------------------------------

def bootstrap_median_ci(values, rng):
    values = np.asarray(values, dtype=float)

    bootstrap_medians = np.empty(BOOTSTRAP_RUNS)

    for i in range(BOOTSTRAP_RUNS):
        sample = rng.choice(values, size=len(values), replace=True)
        bootstrap_medians[i] = np.median(sample)

    lower, upper = np.percentile(
        bootstrap_medians, [2.5, 97.5]
    )

    return lower, upper


# --------------------------------------------------
# Main paired analysis
# --------------------------------------------------

def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    required_columns = {
        "algorithm",
        "operation",
        "pass_number",
        "block_number",
        "transaction_hash",
        "time_ns",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    df = df[
        df["algorithm"].isin(ALGORITHMS)
        & df["operation"].isin(OPERATIONS)
    ].copy()

    if df["time_ns"].isna().any() or (df["time_ns"] <= 0).any():
        raise ValueError("Invalid execution-time measurements found.")

    rng = np.random.default_rng(RANDOM_SEED)
    results = []

    for operation in OPERATIONS:

        operation_data = df[
            df["operation"] == operation
        ].copy()

        # First calculate the median for each algorithm
        # within each Bitcoin block, across all five passes.
        block_medians = (
            operation_data
            .groupby(["block_number", "algorithm"])["time_ns"]
            .median()
            .unstack("algorithm")
        )

        # Keep only blocks measured by both algorithms.
        paired = block_medians.dropna(
            subset=ALGORITHMS
        ).copy()

        if len(paired) < 2:
            raise ValueError(
                f"Not enough paired blocks for {operation}."
            )

        ecdsa = paired["ECDSA"].to_numpy(dtype=float)
        mldsa = paired["ML-DSA-44"].to_numpy(dtype=float)

        # Positive values mean ML-DSA-44 was faster.
        differences = ecdsa - mldsa

        # Paired speedup for each block.
        speedups = ecdsa / mldsa

        # Paired Wilcoxon signed-rank test.
        test = wilcoxon(
            ecdsa,
            mldsa,
            alternative="two-sided",
            method="auto",
        )

        # Bootstrap confidence intervals by resampling blocks.
        difference_ci = bootstrap_median_ci(
            differences, rng
        )

        speedup_ci = bootstrap_median_ci(
            speedups, rng
        )

        results.append({
            "operation": operation,
            "paired_block_count": len(paired),

            "ecdsa_median_ns": float(np.median(ecdsa)),
            "mldsa44_median_ns": float(np.median(mldsa)),

            "median_paired_difference_ns": float(
                np.median(differences)
            ),
            "difference_95ci_lower_ns": float(
                difference_ci[0]
            ),
            "difference_95ci_upper_ns": float(
                difference_ci[1]
            ),

            "median_paired_speedup": float(
                np.median(speedups)
            ),
            "speedup_95ci_lower": float(speedup_ci[0]),
            "speedup_95ci_upper": float(speedup_ci[1]),

            "wilcoxon_statistic": float(test.statistic),
            "wilcoxon_p_value": float(test.pvalue),
        })

    summary = pd.DataFrame(results)

    # Exclusive creation prevents accidental overwriting.
    with OUTPUT_FILE.open("x", newline="") as file:
        summary.to_csv(file, index=False)

    print("\nPAIRED STATISTICAL ANALYSIS")
    print(summary.to_string(index=False))
    print(f"\nSaved results to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
