"""
backend.py  (Azraf: frontend)

The screens (main.py) talk to the rest of the system only through this file.

Connected modules (latest team code):
    wallet/     (Naima)   Wallet holds the keys and signs, Transaction has the
                          canonical serialize(), process_transaction() checks
                          identity, amount, balance, nonce, public key and signature
    crypto/     (Majeed)  get_signer(), used by the wallet (and for the verify
                          timing shown on screen)
    chain/      (Nikita)  Blockchain and BlockchainStorage (SQLite)
    data/       (Orin)    benchmark_results.csv for the Performance page

Wallets can be created with ECDSA or ML-DSA-44. ML-DSA-44 uses native liboqs
when available, otherwise the clearly labelled mock implementation in signer.py.
"""

import csv
import json
import random
import sqlite3
import statistics
import sys
import tempfile
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

# Make the repository root importable, so we can use the wallet, crypto and chain folders.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from wallet.wallet import Wallet                                  # Naima
    from wallet.transaction import Transaction                        # Naima
    from wallet.validation import process_transaction                 # Naima
    from crypto.signer import get_signer, mldsa_mode                  # Majeed
    from chain.blockchain import Blockchain                           # Nikita
    from chain.storage import BlockchainStorage                       # Nikita
    from chain.hashing import calculate_block_hash                    # Nikita
    from benchmark.bitcoin_replay import (                            # Bitcoin dataset benchmark
        benchmark_bitcoin_dataset as run_bitcoin_dataset_benchmark,
        build_per_block_comparison as make_per_block_comparison,
        build_workload_summary_report as make_workload_summary_report,
        transaction_size_overhead,
        validate_bitcoin_dataset,
    )
except ImportError as error:
    raise ImportError(
        "A project library is missing. In the terminal run: "
        "python -m pip install -r requirements.txt   "
        f"(details: {error})"
    ) from error

ALGORITHMS = ["ECDSA", "ML-DSA-44"]

PENDING_KEY = "pending (not supported by wallets yet)"

BENCHMARK_FILE = ROOT / "data" / "benchmark_results.csv"
BITCOIN_DATASET_PATH = "data/bitcoin_transactions_10k.csv"


# ---------------------------------------------------------------- helpers
def supported_algorithms() -> list:
    """Algorithms the wallets can use right now (taken from a throwaway wallet)."""
    return list(Wallet("_probe", 0).keys)


def signing_status() -> dict:
    """True for each algorithm the wallets can really sign with. Handy for a quick check."""
    supported = supported_algorithms()
    return {a: a in supported for a in ALGORITHMS}


def mldsa_signing_mode() -> str:
    """Describe whether ML-DSA transactions use native liboqs or a mock."""
    return mldsa_mode()


@lru_cache(maxsize=8)
def _read_bitcoin_dataset_cached(path: str, modified_ns: int, file_size: int) -> pd.DataFrame:
    del modified_ns, file_size  # These values are cache keys for freshness.
    try:
        dataset = pd.read_csv(path)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as error:
        raise ValueError(f"Could not parse Bitcoin transaction CSV at {path}: {error}") from error
    return validate_bitcoin_dataset(dataset, path)


def _resolve_bitcoin_dataset_path(path: str | Path) -> Path:
    dataset_path = Path(path).expanduser()
    if not dataset_path.is_absolute():
        dataset_path = ROOT / dataset_path
    return dataset_path.resolve()


def load_bitcoin_dataset(
    path: str | Path = BITCOIN_DATASET_PATH,
) -> pd.DataFrame:
    """Load and cache the validated Bitcoin transaction dataset from disk."""
    dataset_path = _resolve_bitcoin_dataset_path(path)
    try:
        metadata = dataset_path.stat()
    except FileNotFoundError as error:
        raise FileNotFoundError(
            f"Bitcoin transaction dataset not found: {dataset_path}. "
            "Restore data/bitcoin_transactions_10k.csv or upload a valid CSV."
        ) from error
    except OSError as error:
        raise OSError(f"Cannot access Bitcoin transaction dataset {dataset_path}: {error}") from error

    try:
        return _read_bitcoin_dataset_cached(
            str(dataset_path), metadata.st_mtime_ns, metadata.st_size
        ).copy(deep=True)
    except OSError as error:
        raise OSError(f"Could not read Bitcoin transaction dataset {dataset_path}: {error}") from error


def load_uploaded_bitcoin_dataset(upload) -> pd.DataFrame:
    """Read and validate a Streamlit upload using the same schema as the default dataset."""
    try:
        upload.seek(0)
        dataset = pd.read_csv(upload)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as error:
        raise ValueError(f"Could not parse uploaded Bitcoin transaction CSV: {error}") from error
    except OSError as error:
        raise ValueError(f"Could not read uploaded Bitcoin transaction CSV: {error}") from error
    return validate_bitcoin_dataset(dataset, "Uploaded CSV")


def benchmark_bitcoin_dataset(
    dataset: pd.DataFrame,
    batch_size: int | None = 100,
    block_number: int | None = None,
    signing_algorithm: str = "ECDSA",
) -> dict:
    return run_bitcoin_dataset_benchmark(
        dataset,
        batch_size=batch_size,
        block_number=block_number,
        signing_algorithm=signing_algorithm,
    )


def build_bitcoin_workload_summary(
    benchmark: dict,
    dataset_source: str,
    batch_size: int,
    dataset_size: int,
    block_number: int | None,
    signing_algorithm: str,
) -> dict:
    return make_workload_summary_report(
        benchmark,
        dataset_source=dataset_source,
        batch_size=batch_size,
        dataset_size=dataset_size,
        block_number=block_number,
        signing_algorithm=signing_algorithm,
        mldsa_signer_mode=mldsa_signing_mode(),
    )


def bitcoin_per_block_comparison(blocks: pd.DataFrame) -> pd.DataFrame:
    return make_per_block_comparison(blocks)


def _block_to_dict(block) -> dict:
    """Nikita's Block -> a plain dict. The timestamp becomes a number for the screens."""
    data = block.to_dict()
    data["timestamp"] = datetime.fromisoformat(data["timestamp"]).timestamp()
    return data


def _sync(entry: dict) -> None:
    """Copy the balance from Naima's Wallet object so the screens always show the real one."""
    entry["balance"] = entry["obj"].balance


# ------------------------------------------------------------------ state
def new_state() -> dict:
    # Real SQLite storage, in a temporary file so every session starts clean.
    folder = tempfile.mkdtemp(prefix="pqchain_")
    storage = BlockchainStorage(Path(folder) / "blockchain.db")
    blockchain = Blockchain(storage=storage)
    return {
        "wallets": {},
        "rejected": 0,
        "blockchain": blockchain,
        "storage": storage,
        "chain": blockchain.chain,   # same list object, so len(state["chain"]) stays correct
        "replayed_bitcoin_blocks": set(),
    }


# ----------------------------------------------------------------- wallets
def create_wallet(
    state: dict,
    name: str,
    balance: int = 1000,
    algorithm: str = "ECDSA",
) -> dict:
    name = name.strip()
    if not name:
        return {"ok": False, "message": "Please enter a name."}
    if name in state["wallets"]:
        return {"ok": False, "message": f"A wallet called {name} already exists."}
    if algorithm not in ALGORITHMS:
        return {"ok": False, "message": "Choose ECDSA or ML-DSA-44."}

    wallet = Wallet(name, balance, algorithms=[algorithm])
    public_keys = {
        a: wallet.keys[a]["public_key"].hex() if a in wallet.keys else PENDING_KEY
        for a in ALGORITHMS
    }

    state["wallets"][name] = {
        "name": name,
        "balance": balance,
        "algorithm": algorithm,
        "public_keys": public_keys,   # hex text, shown on screen
        "obj": wallet,                # balance, nonce and keys live here
    }
    return {
        "ok": True,
        "message": f"{algorithm} wallet {name} created with {balance} credits.",
    }


def create_sample_wallets(state: dict) -> None:
    for name in ("Alice", "Bob", "Charlie"):
        if name not in state["wallets"]:
            create_wallet(state, name)


# ------------------------------------------------------------ transactions
def send_transaction(state: dict, sender: str, receiver: str, amount: int, algorithm: str) -> dict:
    def reject(reason: str) -> dict:
        state["rejected"] += 1
        return {"ok": False, "message": reason}

    wallets = state["wallets"]
    if sender not in wallets or receiver not in wallets:
        return reject("Unknown sender or receiver.")
    if sender == receiver:
        return reject("Sender and receiver must be different.")

    sender_entry = wallets[sender]
    receiver_entry = wallets[receiver]
    sender_wallet = sender_entry["obj"]
    receiver_wallet = receiver_entry["obj"]

    # Not a rejection: the wallet was created for a different algorithm.
    if algorithm not in sender_wallet.keys:
        available = ", ".join(sender_wallet.keys)
        return {
            "ok": False,
            "message": (
                f"{algorithm} is not enabled for {sender}. This wallet supports "
                f"{available}."
            ),
        }

    # Naima's Transaction. The nonce is the sender's next number. The wallet fills in
    # the public key and the signature when it signs.
    tx_obj = Transaction(
        sender=sender,
        receiver=receiver,
        amount=amount,
        nonce=sender_wallet.nonce + 1,
        timestamp=time.time(),
        algorithm=algorithm,
        public_key="",
        signature="",
    )

    # Sign with the wallet's own key (signs tx_obj.serialize(), the team's agreed format).
    t0 = time.perf_counter()
    try:
        sender_wallet.sign_transaction(tx_obj)
    except ValueError as error:
        return reject(str(error))
    sign_ms = (time.perf_counter() - t0) * 1000

    # Verification time for the screen. The official check happens again inside
    # process_transaction() below.
    public_key = bytes.fromhex(tx_obj.public_key)
    signature = bytes.fromhex(tx_obj.signature)
    signer = get_signer(algorithm)
    t0 = time.perf_counter()
    signer.verify(public_key, tx_obj.serialize(), signature)
    verify_ms = (time.perf_counter() - t0) * 1000

    # Naima's rules: identity, amount, balance, nonce, key ownership and signature.
    # On success she also moves the credits and updates the nonce.
    before = (sender_wallet.balance, sender_wallet.nonce, receiver_wallet.balance)
    ok, reason = process_transaction(sender_wallet, receiver_wallet, tx_obj)
    if not ok:
        return reject(reason)

    # Nikita's chain: add a block and save it to SQLite. If saving fails, undo the
    # transfer so balances and the chain never disagree.
    tx = dict(vars(tx_obj))
    try:
        block = state["blockchain"].add_block([tx])
    except Exception as error:
        sender_wallet.balance, sender_wallet.nonce, receiver_wallet.balance = before
        return reject(f"The block could not be saved, so the transaction was undone ({error}).")

    _sync(sender_entry)
    _sync(receiver_entry)
    state["last_valid_transaction"] = tx_obj

    return {
        "ok": True,
        "message": f"Transaction accepted and added to block #{block.index}.",
        "transaction": tx,
        "block": _block_to_dict(block),
        "sign_ms": sign_ms,
        "verify_ms": verify_ms,
        "signature_bytes": len(signature),
        "public_key_bytes": len(public_key),
    }


# ------------------------------------------------------------------- chain
def get_chain(state: dict) -> list:
    return [_block_to_dict(b) for b in state["blockchain"].chain]


def replay_bitcoin_block(
    state: dict,
    dataset: pd.DataFrame,
    block_number: int,
    algorithm: str,
) -> dict:
    """Append a selected Bitcoin dataset block as signed, inspectable ledger entries."""
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown signature algorithm: {algorithm}.")

    block_number = int(block_number)
    replayed_blocks = state.setdefault("replayed_bitcoin_blocks", set())
    if block_number in replayed_blocks:
        raise ValueError(f"Bitcoin block {block_number} has already been replayed.")

    validated = validate_bitcoin_dataset(dataset, "Bitcoin dataset")
    source_transactions = validated[
        validated["block_number"] == block_number
    ].reset_index(drop=True)
    if source_transactions.empty:
        raise ValueError(f"No Bitcoin transactions found for block {block_number}.")

    signer = get_signer(algorithm)
    public_key, private_key = signer.generate_keypair()
    ledger_transactions = []
    for position, row in source_transactions.iterrows():
        payload = {
            "btc_tx_hash": row["btc_tx_hash"],
            "block_number": block_number,
            "input_count": int(row["input_count"]),
            "output_count": int(row["output_count"]),
            "input_value": float(row["input_value"]),
            "output_value": float(row["output_value"]),
            "fee": float(row["fee"]),
            "raw_tx_bytes": int(row["raw_tx_bytes"]),
        }
        message = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        signature = signer.sign(private_key, message)
        if not signer.verify(public_key, message, signature):
            raise RuntimeError(
                f"{algorithm} failed to verify replay transaction {row['btc_tx_hash']}."
            )
        ledger_transactions.append(
            {
                "sender": f"BTC:{row['btc_tx_hash'][:16]}",
                "receiver": f"Bitcoin block {block_number}",
                "amount": float(row["output_value"]),
                "nonce": position + 1,
                "timestamp": int(row["block_timestamp_unix"]),
                "algorithm": algorithm,
                "public_key": public_key.hex(),
                "signature": signature.hex(),
                "source": "bitcoin_dataset",
                "btc_tx_hash": row["btc_tx_hash"],
                "source_block_number": block_number,
                "input_count": int(row["input_count"]),
                "output_count": int(row["output_count"]),
                "input_value": float(row["input_value"]),
                "output_value": float(row["output_value"]),
                "fee": float(row["fee"]),
                "raw_tx_bytes": int(row["raw_tx_bytes"]),
                "signature_count": int(row["input_count"]),
                "estimated_signature_overhead_bytes": transaction_size_overhead(
                    int(row["input_count"]), algorithm
                ),
            }
        )

    block = state["blockchain"].add_block(ledger_transactions)
    replayed_blocks.add(block_number)
    return {
        "block": _block_to_dict(block),
        "transaction_count": len(ledger_transactions),
        "algorithm": algorithm,
        "source_block_number": block_number,
    }


def _reject_attack(state: dict, reason: str) -> dict:
    state["rejected"] = state.get("rejected", 0) + 1
    return {"ok": False, "message": reason}


def simulate_tampered_amount(state: dict, sender: str, receiver: str, algorithm: str = "ECDSA") -> dict:
    wallets = state["wallets"]
    if sender not in wallets or receiver not in wallets:
        return _reject_attack(state, "Unknown sender or receiver.")
    sender_wallet = wallets[sender]["obj"]
    if algorithm not in sender_wallet.keys:
        return _reject_attack(state, f"{algorithm} is not enabled for {sender}.")

    tx = Transaction(
        sender, receiver, 25, sender_wallet.nonce + 1, time.time(),
        algorithm, "", ""
    )
    try:
        sender_wallet.sign_transaction(tx)
        tx.amount = 26
        ok, reason = process_transaction(
            sender_wallet, wallets[receiver]["obj"], tx
        )
    except (ValueError, RuntimeError, OSError) as error:
        return _reject_attack(state, str(error))
    if ok:
        return _reject_attack(state, "Attack unexpectedly passed signature verification.")
    return _reject_attack(state, f"Signature verification gate rejected tampered amount: {reason}")


def simulate_nonce_replay(state: dict) -> dict:
    tx_obj = state.get("last_valid_transaction")
    if tx_obj is None:
        return _reject_attack(state, "No previously accepted transaction is available to replay.")
    sender = state["wallets"].get(tx_obj.sender)
    receiver = state["wallets"].get(tx_obj.receiver)
    if sender is None or receiver is None:
        return _reject_attack(state, "The replayed transaction's wallets are unavailable.")
    ok, reason = process_transaction(sender["obj"], receiver["obj"], tx_obj)
    if ok:
        return _reject_attack(state, "Nonce replay unexpectedly passed validation.")
    return _reject_attack(state, f"Nonce replay gate rejected: {reason}")


def simulate_key_spoofing(state: dict, sender: str, receiver: str, algorithm: str = "ECDSA") -> dict:
    wallets = state["wallets"]
    if sender not in wallets or receiver not in wallets:
        return _reject_attack(state, "Unknown sender or receiver.")
    sender_wallet = wallets[sender]["obj"]
    spoof_wallet = next(
        (entry["obj"] for name, entry in wallets.items()
         if name != sender and algorithm in entry["obj"].keys),
        None,
    )
    if spoof_wallet is None:
        return _reject_attack(state, f"No other wallet with {algorithm} keys is available.")
    tx = Transaction(
        sender, receiver, 25, sender_wallet.nonce + 1, time.time(),
        algorithm, "", ""
    )
    signer = get_signer(algorithm)
    spoof_private = spoof_wallet.keys[algorithm]["private_key"]
    spoof_public = spoof_wallet.keys[algorithm]["public_key"]
    tx.signature = signer.sign(spoof_private, tx.serialize()).hex()
    tx.public_key = spoof_public.hex()
    ok, reason = process_transaction(sender_wallet, wallets[receiver]["obj"], tx)
    if ok:
        return _reject_attack(state, "Key spoofing unexpectedly passed ownership validation.")
    return _reject_attack(state, f"Ownership gate rejected spoofed key: {reason}")


def corrupt_sqlite_block_record(state: dict) -> dict:
    chain = state["blockchain"].chain
    target = next((block for block in chain if block.index > 0 and block.transactions), None)
    if target is None:
        return {"ok": False, "message": "No transaction block is available to corrupt."}

    with sqlite3.connect(state["storage"].db_path) as connection:
        row = connection.execute(
            "SELECT position, transaction_data FROM transactions WHERE block_index = ? ORDER BY position LIMIT 1",
            (target.index,),
        ).fetchone()
        if row is None:
            return {"ok": False, "message": "The target block has no stored transaction."}
        position, transaction_json = row
        transaction = json.loads(transaction_json)
        transaction["amount"] = int(transaction.get("amount", 0)) + 1
        connection.execute(
            "UPDATE transactions SET transaction_data = ? WHERE block_index = ? AND position = ?",
            (json.dumps(transaction, sort_keys=True, separators=(",", ":")), target.index, position),
        )
    return {
        "ok": True,
        "message": f"Corrupted stored transaction data in block #{target.index} without updating its block hash.",
        "block_index": target.index,
    }


def reset_demo_chain(state: dict) -> dict:
    with sqlite3.connect(state["storage"].db_path) as connection:
        connection.execute("DELETE FROM transactions")
        connection.execute("DELETE FROM blocks")
    blockchain = Blockchain(storage=state["storage"])
    state["blockchain"] = blockchain
    state["chain"] = blockchain.chain
    state["replayed_bitcoin_blocks"] = set()
    state.pop("last_valid_transaction", None)
    return {"ok": True, "message": "Demo chain restored and reset to a fresh genesis block."}


def verify_chain(state: dict) -> list:
    """Returns a list of problems found. An empty list means the chain is intact."""
    problems = []
    chain = state["blockchain"].chain
    for i, block in enumerate(chain):
        if block.hash != calculate_block_hash(block.to_dict()):
            problems.append(f"Block #{block.index}: contents were changed.")
        if i > 0 and block.previous_hash != chain[i - 1].hash:
            problems.append(f"Block #{block.index}: link to the previous block is broken.")
    if not problems and not state["blockchain"].is_chain_valid():
        problems.append("The chain failed Nikita's validation check.")
    try:
        stored_chain = state["storage"].load_chain()
        for block in stored_chain:
            if block.hash != calculate_block_hash(block.to_dict()):
                problems.append(f"Block #{block.index}: SQLite transaction data was changed.")
    except (OSError, sqlite3.Error, json.JSONDecodeError) as error:
        problems.append(f"SQLite chain could not be read: {error}")
    return problems


def storage_size_bytes(state: dict) -> int:
    """Size of the SQLite file, in bytes (one of the project's measurements)."""
    return state["storage"].get_database_size_bytes()


def run_statistical_microbenchmark(n: int = 1000, warmup: int = 100) -> list:
    n = max(1000, int(n))
    warmup = max(0, int(warmup))
    try:
        from scipy.stats import mannwhitneyu
    except ImportError as error:
        raise RuntimeError("SciPy is required for the statistical microbenchmark.") from error

    measurements = {}
    for algorithm in ALGORITHMS:
        signer = get_signer(algorithm)
        public_key, private_key = signer.generate_keypair()
        message = b"pq-blockchain canonical microbenchmark payload"

        for _ in range(warmup):
            signer.generate_keypair()
            signer.sign(private_key, message)
            signer.verify(public_key, message, signer.sign(private_key, message))

        keygen = []
        signing = []
        verification = []
        for _ in range(n):
            start = time.perf_counter_ns()
            pub, priv = signer.generate_keypair()
            keygen.append(time.perf_counter_ns() - start)
            start = time.perf_counter_ns()
            signature = signer.sign(priv, message)
            signing.append(time.perf_counter_ns() - start)
            start = time.perf_counter_ns()
            signer.verify(pub, message, signature)
            verification.append(time.perf_counter_ns() - start)
        measurements[algorithm] = {
            "keygen": keygen,
            "sign": signing,
            "verify": verification,
        }

    def ci95(values):
        medians = []
        for _ in range(500):
            sample = [random.choice(values) for _ in values]
            medians.append(statistics.median(sample))
        medians.sort()
        return medians[int(0.025 * len(medians))], medians[int(0.975 * len(medians))]

    rows = []
    for operation in ("keygen", "sign", "verify"):
        ecdsa_values = measurements["ECDSA"][operation]
        mldsa_values = measurements["ML-DSA-44"][operation]
        ecdsa_median = statistics.median(ecdsa_values)
        mldsa_median = statistics.median(mldsa_values)
        test = mannwhitneyu(ecdsa_values, mldsa_values, alternative="two-sided")
        for algorithm, values in (("ECDSA", ecdsa_values), ("ML-DSA-44", mldsa_values)):
            median_ns = statistics.median(values)
            ordered = sorted(values)
            q1 = statistics.median(ordered[:len(ordered) // 2])
            q3 = statistics.median(ordered[(len(ordered) + 1) // 2:])
            ci_low, ci_high = ci95(values)
            overhead = ((median_ns - ecdsa_median) / ecdsa_median * 100) if algorithm == "ML-DSA-44" else 0.0
            rows.append({
                "Operation": operation,
                "Algorithm": algorithm,
                "Median (ms)": median_ns / 1_000_000,
                "IQR (ms)": (q3 - q1) / 1_000_000,
                "95% CI (ms)": f"{ci_low / 1_000_000:.3f}–{ci_high / 1_000_000:.3f}",
                "Percentage Overhead": overhead,
                "Mann-Whitney U": test.statistic,
                "p-value": test.pvalue,
            })
    return rows


def measure_sqlite_growth() -> pd.DataFrame:
    rows = []
    for algorithm in ALGORITHMS:
        signer = get_signer(algorithm)
        public_key, private_key = signer.generate_keypair()
        signature = signer.sign(private_key, b"sqlite growth")
        for tx_count in (10, 50, 100):
            with tempfile.TemporaryDirectory(prefix="pqgrowth_") as folder:
                storage = BlockchainStorage(Path(folder) / "growth.db")
                chain = Blockchain(storage=storage)
                transactions = [{
                    "sender": f"wallet-{index}",
                    "receiver": "sink",
                    "amount": index,
                    "nonce": index,
                    "timestamp": time.time(),
                    "algorithm": algorithm,
                    "public_key": public_key.hex(),
                    "signature": signature.hex(),
                } for index in range(1, tx_count + 1)]
                chain.add_block(transactions)
                rows.append({
                    "Algorithm": algorithm,
                    "Committed transactions": tx_count,
                    "SQLite size (KB)": storage.get_database_size_bytes() / 1024,
                })
    return pd.DataFrame(rows)

def dual_sign_comparison(payload: bytes) -> dict:
    comparison = {}
    for algorithm in ALGORITHMS:
        signer = get_signer(algorithm)
        public_key, private_key = signer.generate_keypair()
        start = time.perf_counter_ns()
        signature = signer.sign(private_key, payload)
        sign_ns = time.perf_counter_ns() - start
        start = time.perf_counter_ns()
        verified = signer.verify(public_key, payload, signature)
        verify_ns = time.perf_counter_ns() - start
        comparison[algorithm] = {
            "Public key size": len(public_key),
            "Signature size": len(signature),
            "Total auth overhead": len(public_key) + len(signature),
            "Sign latency (ms)": sign_ns / 1_000_000,
            "Verify latency (ms)": verify_ns / 1_000_000,
            "Signature preview": signature.hex()[:32],
            "Verified": verified,
        }
    return comparison


# ------------------------------------------------------------- performance
_OPERATION_LABELS = {
    "keygen": "Key generation",
    "signing": "Signing",
    "verification": "Verification",
}


def get_benchmark_results() -> list:
    """Median time per operation and key and signature sizes, from Orin's results CSV."""
    if not BENCHMARK_FILE.exists():
        return []

    times = {}
    sizes = {}
    with open(BENCHMARK_FILE, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            key = (row["algorithm"], row["operation"])
            times.setdefault(key, []).append(float(row["time_ns"]))
            sizes[row["algorithm"]] = (int(row["pub_key_bytes"]), int(row["sig_bytes"]))

    results = []
    for (algorithm, operation), values in times.items():
        results.append(
            {
                "algorithm": algorithm,
                "operation": _OPERATION_LABELS.get(operation, operation),
                "median_ms": statistics.median(values) / 1_000_000,   # ns -> ms
                "public_key_bytes": sizes[algorithm][0],
                "signature_bytes": sizes[algorithm][1],
                # Transactions store both binary values as hex strings.
                "block_overhead_bytes": 2 * (
                    sizes[algorithm][0] + sizes[algorithm][1]
                ),
            }
        )
    return results