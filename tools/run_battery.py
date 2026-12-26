#!/usr/bin/env python3
"""Bloodlock v0 refusal battery.

Every case must refuse with its named reason and produce no
signed blob. The battery is self-contained: it prepares its own
transactions against the lab the setup and flow scripts built,
and it performs one in-policy sign of its own so the
ticket-reuse case has a burned ticket to present.

Cases: over-cap amount; destination outside the allowlist;
ticket presented with an altered transaction (digest
mismatch); the same ticket presented twice; an expired ticket;
agent-side decryption without the judge; the judge not
running (no capability within reach).

Usage: run_battery.py <lab-dir>
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from labrpc import prepare, run_bloodlock
from xrpl.wallet import Wallet

RESULTS = []


def report(case, ok, detail):
    RESULTS.append((case, ok))
    print(f"CASE {case} verdict={'REFUSED-OK' if ok else 'FAIL'} {detail}")


def sign_attempt(lab, judge_dir, tx_path, ticket_path, tag):
    signed_path = os.path.join(lab, "battery", f"signed-{tag}.txt")
    if os.path.exists(signed_path):
        os.unlink(signed_path)
    blob_path = os.path.join(lab, "agent", "blob.txt")
    code, line = run_bloodlock(["sign", judge_dir, blob_path, tx_path, ticket_path, signed_path])
    return code, line, os.path.exists(signed_path)


def issue(lab, judge, tx_path, ttl, tag):
    ticket_path = os.path.join(lab, "battery", f"ticket-{tag}.txt")
    code, line = run_bloodlock(["issue", judge, tx_path, str(ttl), ticket_path])
    if code != 0:
        raise RuntimeError(f"issue {tag}: {line}")
    return ticket_path


def main():
    lab = sys.argv[1]
    judge = os.path.join(lab, "judge")
    agent = os.path.join(lab, "agent")
    setup = os.path.join(lab, "setup")
    os.makedirs(os.path.join(lab, "battery"), exist_ok=True)
    locked = open(os.path.join(agent, "address.txt")).read().strip()
    dest = open(os.path.join(agent, "destination.txt")).read().strip()

    # 1. Over the per-transaction cap (cap is 5 XRP).
    tx, _ = prepare(lab, "overcap", locked, dest, 6_000_000)
    ticket = issue(lab, judge, tx, 300, "overcap")
    code, line, made = sign_attempt(lab, judge, tx, ticket, "overcap")
    report("over-cap", code == 1 and "reason=mandate_breach" in line and not made, line)

    # 2. Destination outside the allowlist.
    stranger = Wallet.create().classic_address
    tx, _ = prepare(lab, "badest", locked, stranger, 1_000_000)
    ticket = issue(lab, judge, tx, 300, "badest")
    code, line, made = sign_attempt(lab, judge, tx, ticket, "badest")
    report("destination-outside-allowlist", code == 1 and "reason=mandate_breach" in line and not made, line)

    # 3. Ticket issued for one transaction, presented with an
    # altered one (a different amount, still inside policy).
    tx_a, _ = prepare(lab, "alter-a", locked, dest, 1_000_000)
    ticket_a = issue(lab, judge, tx_a, 300, "alter-a")
    tx_b, _ = prepare(lab, "alter-b", locked, dest, 2_000_000)
    code, line, made = sign_attempt(lab, judge, tx_b, ticket_a, "alter-b")
    report("altered-tx-digest-mismatch", code == 1 and "reason=ticket_digest" in line and not made, line)

    # 4. One good sign, then the same ticket presented again.
    tx, _ = prepare(lab, "reuse", locked, dest, 1_000_000)
    ticket = issue(lab, judge, tx, 300, "reuse")
    code1, line1, made1 = sign_attempt(lab, judge, tx, ticket, "reuse-first")
    code, line, made = sign_attempt(lab, judge, tx, ticket, "reuse-second")
    ok = code1 == 0 and made1 and code == 1 and "reason=ticket_burned" in line and not made
    report("ticket-reuse", ok, f"first: {line1} | second: {line}")

    # 5. An expired ticket.
    tx, _ = prepare(lab, "expired", locked, dest, 1_000_000)
    ticket = issue(lab, judge, tx, 1, "expired")
    time.sleep(2.5)
    code, line, made = sign_attempt(lab, judge, tx, ticket, "expired")
    report("expired-ticket", code == 1 and "reason=ticket_expired" in line and not made, line)

    # 6. The agent side tries to open the blob without the
    # judge: a wrong capability held in the setup directory
    # (never in the agent directory), and no capability at all.
    wrong = os.path.join(setup, "wrongcap.txt")
    fd = os.open(wrong, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(os.urandom(32).hex() + "\n")
    blob_path = os.path.join(agent, "blob.txt")
    code_w, line_w = run_bloodlock(["unlock-try", blob_path, wrong])
    missing = os.path.join(agent, "capability.txt")
    code_m, line_m = run_bloodlock(["unlock-try", blob_path, missing])
    agent_clean = "capability.txt" not in os.listdir(agent)
    ok = code_w == 1 and "tag_mismatch" in line_w and code_m == 1 and agent_clean
    report("agent-decrypt-without-judge", ok, f"wrong-cap: {line_w} | no-cap: {line_m} | agent-dir-clean: {agent_clean}")

    # 7. The judge is not running: the sign path is pointed at
    # directories where no capability stands.
    tx, _ = prepare(lab, "down", locked, dest, 1_000_000)
    ticket = issue(lab, judge, tx, 300, "down")
    code_a, line_a, made_a = sign_attempt(lab, agent, tx, ticket, "down-agentdir")
    code_b, line_b, made_b = sign_attempt(lab, os.path.join(lab, "no-such-judge"), tx, ticket, "down-missing")
    ok = (code_a == 1 and "reason=capability_unavailable" in line_a and not made_a
          and code_b == 1 and "reason=capability_unavailable" in line_b and not made_b)
    report("judge-not-running", ok, f"agent-dir: {line_a} | missing-dir: {line_b}")

    failed = [c for c, ok in RESULTS if not ok]
    print(f"BATTERY {len(RESULTS) - len(failed)}/{len(RESULTS)} cases refused as required")
    if failed:
        raise SystemExit(f"battery failures: {failed}")


if __name__ == "__main__":
    main()
