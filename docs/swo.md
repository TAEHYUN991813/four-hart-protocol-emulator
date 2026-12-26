# SWO (Serial Wire Output) and ITM packets

| File | Role | Words |
|---|---|---|
| `firmware/swo.pe` | Hart 1 is an SWO receiver for both TPIU pin protocols, NRZ (UART) and Manchester, with an ITM packet decoder: synchronization, overflow, instrumentation (stimulus) packets of 1, 2 or 4 bytes reported to the host, hardware (DWT) packets, local and global timestamps and extension packets counted and skipped, an error or a framing error makes it wait for the next synchronization packet. Hart 0 is an SWO transmitter (NRZ, or Manchester frames of up to 8 bytes) for bytes from the host. Both on P0 are a loopback. | 279 of 512 (hart 0 56, hart 1 223) |

No RTL change: existing instructions only (`twait` grid, `shout.lsb`, `shin`/`shin.lsb`, `waitp`/`waitp.to`, `tsetr`, `ld`/`st`, host FIFO). Checked in simulation; the receiver also on a board, as said under Limits.

## Sources

| Source | Used for |
|---|---|
| ARMv7-M Architecture Reference Manual, DDI 0403E.b, appendix D4 "Debug ITM and DWT Packet Protocol" (D4.1.3, D4.2, Tables D4-1 to D4-3, Figures D4-2 to D4-10) | bytes header first, each LSB first, payloads little endian; synchronization = at least 47 zeros then a 1 (`00 00 00 00 00 80`); overflow `70h`; source packets SS = 01, 10, 11 (1, 2, 4 bytes), bit 2 = 0 instrumentation with the port in bits 7..3, bit 2 = 1 hardware; local timestamp 2 = `0bxTTT0000`, local timestamp 1 = `0b11TC0000` with continuation bytes; global timestamps `94h`, `B4h`; extension `0bCDDD1S00` |
| Armv8-M Architecture Reference Manual DDI 0553B, F1.1 | the same packet table (it lists `F0h` as a local timestamp, which ARMv7-M marks reserved: the decoder takes it as a timestamp); "after an unknown packet, wait for a synchronization packet" |
| CoreSight Components TRM, DDI 0314H (2009), 11.11.2, Tables 11-11 and 11-12, Figures 11-9 to 11-11 | NRZ: 10 bits, a 0, 8 data bits LSB first, a 1, idle high; Manchester: logic 0 LOW-HIGH, logic 1 HIGH-LOW, idle LOW, a start bit HIGH-LOW, 1 to 8 bytes between start and stop, the stop is the line LOW; Figure 11-10's waveform of `A6h` |
| Arm CoreSight TPIU-M TRM 102427 (2021), 2.4 and 2.6 | Manchester data LSB first; the TPIU prescaler sets the symbol rate, the Manchester bit rate is half of it |

Cross-checks: the sigrok `arm_itm` decoder (header classification order) and Black Magic Debug's `swo_manchester.c` (idle low, start high-low, 1 high-low, 0 low-high, LSB first) agree.

## Pin

| Pin | Use |
|---|---|
| P0 | SWO: driven push-pull by hart 0, read by hart 1 |

## Timing

Data memory `0x00` selects the protocol (0 NRZ, 1 Manchester) for both harts; `0x01`, `0x02` the unit in ticks, high byte first: the NRZ bit (default 100 ticks, 250 kbit/s) or the Manchester symbol (default 50 ticks: symbols at 500 kHz, 250 kbit/s).

Transmitter: every edge comes one tick after a `twait` boundary, so NRZ bits are exactly one unit and Manchester symbols exactly one symbol; back-to-back NRZ bytes keep the grid (the next start bit right after the stop bit). A Manchester frame takes the host's bytes while they keep coming, up to 8, then holds the line low for at least two symbols.

Receiver, NRZ: it waits for the start edge, samples 1.5 units later and then every unit, checks the stop bit, and decodes the byte while the next start bit runs (1.5 units of room) or after one unit of idle line, so the decoder never delays the next start edge. Manchester: from each middle edge it waits 1.5 symbols to read the next bit's first half, then waits up to one symbol for that bit's middle edge (a 1 falls, a 0 rises); the timer is set at the middle edge before the decoder runs, so a byte is decoded inside the next bit. A first half that is low with no rise after it is the stop (between bytes: the frame ends; inside a byte: a framing error).

| Parameter | Value |
|---|---|
| Transmitter NRZ bit | 200 clocks (100 ticks); every run of the line a multiple of 200 clocks |
| Transmitter Manchester symbol | 100 clocks (50 ticks); runs of 100 or 200 clocks inside a frame; the stop and idle at least 206 clocks |
| Receiver rate tolerance checked | 250 kbit/s and +-2 %, NRZ back to back and Manchester with 2-symbol gaps |

## Host interface

Hart 1 sends, for each instrumentation packet, its header byte (port in bits 7..3, size in bits 1..0) and then the payload, least significant byte first. It waits while the FIFO is full, so the host must read about as fast as packets arrive.

| Data memory | Use |
|---|---|
| `0x10` | synchronization packets |
| `0x11` | overflow packets |
| `0x12` | instrumentation packets |
| `0x13` | hardware (DWT) packets |
| `0x14` | timestamps (local 1 and 2, global) |
| `0x15` | extension packets |
| `0x16` | header errors (then waiting for a synchronization packet) |
| `0x17` | framing errors (NRZ stop bit 0, Manchester frame stopped inside a byte or stuck high; then waiting for a synchronization packet) |
| `0x18` | bytes received |

Hart 0 sends the host's bytes as they come; the host builds the ITM packets.

## Words

| Part | Words |
|---|---|
| Hart 0: set-up | 14 |
| Hart 0: NRZ bytes, back to back | 17 |
| Hart 0: Manchester frames | 25 |
| Hart 1: set-up, 1.5 units | 34 |
| Hart 1: NRZ bits, stop bit, decoding in the next start bit | 34 |
| Hart 1: Manchester bits, middle edges, stop | 29 |
| Hart 1: ITM packet decoder | 126 |
| Total (`tools/peasm.py`) | 279 |

## Tests

`test/test_swo.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_swo

The models are written from the sources above, not from the firmware: ITM packet builders (synchronization, overflow, stimulus, hardware, local timestamps 1 and 2, global timestamp, stimulus page), a reference decoder that gives the instrumentation packets and the counts, an NRZ and a Manchester line driver (any rate, gaps, a bad stop bit, a frame cut inside a byte), and NRZ and Manchester decoders of the recorded line. Only the pin, the host bytes and the data memory addresses come from the firmware header.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `b4edcc2`; wall times with two simulations sharing a machine at load about 22):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_swo_model` | the model alone: Figure 11-10 (`A6h` as Manchester symbols), packet layouts, the reference decoder on the demonstration stream | PASS | | 1 s |
| `test_swo_rx_nrz` | hart 1, NRZ: the demonstration stream (sync; stimulus of 1, 2 and 4 bytes on ports 0, 1, 31; overflow; local timestamps 2 and 1; global timestamp; two hardware packets; a page extension; a bad header `90h` with a stimulus after it; a new sync; 5 more stimulus packets) at 250 kbit/s back to back, at -2 % and at +2 % with gaps; then a byte with a 0 stop bit | PASS | the reports equal the model's (9 packets); counters sync 2, overflow 1, hardware 2, timestamps 3, extension 1, header error 1; the stimulus after `90h` dropped; the bad stop bit counted; late flags 0 | 28 s |
| `test_swo_rx_manchester` | hart 1, Manchester: the same stream in 14 frames of 1 to 8 bytes at 250 kbit/s, -2 % and +2 %; then a frame cut inside a byte | PASS | the reports equal the model's; the same counts, no framing error; the cut frame counted as one | 30 s |
| `test_swo_tx` | hart 0 alone, NRZ then Manchester, 20 host bytes each | PASS | NRZ: the line decodes to the 20 bytes, every run a multiple of 200 clocks; Manchester: frames of 8, 8 and 4 bytes, every symbol pair valid, runs of 100 or 200 clocks, stop and idle at least 206 clocks; late flags 0 | 39 s |
| `test_swo_loopback` | both harts, Manchester: sync, stimulus 1, 2 and 4 bytes, a timestamp, an overflow from the host | PASS | the three packets come back as sent; counters sync 1, overflow 1, timestamp 1, no framing error; late flags 0 | 11 s |

## Controls

Each control is a copy of `swo.pe` with one planted change, run with `SWO_FW=<path>`. All fail, each at the check it aims at.

| Planted change | Test | First failure |
|---|---|---|
| Manchester transmitter with the halves swapped (first half = the complement) | `test_swo_tx` | the decoded frames hold the complements of the host bytes |
| SS = 11 taken as 3 payload bytes, not 4 | `test_swo_rx_nrz` | the 4-byte packet loses its last byte and the stream after it is decoded out of step |
| No wait for a synchronization packet after a header error | `test_swo_rx_nrz` | the stimulus packet after `90h` is reported |
| NRZ stop bit not checked | `test_swo_rx_nrz` | the byte with a 0 stop bit is not counted as a framing error |

## Limits

- Global timestamp 2 (`B4h`) is skipped by continuation bits like global timestamp 1; its 4-or-6-byte rule is not used. Hardware packets are skipped, not decoded (no PC sampling or exception trace output).
- The receiver does not measure the rate: the unit is set in the data memory (TPIU prescalers are fixed and known). Checked within +-2 %.
- No TPIU formatter frames (`FF FF FF 7F` sync, 16-byte frames): the receiver expects the formatter bypassed, the usual SWO setting.
- Stimulus page extensions are counted but the page is not added to the port number.
- The host must keep up with the stimulus packets (the receiver waits on a full FIFO).
- On the FPGA board, on 2026-12-26, the receiver (`swo.pe` with its pin numbers changed) took SWO from the ITM and TPIU trace units of an STM32G474 on its pin PB3: NRZ at 125, 250 and 500 kbit/s and Manchester at 125 and 250 kbit/s, 10 settings, 20,000 of 20,000 packets right, and 4 controls with something wrong on purpose, each noticed ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md)). The chip only received: the transmitter of hart 0 did not run on the board. Not tested: SWO in Manchester code at 500 kbit/s, SWO in NRZ at 1 Mbit/s and gate-level simulation. The chip there is the submitted design in an FPGA, not silicon.
