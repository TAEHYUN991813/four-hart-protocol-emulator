# board_search_beside_c16c4d8b_20261226

**The question.** The chip has four harts. On 2026-12-25 hart 0 alone found the moment at which an STM32G474 host reads, in a sealed test ([`board_known_answer_c16c4d8b_20261225`](../board_known_answer_c16c4d8b_20261225/summary.md)). In simulation the search gave the same answers while the other three harts ran other protocols ([`search_beside_three_20261226`](../search_beside_three_20261226/README.md)). Does that hold on the FPGA board too?

**The answer.** Yes. While one hart searched for the moment at which the STM32G474 host reads, the other three ran a UART sender, an I2C controller and an I2C target, and the search found two ends within one clock of those found alone in all 64 open settings (largest difference 1 and 1 clocks); every UART and I2C edge that the chip recorded came at the clock the simulation predicted. On the FPGA board, not only in simulation.

**Result: `BESIDE_JUDGE AGREES`** (13 of 13 rule lines pass); the second count says `COUNT2 AGREES` (13 of 13). The sealed test's judge on the same run: `KA_JUDGE AGREES true envelopes matched 9322 of 9322, false envelopes noticed 678 of 678`. The chip is the submitted design in an FPGA, not silicon.

| Rule | What it asks | Result | The judge's line | Second count |
|---|---|---|---|---|
| R0 | The chip image: core 0 holds the sealed search program word for word (words 0 to 273) | **PASS** | core 0 words 0..273 equal images_pel_auto2.json: True | not ruled |
| R1 | The sealed test's own judge (`judge_ka.py`, unchanged) on the run with all four harts | **PASS** | judge_ka.py: KA_JUDGE AGREES true envelopes matched 9322 of 9322, false envelopes noticed 678 of 678 | same |
| R2 | The search alone and with the three others: the same 64 open settings, both ends within one clock of each other | **PASS** | 64 open settings 64/64 rows, largest \|dlo\| 1 \|dhi\| 1, settings over 1 clock 0 []; c_lo/c_hi alone (-0.63, -5.99) together (-0.6, -6.0) | same |
| R3 | The chip's capture of P4 to P7, at the start and the end of the run with all four harts and in three short runs: every edge of each UART frame and I2C transaction at the clock the simulation predicted, the bytes right; the board's run of all four the same as its runs of each side alone | **PASS** (6 of 6 lines) | every capture as predicted | same |
| R4 | Control: one `nop` before the target's ACK must move the I2C edges, and only them | **PASS** | UART as joint True; I2C differs from joint True; equals the control prediction True | same |
| R5 | Late flags at the end: none on core 0; on core 1 only the I2C controller's wait for the host | **PASS** | core 0 late 0x0 (want 0), core 1 late 0x8 (want 0 or 0x08) | same |
| R6 | During the 10,000 hidden trials: every I2C reply right in every refill round, no host error | **PASS** | rounds 43301, I2C replies right 43302 (the rounds and the start capture's round), wrong 0, host errors 0 | same |
| R7 | The host's pins do not hold P4 to P7: PADS[15:8] read back as 0 in every log | **PASS** | PADS[15:8] = 0 read back in 5 of 5 logs | same |

## What ran on the chip

| Hart | Program | Pins |
|---|---|---|
| 0 | the search of the sealed test, `spi_device_pel_auto2.pe`, unchanged | P0 to P3, to the host |
| 1 | a UART sender (`firmware/uart.pe`), 500 kbit/s | P4 |
| 2 | an I2C controller (`firmware/i2c_master.pe`) | P5 (SCL), P6 (SDA) |
| 3 | an I2C target at address 0x42 (`firmware/i2c_target.pe`, its delay input tied to 0) | P5, P6 |

Harts 2 and 3 talk to each other on the same two open-drain lines; the chip joins them as a wired AND. The host and its program are those of the sealed test: 10,000 hidden trials, 0 unreadable. In one session the search ran alone with the sealed image (64 open settings), then the chip ran four short capture runs, then all four harts together through the whole sealed test.

## What this does not show

- P4 to P7 do not go to any pin of the board. They were seen only by the chip's own capture memory (512 changes and the time between them), so no device of another maker received the UART or the I2C. The I2C target is hart 3 of the same chip; nobody received the UART.
- The capture records the pad model of the FPGA after the chip's input synchronizer, so the lines pass once through the FPGA wrapper.
- Only the edges inside each UART frame and each I2C transaction are compared. When a transaction starts depends on the host's software, so the time between protocols is not compared.
- The I2C target is not the file of `firmware/` byte for byte: its four `gpi r3` were changed to `ldi r3, 0`, because on this board that input is the host's MOSI.
- The I2C write of each capture run was given while the controller (hart 2) was paused, so the captures do not show a controller that waits for late host bytes. That happens in the refill rounds during the hidden trials, where only the values of the replies are checked.
- The UART bytes of the refill rounds are received by nobody. That the UART was right during the run rests on the captures at its start and its end.
- In simulation hart 3 sent DShot600; on the board it is the I2C target, so that the controller has a partner. The simulation result is not used here.
- One board, one host, one room temperature. An FPGA emulation of the v4 RTL, not the chip.

## How it was done

- The rules, the prediction and the files were fixed in the [registration](registration/PREREG_search_beside_board.md) (in Korean) before the run; its time stamp: 2026-12-26 22:29:09. The bit was loaded at 22:43 and the judge spoke at 22:53 (KST), on 2026-12-26. Run once.
- The prediction is a simulation of the same RTL with the same sequence of host commands ([tools/sim/test_beside_board.py](tools/sim/test_beside_board.py), [tools/prediction_beside_board.json](tools/prediction_beside_board.json), [tools/prediction_summary.txt](tools/prediction_summary.txt)).
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `c16c4d8b`.
- The judge run again on this copy prints the same lines as in the run; `judge_ka.py` run again prints the same lines ([`rerun/`](rerun/same.txt)).
- A second count, which shares no code with the judge ([tools/count2_beside.py](tools/count2_beside.py)), reads the captures clock by clock and the host's raw text with its own patterns. It says `COUNT2 AGREES`, and it agrees with the judge on 12 of the 12 rule lines it rules on ([`recount/compare.txt`](recount/compare.txt)); it does not rule on R0, the image check. Run again here it prints the same lines as in the run.
- `registration_check.txt`: 22 of 22 files of the registration table are the ones that ran.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its time stamp proof |
| `run/` | the run: the host's raw text (`run_main/` with all four harts, `run_solo/` alone), the board's logs (`03_logs/`), the chip's captures (`04_capture_data/`), both judges, the second count |
| `development/` | the development runs before the registration; not used for any claim |
| `rerun/`, `recount/` | the judges run again on this copy; the second count and its comparison with the judge, rule by rule |
| `tools/` | the registered files, the sealed test's tools as they ran, the simulation and the desk test |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: first join the cut files: `cat run/run_main/vcp.txt.gz.?? > run/run_main/vcp.txt.gz`. `KA_DIR=tools python3 tools/judge_search_beside.py --pred tools/prediction_beside_board.json --images tools/images_beside.json --together run/04_capture_data/beside_together.jsonl --cap run/04_capture_data/beside_cap_joint.jsonl --cap run/04_capture_data/beside_cap_solo_uart.jsonl --cap run/04_capture_data/beside_cap_solo_i2c.jsonl --cap run/04_capture_data/beside_cap_ctl_nop.jsonl --ka-solo run/run_solo/vcp.txt.gz --ka-joint run/run_main/vcp.txt.gz --ka-judge run/run_main/judge.txt` and `python3 tools/count2_beside.py tools/prediction_beside_board.json run/04_capture_data/beside_together.jsonl run/run_solo/vcp.txt.gz run/run_main/vcp.txt.gz run/run_main/judge.txt run/04_capture_data/beside_cap_joint.jsonl run/04_capture_data/beside_cap_solo_uart.jsonl run/04_capture_data/beside_cap_solo_i2c.jsonl run/04_capture_data/beside_cap_ctl_nop.jsonl`. The bit is not copied (`bitstream.sha256`).
