# Four harts at once on the ZCU104 (K2)

The submitted bit `0eeefc8d` runs four firmwares at once, one per hart, with no wiring change. The prediction of every capture entry is made in simulation and timestamped before the board run.

| hart | firmware | pin |
|---|---|---|
| core 0 hart 0 | SPI master through the shift unit (`SPI_FW` of `test/test_su_chip.py`) | P0 MOSI, P1 MISO, P2 SCK, P3 CS |
| core 0 hart 1 | UART transmitter, 500 kbit/s (hart 0 of `firmware/uart.pe`, TX = 4) | P4 |
| core 1 hart 2 | WS2812 (`firmware/ws2812.pe`, DIN = 5, count and bytes from data memory, every frame again after the latch) | P5 |
| core 1 hart 3 | DShot600 (`firmware/dshot.pe`, the value from data memory, as `test/test_four_protocols.py`) | P7 |

## What is observed, and what is not

- **The instrument is the chip's own capture memory.** The judgement uses only what the host reads through the chip's host interface: the deep capture (512 entries, prescale 0, so every entry time is exact to the clock) and STATUS. No device outside the chip records the pins. The FPGA's STAT register gives pin snapshots too, but a PS read of it takes hundreds of ns, which is far too coarse for clock-exact timing.
- **There is no device on the other side.** In loop mode (PADS bit 16) every pin is the FPGA's model of a Tiny Tapeout pad: the wired AND of the chip and the host, pulled up. So the SPI master reads MISO high, and the bytes it stores are `FF`. The other three firmwares only send. The simulation has no device either; `tb.v` pulls every line high, as the pad model does.
- **I2C is left out.** `test/test_four_protocols.py` uses an I2C master. Without a target it would stop after a NACK of its address, so WS2812 takes its hart.
- **The pad rule is not checked on the board.** `PadWatch` of the simulation has no board counterpart.

## Why the capture is the same on every run

`four_seq.py` is the host sequence. The board (`four_board.py`, pe_demo's `DemoChip`) and the simulation (`test/test_four_board.py`, `pehost.Chip` on `host_cocotb`) both run it:

1. Load both cores. The soft reset of the load empties the FIFOs.
2. Send SU_OWN, then the four UART bytes into the core 0 FIFO.
3. Send CAP_CFG (deep, prescale 0, trigger) and CAP_ARM.
4. Send **one CTRL byte that starts all four harts**. A CTRL byte without the soft-reset bit does not empty the FIFOs.
5. Wait 150,000 clocks, sending nothing. In that time the 512 entries fill and the capture stops by itself.
6. Read STATUS of both cores, send CAP_STOP, read the 512 entries and the SPI bytes.

Nothing the host does after the CTRL byte can move a pin edge, so the entries depend on the chip alone.

## Runs

The runs are listed in `images.json`, `runs`.

| run | harts | capture mask | trigger |
|---|---|---|---|
| `joint_a` | all four | P0..P4 (SPI, UART) | first fall of CS (P3) |
| `joint_b` | all four | P5, P7 (WS2812, DShot) | first fall of CS (P3) |
| `solo_spi`, `solo_uart`, `solo_ws2812`, `solo_dshot` | one each | its own pins | CS fall for SPI; otherwise the first change of a watched pin |
| `ctl_nop_b` | all four, one `nop` in front of the DShot hart | P5, P7 | first fall of CS |
| `joint_a_again` | as `joint_a` | | |

`joint_b` shows WS2812 and DShot timed from the same CS fall as `joint_a`, so the control is a move against the other harts, not against itself.

## Judgement (`judge_four.py`, written before the board run)

`python3 judge_four.py [--min-repeat N] <board log>` reports AGREES only when all of the following hold. The default N is 100.

- The board log and the prediction name the same SHA-256 of `images.json`.
- The log has N or more complete repetitions of the eight runs and ends with its DONE line.
- In every repetition, every run equals the prediction exactly:
  - every capture entry (pins and dt);
  - the entry count and the capture state;
  - the late flags of the four harts;
  - the SPI bytes the chip stored.
- `four_decode.check` passes on every repetition:
  - SPI MOSI is `3c a5 0f f0 55 aa 81 7e`;
  - the UART bytes are `4hrt` with their stop bits;
  - every complete WS2812 frame is `10 80 01 a5 3c 0f`, with highs of 16 and 32 clocks and bits 64 clocks apart;
  - DShot frames are value `0x82c6` (1046 with its checksum), with highs of 32 and 62 clocks and bits 84 clocks apart;
  - each protocol's edges in the joint run are the same as alone, over the span both records cover;
  - the nop control moves the DShot edges by one constant and leaves WS2812 unchanged;
  - `joint_a_again` equals `joint_a`.

A wrong option or file count prints the usage and exits with 2.

Simulation, `make -B NODUMP=1 COCOTB_TEST_MODULES=test_four_board` in `test/`, 2026-11-23: PASS, 909 s. All eight runs are full at 512 entries.

| check | simulation result |
|---|---|
| SPI MOSI | the eight bytes |
| UART | `34 68 72 74` |
| WS2812 frames | 2 joint, 3 alone |
| DShot frames | 5 joint, 9 alone, all `82c6` |
| edges against the same protocol alone | the same over 94,502 (SPI), 94,242 (UART), 37,772 (WS2812) and 32,731 (DShot) clocks |
| nop control | DShot moved by 2 clocks, WS2812 unchanged |
| repetition | the same entries |

`FOUR_WRITE=1` writes `images.json` and `prediction_four_20261123.json`. Without it the test compares the images with the committed `images.json`.

Controls of the judge, 2026-11-23, run on logs made from the prediction (3 repetitions, `--min-repeat 3`):

- The unchanged copy AGREES.
- Each of these copies DIFFERS:
  - one dt changed in `joint_b`, which the judge names as entry 300;
  - the DONE line missing;
  - another images hash;
  - the control's entries replaced by those of `joint_b`;
  - a late flag set;
  - one SPI byte changed;
  - the default `--min-repeat 100` on 3 repetitions.
- The option after the file name exits with 2.

## Board

The board run is done by the director.

- Load `0eeefc8d` and run `pe_demo.py id`.
- Stop the G474's SPI loop. Its wires on J55-2/4/5/7 are FPGA inputs in loop mode, and the FPGA drives only J55-1/3 there.
- Copy `four_seq.py`, `four_board.py` and `images.json` next to `pe_demo.py` and the copy of `host/pehost`.
- Run `sudo python3 four_board.py images.json four_board.log --repeat 100`.
- Run `python3 judge_four.py four_board.log` on the PC.

`four_board.py` has not run on a board yet. Its calls to pe_demo (`open_chip`, `route_can`, `usb_detach`, `R_PADS`, `loop`) are those of `fpga/zcu104_demo/host/spi_repeat.py`, which ran on the board.

Files: `four_seq.py`, `four_decode.py`, `four_board.py`, `judge_four.py`, `images.json`, `prediction_four_20261123.json`, `test/test_four_board.py`. Each has an OpenTimestamps proof (`.ots`) beside it.

## Board run 1 (2026-11-23, version 1): FOUR_JUDGE DIFFERS

The director ran `four_board.py` with the files of `9309c86` (OTS stamps matched; chip id 0x50, revision 0x07): 100 repetitions, 14:40:55 to 14:41:34 KST. The record is [evidence/board_k2_four_harts_0eeefc8d_20261123](../../../evidence/board_k2_four_harts_0eeefc8d_20261123) (committed as `df0098e`), and the judgement is kept as it came out:

```
WRONG 2 of 100 repetitions equal to the prediction entry for entry and pass the decoding checks
FOUR_JUDGE DIFFERS
```

- **Runs with one hart** (`solo_*`): 100 of 100 equal the prediction.
- **Joint runs**: two shapes. `joint_a` 51 and 49, `joint_b` 43 and 57, `ctl_nop_b` 48 and 52, `joint_a_again` 54 and 46.
- **Decoding checks**: in all 100 repetitions, every protocol decodes to what was sent (SPI, UART `4hrt`, WS2812, DShot `82c6`). Each protocol has the same edges in the joint run as alone.
- **The checks that failed**: the repetition check (47 repetitions) and the nop control (27).

**Cause.**

- In the second shape only the edges of UART (P4, core 0 hart 1) and DShot (P7, core 1 hart 3) move, by +2 clocks. SPI (hart 0) and WS2812 (hart 2) do not move.
- The two harts of a core own alternating clocks. `exec` in `src/pe_core.v` uses `run[1]` when `slot` is 1 and `run[0]` when it is 0, and `slot` keeps toggling from the last soft reset.
  - If the CTRL byte with the run bits lands in a clock with slot 0, harts 0 and 2 execute first.
  - If it lands in a clock with slot 1, harts 1 and 3 execute first.
  - So **the phase between the two harts of a core is set by the parity of the clock in which the run bits arrive.**
- The simulation's host timing is fixed, so version 1 predicted one parity. On the board the host's delay made both.
- The nop of the control moves DShot by 2 clocks, the same size as the parity. The control could therefore not be told from the other phase.

**Simulation of the second shape** (scratch run, not kept as a test):

| run | delay before the CTRL byte | result |
|---|---|---|
| `joint_a`, `joint_b` | 1 clock | entry for entry the board's second shape |
| `joint_a`, `joint_b` | 2 clocks | the prediction |

Every one of the 100 board repetitions of `joint_a` and of `joint_b` equals one of these two simulations: 51 + 49 and 43 + 57, none other. `ctl_nop_b` and `joint_a_again` split into two shapes the same way. They were not simulated with the extra clock.

## Version 2 (changed after board run 1)

Version 2 was made **after the result of board run 1 was seen**. Version 1 (`four_seq.py`, `four_board.py`, `images.json`, `prediction_four_20261123.json`, `test/test_four_board.py`) stays as it was, with its stamps. The judge is unchanged: `judge_four.py` and `four_decode.py` of version 1 run on the version 2 files.

What changed:

1. **The CTRL byte that starts the harts carries the soft-reset bit as well** (`four_seq_v2.py`). In `src/pe_hostif.v` (state S_CTRL) the run bits and `soft_rst` are loaded in the same clock. The soft-reset clock executes nothing and sets `slot` to 0, so harts 0 and 2 always take the first clock.
2. **The UART bytes come from data memory.** That soft reset empties the FIFOs. Hart 1 now runs hart 0 of `firmware/uart.pe` with `rxb` replaced by a load: the count is at data memory 0x10, the bytes start at 0xE0, and the hart halts after the last byte (16 words).
3. **The capture is armed after the starting byte.** The soft reset also disarms the capture (`src/pe_capture.v`, `clear`). The first v2 simulation therefore recorded 0 entries in every run.
   - So every hart first waits the same 64,000 ticks (`tpre 4`, `tset 4000`, `twait`, `tpre 0`: 128,000 clocks, 2.56 ms).
   - The host sends CAP_CFG and CAP_ARM in that time.
   - The wait is the same for all four harts, so it does not change their relative phase.
4. **Two more runs**, `joint_a_d1` and `joint_b_d1`. They send the starting byte one clock later, and the simulation requires them to give the same entries as `joint_a` and `joint_b`. On the board the 100 repetitions vary the host's delay anyway.

Files: `four_seq_v2.py`, `four_board_v2.py`, `images_v2.json`, `prediction_four_v2_20261123.json`, `test/test_four_board_v2.py`.

Simulation of version 2 (`make -B NODUMP=1 COCOTB_TEST_MODULES=test_four_board_v2`, 2026-11-23): PASS in 1,943 s.

- All ten runs fill 512 entries by themselves.
- The decoded values are those of version 1.
- Each protocol's edges in the joint run are the same as alone.
- The nop control moves DShot by 2 clocks and leaves WS2812 unchanged.
- `joint_a_again` equals `joint_a`.
- `joint_a_d1` and `joint_b_d1` give the same entries as `joint_a` and `joint_b`.

Controls of the judge on the version 2 files, logs made from the version 2 prediction, 3 repetitions, `--min-repeat 3`:

- The unchanged copy AGREES.
- These copies DIFFER:
  - one dt changed in `joint_b_d1`;
  - the version 1 entries put in the place of the version 2 ones.

Board: run `sudo python3 four_board_v2.py images_v2.json four_board_v2.log --repeat 100`, with `four_seq_v2.py` beside it. Then run `python3 judge_four.py four_board_v2.log prediction_four_v2_20261123.json images_v2.json`.
