# Checking the claims from this repository

**The numbers of the README in one command.** `python3 tools/recheck.py` counts the main numbers of the [README](../README.md) and of [writeup.md](writeup.md) again from the logs and result files of this repository, and prints for each the value in the text, the value counted now, whether they are the same, and the file. It needs only Python 3.8 or later and takes under a minute; `--list` shows the checks, a name runs one of them, `--find` only looks for the numbers in the two texts, and the exit code is 1 if a number differs or its sentence is no longer found. The column `counted from` says whether it counted raw log lines or the entries of a table of results; not every number of the README is covered. Some lines of its output:

```
check              number                              text     value       recounted   same  counted from      file
sealed             trials                              README   10,000      10,000      yes   raw lines         evidence/board_known_answer_c16c4d8b_20261225/run/run_main/vcp.txt.gz
sealed             trials with a true hash             writeup  9,388       9,388       yes   raw lines         evidence/board_known_answer_c16c4d8b_20261225/run/run_main/vcp.txt.gz
uart               characters right                    README   18,400,000  18,400,000  yes   raw lines         evidence/board_g474_units_c16c4d8b_20261226/run/run_main/uart_*.txt
tests              tests                               README   1,473       1,473       yes   table of results  evidence/regression_r6_8c316b21_20261225/results_xml.tar.xz
mutation           caught                              README   1,363       1,363       yes   raw lines         evidence/mutation_v4_042dc351_20261227/data/records.jsonl.xz
...
RECHECK PASS (91 numbers, 0 differ)
```

Each row is a command to paste into a fresh clone of this repository, the last line it prints, the time it took, and the tools it needs. The numbers of the claims are those of [submission_details.md](submission_details.md#claims-and-evidence). The rows marked "this tree" were run on a copy of this repository's one commit, made the way a reviewer gets it:

```sh
git clone -b submission https://github.com/TAEHYUN991813/four-hart-protocol-emulator.git && cd four-hart-protocol-emulator
```

Their logs, times and exit codes are in two folders (`runs.tsv`, `logs/<id>.log`; each README says which commit and machine its rows ran on). The eight long rows (`fw_controls`, `test_py`, `shard_su`, `shard_pel`, `shard_dly`, `shard_mbist`, `shard_usb_fs`, `equiv_gl`) are in [evidence/claims_A_e2efae78_20261225](../evidence/claims_A_e2efae78_20261225): they ran on a single-commit copy of commit `e2efae78`, whose files they read are the same as in this tree (git ids compared, fingerprint SAME 25, `fp_compare_be162494.txt`); the earlier runs are in [evidence/claims_A_e80d7aa8_20261224](../evidence/claims_A_e80d7aa8_20261224), [evidence/claims_A_042dc351_20261224](../evidence/claims_A_042dc351_20261224) and [evidence/claims_A_8c316b21_20261224](../evidence/claims_A_8c316b21_20261224). The other rows are in [evidence/claims_B_be162494_20261225](../evidence/claims_B_be162494_20261225), run on the regression evidence commit `be162494`, which differs from `ab117667` in two documents only. There 30 of the 31 rows gave their expected lines and exit codes (the A fingerprint differed from the one registered, so the eight long rows ran again too), and `doc_controls` failed: `DOC_CONTROLS FAIL (26 of 28 planted errors caught; 2 need the development history, not run)`, because one planted error was not applied: its anchor, the RTL tests row of `docs/submission_details.md`, did not occur exactly once, the sentence that `ab117667` corrected. The six rows whose inputs changed after `be162494` (`evidence`, `ledger`, `readme_numbers`, `doclinks`, `doc_controls`, `phmap`) ran again under a registered addendum on the coverage commit `65d92aef` and all gave their expected lines, `doc_controls` 28 of 28 ([evidence/claims_B_65d92aef_20261225](../evidence/claims_B_65d92aef_20261225)); their times below are of that run, and the files the other rows read are the same as at `be162494`. The earlier runs are in [evidence/claims_B_c277596b_20261224](../evidence/claims_B_c277596b_20261224) and [evidence/claims_B_8c316b21_20261224](../evidence/claims_B_8c316b21_20261224). All ran on a shared Linux machine; the times are of loaded machines. The v2 runs are in [evidence/claims_rerun_a3aca5e2_20261223](../evidence/claims_rerun_a3aca5e2_20261223). A number shown as "…" grows with the repository (files, ledger entries) or is a wall time of the machine (`wall_s`), and is not part of the check. The `test_py` command keeps only the summary line of the cocotb run, so its last line does not depend on the locale or the folder make reports. Rows marked "logged run" were not repeated on this tree; they point to the run that is. The v1 runs are in [evidence/claims_rerun_20261210](../evidence/claims_rerun_20261210).

Tools: Python 3.10 or later for every row. Icarus Verilog and cocotb 2.0.1 for the RTL rows (the runs here used Icarus 11.0; the regression in the evidence used a later Icarus on other machines). YoWASP Yosys 0.55 (`pip install yowasp-yosys`) for `struct`, `loop` and `equiv_gl`. The OpenTimestamps client (`pip install opentimestamps-client`) for the time rows. Neither is in the install lines of the README. `equiv_gl` also needs `yosys-abc` on `PATH`, or `ABC=<path to yosys-abc>` before the command: YoWASP Yosys does not provide it; the OSS CAD Suite (github.com/YosysHQ/oss-cad-suite-build) and the `yosys` package of Ubuntu do. It also needs a PDK whose stdcell liberty `ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib` is under `PDK_ROOT`, as the `ciel enable` line of the README installs it (a PDK with the Verilog cell models only is not enough). **Without `yosys-abc` the script runs for about 20 minutes and then prints `NOT PROVED` and `FAIL`; that is a missing tool, not a counterexample.** The first line of `formal/equiv_gl_build/lemma.log` and of `formal/equiv_gl_build/dprove.log` then reads `yosys-abc: command not found`. `evidence` needs `xz`.

## Firmware and timing

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `fw_count` | `183` | 0.0 s | the firmware files ([submission, results](submission_details.md#results-at-a-glance)), without the 16 control copies of the fourth blind round listed in `firmware/controls_r4.txt` | `ls firmware/*.pe firmware/gen/*.pe \| grep -vxFf firmware/controls_r4.txt \| wc -l` | shell |
| `peasm` | `23 words, hart1=12` | 0.1 s | a firmware assembles with the repository's assembler | `python3 tools/peasm.py firmware/uart.pe -o /tmp/uart.hex` | Python |
| `petime` | `hart 1 (entry 12): PASS, 2 twait reached, 2 always in time, least margin 47 timer unit(s), 38 states` | 0.1 s | the static deadline check of a firmware | `python3 tools/petime.py firmware/uart.pe` | Python |
| `asm_compat` | `ASM_COMPAT PASS` | 1.4 s | old and new assembler give the same words | `python3 test/check_asm_compat.py` | Python |
| `fw_controls` | `FW_CONTROLS PASS (3 of 3 planted bugs caught)` | 2220.0 s | planted firmware bugs fail their named test | `python3 tools/fw_controls.py test/fw_controls/sht1x.json` | Python, Icarus, cocotb |

## RTL simulation (claims 2, 5 and 10 of [submission_details.md](submission_details.md#claims-and-evidence))

The regression of the RTL in `src/` (v4) is [evidence/regression_r6_8c316b21_20261225](../evidence/regression_r6_8c316b21_20261225) (logged run on commit `e2efae78`; the earlier v4 runs are [evidence/regression_r3_8c316b21_20261224](../evidence/regression_r3_8c316b21_20261224) and [evidence/regression_src_8c316b21](../evidence/regression_src_8c316b21); that of v2 is [evidence/regression_src_a3aca5e2](../evidence/regression_src_a3aca5e2)). Before it, every run of the regression of the v1 RTL was run again on commit 1507748c: [evidence/regression_tree_1507748c](../evidence/regression_tree_1507748c), 187 runs, 1178 tests, 1140 pass, 0 fail, 38 skipped, the same counts as the logged regression of the v1 RTL, [evidence/regression_src_a5e5cff8](../evidence/regression_src_a5e5cff8). Its runs were split over three machines, all with Icarus 11.0 and cocotb 2.0.1; `run/hosts.tsv` names the machine of each run, and a module run on two machines keeps the run that ended first. `python3 tools/ci_shards.py runs` lists the make command of each run, and `python3 tools/ci_shards.py run <module>` runs one. On this tree the following were run:

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `test_py` | `TESTS=19 PASS=19 FAIL=0 SKIP=0` | 848.7 s | claim 2: edges land where the firmware says, the late flag | `set -o pipefail; cd test && make -B --no-print-directory 2>&1 \| grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]* SKIP=[0-9]*'` | Icarus, cocotb |
| `shard_su` | `test_su ok TESTS=27 PASS=27 FAIL=0 SKIP=0 wall_s=…` | 97.0 s | the shift unit | `python3 tools/ci_shards.py run test_su` | Icarus, cocotb |
| `shard_pel` | `test_pel_model ok TESTS=9 PASS=9 FAIL=0 SKIP=0 wall_s=…` | 1672.7 s | claim 4 in simulation: the launcher | `python3 tools/ci_shards.py run test_pel test_pel_model` | Icarus, cocotb |
| `shard_dly` | `test_dly ok TESTS=13 PASS=11 FAIL=0 SKIP=2 wall_s=…` | 1473.3 s | claim 5 in RTL: the delay lines (the two skipped tests are the SDF ones, run at gate level) | `python3 tools/ci_shards.py run test_dly` | Icarus, cocotb |
| `shard_mbist` | `test_mbist_chip ok TESTS=7 PASS=7 FAIL=0 SKIP=0 wall_s=…` | 1550.1 s | claim 10: the memory self test through the host link | `python3 tools/ci_shards.py run test_mbist_chip` | Icarus, cocotb |
| `shard_usb_fs` | `test_usb_fs ok TESTS=8 PASS=7 FAIL=0 SKIP=1 wall_s=…` | 3683.6 s | the USB full-speed device and its firmware (the skipped test is the SDF one, run at gate level) | `python3 tools/ci_shards.py run test_usb_fs` | Icarus, cocotb |

## Proofs and the netlist (claims 3 and 8)

The proof that no hart can change another one except through what they share (claim 3) has a script of its own, with its planted errors. It took 38 minutes and ends with `NONINTERFERENCE_ALL PASS` ([evidence](../evidence/noninterference_8c316b21_20261225)):

```sh
bash evidence/noninterference_8c316b21_20261225/tool/run_all.sh src /tmp/noninterference
```

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `equiv_gl` | `PASS: tt_um_taehyun9999_protocol_emulator.v is sequentially equivalent to the RTL (after reset)` | 4182.9 s | claim 8: the hardened netlist behaves like its RTL | `SRC_REV=HEAD PDK_ROOT=<pdk> YOSYS=yowasp-yosys formal/run_equiv_gl.sh gl/tt_um_taehyun9999_protocol_emulator.v` | YoWASP Yosys, `yosys-abc` on `PATH` (see Tools above), IHP PDK with its stdcell liberty |
| `verify_src` | `VERIFY_SRC PASS` | 0.1 s | the netlist comes from the `src/` of this tree | `python3 tools/hard_gate.py verify-src gl/tt_um_taehyun9999_protocol_emulator.v --src-rev HEAD` | Python, git |
| `struct` | `STRUCT_CHECK PASS (work tree, configurations asic,zcu104,zcu104_ext)` | 13.3 s | the structural rules of the RTL | `python3 tools/struct_check.py` | Python, YoWASP Yosys |
| `loop` | `LOOP_CHECK PASS (0 logic loops; …)` | 3.2 s | no combinational loop | `python3 tools/loop_check.py` | Python, YoWASP Yosys |
| `ctl_apply` | `CTL_APPLY PASS` | 19.8 s | the planted bugs of the proofs still apply to `src/` | `bash tools/ctl_apply.sh . && echo CTL_APPLY PASS` | shell |

Claim 3 (the isolation and power-on proofs) and the other formal scripts: logged runs in [formal/README.md](../formal/README.md), commands and times in [submission_details.md, Rechecking](submission_details.md#rechecking-claims-3-5-6-and-8). The eight formal scripts were run again on 2026-12-10 on the v1 RTL (commit 1507748c, 14400 s per script): [evidence/formal_tree_1507748c_20261210](../evidence/formal_tree_1507748c_20261210), 8 of 8 pass and 83 of 83 planted bugs caught; core isolation is bounded: BMC from reset, 44 frames (reference run of 2026-12-08: 45; the 14400 s limit stopped it 1 frame shallower), no unbounded proof (`summary.md`). Core isolation run again with a 25000 s limit (2026-12-10 to 2026-12-11, `rerun_20261211/`): BMC from reset to 45 frames, the same as the reference run, and 6 of 6 planted bugs caught, MUTANT 1 to 5 in that run and MUTANT 6 in a separate run of the same script lines after the remote machine restarted. On the RTL in `src/` the isolation of all four harts is proved without a depth bound: [evidence/noninterference_8c316b21_20261225](../evidence/noninterference_8c316b21_20261225), with the command to run it again. Claims 5 and 6 at gate level with SDF need the netlist's SDF files, which are in [evidence/sdf_final_d5e01a4c_20261209](../evidence/sdf_final_d5e01a4c_20261209) for this netlist (for the v4 netlist: [evidence/sdf_final_4ea9936d_20261224](../evidence/sdf_final_4ea9936d_20261224)); the same table gives the command, the inputs and the logged times. Run again from the same commit on 2026-12-10 with the netlist and SDF files of the v1 final netlist (MD5 `d5e01a4c`), Icarus Verilog 13 and cocotb 2.0.1 on one remote Linux machine: [evidence/gl_tree_1507748c_20261210](../evidence/gl_tree_1507748c_20261210), `test/test.py` 19 of 19 without delays, `test_dly_sdf` 2 of 2 in each of fast, typ and slow, and `test_usb_fs_fw_fine_sdf_pb` passing in fast and typ and failing in slow (1.072 ns against the test's 1.0 ns limit), each verdict and measured value as in the runs of 2026-12-09 (`compare.txt`).

## Hardening input and freeze

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `src_tree` | `8c316b21ae05f4262fd10074bb8f46d7e16cbb9e` | 0.0 s | the `src/` of the submitted design | `git rev-parse HEAD:src` | git |
| `hardening_input` | `HARDENING_INPUT PASS (7 checks, 0 problems)` | 0.7 s | the hardening input is the submitted `src/` | `python3 tools/hardening_input_check.py` | Python, git |
| `freeze` | `freeze check release..HEAD: PASS (digest 5401ed944174a475de118b3193df5c1a28d475078eaf5f1a2962a72cba6a433e)` | 22.2 s | the digest of src/ and macro/ at HEAD against the value in this row, and that every planted bug still applies (the tag is moved to HEAD first, so the comparison with the tag always passes) | `git tag -f release HEAD >/dev/null && python3 tools/freeze_check.py check --tag release` | Python, git |

## Board records (claims 4, 9 and 11)

A board run needs the bench ([overview, Board demonstration](overview.md#board-demonstration-earlier-rtl-against-real-devices)); from this tree the recorded verdicts are read again.

The main measurement can be counted again from what the host printed during the runs. These programs share no code with the judge of the runs, need only Python (one needs Perl), and take less than three seconds of computing time each:

```sh
# the host hides its timing: 10,000 trials, then 5,000 (opens every seal, counts the trials, works out the errors)
python3 evidence/board_known_answer_c16c4d8b_20261225/tools/recount.py evidence/board_known_answer_c16c4d8b_20261225/run/run_main/vcp.txt.gz
python3 evidence/board_known_answer_zone_c16c4d8b_20261225/tools/recount_zone.py evidence/board_known_answer_zone_c16c4d8b_20261225/run/run_main/vcp.txt.gz
# eight hours of repeated searches; the search with and without the launcher (the last line of both: RECOUNT OK)
R=evidence/board_k3b_v4_repeat_c16c4d8b_20261225; python3 $R/recount/recount_rep.py $R/run1 $R/run2 $R/run3 $R/run4 $R/run5
python3 evidence/board_launcher_compare_c16c4d8b_20261225/recount/recount_cmp.py evidence/board_launcher_compare_c16c4d8b_20261225/run
# the search while three other harts run UART and I2C: the captures clock by clock and the host's raw text
(cd evidence/board_search_beside_c16c4d8b_20261226 && cat run/run_main/vcp.txt.gz.?? > /tmp/beside_vcp.txt.gz && python3 tools/count2_beside.py tools/prediction_beside_board.json run/04_capture_data/beside_together.jsonl run/run_solo/vcp.txt.gz /tmp/beside_vcp.txt.gz run/run_main/judge.txt run/04_capture_data/beside_cap_*.jsonl)      # COUNT2 AGREES 13 of 13
# when a vendor's I2C controller and a vendor's CAN controller read: 7,200 searches each
python3 evidence/board_i2c_window_27f8cb46_20261225/tools/recount_i2c_window.py evidence/board_i2c_window_27f8cb46_20261225/run
python3 evidence/board_i2c_g474_c16c4d8b_20261226/tools/recount_i2c_g474.py evidence/board_i2c_g474_c16c4d8b_20261226      # over wires, against an STM32G474: 2,880 searches
python3 evidence/board_can_sp_27f8cb46_20261225/tools/recount_can_sp.py evidence/board_can_sp_27f8cb46_20261225/run
# eleven protocols against the hardware units of an STM32G474
(cd evidence/board_g474_units_c16c4d8b_20261226 && python3 tools/recount_units.py tools/plan_main.tsv run/run_main run/03_logs)      # UNITS_RECOUNT PASS, with the corrected rule for one control
# the same list for eight hours, with the rows that failed
python3 evidence/board_g474_soak_c16c4d8b_20261226/tools/check_rounds.py evidence/board_g474_soak_c16c4d8b_20261226      # CHECK_ROUNDS AGREE
# the same list for eight hours again, with both likely causes removed
python3 evidence/board_g474_soak2_c16c4d8b_20261226/tools/check_rounds.py evidence/board_g474_soak2_c16c4d8b_20261226      # CHECK_ROUNDS AGREE
# an SD card and Zephyr's unchanged SD driver: the counts again, from the bytes as they came from the port
(cd evidence/board_sdcard_c16c4d8b_20261226 && perl tools/board/recount_sdcard.pl tools/board/plan_main.tsv run/run_main)      # RECOUNT_END trouble 0
# an SPI device that sets its reply to its host, against the SPI unit of an STM32G474 (needs Perl)
(cd evidence/board_selftune_c16c4d8b_20261226 && perl tools/board/recount_tune.pl tools/board/plan_tune.tsv run/run_main)      # RECOUNT_END trouble 0
# five protocols from the lottery, and PS/2, against an STM32G474 and public code
(cd evidence/board_g474_lottery_c16c4d8b_20261226 && python3 tools/recount_lottery.py tools/plan_main.tsv run)      # RECOUNT_DONE rows=31 pass=26 fail=0 missing=0 not_ruled=5
# two protocols that the chip only received, SWO and I2S, from units of an STM32G474
(cd evidence/board_g474_swo_i2s_c16c4d8b_20261226 && python3 tools/recount_swo_i2s.py tools/plan_main.tsv run)      # RECOUNT_DONE rows=16 pass=16 fail=0 missing=0
# eight protocols that did not exist, against programs that other agents wrote from the texts: every exchange and every time again
(cd evidence/board_invented_c16c4d8b_20261227 && python3 tools/judge_inv.py tools/plan_main.tsv run | tail -n 1)      # INV_JUDGE PASS rows=36 controls=20 pass=36 fail=0
# when a UART receiver looks at the line: the microcontroller, whose manual says it, and the USB converter of the FPGA board, whose data sheet does not
(cd evidence/board_uart_moment_8c316b21_20261227 && python3 tools/judge/judge_um.py g474 g474 | tail -n 1; python3 tools/judge/judge_um.py conv conv | tail -n 1)      # UM_JUDGE conv PASS
# the USB converter of the FPGA board: ten speeds, both directions (the I2C judge needs the contents of the memory chip, which are not copied)
(cd evidence/board_parts_8c316b21_20261227 && python3 run_uart/05_scripts/judge_parts.py uart run_uart | tail -n 1)      # PARTS_JUDGE uart PASS
# the SD card program of the first test and a corrected one, with hosts that pause between bytes; one row of this run failed, and this second count names it as trouble
(cd evidence/board_sdcard_fix_c16c4d8b_20261227 && perl tools/board_next/recount_sdcard.pl tools/board_next/plan_compare.tsv run/run_main | tail -n 1)      # RECOUNT_END trouble 1
# the chip as the target of a debugger, over SWD and JTAG
(cd evidence/board_dap_c16c4d8b_20261227 && python3 tools/judge_dap.py tools/plan_main.tsv run | tail -n 1)      # DAP_JUDGE PASS 9 rows
# the chip finds when a debug probe reads its reply
(cd evidence/board_dapfind_c16c4d8b_20261227 && python3 tools/search/judge_find.py tools/search/plan_find.tsv run | tail -n 1)      # FIND_JUDGE PASS 8 rows: 300 searches with an unchanged OpenOCD, largest distance between an end that the chip found and ARM's reading 59 ns (limit 60 ns by the chip's own numbers, 66 ns in the timer's notes)
# a debugger that fails, and works after the chip has searched
(cd evidence/board_dapjfind_c16c4d8b_20261227 && python3 tools/jtag_search/judge_jfind.py tools/jtag_search/plan_jfind.tsv run | tail -n 1)      # JFIND_JUDGE PASS 57 rows, 10 verdicts
```

What they print is in the `recount/` folder of each run. The SRAM self test on the board, with the submitted RTL and in an older record of the v1 RTL:

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `board_selftest_v4` | `SELFTEST_JUDGE PASS 3 of 3 rounds` | 1.5 s | claim 9: the SRAM self test and the bring-up on the board, 3 of 3 rounds, on the submitted RTL (bit `27f8cb46`) | `(cd evidence/board_selftest_v4_27f8cb46_20261225 && python3 tools/judge_selftest.py run/03_logs)` | Python |
| `board_mbist` | `3 mbist rc 0: RESULT mbist PASS` | 0.0 s | the SRAM self test on the board, 3 of 3, on the v1 RTL (bit `45bdd3f5`; the v2 board runs have no SRAM self test) | `grep -h "RESULT" evidence/board_submitted_45bdd3f5_20261208/run/mbist_*.out \| sort \| uniq -c` | shell |

## Time evidence and the blind round

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `ots_prereg` | `To verify manually, check that Bitcoin block 981167 has merkleroot 4becebc0e449e926aab70f9ba071fc1a212d2293edd0d235852453353bf4f8e1` | 0.2 s | a board registration of the v2 design (the C1 run) existed before its run (exit code 1 without a Bitcoin node; the merkle root is checked against a block explorer) | `ots --no-bitcoin verify -f evidence/board_v2_b9921653_20261222/runs/c1oe_b9921653_20261222_1902/05_scripts/PREREG_c1_board_sub2.md evidence/board_v2_b9921653_20261222/runs/c1oe_b9921653_20261222_1902/05_scripts/PREREG_c1_board_sub2.md.ots` | OpenTimestamps client |
| `heldout` | `selftest: PASS` | 0.1 s | the draw of the held-out protocols | `python3 tools/heldout.py selftest` | Python |
| `sources` | `SOURCES PASS (37 records, 0 problems)` | 0.1 s | the source records of the held-out picks | `python3 tools/sources.py check` | Python |
| `timebox` | `TIMEBOX PASS (0 boxes, 0 events)` | 0.1 s | no box was recorded with this tool | `python3 tools/timebox.py check` | Python |

The commitment of the blind round and its freeze record: [README](../README.md) and [heldout/README.md](../heldout/README.md).

Protocols that did not exist when the circuit was frozen ([the twelve](../heldout/invented/README.md), [one of your own](your_protocol/README.md)):

```sh
# the features of the twelve follow from the public random number
python3 heldout/invented/draw_features.py verify heldout/invented/draw.json      # VERIFY PASS (12 protocols, round 6760166 of 2026-12-25T22:00:00Z)
# the frozen tests of one of them on the circuit in src/, over an hour in Icarus Verilog (a few minutes with Verilator, see the page of the twelve)
heldout/invented/check.sh inv_cd      # INVENTED_CHECK inv_cd PASS 14 of 14
# the protocol of the trial, which an AI agent made up in the role of a judge
mkdir -p ~/your_protocol && cp -r evidence/your_protocol_trial_8c316b21_20261227/stretto ~/your_protocol/ && docs/your_protocol/check.sh stretto      # YOUR_PROTOCOL stretto PASS 10 of 10
```

## The documents

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `evidence` | `EVIDENCE_CHECK PASS (… files, 0 errors)` | 16.9 s | the hashes, receipts and regression tables of `evidence/` | `python3 tools/evidence_check.py check` | Python, xz |
| `ledger` | `LEDGER_CHECK PASS (… entries, … mentions, 0 problems)` | 12.4 s | every number of the documents against its raw file | `python3 tools/ledger_check.py check` | Python |
| `readme_numbers` | `README_NUMBERS PASS (… markers, … entries, … files, 0 problems)` | 10.4 s | the marked numbers of the first-screen documents | `python3 tools/readme_numbers.py check` | Python |
| `doclinks` | `DOCLINKS PASS (0 problems)` | 0.9 s | every link and cited path exists | `python3 tools/doclinks.py` | Python |
| `doc_controls` | `DOC_CONTROLS PASS (28 of 28 planted errors caught; 2 need the development history, not run)` | 271.5 s | the three document checkers catch planted errors; in a single-commit clone, as this repository is, the two controls of the historical list need the development history and are not run (named in the output); in the development repository all 30 run and all 30 are caught | `python3 tools/doc_controls.py` | Python |
| `phmap` | `PRIVATE_HISTORY_MAP PASS (… rows, 0 problems)` | 2.4 s | the map from private commits to trees; a hash cited in the documents that has no row can be told apart only in the development repository, which has the commits: in a single-commit clone an unknown hash is not reported, so PASS there does not mean that every cited commit has a row | `python3 tools/private_history_map.py check` | Python |

## Needs the private development history

This repository has one commit. Commands that read older commits stop with `HISTORY_NEEDED` instead of a verdict; the trees of those commits are in [private_history_map.tsv](private_history_map.tsv) and the record of what git answered is [evidence/private_history_20261210](../evidence/private_history_20261210).

| Id | Last line printed | Time | Claim | Command | Tools |
|---|---|---|---|---|---|
| `struct_rev` | `HISTORY_NEEDED: commit 7192284c is not in this clone; …` (exit code 1) | 0.1 s | the structural check of an older commit | `python3 tools/struct_check.py --rev 7192284c` | Python, git |

Claim 1 (110 firmware files with `src/*.v` unchanged) is a diff of two older commits and needs the same history; the hashes it compares are in the claim's row of [submission_details.md](submission_details.md#claims-and-evidence).
