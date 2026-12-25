# SGPIO (SFF-8485 Serial GPIO)

| File | Role | Words |
|---|---|---|
| `firmware/sgpio.pe` | Hart 0 is an SGPIO initiator: SClock at 100 kHz (or slower), bit streams of 4 to 16 drives with three SDataOut bits per drive (activity, locate, fail), SLoad with the vendor bits L0..L3 and the end-of-stream mark, SDataIn latched per drive; drive bits changed by host bytes while it runs. Hart 1 is an SGPIO target: syncs on five SLoad 0s and a 1, latches SLoad and SDataOut at the falling edge, applies each whole stream at its end (data memory, gpo pins for drives 0 and 1, host reports), sends three SDataIn bits per drive, turns every indicator off on the reset level. The two harts on the same four pins are a loopback. | 240 of 512 (hart 0 84, hart 1 156) |

No RTL change: existing instructions only (`twait` grid, `low`/`rel`, `shout.lsb.od`, `shin`/`shin.lsb`, `waitp.to`, `rdp`, `gpo`, `ld`/`st` with a register address, host FIFO). Checked in simulation only, not on a board.

## Source

SFF-8485 is free from SNIA, so the original was read: "SFF-8485 Specification for Serial GPIO (SGPIO) Bus", Rev 0.7 (published 2006), from the SNIA SFF specification page.

| Item | SFF-8485 Rev 0.7 | Firmware |
|---|---|---|
| Open-drain transmitters, 2 k pull-ups on both boards, all signals tristated after power on | 6.2, Table 4 | every pin is `low` or `rel`; SDataOut and SDataIn bits with `shout.lsb.od` |
| SClock period 10 us (100 kHz) to 31.25 ms (32 Hz), high at least 4.4 us, low at least 4.7 us | Table 5 | half period 125 ticks: high and low exactly 5 us, period 10 us |
| Setup to the falling edge at least 200 ns, hold after it at least 4.4 us; transmitters may change on the rising edge | Table 5 and notes a, b | the initiator changes SLoad and SDataOut 1 to 8 ticks after SClock rises; the target changes SDataIn about 5 ticks after it sees the rise |
| Initiator transmits SLoad and SDataOut, target SDataIn, on the rising edge; target latches SLoad and SDataOut, initiator SDataIn, on the falling edge | Figure 6, 7.2 | as stated |
| SLoad 1 marks the last clock of a bit stream; L0..L3 in the next four bits, then 0 until the next restart | 7.3, Figure 8 | initiator: SLoad 1 in the third bit of the last drive, L bits from the data memory |
| At least 4 drives per stream, restart only in the third bit of a drive, the length may change | 7.3, Figure 7 | initiator: 4 to 16 drives; target: any length, 16 drives stored |
| The target identifies the start of a stream by SLoad 0 for 5 or more bits then 1 | 7.3 | target sync rule; a 1 that is neither L0..L3 nor after five 0s is an error |
| ODn.0 activity, ODn.1 locate (suggested), ODn.2 error (suggested); 1 = indicator on | 7.4, Table 6, Figure 9, clause 8 | drive byte bits 0, 1, 2; gpo `uo[2..4]` drive 0, `uo[5..7]` drive 1 |
| Three SDataIn bits per drive, vendor-specific (e.g. presence); the target tristates SDataIn for drives it does not support | 7.5, Figure 10 | target: bits from the data memory for drives 0..15, released above |
| SClock, SLoad and SDataOut at 1 for 64 ms: the target turns off every indicator | 7.1 | target: 64 steps of 1.0074 ms (64.5 ms) |

Not implemented: the activity blink generators and the register interface of clause 8 (the host writes the bits directly), the SFF-8489 indicator patterns, port multiplier drive numbering (clause 9).

## Pins

| Pin | Initiator (hart 0) | Target (hart 1) |
|---|---|---|
| P0 | SClock, open drain | SClock in |
| P1 | SLoad, open drain | SLoad in |
| P2 | SDataOut, open drain | SDataOut in |
| P3 | SDataIn in | SDataIn, open drain |
| `uo[2..7]` | | indicators of drives 0 and 1 (activity, locate, fail each) |

Each pin is written by one hart only, so the two harts share the four pins without any outside wire (`docs/jtag_tap.md`, "Two harts on one chip"). The bus needs pull-ups (2 k in SFF-8485).

## Timing

Initiator: one period of the `twait` grid is half an SClock period (data memory `0x12`/`0x13`, default 125 ticks). Both SClock edges come two ticks after a grid boundary, so the high and low times are exactly the half period (250 clocks at 100 kHz). After the rise it puts out the drive's next SDataOut bit and the SLoad bit; one tick before the fall it latches SDataIn. After the third bit of a drive it compares the drive's SDataIn bits with the last ones and takes one host byte; this fits in the low half period.

Target: it waits for each SClock edge with `waitp.to` in steps of 25,186 ticks (`tsetr 0x62, 0x62`, 1.0074 ms). After a rise it puts out the next SDataIn bit; after a fall it reads SDataOut and SLoad. A step that ends with SClock high and SLoad and SDataOut also high counts towards the reset (data memory `0x1A`, default 64 steps = 64.5 ms); the count restarts on any other level. At the end of a stream (the bit with SLoad 1) it copies up to 16 drive bytes and drives gpo before the next rise; at 100 kHz with 16 drives this takes most of the 5 us low time.

| Parameter | Value |
|---|---|
| SClock (initiator) | 500 clocks = 10.0 us, high 250, low 250 (half period 125 ticks; 250 gives 50 kHz) |
| SLoad / SDataOut change after the rise (initiator) | 2 to 16 clocks; setup to the fall 234 clocks or more, hold 252 or more |
| SDataIn change after the rise (target) | about 10 clocks; setup 202 clocks or more with a 4.4 us high time |
| Reset level to indicators off (target) | 2 steps: 100,744 clocks measured; 64 steps (default): 64.5 ms by the same step |

## Host interface

| Data memory | Hart | Use |
|---|---|---|
| `0x00`-`0x0F` | 0 | ODn bits of drives 0..15 (bit 0 activity, 1 locate, 2 fail) |
| `0x10` | 0 | drives per stream, 4..16 (0 = 4) |
| `0x11` | 0 | L3..L0 in bits 3..0 |
| `0x12`, `0x13` | 0 | half SClock period in ticks, high byte first (0 = 125, 100 kHz) |
| `0x14` | 0 | streams sent |
| `0x1C` | 0 | SDataIn changes seen |
| `0xA0`-`0xAF` | 0 | IDn bits latched for drives 0..15 |
| `0xB0`-`0xBF` | 1 | ODn bits of drives 0..15 from the last whole stream |
| `0xC0`-`0xCF` | 1 | (stream being received) |
| `0xD0`-`0xDF` | 1 | IDn bits it sends for drives 0..15 |
| `0x15` | 1 | L bits of the last stream |
| `0x16` | 1 | drives in the last stream |
| `0x17` | 1 | streams received |
| `0x18` | 1 | resets (indicators turned off) |
| `0x19` | 1 | SLoad errors |
| `0x1A` | 1 | reset time-out in steps (0 = 64) |

Host bytes to the initiator: `d << 3 | bits` sets drive d (0..15), `0x80 | L` sets the L bits. One byte is taken after each drive; a drive's bits are read when its turn comes, the L bits at the start of a stream. Chip to host: the initiator sends `d << 3 | IDn bits` when a drive's SDataIn bits change, the target `d << 3 | ODn bits` when a drive's indicators change. Both use `txb.nb` so that SClock never waits for the host: a report that finds the FIFO full is dropped (the data memory always holds the current bits).

## Words

| Part | Words |
|---|---|
| Hart 0: set-up, half period, first SClock fall | 16 |
| Hart 0: stream and drive set-up | 7 |
| Hart 0: one bit (SClock, SDataOut, SLoad with L bits and end mark, SDataIn latch) | 17 |
| Hart 0: SDataIn bits of a drive, change report | 20 |
| Hart 0: host byte (drive bits or L bits) | 18 |
| Hart 0: next drive, stream count | 6 |
| Hart 1: set-up | 11 |
| Hart 1: SDataIn bit after the rise | 8 |
| Hart 1: latch, SLoad 0 count, L bits, errors | 36 |
| Hart 1: end of drive | 3 |
| Hart 1: end of stream: apply, reports, gpo | 44 |
| Hart 1: drive store and set-up | 20 |
| Hart 1: edge waits with the reset time-out | 34 |
| Total (`tools/peasm.py`) | 240 |

## Tests

`test/test_sgpio.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_sgpio

The models are written from SFF-8485, not from the firmware: a stream encoder (Figure 7 bit numbering, L bits, SLoad 1 in the last bit), a decoder that syncs like a target (five 0s then 1) and returns each whole stream, a target model that latches at falling edges and drives SDataIn right after rising edges, an initiator model with chosen high and low times and change points, and a timing check that measures every SClock period and half and every data line change against the previous and next falling edge (Table 5). Only the pins, the host bytes and the data memory addresses come from the firmware header.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `b4edcc2`; wall times with two simulations sharing a machine at load about 22):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_sgpio_model` | the model alone: 4 drives give 12 bits with SLoad 0,1,0,1,0,...,1 for L = 0110; the decoder returns 3 random streams of 4 to 16 drives after the first sync | PASS | | 1 s |
| `test_sgpio_initiator` | hart 0, 4 drives, L 0110, model target with SDataIn bits; then a host byte for drive 2 and one for the L bits; then a target bit change | PASS | 13 streams decoded as set; SClock period 500, high 250, low 250 clocks; setup at least 234, hold at least 252 clocks; IDn bits latched; the drive byte took effect inside a stream and every later one, the L bits from the next; the change of drive 1's SDataIn reported; late flag 0 | 22 s |
| `test_sgpio_initiator_6` | hart 0, 6 drives, half period 250 ticks | PASS | 18-bit streams; period 1,000 clocks (50 kHz) | 20 s |
| `test_sgpio_target` | hart 1, model initiator at 100 kHz: streams of 4, 5, 16 and 20 drives with L bits; then SClock high 4.4 us (the minimum) with SLoad and SDataOut changed 200 ns before the fall (the minimum setup) | PASS | after each stream the data memory, gpo, L bits and drive count match; SDataIn decoded at the model's falling edges as the IDn bits, drives 16 to 19 released (read 1); SDataIn changes at least 202 clocks before and 268 after falling edges; the 4.4 us / 200 ns stream taken; then SClock, SLoad and SDataOut left at 1 with the default T_RTO: the indicators stay on for at least 64 ms (7.1) and went off after 64.51 ms | 23 s (before the 64 ms reset was added) |
| `test_sgpio_target_errors` | hart 1: an SLoad 1 in bit 6 after L3 = 1; then the reset level with the time-out at 2 steps | PASS | T_ERR 1, the broken stream not applied, the next stream applied (its end restored the sync); indicators off 100,744 clocks after the three lines went high (2 steps of 50,372), T_RST 1, every drive byte 0 | 60 s |
| `test_sgpio_loopback` | both harts on the same pins, 5 drives, L 0101; a host byte to the initiator | PASS | the target's indicators equal the initiator's drive bits, the initiator's IDn bits equal the target's; drive 1 changed through the host byte reached the target and gpo; no SLoad errors, late flags 0 | 20 s |

## Controls

Each control is a copy of `sgpio.pe` with one planted change, run with `SGPIO_FW=<path>`. All fail, each at the check it aims at.

| Planted change | Test | First failure |
|---|---|---|
| SLoad 1 in the last bit of the third drive instead of the fourth (`cmpi r6, 1` -> `cmpi r6, 2`) | `test_sgpio_initiator` | the decoded streams are shifted: `[7, 1, 2, 4]` instead of `[1, 2, 4, 7]` |
| Target ends a stream on any SLoad 1, without the five 0s (`cmpi r4, 5` -> `cmpi r4, 0`) | `test_sgpio_target` | the L bits end streams: drive bytes `[4, 2, 6, 0]` instead of `[6, 4, 2, 6]` |
| SClock rises 18 ticks late (high 4.32 us, below the 4.4 us minimum) | `test_sgpio_initiator` | Table 5 check: SClock high 216 clocks |
| SDataOut changed right after the falling edge instead of the rising edge (hold time 1 tick) | `test_sgpio_initiator` | the model target latches the previous bit: drives `[3, 4, 0, 7]` instead of `[1, 2, 4, 7]` |

## Limits

- The initiator sends at most 16 drives per stream and the target stores 16 (it counts and releases SDataIn beyond); SFF-8485 allows more with port multipliers.
- The initiator does not keep L0 at 0 in the first stream after power on (7.3 "should not"); the target does not need it, because it syncs only on five 0s and a 1.
- The reset time-out was measured with 2 steps; the default of 64 steps (64.5 ms) follows from the measured step and was not simulated in real time.
- Host reports are dropped when the FIFO is full; SClock never stalls for the host.
- Simulation only: no board, no gate-level run.
