#!/usr/bin/env python3
"""Bloodlock v0 happy path, end to end on XRPL testnet.

1. Seals the locked account's seed into the agent's blob with
   `bloodlock lock`, then destroys the plaintext seed file
   (overwrite, then unlink). From this point the seed exists
   only inside the sealed blob.
2. The agent prepares a 1 XRP Payment with `bloodlock prepare`.
3. The judge issues a release ticket, then signs under the
   mandate with `bloodlock sign`.
4. The signed blob is submitted through the court's established
   pre-signed-blob path (raw JSON-RPC submit), and the result
   is reconciled to the drop against the destination balance.

Usage: run_flow.py <lab-dir>
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from labrpc import account_facts, prepare, rpc, run_bloodlock

AMOUNT = 1_000_000  # 1 XRP, inside the 5 XRP per-tx cap


def destroy_seed(path):
    size = os.path.getsize(path)
    with open(path, "r+b") as f:
        f.write(b"\0" * size)
        f.flush()
        os.fsync(f.fileno())
    os.unlink(path)


def main():
    lab = sys.argv[1]
    judge = os.path.join(lab, "judge")
    agent = os.path.join(lab, "agent")
    setup = os.path.join(lab, "setup")

    locked = open(os.path.join(agent, "address.txt")).read().strip()
    dest = open(os.path.join(agent, "destination.txt")).read().strip()
    nonce = open(os.path.join(agent, "nonce.txt")).read().strip()

    blob_path = os.path.join(agent, "blob.txt")
    code, line = run_bloodlock([
        "lock", os.path.join(setup, "seed.txt"),
        os.path.join(judge, "capability.txt"), blob_path, nonce,
    ])
    print(f"LOCK exit={code} {line}")
    if code != 0:
        raise SystemExit("lock failed")

    destroy_seed(os.path.join(setup, "seed.txt"))
    print("SEED plaintext file overwritten and unlinked; the seed now exists only inside the blob")

    before = account_facts(dest)
    tx_path, pline = prepare(lab, "happy", locked, dest, AMOUNT)
    print(f"PREPARE exit=0 {pline}")

    ticket_path = os.path.join(agent, "ticket.txt")
    code, line = run_bloodlock(["issue", judge, tx_path, "300", ticket_path])
    print(f"ISSUE exit={code} {line}")
    if code != 0:
        raise SystemExit("issue failed")

    signed_path = os.path.join(agent, "signed.txt")
    code, line = run_bloodlock(["sign", judge, blob_path, tx_path, ticket_path, signed_path])
    print(f"SIGN exit={code} {line}")
    if code != 0:
        raise SystemExit("sign failed")
    txid = line.split("txid=")[1].strip()
    signed_hex = open(signed_path).read().strip()

    result = rpc("submit", {"tx_blob": signed_hex})
    engine = result.get("engine_result")
    submit_hash = result.get("tx_json", {}).get("hash", "")
    print(f"SUBMIT engine_result={engine} txid={txid}")
    print(f"CROSSCHECK submit-response hash matches judge txid: {submit_hash.lower() == txid.lower()}")
    if engine != "tesSUCCESS":
        raise SystemExit("submit did not reach tesSUCCESS at submit time")
    if submit_hash.lower() != txid.lower():
        raise SystemExit("submit hash differs from the judge's txid: the blob was not canonical")

    validated = None
    for _ in range(45):
        time.sleep(2)
        history = rpc("account_tx", {
            "account": locked, "ledger_index_min": -1, "ledger_index_max": -1, "limit": 10,
        })
        for entry in history.get("transactions", []):
            if entry["tx"].get("hash", "").lower() == txid.lower() and entry.get("validated"):
                validated = entry
                break
        if validated is not None:
            break
    if validated is None:
        raise SystemExit("transaction not validated within the poll window")
    meta_result = validated["meta"]["TransactionResult"]
    ledger = validated["tx"].get("ledger_index") or validated["tx"].get("inLedger")
    after = account_facts(dest)
    delta = after["balance"] - before["balance"]
    print(f"VALIDATED txid={txid} ledger={ledger} result={meta_result}")
    print(f"RECONCILE destination delta={delta} drops (expected {AMOUNT})")
    if meta_result != "tesSUCCESS" or delta != AMOUNT:
        raise SystemExit("reconciliation failed")
    print("FLOW OK")


if __name__ == "__main__":
    main()
