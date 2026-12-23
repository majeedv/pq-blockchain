import sys
from pathlib import Path
ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
"""
Run from the project folder with: streamlit run app/main.py
All blockchain and wallet operations are handled by backend.py.
"""

import datetime
import json

import pandas as pd
import plotly.express as px
import streamlit as st

from app import backend

st.set_page_config(page_title="PQ Blockchain Prototype", layout="wide")

st.markdown(
    """
    <style>
    .stApp { background: linear-gradient(145deg, #0b1220 0%, #111827 55%, #101a2d 100%); }
    [data-testid="stMetric"] {
        background: rgba(30, 41, 59, .72);
        border: 1px solid rgba(148, 163, 184, .22);
        border-radius: 12px;
        padding: 14px 16px;
    }
    .hero {
        padding: 26px 30px;
        margin: 4px 0 22px;
        border: 1px solid rgba(148, 163, 184, .25);
        border-radius: 18px;
        background: linear-gradient(120deg, rgba(20, 33, 56, .96), rgba(15, 23, 42, .78));
    }
    .hero h1 { margin: 0 0 8px; color: #f8fafc; font-size: 2rem; }
    .hero p { margin: 0; color: #cbd5e1; }
    .status-pill {
        display: inline-block;
        margin-top: 16px;
        padding: 5px 11px;
        border: 1px solid rgba(45, 212, 191, .45);
        border-radius: 999px;
        color: #99f6e4;
        background: rgba(13, 148, 136, .14);
        font-size: .82rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Streamlit reruns this whole file on every click, so keep data in session_state.
if "state" not in st.session_state:
    st.session_state.state = backend.new_state()
if "last_result" not in st.session_state:
    st.session_state.last_result = None

state = st.session_state.state

BITCOIN_BENCHMARK_PAGE = "Real Bitcoin Dataset Benchmark (10k Tx)"
PAGES = [
    "Overview",
    "Create wallet",
    "Send credits",
    "Ledger Explorer",
    "View performance",
    BITCOIN_BENCHMARK_PAGE,
]
circulating_credits = sum(wallet["balance"] for wallet in state["wallets"].values())
st.sidebar.title("PQ Blockchain")
st.sidebar.caption("ECDSA vs ML-DSA-44 prototype")
st.sidebar.markdown("#### Live network")
st.sidebar.metric("Wallets", len(state["wallets"]))
st.sidebar.metric("Blocks", len(state["chain"]) - 1)
st.sidebar.metric("Rejected Tx", state["rejected"])
st.sidebar.metric("Circulating Credits", f"{circulating_credits:,}")
st.sidebar.markdown("#### ML-DSA-44 status")
st.sidebar.caption(backend.mldsa_signing_mode())
page = st.sidebar.radio("Navigation", PAGES)
st.sidebar.caption("Prototype credits only. Fallback signatures are not cryptographically secure.")


def show_time(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def wallet_rows() -> list[dict]:
    rows = []
    for wallet in state["wallets"].values():
        algorithm = wallet["algorithm"]
        public_key = wallet["public_keys"][algorithm]
        rows.append(
            {
                "Name": wallet["name"],
                "Algorithm": algorithm,
                "Public Key": f"{public_key[:20]}… ({len(public_key) // 2:,} B)",
                "Balance": wallet["balance"],
            }
        )
    return rows


def show_wallet_table() -> None:
    st.dataframe(pd.DataFrame(wallet_rows()), width="stretch", hide_index=True)


def show_crypto_methodology() -> None:
    with st.expander("Methodology & Cryptographic Parameters"):
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Algorithm": "ECDSA (secp256k1)",
                        "Public Key": "33 B",
                        "Signature": "~70–72 B",
                        "Security Level": "128-bit classical",
                    },
                    {
                        "Algorithm": "ML-DSA-44 (FIPS 204)",
                        "Public Key": "1,312 B",
                        "Signature": "2,420 B",
                        "Security Level": "NIST Level 2 post-quantum",
                    },
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        st.markdown(
            "For each transaction input, modeled overhead is "
            "`input_count × (signature bytes + public-key bytes)`. "
            "The byte comparison uses 72 B for ECDSA (the upper end of its "
            "typical DER-encoded range) and 2,420 B for ML-DSA-44. "
            "Estimated transaction bytes equal `raw_tx_bytes + modeled overhead`."
        )


# ----------------------------------------------------------------- Overview
if page == "Overview":
    st.markdown(
        f"""
        <section class="hero">
          <h1>Post-Quantum Blockchain Lab</h1>
          <p>Compare classic ECDSA and ML-DSA-44 signatures in a live, inspectable wallet ledger.</p>
          <span class="status-pill">ML-DSA-44 · {backend.mldsa_signing_mode()}</span>
        </section>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Wallets", len(state["wallets"]))
    c2.metric("Blocks", len(state["chain"]) - 1)
    c3.metric("Rejected transactions", state["rejected"])
    c4.metric("Credits in circulation", f"{circulating_credits:,}")

    if not state["wallets"]:
        st.info("No wallets yet. Seed Alice, Bob, and Charlie to explore sample transactions.")
    if st.button("Add Alice, Bob and Charlie", type="primary"):
        backend.create_sample_wallets(state)
        st.toast("Sample wallets are ready.", icon="✅")
        st.rerun()

    if state["wallets"]:
        st.subheader("Wallets")
        show_wallet_table()

# ------------------------------------------------------------ Create wallet
elif page == "Create wallet":
    st.title("Create wallet")
    with st.container(border=True):
        name = st.text_input("Wallet name", placeholder="e.g. Dana")
        algorithm = st.radio(
            "Signature algorithm",
            backend.ALGORITHMS,
            horizontal=True,
            help="A wallet stores a keypair for the selected algorithm.",
        )
        if st.button("Create wallet", type="primary"):
            try:
                result = backend.create_wallet(state, name, algorithm=algorithm)
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                st.error(f"The wallet could not be created: {error}")
            else:
                if result["ok"]:
                    st.toast(result["message"], icon="✅")
                    st.rerun()
                else:
                    st.error(result["message"])

    st.subheader("Wallets")
    if state["wallets"]:
        show_wallet_table()
    else:
        st.info("No wallets yet.")

# ------------------------------------------------------------ Send credits
elif page == "Send credits":
    st.title("Send credits")
    names = list(state["wallets"])

    if len(names) < 2:
        with st.container(border=True):
            st.warning("You need at least two wallets before sending credits.")
            if st.button("Seed Alice, Bob and Charlie", type="primary"):
                backend.create_sample_wallets(state)
                st.toast("Sample wallets are ready. You can now send credits.", icon="✅")
                st.rerun()
    else:
        left, right = st.columns(2)

        with left:
            with st.container(border=True):
                sender = st.selectbox(
                    "Sender",
                    names,
                    format_func=lambda n: f"{n} ({state['wallets'][n]['balance']} credits)",
                )
                receiver = st.selectbox("Receiver", [n for n in names if n != sender])
                amount = st.number_input("Amount", min_value=1, value=25, step=1)
                algorithms = list(state["wallets"][sender]["obj"].keys)
                algorithm = st.radio("Signature algorithm", algorithms, horizontal=True)
                compare_algorithms = st.toggle(
                    "Compare ECDSA vs. ML-DSA-44 side-by-side on this payload"
                )
                if st.button("Sign and send", type="primary"):
                    try:
                        st.session_state.last_result = backend.send_transaction(
                            state, sender, receiver, amount, algorithm
                        )
                    except (ValueError, RuntimeError, OSError) as error:
                        st.session_state.last_result = {
                            "ok": False,
                            "message": f"The transaction could not be signed or saved: {error}",
                        }
                    st.rerun()

        if compare_algorithms:
            canonical = {
                "sender": sender,
                "receiver": receiver,
                "amount": amount,
                "nonce": state["wallets"][sender]["obj"].nonce + 1,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).timestamp(),
                "algorithm": algorithm,
            }
            payload = json.dumps(
                canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")
            comparison = backend.dual_sign_comparison(payload)
            st.subheader("Dual-Sign Comparison")
            c1, c2 = st.columns(2)
            for column, name in ((c1, "ECDSA"), (c2, "ML-DSA-44")):
                with column:
                    st.markdown(f"**{name}**")
                    values = comparison[name]
                    st.metric("Public Key size", f"{values['Public key size']:,} B")
                    st.metric("Signature size", f"{values['Signature size']:,} B")
                    st.metric("Total auth overhead", f"{values['Total auth overhead']:,} B")
                    st.metric("Sign latency", f"{values['Sign latency (ms)']:.3f} ms")
                    st.metric("Verify latency", f"{values['Verify latency (ms)']:.3f} ms")
                    st.caption(f"Hex preview: {values['Signature preview']}…")
                    st.caption("Verified: " + ("Yes" if values["Verified"] else "No"))

        with right:
            with st.container(border=True):
                st.subheader("Result")
                result = st.session_state.last_result
                if result is None:
                    st.caption("Send a transaction to see the result here.")
                elif not result["ok"]:
                    st.error("Transaction not completed: " + result["message"])
                else:
                    st.success(result["message"])
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Signature size", f"{result['signature_bytes']:,} B")
                    m2.metric("Sign time", f"{result['sign_ms']:.3f} ms")
                    m3.metric("Verify time", f"{result['verify_ms']:.3f} ms")
                    tx = result["transaction"]
                    st.caption("Transaction preview")
                    st.json(
                        {
                            "sender": tx["sender"],
                            "receiver": tx["receiver"],
                            "amount": tx["amount"],
                            "nonce": tx["nonce"],
                            "timestamp": show_time(tx["timestamp"]),
                            "algorithm": tx["algorithm"],
                            "public_key": tx["public_key"][:16] + "…",
                            "signature": tx["signature"][:16] + "…",
                        }
                    )

# ---------------------------------------------------------- Ledger Explorer
elif page == "Ledger Explorer":
    st.title("Ledger Explorer")
    chain = backend.get_chain(state)
    transactions = [
        {
            "Block": block["index"],
            "Time": show_time(block["timestamp"]),
            "Source": tx.get("source", "Wallet"),
            "BTC tx hash": tx.get("btc_tx_hash", ""),
            "Source block": tx.get("source_block_number", ""),
            "Sender": tx["sender"],
            "Receiver": tx["receiver"],
            "Amount": tx["amount"],
            "Algorithm": tx["algorithm"],
            "Nonce": tx["nonce"],
            "Inputs": tx.get("input_count", ""),
            "Baseline bytes": tx.get("raw_tx_bytes", ""),
            "Modeled signature overhead": tx.get(
                "estimated_signature_overhead_bytes", ""
            ),
            "Public key": tx["public_key"][:16] + "…",
            "Signature bytes": len(bytes.fromhex(tx["signature"])),
        }
        for block in chain
        for tx in block["transactions"]
    ]
    algorithms = ["All"] + sorted({tx["Algorithm"] for tx in transactions})
    selected_algorithm = st.selectbox("Filter transactions", algorithms)
    visible_transactions = [
        tx for tx in transactions
        if selected_algorithm == "All" or tx["Algorithm"] == selected_algorithm
    ]
    st.subheader("Transaction ledger")
    if visible_transactions:
        st.dataframe(pd.DataFrame(visible_transactions), width="stretch", hide_index=True)
    else:
        st.info("No transactions match this filter yet.")

    if st.button("Check chain integrity"):
        problems = backend.verify_chain(state)
        if problems:
            st.error("Tampering detected:\n\n" + "\n\n".join(problems))
        else:
            st.success("All hashes and links are consistent.")

    st.subheader("Security & Tamper Attack Simulator")
    attack_names = list(state["wallets"])
    if len(attack_names) >= 2:
        attack_sender = st.selectbox("Attack sender", attack_names, key="attack_sender")
        attack_receiver = st.selectbox(
            "Attack receiver",
            [name for name in attack_names if name != attack_sender],
            key="attack_receiver",
        )
        attack_algorithm = st.selectbox(
            "Attack algorithm",
            list(state["wallets"][attack_sender]["obj"].keys),
            key="attack_algorithm",
        )
        a1, a2 = st.columns(2)
        with a1:
            if st.button("Simulate Tampered Amount"):
                result = backend.simulate_tampered_amount(
                    state, attack_sender, attack_receiver, attack_algorithm
                )
                st.error(result["message"])
            if st.button("Simulate Key Spoofing"):
                result = backend.simulate_key_spoofing(
                    state, attack_sender, attack_receiver, attack_algorithm
                )
                st.error(result["message"])
        with a2:
            if st.button("Simulate Nonce Replay"):
                result = backend.simulate_nonce_replay(state)
                st.error(result["message"])
            if st.button("Corrupt SQLite Block Record"):
                result = backend.corrupt_sqlite_block_record(state)
                if result["ok"]:
                    st.session_state["tampered_block"] = result["block_index"]
                    st.warning(result["message"])
                else:
                    st.info(result["message"])
        if st.button("Restore / Reset Demo Chain"):
            result = backend.reset_demo_chain(state)
            st.session_state.pop("tampered_block", None)
            st.success(result["message"])
            st.rerun()
    else:
        st.info("Create at least two wallets to run transaction attack simulations.")

    st.subheader("Blocks")
    tampered_block = st.session_state.get("tampered_block")
    for block in reversed(chain):
        title = (
            f"Block #{block['index']}  |  {len(block['transactions'])} transaction(s)  "
            f"|  hash {block['hash'][:12]}…"
        )
        if tampered_block == block["index"]:
            title = "⚠️ TAMPERED " + title
        with st.expander(title):
            st.write(f"Time: {show_time(block['timestamp'])}")
            st.code(f"previous hash: {block['previous_hash']}\nhash:          {block['hash']}")
            for tx in block["transactions"]:
                st.write(
                    f"{tx['sender']} → {tx['receiver']}: {tx['amount']} credits "
                    f"({tx['algorithm']}, nonce {tx['nonce']})"
                )

# -------------------------------------------------------- View performance
elif page == "View performance":
    st.title("Performance comparison")
    st.caption(
        "Key generation, signing, and verification medians come from the checked-in "
        "benchmark dataset. Ledger overhead estimates the hex-encoded public key and signature."
    )
    show_crypto_methodology()
    st.subheader("Proposal-Compliant Statistical Microbenchmark")
    n_iterations = st.number_input(
        "Iterations (N)", min_value=1000, value=1000, step=100
    )
    warmup_runs = st.number_input(
        "Warm-up runs", min_value=0, value=100, step=50
    )
    if st.button("Run statistical microbenchmark", type="primary"):
        try:
            st.session_state.microbenchmark = backend.run_statistical_microbenchmark(
                int(n_iterations), int(warmup_runs)
            )
        except (RuntimeError, OSError, ValueError) as error:
            st.error(f"Microbenchmark failed: {error}")
    if "microbenchmark" in st.session_state:
        micro_df = pd.DataFrame(st.session_state.microbenchmark)
        st.dataframe(micro_df, width="stretch", hide_index=True)
        micro_csv = micro_df.to_csv(index=False).encode("utf-8")
        micro_json = micro_df.to_json(orient="records", indent=2).encode("utf-8")
        c1, c2 = st.columns(2)
        c1.download_button(
            "Download Microbenchmark (CSV)", micro_csv,
            file_name="statistical_microbenchmark.csv", mime="text/csv",
        )
        c2.download_button(
            "Download Microbenchmark (JSON)", micro_json,
            file_name="statistical_microbenchmark.json", mime="application/json",
        )

    st.subheader("SQLite database growth")
    if st.button("Measure SQLite growth"):
        st.session_state.sqlite_growth = backend.measure_sqlite_growth()
    if "sqlite_growth" in st.session_state:
        growth_df = st.session_state.sqlite_growth
        st.dataframe(growth_df, width="stretch", hide_index=True)
        st.plotly_chart(
            px.line(
                growth_df,
                x="Committed transactions",
                y="SQLite size (KB)",
                color="Algorithm",
                markers=True,
                title="Actual SQLite file size growth",
            ),
            width="stretch",
        )

    df = pd.DataFrame(backend.get_benchmark_results())
    if df.empty:
        st.warning("No benchmark results are available yet. Run the benchmark to populate the results.")
    else:
        time_chart = px.bar(
            df[df["operation"].isin(["Key generation", "Signing", "Verification"])],
            x="operation",
            y="median_ms",
            color="algorithm",
            barmode="group",
            title="Median operation time",
            labels={"operation": "Operation", "median_ms": "Median time (ms)"},
            color_discrete_map={"ECDSA": "#F59E0B", "ML-DSA-44": "#2DD4BF"},
        )
        st.plotly_chart(time_chart, width="stretch")

        sizes = df.drop_duplicates("algorithm").melt(
            id_vars="algorithm",
            value_vars=["signature_bytes"],
            var_name="measurement",
            value_name="bytes",
        )
        sizes["measurement"] = "Signature size"
        overhead = df.drop_duplicates("algorithm")[
            ["algorithm", "block_overhead_bytes"]
        ].rename(columns={"block_overhead_bytes": "bytes"})
        overhead["measurement"] = "Estimated ledger key + signature overhead"
        size_chart = px.bar(
            pd.concat([sizes[["algorithm", "measurement", "bytes"]], overhead], ignore_index=True),
            x="measurement",
            y="bytes",
            color="algorithm",
            barmode="group",
            title="Signature size and estimated per-transaction block overhead",
            labels={"measurement": "Measurement", "bytes": "Size (bytes)"},
            color_discrete_map={"ECDSA": "#F59E0B", "ML-DSA-44": "#2DD4BF"},
        )
        st.plotly_chart(size_chart, width="stretch")

        with st.expander("Inspect benchmark rows"):
            st.dataframe(df, width="stretch", hide_index=True)

# ----------------------------------------------- Real Bitcoin dataset replay
else:
    st.title(BITCOIN_BENCHMARK_PAGE)
    st.caption(
        "Compare raw Bitcoin transaction sizes with per-input ECDSA and ML-DSA-44 "
        "signature/public-key overhead. Latencies are measured on a small signer sample "
        "and scaled by the selected workload."
    )

    upload = st.file_uploader(
        "Optional custom Bitcoin transaction CSV",
        type=["csv"],
        help="Uploads must contain the same nine columns as the built-in dataset.",
    )
    dataset = None
    dataset_source = "Built-in data/bitcoin_transactions_10k.csv"
    if upload is not None:
        try:
            dataset = backend.load_uploaded_bitcoin_dataset(upload)
            dataset_source = f"Uploaded: {upload.name}"
        except (ValueError, OSError) as error:
            st.error(f"That upload is not a valid Bitcoin transaction dataset: {error}")

    if dataset is None:
        try:
            dataset = backend.load_bitcoin_dataset()
        except (FileNotFoundError, OSError, ValueError) as error:
            st.error(f"Bitcoin dataset unavailable: {error}")
            st.stop()

    st.caption(f"Dataset source: {dataset_source}")
    st.subheader("Dataset summary")
    d1, d2, d3 = st.columns(3)
    d1.metric("Transactions", f"{len(dataset):,}")
    d2.metric("Unique Blocks", f"{dataset['block_number'].nunique():,}")
    d3.metric("Median Tx Bytes", f"{dataset['raw_tx_bytes'].median():,.0f} B")
    d4, d5, _ = st.columns(3)
    d4.metric("Mean Inputs / Tx", f"{dataset['input_count'].mean():.2f}")
    d5.metric("Total Fees (sats)", f"{dataset['fee'].sum():,.0f}")
    show_crypto_methodology()

    controls, preview_controls = st.columns([1, 1])
    with controls:
        block_values = ["All blocks"] + sorted(
            int(value) for value in dataset["block_number"].unique()
        )
        selected_block = st.selectbox("Filter by block_number", block_values)
        block_number = None if selected_block == "All blocks" else int(selected_block)
        batch_options = sorted(
            {
                min(size, len(dataset))
                for size in (100, 500, 1_000)
                if size < len(dataset)
            }
            | {len(dataset)}
        )
        batch_size = st.selectbox(
            "Batch size",
            batch_options,
            format_func=lambda size: (
                f"All ({size:,})" if size == len(dataset) else f"{size:,}"
            ),
            disabled=block_number is not None,
            help="A selected Bitcoin block takes precedence and replays its full transaction group.",
        )
        signing_algorithm = st.radio(
            "Signing mode",
            backend.ALGORITHMS,
            horizontal=True,
        )
    with preview_controls:
        search = st.text_input(
            "Search preview",
            placeholder="Bitcoin tx hash or block number",
        )
        preview = dataset
        if search.strip():
            query = search.strip()
            matches = dataset["btc_tx_hash"].str.contains(
                query, case=False, regex=False
            ) | dataset["block_number"].astype(str).str.contains(
                query, case=False, regex=False
            )
            preview = dataset[matches]
        st.caption(f"{len(preview):,} matching row(s); preview capped at 500.")
        st.dataframe(preview.head(500), width="stretch", hide_index=True)

    try:
        benchmark = backend.benchmark_bitcoin_dataset(
            dataset,
            batch_size=None if block_number is not None else batch_size,
            block_number=block_number,
            signing_algorithm=signing_algorithm,
        )
    except (ValueError, RuntimeError, OSError) as error:
        st.error(f"Could not run the Bitcoin workload benchmark: {error}")
        st.stop()

    result = benchmark["summary"]
    st.subheader(
        f"Workload results · {result['transaction_count']:,} transaction(s), "
        f"{result['total_inputs']:,} input signature(s)"
    )
    st.caption(
        f"Estimated block capacity uses a 1,000,000-byte / 4,000,000-weight-unit "
        f"limit, assuming {result['weight_units_per_byte_assumption']} weight units "
        "per modeled byte."
    )
    w1, w2, w3 = st.columns(3)
    w1.metric(
        "ECDSA Total Bytes",
        f"{result['ecdsa_bytes']:,}",
        f"+{result['ecdsa_bloat_pct']:.1f}% vs baseline",
    )
    w2.metric(
        "ML-DSA-44 Total Bytes",
        f"{result['mldsa_bytes']:,}",
        f"+{result['mldsa_bloat_pct']:.1f}% vs baseline",
    )
    size_bloat_factor = result["mldsa_bytes"] / result["ecdsa_bytes"]
    w3.metric(
        "Size Bloat Factor",
        f"{size_bloat_factor:.2f}×",
        help="ML-DSA-44 total modeled bytes divided by ECDSA total modeled bytes.",
    )
    w4, w5, w6 = st.columns(3)
    w4.metric(
        "ML-DSA Fee Density",
        f"{result['mldsa_fee_per_byte']:.3f}",
        f"-{result['mldsa_fee_density_drop_pct_vs_ecdsa']:.1f}% vs ECDSA",
        help="Aggregate dataset fee divided by modeled ML-DSA-44 transaction bytes.",
    )
    w5.metric(
        "ECDSA Block Capacity",
        f"{result['block_capacity_transactions']['ecdsa']:,} tx",
    )
    w6.metric(
        "ML-DSA Block Capacity",
        f"{result['block_capacity_transactions']['mldsa']:,} tx",
    )
    st.caption(
        f"Selected signer: {signing_algorithm} · {result['latency']['mode']}. "
        f"Aggregate fee/byte: baseline {result['baseline_fee_per_byte']:.3f}, "
        f"ECDSA {result['ecdsa_fee_per_byte']:.3f}, "
        f"ML-DSA-44 {result['mldsa_fee_per_byte']:.3f}."
    )

    report = backend.build_bitcoin_workload_summary(
        benchmark,
        dataset_source=dataset_source,
        batch_size=None if block_number is not None else batch_size,
        dataset_size=len(dataset),
        block_number=block_number,
        signing_algorithm=signing_algorithm,
    )
    per_block_report = backend.bitcoin_per_block_comparison(benchmark["blocks"])
    json_report = json.dumps(report, indent=2, sort_keys=True).encode("utf-8")
    csv_report = per_block_report.to_csv(index=False).encode("utf-8")
    per_block_json = per_block_report.to_json(orient="records", indent=2).encode("utf-8")
    download_json, download_csv, per_block_json_col = st.columns(3)
    with download_json:
        st.download_button(
            "Download Workload Summary (JSON)",
            data=json_report,
            file_name="bitcoin_workload_summary.json",
            mime="application/json",
            use_container_width=True,
        )
    with download_csv:
        st.download_button(
            "Download Per-Block Comparison (CSV)",
            data=csv_report,
            file_name="bitcoin_per_block_comparison.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with per_block_json_col:
        st.download_button(
            "Download Per-Block Comparison (JSON)",
            data=per_block_json,
            file_name="bitcoin_per_block_comparison.json",
            mime="application/json",
            use_container_width=True,
        )

    block_chart_data = benchmark["blocks"].melt(
        id_vars=["block_number"],
        value_vars=["baseline_bytes", "ecdsa_total_bytes", "mldsa_total_bytes"],
        var_name="scenario",
        value_name="transaction_bytes",
    )
    block_chart_data["scenario"] = block_chart_data["scenario"].map(
        {
            "baseline_bytes": "Baseline",
            "ecdsa_total_bytes": "ECDSA",
            "mldsa_total_bytes": "ML-DSA-44",
        }
    )
    byte_chart = px.line(
        block_chart_data,
        x="block_number",
        y="transaction_bytes",
        color="scenario",
        markers=True,
        title="Baseline vs. signature-expanded transaction bytes by block",
        labels={
            "block_number": "Bitcoin block",
            "transaction_bytes": "Total transaction bytes",
            "scenario": "Scenario",
        },
        color_discrete_map={
            "Baseline": "#94A3B8",
            "ECDSA": "#F59E0B",
            "ML-DSA-44": "#2DD4BF",
        },
    )
    st.plotly_chart(byte_chart, width="stretch")

    latency_chart_data = benchmark["latency_curve"].melt(
        id_vars=["cumulative_input_count"],
        value_vars=[
            "cumulative_keygen_ms",
            "cumulative_sign_ms",
            "cumulative_verify_ms",
        ],
        var_name="operation",
        value_name="estimated_latency_ms",
    )
    latency_chart_data["operation"] = latency_chart_data["operation"].map(
        {
            "cumulative_keygen_ms": "Key generation",
            "cumulative_sign_ms": "Signing",
            "cumulative_verify_ms": "Verification",
        }
    )
    latency_chart = px.line(
        latency_chart_data,
        x="cumulative_input_count",
        y="estimated_latency_ms",
        color="operation",
        title=f"{signing_algorithm} latency scaling by batch inputs",
        labels={
            "cumulative_input_count": "Cumulative input signatures",
            "estimated_latency_ms": "Estimated elapsed time (ms)",
        },
    )
    st.plotly_chart(latency_chart, width="stretch")

    fee_chart_data = benchmark["transactions"].melt(
        id_vars=["input_count"],
        value_vars=[
            "baseline_fee_per_byte",
            "ecdsa_fee_per_byte",
            "mldsa_fee_per_byte",
        ],
        var_name="scenario",
        value_name="fee_per_byte",
    )
    fee_chart_data["scenario"] = fee_chart_data["scenario"].map(
        {
            "baseline_fee_per_byte": "Baseline",
            "ecdsa_fee_per_byte": "ECDSA",
            "mldsa_fee_per_byte": "ML-DSA-44",
        }
    )
    fee_chart = px.scatter(
        fee_chart_data,
        x="input_count",
        y="fee_per_byte",
        color="scenario",
        title="Fee-per-byte compression as signature overhead grows",
        labels={
            "input_count": "Bitcoin inputs",
            "fee_per_byte": "Dataset fee / modeled byte",
            "scenario": "Scenario",
        },
        color_discrete_map={
            "Baseline": "#94A3B8",
            "ECDSA": "#F59E0B",
            "ML-DSA-44": "#2DD4BF",
        },
    )
    st.plotly_chart(fee_chart, width="stretch")

    with st.expander("Inspect per-block overhead and capacity estimates"):
        st.dataframe(benchmark["blocks"], width="stretch", hide_index=True)
    with st.expander("Inspect replay rows and exact per-input overhead"):
        st.dataframe(benchmark["transactions"], width="stretch", hide_index=True)

    if "bitcoin_replay_notice" in st.session_state:
        st.success(st.session_state.pop("bitcoin_replay_notice"))
    if block_number is None:
        st.info("Select a specific block_number to replay its transactions into the live ledger.")
    elif block_number in state.get("replayed_bitcoin_blocks", set()):
        st.info(f"Bitcoin block {block_number} has already been replayed into this session's ledger.")
    elif st.button("Replay Block to Live Ledger", type="primary"):
        try:
            replay = backend.replay_bitcoin_block(
                state, dataset, block_number, signing_algorithm
            )
        except (ValueError, RuntimeError, OSError) as error:
            st.error(f"Could not replay Bitcoin block {block_number}: {error}")
        else:
            notice = (
                f"Replayed {replay['transaction_count']} transaction(s) from Bitcoin "
                f"block {block_number} as {signing_algorithm} into ledger block "
                f"#{replay['block']['index']}."
            )
            st.session_state["bitcoin_replay_notice"] = notice
            st.toast(notice, icon="✅")
            st.rerun()
