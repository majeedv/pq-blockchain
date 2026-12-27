import io
import json

import pandas as pd
import pytest

from app import backend
from benchmark.bitcoin_replay import (
    BITCOIN_REQUIRED_COLUMNS,
    benchmark_bitcoin_dataset,
    build_per_block_comparison,
    build_workload_summary_report,
    transaction_size_overhead,
    validate_bitcoin_dataset,
)
from chain.blockchain import Blockchain
from chain.storage import BlockchainStorage


def small_dataset():
    return pd.DataFrame(
        [
            {
                "btc_tx_hash": "tx-a",
                "block_number": 100,
                "block_timestamp_unix": 1_700_000_000,
                "input_count": 2,
                "output_count": 2,
                "input_value": 20_000,
                "output_value": 19_000,
                "fee": 1_000,
                "raw_tx_bytes": 200,
            },
            {
                "btc_tx_hash": "tx-b",
                "block_number": 100,
                "block_timestamp_unix": 1_700_000_001,
                "input_count": 1,
                "output_count": 1,
                "input_value": 10_000,
                "output_value": 10_000,
                "fee": 0,
                "raw_tx_bytes": 150,
            },
            {
                "btc_tx_hash": "tx-c",
                "block_number": 101,
                "block_timestamp_unix": 1_700_000_002,
                "input_count": 3,
                "output_count": 2,
                "input_value": 30_000,
                "output_value": 28_800,
                "fee": 1_200,
                "raw_tx_bytes": 400,
            },
        ]
    )


def test_loads_complete_default_dataset_and_required_schema():
    dataset = backend.load_bitcoin_dataset()

    assert len(dataset) == 10_050
    assert tuple(dataset.columns) == BITCOIN_REQUIRED_COLUMNS
    assert dataset["block_number"].nunique() == 153


def test_loader_reports_missing_file_and_invalid_schema(tmp_path):
    with pytest.raises(FileNotFoundError, match="Bitcoin transaction dataset not found"):
        backend.load_bitcoin_dataset(tmp_path / "missing.csv")

    invalid_csv = tmp_path / "invalid.csv"
    invalid_csv.write_text("btc_tx_hash,block_number\nabc,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required columns"):
        backend.load_bitcoin_dataset(invalid_csv)


def test_uploaded_csv_uses_the_same_schema_validation():
    upload = io.BytesIO(small_dataset().to_csv(index=False).encode("utf-8"))
    upload.name = "small.csv"

    dataset = backend.load_uploaded_bitcoin_dataset(upload)

    assert len(dataset) == 3
    assert dataset["input_count"].dtype == "int64"

    invalid_upload = io.BytesIO(b"txid,block\nabc,100\n")
    with pytest.raises(ValueError, match="missing required columns"):
        backend.load_uploaded_bitcoin_dataset(invalid_upload)


def test_schema_validation_rejects_malformed_numeric_rows():
    dataset = small_dataset()
    dataset["input_count"] = dataset["input_count"].astype(object)
    dataset.loc[0, "input_count"] = "not-a-number"

    with pytest.raises(ValueError, match="non-numeric input_count"):
        validate_bitcoin_dataset(dataset)


def test_per_input_overhead_matches_requested_signature_sizes():
    assert transaction_size_overhead(2, "ECDSA") == 2 * (72 + 33)
    assert transaction_size_overhead(2, "ML-DSA-44") == 2 * (2_420 + 1_312)


def test_benchmark_calculates_batch_and_block_overhead_and_fee_density():
    dataset = small_dataset()
    result = benchmark_bitcoin_dataset(
        dataset, batch_size=2, signing_algorithm="ECDSA"
    )

    rows = result["transactions"]
    summary = result["summary"]
    assert summary["transaction_count"] == 2
    assert summary["total_inputs"] == 3
    assert summary["ecdsa_overhead_bytes"] == 315
    assert summary["mldsa_overhead_bytes"] == 11_196
    assert rows.loc[0, "ecdsa_signature_overhead_bytes"] == 210
    assert rows.loc[0, "mldsa_signature_overhead_bytes"] == 7_464
    assert summary["mldsa_fee_per_byte"] < summary["ecdsa_fee_per_byte"]
    assert summary["block_capacity_reduction_pct"]["mldsa"] > 0
    assert len(result["blocks"]) == 1
    assert summary["latency"]["total_input_signatures"] == 3
    assert len(result["latency_curve"]) == 2


def test_benchmark_selects_a_complete_block_group():
    result = benchmark_bitcoin_dataset(
        small_dataset(), batch_size=1, block_number=100
    )

    assert result["summary"]["transaction_count"] == 2
    assert result["summary"]["unique_blocks"] == 1


def test_workload_report_exports_json_safe_summary_and_stable_block_columns():
    benchmark = benchmark_bitcoin_dataset(small_dataset(), batch_size=2)
    summary = build_workload_summary_report(
        benchmark,
        dataset_source="test.csv",
        batch_size=2,
        dataset_size=3,
        block_number=None,
        signing_algorithm="ML-DSA-44",
        mldsa_signer_mode="Simulated ML-DSA-44 (Fallback)",
    )
    serialized_summary = json.loads(json.dumps(summary))
    per_block = build_per_block_comparison(benchmark["blocks"])

    assert serialized_summary["parameters"]["selection"] == "batch"
    assert serialized_summary["parameters"]["signer_mode"] == (
        "Simulated ML-DSA-44 (Fallback)"
    )
    assert serialized_summary["aggregate"]["mldsa_bytes"] > 0
    assert serialized_summary["latency"]["estimated_sign_ms"] > 0
    assert list(per_block.columns) == [
        "block_number",
        "tx_count",
        "total_inputs",
        "baseline_bytes",
        "ecdsa_bytes",
        "mldsa44_bytes",
        "fee_density_baseline",
        "fee_density_mldsa44",
    ]


def test_replay_adds_signed_dataset_transactions_and_rejects_duplicates(tmp_path):
    storage = BlockchainStorage(tmp_path / "chain.db")
    blockchain = Blockchain(storage=storage)
    state = {
        "blockchain": blockchain,
        "chain": blockchain.chain,
        "replayed_bitcoin_blocks": set(),
    }

    replay = backend.replay_bitcoin_block(
        state, small_dataset(), 100, "ECDSA"
    )

    assert replay["transaction_count"] == 2
    transactions = replay["block"]["transactions"]
    assert transactions[0]["source"] == "bitcoin_dataset"
    assert transactions[0]["signature_count"] == 2
    assert transactions[0]["estimated_signature_overhead_bytes"] == 210
    assert blockchain.is_chain_valid()
    with pytest.raises(ValueError, match="already been replayed"):
        backend.replay_bitcoin_block(state, small_dataset(), 100, "ECDSA")


def test_bitcoin_benchmark_page_renders_kpis_and_interactive_charts():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app/main.py"), default_timeout=30).run()
    next(item for item in app.radio if item.label == "Navigation").set_value(
        "Real Bitcoin Dataset Benchmark (10k Tx)"
    ).run()

    assert not app.exception, app.exception
    assert len(app.get("plotly_chart")) == 3
    assert any(
        item.label == "Methodology & Cryptographic Parameters"
        for item in app.expander
    )
    metric_values = {metric.label: metric.value for metric in app.metric}
    assert {
        "Transactions",
        "Unique Blocks",
        "Median Tx Bytes",
        "Mean Inputs / Tx",
        "Total Fees (sats)",
        "ECDSA Total Bytes",
        "ML-DSA-44 Total Bytes",
        "Size Bloat Factor",
        "ML-DSA Fee Density",
        "ECDSA Block Capacity",
        "ML-DSA Block Capacity",
    }.issubset(metric_values)
    assert metric_values["Transactions"] == "10,050"
    assert metric_values["Unique Blocks"] == "153"
    download_buttons = {
        button.label: button.proto.url for button in app.get("download_button")
    }
    download_labels = set(download_buttons)
    assert download_labels == {
        "Download Workload Summary (JSON)",
        "Download Per-Block Comparison (CSV)",
        "Download Per-Block Comparison (JSON)",
    }
    assert download_buttons["Download Workload Summary (JSON)"].endswith(".json")
    assert download_buttons["Download Per-Block Comparison (CSV)"].endswith(".csv")
    assert download_buttons["Download Per-Block Comparison (JSON)"].endswith(".json")

    block_number = int(backend.load_bitcoin_dataset().iloc[0]["block_number"])
    next(
        item for item in app.selectbox if item.label == "Filter by block_number"
    ).set_value(block_number).run()
    next(
        button for button in app.button if button.label == "Replay Block to Live Ledger"
    ).click().run()
    assert not app.exception, app.exception
    replayed_state = app.session_state["state"]
    assert len(replayed_state["chain"]) == 2
    assert replayed_state["chain"][1].transactions[0]["source"] == "bitcoin_dataset"

    next(item for item in app.radio if item.label == "Navigation").set_value(
        "Ledger Explorer"
    ).run()
    assert not app.exception, app.exception
    next(item for item in app.radio if item.label == "Navigation").set_value(
        "View performance"
    ).run()
    assert not app.exception, app.exception
    assert any(
        item.label == "Methodology & Cryptographic Parameters"
        for item in app.expander
    )
