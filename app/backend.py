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

Wallets currently support ECDSA only. ML-DSA-44 shows as "not available yet"
until Naima and Majeed add ML-DSA wallet support.
"""

import csv
import statistics
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

# Make the repository root importable, so we can use the wallet, crypto and chain folders.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from wallet.wallet import Wallet                                  # Naima
    from wallet.transaction import Transaction                        # Naima
    from wallet.validation import process_transaction                 # Naima
    from crypto.signer import get_signer                              # Majeed
    from chain.blockchain import Blockchain                           # Nikita
    from chain.storage import BlockchainStorage                       # Nikita
    from chain.hashing import calculate_block_hash                    # Nikita
except ImportError as error:
    raise ImportError(
        "A project library is missing. In the terminal run: "
        "python -m pip install -r requirements.txt   "
        f"(details: {error})"
    ) from error

ALGORITHMS = ["ECDSA", "ML-DSA-44"]

PENDING_KEY = "pending (not supported by wallets yet)"

BENCHMARK_FILE = ROOT / "data" / "benchmark_results.csv"


# ---------------------------------------------------------------- helpers
def supported_algorithms() -> list:
    """Algorithms the wallets can use right now (taken from a throwaway wallet)."""
    return list(Wallet("_probe", 0).keys)


def signing_status() -> dict:
    """True for each algorithm the wallets can really sign with. Handy for a quick check."""
    supported = supported_algorithms()
    return {a: a in supported for a in ALGORITHMS}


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
    }


# ----------------------------------------------------------------- wallets
def create_wallet(state: dict, name: str, balance: int = 1000) -> dict:
    name = name.strip()
    if not name:
        return {"ok": False, "message": "Please enter a name."}
    if name in state["wallets"]:
        return {"ok": False, "message": f"A wallet called {name} already exists."}

    # Naima's wallet generates and keeps its own keys (key management lives there).
    wallet = Wallet(name, balance)
    public_keys = {
        a: wallet.keys[a]["public_key"].hex() if a in wallet.keys else PENDING_KEY
        for a in ALGORITHMS
    }

    state["wallets"][name] = {
        "name": name,
        "balance": balance,
        "public_keys": public_keys,   # hex text, shown on screen
        "obj": wallet,                # balance, nonce and keys live here
    }
    return {"ok": True, "message": f"Wallet {name} created with {balance} credits."}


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

    # Not a rejection: the wallet simply cannot use this algorithm yet.
    if algorithm not in sender_wallet.keys:
        available = ", ".join(sender_wallet.keys)
        return {
            "ok": False,
            "message": (
                f"{algorithm} is not available yet. The wallets currently support "
                f"{available} only, and ML-DSA wallet support is still in progress."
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
    return problems


def storage_size_bytes(state: dict) -> int:
    """Size of the SQLite file, in bytes (one of the project's measurements)."""
    return state["storage"].get_database_size_bytes()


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
            }
        )
    return results