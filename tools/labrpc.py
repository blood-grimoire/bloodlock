"""Shared helpers for the Bloodlock v0 lab scripts.

Raw JSON-RPC against the XRPL testnet node, plus a runner for
the bloodlock binary. No secrets pass through this module: it
moves file paths and public facts only.
"""

import json
import os
import subprocess
import urllib.request

NODE = "https://s.altnet.rippletest.net:51234"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BINARY = os.path.join(REPO, "bloodlock")


def rpc(method, params):
    payload = json.dumps({"method": method, "params": [params]}).encode()
    req = urllib.request.Request(
        NODE, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.loads(r.read().decode())
    result = body["result"]
    if result.get("status") == "error":
        raise RuntimeError(f"{method}: {result.get('error')} {result.get('error_message', '')}")
    return result


def account_facts(address):
    info = rpc("account_info", {"account": address, "ledger_index": "validated"})
    server = rpc("server_info", {})
    ledger = server["info"]["validated_ledger"]["seq"]
    fees = rpc("fee", {})
    return {
        "sequence": info["account_data"]["Sequence"],
        "balance": int(info["account_data"]["Balance"]),
        "ledger": ledger,
        "fee_drops": int(fees["drops"]["base_fee"]),
    }


def run_bloodlock(args):
    """Runs the binary; returns (exit_code, stdout_line)."""
    p = subprocess.run([BINARY] + args, capture_output=True, text=True, timeout=60)
    line = (p.stdout or "").strip()
    if p.returncode != 0 and not line:
        line = (p.stderr or "").strip()
    return p.returncode, line


def prepare(lab, tag, account, destination, amount_drops):
    facts = account_facts(account)
    out = os.path.join(lab, "battery", f"tx-{tag}.txt")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    code, line = run_bloodlock([
        "prepare", account, destination, str(amount_drops),
        str(facts["sequence"]), str(facts["fee_drops"]), str(facts["ledger"]), out,
    ])
    if code != 0:
        raise RuntimeError(f"prepare {tag}: {line}")
    return out, line
