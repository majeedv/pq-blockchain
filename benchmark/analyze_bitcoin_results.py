
import pandas as pd
import numpy as np
from scipy.stats import mannwhitneyu

CSV_FILE = "data/bitcoin_full_dataset_benchmark_orin/raw_measurements.csv"
OUTPUT_FILE = "data/bitcoin_full_dataset_benchmark_orin/statistical_summary.csv"

BOOTSTRAP_RUNS = 10000
RANDOM_SEED = 42


def bootstrap_median_ci(values):
    rng = np.random.default_rng(RANDOM_SEED)
    values = np.asarray(values)

    medians = [
        np.median(rng.choice(values, size=len(values), replace=True))
        for _ in range(BOOTSTRAP_RUNS)
    ]

    lower, upper = np.percentile(medians, [2.5, 97.5])
    return lower, upper


def main():
    df = pd.read_csv(CSV_FILE)

    algorithms = ["ECDSA", "ML-DSA-44"]
    operations = ["key_generation", "signing", "verification"]

    summary_rows = []

    print("\n======= BITCOIN DATASET STATISTICAL ANALYSIS =======")

    for operation in operations:
        print(f"\nOperation: {operation}")

        ecdsa = df[
            (df["algorithm"] == "ECDSA") &
            (df["operation"] == operation)
        ]["time_ns"].dropna()

        mldsa = df[
            (df["algorithm"] == "ML-DSA-44") &
            (df["operation"] == operation)
        ]["time_ns"].dropna()

        if ecdsa.empty or mldsa.empty:
            raise ValueError(f"Missing measurements for {operation}")

        test = mannwhitneyu(
            ecdsa,
            mldsa,
            alternative="two-sided"
        )

        ecdsa_median = ecdsa.median()
        mldsa_median = mldsa.median()

        speedup = ecdsa_median / mldsa_median

        for name, values in [
            ("ECDSA", ecdsa),
            ("ML-DSA-44", mldsa)
        ]:
            lower, upper = bootstrap_median_ci(values)

            row = {
                "algorithm": name,
                "operation": operation,
                "measurement_count": len(values),
                "mean_ns": values.mean(),
                "median_ns": values.median(),
                "std_dev_ns": values.std(),
                "min_ns": values.min(),
                "max_ns": values.max(),
                "median_95ci_lower_ns": lower,
                "median_95ci_upper_ns": upper,
                "mann_whitney_u": test.statistic,
                "p_value": test.pvalue,
                "speedup_vs_ecdsa": (
                    1.0 if name == "ECDSA" else speedup
                )
            }

            summary_rows.append(row)

            print(f"\n{name}")
            print("Measurements:", len(values))
            print("Mean:", values.mean(), "ns")
            print("Median:", values.median(), "ns")
            print("Standard deviation:", values.std(), "ns")
            print("Minimum:", values.min(), "ns")
            print("Maximum:", values.max(), "ns")
            print("95% Bootstrap CI:", lower, "-", upper, "ns")

        print("\nMann-Whitney U:", test.statistic)
        print("P-value:", test.pvalue)
        print(f"Median speedup: {speedup:.2f}x")

        if test.pvalue < 0.05:
            print("Result: Statistically significant difference")
        else:
            print("Result: No statistically significant difference")

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(OUTPUT_FILE, index=False)

    print("\nSummary saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
