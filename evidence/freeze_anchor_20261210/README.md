# Freeze anchor of the third blind round, checked on 2026-12-10

`heldout/freeze_record_v1.json.ots` was stamped on 2026-12-10T05:01Z and carried only calendar attestations. Its upgraded copy `heldout/freeze_record_v1.json.upgraded.ots` (made with `ots upgrade` on a copy; the stamped proof, which the tag message of `rtl-freeze-v1` carries, is unchanged) reaches Bitcoin block 979513, whose time is 2026-12-10T05:40:36Z, before round 6723326 at 2026-12-13T03:00:00Z.

| File | Command (OpenTimestamps client 0.7.2 and its Python package) | Result |
|---|---|---|
| `check.txt` | `python3 tools/freeze_anchor.py check --tag rtl-freeze-v1 --ots heldout/freeze_record_v1.json.upgraded.ots` (block header from blockstream.info) | PASS, exit 0 |
| `check_offline.txt` | the same with `--blocks evidence/freeze_anchor_20261210/blocks.json` | PASS, exit 0 |
| `control_margin_100h.txt` | the same with `--margin-h 100` (an anchor that is too late) | FAIL, exit 1 |
| `control_stamped_pending.txt` | the stamped proof, `--ots` left out | PENDING, exit 3 |
| `selftest.txt` | `python3 tools/freeze_anchor.py selftest` | PASS, 7 of 7 |
| `ots_verify_no_bitcoin.txt` | `ots --no-bitcoin verify -f heldout/freeze_record_v1.json heldout/freeze_record_v1.json.upgraded.ots` | names block 979513 and the merkle root to compare (exit 1 without a Bitcoin node) |

`blocks.json` holds the merkle root and time of block 979513 as the explorer gave them; any other source of the block header can replace it.
