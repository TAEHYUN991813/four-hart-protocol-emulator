# board_invented_8ead8296_20261227

115 of the 130 frozen tests of the 12 protocols that did not exist gave, on the FPGA emulation of the chip, the outputs of their simulation in two runs.

**Not replayed:** 15 tests: `inv_cb`, 3 tests (tested on real wires instead); `inv_dp`, 2 tests (longest_frames: table longer than the player: 299761 rows); `inv_w1`, 2 tests (t14_stuck_wire: table longer than the player: 591350 rows; t06_random_frames: table longer than the player: 281337 rows); `inv_w2`, 8 tests (tested on real wires instead).

The firmware of the 12 protocols that did not exist when the circuit was frozen (`heldout/invented/`) ran on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip). Each frozen test that passed in simulation is one row: the inputs that the test gave the chip in an RTL simulation were recorded and played into the circuit, and the outputs were compared with that simulation. The rule is that of the earlier replays ([sigrok list](../board_sg_8ead8296_20261226/README.md)): a set passes when both of two runs pass (own rows with no mismatch and 98 % of the states seen, every expected-value control FAIL, every input control within 4 clocks of its prediction, the fixed controls `055_jtag_idcode` and `000_abz` PASS). **Most rows had no input control.** It turns one of the recorded input bits, and the outputs must then differ. Only 24 of the 115 rows had one, 10 of `inv_q1` and 14 of `inv_cd`: our tool had left out the others without a message, and we noticed it after the runs. Every row had its expected-value control. The rows were registered in 2 sets before the runs: `registration/<set>/PREREG_board_inv5.md.txt` (in Korean), with its file list `SHA256SUMS_board_inv5.txt` and its OpenTimestamps proof.

**What this shows and what it does not.** The firmware, on an FPGA copy of the submitted circuit, gives the outputs of its simulation for these inputs. The inputs are a recording, so the other side does not react to what the chip sends; whether the outputs follow the specification is judged by the frozen tests in simulation (`heldout/invented/`). The chip itself, other speeds and real devices are not tested here.

## Sets and result

| Set | Protocols | Own rows | Input controls | Run 1 | Run 2 | End line |
|---|---|---|---|---|---|---|
| `board_inv5a4` | `inv_n4`, `inv_q1`, `inv_ra`, `inv_t3` | 38 | 10 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 38 of 38 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 38 of 38 | `PASS 2 of 2 runs max_vccint_mA 5000` |
| `board_inv5b8a` | `inv_cd`, `inv_dp`, `inv_ds`, `inv_fd`, `inv_od`, `inv_w1` | 77 | 14 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 77 of 77 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 77 of 77 | `PASS 2 of 2 runs max_vccint_mA 5125` |

Input controls within 4 clocks of their prediction: 48 of 48 (both runs counted). VCCINT at most 5125 mA. Registered files compared again when this folder was built: `board_inv5a4` 391 of 391; `board_inv5b8a` 719 of 719.

## Per protocol

| Protocol | Frozen tests | Replayed | Same output in two runs | Other output | Not judged | Not replayed |
|---|---|---|---|---|---|---|
| `inv_cb` | 3 | 0 | 0 | 0 | 0 | 3 |
| `inv_cd` | 14 | 14 | 14 | 0 | 0 | 0 |
| `inv_dp` | 14 | 12 | 12 | 0 | 0 | 2 |
| `inv_ds` | 14 | 14 | 14 | 0 | 0 | 0 |
| `inv_fd` | 14 | 14 | 14 | 0 | 0 | 0 |
| `inv_n4` | 9 | 9 | 9 | 0 | 0 | 0 |
| `inv_od` | 11 | 11 | 11 | 0 | 0 | 0 |
| `inv_q1` | 10 | 10 | 10 | 0 | 0 | 0 |
| `inv_ra` | 8 | 8 | 8 | 0 | 0 | 0 |
| `inv_t3` | 11 | 11 | 11 | 0 | 0 | 0 |
| `inv_w1` | 14 | 12 | 12 | 0 | 0 | 2 |
| `inv_w2` | 8 | 0 | 0 | 0 | 0 | 8 |

Every test with its row name, the verdict of each run and its status: `tests.tsv`.

## Files

- `registration/<set>/`: the registration (Korean), its file list and proof, the bit md5, the row table, the tests, the rows left out with the reason, the runner differences, the name check, and `registration_check.txt`.
- `runs/<set>/`: the runner's step log and monitor; per run the verdict, the result lines and the judge outputs; each run folder packed without the raw captures and script copies (`*.tar.xz`, with the files not packed listed by SHA-256).
- `attempt1/<set>/`: the same for a first attempt, if there was one.
- `tools/`: the tools that prepared, registered and judged the rows.
- `tests.tsv`, `result.json`: the status of every test, read from the verdicts; `_subs.txt`, `original_files.sha256`: as in the other board folders.
