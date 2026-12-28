# SpaceWire on the Protocol Block (`firmware/spw_pb.pe`)

SpaceWire has no unit of its own in this RTL. The encoding layer (ECSS-E-ST-50-12C Rev.1, 5.4) is settings of the Protocol Block: Data-Strobe on a lane pair in table mode (one segment a bit), the characters and their parity in the symbol layer `pe_sym`, Nulls as its fill, disconnect detection by the quiet watch ([pblock.md](pblock.md)). `firmware/spw_pb.pe` does the data link layer (5.5): the link state machine of Figure 5-19, flow control with FCTs and the two credit counts, packets and time-codes. It is a node on two harts that echoes every packet it receives and keeps the last time-code. Simulation only, apart from the board loop run in Limits.

Source: ECSS-E-ST-50-12C Rev.1, "SpaceWire - Links, nodes, routers and networks", 15 May 2019, downloaded from ecss.nl without an account (MD5 `82ae3517fa79023af6b909d8e804674c`, the checksum ecss.nl lists for it). Clause numbers below are of that text.

## Pins

| Signal | Pin | Direction |
|---|---|---|
| D out | `uio[4]` (P4) | out |
| S out | `uio[5]` (P5) | out |
| D in | `uio[6]` (P6) | in |
| S in | `uio[7]` (P7) | in |

The four signals are single-ended logic levels on protocol pins; a SpaceWire link is LVDS (5.3.6), so the board needs an LVDS driver for D and S out and an LVDS receiver for D and S in. The pins are set by the firmware (`SLNK` pair_tx, pair_rx); `LINE_CFG` does not take part ([architecture.md](architecture.md): the byte is reserved).

## What the Protocol Block does (5.4)

- Data-Strobe (5.4.4): D is the bit, S changes when D does not; one line changes per bit. A bit lasts `DIVI` clocks (RUNL below), 5 clocks (10 Mbit/s) until Run.
- Characters (5.4.3): `pe_sym` puts the flag at bit 0, lengths 9 (data) and 3 (control), odd parity over P, the flag and the previous character's other bits. The parity history restarts at a transmit start, so the first Null has P = 0 and the first edge is on S (5.4.5).
- Nulls: the fill `FA FB` = ESC FCT, never split; on receive the pair `DA DB` is dropped.
- Receive: a character is passed on only when the parity bit of the next one has checked it (5.4.2 c); the RX FIFO holds sixteen entries ([pblock.md](pblock.md#flow-control)).
- Disconnect (5.4.8): the quiet watch on the pair (page 3, `qpair`, `qarm1`) after `QIET` clocks without a bit; `spw_pb.pe` writes `.equ QCLK` 38, about 820 ns after the last edge with the synchronizers (allowed 727 ns to 1 us).
- Output reset (5.4.4 b to e): the firmware's ErrorReset resets D = S = 1 with bit 1 and then bit 0, so S falls first; the transmitter starts again only from D = S = 0.

## The node firmware

688 words, both harts (hart 1 starts at label `hart1`). The unit belongs to one hart (`SU_OWN`, hart 0 after reset), so hart 0 does every access to it: receive, the writes of FCTs, N-Chars and time-codes, errors. Hart 1 keeps the ring read side, the transmit credit and the FCT plan, and hands hart 0 one symbol at a time (TXP, TXL, TXH). The sending order of 5.5.6 is the symbol layer's (TXPRI v2, [pblock.md](pblock.md)): a time-code is a two-symbol unit of class H, an FCT a unit of class M, N-Chars go through the queue (class N), Nulls are the fill.

Host: settings with `DATA_W` while the harts are stopped, `START1` = label `hart1`, CTRL = 3. `0x00` MODE (bit 0 LinkStart, bit 1 AutoStart, bit 2 LinkDisabled, 5.5.3), `0x01` RUNL (below). Status with `DATA_R` at any time: `0x02` state (0 ErrorReset to 5 Run), `0x07` the last broadcast code and `0x08` their count, `0x09` the number of times Run was left on an error and `0x0A` the last cause (disconnect `0x40`, parity `0x20`, ESC `0x10`, overflow `0x08`, 1 an N-Char without receive credit, 2 transmit credit above 56), `0x0B` packet ends hart 1 handed to hart 0, `0x10` time-codes from the host that were dropped. A byte the host writes into the FIFO is sent as a time-code in Run. The ring holds 256 N-Chars in the shared SRAM (data at `0x100` + i, a flag at `0x200` + i: 0 data, 1 EEP, 2 EOP). The receive credit window is 16 (two FCTs after every reset to Run, B7, Limits). The work per received entry, against the time of the entry on the line, is the table in the firmware header.

## RUNL on the Protocol Block (`firmware/spw_pb.pe`)

`spw_pb.pe` reads RUNL (data byte `0x01`) as the bit period in Run, in clocks of 20 ns. It is a setting of the stopped harts (`DATA_W` before CTRL = 3): it is read when the program starts (the `SLNK` setting, `seg1` for RUNL 1) and again at every entry to Run (the `DIVI` write), so after a reconnection (ErrorReset, Started, Run) the same value applies; a write of RUNL while the harts run is not supported. RUNL 26 to 255 are an output range added on purpose for testing (this chip is a protocol emulator and test instrument).

(a) Output wave (what the chip sends in Run):

| RUNL | Settings in Run | Bit | Rate | Output checked (simulation) |
|---|---|---|---|---|
| 0 | `DIVI` 5 (read as 5) | 5 clocks | 10 Mbit/s | yes, `test_spw_pb_runl_bits` |
| 1 | `DIVI` 1, `SLNK` `seg1` from the start (direct shift; the frame from Started switches when Run writes `DIVI` 1) | 1 clock | 50 Mbit/s | yes, `test_spw_pb_link`, `_tx_line50`, `_runl_reconnect` |
| 2 to 255 | `DIVI` n, table mode one segment a bit | n clocks | 50/n Mbit/s | every n on `pe_pblock` with the settings of `spw_pb.pe` (`test_su_tbl_divi_sweep`: each edge of the pair n clocks after the one before, one lane an edge, the bits in order); on the chip n = 2, 3, 5, 25, 26 (`_link`, `_runl_bits`) and 255 (`_runl255`, gaps from the D/S edges) |

(b) Link with the other end and the standard (ECSS-E-ST-50-12C Rev.1, 15 May 2019): 5.4.10.2 a: "The minimum data signalling rate at which an output port shall operate is 2 Mbps" (its note: the lowest rate a link can run at is set by the minimum disconnect timeout of 5.4.7, greater than 1,37 Mbps, i.e. 1/727 ns); 5.4.10.2 b: an output port that need not go as low as 2 Mbps may have a minimum of more than 2 Mbps but at most 10 Mbps + 10 %; 5.4.10.3 b: "The maximum data signalling rate shall be specified for each implementation". So 2 to 400 Mbit/s is not a range every implementation runs at; the peer's range is its own.

| RUNL | Rate | Link with the node model (disconnect after 850 ns) | Standard |
|---|---|---|---|
| 1 to 25 | 50 to 2 Mbit/s | kept in Run (1, 2, 3, 5, 25 measured) | at or above the 2 Mbps of 5.4.10.2 a |
| 26 | 1.923 Mbit/s | kept in Run (measured: a bit of 520 ns is less than the node's 850 ns) | below 2 Mbps; above the 1.37 Mbps of the note |
| 27 to 255 | 1.85 to 0.196 Mbit/s | 255 measured: the node leaves Run (disconnect), as expected for bits of 5.1 us; others not run | below 2 Mbps; from 37 (1.35 Mbit/s, 740 ns bits) on below the note's lower bound |

Every RUNL value has a defined output and none is refused; whether the peer accepts a rate is the user's matter.

## Checks

`test/test_spw.py`, against a SpaceWire node written from the standard (encoder, decoder, the state machine of Figure 5-19 with its timers, both credit counts, the EEP of 5.5.8.4 when a packet is cut), not from the RTL; all times in clocks of 20 ns. The node drives and reads P4 to P7.

| Test | Checks |
|---|---|
| `test_spw_model` | the model against Figure 5-15 (0x5C and a Null with the parity bits), Figure 5-17 (first Null), Figure 5-16 (DS of 0 1 0 0 1 1 0 1 1 0), Figure 5-12 (control codes), a decoder round trip of 200 characters, a parity error |
| `test_spw_pb_tx_line` | from reset to Run (LinkStart against AutoStart, RUNL 2): D = S = 0 before the firmware starts (5.4.4 b); first edge on S, first Null `0 1 1 1 0 1 0 0` (5.4.5); one line per edge (5.4.4); every bit exactly 5 clocks until Run, exactly 2 in Run, the rate changing once |
| `test_spw_pb_tx_line50` | Run at RUNL 1 (50 Mbit/s): one clock a bit, the first Null, the symbols decoded with no parity error |
| `test_spw_pb_link` | LinkStart against AutoStart; packets of 0 to 200 data characters and one ended by EEP echoed unchanged, time-codes both ways, neither side above its credit, one line per edge; Run at RUNL 5, 2 and 1 |
| `test_spw_pb_errors` | in Run a parity error, an ESC error, a cut line and a receive credit error caused by the node: the expected NERR and LERR, the silence of ErrorReset and ErrorWait, the link back in Run |
| `test_spw_pb_parity_covered` | 5.4.2 c: a wrong parity bit on the third of three data characters: LERR `0x20`, one character stored, the second never comes back |
| `test_spw_pb_disconnect_time` | pauses of 600 and 700 ns: no disconnect; a cut line: detected above 727 ns and at most 1 us, with `QCLK` read from `spw_pb.pe` |
| `test_spw_pb_rx_rate` | 12.5 Mbit/s from the node followed; at 25 Mbit/s a node that keeps the credit rules gets its packet back with no error, one that ignores the credit gets the credit error (LERR 1) first; the transmit credit check (LERR 2) |
| `test_spw_pb_reset_order`, `_reset_order50`, `_reset_worst`, `_reset_ff`, `_reset_slow`, `_reset_slow_gaps` | the line cut again and again in Run, every stop judged by 5.4.4 c, d, e (`reset_judge`), at RUNL 2, 1 and 16 |
| `test_spw_pb_concurrent_pads` | the P4/P5 edges are the same, time for time, while core 1 drives P0 to P3 |
| the other `test_spw_pb_*` | transmit classes, RUNL values, ring flags and time-codes at an ErrorReset, back-to-back control characters, the receive credit window (Limits) |

`test/test_outputs.py` `test_eth_cfg_old_spw_value_selects_nothing` (`LINE_CFG` `0x60` and `0x7F` move no pin and change no state) and `test_spw.py` `test_spw_abi_window_is_frame_buffer` (load/store `0x78` to `0x7E` are frame bytes 88 to 94 whatever `LINE_CFG` holds) check that the selection of the removed unit is gone. Both fail on 58bdec62, the last commit with that unit.

Planted bugs (`test/controls.sh`, entries `spw_pb_*`):

| Control | Change | Test |
|---|---|---|
| `spw_pb_par_even` | CTRL of the symbol layer without odd parity (`0xF7`) | `test_spw_pb_tx_line` |
| `spw_pb_first_null_p1` | the parity history restarted at 1 (`pe_sym.v`), so the first edge is on D | `test_spw_pb_tx_line` |
| `spw_pb_no_reset` | ErrorReset skips the reset of lines left high (`jz er_c` made `jmp er_c`) | `test_spw_pb_reset_order` |
| `spw_pb_reset_gap_long` | 14 `nop` between the fall of S and the fall of D | `test_spw_pb_reset_order` |
| `spw_pb_disc_short` | `QCLK` 30 instead of 38 | `test_spw_pb_disconnect_time` |
| `spw_pb_null_kept` | CTRL without dropping received Nulls (`0xBF`) | `test_spw_pb_link` |

Formal: no proof is specific to SpaceWire. The Protocol Block's proofs are in [pblock.md](pblock.md); `formal/run_formal_pad_pb.sh` and `formal/run_formal_pad_pb_model.sh` cover the P4/P5 pins while other harts drive pins (Limits).

## Area

SpaceWire adds no logic: it is the Protocol Block ([pblock.md](pblock.md)) with `spw_pb.pe`.

## Limits

- Not run with a SpaceWire device or LVDS parts; the physical layer (5.3) is the board's.
- Transmit up to 50 Mbit/s on the line (RUNL 1, one clock a bit, `test_spw_pb_tx_line50`). RUNL 1 needs `SLNK` `seg1`, which `spw_pb.pe` sets: at `DIVI` 1 without it the table mode bit is not one segment (W01 = W11 = 0 then means 256 units), so a bit lasts 1 + 256 clocks; the peer sees no edge for more than 850 ns and disconnects, and the chip's ErrorReset ends the frame first, giving edge gaps of about 190 and 1,257 clocks instead (`test_spw_pb_runl1_noseg1`, a test-only firmware variant). Throughput is lower than the line rate: `test_spw_pb_link` echoes 390 data characters in about 1.6 ms at 25 Mbit/s on the line, because the firmware hands the symbol layer one symbol at a time.
- The reset at 16 clocks a bit (`test_spw_pb_reset_slow` on `spw_pb.pe` of this commit: 16 cuts, 18 stops, 18 judged, none N/A (at no stop were the lines already at 0 when the stop command came); of the 18, 4 stop from D = S = 1 (S falls first each time), 3 with D alone high and 11 with S alone high, at 6 different clocks of the 16-clock bit, all inside Nulls (no data character was on its way); on the 2859ef8b firmware 16 cuts, 18 stops, 17 judged (3, 3 and 11), 1 N/A; stops beyond the cuts are restarts that ended in an error again; two gaps follow from that: no stop inside a data character, and no stop from D = S = 1 with D falling first. `test_spw_pb_reset_slow_gaps` fills the first: 16 more cuts, each placed from the chip's own edges while it echoes 0xFF or 0x5C bytes (aimed at bit n of a data character two characters after the last one seen, with the cut-to-stop delay measured on the earlier cuts of the run; rules pre-registered 2026-11-30 02:00:31 in the work notes, outside the repo), the same `reset_judge`: on the 2859ef8b firmware 18 stops, 17 judged, 1 N/A; judged stops in data characters at bits 2, 5, 6, 8 and 9 (0 = parity, 1 = flag), the test requiring at least four; on `spw_pb.pe` of this commit 21 stops, 20 judged, 1 N/A, judged stops in data characters at bits 2, 4, 5, 6, 8 and 9. The second gap is a case the firmware does not produce, and it is closed as such: its ErrorReset resets D = S = 1 with bit 1 and then bit 0, so S falls first by construction (all 10 such stops of that test on the 2859ef8b firmware, all 9 on this commit's); ECSS 5.4.4 e does not set the order of the two falls. The cut-to-stop delay was 2.7 to 3.4 us and many stops landed more than one bit from their aim (bit 5 holds 6 of the judged stops), so the bit positions are a result of the run, not of the aim; the node's parity errors after a restart at RUNL 16 are unresolved). The window in which the shared judgement `reset_judge` looks for the stop command was set after the first `reset_slow` results: from the first edge of the stop's own run up to the first edge of the restart. Also 5.4.2 c at the chip (`test_spw_pb_parity_covered`), the output enables of P4/P5 at the chip boundary in the link, error, back-to-back EOP and reset tests, and concurrent operation (`test_spw_pb_concurrent_pads`: the P4/P5 edges are the same, time for time, while core 1 drives P0 to P3). The evidence that a collision is seen is formal: `formal/run_formal_pad_pb.sh` P2 with planted bug m1, and P1 (non-interference) with m2 and m3. That script reads the whole chip (`project.v`, `pe_core.v`, `pe_pad.v` as they are) and cuts only core 1, the own pin drives of core 0's harts and the Protocol Block's outputs (BMC 24 half-clock steps, three planted bugs in `src/`, all caught); `formal/run_formal_pad_pb_model.sh` adds an unbounded proof (k-induction depth 8 half-clock steps, and BMC 24 half-clock steps) on `pe_pad.v` with a copied model of its inputs (the core outputs and the `project.v` wiring, a source-match check stops it when the copied lines change). The target is core 1 driving P4/P5; a high from another core on a pin the Protocol Block drives cannot change it under the wired AND, so it is not a control target. The simulation controls of `test_spw_pb_concurrent_pads` depend on the firmware's phase by a few clocks, so they are not used as evidence; the evidence is formal P2 and m1.
- PB SpaceWire: `test_spw_pb_rx_rate` (its judgement was changed after data had been seen): with the receive credit window 16, in this test (55 data characters at 25 Mbit/s) the characters of a node that keeps the credit rules were received without loss and came back with no error (the FIFO at most 8; a result for this stimulus, not a bound for every input); in this test a node that ignores the credit got the credit error first, before any overflow (ECSS-E-ST-50-12C Rev.1 5.5.5 a 1: an N-Char received while the receive credit count is zero; counted by hart 0, `spw_pb.pe` `r_data` and `r_e1` (`jnc cr_err`), `cr_err` sets LERR 1): NERR 1, LERR 1, the FIFO at most 14 of 16 (this stimulus only). The transmit credit is unchanged: an eighth FCT from the node, beyond 56 (5.5.4 h, i, j; 5.5.5 a 2), still ends Run with LERR 2 (`h1_ce`, `cmpi r0, 57`), checked in the same test.
- `firmware/spw_pb.pe`: hart 1 also clears ERRQ in `h1_rst`, which it always passes between two Runs, so a late error note of the transmit credit check does not end the next Run with LERR 2. No test of the current firmware reaches this race; the clear rests on the code path.
- `firmware/spw_pb.pe`: the idle work is cut into steps of at most 18 ticks between two `RXN` reads and the receive paths are at most 19 (EOP, EEP), the budget of two control characters at 10 Mbit/s less one tick (table in the firmware header, rule in [pblock.md](pblock.md#flow-control)). `test_spw_pb_rx_phase` runs an echo with nops on one-time paths of both harts (default: 5 phases; `SPW_PB_PHASE=1`: 52, about 36 minutes, all passing, no push taken only at the full-FIFO boundary), and `test_spw_pb_eop_eep_alternate` sends EOP and EEP back to back eight times.
- The Protocol Block's RX FIFO holds sixteen entries ([pblock.md](pblock.md#flow-control)). A deeper FIFO alone only moves the first overflow of a sustained stream the firmware cannot keep up with later; the receive credit window of 16 is needed with it.
- `firmware/spw_pb.pe`: the receive rate limit. The work per received entry is 17 ticks for a data character, 19 for an EOP or EEP and 12 for an FCT, against 25, 10 and 10 ticks on the line at 10 Mbit/s, so a stream of different control characters outruns the firmware. With a receive credit window of 56 the other end could send 56 N-Chars ahead: with only EOP and EEP the backlog grows by 1 - 10/19 = 0.47 entries a character, so the sixteen entries are full after about 34 such characters in a row (measured with B6b alone: 32 pass with the FIFO full, 34 overflow with LERR 0x08; eight entries, B6: about 16; two: 3). Hart 1 now plans FCTs only while the N-Chars held in the ring plus the receive credit planned stay at most 16 (`cmpi r0, 9`): the window is 16, so at most 16 N-Chars can be on the way, and the backlog of a pure control stream stays near 0.47 x 16 + 1 = 8.6 entries. Measured (`test_spw_pb_ctrl_stream`, simulation): 40, 56 and 64 empty packets ended alternately by EOP and EEP (64: the window given back four times and used at once) with the FIFO at most 8, with a time-code after each of 56 at most 9, data, EOP, EEP 30 rounds at most 4 (300 rounds with `SPW_PB_SWEEP=1`), with the node's bit grid moved by 20 to 80 ns (0 to 190 ns with `SPW_PB_SWEEP=1`) at most 8; every packet back in order, none lost or doubled; the node's transmit credit at most 16; in every case it waited for credit (the window was given back after it ran out). A margin of 8 entries in these stimuli is an observation, not a bound for every input. The same test fails with the window 56 (B5 firmware).
  - What the window is, by the standard (ECSS-E-ST-50-12C Rev.1, 5.5.4, pp. 74-75): the receive credit count may have a maximum below 56 when the data link layer can hold fewer than 56 received N-Chars (o; the NOTE allows holding more than the maximum); an FCT is sent only when there is room for eight more and the receive credit count is at least eight below its maximum (p); at initialisation or re-initialisation one FCT is sent for every eight N-Chars the receive FIFO can hold, up to seven (k). So after every reset to Run the chip now advertises 16 (two FCTs), not 56. The transmit credit (FCTs received from the other end, maximum 56, credit error above it: h, i, j; `h1_ce`, `cmpi r0, 57`) is not changed: the diff of this commit touches only the receive plan (one instruction and comments).
  - Receive capacity and accounting: what the chip can take in is the ring of 64 N-Chars (frame buffer) plus the RX FIFO (16 entries) plus hart 0's service rate; the receive credit counted is the N-Chars held in the ring plus the credit of the FCTs planned and handed to hart 0 (counted when planned, not when sent, so it is at or above the far end's count). At an ErrorReset in flight (`test_spw_pb_ctrl_stream`, reset after 20 packets) the FCTs in flight are forgotten on both sides (5.5.4 g, m) and the next Run starts again with 16.
  - Cost: plain data (400 data characters echoed) takes 1588 us with the window 16 and 1549 us with 56 (the same on eight and sixteen entries; -2.46 %, one stimulus, `test_spw_pb_data_rate` judges at most 1600 us); the echo, not the window, sets most of the rate.
  - Decision table (simulation, B5 firmware for the window 56, B7 for 16 and 8 (a scratch variant `cmpi r0, 1`); depth 8 is B6, 10 and 12 scratch builds, 16 is B6b/B6c; FIFO max of 16 empty packets ended alternately / data, EOP, EEP 30 rounds; 'peer' = errors the node logged, 'DUT' = chip errors or lost packets):

    | window | depth | 16 empty, FIFO max (margin) | D, EOP, EEP | 400 data echoed | peer | DUT |
    |---|---|---|---|---|---|---|
    | 56 | 2 | overflow | overflow, 4th round | | not recorded | LERR 0x08 |
    | 56 | 8 | | overflow, 15th round | 1549 us | not recorded | LERR 0x08 |
    | 56 | 16 | 9 (7) | 12, 300 rounds pass | 1549 us | 0 | 0 (34 or more control characters in a row overflow) |
    | 8 | 8 | 5 (3) | 3 | 1744 us | 0 | 0 |
    | 16 | 8 | 8 (0) | 4 | 1588 us | 0 | 0 (17/17 back; fails the margin rule) |
    | 16 | 10 | 8 (2) | 4 | 1588 us | 0 | 0 |
    | 16 | 12 | 8 (4) | 4 | 1588 us | 0 | 0 |
    | 16 | 16 | 8 (8) | 4 | 1588 us | 0 | 0 (chosen) |

    The 16-entry row is measured again on this commit (B7 on B6c): 8, 4, 1588.2 us. The extra flip-flops of depth 16 against 8 (+115, synthesis of pe_pblock alone) and the -2.46 % are single measurements; area and timing are judged at hardening.
- The board loop run of 2026-11-28 (bit 2d74296b, 10 Mbit/s, SpaceWire Light) passed. It was made with earlier firmware, and its result holds for the phases of that run.
- `firmware/spw_pb.pe`: at an ErrorReset hart 1, which retires every ring place, clears the flags (`0x200 + i`) of the N-Chars it drops in `h1_rst` (at most 56, before the next Run; hart 0 does not write the ring between ErrorReset and Run; `test_spw_pb_ring_flag_after_reset`). NPKT (`0x0B`) counts the EOPs and EEPs hart 1 hands to hart 0 (TXP), not those that went out on the line.
- `firmware/spw_pb.pe`: a time-code the host writes while the link is not in Run is dropped by hart 1 (5.5.9 a), not kept in the host FIFO for the next Run, and counted: data memory `0x10` (NTDROP, read with `DATA_R`) holds the number dropped (`test_spw_pb_timecode_outside_run`: three written in Ready, none sent, NTDROP 3 before and after a fourth written in Run, which is sent). A time-code already taken from the FIFO and waiting in BCP (data memory `0x16`) at an ErrorReset is dropped too (5.5.7.2 b 1, as before) and counted in NTDROP as well, so the host learns of every time-code that hart 1 drops, whatever the cause (`test_spw_pb_timecode_dropped_at_reset`, RUNL 32, the error aimed from the chip's own data memory writes). A time-code already handed on is counted too: in TXP (data memory `0x0D` = 3, not yet taken by hart 0) by hart 1, and in the symbol layer's H unit (complete or assembling, `TUS` bits 5 and 4, emptied when the ErrorReset turns the layer off) by hart 0, which reads `TUS` first in its ErrorReset and passes it to hart 1 in `0x11` (TDH); `test_spw_pb_timecode_dropped_at_reset` sees a time-code in BCP, in TXP and in the H unit at once and needs NTDROP to rise by all of them. This chip does not count a time-code that is already on the line when the error comes (its ESC sent, its data character due or being sent): the symbol layer has no register for it, so the firmware cannot see it; the far end does not receive it either (in that test the first of the four, every round).
- `spw_pb.pe` echoes packets and stores broadcast codes; it does not distinguish time-codes from distributed interrupts (5.6.4, 5.6.5), keeps no time-code counter of its own and has no routing. Packets cut by a link error are dropped, not ended with an EEP towards the network layer.
- The receive credit is counted when an FCT is requested, not when it has gone out; this keeps the count at or above the far end's, so a credit error is never raised falsely.
