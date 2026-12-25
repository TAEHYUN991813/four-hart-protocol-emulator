# board_blind4_278a2d1c_20261224

Board replay of the firmware of the fourth blind round on the ZCU104, rule 5 (Board) of `heldout/judge_rules_blind4.md`: the inputs of the passing cocotb simulations are played at the pads of the FPGA build and the outputs are compared with the simulation. The replayer bit is `278a2d1c` (md5 `278a2d1c994ea6c3463ab6af754ea967`): **an FPGA replayer of the v2 RTL, not the chip**, and not the v4 RTL. Its chip source is commit `886ffd37` (src tree `6e63a908`); the result trees of the six picks have src tree `a3aca5e2`, which differs from it in one line of `config.json`, a file the FPGA build does not read. The replay does not change the outcome of any pick.

Two tests, each registered before its run (Korean): `five/` (hdq, ds1302, x10_tw523, cbm_iec, amiga_kbd; `PREREG_board_blind4.md.txt`) and `mbus/` (`PREREG_board_b4_mbus.md.txt`, a second registration, because the official judgement of mbus came later).

## Words

| Pick | Word | Rows (each in 2 runs) | What the word rests on |
|---|---|---|---|
| ds1302 | PASS | 4 rows, 8 row results PASS | sigrok `spi` on the board capture gives the values of the simulation: 48, 49, 111 and 79 values per row |
| cbm_iec | PASS | 3 rows, 6 row results PASS | sigrok `iec` (DSView version) gives the values of the simulation: 42, 30 and 30 values per row |
| hdq | NOJUDGE | 4 rows | no independent decoder |
| x10_tw523 | NOJUDGE | 3 rows | no independent decoder |
| amiga_kbd | NOJUDGE | 4 rows | no independent decoder |
| mbus | NOJUDGE | 3 rows | no independent decoder |

**NOJUDGE means "not judged, because there is no independent decoder". It is not a pass.** For every row, with or without a decoder, the output edges were also compared with the simulation, without a verdict: every stored sample of the chip's `uo_out` and of the 8 pad lines against the same clock of the simulation (edge tolerance 1 clock). In all 42 row results (21 rows, 2 runs) the count was mismatch 0, which says only that no sample differing from the simulation was found. The expected outputs come from RTL simulation and the comparison is our own tool.

The decoders read `uio_in` (the pad lines, which carry what the chip drives and what the replayer drives), as the v2 replay rows of this bit did; the text of rule 5 says `uio_out`. The decoded values therefore include the bytes the partner sent.

## Runs

| Test | Evidence (40_BOARD_EVIDENCE_20261119/) | Time, 12-24 (+09:00) | Runs | Board readings (`mon.txt`, every 10 s or so) |
|---|---|---|---|---|
| five | board_blind4_278a2d1c_20261224_0158 | 01:58:50 to 02:42:02 | run1 VALID, run2 VALID | 226 lines, VCCINT 4,125 to 4,500 mA, PS up to 46.0 C, PL up to 48.1 C, no alarm set |
| mbus | board_blind4_mbus_278a2d1c_20261224_0242 | 02:42:47 to 02:55:09 | run1 VALID, run2 VALID | 63 lines, VCCINT 4,125 to 4,500 mA, PS up to 44.0 C, PL up to 47.1 C, no alarm set |

Each run: `incomplete [] invalid []`. In each of the 4 runs the two positive controls `055_jtag_idcode` and `000_abz` PASS.

## Row results (`*/words.txt`)

States are "states of the simulation seen / states"; samples are the samples compared (run 1 / run 2). Every line has mismatch 0.

| Row | Word (both runs) | States run 1 / run 2 | Samples |
|---|---|---|---|
| `b4_hdq_hcorn` | NOJUDGE | 1790/1790 both | 25,482 / 25,483 |
| `b4_hdq_hwrite` | NOJUDGE | 167/167 both | 4,072 / 4,072 |
| `b4_hdq_dcorn` | NOJUDGE | 1263/1263 both | 10,379 / 10,378 |
| `b4_hdq_dbreak` | NOJUDGE | 1262/1263 both | 10,396 / 10,397 |
| `b4_ds_judge` | PASS | 1504/1505 both | 14,750 / 14,749 |
| `b4_ds_ce` | PASS | 2149/2150 both | 15,460 / 15,461 |
| `b4_ds_ramburst` | PASS | 3239/3240 both | 16,971 / 16,970 |
| `b4_ds_second` | PASS | 2609/2610 both | 16,056 / 16,054 |
| `b4_x10_txpair` | NOJUDGE | 1853/1854 both | 22,487 / 22,488 |
| `b4_x10_rttx` | NOJUDGE | 108/109 both | 7,638 / 7,638 |
| `b4_x10_rxlate` | NOJUDGE | 326/326 both | 9,640 / 9,641 |
| `b4_iec_session` | PASS | 5184/5184 both | 58,979 / 58,979 |
| `b4_iec_talkrng` | PASS | 4689/4689 both | 54,877 / 54,878 |
| `b4_iec_lisrng` | PASS | 3669/3669 both | 44,843 / 44,839 |
| `b4_ami_khand` | NOJUDGE | 2119/2119 both | 23,912 / 23,912 |
| `b4_ami_kresync` | NOJUDGE | 229/229 both | 4,307 / 4,307 |
| `b4_ami_ctiming` | NOJUDGE | 341/341 both | 2,609 / 2,607 |
| `b4_ami_cresync` | NOJUDGE | 219/219 both | 2,052 / 2,052 |
| `b4_mb_nke` | NOJUDGE | 65/65 both | 6,103 / 6,104 |
| `b4_mb_foreign` | NOJUDGE | 144/147 and 146/147 | 6,270 / 6,269 |
| `b4_mb_fixed` | NOJUDGE | 181/181 both | 7,396 / 7,397 |

Where a row shows one state less than it has, the registration of the five gives the reason: the comparison starts at clock 5, where the second state has already begun. For `b4_mb_foreign` the registration of mbus says that states which begin one clock early in the replay are counted only if a periodic sample falls in them, and predicted 143 to 147.

## Negative controls (counted in the two `words.txt`)

| Control | Rows x runs | Result |
|---|---|---|
| expected edges: one expected edge of the chip moved 3 clocks later | 21 x 2 = 42 (five 36, mbus 6) | mismatch 1 in all 42 (the unchanged comparison has 0) |
| expected decoded values: the lowest bit of one byte changed | 7 rows with a decoder x 2 = 14 | FAIL in all 14 |
| changed input (firmware, or for cbm_iec one host byte), compared with the unchanged expectation | 8 rows x 2 = 16 (five 14, mbus 2) | CONTROL_OK in all 16: first mismatch at the clock the simulation gives for the capture's heartbeat phase; the 4 of them on rows with a decoder (`b4_ds_second__in`, `b4_iec_session__in`) also get decoder FAIL |

| Input control | First mismatch, clock (run 1 / run 2) |
|---|---|
| `b4_hdq_hcorn__in` | 170,441 / 170,441 |
| `b4_hdq_dcorn__in` | 318,208 / 315,347 (depends on the heartbeat phase) |
| `b4_ds_second__in` | 451,638 / 451,638 |
| `b4_x10_txpair__in` | 857,488 / 857,488 |
| `b4_iec_session__in` | 641,966 / 641,966 |
| `b4_ami_kresync__in` | 359,844 / 359,844 |
| `b4_ami_cresync__in` | 34,562 / 34,562 |
| `b4_mb_nke__in` | 428,800 / 428,800 |

## Predictions of the registrations

Both runs VALID; ds1302 and cbm_iec PASS; hdq, x10_tw523, amiga_kbd and mbus NOJUDGE; mismatch 0 in every row; input controls at the predicted clock (within 4): all held. VCCINT was predicted near 4,625 mA (the earlier maximum of this bit); the maximum here was 4,500 mA.

## What was not run on the board

Only the chosen frozen tests were replayed; **the frozen tests that were not chosen have not been seen on the board**, so nothing here says anything about them (`SELECTION_*.md.txt`, written before the vectors existed, gives each test and the reason). Tests that only run a model have no chip and are not counted below.

| Pick | Frozen tests with a chip | Replayed | Not replayed |
|---|---|---|---|
| hdq | 9 | 4 | 5 |
| ds1302 | 12 | 4 | 8 |
| x10_tw523 | 9 | 3 | 6 |
| cbm_iec | 12 | 3 | 9 |
| amiga_kbd | 11 | 4 | 7 |
| mbus | 10 | 3 | 7 |

Some chosen tests load firmware with shortened time constants, as the frozen test sets them: `b4_ds_second` (SECOND_MS 2), `b4_x10_txpair` and `b4_x10_rxlate` (TICKS_10US 10), `b4_ami_khand` and `b4_ami_kresync` (TOUT_MS 2).

## Limits

No real device of any of these protocols takes part: the partners are the test models of the sessions, and the replayer plays their inputs at the simulated times, so no partner reacts to the chip. An FPGA build does not show silicon timing, supply, temperature or pin electrical behaviour. Probes are inside the FPGA. PL rows Y4 and Y5 are not used by the bit.

## The first start of the chain

`chain/chain2.log`: the second copy of the chain script ran its first test (the new-firmware replay on the v4 bit, kept in its own folder) and ended with `CHAIN_DONE`; the two blind replays were not started. The header of `chain/run_chain3.sh` gives the cause: the ssh inside the test read the standard input of the loop, which held the remaining list. `chain/chain3.log`: the third copy, with the list in an array and the test's standard input at `/dev/null`, ran `blind4_five` (01:58:12 to 02:42:02) and `blind4_mbus` (02:42:17 to 02:55:09), each ending with rc 0, `CHAIN_DONE 2 of 2`. The registered runners were not changed.

## What was changed in the copied files

Private strings were replaced in copied text files by the placeholders of the packaging script of `board_v4_8ead8296_20261223`; `_subs.txt` gives the rules, the counts and every changed file (`CHANGED`). `original_files.sha256` gives the SHA-256 of every copied file before the change.

- The two runners (`run_board_b4*.sh`) hold absolute paths or addresses and are kept with placeholders, so **they do not match their lines in the registered hash lists**; the lines are matched by the SHA-256 in `original_files.sha256`. The two registrations (`PREREG_*.md.txt`) were kept that way too until 2026-12-25; they are now the stamped bytes, which match the lists and their OpenTimestamps proofs (`ots verify -f PREREG_board_blind4.md.txt PREREG_board_blind4.md.ots`).
- `SHA256SUMS_board_blind4.txt` and `SHA256SUMS_board_b4_mbus.txt` are stamped and are **kept byte for byte**, with their `.ots`. They name the files they list by absolute path under the author's work folder, as other evidence of this repository does (`REDACTIONS.md`, "Kept as recorded"). The files they list are mostly not in this repository.
- `SELECTION_*.md` needed no replacement. They are renamed to `.md.txt`, as are the registrations, and match their lines in the hash lists.
- Host names of the author's PCs in the registrations and selection are kept as written.

When this folder was built, the run folders' registration, selection and hash list were equal to the registered files, the registration, selection and runner matched their lines in the hash lists, and each `.ots` held the SHA-256 of its file. The proofs were not verified against the Bitcoin chain here.

## Files

- `five/`, `mbus/`: registration and its proof, selection, hash list and its proof, `BIT_MD5`, runner, `steps.log`, `END`, `mon.txt`, `idle_*.txt`, `words.txt`; for each run the runner output, the verdict, `RESULT_lines.txt`, `chip_guard.log` and `judge/` (per row: `*.judge.txt` the word, `*.judge_neg.txt` the changed decoded value, `*.edges.txt` the edge comparison, `*.edges_neg.txt` the moved edge).
- `*/board_blind4_*_not_packed.sha256.xz`: SHA-256, size in bytes and path of every file of the run folder that is not copied here (the ILA captures, the script copies of each run, the other logs).
- `chain/`: the logs of the second and third chain starts and the two chain scripts.
