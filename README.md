# Bloodlock

Judge-held, mandate-gated, one-shot key custody for Blood agents.
Infrastructure, not a spell. Built against Blood 0.0.23.

## The design intent

Bloodlock is meant to let agents hold **operational keys** — keys
worth more than a throwaway. An agent that can sign can act; an
agent that holds its key in the clear can be robbed by anything
that reads its memory or its disk. Bloodlock's answer is a split:

- **The agent** holds an encrypted blob, the account address, and
  prepare tooling. The blob alone is worthless.
- **The judge**, a separate component, holds the decryption
  capability — and nothing else in the world does. The judge
  releases the key for exactly one transaction, under a written
  mandate, against a one-shot ticket, and the key sleeps again
  the moment the signature exists.

v0 proves that mechanism with a **throwaway testnet key only**.
That scope is the proof staging, not the design's ceiling. The
gates between v0 and any real-key use stand named in the book's
record (`strategy/BLOODLOCK-V0-2026-12-26.md` in the grimoire
repo): independent review, an established-primitive
encryption/KDF basis, threshold-split capability, judge-host
hardening, a revocation story, and caps as the blast-radius
limit. None of those gates is built or claimed here.

## The law

- LAB-GRADE ONLY. This prototype is pre-alpha and unaudited.
- Blood std crypto is unaudited. The construction is named, not
  blessed: HKDF-SHA256 (RFC 5869) key derivation and
  ChaCha20-Poly1305 (RFC 8439) sealing, both from Blood std.
- No real key goes near this package. Throwaway testnet keys
  only. Every live proof in this repo ran on XRPL TESTNET.
- The capability and any seed exist only in mode-600 files in
  the operator's lab directory. They are never in this repo,
  never printed, never in a report. Reports name them by role.
- The judge in this repo is a bounded prototype component for
  this one flow. It is **not** the Blood Covenant framework,
  which stands inscribed and unbuilt.

## How it works

The blob is the account's 16-byte seed entropy, sealed with
ChaCha20-Poly1305 under a key derived from the capability by
HKDF-SHA256 — the blob's nonce as the extract salt, the
account's classic address as the associated data. The blob file
is four lines of text: the mark, the address, the nonce, the
sealed body.

The judge's one gated operation, `sign`, runs in this order:

1. **Ward's strict profile** judges the unsigned blob's shape
   (`blood-ward`'s `evaluate_strict`, consumed as a library).
2. **The mandate** judges the transaction: `blood-covenant`'s
   policy engine over a written policy file (transaction type,
   destination allowlist, per-transaction cap, fee cap,
   unsigned), plus the judge's own account binding and a daily
   cap the judge sums from its own spend ledger.
3. **The ticket** binds the release: Blood Oath's digest over
   the exact unsigned blob, a fresh judge-minted challenge, an
   expiry, the approver's name, and a MAC under a
   capability-derived key (the BG-12 shape). The challenge must
   stand issued and unburned in the judge's state.

On a full pass only, the judge decrypts in its own space, signs
exactly that transaction through the shared `blood-xrpl`
package, burns the ticket, records the spend, and returns the
signed blob alone. Any failure refuses with its reason and
signs nothing. The judge's entropy buffer is overwritten
before the command returns; Blood's value semantics make no
zeroization guarantee for intermediate copies, and this README
does not pretend otherwise.

## Commands

```
bloodlock lock <seed-file> <capability-file> <blob-out> <nonce-hex>
bloodlock unlock-try <blob-file> <capability-file>
bloodlock prepare <account> <destination> <amount-drops> \
                  <sequence> <fee-drops> <ledger-index> <tx-out>
bloodlock issue <judge-dir> <tx-file> <ttl-secs> <ticket-out>
bloodlock sign <judge-dir> <blob-file> <tx-file> <ticket-file> <signed-out>
```

The judge directory holds `capability.txt` (judge-only, mode
600), `policy.txt`, `judge.conf`, and the judge's state files
(`counter.txt`, `issued.txt`, `burned.txt`, `spend.txt`).

The lab harness in `tools/` reproduces the live proof:
`setup_lab.py` builds the throwaway world, `run_flow.py` runs
the happy path and destroys the plaintext seed after the lock
lands, `run_battery.py` runs the refusal battery.

## Receipts (XRPL testnet, 2026-12-26)

- Locked account: `rPttBhXLv3RWjSoj3kK5h6Wv7YaoMheJYc`
  (faucet-funded throwaway; its seed exists only in the blob).
- Happy path: a 1 XRP Payment to the allowlisted destination
  `rGr3hhqZEWm81MCVHVUDYP4kAnyfm786DD`, prepared by the agent,
  ticketed and signed by the judge, submitted, and validated:
  transaction `B8AE1449DC2C0B635FE8FDFE7C45731B831E051DC86E99CD0DA9302518443D9F`,
  ledger 805011, tesSUCCESS, destination balance delta exactly
  1,000,000 drops. The submit response's own hash equals the
  judge's printed transaction ID.
- Refusal battery, 7 of 7 refused with the required reason and
  no signature produced: over-cap amount (`mandate_breach`),
  destination outside the allowlist (`mandate_breach`),
  transaction altered after ticket issue (`ticket_digest`),
  the same ticket presented twice (`ticket_burned`), an expired
  ticket (`ticket_expired`), agent-side decryption without the
  judge (`tag_mismatch`), and the judge not running
  (`capability_unavailable`).
- Blood tests: 13 in this package, all passing, including a
  canonical-order guard on the signed form (see below).

## First-attempt failure, on the record

The first live run signed and landed — and still failed its
own proof. `sign_blob` appended the TxnSignature field at the
end of the field list instead of at its canonical position, so
the judge's blob was not the canonical serialization. The
network canonicalized it on receipt, which made the network's
transaction hash differ from the judge's: the judge printed
`A90AF974…` for a transaction the ledger holds as `448C127C…`
(ledger 804921, tesSUCCESS, balances exact). Reconciliation
caught what the signature did not. The fix inserts the field
at its canonical position; a unit test now walks the signed
form's field order, and the flow harness cross-checks the
submit response's hash against the judge's ID. The receipts
above are from the corrected run.
