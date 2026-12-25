# OpenTimestamps proofs of this repository, checked against its files

The repository has 66 OpenTimestamps proofs (`*.ots`): predictions and scripts of board runs, registered before the runs, and the held-out set. On 2026-12-10 every proof was checked against the bytes of the file it names, in a copy of this repository's final tree made as one commit with no history (`ots_verify.json`, one record per proof):

- **63 proofs match the file in the tree byte for byte** (the SHA-256 in the proof equals the SHA-256 of the file).
- **3 proofs name a file that was changed after it was stamped**: `fpga/zcu104_demo/four_harts/four_seq_v2.py` (changed 2026-12-08, when the unit was renamed), `test/test_four_board.py` and `test/test_four_board_v2.py` (changed 2026-11-30, when the tests were made to keep the stamped images). The bytes as stamped are in `stamped_originals/`, and each of the three proofs matches them.
- **All 66 proofs reach a Bitcoin block whose merkle root equals the value of the blockstream.info explorer** (`bitcoin` in each record). 27 proofs carry the Bitcoin attestation as stamped; 39 carried only calendar attestations, and their upgraded copies are in `upgraded/` (the proofs in the tree are unchanged).

Check one proof again (OpenTimestamps client 0.7.2):

```sh
ots --no-bitcoin verify -f heldout/commitment_v3.json heldout/commitment_v3.json.ots
ots --no-bitcoin verify -f evidence/ots_verify_20261210/stamped_originals/test/test_four_board.py test/test_four_board.py.ots
```

`ots verify` without `--no-bitcoin` needs a Bitcoin node; `merkle.py` reads the merkle root each proof computes and compares it with the explorer. `ots_all.py` made the byte check. Both were run with the OpenTimestamps client's Python package.
