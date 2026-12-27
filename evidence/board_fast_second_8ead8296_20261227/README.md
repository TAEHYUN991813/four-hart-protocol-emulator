# board_fast_second_8ead8296_20261227

**Passed, two runs of two.** The recorded inputs of 39 of the 46 frozen tests of the five faster protocols that did not exist, and of 6 tests of the slower `inv_w2`, were played into the circuit in an FPGA. All 45 gave the outputs of their simulation in both runs. All 45 input controls and all 45 expected-value controls did what was predicted, each time.

**This is the second registration, written after we knew the result of the first.** The [first](../board_fast_first_8ead8296_20261227/README.md) had played the same 39 fast tests: 37 gave the right outputs, 2 did not, and 8 of 39 input controls missed their prediction. The causes were two mistakes in our preparation:

- The tool for the expected values rounded an input change just before a clock edge up to the next clock. The table that is played rounds it down.
- The bench that predicts the controls showed the value of the chip where chip and test drive one wire at once. The FPGA shows the AND of both.

We corrected these tools (`registration/board_inv6g/tools_diff_inv6g.txt`). The circuit, the programs, the frozen tests, the tables of inputs and the rules of the judge stayed the same. The expected values of eight rows were made again. One control, that of `slow_computer_and_restarts`, had changed no output in the first run and now inverts four words of the program instead of one bit. A new check before the run judges every row in simulation; the lack of it had let the first run start.

With the corrected values the captures of the first run agree too. So for the fast tests this run shows that the result comes again, not something that we could not expect. New are the 6 tests of `inv_w2`.

| Protocol | Frozen tests | Played | Right in run 1 | Right in run 2 | Not played |
|---|---|---|---|---|---|
| `inv_f2` | 8 | 7 | 7 | 7 | 1 |
| `inv_f4` | 12 | 12 | 12 | 12 | 0 |
| `inv_fm` | 9 | 9 | 9 | 9 | 0 |
| `inv_fp` | 9 | 3 | 3 | 3 | 6 |
| `inv_fs` | 8 | 8 | 8 | 8 | 0 |
| `inv_w2` | 8 | 6 | 6 | 6 | 2 |

The firmware ran on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip). Every pin was compared with the simulation in which the inputs were recorded. Input controls within 4 clocks of their prediction: 90 of 90 (all runs counted). VCCINT at most 5,000 mA. The rows and the rules were registered before the run (`registration/board_inv6g/`, in Korean, with its time stamp).

## Tests that were not played

- **Seven of the 46 fast tests cannot be played this way:** `inv_f2` silence, `inv_fp` copies_loads_restart, `inv_fp` equal_wires, `inv_fp` wrong_header_check, `inv_fp` wrong_kind, `inv_fp` wrong_payload_check, `inv_fp` wrong_start_word. The replayer changes its outputs once per clock, and the Protocol Block samples twice. In a simulation that plays the inputs in half clocks all of them give the outputs of the first simulation ([table](../board_fast_first_8ead8296_20261227/analysis/seven_left_out_half_clock.txt)); on the FPGA they are not shown.
- **Two of the 8 tests of `inv_w2` are too long:** random (493,006 lines), wrong_length_and_low_end (356,197 lines). The table of the replayer has 262,144 lines. `too_long.tsv` lists all 9 tests of the 12 slower protocols that do not fit.

**What this shows and what it does not.** The inputs are a recording, so the other side does not react to what the chip sends; whether the outputs follow the specification is judged by the frozen tests in simulation. The chip itself, other speeds and real devices are not tested here.

## Files

- `registration/board_inv6g/`: the registration (Korean), its file list and proof, the bit md5, the row table, the tests, the rows left out with the reason, the change to the tools, the runner differences, and `registration_check.txt` (639 of 639 registered files the same when this folder was built).
- `runs/board_inv6g/`: the step log and the monitor; per run the verdict, the result lines and the judge outputs, and the run folder packed without raw captures and script copies (the files not packed are listed by SHA-256).
- `tools/`: the tools that prepared, registered and judged the rows.
- `tests.tsv`, `result.json`: the status of every test; `_subs.txt`, `original_files.sha256`: as in the other board folders.
