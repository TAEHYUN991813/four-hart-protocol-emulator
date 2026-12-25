<!-- Rules and file forms to be followed by the subagents that make the new rows of the sigrok list (sub3, 2026-12-26) -->
English translation of RULES_for_agents.md.

# Rules for making a new row

Follow the conditions of section 3 and the rows of section 5 of the plan (`PLAN_sigrok_list.md`, time stamp 00:16:34). Row name = sigrok decoder name.

## To be kept
- In the working tree `07_WT/sigrok_list_sub3_20261226`, `src/`, `test/`, `firmware/` and `tools/` are only read. All new files go inside `heldout/sigrok_list/`: firmware `fw/<row>.pe` (+ at least one planted bug `fw/<row>_bug*.pe`), test `test/test_<row>.py`, note `notes/<row>.md`.
- All commands with `taskset -c 4,8 nice -n 19`. run_row.sh runs the simulation pinned to cores 5, 6 (from 12-26 00:4x). Large temporary files in /dev/shm. No git commit or push. Do not touch the board, JTAG or G474.
- The first line of a new source file is a role comment in Korean. No code after an end-of-line comment.
- There is only one outside judge, sigrok. The test does not lean on sigrok and judges with a model written from the specification (or data sheet). If it was made by looking only at the decoder source, write that in the notes.

## What the test (test_<row>.py) does
- The firmware path is `os.environ["ROW_FW"]`. `from test import Bench`, `from fw_host import ...` (test/test_morse.py as the example).
- Let the chip act as device or host on the wire, judge the expected values with a model, and check late flag 0 at the end (`@no_late_at_end` or `bench.no_late`).
- Write `os.environ["ROW_OUT"]/expect.json`: `{"pd": "<sigrok -P stack, channels p0..p7>", "ann": "<sigrok -A form>", "expect": [<annotation texts the decoder must output, in order>], "flip": {"ch": "p<n>", "t_ns": <start of the flip>, "dur_ns": <length>}, "t_from_ns": <optional>, "t_to_ns": <optional>, "speed": "규격 | 느리게 | 시간축을 줄여(samplerate 를 몇 배로)", "samplerate_scale": <only when the time base is shortened>}`. The three speed values are literal strings; they mean "specified speed", "slower" and "time base shortened (by what factor the samplerate)". flip is the place where one bit of expect lies (that one bit cell).
- run_row.sh leaves the pin record as `EDGE_LOG`, and the VCD is made with `vcd_from_edges` of `tools/sigrok_judge.py` (20 ns = 1 clock).

## Conditions to call a row finished (check yourself and write in the notes)
1. `bash heldout/sigrok_list/run_row.sh <row>` is PASS.
2. `python3 heldout/sigrok_list/judge_row.py <row>` is `ROW_JUDGE <row> AGREES` (the decoder outputs expect as it is, the flipped record differs).
3. `FW=<row>_bug.pe bash heldout/sigrok_list/run_row.sh <row>` is FAIL (the planted bug is caught).
4. notes/<row>.md: source (data sheet, specification, document number, otherwise "decoder source only"), what the decoder does not look at (timing margin, error handling in one phrase), words (peasm), speed, first failure and reason, and if it does not work, the reason.
The final judgement is the result of sub3 running judge_all.py again in a clean checkout.
