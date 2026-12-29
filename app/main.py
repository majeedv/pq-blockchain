import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Post-Quantum Blockchain Lab (ECDSA vs. ML-DSA-44)
# Run from project root: python -m streamlit run app/main.py

import datetime
import json
import os
import time

import pandas as pd
import plotly.express as px
import streamlit as st

from app import backend

st.set_page_config(
    page_title="PQ Blockchain Lab | ECDSA vs ML-DSA",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ----------------------------------------------------------------- Minimalist CSS & Animations
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

    :root {
        --bg-canvas: #0B0D10;
        --bg-surface: #12151A;
        --bg-elevated: #171B22;
        --border-subtle: #22262E;
        --text-primary: #F0F3F6;
        --text-muted: #C5CEDA;
        --ecdsa-blue: #3B82F6;
        --pqc-amber: #F59E0B;
        --ok-emerald: #10B981;
        --err-rose: #EF4444;
    }

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        color: var(--text-primary);
    }

    .stApp {
        background-color: var(--bg-canvas);
    }

    #MainMenu, footer, [data-testid="stDeployButton"] {
        visibility: hidden;
    }

    [data-testid="stSidebar"] {
        background-color: var(--bg-surface);
        border-right: 1px solid var(--border-subtle);
    }

    [data-testid="stMetric"] {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-subtle);
        border-radius: 8px;
        padding: 14px 16px;
    }
    [data-testid="stMetricValue"] {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 1.35rem !important;
        font-weight: 600 !important;
        color: var(--text-primary) !important;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.78rem !important;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: var(--text-muted) !important;
    }

    /* Header Bar */
    .lab-header {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-subtle);
        border-radius: 8px;
        padding: 20px 24px;
        margin-bottom: 16px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
    }
    .lab-header h1 {
        margin: 0;
        font-size: 1.35rem;
        font-weight: 600;
        letter-spacing: -0.01em;
        color: var(--text-primary);
    }
    .lab-header p {
        margin: 4px 0 0 0;
        font-size: 0.86rem;
        color: var(--text-muted);
    }
    .mono-badge {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        padding: 5px 10px;
        border-radius: 4px;
        border: 1px solid var(--border-subtle);
        background-color: var(--bg-elevated);
        color: var(--pqc-amber);
    }

    /* Minimalist Engineering Note Callouts */
    .eng-note {
        background-color: #10141B;
        border-left: 2px solid var(--ecdsa-blue);
        border-top: 1px solid var(--border-subtle);
        border-right: 1px solid var(--border-subtle);
        border-bottom: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 11px 14px;
        margin: 8px 0 16px 0;
        font-size: 0.84rem;
        line-height: 1.5;
        color: #C9D1D9;
    }
    .eng-note strong {
        color: var(--text-primary);
        font-weight: 600;
    }
    .eng-note.amber {
        border-left-color: var(--pqc-amber);
    }

    /* Animated Credit Transfer Flow */
    @keyframes packetTravel {
        0%   { left: 0%; opacity: 0.2; }
        20%  { opacity: 1; }
        80%  { opacity: 1; }
        100% { left: calc(100% - 44px); opacity: 0.2; }
    }
    @keyframes pulseBorder {
        0%, 100% { border-color: #22262E; }
        50%      { border-color: #10B981; }
    }
    .tx-flow-card {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-subtle);
        border-radius: 8px;
        padding: 18px 20px;
        margin: 12px 0 18px 0;
        animation: pulseBorder 2.4s ease-in-out 2;
    }
    .tx-flow-nodes {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 12px;
    }
    .tx-node {
        background: var(--bg-elevated);
        border: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 8px 14px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.82rem;
        text-align: center;
        min-width: 110px;
    }
    .tx-node.center {
        border-color: var(--pqc-amber);
        color: var(--pqc-amber);
    }
    .tx-track {
        flex: 1;
        height: 4px;
        background: #1E232B;
        border-radius: 2px;
        position: relative;
        overflow: hidden;
    }
    .tx-packet {
        position: absolute;
        top: -2px;
        width: 44px;
        height: 8px;
        border-radius: 4px;
        background: linear-gradient(90deg, var(--ecdsa-blue), var(--ok-emerald));
        animation: packetTravel 1.6s cubic-bezier(0.4, 0, 0.2, 1) infinite;
    }
    .tx-packet.pqc {
        background: linear-gradient(90deg, var(--pqc-amber), var(--ok-emerald));
    }
    .tx-steps {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 8px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        color: var(--ok-emerald);
        text-align: center;
    }
    .tx-step-pill {
        background: rgba(16, 185, 129, 0.08);
        border: 1px solid rgba(16, 185, 129, 0.25);
        border-radius: 4px;
        padding: 4px 6px;
    }

    /* Byte comparison bar */
    .byte-bar-wrap {
        background: var(--bg-elevated);
        border: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 12px 14px;
        margin-top: 10px;
    }
    .byte-bar-label {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.76rem;
        color: var(--text-muted);
        margin-bottom: 4px;
        display: flex;
        justify-content: space-between;
    }
    .byte-bar-bg {
        height: 8px;
        background: #1C2028;
        border-radius: 4px;
        overflow: hidden;
        margin-bottom: 10px;
    }
    .byte-bar-fill-ecdsa {
        height: 100%;
        width: 2.8%;
        min-width: 8px;
        background: var(--ecdsa-blue);
    }
    .byte-bar-fill-pqc {
        height: 100%;
        width: 100%;
        background: var(--pqc-amber);
    }

    /* AI Assistant Chat Bubble */
    .ai-msg-user {
        background: #171D26;
        border: 1px solid #263040;
        border-radius: 6px;
        padding: 10px 12px;
        margin-bottom: 8px;
        font-size: 0.84rem;
    }
    .ai-msg-bot {
        background: #12151A;
        border-left: 2px solid var(--pqc-amber);
        border-top: 1px solid var(--border-subtle);
        border-right: 1px solid var(--border-subtle);
        border-bottom: 1px solid var(--border-subtle);
        border-radius: 4px;
        padding: 10px 12px;
        margin-bottom: 12px;
        font-size: 0.84rem;
        line-height: 1.5;
    }
    /* ---- Professional polish (display only) ---- */
    .block-container { max-width: 1280px; padding-top: 2rem; padding-bottom: 3rem; }
    h1, h2, h3, h4 { letter-spacing: -0.01em; font-weight: 600; }
    h3 { font-size: 1.15rem !important; margin-top: 0.4rem; padding-bottom: 0.35rem;
         border-bottom: 1px solid var(--border-subtle); }
    [data-testid="stCaptionContainer"], .stCaption { color: var(--text-muted); line-height: 1.5; }
    [data-testid="stSidebar"] h3 { border-bottom: none; font-size: 1.05rem !important; }
    [data-testid="stSidebar"] [role="radiogroup"] label {
        padding: 8px 10px; border-radius: 6px; width: 100%;
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:hover { background-color: var(--bg-elevated); }
    .stButton > button, .stDownloadButton > button {
        border-radius: 6px; border: 1px solid var(--border-subtle);
        background-color: var(--bg-elevated); font-weight: 500; transition: border-color .15s, background-color .15s;
    }
    .stButton > button:hover { border-color: var(--ecdsa-blue); }
    .stButton > button[kind="primary"] { background-color: var(--ecdsa-blue); border-color: var(--ecdsa-blue); color: #fff; }
    [data-testid="stDataFrame"], [data-testid="stExpander"] {
        border: 1px solid var(--border-subtle); border-radius: 8px;
    }
    [data-testid="stMetric"] { box-shadow: 0 1px 2px rgba(0,0,0,.25); }
    .mode-note {
        margin: 6px 0 10px; padding: 8px 10px; font-size: 0.78rem; line-height: 1.45;
        color: var(--text-muted); background-color: var(--bg-elevated);
        border: 1px solid var(--border-subtle); border-left: 3px solid var(--pqc-amber); border-radius: 6px;
    }
    .app-footer {
        margin-top: 3rem; padding-top: 1rem; border-top: 1px solid var(--border-subtle);
        font-size: 0.78rem; color: var(--text-muted); text-align: center; line-height: 1.6;
    }
    /* ---- High-contrast text on the dark background ---- */
    .stApp, .stApp p, .stApp li, .stApp label, .stApp span,
    [data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] p,
    [data-testid="stSidebar"] label, [data-testid="stSidebar"] p, [data-testid="stSidebar"] span {
        color: var(--text-primary);
    }
    h1, h2, h3, h4, h5, h6, [data-testid="stHeading"] { color: #FFFFFF !important; }
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p,
    .stCaption, .stCaption p, .lab-header p { color: var(--text-muted) !important; }
    [data-testid="stSidebar"] [role="radiogroup"] label p { color: var(--text-primary) !important; font-weight: 500; }
    .stButton > button:disabled { color: #AEB8C6 !important; opacity: 1; background-color: var(--bg-surface); }
    .stButton > button p { color: inherit !important; }
    .stButton > button[kind="primary"] p { color: #FFFFFF !important; }
    [data-testid="stExpander"] summary p { color: var(--text-primary) !important; }
    [data-testid="stAlert"] p, [data-testid="stAlert"] div { color: var(--text-primary) !important; }
    code { color: #FDE68A; }
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * , .stCaption, .stCaption * {
        opacity: 1 !important; color: var(--text-muted) !important;
    }
    [data-testid="stCaptionContainer"] code { color: #FDE68A !important; }
    .mode-note, .mode-note strong { color: var(--text-primary); }
    </style>
    """,
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------- Session State
if "state" not in st.session_state:
    st.session_state.state = backend.new_state()
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "custom_openai_key" not in st.session_state:
    st.session_state.custom_openai_key = ""
if "ai_history" not in st.session_state:
    st.session_state.ai_history = [
        {
            "role": "assistant",
            "content": (
                "I am your **PQ-Blockchain Research Assistant**. Ask me about your live ledger, "
                "ECDSA vs. ML-DSA-44 byte expansion, Mann-Whitney U significance tests, or "
                "Bitcoin block capacity reduction."
            ),
        }
    ]

state = st.session_state.state
circulating_credits = sum(w["balance"] for w in state["wallets"].values())


def resolve_openai_key() -> str | None:
    if st.session_state.get("custom_openai_key", "").strip():
        return st.session_state["custom_openai_key"].strip()
    env_key = os.getenv("OPENAI_API_KEY")
    if env_key:
        return env_key.strip()
    try:
        secret_key = st.secrets.get("OPENAI_API_KEY")
        if secret_key:
            return str(secret_key).strip()
    except Exception:
        pass
    return None


def generate_research_ai_reply(prompt: str) -> str:
    """Context-aware assistant using live session metrics + optional OpenAI API."""
    q = prompt.lower().strip()
    wallet_count = len(state["wallets"])
    block_count = len(state["chain"]) - 1
    rejected_count = state["rejected"]
    ledger_kb = backend.storage_size_bytes(state) / 1024

    micro_rows = st.session_state.get("microbenchmark", [])
    btc_summary = st.session_state.get("last_btc_summary")

    context_snapshot = (
        f"Live Ledger: {wallet_count} wallets, {block_count} blocks, {rejected_count} rejected tx, "
        f"{ledger_kb:.2f} KB SQLite storage. Signer mode: {backend.mldsa_signing_mode()}."
    )
    if micro_rows:
        context_snapshot += f" Latest microbenchmark rows: {json.dumps(micro_rows)}."
    if btc_summary:
        context_snapshot += f" Latest Bitcoin replay summary: {json.dumps(btc_summary)}."

    api_key = resolve_openai_key()
    if api_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a concise, technical Post-Quantum Cryptography & Blockchain Research Assistant "
                            "for a Capstone project comparing ECDSA (secp256k1) and NIST FIPS 204 ML-DSA-44. "
                            f"Ground your answer in the user's live telemetry: {context_snapshot}"
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
            )
            return resp.choices[0].message.content
        except Exception:
            pass

    if any(k in q for k in ["capacity", "bitcoin", "10k", "fee", "block"]):
        if btc_summary:
            cap_ec = btc_summary["block_capacity_transactions"]["ecdsa"]
            cap_ml = btc_summary["block_capacity_transactions"]["mldsa"]
            drop = btc_summary["block_capacity_reduction_pct"]["mldsa"]
            fee_drop = btc_summary["mldsa_fee_density_drop_pct_vs_ecdsa"]
            return (
                f"**Bitcoin Workload Analysis ({btc_summary['transaction_count']:,} tx / {btc_summary['total_inputs']:,} inputs):**\n"
                f"- **Payload Expansion:** ECDSA (`105 B/input`) totals `{btc_summary['ecdsa_bytes']:,} B`, whereas ML-DSA-44 (`3,732 B/input`) expands to `{btc_summary['mldsa_bytes']:,} B` (**{btc_summary['mldsa_bytes']/btc_summary['ecdsa_bytes']:.2f}×** larger).\n"
                f"- **Block Capacity Impact:** Under a `1 MB / 4 MWU` limit, block capacity falls from **{cap_ec:,} tx/block** (ECDSA) to **{cap_ml:,} tx/block** (ML-DSA-44) — a **{drop:.1f}%** reduction.\n"
                f"- **Fee Density:** Effective fee density drops by **{fee_drop:.1f}%** (from `{btc_summary['ecdsa_fee_per_byte']:.2f}` to `{btc_summary['mldsa_fee_per_byte']:.2f} sat/vB`)."
            )
        return (
            "Across the full **10,050-transaction Bitcoin mainnet dataset** (`17,438` inputs), each ML-DSA-44 input adds "
            "`3,732 B` (`1,312 B` pubkey + `2,420 B` signature) compared to `105 B` for ECDSA (`33 B` + `72 B`). "
            "That **35.5× per-input expansion** cuts estimated 1 MB block capacity by **91.2%** (`1,644` down to `144 tx/block`) "
            "and compresses fee density by **91.2%**."
        )

    if any(k in q for k in ["mann", "whitney", "latency", "speed", "microbenchmark", "fast", "p-value"]):
        if micro_rows:
            lines = ["**Live Statistical Microbenchmark Summary:**"]
            by_op = {}
            for r in micro_rows:
                by_op.setdefault(r["Operation"], {})[r["Algorithm"]] = r
            for op, pair in by_op.items():
                if "ECDSA" in pair and "ML-DSA-44" in pair:
                    ec, ml = pair["ECDSA"], pair["ML-DSA-44"]
                    lines.append(
                        f"- **{op}:** ECDSA median `{ec['Median (ms)']:.3f} ms` vs. ML-DSA-44 `{ml['Median (ms)']:.3f} ms` "
                        f"(`{ml['Percentage Overhead']:+.1f}%`, Mann-Whitney `p = {ml['p-value']:.3g}`)."
                    )
            return "\n".join(lines)
        return (
            "In our native `liboqs` $N=1,000$ benchmarks on Apple Silicon, **ML-DSA-44 outperforms ECDSA (`secp256k1`) in CPU speed**: "
            "KeyGen is **6.7× faster** (`0.046 ms` vs `0.307 ms`), Signing is **10.7× faster** (`0.084 ms` vs `0.904 ms`), and "
            "Verification is **7.9× faster** (`0.043 ms` vs `0.337 ms`), with Mann-Whitney U $p < 0.001$."
        )

    if any(k in q for k in ["ledger", "security", "reject", "tamper", "attack", "summary", "report"]):
        return (
            f"**Current Session Telemetry Summary:**\n"
            f"- **Active Wallets:** `{wallet_count}` ({circulating_credits:,} circulating credits)\n"
            f"- **Sealed Blocks:** `{block_count}` hash-linked blocks (`{ledger_kb:.2f} KB` SQLite DB)\n"
            f"- **Rejected Attack Attempts:** `{rejected_count}` caught by the 4-stage validation pipeline "
            f"(1. Signature Integrity → 2. Public-Key Ownership → 3. Balance Solvency → 4. Monotonic Nonce Check).\n"
            f"- **Signer Backend:** `{backend.mldsa_signing_mode()}`."
        )

    if any(k in q for k in ["mitigat", "prun", "size", "storage", "why", "shor"]):
        return (
            "**Why ML-DSA-44 Bloat Happens & How Blockchains Mitigate It:**\n"
            "Shor's algorithm breaks `secp256k1` discrete logarithms in polynomial time. NIST FIPS 204 (**ML-DSA-44**) secures "
            "signatures via Module-LWE lattices, requiring `1,312 B` public keys and `2,420 B` signatures (`3,732 B` total vs `~103 B` for ECDSA).\n"
            "- **Mitigation 1 (Address Hashing):** Hash the `1,312 B` public key into a `32 B` address on-chain and reveal the full key only on spend.\n"
            "- **Mitigation 2 (SegWit Witness Pruning):** Prune historical `2,420 B` signatures from archival nodes after block finality."
        )

    return (
        f"Live lab snapshot: **{wallet_count} wallets**, **{block_count} blocks** (`{ledger_kb:.2f} KB`), "
        f"and **{rejected_count} rejected transactions** running on `{backend.mldsa_signing_mode()}`. "
        "Ask about **Bitcoin block capacity**, **Mann-Whitney U latency results**, **storage mitigation**, or **ledger security logs**."
    )


# ----------------------------------------------------------------- Sidebar Navigation & AI Drawer
BITCOIN_BENCHMARK_PAGE = "Real Bitcoin Dataset Benchmark (10k Tx)"
BENCHMARK_RESULTS_PAGE = "Benchmark Results"
PAGES = [
    "Overview",
    "Send Credits & Dual-Sign",
    "Ledger Explorer",
    "View performance",
    BITCOIN_BENCHMARK_PAGE,
    BENCHMARK_RESULTS_PAGE,
]

with st.sidebar:
    st.markdown("### PQ Blockchain Lab")
    st.caption("ECDSA (secp256k1) vs. ML-DSA-44 (FIPS 204)")
    st.divider()

    s1, s2 = st.columns(2)
    s1.metric("Wallets", len(state["wallets"]))
    s2.metric("Blocks", len(state["chain"]) - 1)
    s3, s4 = st.columns(2)
    s3.metric("Rejected", state["rejected"])
    s4.metric("DB Size", f"{backend.storage_size_bytes(state)/1024:.1f} KB")

    st.divider()
    page = st.radio("Navigation", PAGES, label_visibility="collapsed")
    st.divider()
    _mode = backend.mldsa_signing_mode()
    st.caption(f"Backend: `{_mode}`")
    if any(k in _mode.lower() for k in ("simulated", "mock", "fallback")):
        st.markdown(
            '<div class="mode-note">ML-DSA is running in <strong>simulated</strong> mode. '
            'Its timings here are illustrative only. Use the Bitcoin benchmark page for measured results.</div>',
            unsafe_allow_html=True,
        )

    with st.expander("Research AI Assistant", expanded=False):
        key_active = resolve_openai_key() is not None
        st.caption(
            f"Mode: **{'Live OpenAI LLM' if key_active else 'Built-in Telemetry Engine'}** · Reads your live ledger & benchmark metrics."
        )
        with st.expander("API Key Settings (Optional)", expanded=False):
            st.caption("Paste an OpenAI key for this session, or save permanently in `.streamlit/secrets.toml`.")
            entered_key = st.text_input(
                "OpenAI API Key",
                value=st.session_state.custom_openai_key,
                type="password",
                placeholder="sk-proj-...",
                label_visibility="collapsed",
            )
            if entered_key != st.session_state.custom_openai_key:
                st.session_state.custom_openai_key = entered_key
                st.rerun()

        starter = st.selectbox(
            "Quick prompts",
            [
                "Select a question...",
                "Summarize my live ledger & security logs",
                "Why does ML-DSA-44 cut Bitcoin block capacity?",
                "Explain the Mann-Whitney U latency results",
                "How can blockchains mitigate 3,732 B signature bloat?",
            ],
            label_visibility="collapsed",
        )
        user_q = st.text_input("Ask a question", placeholder="e.g. Compare fee density drop...")
        if st.button("Ask AI", width="stretch"):
            final_q = user_q.strip() if user_q.strip() else (starter if starter != "Select a question..." else "")
            if final_q:
                st.session_state.ai_history.append({"role": "user", "content": final_q})
                reply = generate_research_ai_reply(final_q)
                st.session_state.ai_history.append({"role": "assistant", "content": reply})
                st.rerun()

        for msg in st.session_state.ai_history[-4:]:
            css_cls = "ai-msg-user" if msg["role"] == "user" else "ai-msg-bot"
            prefix = "You: " if msg["role"] == "user" else "AI: "
            st.markdown(f'<div class="{css_cls}"><strong>{prefix}</strong>{msg["content"]}</div>', unsafe_allow_html=True)


def show_time(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def wallet_rows() -> list[dict]:
    rows = []
    for wallet in state["wallets"].values():
        algorithm = wallet["algorithm"]
        public_key = wallet["public_keys"][algorithm]
        rows.append(
            {
                "Wallet": wallet["name"],
                "Algorithm": algorithm,
                "Public Key": f"{public_key[:20]}… ({len(public_key) // 2:,} B)",
                "Nonce": wallet["obj"].nonce,
                "Balance": f"{wallet['balance']:,}",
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
                        "Auth Overhead / Input": "105 B",
                        "Security Level": "128-bit classical (Shor-vulnerable)",
                    },
                    {
                        "Algorithm": "ML-DSA-44 (FIPS 204)",
                        "Public Key": "1,312 B",
                        "Signature": "2,420 B",
                        "Auth Overhead / Input": "3,732 B (35.5×)",
                        "Security Level": "NIST Level 2 post-quantum",
                    },
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        st.markdown(
            "**How overhead is calculated:** For every transaction input, modeled authentication overhead equals "
            "`input_count × (public_key_bytes + signature_bytes)`. Bitcoin block capacity assumes a `1,000,000 B` / "
            "`4,000,000 WU` ceiling at `4 WU` per modeled byte."
        )


# ----------------------------------------------------------------- PAGE 1: Overview & Wallets
if page == "Overview":
    st.markdown(
        f"""
        <div class="lab-header">
          <div>
            <h1>Post-Quantum Blockchain Workbench</h1>
            <p>Empirical evaluation of ECDSA (secp256k1) vs. NIST FIPS 204 (ML-DSA-44) across live transactions, storage, and Bitcoin mainnet workloads.</p>
          </div>
          <span class="mono-badge">{backend.mldsa_signing_mode()}</span>
        </div>
        <div class="eng-note">
          <strong>What this workbench does:</strong> Traditional blockchains rely on ECDSA (<code>secp256k1</code>), which Shor's quantum algorithm can break.
          This lab lets you provision classical and post-quantum (<code>ML-DSA-44</code>) wallets, execute real signed transfers into a SHA-256 SQLite ledger,
          test forgery/replay defenses, and replay <strong>10,050 genuine Bitcoin mainnet transactions</strong> to measure storage and block-capacity trade-offs.
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Active Wallets", len(state["wallets"]))
    c2.metric("Validated Blocks", len(state["chain"]) - 1)
    c3.metric("Rejected Attacks", state["rejected"])
    c4.metric("Circulating Credits", f"{circulating_credits:,}")

    st.markdown("### Wallet Registry & Provisioning")
    col_seed, col_create = st.columns([1, 2])

    with col_seed:
        with st.container(border=True):
            st.markdown("**Quick Sandbox Setup**")
            st.caption("Generates three pre-funded accounts (Alice, Bob, Charlie) with dual ECDSA & ML-DSA-44 keypairs so you can immediately test transfers and attacks.")
            if st.button("Seed Sample Wallets", type="primary", width="stretch"):
                with st.spinner("Generating keypairs..."):
                    backend.create_sample_wallets(state)
                st.toast("Alice, Bob, and Charlie provisioned.")
                st.rerun()

    with col_create:
        with st.container(border=True):
            st.markdown("**Create Custom Wallet**")
            st.caption("Generates a fresh keypair (`33 B` public key for ECDSA vs. `1,312 B` for ML-DSA-44) initialized at nonce `0` with `1,000` test credits.")
            w1, w2, w3 = st.columns([2, 2, 1])
            name = w1.text_input("Wallet identifier", placeholder="e.g. Majeed", label_visibility="collapsed")
            algorithm = w2.selectbox("Algorithm", backend.ALGORITHMS, label_visibility="collapsed")
            if w3.button("Create", width="stretch"):
                try:
                    result = backend.create_wallet(state, name, algorithm=algorithm)
                except (ImportError, OSError, RuntimeError, ValueError) as error:
                    st.error(f"Creation failed: {error}")
                else:
                    if result["ok"]:
                        st.toast(result["message"])
                        st.rerun()
                    else:
                        st.error(result["message"])

    if state["wallets"]:
        show_wallet_table()
    else:
        st.info("No wallets provisioned yet. Click **Seed Sample Wallets** or create a custom wallet above.")


# ----------------------------------------------------------------- PAGE 2: Send Credits & Dual-Sign
elif page == "Send Credits & Dual-Sign":
    st.markdown(
        """
        <div class="lab-header">
          <div>
            <h1>Signed Credit Transfer & Dual-Sign Race</h1>
            <p>Execute canonical JSON transactions through the 4-stage validation pipeline and inspect byte/latency trade-offs.</p>
          </div>
          <span class="mono-badge">4-Stage Fail-Fast Gate</span>
        </div>
        <div class="eng-note">
          <strong>How a transaction is sealed:</strong> Every transfer is serialized into deterministic UTF-8 JSON, signed with the sender's private key,
          and verified across four gates (<strong>1. Signature Integrity → 2. Key Ownership → 3. Balance Check → 4. Monotonic Nonce</strong>) before being committed into a new SHA-256 block.
        </div>
        """,
        unsafe_allow_html=True,
    )

    names = list(state["wallets"])
    if len(names) < 2:
        with st.container(border=True):
            st.warning("At least two wallets are required to execute a transfer.")
            if st.button("Seed Alice, Bob and Charlie", type="primary"):
                backend.create_sample_wallets(state)
                st.rerun()
    else:
        left, right = st.columns([1, 1.15])

        with left:
            with st.container(border=True):
                st.markdown("**Transaction Builder**")
                st.caption("Choose sender, recipient, credit amount, and signature scheme. Enable Dual-Sign Race to benchmark both algorithms simultaneously on the exact same payload.")
                sender = st.selectbox(
                    "Sender",
                    names,
                    format_func=lambda n: f"{n} ({state['wallets'][n]['balance']:,} credits)",
                )
                receiver = st.selectbox("Receiver", [n for n in names if n != sender])
                amount = st.number_input("Amount (credits)", min_value=1, value=25, step=1)
                algorithms = list(state["wallets"][sender]["obj"].keys)
                algorithm = st.radio("Active Signing Algorithm", algorithms, horizontal=True)
                compare_algorithms = st.toggle(
                    "Dual-Sign Side-by-Side Race (ECDSA vs. ML-DSA-44)",
                    value=True,
                )

                if st.button("Sign, Validate & Commit Block", type="primary", width="stretch"):
                    progress_box = st.empty()
                    stages = [
                        (25, "1/4 Serializing canonical UTF-8 JSON payload..."),
                        (55, f"2/4 Generating {algorithm} digital signature..."),
                        (80, "3/4 Running 4-stage security verification pipeline..."),
                        (100, "4/4 Sealing SHA-256 hash-linked block in SQLite..."),
                    ]
                    for pct, label in stages:
                        progress_box.progress(pct, text=label)
                        time.sleep(0.14)
                    try:
                        st.session_state.last_result = backend.send_transaction(
                            state, sender, receiver, amount, algorithm
                        )
                    except (ValueError, RuntimeError, OSError) as error:
                        st.session_state.last_result = {
                            "ok": False,
                            "message": f"Transaction failed: {error}",
                        }
                    progress_box.empty()
                    st.rerun()

        with right:
            with st.container(border=True):
                st.markdown("**Live Execution & Packet Telemetry**")
                st.caption("Displays animated block propagation, signature byte footprint, and signing/verification latency for your latest transfer.")
                result = st.session_state.last_result
                if result is None:
                    st.info("Submit a transfer on the left to observe live cryptographic sealing.")
                elif not result["ok"]:
                    st.error("Rejected: " + result["message"])
                else:
                    tx = result["transaction"]
                    pkt_cls = "tx-packet pqc" if tx["algorithm"] == "ML-DSA-44" else "tx-packet"
                    block_num = len(state["chain"]) - 1
                    st.markdown(
                        f"""
                        <div class="tx-flow-card">
                          <div class="tx-flow-nodes">
                            <div class="tx-node">{tx['sender']}<br><span style="color:#C5CEDA;font-size:0.7rem;">-{tx['amount']} cr</span></div>
                            <div class="tx-track"><div class="{pkt_cls}"></div></div>
                            <div class="tx-node center">Block #{block_num}<br><span style="font-size:0.7rem;">{tx['algorithm']}</span></div>
                            <div class="tx-track"><div class="{pkt_cls}"></div></div>
                            <div class="tx-node">{tx['receiver']}<br><span style="color:#10B981;font-size:0.7rem;">+{tx['amount']} cr</span></div>
                          </div>
                          <div class="tx-steps">
                            <div class="tx-step-pill">✓ JSON Canonical</div>
                            <div class="tx-step-pill">✓ Sig Verified</div>
                            <div class="tx-step-pill">✓ Key Bound</div>
                            <div class="tx-step-pill">✓ Nonce #{tx['nonce']}</div>
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    m1, m2, m3 = st.columns(3)
                    m1.metric("Signature Bytes", f"{result['signature_bytes']:,} B")
                    m2.metric("Sign Latency", f"{result['sign_ms']:.3f} ms")
                    m3.metric("Verify Latency", f"{result['verify_ms']:.3f} ms")

                    with st.expander("Inspect Sealed Transaction Payload"):
                        st.json(
                            {
                                "sender": tx["sender"],
                                "receiver": tx["receiver"],
                                "amount": tx["amount"],
                                "nonce": tx["nonce"],
                                "timestamp": show_time(tx["timestamp"]),
                                "algorithm": tx["algorithm"],
                                "public_key": tx["public_key"][:24] + "…",
                                "signature": tx["signature"][:24] + "…",
                            }
                        )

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

            st.markdown("### Side-by-Side Payload Comparison (ECDSA vs. ML-DSA-44)")
            st.caption("Notice the core trade-off: ML-DSA-44 signs and verifies faster in native C, but requires 35.5× more bytes per transaction.")
            c1, c2 = st.columns(2)
            for column, name in ((c1, "ECDSA"), (c2, "ML-DSA-44")):
                with column:
                    with st.container(border=True):
                        values = comparison[name]
                        accent = "#3B82F6" if name == "ECDSA" else "#F59E0B"
                        st.markdown(f"<span style='color:{accent};font-weight:600;'>{name}</span>", unsafe_allow_html=True)
                        k1, k2, k3 = st.columns(3)
                        k1.metric("PubKey", f"{values['Public key size']:,} B")
                        k2.metric("Signature", f"{values['Signature size']:,} B")
                        k3.metric("Total Auth", f"{values['Total auth overhead']:,} B")
                        l1, l2 = st.columns(2)
                        l1.metric("Sign Time", f"{values['Sign latency (ms)']:.3f} ms")
                        l2.metric("Verify Time", f"{values['Verify latency (ms)']:.3f} ms")
                        st.caption(f"Hex preview: `{values['Signature preview']}…`")

            st.markdown(
                """
                <div class="byte-bar-wrap">
                  <div class="byte-bar-label"><span>ECDSA Total Auth Footprint (Public Key + Signature)</span><span>~103–105 B (1.0×)</span></div>
                  <div class="byte-bar-bg"><div class="byte-bar-fill-ecdsa"></div></div>
                  <div class="byte-bar-label"><span>ML-DSA-44 Total Auth Footprint (Public Key + Signature)</span><span>3,732 B (35.5× larger)</span></div>
                  <div class="byte-bar-bg"><div class="byte-bar-fill-pqc"></div></div>
                </div>
                """,
                unsafe_allow_html=True,
            )


# ----------------------------------------------------------------- PAGE 3: Ledger & Tamper Lab
elif page == "Ledger Explorer":
    st.markdown(
        """
        <div class="lab-header">
          <div>
            <h1>Hash-Linked Ledger & Red-Team Tamper Lab</h1>
            <p>Inspect SQLite-persisted blocks and simulate cryptographic forgery, replay, spoofing, and storage tampering.</p>
          </div>
          <span class="mono-badge">SHA-256 Chain Integrity</span>
        </div>
        <div class="eng-note amber">
          <strong>What each security test proves:</strong>
          <strong>(1) Tamper Payload</strong> modifies the transfer amount after signing (caught by signature verification);
          <strong>(2) Replay Nonce</strong> re-submits an already-confirmed transaction (caught by monotonic nonce tracking);
          <strong>(3) Spoof Key</strong> signs with an attacker's key (caught by sender-to-public-key ownership binding);
          <strong>(4) Corrupt SQLite Block</strong> alters historical disk data without updating hashes (caught by <em>Verify Full Chain Integrity</em>).
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### Red-Team Security & Tamper Simulator")
    attack_names = list(state["wallets"])
    if len(attack_names) >= 2:
        with st.container(border=True):
            s1, s2, s3 = st.columns(3)
            attack_sender = s1.selectbox("Target Sender", attack_names, key="attack_sender")
            attack_receiver = s2.selectbox(
                "Target Receiver",
                [n for n in attack_names if n != attack_sender],
                key="attack_receiver",
            )
            attack_algorithm = s3.selectbox(
                "Algorithm",
                list(state["wallets"][attack_sender]["obj"].keys),
                key="attack_algorithm",
            )

            b1, b2, b3, b4 = st.columns(4)
            if b1.button("1. Tamper Payload", width="stretch"):
                res = backend.simulate_tampered_amount(state, attack_sender, attack_receiver, attack_algorithm)
                st.error(res["message"])
            if b2.button("2. Replay Nonce", width="stretch"):
                res = backend.simulate_nonce_replay(state)
                st.error(res["message"])
            if b3.button("3. Spoof Key", width="stretch"):
                res = backend.simulate_key_spoofing(state, attack_sender, attack_receiver, attack_algorithm)
                st.error(res["message"])
            if b4.button("4. Corrupt SQLite Block", width="stretch"):
                res = backend.corrupt_sqlite_block_record(state)
                if res["ok"]:
                    st.session_state["tampered_block"] = res["block_index"]
                    st.warning(res["message"])
                else:
                    st.info(res["message"])

            v1, v2 = st.columns(2)
            if v1.button("Verify Full Chain Integrity", type="primary", width="stretch"):
                with st.spinner("Recomputing SHA-256 block hashes..."):
                    time.sleep(0.2)
                    problems = backend.verify_chain(state)
                if problems:
                    st.error("Tampering detected:\n\n" + "\n\n".join(problems))
                else:
                    st.success("Chain verified: all block hashes and previous-hash links match.")
            if v2.button("Restore / Reset Clean Chain", width="stretch"):
                res = backend.reset_demo_chain(state)
                st.session_state.pop("tampered_block", None)
                st.success(res["message"])
                st.rerun()
    else:
        st.info("Seed or create at least two wallets on the Overview tab to run security simulations.")

    chain = backend.get_chain(state)
    transactions = [
        {
            "Block": block["index"],
            "Time": show_time(block["timestamp"]),
            "Source": tx.get("source", "Wallet"),
            "Sender": tx["sender"],
            "Receiver": tx["receiver"],
            "Amount": tx["amount"],
            "Algorithm": tx["algorithm"],
            "Nonce": tx["nonce"],
            "Sig Bytes": len(bytes.fromhex(tx["signature"])),
            "Public Key": tx["public_key"][:16] + "…",
        }
        for block in chain
        for tx in block["transactions"]
    ]

    st.markdown("### Confirmed Transaction Ledger")
    st.caption("Every row below passed all four validation gates and is permanently linked inside a block.")
    if transactions:
        st.dataframe(pd.DataFrame(transactions), width="stretch", hide_index=True)
    else:
        st.caption("No confirmed transactions yet.")

    st.markdown("### Block Explorer")
    st.caption("Expand any block to inspect its cryptographic `previous_hash` pointer and SHA-256 `block_hash`.")
    tampered_block = st.session_state.get("tampered_block")
    for block in reversed(chain):
        prefix = "⚠️ TAMPERED · " if tampered_block == block["index"] else ""
        title = (
            f"{prefix}Block #{block['index']}  |  {len(block['transactions'])} tx  "
            f"|  hash {block['hash'][:16]}…"
        )
        with st.expander(title):
            st.caption(f"Timestamp: {show_time(block['timestamp'])}")
            st.code(f"previous_hash: {block['previous_hash']}\nblock_hash:    {block['hash']}")
            for tx in block["transactions"]:
                st.write(
                    f"`{tx['sender']}` → `{tx['receiver']}` : **{tx['amount']} credits** "
                    f"(`{tx['algorithm']}`, nonce `{tx['nonce']}`)"
                )


# ----------------------------------------------------------------- PAGE 4: Performance & Stats
elif page == "View performance":
    st.markdown(
        """
        <div class="lab-header">
          <div>
            <h1>Statistical Microbenchmark & SQLite Storage Growth</h1>
            <p>Non-parametric latency evaluation (Medians, IQR, 95% Bootstrap CI, Mann-Whitney U) and disk persistence scaling.</p>
          </div>
          <span class="mono-badge">N ≥ 1,000 Protocol</span>
        </div>
        <div class="eng-note">
          <strong>Why we use non-parametric statistics:</strong> OS background tasks create right-tail latency spikes that distort averages.
          We discard initial warm-up runs, measure nanosecond timings via <code>perf_counter_ns()</code>, and report <strong>Medians</strong>,
          <strong>Interquartile Ranges (IQR)</strong>, <strong>95% Bootstrap Confidence Intervals</strong>, and two-sided <strong>Mann-Whitney U</strong> p-values.
        </div>
        """,
        unsafe_allow_html=True,
    )

    show_crypto_methodology()

    col_bench, col_store = st.columns([1.25, 1])
    with col_bench:
        with st.container(border=True):
            st.markdown("**Controlled Cryptographic Microbenchmark**")
            st.caption("Times KeyGen, Sign, and Verify across N iterations and tests statistical significance (p < 0.05).")
            b1, b2, b3 = st.columns([1, 1, 1.2])
            n_iterations = b1.number_input("Measured Runs (N)", min_value=100, value=1000, step=100)
            warmup_runs = b2.number_input("Warm-up Runs", min_value=0, value=100, step=50)
            b3.markdown("<br>", unsafe_allow_html=True)
            if b3.button("Run Benchmark", type="primary", width="stretch"):
                with st.spinner(f"Executing {n_iterations + warmup_runs:,} iterations per operation..."):
                    try:
                        st.session_state.microbenchmark = backend.run_statistical_microbenchmark(
                            int(n_iterations), int(warmup_runs)
                        )
                    except (RuntimeError, OSError, ValueError) as error:
                        st.error(f"Benchmark failed: {error}")

            if "microbenchmark" in st.session_state:
                micro_df = pd.DataFrame(st.session_state.microbenchmark)
                st.dataframe(micro_df, width="stretch", hide_index=True)
                d1, d2 = st.columns(2)
                d1.download_button(
                    "Export CSV",
                    micro_df.to_csv(index=False).encode("utf-8"),
                    file_name="statistical_microbenchmark.csv",
                    mime="text/csv",
                    width="stretch",
                )
                d2.download_button(
                    "Export JSON",
                    micro_df.to_json(orient="records", indent=2).encode("utf-8"),
                    file_name="statistical_microbenchmark.json",
                    mime="application/json",
                    width="stretch",
                )

    with col_store:
        with st.container(border=True):
            st.markdown("**SQLite Ledger File Growth**")
            st.caption("Commits batches of real signed transactions into SQLite to measure actual on-disk database bloat.")
            if st.button("Measure SQLite Growth", width="stretch"):
                with st.spinner("Persisting test chains to SQLite..."):
                    st.session_state.sqlite_growth = backend.measure_sqlite_growth()
            if "sqlite_growth" in st.session_state:
                growth_df = st.session_state.sqlite_growth
                st.dataframe(growth_df, width="stretch", hide_index=True)
                fig_growth = px.line(
                    growth_df,
                    x="Committed transactions",
                    y="SQLite size (KB)",
                    color="Algorithm",
                    markers=True,
                    color_discrete_map={"ECDSA": "#3B82F6", "ML-DSA-44": "#F59E0B"},
                )
                fig_growth.update_layout(
                    paper_bgcolor="#12151A",
                    plot_bgcolor="#12151A",
                    font_color="#F0F3F6",
                    height=260,
                    margin=dict(l=10, r=10, t=20, b=10),
                )
                st.plotly_chart(fig_growth, width="stretch")

    df = pd.DataFrame(backend.get_benchmark_results())
    if not df.empty:
        c_left, c_right = st.columns(2)
        with c_left:
            time_chart = px.bar(
                df[df["operation"].isin(["Key generation", "Signing", "Verification"])],
                x="operation",
                y="median_ms",
                color="algorithm",
                barmode="group",
                title="Checked-In Median Operation Latency (ms)",
                labels={"operation": "", "median_ms": "Median (ms)"},
                color_discrete_map={"ECDSA": "#3B82F6", "ML-DSA-44": "#F59E0B"},
            )
            time_chart.update_layout(paper_bgcolor="#12151A", plot_bgcolor="#12151A", font_color="#F0F3F6")
            st.plotly_chart(time_chart, width="stretch")

        with c_right:
            sizes = df.drop_duplicates("algorithm")[["algorithm", "signature_bytes"]].rename(
                columns={"signature_bytes": "bytes"}
            )
            sizes["measurement"] = "Signature Only"
            overhead = df.drop_duplicates("algorithm")[["algorithm", "block_overhead_bytes"]].rename(
                columns={"block_overhead_bytes": "bytes"}
            )
            overhead["measurement"] = "PubKey + Signature"
            size_chart = px.bar(
                pd.concat([sizes, overhead], ignore_index=True),
                x="measurement",
                y="bytes",
                color="algorithm",
                barmode="group",
                title="Cryptographic Payload Size (Bytes)",
                labels={"measurement": "", "bytes": "Bytes"},
                color_discrete_map={"ECDSA": "#3B82F6", "ML-DSA-44": "#F59E0B"},
            )
            size_chart.update_layout(paper_bgcolor="#12151A", plot_bgcolor="#12151A", font_color="#F0F3F6")
            st.plotly_chart(size_chart, width="stretch")


# ----------------------------------------------------------------- PAGE 5: Bitcoin Mainnet Replay

elif page == BENCHMARK_RESULTS_PAGE:
    results_dir = Path(ROOT) / "data" / "bitcoin_full_dataset_benchmark_orin"

    paired_path = results_dir / "paired_statistical_summary.csv"
    stats_path = results_dir / "statistical_summary.csv"
    storage_path = results_dir / "storage_growth.csv"
    raw_path = results_dir / "raw_measurements.csv"

    st.markdown(
        """
        <div class="lab-header">
            <div>
                <h1>Comparative Performance Analysis</h1>
                <p>ECDSA (secp256k1) vs. ML-DSA-44 · Bitcoin Transaction Dataset</p>
            </div>
            <span class="mono-badge">10,050 Transactions</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    required_paths = [paired_path, stats_path, storage_path]
    missing_files = [path.name for path in required_paths if not path.exists()]
    if missing_files:
        st.error("Missing benchmark result file(s): " + ", ".join(missing_files))
        st.stop()

    paired = pd.read_csv(paired_path)
    stats = pd.read_csv(stats_path)
    storage = pd.read_csv(storage_path)

    # ---------------------------------------------------------
    # BENCHMARK CONFIGURATION
    # ---------------------------------------------------------

    st.markdown("### Benchmark Configuration")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Transactions Analyzed", "10,050")
    c2.metric("Source Blocks", "153")
    c3.metric("Signature Algorithms", "2")
    c4.metric("Total Measurements", "202,530")

    st.caption(
        "Experimental protocol: five measured passes per algorithm, "
        "preceded by 20 warm-up runs. Execution time was recorded using "
        "Python's high-resolution perf_counter_ns() timer."
    )

    st.divider()

    # ---------------------------------------------------------
    # CRYPTOGRAPHIC PERFORMANCE SUMMARY
    # ---------------------------------------------------------

    st.markdown("### Cryptographic Operation Performance")

    operation_names = {
        "key_generation": "Key Generation",
        "signing": "Signing",
        "verification": "Verification",
    }

    for _, row in paired.iterrows():
        operation = operation_names.get(
            row["operation"], row["operation"].replace("_", " ").title()
        )

        with st.container(border=True):
            st.markdown(f"**{operation}**")
            a, b, c = st.columns(3)

            a.metric(
                "ECDSA Median",
                f"{row['ecdsa_median_ns'] / 1_000_000:.4f} ms",
            )
            b.metric(
                "ML-DSA-44 Median",
                f"{row['mldsa44_median_ns'] / 1_000_000:.4f} ms",
            )
            c.metric(
                "ECDSA / ML-DSA-44 Speedup",
                f"{row['median_paired_speedup']:.2f}×",
            )

    st.caption(
        "Speedup is calculated as ECDSA execution time divided by "
        "ML-DSA-44 execution time. Values above 1.0× indicate lower "
        "execution time for ML-DSA-44."
    )

    st.divider()

    # ---------------------------------------------------------
    # EXECUTION-TIME COMPARISON
    # ---------------------------------------------------------

    st.markdown("### Execution-Time Comparison by Algorithm")
    st.caption(
        "Median execution times are calculated from paired block-level "
        "measurements across 153 source blocks. Lower values indicate "
        "faster execution."
    )

    performance_data = []
    for _, row in paired.iterrows():
        operation = operation_names.get(
            row["operation"], row["operation"].replace("_", " ").title()
        )
        performance_data.extend(
            [
                {
                    "Operation": operation,
                    "Algorithm": "ECDSA",
                    "Median Time (ms)": row["ecdsa_median_ns"] / 1_000_000,
                },
                {
                    "Operation": operation,
                    "Algorithm": "ML-DSA-44",
                    "Median Time (ms)": row["mldsa44_median_ns"] / 1_000_000,
                },
            ]
        )

    performance_df = pd.DataFrame(performance_data)
    performance_chart = px.bar(
        performance_df,
        x="Operation",
        y="Median Time (ms)",
        color="Algorithm",
        barmode="group",
        text_auto=".4f",
        color_discrete_map={
            "ECDSA": "#3B82F6",
            "ML-DSA-44": "#F59E0B",
        },
        title="Paired Median Execution Time by Operation",
    )
    performance_chart.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#F0F3F6"),
        legend_title_text="Signature Algorithm",
        margin=dict(l=20, r=20, t=60, b=20),
        height=430,
    )
    st.plotly_chart(performance_chart, width="stretch")

    st.divider()

    # ---------------------------------------------------------
    # PAIRED STATISTICAL ANALYSIS
    # ---------------------------------------------------------

    st.markdown("### Paired Statistical Analysis")
    st.caption(
        "Paired block-level median comparisons across 153 source blocks. "
        "95% confidence intervals use 10,000 bootstrap resamples. "
        "Statistical significance was evaluated using the Wilcoxon "
        "signed-rank test."
    )

    statistical_display = paired[
        [
            "operation",
            "paired_block_count",
            "median_paired_difference_ns",
            "median_paired_speedup",
            "speedup_95ci_lower",
            "speedup_95ci_upper",
            "wilcoxon_p_value",
        ]
    ].copy()

    statistical_display["operation"] = statistical_display["operation"].map(
        operation_names
    )
    statistical_display.columns = [
        "Operation",
        "Paired Blocks",
        "Median Difference (ms)",
        "Median Speedup",
        "95% CI Lower",
        "95% CI Upper",
        "Wilcoxon p-value",
    ]
    statistical_display["Median Difference (ms)"] = (
        statistical_display["Median Difference (ms)"] / 1_000_000
    ).map(lambda value: f"{value:.4f} ms")
    statistical_display["Median Speedup"] = statistical_display[
        "Median Speedup"
    ].map(lambda value: f"{value:.2f}×")
    statistical_display["95% CI Lower"] = statistical_display[
        "95% CI Lower"
    ].map(lambda value: f"{value:.3f}×")
    statistical_display["95% CI Upper"] = statistical_display[
        "95% CI Upper"
    ].map(lambda value: f"{value:.3f}×")
    statistical_display["Wilcoxon p-value"] = statistical_display[
        "Wilcoxon p-value"
    ].map(lambda value: f"{value:.3e}")

    st.dataframe(
        statistical_display,
        width="stretch",
        hide_index=True,
    )

    st.divider()

    # ---------------------------------------------------------
    # PUBLIC KEY AND SIGNATURE SIZE COMPARISON
    # ---------------------------------------------------------

    st.markdown("### Public Key and Signature Size Comparison")
    st.caption(
        "Compares the average public key and digital signature sizes "
        "for ECDSA and ML-DSA-44. Larger values indicate greater "
        "cryptographic data-storage requirements."
    )

    size_data = []
    for _, row in storage.iterrows():
        size_data.extend(
            [
                {
                    "Algorithm": row["algorithm"],
                    "Component": "Public Key",
                    "Size (bytes)": row["mean_public_key_bytes"],
                },
                {
                    "Algorithm": row["algorithm"],
                    "Component": "Digital Signature",
                    "Size (bytes)": row["mean_signature_bytes"],
                },
            ]
        )

    size_df = pd.DataFrame(size_data)
    size_chart = px.bar(
        size_df,
        x="Component",
        y="Size (bytes)",
        color="Algorithm",
        barmode="group",
        text_auto=".0f",
        color_discrete_map={
            "ECDSA": "#3B82F6",
            "ML-DSA-44": "#F59E0B",
        },
        title="Average Public Key and Digital Signature Sizes (Bytes)",
    )
    size_chart.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#F0F3F6"),
        legend_title_text="Signature Algorithm",
        height=400,
        margin=dict(l=20, r=20, t=60, b=20),
    )
    st.plotly_chart(size_chart, width="stretch")

    st.divider()

    # ---------------------------------------------------------
    # DATABASE STORAGE EVALUATION
    # ---------------------------------------------------------

    st.markdown("### Database Storage Evaluation")
    st.caption(
        "Compares the SQLite database files produced by the dataset-backed "
        "storage experiment. File size includes database records and SQLite "
        "storage overhead; it is not a measurement of Bitcoin mainnet growth."
    )

    storage_chart = px.bar(
        storage,
        x="algorithm",
        y="database_size_mb",
        color="algorithm",
        text_auto=".2f",
        color_discrete_map={
            "ECDSA": "#3B82F6",
            "ML-DSA-44": "#F59E0B",
        },
        labels={
            "algorithm": "Signature Algorithm",
            "database_size_mb": "Database Size (MiB)",
        },
        title="SQLite Database Size Comparison",
    )
    storage_chart.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#F0F3F6"),
        showlegend=False,
        height=400,
        margin=dict(l=20, r=20, t=60, b=20),
    )
    st.plotly_chart(storage_chart, width="stretch")

    storage_display = storage[
        [
            "algorithm",
            "transaction_count",
            "database_size_mb",
            "mean_signature_bytes",
            "mean_public_key_bytes",
            "chain_valid",
        ]
    ].copy()
    storage_display.columns = [
        "Algorithm",
        "Transactions",
        "Database Size (MiB)",
        "Mean Signature (Bytes)",
        "Mean Public Key (Bytes)",
        "Chain Valid",
    ]
    st.dataframe(
        storage_display,
        width="stretch",
        hide_index=True,
    )

    if len(storage) >= 2:
        size_by_algorithm = storage.set_index("algorithm")["database_size_mb"]
        if "ECDSA" in size_by_algorithm.index and "ML-DSA-44" in size_by_algorithm.index:
            ecdsa_size = float(size_by_algorithm["ECDSA"])
            mldsa_size = float(size_by_algorithm["ML-DSA-44"])
            if ecdsa_size > 0:
                st.metric(
                    "ML-DSA-44 / ECDSA Database Size",
                    f"{mldsa_size / ecdsa_size:.2f}×",
                )

    st.divider()

    # ---------------------------------------------------------
    
    # ---------------------------------------------------------
    # DETAILED RESULTS AND DOWNLOADS
    # ---------------------------------------------------------

    st.markdown("### Detailed Statistical Summary")

    stats_display = stats.copy()

    # Convert all execution-time values from nanoseconds to milliseconds
    ns_columns = [
        "mean_ns",
        "median_ns",
        "std_dev_ns",
        "min_ns",
        "max_ns",
        "median_95ci_lower_ns",
        "median_95ci_upper_ns",
    ]

    for column in ns_columns:
        if column in stats_display.columns:
            stats_display[column] = (
                stats_display[column] / 1_000_000
            ).round(4)

    stats_display = stats_display.rename(columns={
        "algorithm": "Algorithm",
        "operation": "Operation",
        "measurement_count": "Measurements",
        "mean_ns": "Mean (ms)",
        "median_ns": "Median (ms)",
        "std_dev_ns": "Std. Dev. (ms)",
        "min_ns": "Minimum (ms)",
        "max_ns": "Maximum (ms)",
        "median_95ci_lower_ns": "Median 95% CI Lower (ms)",
        "median_95ci_upper_ns": "Median 95% CI Upper (ms)",
        "mann_whitney_u": "Mann-Whitney U",
        "p_value": "P-value",
        "speedup_vs_ecdsa": "Speedup vs ECDSA",
    })

    if "P-value" in stats_display.columns:
        stats_display["P-value"] = stats_display["P-value"].map(
            lambda value: f"{float(value):.3e}"
        )

    if "Speedup vs ECDSA" in stats_display.columns:
        stats_display["Speedup vs ECDSA"] = stats_display["Speedup vs ECDSA"].map(
            lambda value: f"{float(value):.2f}×"
        )

    st.dataframe(
        stats_display,
        width="stretch",
        hide_index=True,
    )

    st.divider()

    # ---------------------------------------------------------
    # DOWNLOAD BENCHMARK DATA
    # ---------------------------------------------------------

    st.markdown("### Download Benchmark Data")

    raw_path = results_dir / "raw_measurements.csv"

    d1, d2, d3 = st.columns(3)

    d1.download_button(
        "Download Paired Results",
        data=paired.to_csv(index=False).encode("utf-8"),
        file_name="paired_statistical_summary.csv",
        mime="text/csv",
        width="stretch",
    )

    d2.download_button(
        "Download Statistical Summary",
        data=stats.to_csv(index=False).encode("utf-8"),
        file_name="statistical_summary.csv",
        mime="text/csv",
        width="stretch",
    )

    if raw_path.exists():
        d3.download_button(
            "Download Raw Measurements",
            data=raw_path.read_bytes(),
            file_name="raw_measurements.csv",
            mime="text/csv",
            width="stretch",
        )

    st.caption(
        "Results represent this dataset-backed prototype workload and "
        "the recorded test environment. They should not be interpreted "
        "as universal performance guarantees or actual Bitcoin mainnet measurements."
    )
else:
    st.markdown(
        """
        <div class="lab-header">
          <div>
            <h1>Real Bitcoin Mainnet Workload Replay (10,050 Tx)</h1>
            <p>Models per-input ECDSA vs. ML-DSA-44 byte expansion, fee-density compression, and 1 MB block capacity loss.</p>
          </div>
          <span class="mono-badge">153 Mainnet Blocks</span>
        </div>
        <div class="eng-note amber">
          <strong>Why multi-input mainnet data matters:</strong> Real Bitcoin transactions average <code>1.74</code> inputs per transaction, and every input requires its own signature and public key.
          Replacing <code>105 B</code> ECDSA inputs with <code>3,732 B</code> ML-DSA-44 inputs inflates block sizes by over <strong>11×</strong>, slashing maximum transactions per 1 MB block from <strong>1,644</strong> down to <strong>144</strong>.
        </div>
        """,
        unsafe_allow_html=True,
    )

    upload = st.file_uploader(
        "Optional custom Bitcoin transaction CSV",
        type=["csv"],
        help="Must contain the 9 standard Bitcoin replay columns.",
    )
    dataset = None
    dataset_source = "Built-in data/bitcoin_transactions_10k.csv"
    if upload is not None:
        try:
            dataset = backend.load_uploaded_bitcoin_dataset(upload)
            dataset_source = f"Uploaded: {upload.name}"
        except (ValueError, OSError) as error:
            st.error(f"Invalid CSV: {error}")

    if dataset is None:
        try:
            dataset = backend.load_bitcoin_dataset()
        except (FileNotFoundError, OSError, ValueError) as error:
            st.error(f"Dataset unavailable: {error}")
            st.stop()

    d1, d2, d3 = st.columns(3)
    d1.metric("Transactions", f"{len(dataset):,}")
    d2.metric("Unique Blocks", f"{dataset['block_number'].nunique():,}")
    d3.metric("Median Tx Bytes", f"{dataset['raw_tx_bytes'].median():,.0f} B")
    d4, d5, _ = st.columns(3)
    d4.metric("Mean Inputs / Tx", f"{dataset['input_count'].mean():.2f}")
    d5.metric("Total Fees (sats)", f"{dataset['fee'].sum():,.0f}")
    show_crypto_methodology()

    c_ctrl, c_prev = st.columns([1, 1.2])
    with c_ctrl:
        with st.container(border=True):
            st.markdown("**Workload Filter & Signer**")
            st.caption("Select a specific Bitcoin block number to replay its transactions into your live ledger, or evaluate across batch sizes up to all 10,050 rows.")
            block_values = ["All blocks"] + sorted(int(v) for v in dataset["block_number"].unique())
            selected_block = st.selectbox("Filter by block_number", block_values)
            block_number = None if selected_block == "All blocks" else int(selected_block)
            batch_options = sorted(
                {min(s, len(dataset)) for s in (100, 500, 1_000) if s < len(dataset)} | {len(dataset)}
            )
            batch_size = st.selectbox(
                "Batch size",
                batch_options,
                format_func=lambda s: f"All ({s:,})" if s == len(dataset) else f"{s:,}",
                disabled=block_number is not None,
            )
            signing_algorithm = st.radio("Latency measurement signer", backend.ALGORITHMS, horizontal=True)

    with c_prev:
        with st.container(border=True):
            st.markdown("**Dataset Explorer**")
            search = st.text_input("Search tx hash or block number", placeholder="e.g. 823859")
            preview = dataset
            if search.strip():
                q = search.strip()
                preview = dataset[
                    dataset["btc_tx_hash"].str.contains(q, case=False, regex=False)
                    | dataset["block_number"].astype(str).str.contains(q, case=False, regex=False)
                ]
            st.dataframe(preview.head(200), width="stretch", hide_index=True, height=205)

    benchmark = backend.benchmark_bitcoin_dataset(
        dataset,
        batch_size=None if block_number is not None else batch_size,
        block_number=block_number,
        signing_algorithm=signing_algorithm,
    )
    result = benchmark["summary"]
    st.session_state.last_btc_summary = result

    w1, w2, w3 = st.columns(3)
    w1.metric("ECDSA Total Bytes", f"{result['ecdsa_bytes']:,} B", f"+{result['ecdsa_bloat_pct']:.1f}% vs raw")
    w2.metric("ML-DSA-44 Total Bytes", f"{result['mldsa_bytes']:,} B", f"+{result['mldsa_bloat_pct']:.1f}% vs raw")
    w3.metric("Size Bloat Factor", f"{result['mldsa_bytes'] / result['ecdsa_bytes']:.2f}×")

    w4, w5, w6 = st.columns(3)
    w4.metric(
        "ML-DSA Fee Density",
        f"{result['mldsa_fee_per_byte']:.2f} sat/vB",
        f"-{result['mldsa_fee_density_drop_pct_vs_ecdsa']:.1f}% vs ECDSA",
    )
    w5.metric("ECDSA Block Capacity", f"{result['block_capacity_transactions']['ecdsa']:,} tx")
    w6.metric("ML-DSA Block Capacity", f"{result['block_capacity_transactions']['mldsa']:,} tx")

    report = backend.build_bitcoin_workload_summary(
        benchmark,
        dataset_source=dataset_source,
        batch_size=None if block_number is not None else batch_size,
        dataset_size=len(dataset),
        block_number=block_number,
        signing_algorithm=signing_algorithm,
    )
    per_block_report = backend.bitcoin_per_block_comparison(benchmark["blocks"])

    ex1, ex2, ex3 = st.columns(3)
    ex1.download_button(
        "Download Workload Summary (JSON)",
        data=json.dumps(report, indent=2, sort_keys=True).encode("utf-8"),
        file_name="bitcoin_workload_summary.json",
        mime="application/json",
        width="stretch",
    )
    ex2.download_button(
        "Download Per-Block Comparison (CSV)",
        data=per_block_report.to_csv(index=False).encode("utf-8"),
        file_name="bitcoin_per_block_comparison.csv",
        mime="text/csv",
        width="stretch",
    )
    ex3.download_button(
        "Download Per-Block Comparison (JSON)",
        data=per_block_report.to_json(orient="records", indent=2).encode("utf-8"),
        file_name="bitcoin_per_block_comparison.json",
        mime="application/json",
        width="stretch",
    )

    block_chart_data = benchmark["blocks"].melt(
        id_vars=["block_number"],
        value_vars=["baseline_bytes", "ecdsa_total_bytes", "mldsa_total_bytes"],
        var_name="scenario",
        value_name="transaction_bytes",
    )
    block_chart_data["scenario"] = block_chart_data["scenario"].map(
        {"baseline_bytes": "Baseline", "ecdsa_total_bytes": "ECDSA", "mldsa_total_bytes": "ML-DSA-44"}
    )
    byte_chart = px.line(
        block_chart_data,
        x="block_number",
        y="transaction_bytes",
        color="scenario",
        markers=True,
        title="Block Size Expansion Across Mainnet Blocks",
        color_discrete_map={"Baseline": "#64748B", "ECDSA": "#3B82F6", "ML-DSA-44": "#F59E0B"},
    )
    byte_chart.update_layout(paper_bgcolor="#12151A", plot_bgcolor="#12151A", font_color="#F0F3F6")
    st.plotly_chart(byte_chart, width="stretch")

    c_lat, c_fee = st.columns(2)
    with c_lat:
        latency_chart_data = benchmark["latency_curve"].melt(
            id_vars=["cumulative_input_count"],
            value_vars=["cumulative_keygen_ms", "cumulative_sign_ms", "cumulative_verify_ms"],
            var_name="operation",
            value_name="estimated_latency_ms",
        )
        latency_chart_data["operation"] = latency_chart_data["operation"].map(
            {"cumulative_keygen_ms": "Key generation", "cumulative_sign_ms": "Signing", "cumulative_verify_ms": "Verification"}
        )
        latency_chart = px.line(
            latency_chart_data,
            x="cumulative_input_count",
            y="estimated_latency_ms",
            color="operation",
            title=f"{signing_algorithm} Latency Scaling by Inputs",
            color_discrete_map={"Key generation": "#64748B", "Signing": "#3B82F6", "Verification": "#F59E0B"},
        )
        latency_chart.update_layout(paper_bgcolor="#12151A", plot_bgcolor="#12151A", font_color="#F0F3F6")
        st.plotly_chart(latency_chart, width="stretch")

    with c_fee:
        fee_chart_data = benchmark["transactions"].melt(
            id_vars=["input_count"],
            value_vars=["baseline_fee_per_byte", "ecdsa_fee_per_byte", "mldsa_fee_per_byte"],
            var_name="scenario",
            value_name="fee_per_byte",
        )
        fee_chart_data["scenario"] = fee_chart_data["scenario"].map(
            {"baseline_fee_per_byte": "Baseline", "ecdsa_fee_per_byte": "ECDSA", "mldsa_fee_per_byte": "ML-DSA-44"}
        )
        fee_chart = px.scatter(
            fee_chart_data,
            x="input_count",
            y="fee_per_byte",
            color="scenario",
            title="Fee-per-Byte Compression vs. Input Count",
            color_discrete_map={"Baseline": "#64748B", "ECDSA": "#3B82F6", "ML-DSA-44": "#F59E0B"},
        )
        fee_chart.update_layout(paper_bgcolor="#12151A", plot_bgcolor="#12151A", font_color="#F0F3F6")
        st.plotly_chart(fee_chart, width="stretch")

    if block_number is not None and block_number not in state.get("replayed_bitcoin_blocks", set()):
        if st.button("Replay Block to Live Ledger", type="primary"):
            replay = backend.replay_bitcoin_block(state, dataset, block_number, signing_algorithm)
            st.toast(
                f"Replayed {replay['transaction_count']} tx from Bitcoin block #{block_number} into ledger block #{replay['block']['index']}."
            )
            st.rerun()