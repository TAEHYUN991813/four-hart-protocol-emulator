# heldout/

The two sealed draws of [docs/flexibility.md](../docs/flexibility.md), the third and the fourth blind round: the candidate lists, the commitments with their OpenTimestamps proofs, the chain information of the public beacon, the records of both draws, and the registrations, results and reviews of the fourteen picks. The sections from Commitments to Draw are about the third round (drawn 2026-12-13, on the v1 RTL). The fourth (drawn 2026-12-23, on the v2 RTL) has [its own section](#fourth-round). A fifth round is of another kind: its twelve protocols did not exist when the circuit was frozen. All 12 pass every test that was fixed before the firmware was written. It has its own folder, [invented/](invented/README.md). A sixth, [invented_fast/](invented_fast/README.md), has five protocols of the same kind, but too fast for pin instructions. In simulation, all five pass every test that was fixed before the firmware was written. [sigrok_list/](sigrok_list/README.md) is not a draw: it goes through all 60 decoders of sigrok that read wires directly, a list that is not ours.

## Beacon

The beacon is the drand default chain (League of Entropy mainnet, scheme `pedersen-bls-chained`, a round every 30 s, genesis 1595431050), chain hash `8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce`; `chain_info.json` here is its chain information. Round numbers belong to a chain: on this chain round 6723326 is published at genesis + 6723325 x 30 s = 2026-12-13T03:00:00Z (on the quicknet chain the same number fell in April 2024 and is not the draw). The value is read from two hosts, which must agree: `https://api.drand.sh/8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce/public/6723326` and `https://drand.cloudflare.com/8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce/public/6723326`.

## Commitments

`commitment_v4.json` is the commitment the third round was drawn from ([docs/flexibility.md](../docs/flexibility.md)); each earlier one was replaced by the next before any value of either round existed, and stays here unchanged with its proof. The list (`candidates.tsv`, SHA-256 `2ea0b1de`) and the tool (`tools/heldout.py`, SHA-256 `3d233b7b`) are the same in all four.

| Commitment | SHA-256 | Made | k | drand round, published (UTC) | OpenTimestamps proof | State |
|---|---|---|---|---|---|---|
| `commitment.json` (v1) | `0ef3d35c` | 2026-11-18 | 6 | 6779486, 2027-01-01T15:00Z | `commitment.json.ots`, Bitcoin block 976367 | replaced by v2: freeze by 2026-12-05, k 8 |
| `commitment_v2.json` | `85f9bfb0` | 2026-11-19 | 8 | 6703166, 2026-12-06T03:00Z | `commitment_v2.json.ots`, Bitcoin blocks 976567 and 976568 | replaced by v3: freeze moved to 2026-12-19 |
| `commitment_v3.json` | `702b621b` | 2026-11-23 | 8 | 6743486, 2026-12-20T03:00Z | `commitment_v3.json.ots` as submitted; `commitment_v3.json.upgraded.ots`, Bitcoin blocks 977211, 977237 and 977280 | replaced by v4: draw moved earlier |
| `commitment_v4.json` | `8141a502` | 2026-12-10 | 8 | 6723326, 2026-12-13T03:00Z | `commitment_v4.json.ots`, submitted to four calendars 2026-12-10T04:22Z, Bitcoin block 979513 | drawn 2026-12-13 |

The Bitcoin blocks were checked against the merkle roots given by the blockstream.info explorer, not against a Bitcoin node ([evidence/ots_verify_20261210](../evidence/ots_verify_20261210)); `ots verify -f <file> <file>.ots` needs a node.

## Freeze record

`freeze_record_v1.json` fixes, before the round, what the third blind round is judged against: the digest of the frozen files (`tools/freeze_check.py manifest`), the git trees of `src/` and `macro/` and the blob of `info.yaml`, the SHA-256 of `commitment_v4.json`, of `tools/heldout.py`, `tools/beacon_verify.py` and `judge_rules_blind3.md`, and of the director's `PREDICTION.md`. `freeze_record_v1.json.ots` is its OpenTimestamps proof, submitted on 2026-12-10T05:01Z to four calendars. The release tag's message carries the record and this proof unchanged.

Two tags carry the name `rtl-freeze-v1`. The first was cut in the development repository before the round and is the tag the draw is run against (`tools/heldout.py verify --git` compares the commits of the results with it). The second is cut on the single commit of this public repository, which is made after the round, so its date says nothing about the freeze. Both tags have the same message (`freeze_record_v1.json` and its proof, byte for byte), and at both the frozen digest, the `src/` and `macro/` trees, the commitment and the judges are the ones the record names. The time of the freeze is therefore taken from the proof, not from a tag: `tools/freeze_anchor.py check` checks those hashes at the tag, takes the Bitcoin block that the proof reaches (an upgraded copy of `freeze_record_v1.json.ots`; the stamped file is not overwritten), compares the proof's merkle root with the block, and passes only when the block's time plus 2 h is before `round_utc` of `commitment_v4.json`. Until the calendars reach a block it reports PENDING (exit 3). `tools/heldout.py` is not changed, since its hash is in the commitment and in the record; the draw script writes the anchor into the record's `freeze.anchor`. `tools/freeze_anchor.py selftest` runs its controls, among them a late anchor that must fail.

The proof reached Bitcoin block 979513 at 2026-12-10T05:40:36Z. Its upgraded copy is `freeze_record_v1.json.upgraded.ots`, kept beside the stamped proof, so the check needs no calendar server ([evidence](../evidence/freeze_anchor_20261210)):

```sh
python3 tools/freeze_anchor.py check --tag rtl-freeze-v1 --ots heldout/freeze_record_v1.json.upgraded.ots
python3 tools/freeze_anchor.py selftest
```

## Draw

`record.json` is the draw of `commitment_v4.json`: round 6723326, randomness `9e65dd74d28c447a`, picks `pocsag tcp_echo seatalk1 psx_pad sbw tm1638 hx711 rcmm`, with the freeze anchor above in `freeze.anchor`. `draw_v4/` holds what the draw script read and wrote beside it: the round and the chain information from both hosts (`round_api.json`, `round_cf.json`, `info_api.json`, `info_cf.json`; the two agree in every field used), its log `drawday.log`, `LATE_RUN_NOTE.md` on why the script ran 12 hours after the round (the round value alone fixes the picks), and `ASSIGN_blind3_20261214.md`, which assigns the test model and the firmware of each pick to different sessions. `record.json.ots` and `draw_v4/ASSIGN_blind3_20261214.md.ots` are their OpenTimestamps proofs, submitted on 2026-12-13T15:10Z.

`record.json` is kept as it was stamped on the day of the draw, so its result entries say `not started`. The results are in [docs/flexibility.md](../docs/flexibility.md#first-draw-round-3-in-the-records) and in `result_<pick>.md`.

```sh
python3 tools/heldout.py verify heldout/record.json
python3 tools/beacon_verify.py heldout/record.json --info heldout/draw_v4/info_api.json --commitment heldout/commitment_v4.json
```

## Fourth round

The same rule and the same tool, on the v2 RTL. The list was not a new one: it is the 20 rows of the first list that the third round had left.

| File | What it fixes or shows |
|---|---|
| `candidates_r4.tsv` (SHA-256 `424de8c8`) | the 20 candidates |
| `commitment_r4.json` (`a8b7a767`) | k = 6 and drand round 6751766, published 2026-12-23T00:00Z; its proof is `commitment_r4.json.ots`, Bitcoin block 981183 |
| `freeze_record_r4.json` (`0b604c79`) | the RTL the round is judged on (`src/` tree `a3aca5e2`), the rules, the tools and `PREDICTION_r4.md`, each by its hash; its proof is `freeze_record_r4.json.ots`, the same block |
| `judge_rules_blind4.md`, `final_run_rule_r4.md`, `final_run_rule_r4_add1.md` | the rules |
| `record_r4.json` | the beacon's value, the picks (hdq, cbm_iec, x10_tw523, mbus, amiga_kbd, ds1302) and their results |
| `r4/<pick>/` | what the firmware session wrote: its registration before the firmware, its result and its failures; and the review of the test model |
| `result_r4_<pick>.md`, `review_r4/<pick>.md` | the coordinator's record of each result, and the cross reviews |
| `planted_bugs_r4.md`, `external_judges_r4.md` | which test caught each planted error, and the two picks an outside decoder judged |

```sh
python3 tools/heldout.py verify heldout/record_r4.json
python3 tools/beacon_verify.py heldout/record_r4.json --info heldout/draw_v4/info_api.json --commitment heldout/commitment_r4.json
```

Both end in PASS (2026-12-25; the second with py_ecc installed, and it fails when one digit of the signature is changed). With `--git` the first tool also compares the commits named in the results with the tag `blind4-freeze`. Those commits and the tag are in the private development repository, so with `--git` this record passes only there.

## What stands in for a public commitment

Neither commitment was public before its draw, because the repository was private; the field `public_anchor` of both records still says `TODO`. What shows that a commitment is older than the value it was drawn with is its OpenTimestamps proof:

| Round | The commitment is in a Bitcoin block | The value was published |
|---|---|---|
| third | 979513, 2026-12-10T05:40:36Z | 2026-12-13T03:00Z |
| fourth | 981183, 2026-12-22T14:26:04Z | 2026-12-23T00:00Z |

A proof shows that the file existed by then. It cannot show that no other commitment was stamped for the same value. The development history holds five commitment files, and all five are in this folder.

## Review records

`review_blind3/` holds the records of the cross reviews of the third blind round, as the sessions wrote them (in Korean): one `xreview_<task>.md` per pick (a session that wrote neither the test model nor the firmware of that pick reran its tests, its controls and its outside judge), `model_review_hx711.md` and `model_review_tcp_echo.md` on the test model corrections, and `DECISION_hx711_control_20261214.md`. `kernel_rcmm_judge/` and `rcmm_judge_work/` are the inputs and outputs of the rcmm cross check (the carrier-free envelope, the message texts, the positive and negative controls). Before they moved here from the development machine, the host names and local folders in them were replaced as [REDACTIONS.md](../REDACTIONS.md) describes ("a second PC" / "두 번째 PC", `<sim work>`, `<tools>`, the author's mail address); commit hashes in them are those of the private branches before the integration; each integrated commit names its original in an `Original:` line of its message.
