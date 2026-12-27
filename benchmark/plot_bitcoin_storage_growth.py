
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt


# Project paths
RESULTS_FILE = Path(
    "data/bitcoin_full_dataset_benchmark_orin/storage_growth.csv"
)

FIGURES_DIR = Path(
    "data/bitcoin_full_dataset_benchmark_orin/figures"
)

FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def main():
    if not RESULTS_FILE.exists():
        raise FileNotFoundError(f"Results file not found: {RESULTS_FILE}")

    df = pd.read_csv(RESULTS_FILE)

    required_columns = [
        "algorithm",
        "database_size_mb",
        "mean_signature_bytes",
        "mean_public_key_bytes",
    ]

    missing = [column for column in required_columns if column not in df.columns]

    if missing:
        raise ValueError(f"Missing CSV columns: {missing}")

    df = df.sort_values("algorithm")

    # Graph 1: SQLite database size
    plt.figure(figsize=(8, 5))

    bars = plt.bar(
        df["algorithm"],
        df["database_size_mb"],
    )

    plt.title("Bitcoin Dataset: SQLite Database Storage")
    plt.xlabel("Signature Algorithm")
    plt.ylabel("Database Size (MiB)")
    plt.grid(axis="y", linestyle="--", alpha=0.4)

    for bar, value in zip(bars, df["database_size_mb"]):
        plt.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            f"{value:.2f} MiB",
            ha="center",
            va="bottom",
        )

    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "bitcoin_database_storage_comparison.png", dpi=300)
    plt.close()

    # Graph 2: Mean signature and public-key sizes
    x = range(len(df))
    width = 0.35

    plt.figure(figsize=(8, 5))

    signature_bars = plt.bar(
        [i - width / 2 for i in x],
        df["mean_signature_bytes"],
        width,
        label="Mean signature size",
    )

    public_key_bars = plt.bar(
        [i + width / 2 for i in x],
        df["mean_public_key_bytes"],
        width,
        label="Mean public-key size",
    )

    plt.title("Bitcoin Dataset: Mean Signature and Public-Key Sizes")
    plt.xlabel("Signature Algorithm")
    plt.ylabel("Size (bytes)")
    plt.xticks(list(x), df["algorithm"])
    plt.legend()
    plt.grid(axis="y", linestyle="--", alpha=0.4)

    for bars in [signature_bars, public_key_bars]:
        for bar in bars:
            plt.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height(),
                f"{bar.get_height():,.1f}",
                ha="center",
                va="bottom",
                fontsize=9,
            )

    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "bitcoin_signature_key_size_comparison.png", dpi=300)
    plt.close()

    print("Both Bitcoin storage graphs generated successfully.")
    print(f"Saved in: {FIGURES_DIR}")


if __name__ == "__main__":
    main()
