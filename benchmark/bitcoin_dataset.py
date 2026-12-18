"""Run the Bitcoin dataset replay from the project root.

Examples:
    python -m benchmark.bitcoin_dataset --batch-size 500
    python -m benchmark.bitcoin_dataset --block-number 823859 --algorithm ML-DSA-44
    python -m benchmark.bitcoin_dataset --all
"""

import argparse
import json

from app.backend import (
    BITCOIN_DATASET_PATH,
    benchmark_bitcoin_dataset,
    load_bitcoin_dataset,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default=BITCOIN_DATASET_PATH, help="Dataset CSV path.")
    parser.add_argument(
        "--batch-size",
        type=int,
        choices=(100, 500, 1_000),
        default=100,
        help="Number of leading transactions to replay; ignored with --all or --block-number.",
    )
    parser.add_argument("--all", action="store_true", help="Replay every row in the dataset.")
    parser.add_argument("--block-number", type=int, help="Replay one complete Bitcoin block group.")
    parser.add_argument(
        "--algorithm",
        choices=("ECDSA", "ML-DSA-44"),
        default="ECDSA",
        help="Signer used for the measured latency sample.",
    )
    args = parser.parse_args()

    dataset = load_bitcoin_dataset(args.path)
    batch_size = None if args.all or args.block_number is not None else args.batch_size
    result = benchmark_bitcoin_dataset(
        dataset,
        batch_size=batch_size,
        block_number=args.block_number,
        signing_algorithm=args.algorithm,
    )
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
