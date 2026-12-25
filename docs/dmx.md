# DMX512

| File | Role | Words |
|---|---|---|
| `firmware/dmx.pe` | DMX512 controller on hart 0 (break, mark after break, start code and up to 224 slots, repeated; slot changes from the host while it sends) and fixture on hart 1 (break detection, start code 0 only, up to 15 channels from a start address 1 to 512, the first one on the general outputs). Each runs alone, or both at once. | 165 of 512 (hart 1 starts at word 87) |

Word counts are from `tools/peasm.py`. This protocol was not part of the design when the RTL was written. It uses only existing instructions (`tset`/`twait` bit grid, `shout.lsb`, `shin.lsb`, `waitp.to`, `ld`/`st` to the data memory and the frame buffer, host FIFO, `gpo`); the RTL is unchanged. Checked in simulation only, not on a board.

## Source

ANSI E1.11 (USITT DMX512-A) itself was not available: ESTA hands it out only after a sign-in with contact details, which was not done. The firmware and the test models follow two secondary sources:

- [AN] Microchip AN1076, "Using a PIC Microcontroller for DMX512 Communication" (DS01076A, 2007), which cites E1.11-2004: Figure 1 and Table 2. These are transmitter values.
- [OLP] Open Lighting Project wiki, page "DMX", timing table (stated there to match DMX512-A 2004): the receiver column.

The two disagree on the transmitter's minimum mark after break (8 us in [OLP], 12 us in [AN]); the controller keeps 12 us.

| Spec item | Source | Firmware |
|---|---|---|
| 250 kbit/s; bit time 3.92 to 4.02 us | [AN] Table 2 | 100 ticks: 4.000 us |
| Slot: start bit low, 8 data bits LSB first, 2 stop bits high | [AN] Figure 1 | controller sends it; fixture samples each bit in its middle and checks the first stop bit |
| Break at least 92 us (typical 176 us) | [AN] Table 2 | `BRK` bit times, default 44 (176 us), raised to 23 (92 us) if set lower |
| Mark after break at least 12 us, below 1 s | [AN] Table 2 | `MAB` bit times, default 4 (16 us), raised to 3 (12 us) if set lower |
| Packet, break to break, 1204 us to 1 s | [AN] Table 2 | the controller lengthens the mark before break of short packets to 1204 us |
| The transmitter repeats the packet (at least once a second) | [AN] page 2 | sends without a pause |
| Start code 0: dimmer data; a packet with another start code is not, and the receiver ignores it | [AN] receiver, part 2 | controller start code from `0x1F` (default 0); fixture counts and skips such packets |
| 1 to 512 slots after the start code | [OLP] | controller 1 to 224 (data memory and frame buffer); fixture start address 1 to 512 |
| Receiver accepts a break of 88 us and a mark after break of 8 us (4 us for DMX512/1986 equipment) | [OLP] | fixture takes a low of 80 us or more as a break; any mark after break |
| Receiver finds the break as a framing error that does not end | [AN] receiver, part 1 | fixture: a slot of zeros with a low stop bit, still low 80 us after its falling edge |

Not implemented: RDM (E1.20, start code 0xCC) and other alternate start code protocols, the 8-bit/16-bit fine control conventions of fixtures, a second universe.

## Pins

| Pin | Use |
|---|---|
| `uio[0]` (P0) | Controller output, push-pull, high when idle. To the DI pin of an RS-485 transceiver (its DE tied high) |
| `uio[1]` (P1) | Fixture input. From the RO pin of an RS-485 transceiver |

The pins are `.equ` values (`TX`, `RX`). The controller and the fixture write different pins (the fixture writes none), so the two harts never touch the same bit of `pin_out`/`pin_oe`. For a loopback on one chip wire P0 to P1 (the test does this), or assemble with `RX` = 0 (`assemble(text, {"RX": 0})`): the fixture then reads the controller's pin through the pad.

## Settings and host interface

Data memory, written by the host with `DATA_W` before the run (both harts stopped) and read with `DATA_R` at any time. Each hart checks its settings once at start and writes back what it uses (the controller its values, the fixture the skip count and FCNT); both read those bytes again before every packet.

| Address | Name | Use | 0 or out of range |
|---|---|---|---|
| `0x00` | NSLOT | controller: slots after the start code, 1 to 224 | 0 or more than 224: 224 |
| `0x01` | BRK | controller: break, in bit times (4 us) | 0: 44 (176 us); 1 to 22: 23 (92 us) |
| `0x02` | MAB | controller: mark after break, in bit times | 0: 4 (16 us); 1 or 2: 3 (12 us) |
| `0x03` | MBB | controller writes it: mark before break, in bit times, at least 1, so that BRK + MAB + 11 x (NSLOT + 1) + MBB is at least 301 bit times (1204 us) | |
| `0x04`, `0x05` | FADRH, FADRL | fixture: start address, 1 to 512 | 0: 1 |
| `0x06` | FCNT | fixture: channels, 1 to 15 | 0 or more than 15: 15 |
| `0x07` | FPKT | fixture counts packets with start code 0 (mod 256) | |
| `0x08` | FALT | fixture counts packets with another start code | |
| `0x09` | FERR | fixture counts framing errors: a first stop bit low that is not the start of a break | |
| `0x0A`, `0x0B` | | fixture: start address - 1 (used by it) | |
| `0x10` to `0x1E` | | fixture: the channels from the start address. The first one, bits 7..2, is also on gpo (`uo[7:2]`) | |
| `0x1F` | | controller: start code, default 0 | |
| `0x20` to `0x9F` | | controller: slots 1 to 128. This is the frame buffer: the host writes it with `FRAME_W` (frame byte 2k is the high byte of word k, slot n is frame byte n - 1) | |
| `0xA0` to `0xFF` | | controller: slots 129 to 224 (`DATA_W`) | |

Universe byte n (n = 0 the start code, n = 1 to 224 slot n) is at address `0x1F + n`, so the controller sends the bytes from `0x1F` up.

Host FIFO to the controller (`FIFO_W`): pairs `n v`, universe byte n becomes v. n above 224: the pair is dropped. The controller takes one FIFO byte during the first stop bit of each slot, so a pair takes two slot times (88 us) and shows in the same packet when its slot comes later, otherwise in the next one. Nothing comes back through the FIFO; the fixture reports through the data memory only, so it never stalls on a full FIFO.

## Timing (measured)

Measured by the test's receiver model from the edges of P0 (controller) and by sweeps with the model controller (fixture), 2026-11-11.

| Controller | Setting | Measured | [AN] Table 2 |
|---|---|---|---|
| Bit time | 100 ticks | 4.0000 us, every bit of every packet (bit edges are exact multiples of 100 ticks) | 3.92 to 4.02 us |
| Break | BRK, default 44 | 176.000 us; 92.000 us with BRK 23 and with BRK 5 (raised to 23); 1020.000 us with BRK 255 | at least 92 us |
| Mark after break | MAB, default 4 | 16.000 us; 12.000 us with MAB 3 and with MAB 1 (raised to 3); 1020.000 us with MAB 255 | 12 us to 1 s |
| Mark between slots | | 0: the next start bit follows the second stop bit | |
| Mark before break | MBB, computed | 1012 us (1 slot), 880 us (2 slots), 616 us (8 slots), 440 us (12 slots); 4 us (one bit) from 24 slots up with the default break | |
| Packet, break to break | | 1204.000 us with 1, 2, 8 and 12 slots; 1252 us (25 slots, break and MAB at the minimum); 1296 us (24 slots); 2000 us (40 slots); 6488 us (100 slots, break and MAB 1020 us); 10096 us (224 slots, about 99 packets per second) | 1204 us to 1 s |
| Late flag of hart 0 | | clear in every run | |

| Fixture | Measured | [OLP] receiver |
|---|---|---|
| Break | a low of 81 us or more is taken as a break, 80 us and shorter is not (tried 76, 78, 79, 80, 81, 82, 84, 86, 88 us). The longest low inside a slot is 9 bits (36 us) | must take 88 us |
| Mark after break | 4, 8, 12, 16 and 1000 us all work | must take 8 us (4 us for DMX512/1986) |
| Bit time | 3.92 and 4.02 us (the [AN] limits) work, also with the 88/8 us break and mark | |
| Mark between slots | 0, 3 and 100 us work | |
| Glitch | a 1 us low in the mark before break is ignored (the start bit is checked in its middle) | |
| Late flag of hart 1 | clear in every run | |

## How it works

The controller runs on a `twait` grid of one bit time: every line change is two ticks after a `twait`, so all bits, the break, the mark after break and the mark before break are exact multiples of 4 us. The FIFO is read in the first stop bit, where 10 instructions fit easily in 100 ticks. At start it computes the mark before break from the settings with 16-bit arithmetic on two 8-bit registers.

The fixture looks for a break: a falling edge after which the line is still low 2000 ticks (80 us) later (`waitp.to` with the timer). After the break it waits for the line to go high (any mark after break) and reads the start code. Each slot is read from the falling edge of its start bit: the middle of the start bit (still low, else a glitch), then the middle of each data bit and of the first stop bit. A start code other than 0 sends it back to look for a break. It skips slots with a 16-bit count (start address - 1), stores FCNT slots and then looks for the next break. A low first stop bit after a slot of zeros is the start of a break if the line is still low 80 us after that falling edge; otherwise it is a framing error and the rest of the packet is dropped. A short packet (a break before the fixture's channels) is seen the same way, so the channels it did not reach keep their values.

## Words

| Part | Words |
|---|---|
| Controller: settings, defaults and minimums | 24 |
| Controller: mark before break (1204 us packet minimum) | 20 |
| Controller: packet loop (break, mark after break, slots) | 31 |
| Controller: FIFO pairs | 12 |
| Fixture: settings | 17 |
| Fixture: break search, start code, slots, counters | 48 |
| Fixture: slot receiver `f_rx` | 13 |
| Total | 165 |

## Tests

`test/test_dmx.py` (cocotb). The receiver model and the model controller are written from [AN] and [OLP] (module docstring), not from the firmware. The receiver model records every edge of P0 and decodes it afterwards: a low of 88 us or more is a break; each slot is sampled in the middle of its 11 bits from its own start edge and every edge inside a slot must lie on a bit boundary; it checks per packet the [AN] transmitter limits (break, mark after break, bit time from the edge positions, break to break), the two stop bits, the slot count and the data. The model controller drives P1 with any break, mark after break, bit time, mark between slots, start code, slot count, and can make a stop bit low. Only the host interface (data memory addresses, FIFO pairs, gpo) is taken from this document. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_dmx

One run of the whole module on 2026-11-11: **TESTS=9 PASS=9 FAIL=0**, 180.8 ms of simulated time, 2190 s (36.5 minutes) of wall time on the loaded server. `COCOTB_TEST_FILTER` runs one test.

| Test | What | Result (2026-11-11) | Simulated / wall |
|---|---|---|---|
| `test_dmx_controller_timing` | Controller alone, 8 slots, break and MAB at their defaults (0 in the data memory) | PASS: 3 packets, break 176 us, MAB 16 us, bits 4.000 us, start code 0, data right, packet 1204 us (padded), settings written back `8 44 4 154` | 6.0 ms / 79 s |
| `test_dmx_controller_settings` | NSLOT 0 and 250 (read back 224); NSLOT/BRK/MAB = 1/23/3, 2/0/0, 24/0/0, 25/5/1, 100/255/255 | PASS: every packet within Table 2, the break and MAB exactly as in use, short values raised to 23 and 3 | 32.3 ms / 495 s |
| `test_dmx_controller_fifo_updates` | 12 slots; 8 FIFO pairs while sending: slots 1, 12, 7, 2, the start code (0xCC), slot 224, and n = 225 and 255 | PASS: the packet after the FIFO emptied carries all changes; slot 224 stored at 0xFF; n 225 and 255 dropped (`0x00` and `0x1E`, where they would land, unchanged); timing unchanged | 7.7 ms / 144 s (rerun after a fix of this test's check of the dropped pairs: 7.7 ms / 72 s, PASS) |
| `test_dmx_controller_full_universe` | 224 slots (NSLOT 0), slots 1..128 from the frame buffer and 129..224 from the data memory | PASS: 2 packets of 10096 us, data right | 23.0 ms / 376 s |
| `test_dmx_fixture_timing` | Fixture alone, address 5, 6 channels; nine timings (typical; 88/8 us; bit 3.92 and 4.02 us; 88/8 us with 4.02 us bits; marks between slots 3 and 100 us; MAB 4 us; break and MAB 1 ms) | PASS: channels and gpo right after each packet, counters (n, 0, 0) | 14.5 ms / 163 s |
| `test_dmx_fixture_start_codes_and_short` | Start codes 0xCC, 0x17, 0x91, 0xFF; packets of 11, 1 and 9 slots for a fixture at 10..13; full packets between | PASS: the four packets ignored and counted (FALT 4); the 11-slot packet changed channels 10 and 11 only; the 1- and 9-slot packets changed nothing; FPKT 5, FERR 0 | 10.6 ms / 95 s |
| `test_dmx_fixture_addresses` | Address/count 1/1, 2/15, 256/2, 300/0 (15), 0/2 (address 1), 512/1, on packets up to 512 slots | PASS: the right channels each time, gpo from the first | 52.9 ms / 539 s |
| `test_dmx_fixture_errors` | First stop bit low in slot 1 and in the start code; a 1 us glitch; break lows of 76 to 88 us | PASS: both framing errors counted (FERR 2) with the channels kept; glitch ignored; lows of 81 us and more taken as a break, 80 us and less not (asserted: 82 taken, 79 not) | 12.8 ms / 115 s |
| `test_dmx_loopback` | Both harts, P0 wired to P1 by the test: 40 slots, fixture at 30 with 8 channels; 4 slot changes from the FIFO; start code 0x55 then 0 again through the FIFO | PASS: the fixture follows the changes; the 0x55 packets ignored (FALT 3), and a slot changed while the start code was 0x55 reached the fixture only after it was 0 again; 9 packets on the wire within Table 2 (2000 us each); both late flags clear | 21.1 ms / 183 s |

`test/test.py` was not run again: no file it uses was changed.

## Controls

Each change was made in a copy of `dmx.pe` outside `firmware/` (generated by string replacement into the run directory) and run with `DMX_FW` pointing at it, 2026-11-11. All six fail:

| Change | Test | Caught by |
|---|---|---|
| `d1` controller: one stop bit (the second stop bit's `twait` removed) | `test_dmx_controller_timing` | receiver model: stop bit 2 low in every slot, and an edge 40 us into the slot |
| `d2` controller: a short break is not raised to 23 bit times | `test_dmx_controller_settings` | with BRK 5 the 20 us low is no break for the receiver model: no whole packet (the cases before it, all with BRK 23 or more, pass) |
| `d3` controller: mark before break always one bit (no 1204 us minimum) | `test_dmx_controller_timing` | packet 592 us, below 1204 us |
| `d4` fixture: takes every start code | `test_dmx_fixture_start_codes_and_short` | the 0xCC/0x17/0x91/0xFF packets overwrite the channels with 0xEE |
| `d5` fixture: break threshold 96 us instead of 80 us | `test_dmx_fixture_timing` | the packet with an 88 us break is not taken; the channels keep the previous packet's values |
| `d6` controller: FIFO pairs with n above 224 are stored | `test_dmx_controller_fifo_updates` | n = 225 lands on `0x00` (NSLOT, read before every packet): the packets grow to 153 slots and no 12-slot packet follows the updates |

`d6` shows why the controller checks n: `0x1F + n` wraps around the address space onto the settings.

## Limits

- 224 slots at most from the controller (the data memory and the frame buffer from `0x20` up); E1.11 allows 512. `ldx`/`stx` reach the whole 1 KB shared SRAM (docs/architecture.md; used by `nrf24.pe` and `spw_pb.pe`), so a longer buffer is allowed by the RTL but not used or tested by this firmware; the host has no command to fill SRAM pages 1 and 3 beforehand. A packet of 224 slots takes 10.1 ms. The frame buffer is shared with the Ethernet transmitter and receiver and the capture; slot changes to slots 1 to 128 from the FIFO are dropped while one of those owns it. `dmx512_tx.pe` and `dmx512_rx.pe` ([dmx512.md](dmx512.md)) keep all 512 slots in pages 2 and 3, sent there through the host FIFO.
- The fixture takes at most 15 channels and shows only the first one on the 6 general outputs (bits 7..2). `dmx512_rx.pe` takes up to 512.
- Break, mark after break and mark before break are whole bit times (4 us); E1.11's limits are all multiples of 4 us.
- The fixture does not check the mark after break, the mark between slots, the second stop bit or the packet length; it takes any break of 80 us or more.
- RDM and other alternate start code protocols are not implemented (the fixture only counts such packets).
- Not tested: RS-485 transceivers, a real console or fixture, gate-level simulation, and the board.
