# K-Line (ISO 9141-2, ISO 14230 KWP2000)

| File | Role | Words |
|---|---|---|
| `firmware/kline.pe` | Hart 0 is a diagnostic tester: ISO 9141-2 5-baud initialization (address at 5 bit/s, sync 55h and key bytes in their W windows, the inverted KB2 after W4, the inverted address checked), ISO 14230 fast initialization (25 ms low, the request 50 ms after the first fall) with StartCommunication, and requests with the checksum, P4 between bytes and the answer read with the P2 and P1 limits. Hart 1 is an ECU: tells a 5-baud start bit and a fast-init low from bytes by their length, answers both inits, and answers requests (service + 40h) with the ISO 9141-2 or ISO 14230 header and the checksum after P2. The two pins sit on the one K-Line. | 460 of 512 (hart 0 195, hart 1 237, 28 shared) |

No RTL change: existing instructions only (`twait` grids of a millisecond unit and of a bit, `low`/`rel`, `shout.lsb.od`, `shin`/`shin.lsb`, `waitp.to`, `ld`/`st`, host FIFO). Checked in simulation only, not on a board.

## Sources

| Source | Used for |
|---|---|
| ISO 9141-2:1994(E), first edition (the text Public.Resource.Org posted, as US regulations incorporate it) | 4: the line idles at logic 1; 8.3.2: 10.4 kbit/s +-1 % (tester), 9.3: +-2 % (ECU); 11.1 / Figure 7: start bit 0, 8 data bits LSB first, stop bit 1; clause 6: address 33h at 5 bit/s as 8 data bits; 7.2: sync 55h; 7.3: key words 08h 08h or 94h 94h; Figure 6, Table A.1: W0 >= 2 ms, W1 60..300 ms, W2 5..20 ms, W3 0..20 ms, W4 25..50 ms (both inversions), W5 >= 300 ms, measured from the end of a stop bit to the next start bit; Table 1: request header 68h 6Ah F1h, response 48h 6Bh ECU; 11.2: checksum = 8-bit sum of the bytes before it; Table A.2: P1 0..20, P2 25..50, P3 55..5000, P4 5..20 ms |
| ISO 14230-4:2000(E) (Public.Resource.Org) and the ISO 14230-2:1999 preview (iTeh, clauses 1-4.5) | format byte A1 A0 L5..L0, header with target and source, checksum; KB2 8Fh; P1..P4 of KWP2000 (Table 3 of the preview) |
| Commission Implementing Regulation (EU) 2016/799, Annex IC Appendix 8, CPR_016/017, Tables 3, 5, 6 | fast init: TiniL 25 +-1 ms low, the first bit of StartCommunication TWuP 50 +-1 ms after the first falling edge, Tidle 300 ms after power on; StartCommunication 81h, positive answer C1h with KB1 KB2 |
| ELM327 data sheet (v1.4b) | "C1 33 F1 3E 23", a functional TesterPresent with its checksum (cross-check of the sum) |
| freediag (GPL, read for facts only) | the same W and P limits in its constants; KB2 8Fh for ISO 14230 |

Not found as public text and chosen here: KB1 E9h with KB2 8Fh in the StartCommunication answer (keyword 2025 of ISO 14230-4 4.4, computed); the ECU's choice of W1 100, W2 10, W3 10, W4 30, P2 30 and P1 2 ms inside the ranges.

## Pins

| Pin | Use |
|---|---|
| P0 | tester, open drain on the K-Line |
| P1 | ECU, open drain on the K-Line |

Both pins go on the one K-Line (at logic level: a pull-up; on a vehicle, each through a K-Line transceiver). A node does not check its own echo.

## Timing

All slow times are counted in units of `MSU` ticks (data memory `0x00`, `0x01`; 0 = 25,000 ticks = 1 ms) and bits are `BIT` ticks (`0x02`, `0x03`; 0 = 2,404 ticks = 96.16 us, 10,399 baud, -0.01 %). The tests run most cases at 1/50 of real time (`MSU` 500, `BIT` 48), which keeps every ratio, and the fast init once at real time.

| Time | Tester | ECU | ISO range |
|---|---|---|---|
| W5 before an init | 300 units (data memory `0x0C` in 2-unit steps) | | >= 300 ms |
| 5-baud bit | 200 units (+0.02 % from code between the waits) | read in its middle | 5 bit/s +-0.5 % |
| W1 address to sync | accepts 60..255 units | 100 units | 60..300 ms |
| W2, W3 | accepts up to 20 | 10, 10 | 5..20, 0..20 ms |
| W4 (both) | 30 before the inverted KB2; accepts up to 50 for the inverted address | 30 | 25..50 ms |
| TiniL, TWuP | 25 and 50 units | 22..28 units taken as a fast init | 25 +-1, 50 +-1 ms |
| P4 tester inter-byte | 5 units | | 5..20 ms |
| P3 before a request | 55 units | | 55..5000 ms |
| P2 request to answer | accepts up to 50 | 20 units of silence end the request, then 10 more: 30 | 25..50 ms |
| P1 ECU inter-byte | accepts up to 20 | 2 units | 0..20 ms |

The ECU waits for a falling edge and reads a byte from it; a byte whose stop bit is 0 means a long low, and the ECU counts the units until the line rises: 22..28 in all is a fast init, 150 or more a 5-baud start bit (whose bits it then reads every 200 units), anything else is counted and ignored.

## Host interface

Tester (hart 0):

| Command | Bytes | Answer |
|---|---|---|
| 5-baud init | `01 a` | status, KB1, KB2; status 0 good, 1 no sync, 2 sync not 55h or too early, 3 no key bytes, 4 no inverted address or a wrong one |
| Fast init and StartCommunication `C1 33 F1 81 66` | `02` | status, n, the n answer bytes |
| Request | `03 n d1..dn` (the checksum is added) | status (0 good, 1 no answer, 2 wrong checksum), n, the n answer bytes |

ECU (hart 1), data memory: `0x06`, `0x07` 5-baud key bytes (0 = 08h 08h); `0x08` its address (0 = 10h); `0x09`, `0x0A` two data bytes put after the parameters of every answer; `0x0B` header form (set by the init: ISO 14230 after a fast init or KB2 8Fh); counters `0x10` 5-baud inits, `0x11` fast inits, `0x12` answers, `0x13` wrong checksums, `0x14` other lows. Answers: StartCommunication (81h) gets C1h E9h 8Fh; any other service s gets s + 40h, the request's parameters and the two data bytes; a request with a wrong checksum gets nothing.

## Words

| Part | Words |
|---|---|
| Hart 0: set-up | 2 |
| Hart 0: request bytes and checksum | 18 |
| Hart 0: fast init | 18 |
| Hart 0: send with P4, read the answer with P2 / P1, check | 42 |
| Hart 0: 5-baud init | 61 |
| Hart 0: unit wait, W5, byte out, byte in with a time-out | 54 |
| Hart 1: set-up | 13 |
| Hart 1: idle, a byte or a long low | 24 |
| Hart 1: fast init | 9 |
| Hart 1: request bytes, checksum | 27 |
| Hart 1: answer with the header and P2 / P1 | 76 |
| Hart 1: 5-baud address, sync, key bytes, inversions | 45 |
| Hart 1: unit wait, byte out, byte in | 43 |
| Both: defaults, BIT / 2 | 28 |
| Total (`tools/peasm.py`) | 460 |

## Tests

`test/test_kline.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_kline

The models are written from the sources above, not from the firmware: a wired-AND K-Line that records every level and the chip's drives, a byte sender and receiver, a tester model (W5, the address at 5 bit/s, the inversions, requests with P4) and an ECU model that tells a 5-baud start bit, a fast-init low and a byte apart by the low's length and answers with its own W and P times (W1 170, W2 8, W3 5, W4 28, P2 28, P1 3 units). Only pins, host commands and data memory addresses come from the firmware header.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `b4edcc2`; wall times with two simulations sharing a machine at load about 22):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_kline_model` | the model alone: checksums C4h (68 6A F1 01 00), 23h (the ELM327 example), 66h | PASS | | 1 s |
| `test_kline_ecu_5baud` | hart 1, 1/50: 5-baud init by the tester model; an OBD request 68 6A F1 01 0C | PASS | 55 08 08 then CC; W1 100.2, W2 10.03, W3 10.03, W4 30.0 units; answer 48 6B 10 41 0C 1A F8 22 after P2 30.4 with P1 2.03 units; late flags 0 | 285 s |
| `test_kline_ecu_errors` | hart 1, 1/50: address 34h; a wrong inverted KB2; KB 94 94; a wrong checksum; a 10-unit low | PASS | no sync within 310 units after address 34h; 55 94 94, then no inverted address after the inverted KB2 55h; no answer within 80 units to a wrong checksum; counters (5-baud, fast, answers, checksum, other lows) 1, 0, 0, 1, 3 | 857 s |
| `test_kline_ecu_fast` | hart 1, 1/50: fast inits with TiniL 25, 24 and 26 units, StartCommunication; a KWP request C2 33 F1 01 0C | PASS | all three taken, answer 83 F1 10 C1 E9 8F + sum after P2 30.3 units; KWP answer 84 F1 10 41 0C 1A F8 E4; late flags 0 | 217 s |
| `test_kline_tester` | hart 0, 1/50, ECU model: 5-baud init, an OBD request, fast init with StartCommunication, a KWP request | PASS | 0 08 08; address bits 200.024 units each (+0.012 %); OBD and KWP answers with the right checksum; TiniL 25.016, TWuP 50.044 units; the ECU model saw the request bytes with their checksum; late flag 0 | 343 s |
| `test_kline_fast_realtime` | both harts at real time (W5 shortened to 6 ms): fast init and StartCommunication | PASS | TiniL 25.0003 ms, TWuP 50.0009 ms; shortest run 4,808 clocks = 96.16 us (10,399 baud); answer 83 F1 10 C1 E9 8F BD | 827 s |

Checks added for [test_gaps.md](test_gaps.md) on 2026-11-13, at 1/50 like the tests they are in. `test_kline_ecu_fast` requires P2 of 25 to 50 units and P1 of 0 to 20 units (Table A.2) for the three fast-init answers and the KWP answer: P2 30.3 units, P1 2.03. `test_kline_tester` reads every byte on the line with its start and stop times and requires the tester's own times of Tables A.1 and A.2: W5 at least 300 units of idle line before the 5-baud address (302.21), W4 of 25 to 50 units before the inverted KB2 (30.01), P3 of at least 55 units before the request (62.52), P4 of 5 to 20 units between the request's bytes (5.03).

## Controls

Each control is a copy of `kline.pe` with one planted change, run with `KLINE_FW=<path>`. All fail, each at the check it aims at.

| Planted change | Test | First failure |
|---|---|---|
| Tester fast init low of 20 units instead of 25 | `test_kline_tester` | TiniL 20.016 units (and TWuP 45.044), outside 24..26 |
| ECU W1 of 20 units instead of 100 | `test_kline_ecu_5baud` | W1 20.212 units, outside 60..300 (W2 10.03, W3 10.03, W4 30.012 unchanged) |
| ECU checksum not checked | `test_kline_ecu_errors` | the request with a wrong checksum is answered (48h) |

## Limits

- The tester accepts the sync up to 255 units after the address (W1 allows 300).
- ISO 9141-2 messages are told apart by the 20-unit gap (P1 max), not by a length; the ISO 14230 length byte form (L = 0) and the header without addresses are not decoded by the ECU, which takes the service from the fourth byte.
- No echo check, no P3 maximum (session time-out), no StopCommunication, no ISO 9141-2 L-line.
- The answers are a fixed pattern (service + 40h, the parameters, two data bytes), not real OBD data.
- Most timing checked at 1/50 of real time; at real time only the fast init path.
- Simulation only: no board, no gate-level run.
