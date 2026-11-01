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

`reference-impl/hfl_seal.py` and `reference-impl/hfl_verify.py` were the
proposed `seal`/`verify` for `record3d-wifi/r3d`. Kept here only so they
existed in version control at all — they had been living in one VM's home
directory and as KiRoom thread attachments.

**Superseded the same day by A4. See below before using them.**

## A4 — 2026-11-01 · What was actually built, and why it is not a rewrite

`record3d-wifi/r3d` turned out to be reachable directly (this server
mirrors the Mac's `~/incubator` paths), so no delegation was needed. Reading
the existing code changed the design:

**`seal`/`verify` were never stubs.** `seal_clip` hashes the raw files into
`RAW.sha256`, chmods them read-only, records the event, and refuses to
re-seal; `verify_clip` checks them; and `decode` **refuses to run** on a
clip whose hashes do not match. That is real, and `decode` depends on it.
Replacing it with `hfl_seal.py` would have broken working, load-bearing
code to re-implement what it already did.

**What was genuinely missing is the chain across clips.** Every
`RAW.sha256` is an island: deleting a whole clip, inserting one, or
reordering them is invisible to it. That is GS3, and it is the whole basis
of the past/future asymmetry.

So what shipped is `r3d_chain.py` plus an `r3d chain` subcommand, which
**reads** `RAW.sha256`, re-verifies the bytes at manifest time, and emits
the chained ledger manifest. `seal_clip`/`verify_clip` are untouched.

Measured through the real CLI on synthetic clips (`R3D_HOME` isolated):

| check | result |
|---|---|
| clean chain verifies | PASS |
| P1 — 1-byte mutation in sealed raw | **20/20** |
| P2 — **whole session deleted** (what RAW.sha256 cannot see) | **10/10** |
| P3 — two sessions' contents reordered | **10/10** |
| GS4/GS7 — re-chaining refused | PASS |
| GS1 — unsealed clip refused | PASS |
| GS2 — clip whose bytes already disagree refused | PASS |
| exit codes (0 intact / 1 broken) | PASS |
| regression: `r3d seal`/`verify`/`log` unchanged | PASS |

`reference-impl/` is therefore **removed**: `r3d_chain.py` is the
authoritative implementation, and two divergent copies would be worse than
none. The ledger-side checker `scripts/verify_chain.py` stays — two
independently written verifiers of the same chain is a feature.

### Still open, declared

- **`record3d-wifi/r3d` is not under version control** (it keeps
  `.bak-<date>` copies by hand). `r3d_chain.py` and the `r3d_ctl.py` edit
  are therefore unversioned. Not fixed here: running `git init` on that
  working directory is the owner's call, not mine.
- **The toolkit's own test suite could not run on this machine** — no
  `.venv`, so `av`/`aiortc` are absent. The suite's WebRTC/video tests are
  untouched by this change (which is stdlib-only and additive), but
  "untouched by reasoning" is weaker than "re-run green", and that is
  stated rather than glossed.
- **`chain` is not wired into the recording path.** Recording
  auto-seals; it does not auto-chain. Making it automatic is a behavioural
  change to the capture path and needs a decision, not an assumption.
- **No real human capture has been sealed or chained.** The clip
  directories on this server are empty; the real clips live where they were
  recorded.

### Criteria status as of this amendment

Measured on synthetic data only, by **`r3d chain --selftest`**
(`record3d-wifi/r3d_chain.py`) — the authoritative instrument per A4. An
earlier run of these same criteria used `reference-impl/hfl_verify.py`,
which this amendment deleted as superseded; its numbers agreed, but it no
longer exists and is not the instrument of record.

| criterion | status | instrument |
|---|---|---|
| P1 — 1-byte mutation detected | **20/20 PASS** | `r3d chain --selftest` |
| P2 — chain gap / whole session deleted | **10/10 PASS** | `r3d chain --selftest` |
| P3 — content reorder detected | **10/10 PASS** | `r3d chain --selftest` |
| P4 — external anchor resolves to the same hash | **demonstrated once**, on the test branch, with both witnesses | GitHub Actions run `41264828425` + `ots info` |
| P5 — fabricated chain rejected | **NOT covered locally.** A length-1 fabricated chain is internally self-consistent; rejecting it requires cross-checking the public anchor, which no local script can see. Declared, not quietly passed. | — |

No criterion has been exercised on a real human capture. Per the PREREG,
that is the gate before any real session is sealed.
