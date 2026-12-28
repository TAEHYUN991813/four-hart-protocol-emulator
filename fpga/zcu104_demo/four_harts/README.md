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

`four_seq_v2.py` is the host sequence; it builds on `four_seq.py`. The board (`four_board_v2.py`, pe_demo's `DemoChip`) and the simulation (`test/test_four_board_v2.py`, `pehost.Chip` on `host_cocotb`) both run it:

1. Load both cores. The soft reset of the load empties the FIFOs.
2. Send SU_OWN. The four UART bytes are in data memory.
3. Send **one CTRL byte that starts all four harts and carries the soft-reset bit** (`four_seq_v2.py`). The soft-reset clock executes nothing and sets `slot` to 0, so harts 0 and 2 always take the first clock.
4. Every hart first waits the same 64,000 ticks (2.56 ms). The host sends CAP_CFG (deep, prescale 0, trigger) and CAP_ARM in that time.
5. Wait, sending nothing. In that time the 512 entries fill and the capture stops by itself.
6. Read STATUS of both cores, send CAP_STOP, read the 512 entries and the SPI bytes.

Nothing the host does after CAP_ARM can move a pin edge, so the entries depend on the chip alone.

**Condition:** the two harts of a core own alternating clocks. `exec` in `src/pe_core.v` uses `run[1]` when `slot` is 1 and `run[0]` when it is 0, and `slot` keeps toggling from the last soft reset. Without the soft-reset bit in the starting byte, the phase between the two harts of a core is set by the parity of the clock in which the run bits arrive ([architecture.md](../../../docs/architecture.md)).

This start sequence was set after an earlier board run had been seen; the prediction of the run below was time-stamped before that run.

## Runs

The runs are listed in `images.json`, `runs`.

| run | harts | capture mask | trigger |
|---|---|---|---|
| `joint_a` | all four | P0..P4 (SPI, UART) | first fall of CS (P3) |
| `joint_b` | all four | P5, P7 (WS2812, DShot) | first fall of CS (P3) |
| `solo_spi`, `solo_uart`, `solo_ws2812`, `solo_dshot` | one each | its own pins | CS fall for SPI; otherwise the first change of a watched pin |
| `ctl_nop_b` | all four, one `nop` in front of the DShot hart | P5, P7 | first fall of CS |
| `joint_a_again` | as `joint_a` | | |
| `joint_a_d1`, `joint_b_d1` | as `joint_a`, `joint_b`, the starting byte one clock later | | |

`joint_b` shows WS2812 and DShot timed from the same CS fall as `joint_a`, so the control is a move against the other harts, not against itself.

## Judgement (`judge_four.py`, written before the board run)

`python3 judge_four.py [--min-repeat N] <board log> <prediction> <images>` reports AGREES only when all of the following hold. The default N is 100.

- The board log and the prediction name the same SHA-256 of `images.json`.
- The log has N or more complete repetitions of the runs and ends with its DONE line.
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

Simulation, `make -B NODUMP=1 COCOTB_TEST_MODULES=test_four_board_v2` in `test/`, 2026-11-23: PASS, 1,943 s. All ten runs fill 512 entries by themselves, each protocol's edges in the joint run are the same as alone, the nop control moves DShot by 2 clocks and leaves WS2812 unchanged, `joint_a_again` equals `joint_a`, and `joint_a_d1` and `joint_b_d1` give the same entries as `joint_a` and `joint_b`.

Controls of the judge, 2026-11-23, on logs made from the prediction (3 repetitions, `--min-repeat 3`):

- The unchanged copy AGREES.
- Each of these copies DIFFERS:
  - one dt changed in `joint_b_d1`;
  - the entries of another version of the runs put in their place.
- On the version 1 files, each of these copies DIFFERS:
  - one dt changed in `joint_b`, which the judge names as entry 300;
  - the DONE line missing;
  - another images hash;
  - the control's entries replaced by those of `joint_b`;
  - a late flag set;
  - one SPI byte changed;
  - the default `--min-repeat 100` on 3 repetitions.
- The option after the file name exits with 2.

<a id="version-2-changed-after-board-run-1"></a>
## Board

The board run is done by the director.

- Load `0eeefc8d` and run `pe_demo.py id`.
- Stop the G474's SPI loop. Its wires on J55-2/4/5/7 are FPGA inputs in loop mode, and the FPGA drives only J55-1/3 there.
- Copy `four_seq.py`, `four_seq_v2.py`, `four_board_v2.py` and `images_v2.json` next to `pe_demo.py` and the copy of `host/pehost`.
- Run `sudo python3 four_board_v2.py images_v2.json four_board_v2.log --repeat 100`.
- Run `python3 judge_four.py four_board_v2.log prediction_four_v2_20261123.json images_v2.json` on the PC.

## Board result (2026-11-23): `FOUR_JUDGE AGREES`

In all 100 repetitions of the ten runs, every run equals the prediction entry for entry: 512 capture entries, the capture state, no late flag and the SPI bytes. The decoding checks pass in every repetition. The record is [evidence/board_k2v2_four_harts_0eeefc8d_20261123](../../../evidence/board_k2v2_four_harts_0eeefc8d_20261123).

Files: `four_seq_v2.py`, `four_board_v2.py`, `images_v2.json`, `prediction_four_v2_20261123.json`, `test/test_four_board_v2.py`, and of version 1 `four_seq.py`, `four_decode.py`, `four_board.py`, `judge_four.py`, `images.json`, `prediction_four_20261123.json`, `test/test_four_board.py`. Each version 1 file has an OpenTimestamps proof (`.ots`) beside it.
