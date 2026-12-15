# ANCHORING RECORD · drawing session of 27 Nov 2026
*Spanish original: [`ANCLAJE.es.md`](ANCLAJE.es.md).*

1. **What was anchored.** The chain head of Edu's log (`bitácora`) for session
   `s20261127T175612958Z` (Edu 2.20.0 build 49, iPhone14,2, 9,562 entries, seq 45879–55440,
   1,811 s of wall time). The head is `manifest_sha256` = `3b45f9f5d06888e2f7801e1c34308b8c977733821ca9a0371496a69b80831a5c`.
2. **Which file carries the stamp.** `0058_s20261127T175612958Z.json`, sha256 of its bytes
   `c4056b93067a37f762cd0833fd20c700a954c42d14d2d3f7af108aa81b6f0990` (836 B). These are **two
   distinct, non-interchangeable hashes** (see `AMENDMENTS.md` A1): the stamp commits to the file's
   bytes, and those bytes contain the head, so it commits to the head transitively.
3. **When.** Stamped 2026-12-15, ~02:23 UTC, with `opentimestamps-client 0.8.0`.
4. **With which command.** `ots stamp 0058_s20261127T175612958Z.json s20261127T175612958Z.jsonl`
5. **Status: CONFIRMED in Bitcoin.** Upgraded on 2026-12-15 at 16:53 UTC with
   `ots upgrade manifests/edu-bitacora/*.ots` (both proofs returned `Success! Timestamp complete`).
   Each `.ots` now carries four `BitcoinBlockHeaderAttestation`, one per calendar
   (`btc.calendar.catallaxy.com`, `alice.btc.calendar.opentimestamps.org`,
   `bob.btc.calendar.opentimestamps.org`, `finney.calendar.eternitywall.com`). The earliest block
   is the one that dates the file; the other three are independent corroboration.

   | block | merkle root | block time (UTC) |
   |---|---|---|
   | 980216 | `d55eac7700068be515d72b461bbf5748c1a96fa8bc34f1b3e3e764ed092a2840` | 2026-12-15T02:31:27Z |
   | 980221 | `168d05c172583af55bbb520bd9c7aadef239bca808dffe4f25acc9ee64cb002f` | 2026-12-15T02:47:47Z |
   | 980236 | `38106e706575f06720968137c7aec9dae70efccd7877e83cf9b17f87e7e9bb70` | 2026-12-15T04:59:16Z |
   | 980252 | `5b144fe16224a78711d2477c37321f629ac7fffc6c05b7f4da52ad6f9ec4d58a` | 2026-12-15T07:56:31Z |

   So the file existed **before 2026-12-15T02:31:27Z**. That is what a timestamp proves, and all it
   proves. `.github/workflows/ots-upgrade.yml` re-runs the upgrade daily for any future manifest.
6. **How a third party checks it, with no Bitcoin node.** From the repo root:
   ```bash
   pip install opentimestamps-client
   ots --no-bitcoin verify manifests/edu-bitacora/0058_s20261127T175612958Z.json.ots
   ```
   It prints one `To verify manually, check that Bitcoin block N has merkleroot M` line per block —
   the four rows of the table above. Then confirm each against any block explorer you trust, e.g.
   ```bash
   H=$(curl -s https://blockstream.info/api/block-height/980216)
   curl -s "https://blockstream.info/api/block/$H" | grep -o '"merkle_root":"[^"]*"'
   ```
   which must return `d55eac7700068be515d72b461bbf5748c1a96fa8bc34f1b3e3e764ed092a2840`. All four
   rows were checked this way on 2026-12-15 and all four matched.
   **Read the output, not the exit code**: without `--no-bitcoin`, `ots verify` tries to reach a
   local `bitcoind`, and with none it exits 1 saying `Could not connect to Bitcoin node` — which is
   a missing node, not a failed proof. With `--no-bitcoin` it also exits 1 because it declines to
   check the block itself. `scripts/verify_ots.sh` runs this over every `.ots` in the repo and
   explains both cases.
7. **How you check the stamp is of THAT file.** Change a single byte of the manifest and `ots verify`
   stops before contacting any calendar, with `File does not match original!`:
   ```bash
   cp manifests/edu-bitacora/0058_s20261127T175612958Z.json /tmp/tampered.json
   printf 'x' | dd of=/tmp/tampered.json bs=1 seek=20 count=1 conv=notrunc status=none
   ots verify -f /tmp/tampered.json manifests/edu-bitacora/0058_s20261127T175612958Z.json.ots
   ```
   Reproduced on 2026-12-15; earlier run kept in
   `artifacts/anclar-cadena-opentimestamps-20261215/results/control_negativo.txt` (outside this repo).
8. **What is NOT here.** `s20261127T175612958Z.jsonl` (6,957,212 B) is not published: it holds the
   session's content. Its proof `s20261127T175612958Z.jsonl.ots` **is** here, and its sha256
   (`97b2c676…381c`) sits inside the manifest under `files[0]`, so whoever receives the file can
   verify both without the file being in the repo — with
   `ots verify -f <your copy> manifests/edu-bitacora/s20261127T175612958Z.jsonl.ots`.
9. **Honest scope.** This dates **one** session, the 58th of the history. `verify_chain.py` does not
   see it (it lives in a subfolder on purpose: its `prev_manifest_sha256` points at manifest 0057,
   which is not in this repo, and mixing it in would break the repo's own chain). The 57 earlier
   sessions and every later one remain unanchored. A timestamp proves the file is not younger than
   the block; it says nothing about whether the session happened as described.
