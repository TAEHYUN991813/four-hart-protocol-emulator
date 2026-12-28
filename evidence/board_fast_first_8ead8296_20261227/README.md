# board_fast_first_8ead8296_20261227

Of the 46 frozen tests of the five faster protocols that did not exist, 39 were played into a circuit in an FPGA. In 37 the outputs were those of the simulation. In the other two, rows of `inv_fp`, a few samples differ on wires that the test drives, and 8 of the 39 input controls, those of `inv_fs`, were not as predicted. The registration makes no second run after such a result. The run of record, made with changed preparation tools and a new registration, is [`board_fast_second_8ead8296_20261227`](../board_fast_second_8ead8296_20261227/README.md). The judge's output of this run is in `runs/board_inv6f/`.

The firmware of [`heldout/invented_fast/`](../../heldout/invented_fast/README.md) ran on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip). The inputs that each test gave the chip in an RTL simulation were recorded and played into the circuit, and every pin was compared with that simulation. The rows and the rules were registered before the run (`registration/board_inv6f/`, in Korean, with its time stamp). VCCINT at most 5125 mA.

| Protocol | Frozen tests | Replayed | As in the simulation | Different | Not replayed |
|---|---|---|---|---|---|
| `inv_f2` | 8 | 7 | 7 | 0 | 1 |
| `inv_f4` | 12 | 12 | 12 | 0 | 0 |
| `inv_fm` | 9 | 9 | 9 | 0 | 0 |
| `inv_fp` | 9 | 3 | 1 | 2 | 6 |
| `inv_fs` | 8 | 8 | 8 | 0 | 0 |

## What was different

| Row | Samples that differ | Where |
|---|---:|---|
| `i5_inv_fp_slow_computer_and_restarts` | 2 | clock 210,786 |
| `i5_inv_fp_eight_equal_bits_missing_end` | 6 | clocks 139,115, 139,363 and 191,493 |

Only the two wires that the test drives differed, by one clock. The chip did not drive them at that time, and its own outputs were right.

**Rounding.** The table that is played into the circuit rounds the time of an input change down to the clock, so the expected values have to be rounded the same way. The simulated partner may change a wire at any time, and in four places it did so less than 0.2 ns before a clock edge; there the expected values of this run were rounded up.

- An RTL simulation of the same table differs in the same places with the same numbers, and its list of pin changes is the one of the board: 2,201 of 2,201 and 5,501 of 5,501 (`analysis/cause_*.txt`).
- With the expected values rounded like the table, all 39 captures of this run have no difference (`analysis/captures_against_corrected_expectation.txt`). An expectation with one step moved by three clocks still differs. This analysis was made after the result had been seen.

## The input controls

In an input control one bit or four words of the program are inverted, and the first difference must come within 4 clocks of a prediction. All 8 controls of `inv_fs` came 201 to 501 clocks later than predicted. There the changed program makes the chip drive a wire that the test drives too. The pins of the FPGA design then show the AND of both, while the bench that made the prediction showed the value of the chip. With the AND in the bench, the predictions are those of the board in all 8 (`analysis/controls_against_corrected_prediction.txt`).

- The control of `slow_computer_and_restarts` was counted as good, but it shows nothing: the inverted bit changes no output of this test, and the difference that was seen is the one of the row itself. The control of `eight_equal_bits_missing_end` does react (2,604 differences), but its first one is also that of the row.
- The number of all differences in a control was off by 1 to 3 in five of six controls that we compared. The capture stores one extra sample every 8,192 clocks, and where these fall is different in each run. With the board's place for them, the numbers agree in five of the six. In `given_up` 11,760 against 11,762 remain; the reason is not known. The lists of pin changes are the same in all six (`analysis/control_counts.txt`).

## Seven tests that this replay cannot play

Six tests of `inv_fp` and one of `inv_f2` were left out before the run. The Protocol Block samples a wire at both edges of the clock; the replayer changes its outputs at the rising edge only. So a change in the second half of a clock comes half a clock early. In a simulation that plays the inputs in half clocks, all seven give the outputs of the first simulation (`analysis/seven_left_out_half_clock.txt`). On the FPGA they are not shown.

**What this shows and what it does not.** The inputs are a recording, so the other side does not react to what the chip sends; whether the outputs follow the specification is judged by the frozen tests in simulation. The chip itself, other speeds and real devices are not tested here.

## Files

- `registration/board_inv6f/`: the registration (Korean), its file list and proof, the bit md5, the row table, the tests, the rows left out with the reason, the runner differences, and `registration_check.txt` (515 of 515 registered files the same when this folder was built).
- `runs/board_inv6f/`: the step log and the monitor; the verdict, the result lines and the judge outputs of the run; the run folder packed without raw captures and script copies (the files not packed are listed by SHA-256).
- `analysis/`: the capture of the two rows with their registered and corrected expected values, the scripts and the outputs named above, and `tools_corrected.diff`, the change to the tools.
- `tools/`: the tools that prepared, registered and judged the rows.
- `tests.tsv`, `result.json`: the status of every test; `_subs.txt`, `original_files.sha256`: as in the other board folders.
