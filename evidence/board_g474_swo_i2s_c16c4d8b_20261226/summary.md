# board_g474_swo_i2s_c16c4d8b_20261226

Can the chip receive what the hardware of another maker sends? Here the senders are two hardware units of an STM32G474 microcontroller, and the chip only receives:

- **SWO (trace output).** The ITM and TPIU trace units of the G474 put the ITM protocol on pin PB3, as NRZ (UART) or Manchester code. A debugger normally reads this line; here the chip's program reads it on its pin P3.
- **I2S (audio).** The SAI1 audio unit of the G474 is the I2S controller: it makes the bit clock, the word select and the data. The chip's program is the I2S target receiver.

A program on the G474 switches the units on and gives them numbers made from a seed. The board computer reads what the chip received from the chip's data memory and compares it with the same numbers.

**Result: `UNITS_JUDGE PASS`**: 21 of the 21 rows passed (14 settings, 7 controls).

## SWO: the G474 sends, the chip receives

| Row | Line code | Rate | G474 bit time against the chip's | Packets the G474 wrote | Right in the chip | Wrong | Missing | Verdict |
|---|---|---|---:|---:|---:|---:|---:|---|
| `swo_nrz_250k` | NRZ (UART) | 250 kbit/s | +0.0 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_nrz_250k_ts` | NRZ (UART) | 250 kbit/s, timestamps on, packets of 1 and 2 bytes | +0.0 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_nrz_250k_m2` | NRZ (UART) | 250 kbit/s, the G474 about 2 % slower | +1.9 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_nrz_250k_p2` | NRZ (UART) | 250 kbit/s, the G474 about 2 % faster | -1.9 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_nrz_500k` | NRZ (UART) | 500 kbit/s | +0.0 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_nrz_125k` | NRZ (UART) | 125 kbit/s | +0.0 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_man_250k` | Manchester | 250 kbit/s | +0.0 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_man_250k_ts` | Manchester | 250 kbit/s, timestamps on, packets of 1 and 2 bytes | +0.0 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_man_250k_m2` | Manchester | 250 kbit/s, the G474 about 2 % slower | +2.1 % | 2,000 | 2,000 | 0 | 0 | PASS |
| `swo_man_125k` | Manchester | 125 kbit/s | +0.0 % | 2,000 | 2,000 | 0 | 0 | PASS |

## I2S: the G474 sends, the chip receives

| Row | Format | Frames the G474 sent | Reads of the chip's buffer by the board | Frames checked | Wrong | Verdict |
|---|---|---:|---:|---:|---:|---|
| `i2s_f0` | 0: bit clock 500 kHz, 16-bit slots, 15,625 frames/s | 625,004 in 40,000 ms | 37,311 | 223,866 | 0 | PASS |
| `i2s_f1` | 1: bit clock 1 MHz, 32-bit slots, 15,625 frames/s | 625,004 in 40,000 ms | 37,489 | 224,934 | 0 | PASS |
| `i2s_f2` | 2: bit clock 1 MHz, 16-bit slots, 31,250 frames/s | 1,250,004 in 40,000 ms | 59,822 | 119,644 | 0 | PASS |
| `i2s_f3` | 3: bit clock 2 MHz, 32-bit slots, 31,250 frames/s | 1,250,004 in 40,000 ms | 63,123 | 126,246 | 0 | PASS |

## The controls

Something is wrong on purpose: a planted error in the chip's program, or the two sides set differently. The control passes if the error shows in what the chip received.

| Wrong on purpose | What the chip received | |
|---|---|---|
| the G474 sends NRZ at 500 kbit/s, the chip expects 250 kbit/s | window started 0, ended 0; packets right 0, wrong 0, missing 0 | noticed |
| a chip program that takes a 4-byte packet as 3 bytes (NRZ, 250 kbit/s) | window started 1, ended 0; packets right 0, wrong 22, missing 0 | noticed |
| the same planted error, Manchester at 250 kbit/s | window started 1, ended 0; packets right 33, wrong 86, missing 9 | noticed |
| the G474 sends Manchester code, the chip expects NRZ | window started 0, ended 0; packets right 0, wrong 0, missing 0 | noticed |
| the G474 at a 4 MHz bit clock, faster than the receiver's limit (a clock period of 400 ns or longer, docs/i2s.md) | 2 frames checked, 2 wrong | noticed |
| a chip program whose left word keeps only 7 bits of its low byte | 219,180 frames checked, 218,429 wrong | noticed |
| the G474 marks the left word with word select high instead of low | 221,346 frames checked, 221,346 wrong | noticed |

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_swo_i2s.md) before the run. Its time stamp was made at 21:22:33 on 2026-12-26; the bit was loaded at 21:56 and the judge spoke at 22:13 (KST). Run once.
- The seeds come from a hash ([tools/make_plan_main.py](tools/make_plan_main.py)), so nobody picked them.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The chip's programs are `swo.pe` and `i2s.pe` of `firmware/`, with their pin numbers changed ([tools/swo_p3.pe](tools/swo_p3.pe), [tools/i2s_rx_g474.pe](tools/i2s_rx_g474.pe)). The G474 and the FPGA board are joined by wires on a breadboard.
- During the rows of the trace port the ST-LINK of the microcontroller's board kept an SWD connection open, because pin PB3 carries the trace only while the debug port is in that mode (RM0440, section 47.3); the connection read one identification register and nothing else. It was open at the start of 14 rows and still open at the end of 14 (the `SWD_HOLD` lines of [run/RESULT_lines.txt](run/RESULT_lines.txt)).
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)).
- A second script, which shares no code with the judge, counts again from what the chip sent to the board (every SWO byte, every tenth I2S buffer read) and rules on the chip's data only. It says the same as the judge for 21 of the 21 rows ([`recount/compare.txt`](recount/compare.txt)).

## What was measured before

- Development run of the SWO (TPIU) and I2S (SAI1) plan: all 21 rows of dev_all.tsv (14 measurement rows, 7 controls) were measured on the board, g474_swo_i2s_dev_c16c4d8b_20261226_2102 on 2026-12-26 from 21:02 KST (folder name) to 21:22 KST (last write of RESULT_lines.txt).
- A recount of the development folder with the kit's judge_units.py gives PASS for all 14 measurement rows (swo_nrz_250k, swo_nrz_250k_ts, swo_nrz_250k_m2, swo_nrz_250k_p2, swo_nrz_500k, swo_nrz_125k, swo_man_250k, swo_man_250k_ts, swo_man_250k_m2, swo_man_125k, i2s_f0, i2s_f1, i2s_f2, i2s_f3).
- All 7 controls pass by the judge's rule, that is, the planted error showed in each (ctl_swo_rate, ctl_swo_bug_nrz, ctl_swo_bug_man, ctl_swo_mode, ctl_i2s_speed_f4, ctl_i2s_bug_f0, ctl_i2s_fspol_f0).
- Changed after development (sha256 of the kit files against the copies in 05_scripts of the development folder): none.
- The development folder also records G474_RESTORE OK, RTL_REV 0x10.

In the first development run (2026-12-26, 20:29) the chip received nothing in any row, and both causes were in our program for the microcontroller and its runner. The trace port: no SWD connection was open, so the pin was JTDO and did not move; the microcontroller, reading its own pin, counted no edge without a connection and 162 edges in 2 ms with one. The audio port: the first of the two audio blocks does not run unless its bit clock has a pin, so the word select never moved. The runner now keeps the connection open and stops if it is lost, and the clock has a pin that is not wired. The chip's programs were not changed.

The development runs are kept beside the run. No number of theirs is used for a claim.

## The first development run

In the first development run (2026-12-26, 20:29 KST) the chip received nothing: 0 trace packets in its 14 trace-port rows and 0 audio frames in its 7 audio rows ([first_development/RESULT_lines.txt](first_development/RESULT_lines.txt)). Both causes were on the side of the microcontroller. It showed them itself, by counting the changes of its own pins in its input registers ([first_development/diag/20z_g474diag.txt](first_development/diag/20z_g474diag.txt), from the program [g474_diag_unit.c](first_development/diag/g474_diag_unit.c)). The trace port: pin PB3 carries the trace only while the debug port is in its SWD mode (RM0440, section 47.3), and after the programming tool had finished no SWD connection was open. In 2 ms the pin changed 0 times with no connection, 162 (NRZ) and 299 (Manchester) times while a connection was open, and 0 (NRZ) times after it was closed again. The audio port: the first of the two audio blocks of SAI1, which gives the word select and the data, does not run unless its own bit clock has a pin. Its word select stayed high in 9,231 of 9,231 reads in 5 ms (0 changes) and its buffer stayed full, while the bit clock of the second block, which has a pin, changed 5,000 times. For the run, the runner keeps an SWD connection open during the trace-port rows, and the bit clock of the first block has a pin with no wire (PB10, in [tools/g474_i2s_unit.c](tools/g474_i2s_unit.c)). The chip's programs and the bit were not changed.

## What it does not show

- No silicon: an FPGA is not the chip. One microcontroller, one set of wires.
- The chip only received. Its own SWO and I2S transmitters were not part of this run.
- SWO in Manchester code at 500 kbit/s and SWO in NRZ at 1 Mbit/s were not among the rows.
- The program on the G474 is ours: it tells the units what to send. The form of the packets, the line code and the clocks come from the units.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 25 of 25 files of its table are the ones that ran |
| `run/` | the run: the lines of the G474 as the computer read them (`run_main/`), of the board (`03_logs/`), the judge |
| `development/` | what was measured before the registration; not used for any claim |
| `first_development/` | the first development run, in which the chip received nothing, and the diagnosis on the G474 (`diag/`); not used for any claim |
| `rerun/`, `recount/` | the registered judge run again on this copy; the second count and its comparison with the judge |
| `tools/` | the registered files, the programs of both sides and the scripts behind this folder |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_units.py tools/plan_main.tsv run` and `python3 tools/recount_swo_i2s.py tools/plan_main.tsv run`. The bit is not copied (`bitstream.sha256`).
