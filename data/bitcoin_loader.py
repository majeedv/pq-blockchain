
import json
from pathlib import Path

import pandas as pd


PROJECT_FOLDER = Path(__file__).resolve().parent.parent

DATASET_FILE = (
    PROJECT_FOLDER / "data" / "bitcoin_transactions_10k.csv"
)

REQUIRED_COLUMNS = [
    "btc_tx_hash",
    "block_number",
    "block_timestamp_unix",
    "input_count",
    "output_count",
    "input_value",
    "output_value",
    "fee",
    "raw_tx_bytes",
]


def load_bitcoin_transactions():
    """Load and validate the Bitcoin transaction dataset."""

    if not DATASET_FILE.exists():
        raise FileNotFoundError(
            f"Bitcoin dataset not found: {DATASET_FILE}"
        )

    df = pd.read_csv(DATASET_FILE)

    missing = set(REQUIRED_COLUMNS) - set(df.columns)

    if missing:
        raise ValueError(
            f"Dataset is missing columns: {sorted(missing)}"
        )

    if df[REQUIRED_COLUMNS].isnull().any().any():
        raise ValueError("Dataset contains missing values.")

    if df.empty:
        raise ValueError("Dataset is empty.")

    return df[REQUIRED_COLUMNS].copy()


def transaction_to_message(transaction):
    """Convert one dataset record into deterministic signing bytes."""

    transaction_data = {
        column: (
            str(transaction[column])
            if column == "btc_tx_hash"
            else int(transaction[column])
        )
        for column in REQUIRED_COLUMNS
    }

    return json.dumps(
        transaction_data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def load_transaction_messages():
    """Load dataset records and convert them into signing messages."""

    transactions = load_bitcoin_transactions()

    return [
        transaction_to_message(row)
        for _, row in transactions.iterrows()
    ]


if __name__ == "__main__":
    messages = load_transaction_messages()

    print("Bitcoin dataset loaded successfully.")
    print("Number of transactions:", len(messages))
    print("First message size:", len(messages[0]), "bytes")
    print("First message:", messages[0].decode("utf-8"))
