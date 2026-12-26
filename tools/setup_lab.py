#!/usr/bin/env python3
"""Bloodlock v0 lab setup.

Creates the throwaway testnet world the prototype runs in:

- two faucet-funded XRPL testnet accounts (the locked account
  and the allowlisted destination),
- the judge's capability (32 random bytes, hex) in a mode-600
  file in the judge directory, and nowhere else,
- the judge's written mandate (policy.txt, Blood Covenant
  format) and judge.conf,
- the lock nonce in the agent directory (a nonce is not a
  secret; it travels with the blob).

The locked account's seed is written to a mode-600 file in the
setup directory ONLY so the `bloodlock lock` command can seal
it. run_flow.py destroys that file after the lock lands. The
seed and the capability are never printed by this script.

Usage: setup_lab.py <lab-dir>
"""

import json
import os
import sys
import time
import urllib.request

FAUCET = "https://faucet.altnet.rippletest.net/accounts"

PER_TX_CAP_DROPS = 5_000_000   # 5 XRP
DAILY_CAP_DROPS = 10_000_000   # 10 XRP
MAX_FEE_DROPS = 100_000        # 0.1 XRP


def write600(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)


def faucet_account():
    # The lab's egress is proxied and flaky; a dropped faucet
    # connection is retried a bounded number of times. An
    # account created by an attempt whose response was lost is
    # simply abandoned — faucet funds are free and its seed is
    # never captured.
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(
                FAUCET, data=b"{}", headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.loads(r.read().decode())
            return body["account"]["classicAddress"], body["seed"]
        except Exception as e:  # noqa: BLE001 - retried below, re-raised at the bound
            last = e
            time.sleep(2 * (attempt + 1))
    raise last


def main():
    lab = sys.argv[1]
    judge = os.path.join(lab, "judge")
    agent = os.path.join(lab, "agent")
    setup = os.path.join(lab, "setup")
    for d in (judge, agent, setup):
        os.makedirs(d, exist_ok=True)
        os.chmod(d, 0o700)

    locked_addr, locked_seed = faucet_account()
    dest_addr, _dest_seed = faucet_account()
    # The destination seed is deliberately not kept: the
    # destination is a receiving account for the proof, and its
    # key plays no part in the design.

    capability = os.urandom(32).hex()
    nonce = os.urandom(12).hex()

    write600(os.path.join(setup, "seed.txt"), locked_seed + "\n")
    write600(os.path.join(judge, "capability.txt"), capability + "\n")
    write600(os.path.join(agent, "nonce.txt"), nonce + "\n")
    write600(os.path.join(agent, "address.txt"), locked_addr + "\n")

    policy = (
        "# Bloodlock v0 mandate for the locked testnet account.\n"
        "# Judged by Blood Covenant's policy engine, plus the\n"
        "# judge's own daily cap in judge.conf.\n"
        "allow_type Payment\n"
        "require_unsigned\n"
        f"allow_destination {dest_addr}\n"
        f"max_amount_drops {PER_TX_CAP_DROPS}\n"
        f"max_fee_drops {MAX_FEE_DROPS}\n"
    )
    write600(os.path.join(judge, "policy.txt"), policy)
    conf = f"account {locked_addr}\ndaily_cap_drops {DAILY_CAP_DROPS}\n"
    write600(os.path.join(judge, "judge.conf"), conf)
    write600(os.path.join(agent, "destination.txt"), dest_addr + "\n")

    print(f"SETUP locked={locked_addr}")
    print(f"SETUP destination={dest_addr}")
    print("SETUP capability and seed written to mode-600 lab files (values not printed)")


if __name__ == "__main__":
    main()
