# AMENDMENTS

`PREREG_SELLADO_HUMAN_FEED.md` is frozen. Nothing below edits it — each
entry is an addition made *after* the declaration, dated, with its reason.
This is the same convention the rest of the project uses (ERRATA /
AMENDMENTS beside a frozen PREREG, never a silent rewrite).

---

## A1 — 2026-11-01 · Two different hashes, and they are not interchangeable

Clarification, not a change. The scheme produces **two** sha256 values per
session and an auditor can easily confuse them:

| hash | what it commits to | where it lives |
|---|---|---|
| `manifest_sha256` | the manifest's **canonical content**: `json.dumps(manifest_minus_this_field, sort_keys=True, separators=(",",":"))` | inside the manifest; it is what the chain (`prev_manifest_sha256`) links |
| anchor-log `sha256` | the manifest **file's literal bytes** as committed (pretty-printed, indented) | `manifests/ANCHOR_LOG.jsonl`, and it is the hash OpenTimestamps stamps |

Both are legitimate and they are deliberately different objects. The chain
is keyed on canonical content so that reformatting the file cannot break
it; the anchors commit to file bytes because that is what a third party
actually downloads. **An auditor must not expect them to match.** To check
a session end to end you need both: `scripts/verify_chain.py` for the
content chain, `scripts/verify_ots.sh` for the byte anchor.

## A2 — 2026-11-01 · Anchor workflow restricted to `master`

Found by running the full pipeline on a throwaway branch
(`test/anchor-pipeline`, since deleted, master's `manifests/` left
virgin). It worked: the runner stamped `ANCHOR_LOG.jsonl` at
`2026-11-01T02:21:09Z` and `ots stamp` produced a real proof with pending
attestations from `bob.btc.calendar.opentimestamps.org` and
`finney.calendar.eternitywall.com`.

That success is the problem. Anchoring is a claim about the **canonical**
chain, and any branch could previously produce anchor records that read as
canonical to a later auditor. `anchor-timestamp.yml` now triggers on
`master` only.

Also fixed in passing: the first run of that workflow (run
`40887413116`, 2026-10-29) **failed** at exit 128 — `git add` on a
`manifests/ANCHOR_LOG.jsonl` that did not exist yet, because the seed push
stamped no manifests. The OTS commit had already corrected it; the branch
test is what proved the correction works, which the two "successful"
scheduled `ots-upgrade` runs did **not** prove — with `manifests/` empty
they were no-ops, and a green no-op is not evidence.

## A3 — 2026-11-01 · Reference implementation versioned here, pending transfer

`reference-impl/hfl_seal.py` and `reference-impl/hfl_verify.py` are the
real `seal`/`verify` destined for `record3d-wifi/r3d` on the Mac. They are
kept here **only so they exist in version control** — they had been living
in one VM's home directory and as KiRoom thread attachments, which is not
durable. This does not make the ledger the capturer; `README.md`'s
statement stands. Move them to `r3d` and delete this directory once the
Kiro quota permits that work (it blocked `belt-simulator` on 2026-10-29).

### Criteria status as of this amendment

Measured by `hfl_verify.py --selftest` on synthetic data only:

| criterion | status |
|---|---|
| P1 — 1-byte mutation detected | **20/20 PASS** |
| P2 — chain gap detected | **10/10 PASS** |
| P3 — content reorder detected | **10/10 PASS** |
| P4 — external anchor resolves to the same hash | **demonstrated once**, on the test branch, with both witnesses |
| P5 — fabricated chain rejected | **NOT covered locally.** A length-1 fabricated chain is internally self-consistent; rejecting it requires cross-checking the public anchor, which the local script cannot see. Declared, not quietly passed. |

No criterion has been exercised on a real human capture. Per the PREREG,
that is the gate before any real session is sealed.
