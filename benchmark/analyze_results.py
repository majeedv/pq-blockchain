
import csv
import random
import statistics
from collections import defaultdict
from pathlib import Path

from scipy.stats import wilcoxon


PROJECT_FOLDER = Path(__file__).resolve().parent.parent

CSV_FILE = (
    PROJECT_FOLDER
    / "data"
    / "bitcoin_benchmark_results_repeated.csv"
)

BOOTSTRAP_SAMPLES = 10000
CONFIDENCE_LEVEL = 0.95
SIGNIFICANCE_LEVEL = 0.05
RANDOM_SEED = 42


def load_results():
    """Load and validate repeated benchmark measurements."""

    if not CSV_FILE.exists():
        raise FileNotFoundError(
            f"Benchmark results not found: {CSV_FILE}"
        )

    results = defaultdict(list)

    with CSV_FILE.open(
        newline="",
        encoding="utf-8",
    ) as file:

        reader = csv.DictReader(file)

        required_columns = {
            "session_id",
            "algorithm",
            "operation",
            "time_ns",
        }

        if not required_columns.issubset(
            reader.fieldnames or []
        ):
            raise ValueError(
                "Benchmark CSV is missing required columns."
            )

        for row in reader:

            session_id = row["session_id"]
            algorithm = row["algorithm"]
            operation = row["operation"]

            if not session_id:
                raise ValueError("Missing session ID.")

            elapsed = float(row["time_ns"])

            if elapsed <= 0:
                raise ValueError(
                    "Execution times must be positive."
                )

            results[
                (session_id, algorithm, operation)
            ].append(elapsed)

    if not results:
        raise ValueError("Benchmark results are empty.")

    return results


def calculate_session_medians(results, operation):
    """Calculate one median per algorithm per session."""

    session_results = defaultdict(dict)

    for (session_id, algorithm, measured_operation), values in results.items():

        if measured_operation != operation:
            continue

        session_results[session_id][algorithm] = (
            statistics.median(values)
        )

    return session_results


def bootstrap_paired_difference(
    ecdsa_values,
    mldsa_values,
):
    """Bootstrap the paired median difference across sessions."""

    rng = random.Random(RANDOM_SEED)

    differences = [
        mldsa - ecdsa
        for ecdsa, mldsa in zip(
            ecdsa_values,
            mldsa_values,
        )
    ]

    if len(differences) < 2:
        return None

    bootstrap_means = []

    for _ in range(BOOTSTRAP_SAMPLES):

        sample = rng.choices(
            differences,
            k=len(differences),
        )

        bootstrap_means.append(
            statistics.mean(sample)
        )

    bootstrap_means.sort()

    alpha = 1 - CONFIDENCE_LEVEL

    lower_index = int(
        (alpha / 2) * BOOTSTRAP_SAMPLES
    )

    upper_index = min(
        int(
            (1 - alpha / 2) * BOOTSTRAP_SAMPLES
        ),
        BOOTSTRAP_SAMPLES - 1,
    )

    return (
        bootstrap_means[lower_index],
        bootstrap_means[upper_index],
    )


def analyse_operation(results, operation):

    print("\n" + "=" * 60)
    print(f"OPERATION: {operation.upper()}")
    print("=" * 60)

    session_results = calculate_session_medians(
        results,
        operation,
    )

    paired_sessions = []

    for session_id in sorted(session_results):

        session = session_results[session_id]

        if (
            "ECDSA" in session
            and "ML-DSA-44" in session
        ):
            paired_sessions.append(
                (
                    session_id,
                    session["ECDSA"],
                    session["ML-DSA-44"],
                )
            )

    if len(paired_sessions) < 2:
        print(
            "Insufficient paired sessions for analysis."
        )
        return

    ecdsa_values = [
        item[1] for item in paired_sessions
    ]

    mldsa_values = [
        item[2] for item in paired_sessions
    ]

    print(
        "Independent paired sessions:",
        len(paired_sessions),
    )

    for session_id, ecdsa, mldsa in paired_sessions:

        print(f"\n{session_id}")
        print("  ECDSA median:", ecdsa, "ns")
        print("  ML-DSA-44 median:", mldsa, "ns")
        print(
            "  Difference (ML-DSA minus ECDSA):",
            mldsa - ecdsa,
            "ns",
        )

    mean_ecdsa = statistics.mean(ecdsa_values)
    mean_mldsa = statistics.mean(mldsa_values)

    mean_difference = statistics.mean(
        [
            mldsa - ecdsa
            for ecdsa, mldsa in zip(
                ecdsa_values,
                mldsa_values,
            )
        ]
    )

    print("\nSESSION-LEVEL SUMMARY")

    print(
        "ECDSA average session median:",
        round(mean_ecdsa, 2),
        "ns",
    )

    print(
        "ML-DSA-44 average session median:",
        round(mean_mldsa, 2),
        "ns",
    )

    print(
        "Average paired difference:",
        round(mean_difference, 2),
        "ns",
    )

    ci = bootstrap_paired_difference(
        ecdsa_values,
        mldsa_values,
    )

    if ci is not None:
        print(
            "95% bootstrap CI for paired difference:",
            round(ci[0], 2),
            "to",
            round(ci[1], 2),
            "ns",
        )

    differences = [
        mldsa - ecdsa
        for ecdsa, mldsa in zip(
            ecdsa_values,
            mldsa_values,
        )
    ]

    if all(value == 0 for value in differences):
        print(
            "Wilcoxon test skipped: all paired differences are zero."
        )
        return

    test = wilcoxon(
        ecdsa_values,
        mldsa_values,
        alternative="two-sided",
    )

    print("\nWilcoxon signed-rank statistic:", test.statistic)
    print("P-value:", test.pvalue)

    if test.pvalue < SIGNIFICANCE_LEVEL:
        print(
            "Result: Statistically significant paired difference."
        )
    else:
        print(
            "Result: No statistically significant paired difference."
        )


def main():

    results = load_results()

    sessions = {
        session_id
        for session_id, _, _ in results
    }

    print("\nECDSA vs ML-DSA-44")
    print("REPEATED BENCHMARK STATISTICAL ANALYSIS")
    print("Independent sessions:", len(sessions))

    for operation in [
        "keygen",
        "signing",
        "verification",
    ]:

        analyse_operation(results, operation)

    print("\nStatistical analysis completed.")


if __name__ == "__main__":
    main()
