# Protocol Block

![The hart that owns the block hands words to a send FIFO. The bits are shifted out on one to four lanes, pass the line rules (stuffing, a waveform table) and reach the pins. On the way back the pins pass the line rules (NRZI, unstuffing), are sampled and shifted in, and words go through a receive FIFO to the hart. One bit timing, in whole or half clocks plus a fraction, serves both rows.](fig/chip4_pblock.png)

*Inside the Protocol Block. \
The hart hands over and takes back whole words; the block puts each bit on the pins and reads it at the right clock, by the line rules that the program chose. \
Nothing in it knows a particular protocol.*

Every serial protocol moves bits in step with a clock, and most add rules of their own: a waveform for each bit, an extra bit after a long run of equal ones, a check value at the end. \
A program that does all of this bit by bit needs three to seven instructions of 40 ns for each bit, so it ends near 3 MHz. \
The Protocol Block takes over the bits. \
The program writes the rules of its protocol into registers and then hands over whole words. \
The block puts each bit on the pins, and reads each bit, at the right clock of 20 ns.

No protocol is built into it. \
SPI, USB, Ethernet and an LED strip differ only in what the program writes into the registers.

| What a program chooses | The choices |
|---|---|
| How long a bit is | 1 to 256 clocks, or half clocks, plus a fraction with 12-bit numbers, so that a rate such as 44.1 kHz audio is exact on average |
| Lines | one, two or four data lines; the block sends a clock, follows the clock of the other side, or works without one |
| The shape of a bit | a plain level, or two parts, each with a level and a length: Manchester, NRZI, WS2812 |
| Extra bits | the stuffing rules of CAN, USB and HDLC; put in on the way out, taken out on the way in |
| When a bit is read | a clock inside the bit, or a time counted from the last edge, to follow a sender that has no clock line |
| Whole frames | the block fetches a frame from the frame buffer and adds the start pattern and the CRC, or stores a received one; rules that compare bytes decide which frames count |
| Symbols | the stream is cut into symbols of a few bits with a parity bit, and a fill symbol goes out when there is nothing to send (SpaceWire) |

In simulation, SPI at 25 MHz, USB at 12 Mbit/s, 10BASE-T, RMII at 100 Mbit/s and SpaceWire run on it ([every protocol, with its speed](#protocols-and-speeds)).

Each core has one block, and one program of that core owns it; the host names the owner (`SU_OWN`). \
The block of core 1 is the smaller one: it has the first four rows of the table and reads at a chosen clock, but it does not follow edges and has no frames and no symbols ([details](#second-protocol-block-core-1-adv-0)). \
In the source the block is called the shift unit, SU: `src/pe_pblock.v`, `u_pblock` in core 0 and `u_pblock1` in core 1.

| To learn | Read |
|---|---|
| what each register does | [Interface](#interface), [Operation](#operation) |
| how it differs from the PIO of an RP2040 | [Compared with the RP2040 PIO](#compared-with-the-rp2040-pio) |
| how a program uses it | [`firmware/eth_pb.pe`](../firmware/eth_pb.pe) (10BASE-T), [`firmware/usb_fs_pb.pe`](../firmware/usb_fs_pb.pe) (USB) |
| what it cannot do | [Limits](#limits) |
| how it was tested, and what is proved | [Verification](#verification), [Formal results](#formal-results) |

Numbers below are labelled **[measured]** (a run of the tests or tools named next to them) or **[calculated]** (arithmetic on measured or specified values).

## Interface

### Hart side

One register port, used by one hart (the owner, chosen by the host):

| Port | Width | Meaning |
|---|---|---|
| `wr` | 1 | write register `sel` with `wdata` (already qualified by the owner's execute slot) |
| `rd` | 1 | read register `sel` (`rdata`, combinational); a read of `RXD` pops |
| `sel` | 5 | register number, table below |
| `wdata` | 8 | |
| `rdata` | 8 | |
| `stall` | 1 | this access cannot complete now and has no effect: a push into a full TX FIFO, a pop from an empty RX FIFO, a `SYNC` read while work is left |
| `clear` | 1 | soft reset: every register to its reset value, FIFOs empty, pins released |

`stall` has the same contract as the host FIFO instructions `txb`/`rxb`: the blocking form
repeats the access in the next tick, the `.nb` form gives up with Z = 1.

### Pin side

| Port | Width | Meaning |
|---|---|---|
| `pins_in` | 8 | P0 to P7 after the two flip-flop synchronizer (`pins_s` in `project.v`) and one more rising-edge flip-flop (`su_pin_s`, retiming): data lanes in.<br>Pin to the unit's decision: 2 synchronizer clocks + 1 retiming clock = 3 clocks.<br>Turn-on boundary: a pin change is counted when it reaches the unit, 3 clocks later, at or after the clock E that turns the unit on, so changes from about E - 3 count (sim `40_BOARD_EVIDENCE_20261119/g5s_sim_smoke_20261127`, 535cab7e against d03e8749, post-hoc judge, `posthoc_note.txt`) |
| `pins_pre` | 8 | P0 to P7 after the first synchronizer flip-flop (`pins_m`) and the retiming flip-flop (`su_pin_m`): the clock pin and the select pin take their second stage inside the SU, after the pin mux, so they have the timing of `pins_in` with the 8-way mux in front of a flip-flop |
| `pin_out`, `pin_oe` | 8 + 8 | flip-flops; the SU's own drive of P0 to P7 |

The SU uses up to four data lanes out (from `txp`), up to four in (from `rxp`), a clock pin
(out in the master modes, in for the device mode) and a select pin (in, device mode). \
It
never changes a pin's output and enable bits at one edge where the state in between would
be low: the same rule as the core's pad registers ([dual_role.md](dual_role.md#pad-timing)),
built into its own output flip-flops (release to high moves the output first, high to
release the enable first).

### Register map

The labels G1 to G12 name groups of functions: G1 to G3 line mode, G4 the basic shift unit, G5 edge
timing, G6 start pattern and quiet watch, G7 raw entries, G8 the pulse sub-module, G10 frame rules,
G12 the lane pair and symbol link.



| `sel` | Name | Access | Fields (bit 7 first) | Reset |
|---|---|---|---|---|
| 0 | `CTRL` | rw | `en`, `mode[1:0]` (0 clocked, 1 table, 2 external clock, 3 off), `lanes[1:0]` (0 one, 1 two, 2 four; table mode: 1 = differential pair), `lsb` (LSB first), `od` (data lanes open drain), `frame` (running out of words is an underrun).<br>A write that switches the mode between clocked, table and external clock while a word is loaded (not in the clock that word ends) or in a clock a bit starts is not taken, no bit of it, and sets `FLAG.late` (see "Other settings written while a frame is active"); so is a write into table mode while `SLNK.pair_tx` and `CLKC.rbstop` are set, and, inside a frame, a write into table mode while `SLNK.pair_tx` is set and transmit stuffing is active (`STUF.tx`, `rule` not off, `n` not 0) | 0 |
| 1 | `PINS` | rw | `rel_idle` (between frames the data lanes are released with their output at the idle level), `txp[2:0]` (first data lane out), `lead1` (with `rel_idle`: the lanes are enabled at the idle level one clock before the first bit), `rxp[2:0]` (first data lane in).<br>To receive only, or to send and receive on one pin (`txp` = `rxp`), set `rel_idle`: otherwise the unit drives the `txp` lane at the idle level between frames | 0 |
| 2 | `PIN2` | rw | `sel_en`, `selp[2:0]` (select pin, active low, external mode), `ckoe` (drive the clock pin, master modes), `ckp[2:0]` | 0 |
| 3 | `CLKC` | rw | `cpol`, `cpha`, `early` (external mode: show the next bit at the sample edge), `didle` (data idle level), `rb` (read-back compare), `rbstop` (after a lost compare lane 0 stays recessive; not with `SLNK.pair_tx` in table mode: a write that would turn it on while pair_tx is on is not taken, no bit of it, and sets `FLAG.late`), `hm` (DIVI, k, M count half clocks: a bit boundary can fall on a falling edge, see Half-clock units), `fine` (the delay lines of the pins in sel 30 [7:4] take the fine tap of each transition) | 0 |
| 4 | `DIVI` | rw | N: clocks per unit, 1 to 255, 0 = 256 (with `CLKC` bit 1 half clocks per unit, 1 counts as 2) | 0 |
| 5 | `DIVK` | rw | k[7:0] | 0 |
| 6 | `DIVM` | rw | M[7:0] | 0 |
| 7 | `DIVH` | rw | `M[11:8]`, `k[11:8]`: a unit is N + k/M clocks; the fraction is on when 0 < k < M | 0 |
| 8 to 11 | `W00`, `W01`, `W10`, `W11` | rw | table mode: length of segment s of a bit b (`Wbs`) in units, 0 = 256.<br>Exception: `W01` or `W11` = 0 makes that bit one segment long (no segment 1, no sample), but only when a unit is at least two clocks (`DIVI` 0 or at least 2; with `CLKC` bit 1 half-clock units, `DIVI` 0 or at least 4).<br>With a shorter unit 0 still means 256.<br>The choice is made when the bit starts and held for that bit. | 0 |
| 12 | `LVL` | rw | table mode: code of each segment, two bits each: `[1:0]` bit 0 segment 0, `[3:2]` bit 0 segment 1, `[5:4]` bit 1 segment 0, `[7:6]` bit 1 segment 1.<br>Codes: 0 low, 1 high, 2 toggle, 3 keep | 0 |
| 13 | `LEN` | rw | `page` bit 0 (bit 7) and, at bit 3, `page` bit 1 (G5): page 0 = sel 24..28 are the immediate table and `LCFG`, 1 = the edge settings below, 2 = the shared sub-module window (XIDX, XDAT), 3 = the start pattern and quiet watch (G6); reset 0, and both bits back to 0 when `SU_OWN` changes, `rxlen[2:0]` (bits per RX word), `0`, `wlen[2:0]` (bits per TX entry and per receive-only word); 0 = 8 | 0 |
| 14 | `STUF` | rw | `tx` (stuff on send), `rx` (destuff on receive), `rule[1:0]` (0 after n equal bits insert the complement, 1 after n ones insert 0, 2 after n zeros insert 1, 3 off), `n[3:0]` (1 to 15, 0 off; rule 0 with n 1 is not supported, see "Stuffing, NRZI, read-back"); one lane only.<br>Set between frames: inside a frame that is not on the direct path (see "Other settings written while a frame is active") some writes are not taken and set `FLAG.late` | 0 |
| 15 | `SMP` | rw | `nrzi` (RX: no transition = 1; also in EDGE emode 2: the emode 2 bits then go through the RX bit path, so NRZI applies to the data bits, and destuffing, the start pattern, `rxlen` words and LMOD `rtail` apply too; the hunting (sync) is on the line level before NRZI, as in emode 3; see "emode 2 through the RX bit path"), `pz` (table mode, differential pair: both lanes 0 between frames instead of the complement), `rpt` (RX FIFO repeat compression: a word equal to the last unread one adds a repeat to that entry, up to 15, instead of taking a new entry; a read of `RXD` takes a repeat first; the words read and their order are as with `rpt` 0; `test_rx_repeat_compression`), `0 x3`, `smp[1:0]`: sample point, units after the start of segment 1 (bit 2 is kept and read back, not used) | 0 |
| 16 | `TXD` | w | push `wdata` as a full-duplex entry: driven and received; stalls while full | |
| 17 | `TXO` | w | push a transmit-only entry: driven, its samples are not received | |
| 18 | `RXW` | w | push a receive-only entry: `wdata + 1` words of `wlen` bits with the data lanes released; in table mode every bit of these words has the segments of a bit 1 (`W10`, `W11`), whatever `wdata` (`test_su_tbl_rxw`) | |
| 19 | `RXD` | r | pop a received word (right aligned); stalls while empty | |
| 20 | `STAT` | r | `busy` (a word is loaded), `idle` (what `SYNC` waits for), `tx full`, `tx empty`, `rx full`, `rx empty`, `selected` (device mode), `frame` (G5: EDGE emode 2 is past the sync and the frame has not ended) | |
| 21 | `FLAG` | r, w1c | `quiet` (G6: lane rxp kept its level for `QIET` clocks), `flev` (G10: a frame-rule lane event), `fend` (G5: an EDGE emode 2 or 3 frame ended), `late` (cfg_late: a line setting, `ITAB` or `TAIL2` written while a frame is fed, a refused `CTRL` mode switch, or a refused write that would complete `CLKC.rbstop` with `SLNK.pair_tx`, or a refused `STUF` write inside a frame, or a refused write that would turn pair_tx on inside a frame with transmit stuffing active, or a frame that holds pair_tx with transmit stuffing it did not hold at its first bit (its stuff bits are not sent), or a setting that ADV 0 refuses (see [Second Protocol Block](#second-protocol-block-core-1-adv-0)); the bit does not tell which of the seven; cleared by a write of line setting 15 or by clear), `under`, `over` (an RX word was dropped), `lost` (read-back saw 0 for a sent 1), `serr` (wrong stuff bit); write 1 to clear | 0 |
| 22 | `SYNC` | r | as `STAT`, but stalls until the TX FIFO is empty, no word is loaded and every sample is in the RX FIFO | |
| 23 | `CMD` | w | bit 0 flush the TX FIFO and stop (one clock after the write; the bit precomputed for the next start goes with the flushed entries, so no bit of a flushed entry goes out, `test_su_flush`), bit 1 flush the RX FIFO | |
| 24 to 27 | `ITAB0` to `ITAB3` | rw | immediate-byte table of line mode (a frame of length 0x81 to 0xFF sends byte `len[1:0]`); written only between frames, else `FLAG.cfg_late` | 0 |
| 28 | `LCFG` | rw | the line settings byte (as host setting 0) | 0 |
| 29 | `FINIT` | rw | `finit[7:0]`: the fraction accumulator at the start of a frame and at a raw entry with bit 7 (below M); unit u lasts N + floor((f + u k)/M) - floor((f + (u-1) k)/M) | 0 |
| 30 | `FINIT_H` | rw | `fine_pins[3:0]` (P0..P3 that take the fine taps when `CLKC.fine`), `finit[11:8]` | 0 |
| 31 | `RAW` | w | push a raw entry: 1 + `wdata[6:2]` units (1 to 32; G7: a set lane state with a hold length, for example an end-of-frame state) with lane 0 = `wdata[0]`, lane 1 = `wdata[1]` as they are (no table code, no differential, no stuffing); `wdata[7]` restarts the fraction at its boundary (the first unit only: the held units follow the running fraction) (the raw unit keeps the running fraction's length; the unit after it is unit 1 of a frame, as at a frame start) and keeps the fine tap of that edge to the end of the frame.<br>After a raw entry the table code goes on from the lane 0 value it put on the pin (a toggle after it changes lane 0's raw value), and the stuffing run starts again from 0 (the raw unit is not counted).<br>Exception (as for `W01` or `W11` = 0): with a unit shorter than two clocks (`DIVI` 1; with `CLKC` bit 1 half-clock units, `DIVI` 1 to 3) a raw unit is two segments of one unit each (at `DIVI` 1: 2 clocks); a one-clock bit is only a data bit of a `seg1` direct frame (`test_su_fast_raw_unit_meas`) | |
| 24 (page 1) | `EDGE` | rw | `emode[1:0]` (0 off, 1 edge interval sum, 2 interval classification receive, 3 edge-resynchronized sampling, below), `inv` (the watched lane is read inverted), `eend` (the frame rules' lane event with `report` ends the frame in its own clock, and in line mode the receive is done and releases the buffer in that clock; since that clock can be the one after the last byte, while the CRC absorber still holds its second nibble, `crc ok` then counts that nibble (combinationally; measured 1 or 2 clocks from the last byte to done at LRUN 2, `test_usb_pb_rx_crc_eend`); without it a lane-rule `rearm` ends the frame one clock later and done follows one clock after that; 0 after reset), `glitch[3:0]` (emode 2: an edge sooner than this many half clocks after a middle edge is noise).<br>While `emode` is not 0 and the unit is on, the RX FIFO takes the words of this function instead of the bit path's.<br>A write that leaves emode 0 or 1 (or the unit off) resets the emode 2 and 3 receiver state in that clock (src/pe_pblock.v: the `c_*` state and the word in progress, `rx_h`/`rx_f`), so a frame being received is dropped; a line-mode receive that is armed stays armed and hunts again once emode 2 or 3 is back | 0 |
| 25 (page 1) | `ECNT` | rw | `scale[2:0]`, `n[4:0]` (emode 1: the sum of the intervals from the first edge to the n-th edge after it, 0 = 32, in half clocks shifted right by `scale`, saturated at 0xFFFF, two RX words low byte first; the next sum starts at the first edge after that clock. emode 2: alternating bits before the sync ends) | 0 |
| 26 (page 1) | `MIDMIN` | rw | emode 2: the least half clocks from one middle edge to the next | 0 |
| 27 (page 1) | `MIDWIN` | rw | emode 2: the most half clocks from one middle edge to the next; a later edge ends the frame | 0 |
| 28 (page 1) | `ENDGAP` | rw | emode 2: half clocks without an edge that end the frame | 0 |
| 24 (page 2) | `XIDX` | rw | window address: `[7:6]` the shared sub-module (0 pulse `pe_pulse`, 1 frame rules `pe_frule`, 2 symbol layer `pe_sym`, 3 none), `[5:0]` its register (their tables at the end of this file) | 0 |
| 25 (page 2) | `XDAT` | rw | the register XIDX points at; a read or a write steps XIDX by 1.<br>The sub-modules are one set shared by the Protocol Blocks: one Protocol Block uses them at a time | |
| 26 (page 2) | `LMOD` (write) | w | (core 0 only) a write takes `wdata[7:4]`: `llan` (bit 7: the line-mode feeder's prefix, buffer and CRC entries and the EDGE emode 3 samples take `CTRL.lanes`; with two lanes the CRC width + 1 must be even), `ckfr` (bit 6: the clock pin of `PIN2` shows frame enable instead of a clock: CPOL xor 'a driving word is loaded', changing at the edges of the data lanes; needs `ckoe`), `e3u2` (bit 5: in EDGE emode 3 a bit is two units, 2 x `DIVI` half clocks, sampled at `DIVI` half clocks, its middle: the clocked-mode bit with `CLKC` bit 1), `vln` (bit 4: in EDGE emode 3 lane rxp + 2, sampled with each bit, is the frame-valid lane: a bit is data while it is 1 at that bit or at the bit before, two bits in a row at 0 end the frame and `ENDGAP` is not used, the sync ends only at a bit with it at 1, and after a frame that ended otherwise, a rule's rearm, not before two bits at 0).<br>`wdata[3]` is `rtail` (an EDGE emode 3 frame end pushes the unfinished RX word as a tail word with its bit count in `RXN` bits 6..4, see "Edge-resynchronized sampling"); `wdata[2:0]` is `k`: the EDGE times of emode 2 and 3 (`c_since`, so `MIDMIN`, `MIDWIN`, `ENDGAP` and glitch, and the emode 3 bit of `DIVI` units) count units of 2^k half clocks instead of half clocks, see "EDGE time prescale" below.<br>**Bits 3..0 are write only**: a read of sel 26 gives `fr_hit` there (`test_su_lmod_rw`).<br>All 0 = these settings are off | 0 |
| 26 (page 2) | `LMOD` / `fr_hit` (read) | r | `{LMOD[7:4], fr_hit[3:0]}`: the four LMOD bits 7..4 read back in bits 7..4; bits 3..0 are the frame rules' hits (a write cannot change them, and LMOD bits 3..0 cannot be read back) | 0 |
| 27 (page 2) | `SLNK` | rw | lane pair and symbol link (G12, core 0 only): `[7]` cviol (read: sticky, a receive code violation inside an EDGE frame: in emode 2 a late middle edge (past `MIDWIN`, it also ends the frame) or a glitch edge (EDGE bits 3..0), in emode 3 an edge less than glitch units after the edge before; write 1 clears; also cleared by clear; `test_su_edge_viol`, `test_su_rx_viol`), `[6]` dmis (read: sticky, a direct-shift frame ended before an RXW entry; write 1 clears; 0 while `[5]` is 0), `[5]` seg1 (direct shift mode, one clock a bit, see "Direct shift" below; 0 = off; SLNK holds bits 0 to 3 as well, so every SLNK write must keep bit 5 as wanted: a write of 0x0F, as `spw_pb.pe` does below 50 Mbit/s, turns direct shifting off (at 50 Mbit/s it writes 0x2F); bits 4, 6 and 7 are flags that a 1 clears), `[4]` pdbl (read: sticky, both lanes of the pair changed in one sample clock; write 1 clears; also cleared by clear; not the same bit as `SPMH` bit 4 `qpair` of page 3), `[3]` pair_rx, `[2]` pair_tx (table mode; not with `CLKC.rbstop`: a write that would turn it on in table mode while rbstop is on is not taken, no bit of it and no write-1-clear of bits 4, 6, 7, and sets `FLAG.late`; the same inside a frame for a write that would turn it on in table mode while transmit stuffing is active), `[1]` sym_rx, `[0]` sym_tx; see "Lane pair and symbol link" below | 0 |
| 24 (page 3) | `SPVL` | rw | start pattern value bits 7..0 (G6, see "Start pattern and quiet watch") | 0 |
| 25 (page 3) | `SPVH` | rw | `sp_on`, `se_on` (in EDGE emode 2 and 3 the sync ends only on a repeated bit equal to `se_val`; a repeat of the other value restarts the hunt; 0 = any repeated bit), `se_val`, `sbad` (a frame in which the stuffing rule saw a wrong bit, the condition of FLAG `serr`, from the receive start on, gives `crc ok` 0 whatever its CRC, as a dedicated unit that drops such a frame; 0 = the CRC alone), value bits 11..8 | 0 |
| 26 (page 3) | `SPML` | rw | start pattern mask bits 7..0 (1 = the bit is compared) | 0 |
| 27 (page 3) | `SPMH` | rw | `rbw` (the receive writer of line mode writes every byte in its clock, a byte at an even position as {byte, 0}, so an odd last byte needs no write after the frame end and is in the buffer when done rises; 0 = the odd last byte is written at the frame end), `qevt` (in the clock the quiet count reaches `QIET` with the watched source at 0 and no EDGE frame in data, the unit gives a one-clock event, and in the chip an armed line-mode receive ends on it with length 0, for example a USB bus reset; 0 = no event), `qarm1` (the quiet watch counts only from the first change after `QIET` became non-zero), `qpair` (the quiet watch looks at lane rxp XOR lane rxp + 1, a pair whose lanes may change alternately; not the same bit as `SLNK` bit 4 `pdbl` of page 2), mask bits 11..8 | 0 |
| 28 (page 3) | `QIET` | rw | quiet watch: clocks without a change of lane rxp that set FLAG `quiet`; 0 = off | 0 |
| 28 (page 2) | `RXH` | r | bits 9..8 of the RX FIFO head (a symbol word with sym_rx; else bit 8 = 1 marks a tail word of LMOD `rtail`, and bit 9 is 0); read it before `RXD` pops that word | 0 |
| 28 (page 2) | `TAIL2` | w only | (core 0 only) {on, raw entry bits 6..0: units - 1 [6:2], lane 1, lane 0}: after the `TAIL` entry of a line-mode frame the feeder pushes this second raw entry (nothing without `TAIL`); a write while a frame is fed is not taken and sets `cfg_late`, like the line settings.<br>**Write only: a read of sel 28 on page 2 gives `RXH`, so the firmware cannot read `TAIL2` back.** 0 = no second entry | 0 |
| 29 (page 2) | `RXN` | r, takes | {empty, tail bits[2:0], repeats[3:0]} of the RX FIFO head (tail bits: with LMOD `rtail` and a tail word at the head, a bit count 1 to 7, else 0; the count is one register of the unit, `r_tln`, not one per FIFO entry: it is the count of the most recently pushed tail word, so a tail word still in the FIFO when the next one is pushed reads the newer count, `test_su_rxn_tail_reg`), and in the same clock the whole head entry leaves (1 + repeats words: a value repeated by `rpt` read at once) and its value goes into `SNAP`.<br>Empty: bit 7 = 1, nothing taken, `snap_v` 0.<br>Every read takes: a debug or monitor read of `RXN` consumes words like a firmware read.<br>The merge rule of `rpt` does not add a repeat to the entry an `RXN` takes in that clock (a word equal to it takes a new entry), and an RX flush or `clear` empties `SNAP`. (On pages 0, 1 and 3 sel 29 reads `FINIT`.) | |
| 30 (page 2) | `SNL` | r | bits 7..0 of `SNAP`, the value the last `RXN` took (no side effect) | 0 |
| 31 (page 2) | `SNH` | r | {snap_v, 0 x5, `SNAP` bits 9..8}; snap_v is 1 after an `RXN` that took an entry and 0 after reset, `clear`, an RX flush and an `RXN` of an empty FIFO | 0 |

Reading 16 to 18 or 23 (and 31 outside page 2) gives `{0, rx count[4], tx count[1:0], rx count[3:0]}` (the RX count is 0 to 16, its bit 4 in bit 6; the TX count is in bits 5..4 and the low four RX bits in 3..0, so a reader of the older layout without bit 6 is unchanged up to 15). \
The RXN read (page 2 sel 29) returns the head entry's repeats, not the number of entries. \
Readers of this byte (all of them listed by a scan of every `pbread` with sel 16 to 18, 23 or 31 in the `.pe` files and the test programs, checked against the `STAT` reads the same scan finds): no firmware (`.pe`) reads it, one test program does (`test_su_chip`, `pbread TXD`), the instruction-set model takes it from `tools/su_model.py`, and no ILA or host decoder decodes it.

Raw entries and the TX FIFO (a constraint on firmware that pushes them itself; line mode can append them, see `TAIL`): a raw
entry is one unit (USB full speed: 25/3 half clocks, about 4.2 clocks) and must be in the
two-entry TX FIFO one clock before its boundary (the next bit is precomputed into a
register). A USB EOP is three raw entries (0x80, 0x00, 0x01) pushed right after the last
data byte, back to back: in test_su_usb_ref the slack left was 63 to 68 clocks for the first,
35 to 40 for the second and 5 to 7 for the third (the FIFO is full until the first is taken).

### Half-clock units

A unit is N + k/M clocks (`DIVI`, `DIVK`, `DIVM`, `DIVH`). \
With `CLKC` bit 1
(`hm`) the same numbers count half clocks: N + k/M half clocks, so a boundary can fall on a
falling clock edge. \
`DIVI` 0 counts as 256 and `DIVI` 1 as 2. \
A one-segment bit (`W01`/`W11`
= 0) needs a unit of at least 4 half clocks (`DIVI` 0 or at least 4).

- Timer (`pe_pblock.v`): `hrem` is the number of half clocks from this clock's rising edge to the
  next boundary; a unit ends one clock before its boundary (`hrem` 2: the next rising edge;
  3: the falling edge after it, `h_fall`). The comparisons are kept in flip-flops (`hlo`,
  `hodd`), so the pin path has no comparator.
- Pins: the unit's output for a pin is `pin_out ^ pin_x`. \
  `pin_out` changes only at rising
  edges, `pin_x` only at falling edges. \
  When a boundary is on a falling edge, the rising edge
  keeps the pins and records in `xpend` (a rising-edge flip-flop) the pins that change; the
  falling edge flips them (`pin_x <= pin_x ^ xpend`, exported as `pin_flip`). \
  Only one
  flip-flop of a pin changes at an edge, so the pin has no glitch. \
  Enables change only at
  rising edges.
- Examples: 10BASE-T's half bit is 2.5 clocks = 5 half clocks (`hm`, `DIVI` 5), so the middle
  of each cell is on a falling edge; USB full speed's bit is 25/3 half clocks (`hm`, `DIVI` 8,
  k 1, M 3).
- Measured on the chip (`test_su_chip_half_clock_pads`, `6bbb1ea`): with `hm` and
  `DIVI` 5 the clock pin P5 changes every 5 half clocks (2.5 clocks), every other change half
  a clock off the rising edges (24 of 50); without `hm` every 10 half clocks, all on rising
  edges; no pad rule violation and no zero-width pulse.

Settings during a frame (checked by `test_su_pinchk`): a `DIVI` write
registered at rising edge t applies to the units that start at t + 1 clock or later; a unit
that starts earlier keeps the old length. \
The one-segment choice of `W01`/`W11` = 0 is made
when a bit starts, with the `DIVI` and `CTRL` in force for its first unit, and held for that
bit (`W01`/`W11` themselves are written between frames only). \
In `test_su_pinchk` the write was moved over every phase of the unit grid (full units of 3
clocks, half-clock units of 5 half clocks); of the rules 'from t + n half clocks' only n = 2
fits all frames (n = 1 fails three, n = 3 nine).

Other settings written while a frame is active (the code paths
checked in `pe_pblock.v`, only `CLKC` bit 1 selects the unit timer):

| Setting | Takes effect | Why, and what checks it |
|---|---|---|
| `DIVI` | the next unit that starts one clock after the write | the unit timer loads N at each unit boundary; `test_su_pinchk` (midchange, write phase sweep) |
| `CLKC` bit 1 (half-clock units) | **the next frame**: a write registered before the rising edge a frame starts at applies to that frame, one at that edge or later to the next one | bit 1 selects the timer itself (`ucnt` or `hrem`), so switching inside a unit would end it by the other timer's state (an earlier defect); `hm_f` holds it per frame.<br>`test_su_chip_half_clock_write_in_frame` (pads, write before, at and after the start edge), `test_half_clock_toggle_in_frame` |
| `DIVK`, `DIVM`, `DIVH`, `FINIT`, `FINIT_H` (fraction and its start) | **write between frames only**: a write inside a frame is outside the specification and not tested | the fraction accumulator runs across the frame from `finit`; there is no rule for changing k, M or finit inside it |
| `W00`, `W01`, `W10`, `W11`, `LVL` (bit segment lengths and line level codes) | **write between frames only** (the same rule as the fraction settings above): a write inside a frame is outside the specification and not tested | the same kind of setting as the fraction (bit length and line level); one rule for the firmware |
| raw entries (sel 31) in external clock mode (device) | **not specified** | not tested in that mode.<br>Raw entries in clocked mode are in the specification: between two bytes a raw entry of 1 or 3 units holds the lanes as pushed for one unit per raw unit (`DIVI` 3: 3 clocks) and, by the `RAW` row definition, two clocks per raw unit at `DIVI` 1 (with `seg1` 0 and 1), with no idle clock around it, and the next byte's bits follow at their length (two units, one clock in a direct frame), with one and two lanes, LSB first (`test_su_fast_clk_raw`; also `test_su_fast_rate_raw`, `test_su_fast_raw_mid`, `test_su_fast_raw_first`); table mode: `test_su_usb_ref` |
| `CLKC` bit 0 (fine taps) | at once (`fine_pins`) | does not touch the timer; a change while a delayed transition is in a delay line is **not tested**: write it between frames (a recommendation; the unit does not refuse it) |
| `CLKC` bits 7, 6, 5 (`cpol`, `cpha`, `early`) | at once | clock pin level (`cclv`) and the device-mode edge choice; no timer state.<br>In device mode a write that changes them while a device frame is active (`dsel`; without a select pin, while the external clock mode is on) is not supported: the SPI mode is fixed during a transfer, so write them between frames (a recommendation; the unit does not refuse it) |
| `CLKC` bit 4 (`didle`) | between frames only in effect | used only while no word is loaded (and as the start level); inside a frame the level is `dlevel` |
| `CLKC` bits 3, 2 (`rb`, `rbstop`) | at once; a write that turns rbstop on while `SLNK.pair_tx` is on in table mode is not taken | read-back compare and the forced recessive lane; `test_su_fast_rbstop_pair_refuse` |
| `SLNK.pair_tx`, `CTRL` mode with transmit stuffing active | inside a frame (as the `CTRL` mode switch: a word loaded, not in the clock it ends, or a bit starts), a write that turns pair_tx on (`SLNK` with pair_tx in table mode, `CTRL` into table mode with `SLNK.pair_tx`) while `STUF.tx` is on with `rule` not off and `n` not 0 is **not taken**, no bit of it, and sets `FLAG.late`; a write that keeps pair_tx as it is or turns it off is taken, and every write between frames | a stuff bit right after pair_tx turns on would change both lanes of the pair; `test_su_fast_stuf_pair_refuse`, `test_su_fast_slnk_cex_replay` |
| `STUF` | inside a frame that is not on the direct path (`dir_f`; in the clock a frame's first bit starts: the first bit not direct), a write is **not taken**, no bit of it, and sets `FLAG.late` when it (a) turns an enable on (`tx` or `rx` 0 -> 1), or (b) changes `rule` or `n` while `tx` or `rx` is on after it (the two share `rule` and `n`).<br>Taken: (c) a write after which `tx` and `rx` are both off (`rule` and `n` are then unused, so stuffing can be turned off at any time), (d) the same value, any write inside a direct frame (it acts at the next frame, or from the clock `seg1` is cleared), the clock a frame's last word ends, and every write between frames | stuffing decisions are made at every bit start from the setting in force, so a change inside a frame would change the rule of the bits already on the line; `test_su_fast_stuf_refuse`, `test_su_fast_stuf_cex_replay`, `test_su_fast_stuf_in_frame`, `test_su_fast_rate_stuf_off` |
| `CTRL` switch from device to a master mode inside a word | the unit timer is loaded at the switch (`t_ini`); a switch to a clocked master mode with no external launch edge in that clock ends the device frame (the device select drops, `d_off`) and enables the clock pin at its idle level one clock later; a switch to table mode, a switch in the clock of an external launch edge, and whether the rest of the word and its FIFO entry are sent or dropped are not tested | property 4h, planted bug "t_ini dropped"; `test_device_to_master_in_word` |
| `CTRL` mode switch between clocked, table and external clock (en 1, mode not 3), other than device -> master | **not taken** when the unit is on and a word is loaded that does not end in this clock, or a bit starts in this clock (`on && ((act && !t_end) \|\| t_bit)`): no `CTRL` bit changes and `FLAG.late` is set.<br>Taken: the same mode with other bits, mode 3 or en 0 (the stop path), and a write in the clock a frame's last word ends (it applies from the next clock, when no word is loaded: the next frame is all in the new mode).<br>A soft reset in the same clock wins (CTRL 0, `late` 0); a line setting 15 write (host port) in the same clock does not clear the `late` this sets | the kind labels of the engine are not defined across such a switch; `test_su_fast_ctrl_mode_refuse`, `test_su_fast_ctrl_mode_boundary`, `test_su_fast_ctrl_mode_same_clock`, `test_su_fast_pair_enable` |

Each TX FIFO entry (two, 15 bits) keeps the kind, `CTRL.lanes`, `LEN.wlen` and `CTRL.lsb`
of the moment it was pushed (the data is stored in send order). \
A lane change, a turnaround
from driving to receiving or a change of word length therefore lands exactly between two
words, also in device mode where the other side's clock does not wait. \
The RX FIFO holds
sixteen entries (`` `define PE_SU_RXD `` in `src/pe_pblock.v`, the
one place the depth is set), each a word with up to 15 repeats; the TX FIFO holds two.

### Instructions

The SU needs a blocking push and pop, so `ld`/`st` alone do not fit: they wait for the SRAM port only, never for a unit, and
every address of the load/store space is taken (data memory, frame buffer; SpaceWire already
overlays frame bytes). Polling a status byte before each push costs three ticks per byte,
which is the bottleneck the SU removes. \
Two instruction forms are enough, both in the
opcode `0xF` space, with `ins[4] = 1` (`src/pe_core.v`;
`tools/peasm.py` takes `sel` as a number, a `.equ` name or a register name of the table
above, in any case):

| Instruction | Encoding | Operation |
|---|---|---|
| `pbread[.nb] rd,sel` | `1111 0ddd 0nS1 cccc` | rd = SU register `{S, cccc}`; a read of `RXD` pops, of `SYNC` waits |
| `pbwrite[.nb] sel,rs` | `1111 0sss 1nS1 cccc` | SU register `{S, cccc}` = rs; `TXD`, `TXO`, `RXW` push |

- `ins[7]` = write, as in `stx` and `dlyw`; `ins[6]` (`n`) = `.nb`; `ins[5]` (`S`) is bit 4
  of `sel`; `ins[4]` = 1 separates the SU from `ldx`/`stx` (`ins[4:3]` = 00) and
  `dlyr`/`dlyw` (`ins[4:3]` = 01); `ljmp`/`lcall` use `ins[11]` = 1.
- Flags: Z = 0 when the access completes (also the blocking form, like `txb`/`rxb`); the
  `.nb` form sets Z = 1 and does nothing when it would stall. \
  C is kept. \
  One tick when it
  does not stall.
- Only the owner hart reaches the SU. \
  For the other hart both forms do nothing: `pbread`
  writes 0, the `.nb` form sets Z = 1, the plain form keeps Z, and neither stalls.
- No existing word changes meaning: these words were no-ops before the unit was added (the 0xF allocation of
  [tickgen.md](tickgen.md#0xf-allocation)), and `test/check_asm_compat.py --rev 0346f7f`
  assembles every firmware file to the same words [measured: 145 files, 32,857 words].

## Operation

### Units and the fraction

All master-mode timing counts units. \
A unit is N + k/M clocks: unit u lasts
N + floor(u k / M) - floor((u - 1) k / M) clocks, u = 1, 2, ..., so every unit is N or N + 1
clocks, any w consecutive units contain floor(w k / M) or one more long units, and M units
take exactly M N + k clocks (a Bresenham accumulator; the carry is a one-clock extension of
the unit, so no adder follows the compare). k and M are 12 bits, enough for the audio
clocks exactly:

| Clock wanted | Half period, clocks | N + k/M | Measured over M units [measured, `test_fraction`] |
|---|---|---|---|
| I2S 48 kHz x 64 (BCLK 3.072 MHz) | 8.138 | 8 + 53/384 | 384 units = 3125 clocks, half periods 8 and 9 only, 799 checked = definition |
| I2S 44.1 kHz x 64 (BCLK 2.8224 MHz) | 8.858 | 8 + 1513/1764 | 1764 units = 15625 clocks, 3551 checked = definition |
| E1 2.048 Mbit/s (bit 24.414 clocks) | 12.207 | 12 + 53/256 | 256 units = 3125 clocks, 543 checked |
| DShot600 (bit 83.33 clocks = 8 units) | | 10 + 5/12 | T0H 31, T1H 62/63 clocks, mean bit 1666.7 ns [measured, `test_dshot600`] |
| USB low speed (bit 33.33 clocks = 2 units) | | 16 + 2/3 | edges 33/34 clocks apart [measured, `test_usb_nrzi_stuffing`] |

### Words

A TX entry is 1 to 8 bits on 1, 2 or 4 lanes. \
MSB first sends bit n-1 first and puts the
higher bit of each group on the higher lane (quad SPI: IO3..IO0 = bits 7..4, then 3..0); LSB
first sends bit 0 first, lane j = bit j of the group. \
The entry is converted to send order at
the push, so the engine only shifts one way. \
A receive-only entry (`RXW`) clocks `wdata + 1`
words of `wlen` bits with the data lanes released: one push for a 256-byte read burst.

The RX side assembles every received sample of a word that receives (`TXD`, `RXW`, not
`TXO`) into words of `rxlen` bits, right aligned, MSB or LSB first by `CTRL.lsb`. When the
stream ends (master idle, device deselected) a partial word is pushed with the bits it has.
A finished word reaches the RX FIFO three clocks after its last sample strobe (capture,
assembly, FIFO write); a full FIFO drops it and sets `over`.

### Clocked mode

A bit has two segments of one unit each. \
Segment 0 shows the data lanes (and moves the
clock pin for CPHA 1), segment 1 moves the clock pin; the clock pin rests at CPOL. That is
SPI mode 0 to 3 by `cpol`/`cpha`. \
SCK = 50 MHz / (2 (N + k/M)): 25 MHz at N = 1.

Samples are taken `smp` units after the start of segment 1, through a three-stage line that
carries, with each strobe, the tags of the bit it belongs to (receive or not, lane count,
recessive bit sent). A strobe delayed past its bit for round-trip compensation therefore
still lands in the right word and lane count. \
The window that read MISO right against an SPI
slave answering 4 ns after its edge, through the two-stage synchronizer [measured,
`test_spi_modes`]: `smp` 1 to 2 at N = 1 (25 MHz), 0 to 1 at N = 2, 3, 5 and 2 + 1/3, in all
four modes. \
In the chip the clock pin passes the pad register as well, one clock more, and the
window moves by one clock [measured, `test_su_chip_spi_master`]: `smp` 2 to 3 at N = 1, 1 to 2
at N = 2.

### Table mode

Segment s of a bit b lasts `Wbs` units and sets lane 0 by the code `LVL[b][s]`: low, high,
toggle or keep. \
With `lanes` = 1 the next pin carries the complement (a differential pair).

| Line code | Unit | W00, W01, W10, W11 | LVL codes (bit 0 seg 0, seg 1; bit 1 seg 0, seg 1) | Tested |
|---|---|---|---|---|
| WS2812B (0: 300/900 ns, 1: 700/600 ns) | 1 clock | 15, 45, 35, 30 | high, low; high, low | `test_ws2812` |
| DShot600 | 10 + 5/12 clocks | 3, 5, 6, 2 | high, low; high, low | `test_dshot600` |
| 1-Wire slots, open drain | 1 us (N = 50) | 60, 5, 6, 59 | low, high; low, high | `test_onewire` |
| CAN NRZ, sample point 76 % | 1 clock (2 Mbit/s) | 19, 6, 19, 6 | low, keep; high, keep | `test_can_stuffing` |
| NRZI (USB, HDLC option) | half a bit | 1, 1, 1, 1 | toggle, keep; keep, keep | `test_usb_nrzi_stuffing` |
| Manchester (IEEE 802.3) | half a bit | 1, 1, 1, 1 | high, low; low, high | not tested |
| BMC (S/PDIF, USB PD) | half a bit | 1, 1, 1, 1 | toggle, keep; toggle, toggle | not tested |

### External clock mode (device)

The clock pin is an input. \
CPHA 0 samples on the leading edge and shows the next bit on the
trailing edge; CPHA 1 shows the next bit on the leading edge and samples on the trailing
edge (the first bit is already out at select, so the first leading edge does not shift).
With `early` the next bit is shown at the sample edge itself,
which gives the master a whole period instead of half of one. \
With `sel_en` the select pin
(active low) frames transfers: deselected, the lanes are released and the bit counters
restart; at select the first bit of the first entry is shown at once. \
With or without `sel_en`, a device frame starts (`d_start`) in the first clock in which the select is active (without `sel_en`: the external clock mode is in effect) and the clock before held no write to the unit, so a run of writes delays the first bit. \
A word is loaded at a
launch edge when the previous one has ended, with its own lane count: a quad SPI device puts
its first data nibble out after the last dummy clock without any hart timing.

Delay from the master's edge to the data change: 48 to 58 ns in the standalone wrapper
(two synchronizer clocks plus the output flip-flop) [measured, `test_device_spi`]. \
The first
bit appears two to three clocks after the select edge in the same way, so the master must
leave about three clocks (60 ns) plus its setup time between select and its first sampling
edge (the bench left two half periods, 70 ns at 14.3 MHz).

Two rules for the select line. \
The host must hold it high for more than 40 ns between two
transfers; after a shorter pulse the first bit can be wrong ([erratum 3](errata.md#3-after-a-very-short-select-pulse-one-bit-can-be-wrong)).
And with CPHA 0, push the first word of a transfer after the line has gone high: the last edge of
the clock has already taken the next waiting word out of the FIFO, and the end of the transfer
drops it (`test_erratum_select.py` in [the evidence](../evidence/errata_8c316b21_20261227/summary.md)).

### Stuffing, NRZI, read-back

With `STUF.tx` and one lane, a stuff bit is inserted after n equal bits (rule 0, CAN:
the stuff bit starts the next run), after n ones (rule 1, USB, HDLC) or after n zeros (rule
2), also at the end of the stream. `STUF.rx` removes them on receive with the same rule and
sets `serr` for a wrong one; `SMP.nrzi` decodes NRZI first. \
Stuffing runs across entries and
restarts with each frame. \
A setting whose stuff bit meets the stuff condition again (for example
rule 0 with n 1: the complement starts a new run of one) is not supported: with it the
transmitter sends only stuff bits, and a clear ends it (`test_su_fast_stuf_self_retrigger`).
Transmit stuffing with `SLNK.pair_tx` (table mode) is set between frames: every known write
that would make the two hold together inside a frame (`STUF`, `SLNK`, `CTRL`) is refused and
sets `FLAG.late` (see "Other settings written while a frame is active"). \
Whether they hold
together is taken at each frame's first bit, from the settings before a write in that clock.
A frame in which they hold together without having held at its first bit sends no stuff bit
from then to its end (a stuff bit on the lane pair would change both lanes), keeps every
data bit in order, and sets `FLAG.late` at the first bit start of that state; a receiver with
destuffing then sees an unstuffed run where the rule expects a stuff bit. \
With the refusals
no write sequence reaches this state within 16 clocks from reset (su_fast BMC, every write
free); without them a SLNK write inside a frame reaches it (`test_su_fast_pst_latch`,
`test_su_fast_stuf_pair_suppress`).
`CLKC.rb` compares each sent recessive (1) bit with the line at
its strobe: a 0 sets `lost`, and with `rbstop` lane 0 stays recessive afterwards while the
SU keeps clocking and receiving (CAN arbitration).

### Flow control

`TXD`/`TXO`/`RXW` pushes stall while the TX FIFO is full, `RXD` pops while the RX FIFO is
empty, `SYNC` while anything is left. \
In master mode the engine starts when an entry is
there and stops at the end of a word when none is; with `CTRL.frame` that stop sets `under`
(the firmware clears `frame` after its last push). \
Idle data lanes keep the direction of the
last word: driven at `didle` after a driven word (and after reset), released after a
receive-only word, so a device still driving after a read burst is not driven against.

Receive budget (every firmware that pops the RX FIFO with `RXD` or `RXN`): the RX FIFO holds
sixteen entries, and only a word equal to the last one is merged into it
(`rpt`); different symbols are not compressed. \
So at the shortest spacing at which different
symbols can arrive without compression, the firmware must actually take an entry before the
FIFO is full, that is before the 17th push after an empty FIFO (the third with two entries):
the longest path from one pop to the next must be shorter than sixteen of the shortest
symbols, and an average pop rate is not enough. \
Count it per path, one
instruction a tick, including what is done after the pop for that entry (its repeats, the
transmit side, the checks, waits on shared resources). Example, SpaceWire at 10 Mbit/s: a
control character is 4 bits, 10 ticks, two are 20, so every path from one `RXN` to the next
must be at most 19 ticks (an earlier `firmware/spw_pb.pe` had 30 and lost the link at some phases: [spacewire.md](spacewire.md), Limits). \
A push in the clock
in which a pop frees the head is taken (`rspace = !rfull || rpop_e`); a run that passes only
at that boundary passes with no margin. \
The budget bounds the gap; a sustained stream is a
rate limit as well: the work per entry must be below the line time per symbol on average.
Changing `CTRL` lanes between pushes is the intended use; changing the mode, the stuffing or
the divider while words are queued is not supported (a mode switch while a word is loaded, and the
`STUF` writes of the table below, are not taken and set `FLAG.late`).

### Firmware sketches

The chip test `test/test_su_chip.py` has the full programs (SPI master, Quad SPI read, WS2812,
UART send and receive); the loop of the Quad SPI read:

```
    pbwrite CTRL,r_en1        ; one lane
    pbwrite TXO,r_6b          ; instruction
    pbwrite TXO,r_a2 ; pbwrite TXO,r_a1 ; pbwrite TXO,r_a0
    pbwrite TXO,r_ff          ; 8 dummy clocks
    pbwrite CTRL,r_en4        ; four lanes for the next pushes
    pbwrite RXW,r_nm1         ; n words, lanes released
loop:
    pbread r1,RXD            ; stalls until a byte is in
    st  r1,[r2]
    addi r2,1
    djnz r3,loop
    pbread r0,SYNC
    high CS
```

WS2812 frame: configure the table once, then `ld r1,[r2]; addi r2,1; pbwrite TXO,r1; djnz` per
byte (a byte is 9.6 us of line time, about 240 ticks, so the hart has time for other work).

## Compared with the RP2040 PIO

| | RP2040 PIO (datasheet) | SU |
|---|---|---|
| What runs per bit | a program: 1 instruction per clock from 32 shared words, side-set and delay fields | no program: registers and per-entry tags; the hart decides per word at 40 ns ticks |
| Shift registers | 32-bit OSR/ISR, autopull/autopush at a fixed threshold per state machine | entries of 1 to 8 bits, each with its own lane count, length, bit order and kind (full duplex, transmit only, receive only with a repeat count up to 256) |
| Clock divider | 16.8 fixed point (fraction in 1/256), the average is not exact for most audio rates | N + k/M with k, M of 12 bits, exact average (48 and 44.1 kHz x 64 checked to the clock), each unit N or N + 1 |
| Bit waveforms | written as instructions per protocol | a two-segment table per bit value with low/high/toggle/keep codes and lengths in units: WS2812, DShot, 1-Wire, NRZI, BMC, Manchester as data |
| Bit stuffing, NRZI | none in hardware | stuffing and destuffing with three rules (CAN, USB, HDLC), NRZI decode, stuff error flag |
| Read-back, arbitration | a program reads the pin | compare per sent recessive bit at its strobe, sticky `lost`, optional forced recessive |
| Sample point | where the program puts its `in` | `smp` units after segment 1, tagged strobes for round-trip compensation across word boundaries |
| Pad behaviour | side-set and pindirs can change output and direction in one cycle | the core's pad rule inside the unit: no pin changes both bits at one edge where the state in between would be low |
| Seam to the CPU | FIFOs, DMA, IRQ flags | blocking `pbwrite`/`pbread` with the stall/Z contract of `txb`/`rxb`, `SYNC` fence, the other hart's timing untouched |
| Number | 8 state machines | two: the full one in core 0 and a smaller copy (`ADV = 0`) in core 1 |

What PIO does that the SU does not: any sequence per bit (a program can mix waits, jumps and
pin moves), 32-bit words, DMA, eight engines. What the SU does differently: the timing of a
bit is a property of the unit, not of a program, so it is checked once for every program
(the formal properties below hold whatever the firmware does), and the firmware keeps the
protocol decisions at its exact tick timing (`twait`, late flag) while the unit moves bits at
clock resolution.

## Verification

### Tests (`test/test_su.py`, standalone wrapper `test/tb_su.v`)

Run from a private folder (results.xml and the dump are written there):

```sh
cp test/test_su.py test/tb_su.v test/Makefile.su <folder>; cd <folder>
make -f Makefile.su -B NODUMP=1 SU_SRC=<repo>/src [COCOTB_TEST_FILTER=<test>]
```

The wrapper has the chip's two-stage synchronizer and a pulled-up 8-pin bus. \
The test plays
the owner hart (one access per tick, a stalled access repeated in the next tick). \
Every pin
is recorded once per clock, so widths and phases are counted in clocks, and every test also
checks the pad rule on every pin at every edge. \
Expected values come from models written
from the protocol definitions, not from the RTL. \
Every test has a limit of 20 ms of simulated
time (each needs at most 2.1 ms), so a weakened RTL that makes a test wait forever fails it.
15 tests, 15 pass, 17.6 s [measured, the adopted variant, RTL md5 `5a7fcaac`; the original
`5baad777` passed the same 15 before the depth changes below]. `DEPTH` = 2 and `SMP_MAX` = 3 in
`test_su.py` follow the variant: `test_device_spi` pushes `DEPTH` bytes before CS and a hart
loop the others while the transfer runs, `test_onewire` samples a read slot at `smp` 3 (9 us
after the fall, point E of Maxim AN126 at standard speed; 13 us before), `test_fifo_flags`
fills `DEPTH` entries. \
Every measured value of the table is the same as with the original:

| Test | Model | Result [measured] |
|---|---|---|
| `test_spi_modes` | SPI slave from the mode definitions, MISO 4 ns after its edge | modes 0 to 3 at SCK 25, 12.5, 8.33, 5 MHz and 10.7 MHz (2 + 1/3): MOSI bytes right, SCK idles at CPOL, MOSI moves only at launch edges, MISO right for `smp` 1 to 2 (25 MHz) or 0 to 1 |
| `test_qspi_flash` | W25Q 32h and 6Bh (instruction and address on IO0, 8 dummy clocks, IO3..IO0) | 32 bytes written and read back at SCK 12.5 MHz, no SCK pause (every period 4 clocks) with a four-tick hart loop: 6.25 MB/s |
| `test_lanes_order_lengths` | the bit-order definition above, decoded at every SCK edge | 40 random entries (1/2/4 lanes, 1 to 8 bits) MSB and LSB first match; read-back on 1/2/4 lanes x 8, 1 x 5, 1 x 1, 2 x 6 |
| `test_fraction` | the unit definition | six cases, every half period = definition, every window of 2, 3, 5 units has floor or one more long units |
| `test_ws2812` | WS2812B-V5 windows (T0H 220-380 ns, T1H and T0L/T1L 580-1000 ns) | 72 bits right, widths exactly (15, 45) and (35, 30) clocks, no gap between bytes |
| `test_dshot600` | DShot frame (11-bit value, telemetry, 4-bit XOR CRC), 1 = 75 % high | three frames decoded with right CRC, mean bit 1666.7 ns |
| `test_can_stuffing` | ISO 11898-1 receiver (destuff, six equal = error), CRC-15 | five frames (DLC 0 to 8) at 2 Mbit/s: decoded, no stuff error, all edges on the 25-clock grid, the SU's read-back RX returns the destuffed frame |
| `test_can_arbitration` | a second node on the open-drain line with a lower identifier | `lost` at frame bit 10, the SU stops pulling the line, its RX carries the winner's bits; a dominant forced on a stuff bit sets `serr` |
| `test_usb_nrzi_stuffing` | USB 2.0 7.1.8, 7.1.9 (NRZI from J, remove the 0 after six 1s) | 80 bits with 7 stuff bits decoded; the SU's RX (NRZI + destuff) returns the 10 bytes |
| `test_device_spi` | SPI master with SCK not locked to the chip clock, 2 ns setup | modes 0 to 3: up to 7.14 MHz with standard launch, 14.29 MHz (CPHA 0) and 16.67 MHz (CPHA 1) with `early`; edge to MISO 48 to 58 ns |
| `test_device_qspi` | quad SPI host reading 6Bh | the unit answers with data the hart picks after the address: 6.25 MHz standard, 16.67 MHz (8.33 MB/s) with `early`, the hart's reaction modelled as four ticks |
| `test_onewire` | DS18B20 slot timing | CCh, BEh received by the slave, 50h 05h read back; low widths 60 us, 6 us, 30 us exactly |
| `test_fifo_flags` | the register map | stall into a full FIFO, `.nb` refused, `over` keeps the first sixteen words (of 18; the RX depth of `src/pe_pblock.v`), `under` only with `frame`, w1c, `SYNC` after the last word (68 clocks for 64 of line time), one `RXW` push = 20 words, flushes |
| `test_rx_depth_boundaries` | the RX FIFO depth | checked clock by clock against a shadow of the FIFO's own events: a push into the full FIFO in the clock of a pop (forced: words every 21 clocks, reads every 22 once full), both pointers wrap, the words read are the words taken; RX depth + 1 different words with no read keep the depth and set `over`, cleared by FLAG; CMD flush and the soft reset empty a FIFO with words left |
| `test_rx_count_read` | the count read | RX count 15, 16, 15 with the TX count 0, 1 and 2, at sel 23 and 16 to 18: read back exactly, 16 neither cut to 0 nor in the TX field |
| `test_rx_count_full_pushpop` | the count read at a full FIFO | with sixteen entries and the TX count held at 2, 1 and 0 (an `RXW` entry with TXD words behind it), a push into the full FIFO in the clock of an RXD pop (4 per TX count) with a count read in the slot before and after: every read equals the layout above for the RTL's counts of that clock, 16 read as 16 (0x60, 0x50, 0x40); with `rpt`, `RXN` gives repeats 5 while the count is 3 (2 after it); the old 4-bit read and an `RXN` that returns the occupancy both fail |
| `test_iss_su_count_read` (`test_iss_diff`) | the count read on the chip, in lockstep with the model | a hart program makes RX counts 0, 1, 15, 16 with TX counts 0, 1, 2, reads every count sel with `pbread` and stores to data memory; registers and the unit's flip-flops equal to the model every clock, the bytes the host reads back equal the model's and the layout above; the old 4-bit read in the RTL fails at the first read with 16 entries (model 0x40, RTL 0) |
| `test_rx_depth_compare` | two builds differing only in the RX depth (run with `COMPILE_ARGS=-DPE_SU_RXD=2` too) | twenty words each read at once: the same twenty on the default depth and on 2; twenty in one `RXW` burst: the first sixteen (depth 16) or two (depth 2), `over` set on both: the difference is the capacity only |
| `test_pad_rule` | the pad rule | 204 one-bit moves (25 staged ups, 18 staged downs), no violation, through enables, open drain, turnarounds, deselects, disable and clear mid-word |
| `test_reset_and_clear` | | nothing driven after reset and 60 random writes with `en` = 0 or mode 3; a clear mid-transfer releases every pin in one clock (output bit one later) and zeroes the registers |

### Controls (`test/controls_su.sh`)

Each control weakens one feature in a copy of `pe_pblock.v` and must make its test fail. \
19 of 19
caught [measured, the adopted variant]:

| Control | Weakened | Caught by |
|---|---|---|
| `frac_no_carry` | the fraction's carry never extends a unit | `test_fraction` |
| `frac_start_zero` | the accumulator starts at 0 (carries one unit late) | `test_fraction` |
| `stuff_n_minus_1` | stuff after n - 1 equal bits | `test_can_stuffing` |
| `destuff_keeps` | RX keeps stuff bits | `test_usb_nrzi_stuffing` |
| `nrzi_inverted` | RX NRZI decoding inverted | `test_usb_nrzi_stuffing` |
| `strobe_late` | sample one unit later than `smp` | `test_qspi_flash` |
| `lane_order` | MSB first on four lanes without the nibble swap | `test_lanes_order_lengths` |
| `cpha_ignored` | clock pin ignores CPHA | `test_spi_modes` |
| `table_len_swap` | segment 0 lengths of bit 0 and 1 swapped | `test_ws2812` |
| `rxonly_drives` | a receive-only word drives the lanes | `test_qspi_flash` |
| `device_launch` | device mode launches on the sample edge without `early` | `test_device_spi` |
| `arb_no_stop` | the SU keeps driving after a lost compare | `test_can_arbitration` |
| `no_overrun_flag` | a dropped RX word is not flagged | `test_fifo_flags` |
| `lsb_rx_place` | LSB-first RX bits not placed at their position | `test_lanes_order_lengths` |
| `pad_up_both`, `pad_down_both` | either half of the pad rule removed | `test_pad_rule` |
| `clear_keeps_ctrl` | clear leaves `CTRL` | `test_reset_and_clear` |
| `tx_never_full` | the two-entry TX FIFO is never full (a push overwrites) | `test_fifo_flags` |
| `stb_short` | the strobe line one stage short (`smp` 3 lost) | `test_onewire` |

### Mutation testing

The fourth mutation campaign ([mutation.md](mutation.md#fourth-campaign-the-shift-unit-src-333edc3a-mut6-su))
took every mutation candidate of `pe_pblock.v` on `src/` `333edc3a`, 1,508 mutants, against the
825 cases that pass on that RTL, `test_su` and `test_su_model` among them [measured]: 7
invalid, 1,367 killed (270 by timeout), 45 equivalent (all proven formally), 1 gap, 4
unreached, 84 undecided; raw 91.1 %, adjusted 93.9 %, both lower bounds. \
The 19 controls
above, written as mutants, were all killed by `test_su`. \
The survivors point at what no case
checks: the count of equal bits at its saturation value 15 (line 283) and the unit length
at a divider of 0 or 255 (line 623). \
Six equivalent mutants change only `ulen` (line 276),
which goes only to the output `dbg_ulen`; no module of `src/` and no test reads that output,
only the formal properties below.

### Formal (`formal/run_formal_su.sh`, `formal/pe_su_props.sv`)

Every input is free (hart port, pins, clear, reset after the first clock), except that the hart writes sel 0 to 23 only (`pe_su_props.sv`: `if (wr) assume (sel < 5'd24)`; with HM_PROPS also 29 and 30), and `rx_on` = 1, `fr_drop` = 0, the symbol layer inputs = 0 (see [Reach of the formal properties](#reach-of-the-formal-properties-audit-2026-11-26)). \
Properties:

1. The unit is on exactly when `CTRL`, rebuilt in the wrapper from the hart's writes, says
   `en` and mode != 3. \
   No pin is driven after reset until then, no enable one clock after it
   is off, no output bit two clocks after.
2. Pad rule: no pin changes its enable and output bits at one edge, except (0, 1) -> (1, 0).
3. FIFOs: counts in range, no pop from empty, no push into full; one freely chosen entry of
   each FIFO is followed and leaves with its value after exactly the entries ahead of it
   (so no word is lost or reordered while the FIFO does not overflow); a finished RX word is
   either stored or recorded in `over`.
4. A unit lasts exactly the length loaded at its start, which is N or N + 1 clocks (N when
   the fraction is off).
5. (bounded) With rule 0 no n + 1 equal bits are shown, with rule 1 no n + 1 ones, under the
   assumptions that `STUF` is written only between frames, one lane, master modes.

Results are in [Formal results](#formal-results).

### Reach of the formal properties (audit 2026-11-26)

Every `assert` of the Protocol Block harnesses was turned into a `cover` of its condition
(`$JS/FORMAL_AUDIT_20261126/`, outside the repository: `to_cover.py`, `run_cover.sh`, the cover
logs): all 129 conditions of `pe_su_props.sv` (five configurations), `pe_su_line_props.sv`,
`pe_su_pin_props.sv`, `pe_sym_props.sv`, `pe_frule_props.sv` (two) and `pe_pulse_props.sv` are
reached in a configuration that compiles them [measured]. \
The two `pdbl` properties are in `formal/pe_su_pdbl_props.sv`
(535cab7e), which reaches the flag by a cover (`pe_su_props.sv` has no `SLNK` write).

`SU_ALL` does not include the cases with `SLNK` on (sel 24 and up are not written there); `pe_su_line_props.sv` and `pe_su_pin_props.sv` let the
hart write every sel, but no property of theirs is about `SLNK`.

What no harness asserts, and what covers it instead:

| Function | Formal harness that can turn it on | Property about it | Covered by |
|---|---|---|---|
| G5 edge timing (`EDGE`, page 1) | su_line, su_pins | none (they assert line mode L3 to L6 and glitch-free pins with it on) | `test_su_edge`, `test_su_rxs`, `test_su_usb_rx`, `test_su_linemode` |
| G12 lane pair receive and symbol link (`SLNK`, page 2) | su_line, su_pins (symbol inputs held at 0) | none, except `pdbl` (`pe_su_pdbl_props.sv`) | `test_su_pair`, `test_su_sym`, `test_su_g6`, `test_su_line`, board bundle 3b |
| direct shift (`SLNK` bit 5 `seg1`): bits one clock, no gap, stuff and kind rules, pad rule, data after a raw entry one clock again | su_fast (`seg1` reachable; su and su_hm assert `seg1` 0) | `pe_su_fast_props.sv` F1, F1c (QUIET_SETTINGS), F2, F3 (no write assumption), F6 (TRACK: a followed entry's bits in order after exactly the bits ahead of it, the FIFO order of su with `seg1` 1); BMC depth 16 (F6: 24), no k-induction yet | `test_su_fast` |
| `dmis` (`SLNK` bit 6) | su_fast | none (formal none) | `test_su_fast_kind_miss` |
| raw `TAIL`, `TAIL2` in a direct line-mode frame (2 clocks a unit, no gap) | none (the su_fast harness holds the line-mode inputs at 0) | none (formal none) | `test_su_fast_tail` |
| one-bit entries at one a clock (`sym_tx`, a full FIFO popped in the clock takes the bit) | su_fast (`sl_v` free) | F1 only for a gap with two entries waiting (no value check) | `test_su_fast_sym1` |
| clock pin in direct mode (no edge) and LMOD `ckfr` as TX_EN | none | none (formal none) | `test_su_lmod_tx100` |
| `seg1` written inside a frame (cleared: the rest at two clocks a bit; set: from the next frame) and with `STUF` | none (QUIET_SETTINGS forbids writes inside a frame) | none (formal none) | `test_su_fast_seg1_off_in_frame`, `test_su_fast_seg1_off_with_stuf`, `test_su_fast_seg1_on_in_frame` |
| quiet watch on a lane pair and the start pattern (`SPMH`, `QIET`, page 3) | su_line, su_pins | none | `test_su_g6`, `test_su_rxs`, `test_su_linemode` |
| receive gate (`rx_on`) | su_rxgate (`rx_on` free) | `pe_su_rxgate_props.sv`: with `rx_on` = 0 a line-mode byte does not move the RX length; cover reaches a line-mode byte with `rx_on` = 0 | `test_su_usb_rx`, `test_su_linemode` |
| Frame-rule drop into the RX FIFO (`fr_drop`) | su_rxgate (`fr_drop` free) | `pe_su_rxgate_props.sv`: with `fr_drop` no word is pushed, the RX length holds and `rqc` does not grow; cover reaches a push attempt with `fr_drop` (`pe_frule` alone: `pe_frule_props.sv`) | `test_su_edge`, `test_su_usb_rx` |
| RXN batch read (page 2 sel 29 to 31) | su_rxn (every hart input and page free) | `pe_su_rxn_props.sv`: a shadow count of the accepted words (push, merge, RXD 1, RXN 1 + repeats, flush, clear) equals the copies held, RXN returns the head's repeats, SNAP holds the head it took; covers reach an RXN with a merge and one of 15 repeats.<br>The random generators write sel 0 to 15 only, so RXN is covered by these properties and the directed tests, not by the random lockstep | `test_rxn_batch_pop`, `test_rxn_while_receiving` (reference queue) |

The symbol layer `pe_sym` and the frame rules `pe_frule` alone are covered by their own harnesses
(15 and 12 properties).

## Area and timing

The standalone unit, hierarchical synthesis with the system Yosys 0.9 and the IHP typical
liberty (`synth`, `dfflibmap`, `abc -liberty`, `stat -liberty`, top `pe_pblock`; the script
`syn_hier.sh` of the MBIST work with the top changed) [measured]:

| Variant | Cell area | Flip-flops | Change | Measured protocol rate it loses |
|---|---|---|---|---|
| original (`5baad777`) | 44,182 um^2 | 433 | | |
| 8-bit fraction (k, M of 8 bits, no `DIVH`) | 42,263 um^2 | 417 | -4.3 % | I2S 48 and 44.1 kHz x 64 (M = 384, 1,764) and E1 (M = 256) exact on average |
| no table mode (W, LVL and the segment counter gone) | 38,935 um^2 | 383 | -11.9 % | WS2812, DShot600, 1-Wire, CAN 2 Mbit/s with stuffing and arbitration, USB NRZI |
| two entries per FIFO | 39,880 um^2 | 381 | -9.7 % | none |
| three strobe stages (`smp` 0 to 3) | 42,401 um^2 | 413 | -4.0 % | none (1-Wire read slots at 9 us instead of 13 us, AN126's point) |
| **two entries per FIFO and three strobe stages (adopted)** | **38,306 um^2** | **361** | **-13.3 %** | none: the 15 standalone tests give the same measured values |

The original measured 44,358 um^2 in an earlier run with the same RTL; the 0.4 % to the
44,182 here is the run, not the RTL. \
The 8-bit fraction and the table-free variants are
estimates built only for the area (their registers made constants, `src/` never had them);
they were not adopted because they lose measured rates of [Protocols and speeds](#protocols-and-speeds).
Without the two FIFO entries a four-lane read at 12.5 MHz still runs without a pause with the
four-instruction loop (the hart takes a byte every 8 clocks, the rate the line brings them),
and device mode keeps its rates with the hart pushing while the master clocks.

In the chip, hierarchical synthesis of the whole design with the same script for the chip without the unit (`0346f7f`) and with it (system Yosys 0.9, IHP typ, hierarchy kept, the five SRAM macros as
black boxes) [measured]:

| | Without the unit (`0346f7f`) | With the unit | Change |
|---|---|---|---|
| Cell area | 408,816.6 um^2 | 449,042.6 um^2 | +40,226.0 um^2 (+9.84 %) |
| Flip-flops | 3,470 | 3,832 | +362 |
| Cells | 26,021 | 28,776 | +2,755 |

By module: `pe_pblock` 38,361.1 um^2 with 361 flip-flops (the unused `cst` goes), `pe_core` +747.7
um^2 per instance (the decode; core 1 has it too, with its unit ports tied off), `pe_hostif`
+130.7 um^2 (`SU_OWN`, one flip-flop), the top level +324.8 um^2; modules that did not change
move by up to 491.5 um^2 between the two runs (ABC). \
Flat synthesis in the LibreLane container
(the `sta_flat.sh` script of the delay line work, `PE_DLY_CELLS` not set, the same for both):
358,176.9 to 396,940.2 um^2 (+38,763.3). \
On the ratio of the original unit (44,358
um^2 for about 3.7 percentage points of utilization) the increase is about 3.4 points
[calculated; no hardening run].

Slow corner (1.08 V, 125 C), no wiring, OpenSTA on that flat netlist (20 ns clock, 0.25 ns
uncertainty, 4 ns input and output delay) [measured]:

| Path | Without the unit (`0346f7f`) | With the unit |
|---|---|---|
| Worst rising-edge register to register: core 1's slot flip-flop to its CRC register (not through the unit) | 11.541 ns, slack 8.015 ns | 11.771 ns, slack 7.786 ns |
| Worst path through a net of the unit (`u_pblock.act` to the pin flip-flop `su_oe[7]`, inside the unit) | | 4.641 ns, slack 14.912 ns |
| Worst setup in the clock group (a falling-edge flip-flop to `uo_out[6]`, half a clock) | slack 4.784 ns | slack 4.820 ns |
| Reset recovery (`rst_s` to every reset pin with no buffer tree in this flow) | -82.448 ns, 3,184 endpoints | -92.832 ns, 3,545 endpoints (+361: the unit's flip-flops) |

The unit's paths stay far from the period; the recovery numbers say only that this flow
builds no reset buffer tree (the hardening flow does), and grow with the number of
flip-flops. \
The standalone original measured 4.19 ns for its worst register-to-register path
in its own flat run.

## Frame rules (sub-unit `pe_frule`, G10)

`src/pe_frule.v` judges received frames by settings only: four rule
lines that compare the bytes at a position with set values, and one lane rule that waits for a
lane pattern held for n samples. \
It does the work of the fixed checks of a dedicated receiver (a
destination of six bytes equal to the own address or all ones; dropping a frame whose first
byte has one value; a line state held long enough) with one form that has no frame format in
it. \
It sits in page 2 of the indirect window (`XIDX[7:6]` = 1) and serves the Protocol Block of
core 0 (`u_frule` in `src/project.v`).

Ports: the common sub-module ones (`clk`, `rst_n`, `clear`, `x_we`, `x_addr[5:0]`, `x_wd`,
`x_rd` combinational) and `rb_v`, `rb_d[7:0]`, `rb_idx[10:0]` (a received byte, its
position), `rf_start`, `rf_end` (one clock each), `ln_v`, `ln[1:0]` (a lane sample) in;
`f_drop`, `f_hit[3:0]`, `f_rearm`, `f_ln_ev` out.

### x_addr map

| `x_addr` | Name | Fields (bit 7 first) | Reset | After `clear` |
|---|---|---|---|---|
| 0x00 to 0x07 | `VAL0` to `VAL7` | compare value of pool slot s | 0 | kept |
| 0x08 to 0x0F | `MSK0` to `MSK7` | compare mask of slot s, 1 = the bit is compared | 0 | kept |
| 0x10 + 4r | `POSr` | `0 x2`, `pos[5:0]`: position of the first byte of line r (0 to 63) | 0 | kept |
| 0x11 + 4r | `BASr` | `0 x5`, `base[2:0]`: slot of the line's first byte; byte j of the line uses slot (base + j) mod 8 | 0 | kept |
| 0x12 + 4r | `CFGr` | `neg` (fire on no match), `report` (f_hit[r]), `rearm` (f_rearm at rf_end), `drop` (f_drop), `ones` (all ones also matches), `len[2:0]` (bytes compared, 1 to 7; 0 = line off) | 0 | `len` = 0, the rest kept |
| 0x13 + 4r | | reads 0 | | |
| 0x20 | `LPAT` | `0`, `report` (f_ln_ev), `rearm`, `drop`, `value[1:0]`, `mask[1:0]` (lane 1, lane 0) | 0 | kept |
| 0x21 | `LRUN` | `n`: samples in a row, 1 to 255; 0 = lane rule off | 0 | 0 |
| 0x22 to 0x3F | | read 0 | | |

Why this layout (area): the compare bytes are a pool of eight slots that the four lines share
through `BASr`, not six bytes per line. \
Per-line storage would need 4 x 6 x 16 = 384 flip-flops
for values and masks; the pool needs 128, about 12,500 µm² less [estimate: 256 flip-flops at
49 µm², the `dfrbpq_1` of the measurement below]. Eight slots hold one six-byte first-n-bytes
filter and two one-byte rules, or four two-byte rules, and two lines may read the same slots
at different positions (the same value at two places). \
The comparison is done once per slot
(eight comparators of the byte at hand), and each line only picks the result of its slot
(an 8:1 choice of two bits), instead of an 8:1 choice of a 16-bit value and mask per line.
`clear` writes 0 only to the enables (`len`, `LRUN`): every rule is then off, as after reset,
and the other bytes, which no rule reads while it is off, need no clear gate. \
Positions are
6 bits (the frame buffer stores 64 bytes); the 3-bit `len` field allows 7 (1 to 6 are needed, 7 costs nothing). \
The action bits sit at the same places in `CFGr` and `LPAT` ([6:4]).

### Behaviour

- Line r (on when `len` != 0) compares the bytes at positions `pos` .. \
  `pos + len - 1` with
  slots `base` .. \
  `base + len - 1` under the masks. \
  It matches when all `len` bytes arrived and
  each equals its value, or, with `ones`, each has all its masked bits at 1 (the whole run, not
  a mix). It fires on a match, or with `neg` when it does not match, which includes a frame that
  ended before the line's last byte. \
  A firing line with `drop` holds `f_drop` from the clock
  after its last byte (or in the `rf_end` clock when it fires only there) through the `rf_end`
  clock; with `rearm` it gives `f_rearm` in the `rf_end` clock; with `report` it sets
  `f_hit[r]` at `rf_end`. \
  `f_hit` holds until the next `rf_end` (and `clear`).
- In the chip (pe_pblock, emode 2) a rearm ends the frame one clock after `f_rearm` (a flip-flop,
  `fr_rq`): `rf_end` is the unit's frame end and the rules give `f_rearm` in their `rf_end` clock,
  so a same-clock use would be a combinational loop (`tools/loop_check.py` checks the top for
  loops without hardening).
- A first-n-bytes filter (own value or all ones, else drop and hunt for the next frame) is one
  line: `len` n, `ones`, `neg`, `drop`, `rearm`. \
  Dropping frames that start with a value
  without a report is `len` 1, `rearm` (and `drop`, to keep the buffer).
- Lane rule (on when `LRUN` != 0): an `ln_v` sample with `(ln & mask) == (value & mask)`
  counts, any other `ln_v` sample restarts the count; the n-th counting sample in a row is the
  event, once per run: `report` gives `f_ln_ev` and `rearm` gives `f_rearm`, both in that
  clock, `drop` raises `f_drop` from the next clock to the next `rf_end` or `rf_start`. \
  A
  write of `LPAT` or `LRUN` restarts the count.
- Frame edges: a byte in an `rf_end` clock belongs to the ending frame; `rf_start` in that
  clock starts the next frame empty; a byte in an `rf_start` clock alone is the new frame's.
  `rf_start` without a preceding `rf_end` (a frame given up) restarts the lines.
- Settings are meant to be written between frames; a write during a frame takes effect at
  once.

For `pe_pblock` (connection): `f_drop` is meant to gate the buffer write of the byte in the
same clock (it is a register except for the `rf_end` clock part); `f_rearm` and `f_drop` are
valid in the `rf_end` clock, so the end decision can be taken there; `f_hit` is a register,
valid from the clock after `rf_end`.

### Area, tests, formal

- Area (2026-11-25, `tools/area/area1.sh pe_frule src/pe_frule.v`, IHP sg13cmos5l typ):
  24,522 µm², 236 flip-flops (11,600 µm²: settings 211, run state 25).
- Tests: `make -f Makefile.frule -B` from a private copy of `test/` (cocotb, `test/tb_pe_frule.v`):
  16 tests, against values worked out by hand and, in `test_random_frames`, 300 random frames
  against a model written from this section. \
  Eight planted bugs, each run once (copies not
  kept): `<` to `<=` in the window test, all-ones without the mask, the lane event one sample
  late, no slot offset, no restart at `rf_start`, no end part in `f_drop`, no count restart at
  a write, `clear` that leaves `len`: every one fails at least one test.
- Formal: `formal/run_formal_frule.sh` (`formal/pe_frule_props.sv`): properties 1 to 5 by PDR
  (unbounded) and BMC depth 20, property 6 (lane n boundary) by BMC depth 20, eight planted
  bugs.

## Limits

- The RX FIFO has sixteen entries and merges only equal words: a firmware that
  pops it must take an entry within the time of sixteen of the shortest different symbols after
  the last pop, on every path, and keep its average work per entry below the symbol time for a
  sustained stream; a deeper FIFO only delays the first overflow of a stream it cannot keep up
  with (Flow control, Receive budget). \
  Line mode receive into the frame buffer
  (`rxarm`/`rxwait`, used by `usb_fs_pb.pe`, `eth_pb.pe`, `rmii_pb.pe`) does not use the RX
  FIFO for its bytes.
- The RXN tail bit count (LMOD `rtail`) is one register, not one per RX FIFO entry: a tail word
  read after the next frame's tail word was pushed shows the newer count. \
  The firmware reads each
  tail word before the next frame ends (`test_su_rxn_tail_reg`).
- One full unit, in core 0, which its two harts share through the host's choice of owner;
  harts 2 and 3 have the smaller copy of core 1 (next item).
- The second Protocol Block, in core 1 (`u_pblock1`), is built with
  `ADV = 0`: the G4 functions only (no edge timing, no page 1 or 2: `LEN` bits 7 and 3 read 0
  and their writes are ignored, sel 24 to 28 are always the immediate table and `LCFG`, STAT
  bit 0 and FLAG bits 5 and 6 read 0). The shared sub-modules (pulse, frame rules, symbol
  layer) serve the core 0 Protocol Block only. Two Protocol Blocks can still run two different
  protocols at once.
- The pins toggle at up to 25 MHz (SCK at N = 1). \
  Whether the Tiny Tapeout mux and pads pass
  that is not checked.
- No clock recovery in the master modes: they do not resynchronise on the bus's edges. \
  On the
  receive side, edge-resynchronized sampling (EDGE emode 3, below) exists (G5-b); without it a
  receiver of an asynchronous stream (CAN from other nodes, USB, UART at high rates) works
  only in read-back of its own frame or from a frame start that the hart catches (the UART
  receive of `test_su_chip_uart`: the hart waits for the start bit, then pushes one `RXW`).
- Device mode is two to three clocks from the master's edge to the data change in the
  standalone wrapper (unit level, `test_device_spi` above: 48 to 58 ns). \
  At the chip pins the
  two synchronizer clocks of `project.v`, the retiming clock of `21645a1d` (`su_pin_s`,
  `su_pin_m`, `su_pin_fs`, added for the slow-corner setup of the half-clock `pins_fs` path)
  and the output stages come in front: 82 to 100 ns at 50 MHz, the largest value seen in the
  top-level simulation of `fpga/zcu104_demo/su_spi_slave` (2026-11-30), not a bound over
  corners (62 to 80 ns before `21645a1d`). \
  The usable time between the device's edge and the
  master's sample must cover the chip delay, the board delay out and back, the master's setup
  and a margin; with `early` and a mode 3 master sampling one period later with 5 ns setup this
  is a period of at least 105 ns plus the board delay (other modes not covered). \
  On board 1
  (MISO through a 220 ohm resistor) a G474 master read MISO one period late at 9 MHz (0 of 10)
  and right at 4.5 MHz (5 of 5, then 10 of 10), the rate checked as wired now; the 9 MHz board run of
  2026-11-22 was before `21645a1d` and on direct wiring. \
  18 MHz (55.6 ns) does not work;
  MDIO's 0 to 30 ns PHY output time is still not met.
- Stuffing and destuffing work on one lane. \
  Lengths that are not a multiple of the lane count
  send padding in the last group.
- The table has two segments per bit value. \
  Parallel WS2812 strings (one string per lane,
  common timing) need a three-segment form and are not supported.
- CAN FD's fixed stuff bits in the CRC field and the stuff count are not supported; its
  CRC-17/21 needs a wider CRC than the hart's 16 bits (`RTL_NEXT.md` 2.9).
- Configuration changes other than `CTRL.lanes`/`LEN` between pushes take effect at once,
  also on queued words. \
  A change of `SU_OWN` hands the new owner whatever the unit holds, except the page: in the clock the owner changes, `LEN` bit 7 goes back to 0 (G5), so the new owner's sel 24..28 reach page 0 until it sets the page itself.
- Two FIFO entries: a firmware loop that cannot take a received byte every byte time of the
  line loses words on receive-only bursts (`over`); the four-instruction loop keeps up at
  four lanes and 12.5 MHz, a longer loop needs a slower SCK. \
  Sample delays beyond 3 units
  are gone (the read slot of 1-Wire is sampled at 9 us).
- Not run: the gate level and the delay lines in front of the unit's pins (enabled lines).
- On the FPGA board as SPI master, mode 3, at 12.5 MHz against an STM32G474 (bit
  `f6e7c3de`, [overview](overview.md#spi-the-shift-unit-against-an-stm32g474-at-125-mhz)),
  also for 24 hours at SMP 1: MISO right in 1,589,690 of 1,589,702 transfers, the 12 wrong
  all within 190 s, each the G474's reply shifted by whole bits (1 to 8), as from a slave without NSS that counted extra SCK edges; in a 30-minute rerun an extra SCK edge between transfers, on the line the chip releases, shifted one transfer by one bit on a slave without NSS and was ignored by a slave with NSS ([analysis](../evidence/board_spi24h_analysis_0eeefc8d_20261123)); that this was the cause of the 24-hour errors is not confirmed; MOSI right in 1,508,596 of the 1,508,599 lines
  the G474 printed, with no lines recorded for 4,410 s
  ([evidence](../evidence/board_su_spi_weekend_f6e7c3de_20261120)). \
  The window of right
  sample delays moves with SCK: SMP 0 and 1 at 6.25 MHz, 1 and 2 at 12.5 MHz, only 3 at
  25 MHz, which leaves 25 MHz no margin. \
  With the chip's CS on the G474's hardware NSS
  (2026-11-21): MISO right 20 of 20 with CS low, `ff` 10 of 10 with CS held high, and the
  G474 took no byte without CS
  ([evidence](../evidence/board_su_spi_nss_f6e7c3de_20261121)). \
  As SPI device, mode 3 with
  `early`, against the G474 as master (2026-11-22, bit `0eeefc8d`): at 9 MHz both directions
  right in 260 of 260 transfers with the G474's pins at medium speed (MOSI 59 and MISO 57 of
  60 at very high speed); at 18 MHz and without `early` MISO one bit late as in simulation,
  and MOSI wrong too, which a model of crosstalk from MISO onto SCK reproduces
  ([evidence](../evidence/board_su_spi_device_0eeefc8d_20261122)). \
  Table mode, stuffing and the other protocols of this page ran
  in simulation only.

<a id="in-the-chip-int7"></a>

## In the chip

How the units are wired into the chip, and what verifies that:

| Item | In the chip |
|---|---|
| Place | two units: `u_pblock` in `src/project.v`, belonging to core 0 (ADV 1), and `u_pblock1`, belonging to core 1 (ADV 0, [Second Protocol Block](#second-protocol-block-core-1-adv-0)) |
| Owner | host command `0x46 SU_OWN`: bit 0 = the owner of core 0's unit (0 hart 0, after reset; 1 hart 1), bit 1 = the owner of core 1's unit (0 hart 2, after reset; 1 hart 3); the other bits are ignored.<br>Taken at once; a unit keeps what it holds, so the host sets the bit while that core is stopped.<br>A soft reset keeps it.<br>No hart can change it |
| Core | `pe_core` decodes `pbread`/`pbwrite` (`0xF`, `ins[11]` = 0, `ins[4]` = 1, after the `ldx`/`stx` and delay line/tick generator groups) and drives `su_wr`/`su_rd`/`su_sel` only in its owner's `exec`; the data of `pbwrite` is `rd` (`dm_wdata`); a stall holds the PC like `txb`, `.nb` sets Z; `su_rdata` is one more source of the register write |
| Pins | the unit's pin flip-flops join the wired AND of core 0's pad registers through its `peer_low`, `peer_high`, `peer_oe` inputs (with core 1's drives): low = `su_oe & ~su_out`, high = `su_oe & su_out`.<br>The pad register adds one clock to every unit edge (widths and phases unchanged).<br>A release-to-high move of the unit (output first, then enable, inside the unit) reaches the wired AND only with the enable, so the pad register stages it again: output first, enable one clock later.<br>No pad changes both bits at one edge [measured, every `test_su_chip` test, below] |
| Synchronizer | `pins_in` = `pins_s`, `pins_pre` = `pins_m` of `project.v` |
| Delay lines | P0 to P3 pass them after the pad registers, so the unit's edges there get the taps of the hart edges; bypassed in every test here (the lines are off after reset) |
| Data | through the owner hart: `ld`/`ldx` then `pbwrite`, `pbread` then `st`/`stx`; four instructions per byte keep a four-lane 12.5 MHz read without a pause [measured, `test_su_chip_qspi_flash`] |
| Soft reset | `clear` = the chip's soft reset: registers 0, FIFOs empty, pins released.<br>At the pads the enable drops at the edge that ends the soft reset clock, the output bit is 0 there or one clock later [measured: P2 (enable, output) = (1, 0) before and in the reset clock, (0, 0) after].<br>The same holds for lanes the pulse sub-module drives: its drive request is taken only while the unit is on (`CTRL.en`, mode not off) and not in the reset clock, so a pulse set up with the unit off drives no pin (`test_su_edge_pulse_soft_reset`, `test_su_edge_pulse_unit_off`; por k-induction counterexamples of 85e8a8c3 and f68dbbba) |
| SRAM self test | no hart executes during MBIST, so no `pbread`/`pbwrite`; the unit itself goes on with what it holds and its pins keep moving [measured: 10,114 clocks of the self test of macro 0, 2,621 SCK edges in them, the unit's registers unchanged].<br>A host that wants the pins quiet during a test has the owner stop the unit first, or soft resets |

In the chip the device mode's responses come one clock (20 ns) later than in the standalone
wrapper [calculated: about 6.25 MHz standard and 12.5 MHz `early` instead of the measured
7.14 and 14.29 MHz]. Simulated in the chip against a master in mode 3, SCK not locked to the
chip clock: the next bit 62 to 80 ns after the sample edge, both directions right at 9 MHz
with `early`, MISO one bit late at 18 MHz [measured, `fpga/zcu104_demo/su_spi_slave`]; on the
FPGA board 9 MHz with `early` right 260 of 260 times ([evidence](../evidence/board_su_spi_device_0eeefc8d_20261122)).
The submitted RTL met the SPI unit of the same microcontroller on 2026-12-26, with 220 Ohm in the lines:
modes 0 to 3 with `early`, right in 960 transfers at 1.125 and 2.25 MHz, each closed by a CRC-8 that
the unit checked in hardware ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)). \
At 4.5 MHz, in a run before the registration, modes 0 and 3 were
right, and in modes 1 and 2 the microcontroller read 8 of 60 answers wrong. \
As controller the Protocol Block sent 8,000 transfers
of 16 bytes in modes 2 and 3 at 500 kHz and 1 MHz to the serial unit of that microcontroller, and
every byte was right in both directions. \
With a clock that rests low (modes 0 and 1) this bench cannot
tell: our board script reloads the chip between two transfers, and the released clock line then rises.

### Chip tests (`test/test_su_chip.py`)

Firmware on the harts reaches the unit with `pbread`/`pbwrite` only; the other side of each protocol
is a model already in `test/` (`SpiSlave`, `QspiFlash` of `test_su.py`, `Ws2812Line` of
`test_ws2812.py`, the UART line model of `test_uart.py`). Every test also watches the pads at
every edge for the pad rule and for zero-width pulses. \
7 tests, 7 pass [measured, the first RTL with the unit, 119 s]:

| Test | What | Result [measured] |
|---|---|---|
| `test_su_chip_spi_master` | modes 0 to 3, SCK 12.5 MHz (N = 2) and 25 MHz (N = 1), `smp` 0 to 3, 8 bytes each, MISO 4 ns after the slave's edge | MOSI right in all 32 runs; MISO right for `smp` 1 to 2 at 12.5 MHz and 2 to 3 at 25 MHz in every mode; every SCK half period 2 (1) clocks: no pause between bytes with the loop "push byte i + 2, pop byte i" |
| `test_su_chip_qspi_flash` | W25Q 6Bh, address `0x000043`, 32 bytes, SCK 12.5 MHz, loop `pbread`, `st`, `addi`, `djnz` | bytes right for `smp` 1 to 2; every SCK period 4 clocks (40 one-lane periods, then 64 four-lane ones in 252 clocks: 6.25 MB/s), `FLAG` 0 (no overrun) |
| `test_su_chip_ws2812` | table mode, 3 LEDs (9 bytes) from data memory, `CTRL.frame` on until the last push | 72 bits decode with WS2812B-V5 windows, high/low exactly 300/900 and 700/600 ns, `FLAG` 0 (no underrun: no gap) |
| `test_su_chip_uart` | 8N1 at 921,600 bit/s (half bit 27 + 73/576 clocks): 8 bytes sent as two five-bit entries each, 8 frames received back to back with one `RXW` push per frame after `waitp` on the start bit | sent bytes decode, every edge within 15.5 ns of the frame's ideal grid; received bytes right |
| `test_su_chip_wired_and` | the unit (owner hart 0) and hart 1 on P0 | unit low and hart high: low; unit high and hart low: low; unit high alone: high |
| `test_su_chip_owner` | every form on the owner and on the other hart, owner 0 then 1 of core 0's unit, then owner 2 then 3 of core 1's unit | owner: `pbread` reads 7, `.nb` push into the full FIFO and `.nb` pop from the empty one refused with Z = 1 and nothing changed, counts read `0x20`; core 1's unit stays at reset while core 0 runs, core 0's unit keeps what its owner left while core 1 runs; other hart: `pbread` gives 0, `.nb` sets Z, blocking pushes do not stall, the unit's registers stay as the owner left them |
| `test_su_chip_reset_mbist` | a burst of `RXW` words (SCK on P2) owned by hart 1; harts stopped, MBIST of macro 0; soft reset | unit kept running through the self test (above); soft reset clears it and releases P2 (above), owner kept |

The bench's bus expression (`test/tb.v`) has a static hazard when a pad drops its enable with
output 1 while the bench drives the same line high: the line shows two edges at one time
although it is high before and after. \
The RTL before the unit shows it with harts alone (harts drive P0,
P2, P3 high, the bench P2, a soft reset: one such pulse on P2 per reset, on `0346f7f` and with the unit alike). `test_su_chip` counts these as bench hazards, not failures (14 in the
SPI test, at the soft resets between runs with CPOL 1), and fails on any other pulse.

### Reference model and lockstep

`tools/su_model.py` models every flip-flop of `pe_pblock.v` under its own name, clock exact.
`test/test_su_model.py` runs it against the RTL in the standalone wrapper with random accesses,
pins and soft resets, comparing every flip-flop after every edge and `stall`/`rdata` before
it [measured: 60,000 clocks equal, with words in every mode, table mode, external clock,
receive-only words, flags and clears reached]. The ISS (`tools/peiss`) steps the unit of each
core (`tools/su_model.py`, core 1's with `adv=False`): `pbread`/`pbwrite` (`isa.py`, rows of group `su`),
the owner (`Machine.su_owner`: `SU_OWN` bit 0 for core 0, bit 1 for core 1), both units' pin
flip-flops in the pads' wired AND, a soft reset clearing them. \
`tools/peiss/gen.py su=True`
adds configurations, pushes, pops, `SYNC`, flushes and bursts of pushes to the random programs
(the unit drives only chip pins; with `su=False` every seed gives the program it gave before:
seeds 0 to 299 with 5 option sets, the same text as the generator of `0346f7f`). `test_iss_diff.test_iss_random_su` and
`test_iss_chip.test_iss_chip_random_su` run them in lockstep with the RTL, every flip-flop of
the unit compared in every clock, the owner drawn per seed [measured]:
`test_iss_random_su` 40 seeds, 54,343 clocks (owner hart 0 in 24 seeds, hart 1 in 16), all 16
SU coverage goals hit (415 stalled `pbread`, 214 stalled `pbwrite`, 6 refused `pbread.nb`, 27 refused
`pbwrite.nb`, 277 `pbread` and 439 `pbwrite` on the hart that does not own the unit);
`test_iss_chip_random_su` 15 seeds, 90,276 clocks, four harts and the unit equal in every
clock. \
Further seeds in a separate run with `ISS_SU_SEEDS`: 40 to 139 (127,064 clocks, owner
hart 0 in 49, hart 1 in 51) and, on two cores, 15 to 44 (120,903 clocks), all equal (since `2b00b8c6` seeds 0 to 199 of both tests are equal [measured]). The lockstep tests without the unit (`test_iss_random`, `test_iss_random_tick`, the
firmware runs, the two-core runs) pass with it in the model and off.

Not covered by the random lockstep (2026-11-26): both generators (`tools/peiss/gen.py` and
`test/test_su_model.py`) write sel 0 to 15 and `CTRL` only, never sel 16 to 31, so page 1
(`EDGE`, G5 edge timing), page 2 (`SLNK`: G12 lane pair and symbol link, `pdbl`), page 3 (`SPMH`, `QIET`: the quiet watch), `ITAB`, `LCFG`, `FINIT`, `FSEL` and `RAW` stay at reset there.
The model does not compute them and raises `NotModeled` on such an access (2b00b8c6). \
Those
functions are checked by the unit and chip tests and by formal only (for `pdbl`:
`formal/pe_su_pdbl_props.sv`, with a cover that reaches the flag).

### Integration controls (`test/controls.sh`, `su_*`)

Each control weakens the integration in a copy of `src/` and must make its test fail. \
15 of 15
caught [measured]:

| Control | Weakened | Caught by |
|---|---|---|
| `su_decode_ins3` | the SU decode also takes `ins[4:3]` = 01 (the delay line and tick generator words) | `test_tickgen_chip.test_tick_decode_all` |
| `su_decode_no_ins11` | the SU decode ignores `ins[11]` (`ljmp`/`lcall` words also reach the unit) | `test_iss_diff.test_iss_random_su` |
| `su_owner_ignored` | every hart of core 0 reaches the unit | `test_su_chip_owner` |
| `su_owner_swapped` | `SU_OWN` names the other hart | `test_su_chip_owner` |
| `su_no_stall` | a stalled access completes (the PC moves on) | `test_su_chip_spi_master` |
| `su_nb_no_z` | a refused `.nb` access keeps Z | `test_su_chip_owner` |
| `su_other_keeps_rd` | the other hart's `pbread` leaves `rd` | `test_su_chip_owner` |
| `su_sel_bit4_lost` | register bit 4 (`ins[5]`) dropped | `test_su_chip_spi_master` |
| `su_wired_and_no_low` | the unit's low drive left out of the wired AND | `test_su_chip_wired_and` (survived `test_su_chip_spi_master`: low matters only against another driver's high; the wired AND test was added for it) |
| `su_wired_and_no_oe` | the unit's enable left out of the wired AND | `test_su_chip_uart` |
| `su_pad_direct` | the unit's pins ORed onto the pads after the pad registers | `test_su_chip_uart` (pad rule) |
| `su_cmd_wrong_bit` | `SU_OWN` bits 0 and 1 swapped | `test_su_chip_owner` |
| `su_no_soft_reset` | soft reset does not clear the unit | `test_su_chip_reset_mbist` |
| `su_mbist_clears` | the self test clears the unit | `test_su_chip_reset_mbist` |
| `su_pins_in_early` | the unit takes the first synchronizer stage as `pins_in` | `test_iss_diff.test_iss_random_su` |

### Formal in the chip

Tools as in [formal/README.md](../formal/README.md#tools) (YoWASP Yosys 0.55, Z3, ABC of
`/usr/bin/yosys-abc`), on the first RTL with the unit [measured]:

| Script | What changed for the unit | Result |
|---|---|---|
| `run_formal_por.sh` | `su_wr`/`su_rd` are strobes of core 0 (none before START, none in a clock where no hart of core 0 acts); new claim: from reset and after every soft reset, until the owner writes `CTRL`, the unit's `CTRL` is 0 and it drives no pin (its output bit may be 1 only in the clock after a soft reset, with the enable 0); the unit's pin flip-flops are one more driver of the pads' wired AND (taken at the next edge, none in a soft reset clock); the claim that the pads keep their values in a clock where no hart acts holds while the unit's drive stays the same (the unit runs on its own once started, like a line unit).<br>3 more planted bugs: `su_wr` without `exec`, the unit on without `CTRL.en`, the unit ignoring the soft reset | POR_ALL PASS (`logs/por_20261114_221059`, 6,563 s): k-induction (depth 2) 23 s, PDR 58 s, BMC 14 (19 s), reachability traces to a driven pin and to the MBIST enable at clock 38, 35 of 35 planted bugs caught; the three new ones: `su_wr` without `exec` by BMC at clock 5, the unit on without the enable by BMC at clock 4, the unit ignoring the soft reset by the induction step (509 s) |
| `run_formal_iso.sh 12 14400` | the owner is chosen in the first clock and kept; the unit's answers (read data, stall) are assumed equal in both copies only in hart 0's clock and only when hart 0 owns the unit; claims: hart 0's accesses are the same in both copies, hart 0 never reaches the unit when hart 1 owns it, hart 1 never reaches it when hart 0 does; 3 more planted bugs (hart 0 using hart 1's ownership, the other hart's `pbread` reading the unit, `su_wr` without the owner check) | ISO_ALL PASS (`logs/iso_20261114_212526`, 2,096 s): k-induction inductive at step 3, PDR 26.8 s, BMC 12 (31 min 22 s), the control diverges, 12 of 12 planted bugs caught |
| `run_formal_coreiso.sh` | core 0's unit (pins, both FIFOs, configuration, engine, flags, owner) claimed equal in both copies whatever core 1 runs; 1 more planted bug: the unit takes core 1's `rd` as its data | `logs/coreiso_20261114_225553` (12,140 s): BMC from reset 42 clocks with no counterexample (3,658 s), reachability control (core 1 differs at clock 38, 909 s), planted bugs 1 to 5 caught by traces of 38 to 40 clocks; the unit's bug (6) reached frame 40 in the script's 1,800 s limit with no trace, so the script said CORE_ISO_ALL FAIL; run alone with a 7,200 s limit it was caught by a trace of 40 clocks in 1,698 s (`m6_T7200.bmc3.log`), and the script's limit per planted bug is now 3,600 s.<br>Bounded, no unbounded proof |
| `run_equiv_fsm.sh` | `pe_hostif` has one state more (`S_SU_OWN`); `pe_pblock` has no state register that Yosys' `fsm` pass extracts, so it is not in the list | PASS for `pe_hostif` (57 outputs, 299 bits) (and `pe_eth_tx`, `pe_usb_fs`, `pe_spw` while they were in the RTL) |
| `run_formal_su.sh` | the unit alone, as in [Formal results](#formal-results); property 1 on the pin value pin_out ^ pin_x, property 2 (pad rule) while hm is off in this and the two clocks before, property 4 with finit's first-unit carry | SU_ALL PASS (`logs/su_20261125_073823`, clean copy of ba4a7119): k-induction depth 4, BMC 20 with and without the stuffing assumptions, 13 of 13 planted bugs |
| `run_formal_su_hm.sh` | the unit alone with half-clock units (CLKC bit 1), finit (sel 29, 30) and W = 0 allowed (HM_PROPS), the stuffing property and property 4h: while hm is on, consecutive unit boundaries are N + carry half clocks apart (DIVI 0 = 256, 1 = 2, carry from finit), settings rebuilt from the hart's writes, CTRL and the unit settings written between frames for 4h; in this run's one-clock model the pad rule (property 2) is checked only while hm is off in this and the two clocks before, the rest is run_formal_su_pins.sh P8 | SUH_ALL PASS (`logs/su_hm_20261125_073823`, clean copy of ba4a7119): stuffing BMC depth 24, 4h BMC depth 14 (step 15 not finished in 3 h at load 30), 4 of 4 planted bugs (half-clock one-segment threshold 4 -> 2, hm_f bypassed, carry dropped, t_ini dropped) caught at steps 9 to 13.<br>**Bounded:** no proof reaches the depth of 7 USB full-speed bits (about 45 clocks); mid-frame setting changes are covered by `test_su_pinchk` (midchange, write phase sweep), not by 4h; raw entries (sel 31) are not in this run |

Planted bug 17 of `run_formal_por.sh` (core 1's harts run by core 0's start bits `go[1:0]`) is
caught (`bmc3`, 37 clocks).

## Second Protocol Block (core 1, ADV 0)

`u_pblock1` in `src/project.v` is `pe_pblock #(.ADV(0))`: the G4 functions of this file (lanes, clock
phase, units and the fraction, half-clock units, the waveform table, stuffing, NRZI, read-back,
the sample point, external clock mode) plus RX repeat compression (`SMP.rpt`), the table-mode
pair idle level (`SMP.pz`) and raw entries of 1 to 32 units (`RAW`). \
It has no page 1, 2 or 3
(edge timing, the sub-module window, the lane pair and symbol link, the start pattern and quiet
watch), no line mode and no fine edges. The registers of pages 1 to 3 are held at their reset
value in every clock, so none of their functions can be reached in any state.

| Item | Core 1's unit |
|---|---|
| Owner | `SU_OWN` bit 1: 0 hart 2 (after reset), 1 hart 3; the other hart of core 1 gets the forms that do nothing (`pbread` writes 0, `.nb` sets Z, no stall), as on core 0.<br>`txframe`, `rxarm`, `rxwait` and `rxbytes` reach no frame unit from core 1 (`rxwait` sets Z, `rxbytes` writes 0) |
| Data | `pbwrite` takes `rd` of core 1 (`dm_wdata1`) |
| Pin inputs | the same synchronizer stages as core 0's unit (`pins_in`, `pins_pre`, `pins_fin`) |
| Pins | both units join the wired AND of core 0's pad registers, each half clock on its own: a pin is low in the first half when either unit drives it low there (`pb_low1`), and in the second half when either unit drives it low after its falling-edge flip (`pb_low2`); `pe_pad` flips at the falling edge the pins where the two halves differ (`pb_flip = pb_low1 ^ pb_low2`) and no hart pulls the pin low.<br>Two units on one pin are a wired AND, as a unit and a hart are |
| Fine edges | the delay lines' fine taps follow core 0's unit (and USB mode) only; core 1's unit does not drive them, so its edges come on the half-clock grid |
| Sub-modules, line mode | not connected (`pe_pulse`, `pe_frule`, `pe_sym`, the frame buffer and `LINE_W` belong to core 0's unit) |
| Soft reset | clears it, as core 0's unit |
| Isolation | the hart-side inputs (`wr`, `rd`, `sel`, `wdata`) of `u_pblock` come from core 0 only and those of `u_pblock1` from core 1 only, so a hart cannot reach the other core's unit; the pins are shared on purpose (the wired AND above) and are not part of this isolation |

Settings that ADV 0 refuses: the write does not take them (they read 0) and sets `FLAG.late`
(cfg_late). \
A write with 0 in those bits is taken as usual and does not set it.

| Register | Refused | Taken from the same write |
|---|---|---|
| `LEN` (13) | bits 7 and 3 (page) | bits 6..4 (`rxlen`), 2..0 (`wlen`) |
| `CLKC` (3) | bit 0 (fine edges) | bits 7..1 |
| `FINIT_H` (30) | bits 7..4 (fine pins) | bits 3..0 (`finit[11:8]`) |
| `ITAB0`..`ITAB3`, `LCFG` (24..28) | the whole byte (line mode) | nothing |

Since every write of sel 24 to 28 is refused, firmware that asks for a page and then writes
sel 24 to 28 changes no register; `LCFG.fb_rx` never takes the received words from the RX FIFO.
`FLAG.late` of core 1's unit is cleared by clear (soft reset): its other clearing path, the
host's line setting 15, is core 0's.

Verification [measured, 2026-12-01]:
- `test/test_su_adv0.py` (with `test_su`, `test_su_pinchk`, `test_su_usb_ref` and
  `test_su_model` built with `SU_ADV0=1`, the model with `adv=False`): every refused and taken
  bit of the table, and `late`; 38 pass, 2 skipped (page 2 `RXN` tests).
- `test/test_two_pb.py`: core 0's unit sends UART at 921,600 bit/s on P4 while core 1's unit
  (owner hart 2, then hart 3) runs an SPI master on P0..P3: both sides right, 128 SCK edges,
  every edge of each protocol at the same clock as when its unit runs alone (hart 3: shifted
  by whole clocks); firmware that checks `late` after asking for the fine bit stops its setup
  on core 1's unit and runs on core 0's; an `LCFG` write with `fb_rx` is refused and the SPI
  bytes still arrive through the RX FIFO.
- `test/test_su_chip.py` `test_su_chip_owner`: the owner rule on both units (above).
- `formal/run_formal_pb_merge.sh`: from the expressions in `src/project.v`, (M1) with core 1's
  unit off the pad inputs equal those of one unit, (M2) with both on, each half clock is the
  wired AND of the units; PBM_ALL PASS, 6 of 6 planted bugs caught.
- `formal/run_formal_pbiso.sh`: the isolation row above on the elaborated top level; PBISO_ALL
  PASS, 4 of 4 planted bugs (a path from the other core into `wr`, `rd`, `sel`, `wdata`) caught.
- `formal/run_formal_su_adv0.sh`: `run_formal_su.sh`, `run_formal_su_hm.sh` and
  `run_formal_su_pins.sh` on `pe_pblock` with `ADV = 0` (`chparam`), property and planted-bug
  verdicts reported apart. \
  Measured 2026-12-07 with boolector as the solver (the scripts of
  this tree name z3; with z3 the k-induction of the `run_formal_su.sh` part does not finish
  in 2 hours): SU_ADV0_ALL PASS, the k-induction in 5 h 27 min, 23 of 23 planted bugs caught (15 in
  the `run_formal_su.sh` part, 4 each in `run_formal_su_hm.sh` and `run_formal_su_pins.sh`).
- `test/controls.sh` `pb*` controls: the second unit's pins, its owner, its owner bit, a path
  from the other core's hart port, `LCFG` taken, `late` not set.

## Protocols and speeds

Rows of the protocol survey (`PROTOCOL_SURVEY_20261111.md`: "RTL needed" and "firmware
boundary") and of `RTL_NEXT.md` 1.1, with what the SU gives. The values without the SU are those of the repository documents named
in `RTL_NEXT.md`.

| Protocol | Survey | Without the SU | With the SU | Basis |
|---|---|---|---|---|
| SPI master | firmware | 3.125 MHz | 25 MHz (N = 1), 12.5 MHz (N = 2), any N + k/M; in the chip 25 and 12.5 MHz, no pause between bytes | [measured] `test_spi_modes`, chip `test_su_chip_spi_master` |
| Quad SPI host | - | none | SCK 12.5 MHz x 4 lanes, 6.25 MB/s with a four-tick loop, also in the chip | [measured] `test_qspi_flash`, chip `test_su_chip_qspi_flash` |
| SPI device | firmware | 2.5 MHz write, 2.27 MHz read | 7.14 MHz, `early` 14.3 to 16.7 MHz (standalone; in the chip about 6.25 and 12.5 MHz [calculated]) | [measured] `test_device_spi` |
| Quad SPI device (W25Q 6Bh) | firmware | 1.25 MHz | 6.25 MHz, `early` 16.67 MHz, 8.33 MB/s (standalone) | [measured] `test_device_qspi` |
| CAN FD data phase 2 Mbit/s | RTL needed | not possible | 25 clocks a bit with CAN stuffing and read-back; 5 Mbit/s = 10 clocks a bit | 2 Mbit/s [measured] `test_can_stuffing`; CRC-17/21 and the FD stuff count not covered |
| CAN 2.0 arbitration | firmware (500 kbit/s) | | lost-bit detection and recessive hold in hardware | [measured] `test_can_arbitration` |
| E1/T1 2.048 Mbit/s | RTL needed | not possible | bit timing exact on average (12 + 53/256 per half) | [measured] divider; AMI/HDB3 coding not tested |
| S/PDIF at standard rates | RTL needed | integer cells only | BMC table + exact fraction (cell 8 + 53/384 at 48 kHz) | [calculated] (BMC codes not tested) |
| STM8 SWIM | RTL needed | not possible | table mode, 250 ns pulse as 12 or 13 clocks | [calculated], not tested |
| XY2-100 2 MHz | firmware boundary | 1.923 MHz | 12 + 1/2 clocks a half bit, exact | [calculated] |
| MIL-STD-1553B | firmware boundary | | Manchester table, 25 + 25 clocks | [calculated] |
| WS2812 | firmware boundary | slot of 6 ticks minimum | widths to the clock, no gaps (also in the chip) | [measured] `test_ws2812`, chip `test_su_chip_ws2812` |
| DShot600 | firmware boundary | coarse widths | 20 ns resolution, exact mean bit | [measured] `test_dshot600` |
| I2S 48 / 44.1 kHz | firmware | integer-tick rates | BCLK exact on average; WS as a second lane | divider [measured]; frame not tested |
| USB low speed | firmware | edge error up to 26.7 ns | NRZI and stuffing in hardware, edges 33/34 clocks (error up to 0.67 clock = 13.3 ns); SE0/EOP by the hart | [measured] bit stream; [calculated] error |
| 1-Wire master | firmware | | slots to the clock, read slots sampled in the unit (at 9 us) | [measured] `test_onewire` |
| UART | firmware | (per bit by the hart) | 921,600 bit/s with a fractional half bit, edges within one clock of the ideal grid; receive after the hart sees the start bit, frames back to back | [measured] chip `test_su_chip_uart` |
| HDLC | firmware | 543 kbit/s send, 769 kbit/s receive | stuffing "0 after five 1s" in hardware, NRZI optional | [calculated] |
| SSI/BiSS-C | firmware | 961.5 kHz | 10 MHz at 2 + 1/2 clocks a half (40/60) | [calculated] |
| FlexRay 10 Mbit/s | not possible | | 5 clocks a bit is possible in the unit; receive without clock recovery: no | [calculated] |
| MDIO PHY (0 to 30 ns) | firmware boundary | 100 to 120 ns | 48 to 58 ns (standalone): still not met | [measured] latency |
| USB FS, 10BASE-T, RMII, SpaceWire | RTL (line units) | firmware on the Protocol Block (`usb_fs_pb.pe`, `eth_pb.pe`, `rmii_pb.pe`, `spw_pb.pe`); the line units are removed | half-clock units, fine edges, line mode with the frame buffer, the symbol layer | [measured] `test_usb_fs`, `test_eth_pb`, `test_rmii`, `test_spw` |

## Formal results

Run on `src/` `cd2dce25`, `pe_pblock.v` md5 `5a7fcaac` (the adopted variant; an earlier revision
of the unit than the one in `src/`), log `formal/logs/su_20261120_011713/`, tools as in
[formal/README.md](../formal/README.md#tools) (YoWASP Yosys 0.55 and its smtbmc, Z3),
`formal/run_formal_su.sh`, 14 min 36 s on a shared machine, 2026-11-20 [measured]; a run of 2026-11-14 on the same `pe_pblock.v` gave the same results:

| Step | Result | Time |
|---|---|---|
| k-induction, depth 4, properties 1 to 4 | PROVED (inductive at step 2) | under 1 s |
| BMC from reset, depth 20, properties 1 to 4 (the base case, no assumption) | PASS | 1 min 26 s |
| BMC from reset, depth 20, properties 1 to 5 (stuffing, with its assumptions) | PASS | 8 min 4 s |
| planted bugs 1 to 9 (table below; bug 4 is now "the TX read pointer does not step") | 9 of 9 caught: bug 9 by BMC from reset, bugs 1 to 8 by the induction step only (no trace from reset searched in this run; a later search from reset found a trace for all 8, [formal/README.md](../formal/README.md#planted-bugs-with-a-trace-from-reset)) | 23 s |

The original (`5baad777`) passed the same script before the change (39 min 20 s; an earlier run on 2026-11-12: 36 min 28 s).




The run of 2026-11-12 on the original RTL `5baad777` (props `b07cf6f4`), with the separate BMC runs below:

| Step | Result | Time |
|---|---|---|
| k-induction, depth 4, properties 1 to 4 | PROVED (inductive at step 2) | 1 s |
| BMC from reset, depth 20, properties 1 to 4 (the base case, no assumption) | PASS | 17 min 16 s |
| BMC from reset, depth 20, properties 1 to 5 (stuffing, with its assumptions) | PASS | 18 min 36 s |

Planted bugs, each caught (the failing assertion in brackets):

| # | Bug | In the script | BMC from reset, depth 12 (separate run) |
|---|---|---|---|
| 1, 2 | either half of the pad rule removed | k-induction FAIL (pad rule) | FAIL at step 3 and 5 (pad rule) |
| 3 | mode 3 does not switch the unit off | k-induction FAIL (unit on = CTRL as written) | FAIL at step 2 (same) |
| 4 | TX FIFO read pointer steps by 2 | k-induction FAIL (pointer difference = count) | FAIL at step 5 (same) |
| 5 | RX FIFO never full for a push | k-induction FAIL (no push into a full FIFO) | not run (five RX words need a deeper trace) |
| 6 | a dropped RX word does not set `over` | k-induction FAIL (dropped word recorded) | not run (same) |
| 7 | the unit counter counts by 2 | k-induction FAIL (unit length) | FAIL at step 6 (unit length) |
| 8 | the fraction's carry is never taken | k-induction FAIL (unit length) | FAIL at step 8 (unit length) |
| 9 | stuffing after n + 1 equal bits | BMC FAIL at step 10 from reset (no n + 1 equal bits) | |

A failing induction step can come from an unreachable state, so the separate BMC run (same
props, YoWASP smtbmc `--presat -t 12`) shows that bugs 1 to 4, 7 and 8 are reached from
reset; it is not part of `run_formal_su.sh` and its logs are not in the repository.

The proof does not cover: the exact Bresenham sequence of carries (checked by simulation,
`test_fraction`), the bit order and lane mapping (simulation), device mode timing
(simulation) and stuffing beyond 20 clocks from reset.

## Pulse sub-module (`src/pe_pulse.v`, G8)

A periodic pulse between frames and a minimum gap after a frame.
The module is standalone here; pe_pblock connects it through the page 2 window (XIDX[7:6] = 0,
XIDX[5:0] = `x_addr`). Every number is a register; all are 0 after reset and after
clear (soft reset), and 0 means off. \
No time value is built into the RTL.

Changing the period (`test_pe_pulse.test_shorter_period_order`):
the timer counts from reset, clear or a selected restart whether or not a period is set, and a
pulse is due when the count reaches P - 1. \
Firmware that changes P writes CTL with RS_WR = 1
first (that write itself does not restart: it uses the old CTL) and then PER: each PER write
restarts the count, so the first pulse comes exactly P + 1 clocks after the last PER write.
With RS_WR off, a period shorter than the count so far gives its first pulse only after the
20-bit count wraps, up to 2^20 clocks (about 21 ms at 50 MHz) late.

### Registers (`x_addr`)

| `x_addr` | Name | Bits | Meaning |
|---|---|---|---|
| 0 | PER0 | [7:0] | P[7:0]: pulse period in clocks |
| 1 | PER1 | [7:0] | P[15:8] |
| 2 | PER2 | [3:0] | P[19:16]; [7:4] read 0.<br>P = 0: no pulse |
| 3 | WID | [7:0] | W: pulse width in clocks (1 to 255).<br>W = 0: no pulse |
| 4 | GAP0 | [7:0] | N[7:0]: clocks of `p_hold` after the end of a sent frame |
| 5 | GAP1 | [7:0] | N[15:8].<br>N = 0: no gap |
| 6 | CTL | [1:0] | VAL: lane 0 (bit 0) and lane 1 (bit 1) values during a pulse (`p_val`) |
| 6 | CTL | [2] | RS_TX: the timer restarts at `tx_end` (last clock of a sent frame) |
| 6 | CTL | [3] | RS_RX: the timer restarts at the rising edge of `rx_frame` (a received frame starts) |
| 6 | CTL | [4] | RS_WR: the timer restarts at any write to this module (`x_we`, any `x_addr`); the CTL write that sets it uses the old value |
| 6 | CTL | [7:5] | read 0 |
| 7 to 63 | | | read 0, writes ignored |

### Timing rule

- Timer: 20 bits, counts clocks. \
  A clock with count 0 follows reset, clear, a selected
  restart event and the first clock of a pulse. \
  The count rises to P - 1 and stays there
  (the pulse is due); the pulse starts in the next clock in which it is free: no pulse or gap
  running (`p_hold` low), no `tx_act`, `idle_ok` high, no `tx_end` in that clock. \
  So the first
  pulse clock is P clocks after a clock with count 0, pulses repeat every P clocks, and
  every W + 1 clocks when P <= W (two pulses never touch). \
  After reset the timer counts
  even while off, so P written later gives the first pulse P clocks after reset. \
  The compare is an equality: a P written
  below the running count waits for the 20-bit wrap; RS_WR avoids that.
- Pulse: `p_drv` is high for W clocks with `p_val` = VAL. \
  `p_drv` is 0 in every clock with
  `tx_act`, and a frame that starts during a pulse ends it (`p_hold` falls one clock later).
- Gap: `tx_end` sets `p_hold` for exactly N clocks from the next clock (a pulse in progress
  ends; a second `tx_end` starts the N clocks again).
- `p_hold` = a pulse or a gap is running; it is low for at least one clock between two
  runs, so a frame that waits for it always gets a clock to start. \
  A frame start and a
  pulse start in the same clock: the frame wins (the pulse is cut by `tx_act`).
- Units: P counts clocks, not half clocks: 20 bits of clocks reach 20.97 ms at 50 MHz,
  which holds a 16 ms +- 8 ms period; half clocks would need 21 bits.

<a id="connection-in-pe_pblock-sub3"></a>

### Connection in pe_pblock



Between frames (not `act`) pe_pblock drives the two lanes with `p_val` while `p_drv` is high, and
no frame starts while `p_hold` is high. \
`tx_end` is the last clock of a sent frame, its tail
included. \
With RS_TX the count is 0 in the clock after it, so the first pulse after a frame comes
P + 1 clocks after the last clock of the tail.

### Verification

- `test/test_pe_pulse.py` with `test/tb_pe_pulse.v` (`make -f Makefile.pulse -B`): 10
  tests, expected clocks computed from the written settings: register read-back, period from
  reset, each restart event (RS_TX, RS_RX, RS_WR) on and off, P and W at 0, 1 and
  2^20 - 1 / 255, N at 0, 1, 300, 65535, `idle_ok`, clear in a pulse and in a gap, and
  30,000 random clocks compared with a cycle model every clock. \
  10/10 PASS, 33 s.
- Planted bugs (temporary copies, not kept): period one clock late, restart
  events ignored, `p_drv` not gated by `tx_act`, gap one clock long, clear keeps the
  settings, receive restart on the level, `idle_ok` ignored, width one clock short: 8 of 8
  fail the tests (each also fails at least one directed test, not only the random one).
- Formal (`formal/run_formal_pulse.sh`, `formal/pe_pulse_props.sv`, YoWASP Yosys 0.55 and
  smtbmc, Z3 5.3.3): `tx_act` -> no `p_drv`; the clock after clear (no output, timer 0,
  every register 0); `x_rd` and `p_val` against a copy of the settings; every `p_hold` run is
  exactly the N or W set when it started (shorter only when a frame cuts a pulse) and never
  longer; the timer equals the rule's count and a pulse starts exactly in the clock after it
  was due and free. \
  PROVED by k-induction (depth 4, inductive at step 3) and BMC from reset
  depth 24 PASS; 9 of 9 planted bugs give a trace from reset (log
  `formal/logs/pulse_20261125_223432/`).

## Line mode in the chip (G1 to G3, host `LINE_W`)

In line mode core 0's Protocol Block sends and receives frames from the frame buffer. \
The host
sets it up and uses these commands:

- `LINE_W` (0x47): a setting address (0 to 15), then bytes with auto increment into the line
  settings (`cfg_sel` 0 `LCFG` {fb_tx, fb_rx, crc_tx, crc_rx, crc_i1, crc_xo, pre_on, len0_off},
  1 CRC width, ..., 10 `TXBASE` {bit 6 `rx_lock`, bits 5..0 the first buffer word of a frame}, 11 to 13 the prefix, 15 clears
  `cfg_late`; the table of the register ports above). A write while a frame is fed is dropped
  and sets `cfg_late`.
- Transmit: while `fb_tx` is on, `FRAME_TX` (and a hart's `txframe`) starts a frame of the unit from
  buffer word `TXBASE`; `FRAME_W` fills the buffer.
  The unit's pins, timing and line code are its own registers (the owner hart sets them).
- Fast start (`TXBASE` bit 7; bits 5..0 stay the buffer word): with the prefix on
  (`pre_on`), the first prefix entry goes into the TX FIFO in the clock of the start itself and
  the next-bit precompute takes it in that clock, when nothing else is in the way (the FIFO
  empty, no word loaded or precomputed, no symbol-layer bit, no hart push in that clock;
  otherwise the start goes the normal way). The first bit then leaves the unit two clocks after
  the start, with `lead1` the lanes are enabled one clock after it (OE one clock, first K two
  clocks after the start), instead of six and four clocks: 3 clocks shorter
  with `lead1`, 2 without. \
  If the receive pipeline is not empty in the start clock (`rx_idle_q`,
  the rule of every start) the enable waits for the normal way, so a start can still be later by
  up to the old amount. \
  The frame itself is the same bit for bit (`test_su_linemode_fast`: no
  prefix, `pre_n` 0, 1 and 3, without a tail, with `TAIL` and with `TAIL` + `TAIL2`, two frames
  back to back from the firmware; the rows of every frame equal those with the bit off). 0 = the normal start. The pad register of the core (one clock) is not changed; a 10BASE-T reply
  with a preamble prefix gets the same 2 or 3 clocks (40 to 60 ns) shorter.
- Receive: while `fb_rx` is on, `RX_ARM` (and `rxarm`) arms the unit; the received words go to the buffer from word 0, and the frame ends at the unit's
  receive frame end, so receive in line mode uses `EDGE` emode 2 or 3. \
  The chip takes the arm only then (`rx_eok`: EDGE emode 2 or 3 with the unit on); an arm with emode 0
  (whose frame end is the transmit end) or 1 (no frame end) is not taken. \
  The unit of core 1
  (`ADV = 0`, no EDGE register) never takes an arm
  (`test_su_linemode_rx_arm_needs_edge`, `test_su_adv0`).
- An arm request (`RX_ARM` 1 or `rxarm`) means the frame before has been read. \
  Taken,
  it clears done, crc ok and len and starts a new receive, also over one in progress (a restart).
  Not taken (transmit busy, capture armed, line mode without emode 2 or 3) while no
  receive is in progress, it still clears done, crc ok and len and arms nothing: `RX_STATUS` reads
  receiving 0, done 0, len 0 and `rxwait` returns at once with Z = 1. \
  Not taken while a receive is in progress (only
  the line-mode case can do that: a transmit or a capture cannot start while a receiver owns the
  buffer, src/project.v `line_go` and the capture arm), it changes nothing: the receive goes on.
  A hart that does not own the unit makes no request; an `rxarm` that waits for a transmit makes
  its request when it goes on. \
  `test_rx_arm_void` (line mode, 10BASE-T and RMII on the Protocol
  Block).
- crc ok reads 0 while done is 0. len is not tied to done: while armed it shows the length so far
  (`rx_len`, also `rxbytes`); with neither a receive nor a done it reads 0. \
  `RX_STATUS`
  reports `{receiving, done, crc ok, 0, 0, len[10:8]}, len[7:0]` of the unit; the bytes are read
  with `CAP_R`.
- The receive store ends where the transmit area begins: buffer words 0 to `TXBASE` - 1, the whole
  buffer (64 words, 128 bytes) with `TXBASE` 0; a frame longer than that keeps counting `rx_len`
  and its CRC. \
  An odd last byte is written at the frame end with a 0 low byte
  (`test_su_linemode_rx_store`).
  With `SPMH` bit 7 (`rbw`) every byte is written in its clock instead (a byte at an even
  position as {byte, 0}, then the word again with its second byte), so with `EDGE` bit 4 (`eend`)
  a read right after `rxwait` sees the last byte of an odd-length frame (`test_usb_pb_rx_flush`).
  The writes come twice as often, so a write port held busy (`fb_wbusy`) for longer than one
  byte loses a word one byte sooner than without `rbw`.
- Line setting 14 `TAIL` {on, raw entry bits 6..0}: after the frame's last entry (the last CRC
  entry, the last buffer byte without CRC, or the immediate byte) the feeder pushes one raw entry
  (lane values held for 1 to 32 units, as `RAW`), so a frame can end on a set line state
  (`test_su_linemode_tail`; the 10BASE-T TP_IDL and a USB EOP).
  For USB the tail gives only the SE0 of the EOP. \
  A USB EOP is SE0 for two bits and then J driven for one bit; one raw entry cannot hold both, and after the tail the lanes are released, so the J comes from the pull-up, not from the chip. \
  The tail entry also has no bit for restarting the fraction (SE0 of 160 or 170 ns, against the 170 ns of the removed USB line unit). \
  The hart's `TAIL2` (page 2 sel 28, write only) adds a second raw entry after the tail: `TAIL` 0x84 (SE0, 2 units) and `TAIL2` 0x81 (J, 1 unit) give the whole EOP, J driven for one bit and then released (`test_su_linemode_tail2`; PB firmware measured 2026-11-30: SE0 166.2 to 166.9 ns, driven J 83 to 94 ns, every packet through the host receiver of `test_usb_fs` without the pull-up diagnostic). \
  Neither entry restarts the fraction; with the fine edges the SE0 stays within TFEOPT 160 to 175 ns. \
  For the 10BASE-T TP_IDL (docs/net.md: a positive start of 300 ns, then idle) one entry is enough: with units of a Manchester half bit (5 half clocks, 50 ns) 300 ns is 6 units, inside the 1 to 32 units of one raw entry (50 ns to 1.6 us), so `TAIL` alone holds it and the lanes then go to the idle level (`pz` drives both 0, or they are released); `TAIL2` would only be needed for a second driven level of 1 to 32 units before the release.
- A received word waits while the buffer's write port is busy (`fb_wbusy`, the shared memory's
  write queue full); the next word replaces a word still waiting, so the queue must take a word
  within one word time. \
  The shared memory's four-word queue with urgent priority does (pe_shm.v header: one word every 8 clocks at the fastest line rate). \
  The
  su_line proof checks every word that reaches the port against the receive area (L4, L4b).
- The CRC takes a byte in two clocks, four bits a clock in line order (the first four in the clock
  that takes the byte), twice the fastest line rate in sight (two lanes at one bit a clock, a byte
  every 4 clocks), so the feeder and the receive keep every byte in the CRC
  (`test_line_rx_crc_byte_every_4_clocks`: four lanes at one-clock units, a byte every 4 clocks;
  a byte takes the absorber two clocks).
- A receive end can come in the clock after the last byte, while its second nibble is still in the
  absorber (cac 1); `crc ok` always counts that nibble (combinationally, `crc_fin`; with the
  absorber free `crc_fin` is the CRC itself, so nothing else changes). Measured against zlib's
  CRC-32 at the done, with a good frame and one with only its last nibble wrong: RMII on the
  Protocol Block (`firmware/rmii_pb.pe`, LMOD two lanes, emode 3, ended by CRS_DV through `vln`)
  never has the nibble in the absorber, because the `vln` end acts one clock after the valid-low
  stop: at one clock a dibit the done comes one clock after the last byte's load in 20 of 20
  receives, at 2 to 4 clocks later still (`test_su_lmod_crc_race_*`);
  one lane, emode 3, one clock a bit, ended by `ENDGAP`, in 5 of 60 (`test_su_linemode_rx_crc_1clk`);
  emode 2 ended by a late middle edge in 44 of 98 at a half bit of 10 ns, beyond the pin rate of
  Limits, so a diagnosis only (`test_su_linemode_rx_crc_e2_end_fast`; at a half bit of 20 ns in
  none of 42, `_rx_crc_e2_end`). The su_line formal cover `CRACE_COVER` reaches such an end in
  emode 2 with the documented settings. \
  This covers one
  nibble (cac 0 or 1, the absorber of two clocks a byte).
- Done holds the frame: the unit stores received bytes, counts `rx_len` and runs the CRC only
  while the receive is armed (input `rx_on`, in the chip `su_rxarm`), so a later frame on the line
  changes neither the buffer nor `RX_STATUS` until the next `RX_ARM`, arm or cancel (`test_su_linemode_rx_done_holds`).
- `RX_ARM` clears the status (the ABI of `RX_STATUS`): a write to
  `RX_ARM`, arm (1) or cancel (0), clears done, crc ok and len, and crc ok has a meaning only while
  done is set. \
  In the chip a cancel clears `su_rxdone` as well as `su_rxarm`, crc ok reads the unit's
  compare (`crc_fin == cres`, the absorber's last nibble counted as above) only while `su_rxdone` is set, and len reads `rx_len` only while the receive is
  armed or done (an arm restarts `rx_len` itself); no setting bit changes this
  (`test_su_linemode_rx_status_clear`).
- An armed receive does not lock the buffer by default; line setting 10 `TXBASE` bit 6 `rx_lock` makes it lock it. \
  With `rx_lock` 1, while `su_rxarm` is set, `FRAME_W` and a hart's frame
  buffer store (`st`/`stx` to the frame buffer) are dropped; once the frame ends (done) or the receive is cancelled, writes are taken again. \
  With
  `rx_lock` 0 (after reset) these writes land while the receive is armed. \
  `FRAME_TX`, `txframe` and a capture arm are dropped while armed in both cases
  (`rx_own`). \
  In the chip `fb_ok` (`src/project.v`) is `cap_fb_ok && !brx_own && !(su_rxarm &&
  su_rxlock)`, `su_rxlock` being the unit's output `rx_lock` = `TXBASE` bit 6 (ADV 1 only)
  (`test_su_linemode_rx_buffer_interlocks`, `test_su_linemode_fw_buffer_ownership` with `rx_lock` 1;
  `test_su_linemode_rx_buffer_unlocked` with `rx_lock` 0; with `rx_lock` 1 a write can no longer mix
  with the received words). The choice is per protocol, in its host preset.
- A frame that a frame rule drops (G10, page 2 module 1) does not end the receive: it is not
  stored, `RX_STATUS` stays receiving and not done, and the next frame starts over at buffer word 0.
  An address filter is one rule line: `len` 6 on bytes 0 to 5 against the station address in
  slots 0 to 5, `neg`, `drop` and `rearm` (and `ones` to also take an all-ones address)
  (`test_su_linemode_rx_filter`).
- One unit per command: `FRAME_TX` and `RX_ARM` reach the Protocol Block through `fb_tx` and
  `fb_rx` and no other unit; with them off
  the command starts and arms nothing and no pin moves (`test_su_linemode_one_unit`,
  `test_su_linemode_gates_all`).
- The switch waits for the line: while the Protocol Block sends or a receive is armed (its own, or
  the write queue), a `LINE_W` (and a hart's write of `LCFG`) is not taken and sets `cfg_late`
  (input `cfg_hold` = `l_busy || rx_own`), so a frame is never cut by a switch; once the line is
  idle the same write is taken (`test_su_linemode_switch_waits`; review of 78b5b8c8).
- Evidence (`test/test_su_linemode.py`, chip pins and host commands): six bytes sent through
  `LINE_W`, `FRAME_W` and `FRAME_TX` show on P4 bit for bit; a frame received with EDGE emode 3
  gives `RX_STATUS` done, length 6 and the bytes in the buffer; `fb_tx` on runs the Protocol Block,
  off runs nothing.
  Controls `lm_*` in `test/controls.sh`.

## Start pattern and quiet watch (page 3, G6)

- Start pattern (`sp_on`): every bit group the RX pipeline receives (after NRZI, before
  destuffing; one bit with one lane, the lane values with two or four) goes into a 12-bit
  history, newest at bit 0. \
  Words are built only after the sample at which
  `(history ^ SPV) & SPM == 0`; that sample and everything before it are not data. \
  The match is
  undone by an RX flush, a frame end (`fr_end`) and `sp_on` low; a new match is then needed. \
  It
  works in every receive mode (clocked, device, `pair_rx`, EDGE emode 3), so a start delimiter of
  up to 12 bits (or six two-lane groups) is a setting. \
  Write the pattern so that its first bit on
  the line is the highest compared bit.
- Quiet watch (`QIET` n, 1 to 255): FLAG `quiet` (bit 7, write 1 to clear) is set when lane rxp
  has kept its level for n clocks in a row, inside or outside a frame (a link that went silent).
  With the input synchronizer and the retiming flip-flop the flag rises n + 4 clocks after the
  line's last change (`test_su_g6`: n = 40, 44 clocks). \
  The count runs from the last change or from the time
  `QIET` was written non-zero (it is held at 0 while `QIET` is 0), whichever is later: writing
  n on a line that is already quiet sets the flag n clocks later, and lowering `QIET` below the
  running count sets it in the next clock. \
  While the line stays quiet the condition holds, so a
  clear is followed by the flag again in the next clock: raise `QIET` (or wait for a change)
  before clearing.
- Evidence (`test/test_su_g6.py`, chip pins): a 9-bit pattern on the pair, a wrong pattern opens
  nothing, the noise and the pattern are not data, a flush needs a new match; the quiet flag stays
  0 with a change every 40 clocks and rises 44 clocks after the last one. \
  Controls: `g6_*` in
  `test/controls.sh`.

## Edge-resynchronized sampling (EDGE emode 3, G5-b)

A receive mode for line codes whose bits are levels and whose edges fall on bit boundaries
(NRZ, NRZI; any rate the unit timer can describe). \
A bit is one unit of the transmit timer
settings: `DIVI` half clocks (0 = 256, 1 = 2) plus the `DIVK`/`DIVM` fraction carry, counted on
the watched lane's two samples per clock (rising and falling synchronizer, as emode 1 and 2).
Every edge restarts the bit at the sample that sees it, with the fraction at `finit` (sel 29,
30): the bits after an edge are `DIVI` half clocks until the fraction carries, so `finit` places
the longer ones. \
The sample at `DIVI / 2` whole half clocks into a bit gives the bit, the lane's
level (`inv` applies).

What the restart buys is tolerance of a clock difference (a rate offset between the sender and
the chip): every edge puts the sampling back in the middle of the bit. It is not a jitter
filter: the edge that restarts the bit is trusted as it is, so a displaced edge moves the
samples of the bits after it. \
In the board-trial prediction on 17af48b9
(MORNING_RETEST_20261126/G5B_BOARD_TRIAL_DRAFT.md, section 10; restart on against restart off):
a sender 1 % fast was received 15 of 15 with the restart and 0 of 15 without, but with every
edge moved by up to +-27.8 ns the restart received 0 and no restart 5 (one edge in four moved:
3 to 6 against 6). Read the USB results below as rate-offset results.

- Hunting and the end are those of emode 2 on these bits: `ECNT` n alternating bits and then a
  repeated one end the sync (the repeated bit is not data); `ENDGAP` half clocks without an edge,
  or a frame-rule rearm (one clock later, see Frame rules), end the frame. \
  `MIDMIN`, `MIDWIN` and
  `glitch` are not used. \
  STAT bit 0, FLAG `fend`, `fr_start` and `fr_end` behave as in emode 2.
- The data bits go through the RX pipeline: `SMP` nrzi, `STUF` rx destuffing (the sync bits also
  advance the NRZI reference and the stuffing run, so a run that starts in the sync counts) and
  words of `rxlen` bits in the `CTRL` bit order. \
  An unfinished word at the frame end is dropped,
  and a bit sampled in the clock of the frame end is not data (it neither completes the last word
  nor starts the next frame's first one). With LMOD `rtail` (write bit 3) the unfinished word
  is pushed instead, as a tail word: right aligned in the `CTRL` bit order, marked by `RXH` bit 0
  (`SNH` bit 0 after an `RXN`), its bit count (1 to 7) in `RXN` bits 6..4. \
  A bit that reaches
  the word in the clock of the frame end is in it. \
  The tail word also holds the idle-level bits
  sampled before `ENDGAP` (about `ENDGAP` / bit - 0.5 of them; the firmware cuts them by the
  frame's length or code). One bit count is kept, in one register (`r_tln`), not per FIFO entry:
  it is the count of the most recently pushed tail word, so a tail word not yet read when the next
  frame's tail word is pushed reads that newer count in `RXN`; the firmware reads a tail word
  before the next frame's tail is pushed (`test_su_rxn_tail_reg`: two stacked tail words of 3 and 5
  bits read 5 and 5, read frame by frame 3 and 5). Not in line mode (`fb_rx`) or with `sym_rx`. Test: `test_su_rx_tail` (rxlen 8, 8 to
  15 data bits, LSB and MSB first; rtail 0 drops the tail).
- In emode 3 with `ECNT` n = 0 the sync ends at the first repeated bit, and a quiet line is a
  run of repeated bits: without `se_on` (with `se_val` the level opposite to the idle level) or
  LMOD `vln`, every bit of an idle line starts and ends an empty frame (FLAG `fend`, `fr_start`,
  `fr_end`; measured: 400 in 2000 clocks at `DIVI` 10). Use n >= 1, or `se_on`, or `vln`. Such an
  empty frame takes no bit while `c_since` is at or above `ENDGAP` (no word, no tail word, no
  `cviol`). Right after a frame that ended otherwise (a frame rule's rearm), `c_since` can be
  below `ENDGAP`: the next empty frame then takes idle-level bits until `ENDGAP` (with `rtail`
  a tail word of them; in line mode a frame end with length 0). Test: `test_su_rx_ecnt0`.
- Choose `ENDGAP` longer than the longest edge-free run of the data plus half a bit, or the end
  comes inside the frame.
- A two-lane line state (for example both lanes low) is not a bit: the frame rules' lane rule
  with `rearm` ends the frame on it.
- Example, USB full speed at 50 MHz (test `test_su_usb_rx`, against the receiver of the removed USB line unit on the same
  waveform): `DIVI` 8, `DIVK` 1, `DIVM` 3, `finit` 0, `ECNT` 5, `ENDGAP` 100, `SMP` 0x80, `STUF`
  0x56, lane rule `LPAT` 0x23 (both lanes low, rearm), `LRUN` 3.
- What is shown, and only that: `test_su_usb_rx` is one setting on one lane with fixed seeds;
  with a rate offset of +-0.25 % and 18 ns of injected uniform edge jitter the bytes of five
  packets equal the old receiver's and the bytes sent; 20 ns is where a run was seen to fail, an
  observation, not a certified limit. \
  It does not show the whole USB receiver range, malformed
  packets and reacquisition, or CRC and frame-state equivalence with the old unit.
  `test_su_rxs` (pe_pblock alone) checks the sample times against the rule above for DIVI 0, 1, 2, 3,
  10 and three fractions, with the edge seen first by either sample, and back-to-back frames
  whose end falls in every phase of the bit (also in the clock of a sample).

### Line lanes, frame enable and frame-valid lane (LMOD, page 2 sel 26)

Four settings for line frames of more than one lane with a separate frame signal (register map:
`LMOD`). All 0 is the behaviour above.

- `llan` (bit 7): the line-mode feeder's prefix, buffer and CRC entries go out on `CTRL.lanes`
  (the tail entries already did), and each emode 3 sample takes those lanes from the same
  sample clock as the bit (`inv` is not applied to them). \
  With two lanes the CRC width + 1 must
  be even.
- `ckfr` (bit 6): the clock pin of `PIN2` (`ckoe`) shows CPOL xor "a driving word is loaded"
  instead of a clock: a frame enable that rises with the first bit and falls at the edge that
  ends the last one.
- `e3u2` (bit 5): an emode 3 bit is two units (2 x `DIVI` half clocks) and is sampled at `DIVI`
  half clocks, its middle; this is the clocked-mode bit with half-clock units (`CLKC` bit 1), so
  transmit and receive share `DIVI`.
- `vln` (bit 4): lane rxp + 2, sampled with each bit, is the frame-valid lane. \
  A bit is data
  while that lane is 1 at it or at the bit before; two bits in a row at 0 end the frame (`ENDGAP`
  is not used). The frame end (`fr_end`, FLAG `fend`) comes one clock after the sample
  of the second 0 bit; the samples of that clock and of the next are not data, and an edge in
  them sets no `cviol` (`test_su_rx_vln_end_viol`). \
  The sync ends only at a bit with the lane at 1, and after a frame that a rule's
  rearm ended, not before the lane has been 0 for two bits.
- Example, RMII 10 Mbit/s (RMII Specification Rev. 1.2; `firmware/rmii_pb.pe` with the host line
  settings of `test/test_su_lmod.py`, test `test_su_lmod_*`): TX_EN on P0 (`ckfr`), TXD on P1/P2,
  RXD on P4/P5, CRS_DV on P6 (`vln`); `CLKC` hm, `DIVI` 10 (a dibit = 10 clocks), `llan`,
  `e3u2`, `SPVH` `se_on` with `se_val` 1, `ECNT` 0, start pattern 01 01 01 01 01 11; the
  interframe gap of 480 clocks is `pe_pulse` GAP 479. \
  P3 and P7 stay free.
  - Start: a frame is taken when its preamble has at least 7 dibits of 01 before the SFD's final
    11 (measured with 5 to 9 dibits: 7, 8 and 9 taken; `test_su_lmod_preamble_len`). RMII 1.2
    sets no minimum ("Data capture by MACs occur following detection of SFD", 5.3.1). The sync
    ends at the second 01 with CRS_DV high, and the start pattern then takes five 01 and the 11,
    which is not data.
  - A frame without a data byte: frame rule line 1 of `rmii_pb.pe` (`neg`, `drop`, `rearm`,
    length 1) drops a frame that ends right after the SFD, and one whose preamble was too short
    for the start pattern; neither is a receive event and the receive stays armed
    (`test_su_lmod_zero_len`). So the error counts of `firmware/net.pe` do not count such frames.
  - The turnaround from the end of a request (CRS_DV and RXD back to 0) to TX_EN of the reply of
    `net.pe` is 14.5 to 34.6 us in `test_su_lmod_net`, above the 9.6 us interframe gap of IEEE
    802.3 [unverified].

<a id="emode-2-through-the-rx-bit-path-smp-nrzi-4d"></a>

### emode 2 through the RX bit path (`SMP` nrzi)


In EDGE emode 2 the unit takes one bit at each middle edge: the level after it. \
Without `SMP`
nrzi these bits are packed into words by the EDGE block itself (no NRZI, destuffing or start
pattern). With `SMP` nrzi they go through the RX bit path as the
emode 3 bits do:

- Hunting is unchanged and is on the levels (before NRZI): `ECNT` n alternating levels and a
  repeated one end the sync; `se_on`/`se_val` compare levels. \
  The sync bits advance the NRZI
  reference and the stuffing run but are not data.
- The data bits: NRZI (no change = 1), then `STUF` rx destuffing, the start pattern (page 3) and
  words of `rxlen` bits in the `CTRL` bit order. \
  The frame end (a late middle edge, `ENDGAP`, a
  rule's rearm) drops the unfinished word, or pushes it as a tail word with LMOD `rtail`.
- Use: a bi-phase code with a transition at every bit start (Harvard bi-phase, FM0, FM1): take
  the bit-start edges as the middle edges (`MIDMIN` about 0.75 bit, `MIDWIN` about 1.25 bit); the
  level after a bit-start edge repeats the one before exactly when the bit before had a middle
  transition, so NRZI gives the bits (one bit late); FM0 (a middle transition is a 0) gives them
  inverted. \
  Test: `test_su_edge_slow` (Harvard bi-phase, 12-bit words, the sync word by the start
  pattern, 98304 bit/s with `k` 3 and 6144 bit/s with `k` 7; with `SMP` 0 the words differ).

### EDGE time prescale (LMOD `k`, page 2 sel 26 write bits 2..0)

With `k` = 0 the EDGE times are in half clocks (10 ns at 50 MHz), and an 8-bit field ends at
2.55 us. \
With `k` = 1 to 7 they are in units of 2^k half clocks (20 ns to 1.28 us):

- emode 2 and 3: `c_since`, the units from the last middle edge (emode 2) or the last edge
  (emode 3) to the a sample, steps by one when 2^k half clocks have passed since that edge, and
  saturates at 255. \
  `MIDMIN`, `MIDWIN`, `ENDGAP` and glitch (EDGE bits 3..0) are compared with it,
  so all are in units. \
  The count restarts at the edge's own sample, so the times are exact
  multiples of 2^k half clocks from that edge.
- emode 3: a bit is `DIVI` units (with the `DIVK`/`DIVM` fraction carry and `e3u2`),
  sampled `DIVI` / 2 units after its start. \
  The bit is DIVI x 2^k half clocks: at most 256 x 128 =
  32768 half clocks (327.68 us).
- emode 1 (the sum) and the transmit timer are not changed.
- Lowest rate (the rule of Limits, with this field range): `ENDGAP` <= 255 units. emode 2 needs
  one bit < `ENDGAP` (and < `MIDWIN` <= 254 for late edges); with a margin of 1.25 bit a bit is at
  most 204 units, so f_min = 1.25 / (255 x 2^k x 10 ns): 490 kbit/s at k = 0, 3.83 kbit/s at
  k = 7 (no margin: 392 kbit/s and 3.06 kbit/s). emode 3: the longest edge-free run R (bits) plus
  half a bit must be < `ENDGAP`: f_min = (R + 0.5) / (255 x 2^k x 10 ns).
- `ENDGAP` is a time from the edge at which the mode restarts its count, not a payload length:
  in emode 3 from the last detected edge of the watched lane (every edge restarts the bit timer),
  in emode 2 from the last middle edge (cell-boundary edges do not restart it). \
  So in emode 3 the
  longest run without such an edge, counted up to the last CRC bit and in units, plus half a bit
  and the sample-phase margin of one half clock, must be shorter than `ENDGAP`; in emode 2 one bit
  plus that margin must be. \
  The chip cannot check this when the settings are written (it does not
  know the data). If it is broken the frame ends inside the data: done comes before the last byte,
  `rx_len` is short and `crc ok` reads 0; the next frame is received whole (measured 11-30 at a
  bit of one clock, ENDGAP 7 half clocks against a run of 3 bits: cut at 4 of 8 input phases;
  ENDGAP 8 kept every frame whole at all 8; `test_su_linemode_rx_crc_1clk`).
- Resolution: a unit is 2^k half clocks, so `MIDMIN`, `MIDWIN`, `ENDGAP` and the sample point are
  set to a unit; an edge is still timed to a half clock (the count restarts at its sample).
- Test: `test_su_rxs_prescale` (pe_pblock alone: sample times 2^k times those of k = 0, k = 1 to 7,
  the edge seen by an a and by a b sample).

<a id="receive-with-settings-what-is-covered-4d"></a>

### Receive with settings: what is covered


What the receive settings do, and what is left to the firmware, as measured (pe_pblock alone, the
tests named; the rates are those run, at 50 MHz; "firmware" is the work a hart does on the
words, done in the test in Python).

| Line | Settings | Firmware | Rates run | Test |
|---|---|---|---|---|
| NRZ / NRZI with edges on bit boundaries | EDGE emode 3, `DIVI`/`DIVK`/`DIVM`, LMOD `k` for slow lines, `SMP` nrzi, `STUF` rx, start pattern | words | sample times for k 0 to 7 | `test_su_rxs`, `test_su_rxs_prescale` |
| Bi-phase with a transition at every bit start (Harvard bi-phase, FM0, FM1) | EDGE emode 2 on the bit-start edges + `SMP` nrzi (bits one late; FM0 inverted), LMOD `k`, start pattern for a sync word | assemble words wider than 8 bits (two 6-bit words) | 98304 bit/s (k 3), 6144 bit/s (k 7), rate 0.99 to 1.01 | `test_su_edge_slow` |
| The same with flags and bit stuffing (FM0 + HDLC) | as above + `ECNT` 6 (the first flag), start pattern (the second flag), `STUF` rx rule 2 (on the inverted bits), `rtail` | invert the bytes, find the frame end by the CRC | 230400 bit/s (k 2), rate 0.99 to 1.01 | `test_su_edge_stuff` |
| Return-to-zero pulses, 3/16 bit (IrDA SIR) | EDGE emode 3 with a 1/4-bit unit (k 6, DIVI 3 + 25/64), `ENDGAP` over the longest pulse-free run, `rtail` | sample counts between pulses to bits (5 samples a 0, 4 a 1), UART frames | 115200 bit/s, rate 0.97 to 1.03 | `test_su_edge_rz` |
| Slow fixed-rate lines below the EDGE range | table mode `RXW`, the unit timer N + k/M, a table bit = half a line bit, no resynchronization | wait for an edge, push `RXW`, pair the half bits, find the sync word | 384, 768, 1536 and 3072 bit/s (Harvard bi-phase, exact rate); down to 191 bit/s with two samples a bit, 383 bit/s with one (calculated: a table bit at most 510 units of 256 clocks).<br>No resynchronization: from the edge the firmware started on, bit N is sampled N x e bits off for a rate error e, and it must stay within a quarter bit (N e < 1/4): 20833 ppm for one 12-bit word, 5208 ppm for 48 bits, 326 ppm for 768 bits (a 64-word subframe) | `test_su_tbl_slow`, `test_su_tbl_slow_384` |
| Two lanes with a frame-valid lane (RMII 10 Mbit/s) | LMOD `llan`, `ckfr`, `e3u2`, `vln`, line mode | none (line mode) | 10 Mbit/s | `test_su_lmod_*` |
| The frame tail | LMOD `rtail`: the unfinished word with its bit count | cut idle-level bits by length or code | | `test_su_rx_tail` |
| Code violations | `SLNK` bit 7 `cviol` (late middle edge, glitch edge, short run) | read and clear | | `test_su_edge_viol`, `test_su_rx_viol` |

Not covered by settings (left to the firmware): words wider than 8 bits, more than one start
pattern with the number of the one that matched, a transmit table that depends on the previous
bit, stuffing exceptions per entry, a bit-centre pulse on transmit, RZ pulse detection per bit
window, reading the sample counts of emode 1 without gaps.

## Lane pair and symbol link (G12, `SLNK`)

Four switches on page 2 sel 27, all 0 after reset and clear. \
They name no protocol: the pair is
a two-lane line code, the link joins the symbol layer below to the unit's bit engine.

- `pair_tx` (table mode, one segment a bit: `W01` = `W11` = 0): lane txp carries the table level
  as with one lane; lane txp + 1 changes at each bit start where lane txp keeps its level, so
  exactly one of the two lanes changes per bit. \
  Both lanes keep their levels between frames
  (lane txp does not return to the idle level, which would read as a bit); do not use `rel_idle`.
  The level before a bit is the pad's: the output registers of lanes txp and txp + 1 as last
  driven (`pin_out ^ pin_x`), and with open drain (`od`) the line's (a lane driven 0, a released
  lane 1: a digital model condition, the pull-up assumed), not a record kept by the engine. Every
  bit start changes exactly one lane of the line, push-pull and od, with and without half-clock
  units (`test_su_fast_pair_hm`; a boundary on a falling edge moves the outputs at that edge and
  the enables at the rising edge after it, and for that clock the od level reads the deferred
  enables): after a raw entry (also two in a row, `test_su_fast_pair_raw_exit`,
  `test_su_fast_pair_replay`), at the first bit after pair_tx is turned on (a `SLNK` write, or a
  `CTRL` write entering table mode, `test_su_fast_pair_enable`) and at a frame's first bit
  (`test_su_fast_pair_od`). \
  A receive-only entry (RXW) inside a pair frame releases the lanes, so
  the next bit starts from what the pins then hold (push-pull 0, 0; od the line); after a pulse
  between frames (pe_pulse) the pulse's levels are the reference; with half-clock units the
  falling-edge part `pin_x` feeds the next-bit logic within half a clock.
  Start contract when the lanes were not driven (enable 0: the unit off or the lanes released,
  the bus pull-up reads 1, 1): push-pull: the output registers hold 0, both enables come on
  together with those levels one clock before the first bit (the line goes from 1, 1 to 0, 0,
  which is not a bit), and the first bit changes exactly one lane of 0, 0; od: nothing is driven
  before the first bit (the line stays 1, 1) and the first bit changes exactly one lane of 1, 1
  (`test_su_fast_pair_oe_start`). \
  With `rel_idle` (lanes released towards the idle level between
  frames) this does not hold; do not use it with pair_tx (above). A raw entry (`RAW`, the line-mode
  `TAIL`) is a line state, not a bit: the edge to its own lane values may move both lanes (the
  user gives those levels); the first bit after it starts from those values.
  `firmware/spw_pb.pe` sends no raw entry (its reset bits are TXD entries).
- `pair_rx`: a bit is lane rxp, sampled when lane rxp XOR lane rxp + 1 changes, at any rate below
  one change a clock (two synchronizer flip-flops, as every input). \
  The engine's own strobes are
  not used, a frame start does not restart the word, and a partial word waits for more bits or
  an RX flush. \
  Use it with `EDGE` emode 0. \
  Both lanes are sampled once a clock after the
  synchronizers and a bit is taken when their XOR changed since the last clock, so two changes in
  one clock cancel: the time between consecutive changes (bit period minus the skew between the
  lanes) must be at least one clock. Measured (`test_su_pair`, 50 MHz): exact at every start
  phase down to a 20 ns spacing (period 20 ns without skew, 28 ns with 8 ns of skew either way),
  bits lost at 18 ns. \
  A change of both lanes in one clock is not a bit; the code goes on from
  the new levels (the bit lane then reads inverted). \
  That is a limit, not a decoding: the unit
  cannot tell which of the two changes was the bit, so the received word is wrong from there on.
  It is not silent: `SLNK` bit 4 (`pdbl`, sticky, write 1 to clear) is set, so the firmware can
  drop the frame (`test_su_pair_double_flag`: set by both lanes in one clock, 0 when the lanes
  change one clock or more apart; board bundle 3b reproduced the silent wrong words before the
  flag, 11-26; on the board with the flag, `40_BOARD_EVIDENCE_20261119/b3b4_a84646a5_20261126_2341`:
  PA4 fast, both directions, k 1 to 8, 4 runs each, `pdbl` = 1 exactly when bits were lost, no
  silent wrong word, the board-skew loss at forward k 3 flagged 4 of 4 [measured]). Lane rxp is the bit lane: swapped lanes read
  the other lane's levels. \
  The pair's bits do not hold a frame start and are
  not part of `idle` (STAT bit 6, SYNC): with `pair_rx`, `idle` can be 1 while a word is on its
  way into the RX FIFO, so the firmware reads words (or `rqc`) and does not take `idle` as the end
  of what the pair received.
- `sym_rx`: the received one-lane bits (after NRZI and destuffing) go to the symbol layer, not
  into words; each symbol it gives out is one RX FIFO entry, bits 7..0 in `RXD`, bits 9..8 in
  `RXH`. \
  Turning `sym_rx` on and an RX flush restart the layer's history (`s_sync`).
- `sym_tx`: whenever no line-mode frame is being fed (`fb_busy` 0; with line mode unused that is
  always) and the TX FIFO has room, each bit the layer shows is pushed into the TX FIFO as a
  one-bit TXD entry (a hart push in that clock stalls). \
  It does not wait for a frame boundary of
  the engine: the bits join the frame on the line, or start one. \
  The line runs while the layer has bits
  (queue or fill) and stops when it has none.

Evidence (`test/test_su_sym.py`, from the uio pins): bytes through the pair both ways with no
symbol layer (the end condition of G12: the pair is a lane function); symbols out through the
layer and the pair bit for bit as the generic model of `test_pe_sym.py` (settings g1, not
SpaceWire); the model's bit stream driven on the pair at 73 ns a bit back as the model's symbols.

<a id="direct-shift-4f-slnk-bit-5-seg1"></a>

## Direct shift (`SLNK` bit 5 `seg1`)


With `seg1` set, `DIVI` 1, no half-clock units (`CLKC` bit 1 0), no fraction (`DIVK` 0 or not
below `DIVM`), no TX stuffing, a master mode, and one segment a bit (clocked mode, or table mode
with `W00` = `W10` = 1 and `W01` = `W11` = 0), a frame whose first entry is TXD or TXO runs in
direct shift mode: every bit lasts one clock, so a lane carries 50 Mbit/s at a 50 MHz clock. \
The
next bit is a stage of its own (the bit after it is made from what is left of its word or from
the next TX FIFO entry, flip-flops only), so the pins still take only flip-flops. While the FIFO
has entries the bits leave without an idle clock, also between entries and for one-bit entries
(`sym_tx`: a full FIFO popped in that clock takes the symbol bit too). \
The mode is decided at the
frame start: setting `seg1` inside a frame acts at the next frame; clearing it ends direct
shifting at once and the frame goes on at two clocks a bit.

Rate change without a line break. \
Two times are kept apart. \
When `seg1` is allowed:
from the start of the next frame (a write inside a frame waits for it, flip-flop `sf`: the frame
started with `seg1`). When the rate changes inside a frame that started with `seg1`: a bit-time
setting write (`DIVI`, and likewise half-clock units or the fraction) that makes the direct
condition above true switches the frame to direct shift; a later `DIVI` write gives the bits
after it the new length again (the frame stays on the direct stage, one segment a bit), both
without ending the frame. \
The boundary is defined on the bits, not
on the write clock nor on an internal pop: the bit on the line when the write lands keeps the
length it started with (its unit and segments are fixed at its start), and the next bit is
already made (the engine's next-bit stage, from the peek, as at a frame start); that next bit,
the first one that starts after the write takes effect, is the first bit at the new rate, also
when it starts in the clock of the write. \
No bit is lost or shown twice across the change, in
either direction, and the entry boundaries do not matter (the change can fall inside an 8-bit
entry or between one-bit entries; a raw unit in progress keeps its start too). With TX stuffing
set the direct condition is false, so such a frame does not switch (`test_su_fast_rate_stuf_blocks`).
Evidence, judged by an independent DS decoder on the lines only (`test/test_su_fast.py`):
`test_su_fast_rate_up` (DIVI 5 to 1 in a table-mode pair frame of one-bit entries, the write at
every clock of a bit including the clock a bit starts: the bits after the start are one unbroken
piece of the source, widths 5 then 1), `test_su_fast_rate_down_up` (1, 5, 1 again: widths 5, 1,
5, 1), `test_su_fast_rate_raw` (clocked mode with a raw entry), and the controls
`rate_frame_start_only` (an earlier rule: 257-clock bits after the write),
`rate_edge_same_clock` (the switch through `dir_f` only, one clock late: a bit starting in the
write clock gets the old meaning of W = 0, 256 units), `rate_no_sf`, `rate_stuf_ignored`.
`firmware/spw_pb.pe` uses it for SpaceWire at 50 Mbit/s (RUNL 1): `seg1` from the start, the
link starts at 10 Mbit/s and Run writes `DIVI` 1 (`test_spw_pb_tx_line50`, `test_spw_pb_link`). \
Clearing takes effect at once on
purpose: then nothing of direct shifting remains while `seg1` is 0, which is what lets the
equivalence with the unit without direct shift be proved by induction. \
On the line such a frame changes its
rate in the middle and is a broken frame; there is no flag for it (`test_su_fast_seg1_off_in_frame`:
16 bytes, 19 lane pairs at one clock, the rest at two, none lost, doubled or delayed). A raw entry
(the line-mode `TAIL` and `TAIL2`, or one the hart pushes) stays in the frame: it starts in the
clock after the last data bit and, by the `RAW` row definition (sel 31), a raw unit is two
segments, two clocks, at `DIVI` 1 in direct mode too (a tail of n units lasts 2n clocks); the frame stays a
direct frame, and data entries after the raw entry are one clock a bit again, also when the raw
entry is the frame's first entry (`test_su_fast_raw_mid`, `test_su_fast_raw_first`). \
There is no stuffing in a direct frame: a
`STUF` write inside it acts at the next frame (`test_su_fast_stuf_in_frame`). \
When a frame turns direct inside it,
a stuff bit that started under the `STUF` setting before the switch goes out whole (stuffing is decided at
each bit start from the setting in force, `STUF` row), and the direct bits after it have no stuffing
(property F2 (b), `formal/pe_su_fast_props.sv`). \
With `seg1` the EDGE emode 3 receiver, like `pair_rx`,
does not hold a transmit start and its word is not restarted by one: at `DIVI` 1 it takes a sample
in every clock, so otherwise no frame could start while it hunts (`firmware/rmii_pb.pe`
at 100 Mbit/s, `test_su_lmod_tx100`, `_rx100`, `_net100`). A frame that reaches an RXW entry ends before it and sets `SLNK` bit 6 (`dmis`); the
entry then goes out as the next frame, as without `seg1`. \
In direct mode there is no segment 1, so there is no clock pin edge and no
sample strobe of the engine (receiving at one clock a bit is not part of this mode: it is EDGE emode 3 with the lane settings above). \
With `seg1` 0 the unit equals the unit without direct shift (yosys equiv of pe_pblock with `seg1` held at 0 against 8df522d4, ADV 0 and 1). \
Evidence: `test/test_su_fast.py` (two
lanes, 24 bytes as one unbroken run of 96 one-clock bit pairs; 400 one-bit symbol entries one a
clock; `seg1` 0 keeps two clocks a bit; an RXW entry and `dmis`; a line-mode frame with `TAIL`
and `TAIL2`: no `dmis`, no idle clock before the tail, 2 clocks a tail unit; `seg1` cleared
inside a frame) and its controls in
`test/controls_su.sh` (`fast_*`).

<a id="symbol-layer-pe_sym-g12-pe_su_absorb_plan-284-linked-to-core-0-by-slnk"></a>

## Symbol layer `pe_sym` (G12, linked to core 0 by `SLNK`)


`src/pe_sym.v` sits after the bit engine: on receive it cuts the bit stream into symbols,
checks a parity bit and drops chosen symbols; on transmit it turns queued symbols, or a fill
symbol when the queue is empty, into bits with the same rules. \
Every length, range, value and
polarity is a register (page 2 window, `XIDX[7:6]` = 2), all 0 after reset and clear (off).
The header of `src/pe_sym.v` has the exact rules; in short:

- Frame on the line: `[P]` then the symbol bits `s[0] .. s[len-1]`. \
  A symbol value has `s[0]`
  in bit 0 and zeros at and above its length (`sy_d`, queue entries, FA/FB, DA/DB).
- Length: with a marker, `s[mpos]` (or `{s[mpos+1], s[mpos]}`) picks `LEN[v]`; without, `LEN[0]`.
  A length is raised to the marker end and to 1, and cut to 10.
- Parity: P makes the XOR of P, the previous symbol's bits `i >= pf` and this symbol's bits
  `i < pc` equal `par_odd`. \
  History restarts as zeros at a transmit start and at `s_sync`.
- Receive hold: when the parity covers the previous symbol (`pf < 10`) or a pair is dropped, a
  symbol is given out only when the next one has completed (it is checked by the next P).
- Drop: same length and equal on `DMASK` bits; one symbol (`DA`) or a pair at symbol
  boundaries (`DA` then `DB`). \
  A parity error discards the held symbol, gives `sy_err` and stops
  the receiver until `s_sync`.
- Transmit: show-ahead (`st_bit_v`, `st_bit`; `st_req` takes the bit), no gap between frames;
  a fill unit (FA, or FA FB) is never split by a queued symbol; queue of two entries.
- Units and classes: the line takes units of one or two symbols, and a
  two-symbol unit is never split (its second symbol is the next load). \
  At a unit boundary the
  next unit comes from the class of the best rank (`CLS`) with a ready unit: class H (one unit
  of one or two symbols, ready only when both are written), class M (one unit of one symbol),
  class N (the queue, one symbol each); fill only when none has one. \
  The SpaceWire setting is
  H = time-code (ESC and its data character), M = FCT, N = N-Chars, fill = Null, which is the
  order of ECSS-E-ST-50-12C 5.5.6 a to e. \
  The queue starves only while H or M always has a ready
  unit at a boundary; that is a load assumption on the firmware (one FCT per eight N-Chars,
  rare time-codes), not a hardware limit.

| x_addr | Name | Access | Bits |
|---|---|---|---|
| 0x00 | CTRL | rw | {drop_two, drop_on, fill_two, fill_on, par_odd, par_on, rx_on, tx_on} |
| 0x01 | PSEL | rw | {pc[3:0], pf[3:0]} |
| 0x02 | MARK | rw | {0, 0, 0, m_two, m_on, mpos[2:0]} |
| 0x03 | LENA | rw | {LEN[1], LEN[0]} |
| 0x04 | LENB | rw | {LEN[3], LEN[2]} |
| 0x05 | TQL | rw | low 8 bits of the next queue value |
| 0x06 | TQH | w | queue {x_wd[1:0], TQL} (not taken when full or tx_on is 0: STAT bit 5); reads 0 |
| 0x07 | STAT | r, w1c [7:4] | {drop seen, fill sent, queue write not taken, parity error, symbol held, receiver stopped, entries[1:0]}.<br>Bit 5 is set by a `TQH` or `TUH` write that is not taken and cleared by writing 1 to bit 5 (an event in the same clock as the clearing write wins); reset and `clear` set it to 0.<br>`entries` counts the queue only (classes: `TUS`) |
| 0x08 / 0x09 | FAL / FAH | rw | fill symbol FA [7:0] / [9:8] |
| 0x0A / 0x0B | FBL / FBH | rw | fill symbol FB |
| 0x0C / 0x0D | DAL / DAH | rw | drop value DA |
| 0x0E / 0x0F | DBL / DBH | rw | drop value DB |
| 0x10 / 0x11 | DML / DMH | rw | drop mask DMASK |
| 0x12 | TUL | rw | low 8 bits of the next class symbol; 0 after reset and `clear`, kept when `tx_on` goes low (a setting) |
| 0x13 | TUH | w | {cls[1:0], more, 0, 0, 0, x_wd[1:0]}: {x_wd[1:0], TUL} into class cls (1 H, 2 M).<br>H: more = 1 is the first symbol of a two-symbol unit, more = 0 completes it (or is a one-symbol unit).<br>Not taken (STAT bit 5): cls 0 or 3; class M with more = 1 (M units are one symbol: a two-symbol unit such as a time-code goes to H); a class that already holds a ready unit (it is free again in the clock its unit is loaded); a first symbol into H while H is assembling; `tx_on` 0.<br>Reads 0 |
| 0x14 | TUS | r | {0, 0, H unit ready, H assembling, M unit ready, 0, 0, 0}; reset, `clear` and the clock after `tx_on` is 0 empty H, M and a due second symbol |
| 0x15 | CLS | rw | {0, 0, rank N[1:0], rank M[1:0], rank H[1:0]}: the lower rank goes first, equal ranks in the order H, M, N; 0 after reset and `clear` (H, M, N) |

The SpaceWire character layer is one setting of it: CTRL 0xFF, PSEL 0x11 (pf 1, pc 1), MARK
0x08 (marker at bit 0), LENA 0x39 (9 and 3), FA = DA = 0x007 (ESC as `1 1 1`), FB = DB = 0x001,
DMASK 0x3FF; a data byte d is queued as `d << 1`, a control code (T0, T1) as `1 | T0 << 1 | T1 << 2`.

Checks (`test/test_pe_sym.py` on `test/tb_pe_sym.v`, `make -f Makefile.sym`): 11 tests PASS.
SpaceWire settings against an encoder and decoder written from ECSS-E-ST-50-12C 5.4.3 (line
bits exact, first Null `0 1 1 1 0 1 0 0`, Nulls dropped, looped back unchanged; a wrong parity
on the third of three data characters passes only the first); four settings that are not
SpaceWire (g1 to g4: other parity ranges, marker positions 1, 2, 5, length maps with cut and
raised lengths, even and odd polarity, parity off) against the generic model, bit for bit on
transmit and symbol for symbol on receive, also with bit flips; boundary pair drop, single
drop and the length condition; fill single and pair; `s_sync` and clear; registers; class units
(`test_class_units`, SpaceWire settings: an FCT waiting in M and a time-code written after it
go out time-code first; ESC written alone is not sent until its data is written, and then the
two go back to back; writes not taken with STAT bit 5; `CLS` ranks; `tx_on` low inside a unit).
Controls (`test/controls_sym.sh`): 15 planted bugs, each caught (4 on the class units: ranks
ignored, a unit's second symbol not locked, an assembling unit ready, M taking two symbols). Formal
(`formal/run_formal_sym.sh`, `formal/pe_sym_props.sv`): off means outputs 0, at most two queue
entries, a fill starts only with the queue empty, `s_sync` leaves no history, nothing after a
parity error until `s_sync`; class units (U1 a unit's second symbol is the next load, U2 an H
unit is loaded only when complete, U3 the best rank is loaded at a unit boundary and fill only
with all classes empty, U4 H, M and the queue equal to shadows of the taken writes, U5 a
`TUH` write taken exactly when the shadow class has room, U6 all empty after `tx_on` low or
`clear`, U7 with H and M empty a boundary loads the queue); k-induction PASS, BMC 24 PASS,
3 covers reached, 10 planted bugs caught.

Area (`tools/area/area1.sh`, IHP typical, before the class units): 20,877 um^2, 183 flip-flops (the class units add 59 net, 242: H 23, M 11, the due second symbol 12, `TUL` 8, `CLS` 6, less `fph` 1) (settings 95, queue
and line 41, receive 30, outputs 13, sticky 4). For comparison the E5 model 11,712 um^2
(133 FF, no queue, no pair drop, fixed marker) and the removed SpaceWire line unit `pe_spw` 17,474 um^2.

## How it got here

The steps of the RTL are listed in [revisions.md](revisions.md). \
What concerns this unit:

- The unit was built alone first (`5baad777`, verified from 2026-11-12) and then added to the chip
  on `0346f7f`, on the development branch `int7_su`. \
  The RTL before that already had the tick
  generator (branch `int6_tick`); its `run_formal_iso.sh` run took 34 minutes in all.
- The RX FIFO had two entries at first, then eight, now sixteen; with two, the count byte was
  `{0, tx count[2:0], 0, rx count[2:0]}`.
- Older behaviour that is gone: `PINS` bits 7 and 3 had no function before 2026-11-24. \
  In table mode
  an `RXW` word timed the bits after the first from `wdata`. \
  An arm that was not taken left the old
  done, so `rxwait` read it as a new frame. \
  The line-mode receive limit was 64 bytes. \
  The CRC took 5
  clocks a byte and missed bytes at one byte every 4 clocks. \
  `crc ok` counted the last nibble only
  with `eend`. \
  Before STATUS revision `0x0B` a cancel kept done and len, and crc ok read 1 whenever
  the compare held. \
  The quiet flag rose one clock earlier before the retiming of `21645a1d`.
- The frame rules' rearm closed a combinational loop from `2050ed26` to `8101a224`; the board build
  found it. \
  The message of commit `8101a224` says that `SU_ALL` includes the `SLNK` cases; it does
  not.
- An earlier version of this page described the RXN tail bit count as the head entry's own.
- Formal run notes: planted bug 17 of `run_formal_por.sh` was "not applied" for a while because a
  change of core 1's `.run` expression had left its pattern behind. \
  The first ISO run (limit
  3,600 s) was stopped by hand at BMC step 10 after 19 minutes; the rerun with 14,400 s needed 31
  minutes for the whole BMC.
