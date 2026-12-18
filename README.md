# PQ Blockchain: ECDSA vs ML-DSA

Capstone project (Group 67). Compares ECDSA and ML-DSA in a simple blockchain wallet app.

## Folders
- crypto/     signing module, ECDSA + ML-DSA behind one interface (Majeed)
- chain/      blocks, hashing, SQLite, tamper check (Nikita)
- wallet/     wallets, transactions, validation rules (Naima)
- app/        clickable prototype and dashboard (Azraf)
- benchmark/  benchmarks and statistics (Orin)
- data/       results files
- tests/      tests

## Shared formats
Transaction: sender, receiver, amount, nonce, timestamp, algorithm, public_key, signature

Signer interface:
- generate_keypair() -> (public_key, private_key)
- sign(private_key, message) -> signature
- verify(public_key, message, signature) -> True/False

## Setup
python -m venv .venv
source .venv/bin/activate      (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
streamlit run app/main.py

### Native ML-DSA-44 on macOS

The app runs without liboqs by using an explicitly labelled simulated
ML-DSA-44 signer. This fallback is for demos and tests only; it is not
cryptographically secure and must not be used to protect real assets.

To enable native liboqs signatures on macOS with Homebrew:

```sh
brew install liboqs
python -m pip install liboqs-python
```

Restart Streamlit after installing. The sidebar status indicates whether
native liboqs or the simulated fallback is active.

## Real Bitcoin dataset benchmark

The app's **Real Bitcoin Dataset Benchmark (10k Tx)** page loads
`data/bitcoin_transactions_10k.csv` (10,050 rows) by default. A custom CSV can
be uploaded if it contains the same nine columns:
`btc_tx_hash`, `block_number`, `block_timestamp_unix`, `input_count`,
`output_count`, `input_value`, `output_value`, `fee`, and `raw_tx_bytes`.

The size comparison models one 72-byte ECDSA signature and 33-byte public key,
or one 2,420-byte ML-DSA-44 signature and 1,312-byte public key, per input.
Latency is measured over a small number of signer operations and scaled by the
selected input count so large batches remain responsive. Block capacity is an
estimate using a 1,000,000-byte / 4,000,000-weight-unit limit and a conservative
four weight units per modeled byte; it is not a Bitcoin consensus simulation.

### Methodology & cryptographic parameters

| Algorithm | Public key | Signature | Security level |
| --- | ---: | ---: | --- |
| ECDSA (secp256k1) | 33 B | ~70–72 B | 128-bit classical |
| ML-DSA-44 (FIPS 204) | 1,312 B | 2,420 B | NIST Level 2 post-quantum |

For each transaction, the modeled extra data is
`input_count × (signature_size + public_key_size)`. For example, the benchmark
uses `input_count × (72 + 33)` bytes for ECDSA and
`input_count × (2,420 + 1,312)` bytes for ML-DSA-44. Expanded transaction size
is `raw_tx_bytes + modeled extra data`.

Select one `block_number` and use **Replay Block to Live Ledger** to append its
dataset transactions as signed, inspectable prototype ledger entries. The
ledger stores one representative signature per dataset row while retaining the
modeled per-input overhead separately; this does not reconstruct or validate
the original Bitcoin signatures.

Run the workload from the project root without opening Streamlit:

```sh
python -m benchmark.bitcoin_dataset --batch-size 500
python -m benchmark.bitcoin_dataset --block-number 823859 --algorithm ML-DSA-44
python -m benchmark.bitcoin_dataset --all
```



## Blockchain backend methods

The blockchain backend provides block creation, SHA-256 hashing, chain validation, and SQLite storage.

- `Block.to_dict()` — returns a block as a dictionary.
- `calculate_block_hash(block_data)` — calculates the block's SHA-256 hash.
- `Blockchain.create_genesis_block()` — creates the first block.
- `Blockchain.get_latest_block()` — returns the latest block.
- `Blockchain.add_block(transactions)` — adds a hash-linked block.
- `Blockchain.is_chain_valid()` — checks block hashes and previous-hash links.
- `BlockchainStorage.save_block(block)` — saves a block and its transactions.
- `BlockchainStorage.save_chain(chain)` — saves a chain.
- `BlockchainStorage.load_chain()` — loads the saved chain.
- `BlockchainStorage.get_database_size_bytes()` — returns SQLite file size in bytes.
- `BlockchainStorage.get_database_size_kb()` — returns SQLite file size in KB.
