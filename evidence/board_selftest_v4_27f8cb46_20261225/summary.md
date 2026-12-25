# board_selftest_v4_27f8cb46_20261225

The board self test of the submitted RTL (v4, `src/` tree `8c316b21`, `RTL_REV` `0x10`) on the ZCU104, bit MD5 `27f8cb46`: the chip's own SRAM self test and the bring-up, three rounds. An FPGA emulation, not a chip.

**Result: `SELFTEST_JUDGE PASS 3 of 3 rounds`**, as registered.

| Round | SRAM self test (five macros, March C- and March SS) | Bring-up |
|---|---|---|
| 1 | 10 of 10 | 15 PASS 0 FAIL 1 SKIP, revision 0x10 |
| 2 | 10 of 10 | 15 PASS 0 FAIL 1 SKIP, revision 0x10 |
| 3 | 10 of 10 | 15 PASS 0 FAIL 1 SKIP, revision 0x10 |

- Why: `docs/flexibility.md`, section 1, asks for the board self test with the submitted bit (bring-up and the SRAM self test). Until this run it had been made on the v1 bit `45bdd3f5` and on earlier ones, not on v4.
- Registered before the run: [`registration/PREREG_selftest_v4.md`](registration/PREREG_selftest_v4.md), time stamp made at 20:41:27 on 2026-12-25 (KST), first command finished at 20:42:57, last at 20:43:13.
- What the judge asks: every MBIST line with the run length and the twelve result bytes computed from the macro and the algorithm, and all 15 bring-up steps with the revision `0x10` ([`tools/judge_selftest.py`](tools/judge_selftest.py)). Before the board was touched it was tried on the outputs of the v1 bit ([`tools/v1_transcript`](tools/v1_transcript)): it refused them only for the revision `0x0d` and saw each of seven changes made in them (`run/runner_stdout.txt`).
- This was the only run; nothing was repeated.

## What it does not show

- Nothing about silicon. The five SRAMs are block RAMs of the FPGA behind the chip's own self-test logic, so this checks that logic and the host commands, not SRAM cells.
- No pin of a header is driven: the eight `uio` lines are modelled inside the FPGA (the wrapper's loop mode). The one skipped step (`board`) does not exist on this pin layer, and one input (`ui[7]`) is not wired.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its OpenTimestamps proof |
| `run/03_logs/mbist_*.txt`, `bringup_*.txt` | the six outputs, as printed on the board |
| `run/judge.txt`, `run/RESULT_lines.txt`, `run/runner_stdout.txt` | the verdict, the runner's lines, all it printed |
| `run/03_logs/current.tsv`, `boot.txt`, `load.txt`, `restore.txt` | supply current, the boot id before and after, the load, the idle bit put back |
| `tools/` | the runner, the judge, the host program, the common board sequence and the script that built this folder; the library is `host/pehost/` here |
| `registration_check.txt` | every file of the registration against what ran |
| `redactions.tsv`, `original_files.sha256` | the board's home folder, the JTAG cable's serial number and the board's address were replaced; SHA-256 of every file before that |

Run the judge again: `python3 tools/judge_selftest.py run/03_logs`.
