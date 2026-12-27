# CAN firmware

![Timing diagram of TXD from the chip and RXD, the bus. Fields above: start, identifier 0x123, length 4, data DE AD BE EF, CRC. A red line marks the ACK bit, where TXD is high and RXD is low.](fig/wave_can.png)

*The chip sends a frame with identifier 0x123 and the four bytes DE AD BE EF at 125 kbit/s. \
At the ACK bit the chip sends recessive (1) and the bus is dominant (0): another node received the frame. \
The bus line is drawn green where it follows the chip and blue where only the other node can make it low. \
Recorded on an FPGA that holds the submitted RTL: the inputs of the simulated test were played into the chip, and its pins were recorded ([the data](fig/src/README.md#the-waveforms)).*

Two firmwares use the same pins: `firmware/can_gen.pe` (CAN 2.0A and 2.0B, the general
one) and `firmware/can.pe` (the first CAN 2.0A version, unchanged, with
its own test). This file first describes `can_gen.pe`; the part from
"CAN 2.0A firmware (`firmware/can.pe`)" on describes `can.pe`.
A third one, `can_ack_auto.pe`, is a receiver that finds the bit timing of the node that sends;
it has [its own page](../fpga/zcu104_demo/can_auto/README.md).

# CAN 2.0A/2.0B firmware (`firmware/can_gen.pe`)

Checked in simulation, and on an FPGA build of the chip against a CAN controller (see
"Board check" below). Standard (11-bit) and extended (29-bit)
identifiers, data and remote frames, automatic retransmission, error detection with
error flags, fault confinement (transmit and receive error counts, error passive, bus
off; section "Fault confinement" below), bit timing and a receive filter from the data
memory. \
It uses 520 words of program memory, with `ovc` in the second segment (words 512 and up),
so it needs the 1024-word program memory, and runs on both harts
(CTRL = 3, START1 = label `hart1`):

- Hart 1 is the bus engine. \
  It receives every frame on the bus, its own frames too, and
  sends the stored request when the bus is idle. \
  Per bus bit it samples, resynchronizes,
  destuffs, feeds CRC-15 with the `crc` instruction, tracks the fields (IDE, RTR, DLC)
  and stores the bits into the record buffer. \
  Sending, it inserts the stuff bits, takes
  the CRC field from the CRC register and reads every bit back at the sample point; the
  bookkeeping of a bit it sends runs before that readback (section Timing).
- Hart 0 is the host side. \
  It stores a transmit request from the host FIFO for hart 1.
  When hart 1 has finished a record, hart 0 copies it to its own buffer and frees the
  record buffer at once (about 100 ticks), then filters and forwards the copy.

The harts talk only through memory. \
Hart 1 never executes `rxb` or `txb`, so a slow host
cannot stall the bus timing (the old firmware could). \
The copy lets hart 1 take the next
frame 3 bits after the last one although the host needs longer than that to read 18
bytes (about 85 us at SPI clk/10 with STATUS polling, by calculation; the filter test
first failed because it looked after 80 us). If hart 0 still owns the record buffer when the next frame starts (the
host has not read the copy before yet another frame ended), that frame is received,
acknowledged and checked but its record is dropped, and the count OVR (data memory 23,
section "Overrun count" below) goes up by one. Pins and transceiver wiring are the
same as for `can.pe` (P0 = TXD, P1 = RXD, dominant = 0), see below; P0 stays released
(high impedance) until the chip first drives it, so the transceiver's TXD input needs a
pull-up.

## Settings (data memory, DATA_W before CTRL = 3)

All timer values are 16-bit, high byte first, in ticks (40 ns). \
The host converts the
bit timing into them; `settings()` in `test/test_can_gen.py` is the reference. \
With
BIT = ticks per bit, SP = ticks from the bit start to the sample point and SJW = the late
part of the resync window in ticks:

| Address | Name | Value | 125 kbit/s, SP 75 %, SJW 25 |
|---|---|---|---|
| 0, 1 | TS1 | SP - 6: edge or SOF to the sample | 144 |
| 2, 3 | WIN | BIT - SP + SJW - 4: sample to the end of the resync window | 71 |
| 4, 5 | RST | BIT - 7 - WIN: end of the window to the next sample | 122 |
| 6, 7 | TT1 | SP - 3: TX bit start to the readback at the sample point | 147 |
| 8, 9 | BIT | BIT: one bit time for the idle, EOF and error flag waits | 200 |
| 10 to 17 | FILT | four (value, mask) pairs for record data bytes 0 to 3, see Filter | all 0: accept all |
| 18 | TXREQ | must be written 0 | 0 |
| 19 | TEC | transmit error count, low byte (written by the chip; DATA_R at any time) | |
| 20 | TEC 256 | 1 once the transmit error count reached 256 (bus off) | |
| 21 | REC | receive error count, stops at 255 | |
| 22 | STATE | 0 error active, 1 error passive, 2 bus off | |
| 23 | OVR | records dropped because hart 0 still owned the record buffer, stops at 255 | |
| 24, 25 | TT2 | BIT - SP - 8: TX readback to the next bit start | 42 |

Hart 1 sets OVR (23) to 0 when it starts and 19 to 22 after the 11 recessive bits of the bus
integration, and again after a bus off; the host does not write them (`settings()` writes
0 there, which is the same). TT1 and TT2 depend on SP and BIT only: TT1 and TT2 time the
transmitted bits, and TT2 also the ACK of a received frame from the CRC delimiter's sample
to the slot start; TS1, WIN and RST are the receive settings. \
The transmit readback is separate from the
receive window, so a host must write TT1 as above and TT2 at 24 and 25; settings that
write only addresses 0 to 18 with TT1 = RST - 2 do not work with this firmware.

### Overrun count

A frame whose start finds the record buffer still owned by hart 0 (`nrec`: the status byte
at frame buffer 0x42 is not 0) is received, acknowledged and checked into the drop buffer,
and its record never reaches the host. \
This holds for an own frame too: its 0x81 record can
be dropped, and the host then finds the end of its request by TXREQ and OVR (section
"Host to chip: one transmit request", the rule there). Hart 1 counts each such record in OVR once, at the
end of the frame (after `fin` at the end of EOF, or at `ef7` after its error flags, so an
error frame and a frame that leads to bus off count too). The count is not in the SOF
path on purpose: on an own frame the drop branch is one of the two longest paths between a
`tsetr` and the `twait` of a readback, 32 instructions from the SOF `tsetr` (`nrec`, the
bookkeeping of the SOF bit and the choice of the next one), which TT1 = SP - 3 allows from
SP = 36 ticks on, the transmit limit (docs/petime.md, the rule; section Timing); the four
instructions of a count would raise that limit to 40 [calculated]. \
At the end of the frame the
intermission wait follows, which only starts a few ticks later. \
The host reads OVR with
DATA_R at any time; it cannot clear it while the harts run (DATA_W is dropped then), so
it keeps the last value it read and takes the difference.

The constants 6, 4 and 7 (receive) and 3 and 8 (transmit) are the instruction path lengths
of this firmware between a timer event and the `tsetr` that starts the next one, so that
the RX bit period with and without an edge is exactly BIT, a resync puts the sample SP ticks
after the edge, the TX readback is at the sample point and the TX bit period is exactly BIT.
A frame received at +-1 % and a frame sent and decoded by the model at the nominal rate
check these numbers in the test; the two-chip test of [can_j7.md](can_j7.md) measures the
readback point to the clock.

There are no `.equ` defaults for the settings: the host always writes them. \
Soft reset
keeps the data memory and the frame buffer, so a restart without DATA_W reuses the last
settings; TXREQ (address 18) must be 0 at start. \
The record status byte (frame buffer
0x42) is cleared by the hardware reset or by hart 0 when it copies the record; a soft
reset in the 100 ticks between the end of a frame and that copy would leave it set.

Runtime variables live in the frame buffer: 0x21 to 0x24 (hart 1; 0x24 holds a stuff bit
the transmitter sends next), the request at 0x30 to
0x3C, the record at 0x40 to 0x51, the drop buffer at 0x60 to 0x71 and hart 0's copy at
0x74 to 0x85. \
Ethernet and the capture must stay unused.

## Host framing

### Host to chip: one transmit request

`k`, then `k` bytes: the frame bits SOF .. last data bit, destuffed, packed MSB first,
the last byte padded with zeros (k = 3 to 13). \
Bit 7 of the first byte is SOF and must be 0. \
The bits
are exactly the frame layout of the specification:

- standard: SOF, ID10..ID0, RTR, IDE = 0, r0, DLC3..DLC0, data (19 + 8 x n bits)
- extended: SOF, ID28..ID18, SRR = 1, IDE = 1, ID17..ID0, RTR, r1, r0, DLC3..DLC0, data
  (39 + 8 x n bits)

n = 0 for a remote frame (RTR = 1, any DLC), otherwise min(DLC, 8). \
`request()` in
`test/test_can_gen.py` builds it. \
The chip computes CRC-15 and the stuff bits.

Hart 0 takes a request only when none is in flight (TXREQ = 0). \
Hart 1 sends it at the
next bus idle and repeats it after a lost arbitration or any error until it is
acknowledged; the record of the acknowledged frame (status 0x81) clears TXREQ. \
A host
sends the next request after it has read status 0x81, or after the rule below found the
request done. \
The record of an own frame is dropped like any other when the frame starts
while hart 0 still owns the record buffer (section "Overrun count"): at 500 kbit/s with a
request arriving while the chip receives, hart 0 reads the request bytes with blocking
`rxb` and the chip starts its frame 3 bits after the other node's EOF, so the 0x81 record
of an acknowledged frame can be lost (`test/test_can_b500.py::test_b500_host_during_rx`:
4 of 12 request points, at 20, 40, 50 and 60 bits into the other node's frame, each with
TXREQ 0 and OVR one higher). Rule for the host: if no 0x81 record has come within
twice the longest frame (160 bits with worst stuffing, the tail and the intermission, so
640 us at 500 kbit/s), read TXREQ (address 18) and OVR (address 23) with DATA_R; TXREQ = 0
with OVR above the value read before the request means acknowledged, record dropped;
TXREQ not 0 means the frame is still in flight (arbitration, errors), so keep waiting. \
A frame that never gets an ACK is
repeated forever; the host stops it with a soft reset.

### Chip to host: one record per frame on the bus

18 bytes, always: `end`, `left`, `status`, then 15 bytes of the frame bits as
received, destuffed, from SOF on, MSB first. \
`end` is the chip address of the last
(partial) byte: `end - 0x43` bytes are full, then `8 - left` bits sit in the low bits of
the next byte, so the bit count is `8 x (end - 0x43) + 8 - left`. \
A complete frame ends with
the 15 CRC bits and the CRC delimiter, so it carries 19 + 8 x n + 16 (standard) or
39 + 8 x n + 16 (extended) bits. \
`record_bits()` in the test splits a record.

| Status | Meaning |
|---|---|
| 0x01 | received frame of another node, CRC good, delimiter recessive, ACK sent, ACK delimiter and EOF recessive |
| 0x81 | own frame sent and acknowledged (TXREQ cleared, request done) |
| 0x21 | own frame lost arbitration; the record is the winning frame, received good (the request is repeated) |
| 0x02 | stuff error (six equal bits) |
| 0x03 | CRC error, or a dominant CRC delimiter (no ACK sent) |
| 0x04 | form error: dominant ACK delimiter or EOF bit |
| 0x85 | bit error in an own frame (read back recessive for dominant, or dominant for recessive after the arbitration field or at a stuff bit) |
| 0x86 | ACK error: own frame not acknowledged |

Bit 7 = own frame, bit 5 = own frame lost arbitration; the low bits are the result
(1 good, 2 stuff, 3 CRC, 4 form, 5 bit, 6 ACK). \
Every error record is followed by the
error flag on the bus. \
0x84 is also possible for an own frame (dominant ACK delimiter
or EOF bit; anything earlier in an own frame is a bit error), and 0x22 to 0x24 for
errors in the winning frame after a lost arbitration.

## Receive filter

A good frame of another node (status 0x01) is forwarded only if, for i = 0 to 3,
`(record byte i xor FILT[2i]) and FILT[2i+1] = 0`. \
Record bytes 0 to 3 are frame bits 0 to
31: SOF, ID10..ID0, RTR, IDE, r0, DLC, first data bits for a standard frame;
SOF, ID28..ID18, SRR, IDE, ID17..ID0 for an extended frame. \
So one mask/value pair
covers an 11-bit identifier plus IDE, or a 29-bit identifier plus IDE (`filt_for()` in
the test). A mask of 0 accepts everything (the default). The chip ACKs every good frame
whether or not it passes; own frames, lost-arbitration records and error records always
reach the host.

## Errors and error frames

| Error (CAN 2.0 B error detection) | Detected | Error flag starts |
|---|---|---|
| Bit error | own frame: read recessive for dominant anywhere, dominant for recessive after the arbitration field (from IDE of a standard frame, from r1 of an extended one) and at any stuff bit | next bit start |
| Stuff error | sixth equal bit from SOF to the end of the CRC sequence, also the stuff bit after the CRC | at once (inside the next bit) |
| CRC error | CRC register not 0 after the last CRC bit (since 2026-11-18; before: not 0x4599 << 1 after the CRC delimiter) | at the ACK delimiter (the standard says: after it) |
| Form error | dominant ACK delimiter or EOF bit (receiver: the last EOF bit is not checked); a dominant CRC delimiter is reported as CRC error | at once |
| ACK error | own frame: no dominant level in the ACK slot | at once |

While error active the error flag is six dominant bits; while error passive it is a
passive error flag (the chip drives nothing and waits for six equal bits, see Fault
confinement). Then the chip waits for the bus to turn recessive (the flags of other
nodes); that first recessive bit, 7 more delimiter bits and 3 intermission bits follow
(11 bits: the 8-bit error delimiter of Bosch 2.0 Part A 3.1.3 and the 3-bit
intermission). A dominant level in these 11 bits is
taken as the next SOF. \
An error flag of another node shows as a stuff error (six
dominant bits) and is answered with the chip's own flag.

## Timing

Receiving, at the sample point hart 1 reads RXD twice, one tick (40 ns) apart: into the bus history
(stuffing) and into the byte (data and CRC); an edge inside those 40 ns could give the
two different values, as in the old firmware. \
Then it runs `proc` for the bit. \
`proc` takes at most 24 instructions (end of the
header of a data frame with DLC 0); the CRC update is one `crc` instruction instead of
the 12 the old firmware needed. \
Per bit:

- Receive: sample; after a recessive sample `waitp.to` watches for a recessive to
  dominant edge from 9 ticks after the sample to the end of the window (BIT - SP + SJW
  after the sample). An edge restarts the bit time, the next sample is SP after it
  (unlimited jump inside the window); no edge: the next sample is BIT after the last.
  `proc` runs after the window, so RST >= 28 ticks: **SP - SJW >= 31** and SP >= 34 ticks.
- An edge later than the window is not used at all (the standard would still correct by
  SJW), so the late window must cover the whole drift between two falling edges: up to
  10 bits (stuffing) times the sum of both clock errors. \
  **SJW >= 10 x (tolerance of
  both nodes) x BIT**, about 10 % of a bit for a node 1 % slow. Measured: SJW 12 ticks
  (6 %) at 125 kbit/s loses sync with a -1 % transmitter (the first falling edge after
  SOF comes 8 bits later, 16 ticks late); 12.5 % passes. Early edges (a faster node) are
  always seen because the window starts right after the sample.
- Transmit: drive at the bit start, the bookkeeping of the bit as sent and the choice of
  the next bit, the readback at the sample point (the bus level SP ticks after the TXD
  edge), compare, the next bit start: **SP >= 36** and **BIT - SP >= 10** ticks, whatever
  SJW is (subsection below). \
  With chip B of [can_j7.md](can_j7.md) lengthening a dominant
  pulse on a recessive bit, the chip judges the bus level 3000 ns after its own TXD edge
  (250 kbit/s, SP 75 %), 2880 ns after the bit start at the bus.
- ACK of a received frame: from the slot start (subsection "Receive: the ACK from the slot
  start" below). The CRC is checked at the last CRC bit, the delimiter is sampled at SP, and
  a recessive delimiter is followed by the ACK BIT - SP + 1 ticks after that sample, until
  the end of the slot + SJW.
- The EOF, intermission and error flag waits (`rwt`) are counted in BIT periods with 5
  ticks extra per bit (they only need to be at least as long); the bit after them, loaded by
  the `tsetr` of `ifs` (the last intermission bit, waited in `idl` or `txw`), is BIT + 1 tick
  from the end of the last `rwt` bit; after it the idle loop looks at RXD once per pass.

Bus integration: 11 recessive bits after start. \
A pending request is sent after the
3 intermission bits; a dominant level during the intermission is taken as SOF.

### Bus idle and the SOF (2026-11-18)

A SOF taken late puts the whole frame late on the chip's bit grid: the hard sync sample
falls SP + the delay after the edge, and the resynchronization corrects an early edge by
3 ticks at most (the window opens 9 ticks after a recessive sample). \
At 500 kbit/s
(BIT - SP = 12 ticks at SP 38) a delay of about 10 ticks puts the first sample into the
first identifier bit: the KD240's 0x328 recorded as 0x628 with a CRC error (the board
session, 2026-11-18), 0x325 as 0x645 in `test_b500_sof_race`.

Until 2026-11-18 the chip had two places where that could happen:

- Bus idle: one `rwt` bit per pass (`idle`, `ifs`, the request test, `tsetr` again); after
  each bit end 12 instructions ran before `waitp` watched RXD again, so a SOF there was taken
  up to 12 ticks late.
- A request held at the end of the intermission: 10 instructions from the end of the last
  intermission bit to `low TXD`, RXD not read; a node SOF in them was missed and the chip
  sent its own SOF up to 10 ticks after the node's, on its own grid (a transmitter does not
  resynchronize), and after the lost arbitration received the node's frame on that grid.

From 2026-11-18 to 2026-12-23 (`idl`, `txw` in `can_gen.pe` of `854752a2`, MD5 `1ce65447`,
SHA-256 `e42ba711`) the firmware was written for a timer that runs on without `tsetr`, each
`twait` and `waitp.to` ending one period after the last. \
That holds for `twait`, which reloads
the period when it ends, but not for `waitp.to`: a `.to` wait that gives up leaves the count at
its end and loads nothing (`src/pe_core.v` 406 and 608-610; [architecture.md](architecture.md),
the `waitp` row), so the next `.to` wait gives up at the next tick. After the r4 bits of `rwt`
in `ifs` the waits of `idl` and `txw` therefore ended at once: the idle loop polled RXD, one
look per pass with the 4 instructions of the request test between two looks (the latencies in
the table below are those of that poll), and a held request went out a few ticks after the end
of the second intermission bit instead of the third. \
Measured with `test_can_gen_sof_gap` on
that firmware (bits from the end of the frame before to the chip's SOF on the bus; spec
minimum 3 after a received or an own frame, 8 + 3 after an active error flag's end, 3 + 8 after
an own frame while error passive):

| Rate | After a received frame | After an own frame | After an error flag | Error passive |
|---|---|---|---|---|
| 125 kbit/s | 1.665 | 2.560 | 10.650 | 10.780 |
| 250 kbit/s | 2.240 | 5.220 | 11.300 | 11.560 |
| 500 kbit/s | 3.280 | 9.540 | 12.600 | 13.120 |

The work between the end of the frame (or flag) and `ifs` lengthens every gap by a fixed number
of ticks, more bits at a higher rate, which is why 500 kbit/s and the error paths at 250 kbit/s
passed; after an own frame at 250 and 500 kbit/s the gap is that of hart 0 storing the next
request, not of the count. \
So the chip
started its frame inside the intermission, against "no SOF during it" (Spec references, 3.1.5;
line 922 of this file). `tools/tmo_lint.py` reported the path (`ifs` -> `idl` -> `txw`), and
nothing measured it before: `test_can_fc_ack_errors` bounds the gap after an error, which is
long enough at 250 kbit/s because of the work between the flag and `ifs`.

Now (2026-12-23): `ifs` loads one more bit with `tsetr r5, r6` after `rwt` returns by timeout
(r5:r6 = BIT, read by `rwt`; the other callers of `rwt`, lines 116, 262 and 267 before the
change, are not affected). The first pass of `idl` waits that bit with RXD watched: it is the
third intermission bit, or the last bit after an error flag's delimiter. \
A request found in it
goes out at its end (`txw`), and a node SOF in it is taken as SOF (`jnz sof`; Bosch 2.0
Part A 9.1 as recorded in Spec references: a dominant bit in the third intermission bit is a
SOF). From the second pass on the count is at its end again and each `waitp.to` of `idl` looks
at RXD once, the poll of the table. \
After a received frame the count before `ifs` is 3, not
2: the receiver's `rwt` after its ACK counts the ACK delimiter and 6 EOF bits (the last EOF bit is
not checked), so the last EOF bit is the first of those 3; after an own frame it stays 2 (the
transmitter's `rwt` of 8 has all 7 EOF bits). Without that bit the SOF after a received frame
still came 2.645 bits after the EOF at 125 kbit/s with the `tsetr` alone (measured, below). \
The
words of the `tsetr` and of that `addi` came from `ovc`, moved to segment 1
(`.org 512`; `call ovc` assembles as an `lcall`, one word as before): 520 words, hart 1 at 45.
The program memory has 1024 words, and the host loaders write them all
(`host/pehost/chip.py` `prog_write`, up to word 1023; `fpga/zcu104_demo/host/asm_demo.py` and
`can_sp.py` take the image as assembled; an FPGA bit of an earlier 512-word RTL cannot
run it). `test_can_gen_sof_gap` on the fixed firmware (RTL, Icarus Verilog 13.0, cocotb 2.0.1,
618 s for it and `test_can_gen_sof_third_bit`, both PASS; on the old firmware both FAIL):

| Rate | After a received frame | After an own frame | After an error flag | Error passive |
|---|---|---|---|---|
| 125 kbit/s | 3.670 | 3.545 | 11.630 | 11.765 |
| 250 kbit/s | 4.250 | 5.200 | 12.260 | 12.530 |
| 500 kbit/s | 5.300 | 9.500 | 13.520 | 14.060 |

This fix is checked in simulation only. \
On the board (section "Board check") only the gap at
125 kbit/s is to be replayed, on 2026-12-23; the board results there are of the firmware before
the fix.

The two other fixes looked at, with the `tsetr` alone: a `tsetr` as the first line of `idl` (every
idle pass a full bit, the idle loop 5 instructions) and the counts back to 3 and 11 (no new word,
as before `854752a2`), gave after a received frame at 125 kbit/s 2.645 and 2.690 bits (2.645 for
the `tsetr` in `ifs` as well), so each needed the third counted bit too; the first was not run
with `test_b500_sof_latency`. \
`test_b500_sof_latency` on
the counts of 3 and 11: idle 2.2 .. \
7.0 / 2.0 .. \
6.8, forwarding 2.2 .. \
7.0 / 2.1 .. \
6.8, a node
SOF taken with a request held 4.0 .. \
10.8 / 3.2 .. \
9.2 ticks, the values of `854752a2`; the
`tsetr` in `ifs` takes that node SOF in 2.2 .. \
3.0 ticks, because it falls in the bit `txw`
waits, and was kept. \
From the idle
loop the path from the edge to the hard sync `tsetr` is the same 4 instructions as after a
resync edge (`rxe`); from `rwt` (a SOF in the first intermission bits) it stays 6, 2 ticks
later.

Measured with `test_b500_sof_latency` of `60a6f42` (RTL, hart 1's PC; ticks from the fall
of the chip's RXD pin to hart 1 at `sof`; RXD delay 0; the column "Before" is the same test
on the firmware before the change, `CAN_GEN_FW`; it fails there). The last column is the same
test on the firmware of 2026-12-23 (the `tsetr` in `ifs` and 3 bits counted after a received
frame, 520 words; RTL, Icarus Verilog 13.0, cocotb 2.0.1, one simulation on the second PC, 1,669 s
inside the module run below; the `tsetr` alone gave the same values, 2,268 s):

| Path (node -0.79 % / +0.79 %) | Before (firmware of `54d4fe8`) | 2026-11-18 (`60a6f42`) | 2026-12-23 (`tsetr` in `ifs`) |
|---|---|---|---|
| Bus idle, no request, 64 SOF phases | 4.2 ..<br>16.6 / 4.0 ..<br>16.8 | 2.2 ..<br>7.0 / 2.0 ..<br>6.8 | 2.2 ..<br>7.0 / 2.1 ..<br>7.0 |
| Bus idle while hart 0 forwards the previous record, 64 phases | 4.2 ..<br>16.4 / 4.0 ..<br>16.1 (61 of 64 reached `sof`) | 2.2 ..<br>7.0 / 2.1 ..<br>6.8 | 2.2 ..<br>7.0 / 2.0 ..<br>6.9 |
| A request held, the node's SOF taken (`rwt` of the intermission, `idl`, `txw`) | 4.8 / 4.2 (3 cases each) | 4.0 ..<br>10.8 / 3.2 ..<br>9.2 (11 and 10 cases) | 2.4 ..<br>3.0 / 2.2 ..<br>2.6 (11 and 10 cases; the node SOF now falls in the bit `txw` waits) |
| A request held, the chip's own SOF first: its TXD that many ticks after the node's SOF on the bus | at most 10.8 / 10.2 (16 cases each) | at most 3.0 / 2.0 (10 and 11 cases) | at most 3.0 / 2.0 (10 and 11 cases) |

The shortest values are the path itself: the synchronizer and the instructions from the
`waitp` that saw RXD fall to `sof` (2 from `idl`, 4 from `rwt`). \
Before, a frame was
recorded with its identifier shifted when hart 1 reached `sof` 15 ticks or more after RXD fell
at -0.79 %, 13 or more at +0.79 % (3 and 5 of the 62 phases of the idle bit; a probe on the
old firmware, RXD 0 ns), the KD240's frames on the board, and a node frame that started
while the chip went for its own SOF was misread at +0.79 % (status 0x22). \
The longest value
left is a SOF in the second intermission bit (`rwt` re-arms its timer each bit,
5 instructions, and its path is 2 longer): 10.8 and 9.2 ticks, 3 to 4 ticks below those
limits; no case of the race failed. \
The race and the phases pass at RXD delays of 0, 120
and 240 ns (a delay moves the SOF and the samples alike).

### A node that starts first (2026-12-26)

A CAN controller with a frame ready starts it exactly three bits after the end of the frame before, as the
standard asks (Bosch CAN 2.0 Part A, 3.1.5). \
So two nodes that wait start together, and the lower identifier wins.
`can_gen.pe` needs a little longer: 3.67 bits at 125 kbit/s, 5.3 at 500 (the table above). \
A controller that sends
without a pause therefore always starts first, and `can_gen.pe` then receives that frame and tries again after it.
It never takes part in an arbitration against such a node, and its own frames go out only when the other side pauses.
Nothing is lost, but an urgent frame waits for all the others.

Our simulations had not shown this, because there the chip and the model were made to start together. \
The CAN
controller of an STM32G474 on a full bus showed it. \
[`can_gen_join.pe`](../fpga/zcu104_demo/g474_units/chip/can_gen_join.pe)
is a copy that starts together with the other node: 32 words more, no change to the chip. \
When that node starts first and
a frame is waiting, the chip sends its own start in the same bit, and the arbitration decides. \
The copy also counts the frames that won against it.

- **In simulation** the copy passes 23 of the 25 cases that the repository has for `can_gen.pe`. \
  The other two ask for the
  giving way itself; changed copies of them pass ([tests](../fpga/zcu104_demo/g474_units/sim)).
- **On the board**, against that controller: on a CAN bus without a pause both sides often start together, and the lower identifier has to win. \
  In these contests the chip lost 913, 2,410 and 1,062 times at 125, 250 and 500 kbit/s, and it won at least 248, 175 and 303 times. \
  The lower identifier won each time: the microcontroller checked that for the frames of the chip, and our host for the losses that it saw. \
  No frame was wrong or lost, and no
  error was counted on either side. \
  With `can_gen.pe` on the same frames the chip competed not once ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)).

`can_gen.pe` itself stays as it is, because the results of this page were measured with it. \
On a bus that is never quiet, use the copy.

### Receive: the ACK from the slot start (2026-11-18)

The KD240's CAN controller at 500 kbit/s (sample point 0.714) did not see the chip's ACK and
repeated its frame without end (the board session, 2026-11-18): the ACK started at 0.64 to
0.71 of the slot (`test_b500_ack_grid` on the firmware before, node rates -0.79, 0 and
+0.79 %, 32.4 to 35.1 ticks after the slot start). The receive path now decides the ACK at
the last CRC bit and drives it from the slot start (`rcc`, `rcd` in `can_gen.pe`):

1. `pda` of the last CRC bit (field event 4, during the next bit): own frame (MODE bit 7) as
   before; a receiver checks for a stuff bit next (it goes through the loop first and `pst`
   comes back here, `ps2`) and for a good CRC (register 0 after the last CRC bit). A CRC
   error goes on through the loop as before (no ACK, flag after the slot).
2. `rcd`: the delimiter's sample (`smp`, SP after the bit start). \
   Dominant: the loop as before
   (a CRC error). \
   Recessive: a `tsetr` of TT2 = BIT - SP - 8 seven instructions after the
   sample, a `twait`, and `low TXD`: BIT - SP + 1 ticks after the sample (13 at 500 kbit/s
   with SP 38), one tick after the bit start of the chip's bit grid.
3. The delimiter's bookkeeping then runs as after an edge (`rxe`, TS1); `ev5` sees r7 = 0x81
   (ACK on) and keeps the ACK to the end of the slot + SJW (`ev5a`), 2 ticks longer than
   before; 0x80 is a CRC error or a dominant delimiter.

Path lengths: from the `tsetr` before the last CRC bit's processing to the delimiter's
sample, 26 instructions (the `call` of `proc`, 11 to the field event, MODE 5, stuff 4, CRC 4,
`call smp`), within RST - 1 = 27 at the receive limit SP - SJW = 31, so the receive budget is
unchanged; after a stuff bit, 18. \
From the TT2 `tsetr` to its `twait`: none (TT2 >= 1).

### Transmit: readback at the sample point (2026-11-18)

The transmitter does the work of a bit before it reads the bit back (`tdb`, `thb`, `tsb`,
`tbc` and the tails after them in `can_gen.pe`):

1. Bit start (a `twait` ends): `shout` drives the bit on TXD; 3 ticks later a `tsetr`
   starts TT1 = SP - 3.
2. The bit as sent is read from the TXD pin into the bus history and the byte, and `pda`
   (`proc` without its stuff-bit test) counts it, feeds it to the CRC, stores a full byte
   and follows the fields. \
   Then the next bit is chosen: a stuff bit when the five bus bits
   up to this one are equal (its value goes to frame buffer 0x24), the top bit of the CRC
   register in the CRC field, otherwise the next request bit (r7 bit 7; `shout` rotates
   r7). A stuff bit only enters the bus history. All this assumes that the bit is read
   back as sent.
3. Readback: the `twait` of TT1 ends and the next instruction reads RXD, SP + 1 ticks
   after the `shout`. \
   Through the two-flop pin synchronizer it takes the bus level of
   2 clocks before, SP ticks after the TXD edge: the configured sample point counted from
   the bit as the chip drives it. \
   With a transceiver loop delay d that is SP - d after the
   bit start at the bus; the chip has no measure of d.
4. Four instructions compare TXD with RXD, three start TT2 = BIT - SP - 8, before a stuff
   bit one more loads it from 0x24, and the next `twait` is the next bit start.

Each readback tail serves one kind of bit, chosen in step 2 from the field counters, so a
difference needs no further test:

| Tail | Bit read back | Dominant read, recessive sent | Recessive read, dominant sent |
|---|---|---|---|
| `trH`, `trSH` (a stuff bit next) | the arbitration field: SOF, identifier, RTR; SRR and IDE of an extended frame | lost arbitration (`tlo`) | bit error |
| `trD`, `trSD` (a stuff bit next) | control field (IDE of a standard frame, r1, r0, DLC), data, CRC, CRC delimiter (read in `ttl`), every stuff bit | bit error | bit error |

Lost arbitration (`tlo`): the bookkeeping counted a recessive bit that was dominant.
`tlo` waits for the next bit start, starts the receive timer so that the next sample
falls where the readback would have been, and corrects what the bookkeeping did with the
recessive bit: bit 7 of the bus history, bit 0 of the byte, the byte already stored if the
bit completed one, the CRC (fed with 1 instead of 0, the register is the generator 0x8B32
away from the right value, so it is XORed with it), and the header length if the bit was
IDE (the extended frame the chip sent has 25 more header bits, the standard frame that won
has 5). Then it receives the rest like the receive path (record status 0x21).
Bit error: the error flag starts at the next bit start, as before (`tbe`); while it runs,
`bun` takes the bit back out of the record (byte, bit count, and the record pointer if the
bit had completed a byte), unless it was a stuff bit, which is never counted (the five bus
bits before it are equal). So the record of a bit error ends after the bits before the bit
in error, as it did before the change.

Budget (one tick per instruction, `jtab` and taken branches included; counted from the
source with the rule of [petime.md](petime.md): n instructions between a `tsetr` of period P
and the next `twait` fit if n <= P - 1):

| From | To | Longest path | Instructions | Needs |
|---|---|---|---|---|
| TT1 `tsetr` | readback `twait` | end of the header of a DLC 0 frame (`pda` 23, the field event and the DLC test) with a stuff bit next (its value and the tail by field: 6) | 3 + 23 + 6 = 32 | TT1 >= 33: **SP >= 36** |
| SOF `tsetr` | first readback `twait` | `nrec` with the drop buffer (16 with the call), MODE (3), the SOF bit (3 + 7), the choice (3) | 32 | the same |
| readback | TT2 `tsetr` | compare (4), TT2 (2) | 6 | fixed, in TT2 = BIT - SP - 8 |
| TT2 `tsetr` | bit start `twait` | a stuff bit next (reload from 0x24), or a bit error (r7 = 5) | 1 | TT2 >= 2: **BIT - SP >= 10** |
| TS1 `tsetr` of `tlo` | receive sample `twait` | the corrections with a stored byte, `pnx`, `jmp rxs`, `call smp` | 23 | SP >= 30 |

`pda` is at most 23 because a field event and a completed byte never fall on the same bit:
bytes end at destuffed bits 8m - 1, the events at 13, 18 or 38, 18 + 8n or 38 + 8n,
33 + 8n or 53 + 8n and 34 + 8n or 54 + 8n [calculated]. \
`tools/petime.py` on a copy of the
firmware with the settings as constants (500 kbit/s, SP 38) reports `VIOLATION
(worst-path)` at transmit `twait`s with 35 to 37 instructions: it follows `jtab r4` to all
256 targets and joins a completed byte with a field event. \
The firmware before this change
gets the same kind of report at 250 kbit/s (38 instructions in the 37 of its bit start)
where it sent every frame in time. \
So the budget above is the hand count, and
`test_can_gen_limit` checks both edges of it in simulation (Measured rates).

### Measured rates

`test_can_gen_rates` (SP 75 %, SJW 25 / 16 / 22 / 6 / 3 ticks at 125 k / 250 k / 333.3 k / 500 k / 1 M) and
`test_can_gen_limit`, 2026-11-18, the firmware with the transmit readback at the sample point
(RTL, Icarus Verilog 11.0, cocotb 2.0.1). \
TX: the chip sends a standard and an extended 8-byte frame, the
model decodes at the nominal rate and ACKs (the 500 kbit/s probes at SP 35 to 41 send the
four frames of LONG_FRAMES, which take the longest transmit paths). RX: the model sends both
frames at +1 % and -1 %, samples at 75 % of its own bit (also the ACK slot). \
PASS means
records correct, ACK seen, and the late flag of hart 1 clear.

| Rate | BIT, SP, SJW (ticks) | SP (TX needs 36) | BIT - SP (TX needs 10) | SP - SJW (RX needs 31) | TX | RX +-1 % | ACK start in the slot since 2026-11-18 (before) |
|---|---|---|---|---|---|---|---|
| 125 kbit/s | 200, 150, 25 | 150 | 50 | 125 | PASS | PASS | -1.3 to 7.0 % (22 to 31 %) |
| 250 kbit/s | 100, 75, 16 | 75 | 25 | 59 | PASS | PASS | 1.7 to 10.0 % (39 to 48 %) |
| 250 kbit/s | 100, 75, 12 | 75 | 25 | 63 | PASS (FAIL, late, before 2026-11-18) | PASS | 1.7 to 10.0 % (35 to 44 %) |
| 333.3 kbit/s | 75, 56, 22 | 56 | 19 | 34 | PASS | PASS | 2.7 to 11.7 % (61 to 71 %) |
| 357 kbit/s | 70, 52, 22 | 52 | 18 | 30 | PASS | PASS with the two test frames (FAIL before the ACK change: no ACK); the longest receive path is not in them | 3.8 to 12.3 % (none) |
| 500 kbit/s | 50, 38, 6 | 38 | 12 | 32 | PASS (FAIL before: late, frame broken) | PASS | 6.6 to 15.5 % (62 to 72 %) |
| 500 kbit/s, TX only | 50, 35, 6 | 35 | 15 | | FAIL (late; the frames right) | | |
| 500 kbit/s, TX only | 50, 36, 6 | 36 | 14 | | PASS | | |
| 500 kbit/s, TX only | 50, 40, 6 | 40 | 10 | | PASS | | |
| 500 kbit/s, TX only | 50, 41, 6 | 41 | 9 | | FAIL (late; the model saw a dominant ACK delimiter) | | |
| 1 Mbit/s | 25, 19, 3 | 19 | 6 | 16 | FAIL (late, frame broken) | FAIL | |
| 125 kbit/s, SP 62.5 % | 200, 125, 12 | 125 | 75 | 113 | PASS | FAIL at -1 % (SJW < drift) | |

So the limits are: transmit from SP = 36 ticks to SP = BIT - 10 ticks, whatever SJW is, and
receive with SP - SJW >= 31 ticks [calculated] and a SJW that covers the drift: of the standard rates
125, 250 and 500 kbit/s both ways at a 75 % sample point (500 kbit/s from SP 72 % to 80 %
for sending, the measured edges SP 36 and 40 of 50 ticks), and 333.3 kbit/s; 1 Mbit/s
(25 ticks) neither way. \
Until 2026-11-18 sending needed BIT - SP + SJW >= 40 ticks and
stopped at 333.3 kbit/s. \
Until 2026-11-18 the ACK started as late as 72 % of the slot at
500 kbit/s (+1 % transmitter, the last column): a transmitter sampling at 75 % or later saw it,
one sampling earlier did not (the KD240 at 0.714). \
Since then it starts at the slot start
(section Timing); measured with `test_b500_ack_grid` at 500 kbit/s, node bit 2.016 us, 6
frames per node rate, start and end of the chip's ACK on the bus in node bits from the node's
slot start (2026-11-18, commit eff7f5a; the last column of the table above is from the same
day's `test_can_gen_rates` and `test_can_gen_limit`, model 1 % fast and 1 % slow, sampling at
75 %):

| Bus to RXD delay | node -0.79 % | node 0 % | node +0.79 % |
|---|---|---|---|
| 0 ns (default bench) | 0.087 ..<br>0.099 to 1.179 ..<br>1.190 | 0.120 to 1.220 | 0.118 ..<br>0.144 to 1.227 ..<br>1.252 |
| 120 ns (`CAN_RXD_NS=120`) | 0.147 ..<br>0.159 to 1.238 ..<br>1.250 | 0.180 to 1.280 | 0.179 ..<br>0.204 to 1.287 ..<br>1.313 |
| 240 ns (`CAN_RXD_NS=240`) | 0.206 ..<br>0.218 to 1.298 ..<br>1.310 | 0.240 to 1.340 | 0.239 ..<br>0.265 to 1.348 ..<br>1.373 |

Every ACK covers sample points 0.714 and 0.75 and ends before the node samples its ACK
delimiter (1.714). \
With no RXD delay the start is the chip's 1 tick after its slot start,
the 120 ns loop from TXD to the bus and the input sampling of RXD; each 120 ns of RXD delay
moves start and end 0.06 node bits later. \
At 125 kbit/s a node 1 % slow sees the ACK start
1.3 % of its bit (100 ns) before its slot start: the chip's bit grid runs ahead of the node's
since the last edge it synchronized on. \
The node has sampled its CRC delimiter long before
(at its sample point), so the early start costs nothing; it only resynchronizes on that edge.

The receive budget did not change: 357 kbit/s (SP - SJW = 30) now receives the two test
frames (DLC 8), which it failed before only for want of an ACK, but the longest receive
path (the end of the header of a frame with DLC 0, 24 instructions in `proc`) still needs
SP - SJW >= 31 [calculated, not run at 30]. \
The error paths were run at 250 kbit/s only (`test_can_gen_errors`, `test_can_fc`,
`test_can_j7`). After an error flag of an own frame, `eff` runs 36 instructions between the
TS1 `tsetr` and the `waitp.to` of the first sample after the flag, which is in time from
SP = 43 ticks on; below that (500 kbit/s at SP 36 to 40) that sample is taken up to 7 ticks
after the sample point [calculated, not run]. \
This path is the same as before the change.

Why: receiving needs 28 ticks between the end of the window and the next sample (24 of
them in `proc`). Sending needs 36 ticks from the bit start to the readback (the bookkeeping
of the bit and the choice of the next, 32 instructions on the longest path) and 10 from the
readback to the next bit start (the compare and the timer, 8 on the longest path); the
two parts of a bit are separate, so a bit of 46 ticks is the shortest for sending, and the
receive budget is counted from the receive window as before.

### Board check (2026-11-17)

**Firmware of these results (2026-12-23).** Every `can_gen.pe` result in this file before the
intermission fix of 2026-12-23, in simulation and on the board against the KD240 (this section,
`fpga/zcu104_demo/logs`, `evidence/board_retest_submitted_0eeefc8d_20261123`), was obtained with
the firmware before it: `can_gen.pe` of commit `854752a2` (MD5 `1ce65447`, SHA-256 `e42ba711`,
git blob `93c42fe9`; the `fe85164` of the board records) or an earlier one. They stand as
recorded. \
In that firmware the chip's SOF after a received frame went out 2.24 bits after the
EOF at 250 kbit/s (1.665 at 125, 3.28 at 500; section "Bus idle and the SOF"), inside the
intermission; the board runs did not measure that gap. \
The fixed firmware was replayed on the
board on the v2 bit (2026-12-23, [evidence](../evidence/board_newfw_278a2d1c_20261223)) and on the
v4 bit (2026-12-24, [evidence](../evidence/board_newfw_8ead8296_20261224)), its pins compared with
those of the RTL simulation. \
It has not been run against the KD240's CAN controller. \
On 2026-12-25 it met
another one, on the v4 bit `27f8cb46`: the CAN controller of the Zynq device that holds the FPGA, with the
vendor's driver and two wires inside the device, no transceiver. \
40 of 40 frames were right at 125 and at
250 kbit/s, 20 each way, both error counts 0 ([evidence](../evidence/board_ps_can_v2_27f8cb46_20261225)).

The chip RTL on the ZCU104 demo build (`fpga/zcu104_demo`, 50 MHz, P0 = TXD on J55-2,
P1 = RXD on J55-4, a 3.3 V transceiver on a breadboard) on one bus with the Kria KD240
PS CAN controller (Xilinx CAN, Linux SocketCAN, `ip link set can0 type can bitrate ...`).
`pe_demo.py can` loads can_gen.pe, sends frames and prints the records; `kd_can.py` on the
KD240 prints what it receives and sends frames at set times. \
Logs in
`fpga/zcu104_demo/logs`.

| Rate | Chip to KD240 | KD240 to chip | Error counts after |
|---|---|---|---|
| 125 kbit/s (KD240 SP 70 %) | 2 of 2 (one standard 8-byte, one extended 2-byte), status 0x81 | 3 of 3 (standard 4-byte, extended 3-byte, standard DLC 0), status 0x01 | chip TEC 0, REC 0; KD240 0, 0, no bus errors |
| 250 kbit/s (KD240 SP 68 %) | 40 of 40 in order, standard and extended 8-byte | 100 of 100 at 20 ms spacing | the same |

In a first 250 kbit/s run the KD240 script sent some frames back to back (its receive
wait held the send for 50 ms): the chip acknowledged all 100 but 20 records were dropped,
each the third frame of a back-to-back group. \
That is the record overrun described above
(the host reads a record over the AXI-to-SPI path in about 1 ms, the frames were 0.3 ms
apart), not a bus error: the KD240 counted no error and the chip's counts stayed 0.

The overrun count was checked the same way after it was added (`can_gen.pe` of `0e44492`, by
the board session; logs in [`fpga/zcu104_demo/logs/can_ovr`](../fpga/zcu104_demo/logs/can_ovr)):
the KD240 sent 20 groups of three back-to-back frames at 250 kbit/s to the ZCU104 (bit
`full5a`). The new firmware forwarded 40 records and read OVR 20, so 60 of 60 frames are
accounted for, the missing records being the third of each group; the old firmware dropped
the same 20 with OVR 0. \
TEC, REC and the bus-off flag stayed 0 in both runs.

These board runs used the firmware before the transmit readback moved to the sample point
(2026-11-18). \
The current firmware needs the new transmit settings (TT1 = SP - 3 at data
memory 6 and 7, TT2 = BIT - SP - 8 at 24 and 25, section Settings). `fpga/zcu104_demo/host/can_sp.py` writes
them, and with it the firmware of that day (`can_gen.pe` of `fe85164`, MD5 `1ce65447`, the one before
the intermission fix) ran on the board on 2026-11-18 against the KD240, both ways at once at 250 and at 500 kbit/s
([record](../fpga/zcu104_demo/logs/can_sof_fe85164_20261118/RESULT.md)).

`can_settings()` of `fpga/zcu104_demo/host/pe_demo.py` still wrote the earlier 19-byte layout
(TT1 = RST - 2, no TT2) until 2026-11-23.
- **What it broke:** on the retest of bit `0eeefc8d` (`333edc3a`) that day, `pe_demo.py can` with an image of the current `can_gen.pe` sent every frame with wrong transmit timing.
  - The chip's own frames all ended in an ack or a bit error, and the KD240 received none (its REC went to 128).
  - The same run with `can_sp.py` passed at 250 and 500 kbit/s ([evidence/board_retest_submitted_0eeefc8d_20261123](../evidence/board_retest_submitted_0eeefc8d_20261123)).
- `can_settings()` writes the 26-byte layout, and `CAN_RATES` has 500 kbit/s (BIT 50, SP 38, SJW 6).
- **`pe_demo.py can` needs an image of the `can_gen.pe` of this tree** (the 26-byte layout). \
  An image of a `can_gen.pe` older than `d5d2341`, such as `images_demo.json` (MD5 `1de4b9e2`, the `can_gen.pe` of `5bce2b8`), needs the 19-byte layout of `can_settings_19()`.
  - `fpga/zcu104_demo/host/g6c_run.py` uses `can_settings_19()` for its image, `images_g6c.json`.
- **Why the simulation could not show it:** `test/test_can_gen.py` builds its own settings in the new layout.

## What fits, and what was left out

| Feature | Status |
|---|---|
| Standard and extended identifiers, data and remote frames, DLC 0..15 (9..15 = 8 bytes) | supported (TX and RX) |
| Bit stuffing, CRC-15 (crc instruction), CRC delimiter, ACK, ACK delimiter, EOF checks | supported |
| Arbitration (also standard vs extended with the same base ID) and automatic retransmission | supported |
| Error detection (bit, stuff, CRC, form, ACK) with status codes, active error flags | supported |
| Bit timing (sample point, resync window) and receive filter from the data memory | supported |
| Hard sync on SOF, resync on every recessive to dominant edge while receiving | supported |
| Error counters (TEC/REC), error passive, bus off | supported (Bosch 2.0 Part A section 7 rules 1 to 3 with exception 1, 6 to 12), see Fault confinement; rules 4 and 5 and exception 2 not done |
| Overload frames | not done (memory); a dominant bit in the intermission is taken as SOF |
| Retransmission limit, one-shot mode | not done (memory); the host stops a request with a soft reset |
| Overrun report | count only: OVR (data memory 23) counts the records dropped while hart 0 owned the record buffer (section Overrun count), own frames' 0x81 records included; no record or status byte marks the gap |
| Resynchronization while transmitting | not done (memory): the transmitter keeps its own bit grid; a competing node more than a few 0.1 % off during a long arbitration is not followed |
| TX readback at the sample point | supported: settings TT1 and TT2, separate from the receive window; the bit's bookkeeping runs before its readback (section Timing) |
| ACK of a received frame from the slot start | supported: CRC checked at the last CRC bit, the ACK BIT - SP + 1 ticks after the delimiter's sample (section Timing) |
| Bit error vs lost arbitration | as the standard: lost arbitration only in the arbitration field (identifier and RTR; SRR and IDE of an extended frame), a recessive bit read dominant after it is a bit error |
| A stuff bit read back wrong | a bit error in every field (TEC + 8); Bosch's exception 2 (a recessive stuff bit in the arbitration field read dominant is a stuff error that does not count) is not done |
| TX and RX at 1 Mbit/s | tick budget, see Measured rates |

"Memory" in this table is program memory: the items marked "memory" are not written in this firmware. \
`can_gen.pe` uses 520 of the 1024 words (`ovc` in the second segment, section "Bus idle and the SOF"), so the second segment has room for them. \
The start sets TEC, REC and STATE to 0 after the bus integration.

## Fault confinement

Rules from Bosch CAN Specification 2.0, Part A section 7 "Fault Confinement" (the same
twelve rules are Part B section 8), read from the PDF copy for this work. ISO 11898-1 is
paid and was not read. \
Two public secondary sources agree on the parts they cover:
Microchip MCP2515 data sheet DS20001801J section 6.7 (error-passive when a count reaches
128, bus-off when TEC exceeds 255, recovery after "128 occurrences of 11 consecutive
recessive bits", and the note that the MCP2515 recovers by itself after 128 x 11 bit
times of idle bus) and the Kvaser page "CAN Error Handling" ("transmit errors give 8
error points, and receive errors give 1 error point", error passive above 127, bus off
above 255, "A Passive Error Flag comprises 6 recessive bits"; it does not list the
exceptions or the recovery).

| Rule (Bosch 2.0 Part A 7) | In `can_gen.pe` |
|---|---|
| 1. Receiver detects an error: REC + 1 (not for a bit error while sending an active error flag) | after the error flag of a received frame (status 0x01..0x04, 0x2x) |
| 2. Receiver sees dominant as the first bit after its error flag: REC + 8 | sampled at the sample point of the first bit after the flag |
| 3. Transmitter sends an error flag: TEC + 8.<br>Exception 1: error passive, ACK error, no dominant bit during its passive flag.<br>Exception 2: recessive stuff bit before RTR read dominant | + 8 after the flag of an own frame; exception 1 done (the passive flag records whether any bit was dominant); exception 2 not done: such a bit is a bit error in this firmware (+ 8; until 2026-11-18 it counted as lost arbitration and the chip went on as a receiver) |
| 4, 5.<br>Bit error while sending an active error flag: + 8 | not done: the chip does not read back its own flag bits |
| 6. 14th consecutive dominant bit after an active flag (8th after a passive flag) and every 8 more: + 8 | counted at the sample points of the bits after the flag (the 8th, 16th, ... dominant one) |
| 7. Successful transmission (ACK, no error up to the end of EOF): TEC - 1 unless 0 | after EOF of an own frame (status 0x81) |
| 8. Successful reception up to the ACK slot and the ACK sent: REC - 1 if 1..127; above 127 set to 119..127 | right after the ACK slot; above 127 the chip sets 127 |
| 9. Error passive when TEC or REC is 128 or more; the error that makes the node error passive is still signalled with an active flag | the flag type is chosen from STATE before the counts change |
| 10. Bus off when TEC is 256 or more | STATE 2, address 20 set; TXD stays recessive, no ACK, no flags, no frames, no records |
| 11. Back to error active when both counts are 127 or less | STATE recomputed after every count change |
| 12. Bus off to error active, both counts 0, after 128 occurrences of 11 consecutive recessive bits | one sample per bit time, a dominant sample restarts the current sequence; then the pending request is sent |

Passive error flag (3.1.3): "six consecutive recessive bits unless it is overwritten by
dominant bits from other nodes"; "the error passive station waits for six consecutive
bits of equal polarity, beginning at the start of the PASSIVE ERROR FLAG". \
The chip
samples from the flag start (at the sample point, then every bit) until six samples in a
row are equal. \
Suspend transmission (3.1.5): after a frame it sent (good or with an
error) an error passive chip waits 8 bits more after the intermission; a frame of
another node in that time is received as usual. \
Error passive nodes still acknowledge
good frames.

### Test of fault confinement (`test/test_can_fc.py`)

`make -B COCOTB_TEST_MODULES=test_can_fc` (`CAN_FC_FW` selects another firmware file).
The expected counts come from `test/can_rules.py`, the twelve rules written out from the
Bosch text (and checked against the two secondary sources above), fed with the bus events
the test makes; nothing is taken from the firmware. \
The counts are read with DATA_R at a
bus time after each error flag (a record reaches the host about 250 us after the frame,
later than the next attempt's error, so reading "after the record" would mix two steps).
The bus is the one of `test_can_gen.py`, 250 kbit/s, sample point 75 %.

| Test | Checks | Measured (RTL, 2026-11-12) |
|---|---|---|
| `test_can_fc_ack_errors` | nobody acknowledges: TEC after each attempt = the rules' value; the 16th error still with an active flag (rule 9); then passive flags and TEC staying at 128 (rule 3 exception 1); a receiver acknowledges attempt 21: TEC 127, error active (rules 7, 11); attempt 22 not acknowledged: active flag, TEC 135, error passive; attempt 23 acknowledged: 134.<br>Flag on TXD active / none as the rules say.<br>Next SOF after the ACK slot at least 17 bits (flag 6, delimiter 8, intermission 3) while error active and at least 25 (+ suspend 8) while error passive, at most 2 bits more | TEC 8, 16, ..<br>128, 128, 128, 128, 128, 127, 135, 134; next SOF 18.27 bits after the ACK slot (active) and 26.37 to 26.70 (passive), difference 8.1 bits.<br>The ACK error flag starts 0.06 bit before the end of the ACK slot (the standard: at the next bit) |
| `test_can_fc_bus_off` | a model forces one recessive data bit of every chip frame dominant: TEC + 8 per bit error, active flags 1 to 16, passive flags 17 to 32, bus off at the 32nd (TEC 256, state 2); a frame of another node during bus off gets no ACK and no flag, TXD never moves; the next SOF comes within -1 to +3 bits of the end of the 128th sequence of 11 recessive bits, counted by the test from the recorded bus (one sample per bit); then TEC 0, REC 0, error active | TEC 8 ..<br>256 as the rules say; the other node's frame ended 359.7 bits after the last flag; chip SOF 1453.64 bits after the flag, the 128th sequence ended at 1453.00 (+0.64 bits) |
| `test_can_fc_receive_errors` | the chip receives: 3 CRC errors (REC + 1 each, rule 1); a stuff error in the data field with the bus held dominant until 11.5, 14.5 and 22.5 bits after the start of the dominant run, which leaves 0, 2 and 10 dominant samples after the chip's flag at the spec sample points: + 1, + 9 (rule 2), + 17 (rules 2 and 6); error passive at 132 with an active flag for that error (rule 9); a stuff error while error passive: no dominant from the chip (passive flag), + 17; a CRC error while passive + 1; a good frame acknowledged while passive: REC 119..127 (rule 8), error active; the next good frame - 1 | REC 1, 2, 3, 4, 13, 30, 47, 64, 81, 98, 115, 132 (passive), 149, 150, 127 (active), 126 |

Module run whole: TESTS=3 PASS=3 FAIL=0, 205 s of simulation (RTL, Icarus Verilog 11.0,
cocotb 2.0.1, other simulations sharing the machine).

Rerun with the transmit readback at the sample point (2026-11-18, the same tools): TESTS=3
PASS=3 FAIL=0, 32.4 ms simulated, 329 s. \
The counts are the same at every read. \
The ACK
error flag starts 0.09 bit before the end of the ACK slot (0.06 before: the chip waits for
the ACK from the readback of the CRC delimiter at the sample point on); the next SOF comes
18.31 bits after the ACK slot while error active and 26.41 to 26.74 while error passive;
after bus off the chip sent 0.71 bits after the end of the 128th sequence.

Controls (`test/controls_can_fc.sh`, each a sed on a copy of `can_gen.pe` selected with
`CAN_FC_FW`, the aimed test run alone, 2026-11-12): all six fail.

| Control | Change | Caught by |
|---|---|---|
| `fc_no_exception1` | exception 1 removed (an ACK error of an error passive transmitter always adds 8) | `test_can_fc_ack_errors`: attempt 17, chip TEC 136, rules 128 |
| `fc_tec_plus1` | a transmit error adds 1 instead of 8 | `test_can_fc_ack_errors`: attempt 1, chip TEC 1, rules 8 |
| `fc_no_suspend` | suspend transmission removed (8 bits not added) | `test_can_fc_ack_errors`: after attempt 16 the next SOF comes 18.30 bits after the ACK slot, error passive needs 25 |
| `fc_passive_sends_active` | the jump to the passive flag removed (an error passive node sends active flags) | `test_can_fc_bus_off`: TXD driven low after the 32nd error, where only a passive flag is allowed |
| `fc_bus_off_64` | bus off ends after 64 sequences of 11 recessive bits instead of 128 | `test_can_fc_bus_off`: the chip sends 759.36 bits before the end of the 128th sequence |
| `fc_no_rule2` | rule 2 removed (no + 8 for a dominant first bit after the flag) | `test_can_fc_receive_errors`: bus dominant 14.5 bits, chip REC 5, rules 13 |

With two chips on one bus ([can_j7.md](can_j7.md), `test/test_can_j7.py`), a second chip
running `can_dist.pe` makes the bit errors instead of a cocotb node: the counts of the chip
running `can_gen.pe` follow the same rules model through error passive, bus off and recovery.

Limits of the fault confinement:

- Rules 4 and 5 (a bit error while sending an active error flag adds 8) are not done:
  the chip does not read back its own flag. \
  Exception 2 is not done (see the table).
- The receive error count stops at 255 (the rules give no upper end; receivers never go
  bus off).
- Above 127 a good reception sets the receive count to 127 (the rule allows 119 to 127).
- The waits after an error flag are counted with `rwt`, a few ticks longer than BIT per
  bit, so the next frame of the chip starts 1.3 to 1.8 bits later than the minimum
  (measured 18.31 bits after the ACK slot instead of 17 while error active, 26.41 to
  26.74 instead of 25 while error passive, 2026-11-18). Later is allowed; earlier would not be.
- The ACK error flag starts 0.09 bit before the end of the ACK slot at 250 kbit/s (the
  standard: at the next bit; 0.06 before the transmit readback moved to the sample point).
  This timing comes from the earlier firmware (the ACK slot wait), not from fault
  confinement.
- Bus off recovery is automatic (like the MCP2515); there is no "wait for the host"
  option.
- The counts and the state are checked in simulation only, against a model of the rules,
  not against a real CAN controller.

## CRC-15 setting (G11)

The CRC-15/CAN setting of the `crc` instruction here is the one `firmware/crc.pe` uses
in `test/test.py`, test `test_crc_standard_check_values` (case "CRC-15/CAN"): polynomial
register `0x8B32` (0x4599 << 1, left aligned), init `0x0000`, MSB first (`crc`, not
`crc.lsb`), CRC = register >> 1, check value 0x059E for "123456789". `can_gen.pe` sets
`crcpoly 0x8B,0x32` on hart 1, `crcset 0,0` at every SOF and feeds every destuffed bit
from SOF to the last CRC bit with `crc r3,1` (bit 0 of r3, MSB-first form). \
A good frame
leaves register 0 after the last CRC bit and 0x8B32 after the recessive delimiter.
`test_crc_bit_counts` in `test/test.py` checks that CRC-15/CAN fed one bit at a time
gives the byte-wise result. \
The test of this firmware compares the chip's CRC bits of
every sent frame with `crc15()` of `test/test_can.py` (shift-register form of the
specification, checked there against polynomial division).

## Test (`test/test_can_gen.py`)

Own build directory, `COCOTB_TEST_MODULES=test_can_gen` (see the brief for the make
line). The module imports `Bench` from `test/test.py` and `crc15`, `stuff` from
`test/test_can.py`; the frame layout (both formats, remote frames), the receiver
(hard sync, sample point, destuffing, CRC, ACK, delimiter and EOF checks) and the
transmitter (arbitration readback, ACK sample, rate offset, bit forcing) are written
from the specification. \
The bus is the wired-AND of the chip's TXD after 120 ns and the
model; the host task polls STATUS and moves FIFO bytes at SPI clk/10.

| Test | Checks |
|---|---|
| `test_can_gen_tx` | 9 frames from the chip at 250 kbit/s: standard and extended, data and remote, DLC 0 and 8, 8 x 0x00 / 8 x 0xFF (19 stuff bits); model CRC and stuff count, record = the frame bits incl.<br>CRC and delimiter, status 0x81, no late flag |
| `test_can_gen_rx` | the same 9 frames from the model at -1, 0, +1 % at 250 kbit/s: record bits, status 0x01, ACK covers the model's sample point and not the ACK delimiter's |
| `test_can_gen_filter` | exact 11-bit and exact 29-bit filters from the data memory: every frame ACKed, only matching ones forwarded (an extended frame with the same base ID does not pass the standard filter) |
| `test_can_gen_arbitration` | standard vs standard, extended vs standard with the same base ID (SRR loses to RTR), extended vs extended (differ in ID0, the bit that completes record byte 3), extended vs a standard remote frame with the same base ID (IDE loses; the header length is corrected): record 0x21 of the winner, then automatic retransmission, 0x81 |
| `test_can_gen_errors` | CRC error (no ACK, flag at the ACK delimiter, 0x03), stuff error (0x02), dominant ACK delimiter (0x04), dominant CRC delimiter (0x03), an error flag of another node in the data field (0x02), ACK error of an own frame (0x86, then retransmitted, 0x81), bit error of an own frame (0x85, then 0x81); every error answered with a 6-bit error flag |
| `test_can_gen_rates` | 125 k, 250 k, 333.3 k, 500 k, 1 M bit/s from the data memory, SP 75 %: TX of a standard and an extended 8-byte frame, RX of both at +-1 %, late flag; TX and RX must pass from 125 to 500 kbit/s; a failing RX rate is repeated with a transmitter sampling at 87.5 % (1 M: also FAIL) |
| `test_can_gen_sample_points` | 125 kbit/s with SP 62.5 % / SJW 25 ticks and SP 87.5 % / SJW 50 ticks: TX and RX at +-1 %, no late flag |
| `test_can_gen_limit` | 500 kbit/s TX at SP 36 and at SP 40, the edges of the transmit budget, with four frames that take the longest paths (standard 0x008 and extended 0 with DLC 0, a stuff bit right after the last DLC bit; the two 8-byte frames of the rates test), and 333.3 kbit/s TX and RX must pass; logged: 500 kbit/s TX at SP 35 and 41, 357 kbit/s, 250 kbit/s with SJW 12, 125 kbit/s with SP 62.5 % and SJW 12 (the rows of Measured rates) |
| `test_can_gen_overrun` | five standard frames back to back at 250 kbit/s while the host task holds off: all ACKed, OVR 3 (the first record waits in hart 0's copy, the second in the record buffer); once the host reads again it gets the first two records and no more; a sixth frame is delivered and OVR stays 3 |
| `test_can_gen_sof_gap` | the chip's SOF on the bus after the end of the frame before, at 125, 250 and 500 kbit/s (`CAN_GAP_RATES`; 500 is the highest rate of "Measured rates"): after a node frame with a request held and after its own frame with the next request held at least 3 bits from the EOF, after its active ACK error flag at least 8 + 3 from the flag's end, after its own frame while error passive (TEC 200 written with DATA_W while the harts are stopped) at least 3 + 8 from the EOF (section "Bus idle and the SOF") |
| `test_can_gen_sof_third_bit` | the model sends frame B 2.5 bits after the EOF of its frame A (a SOF in the third intermission bit), with the bus otherwise idle and with a request of the chip held: B is ACKed and recorded (0x01), the held request goes out after it; 125, 250 and 500 kbit/s |

`test/test_can_b500.py` (the board session's module, 2026-11-18) runs the chip at 500 kbit/s
against a node whose bit is 2.016 us (the KD240's 496,031 bit/s) and samples at 0.714:

| Test | Checks |
|---|---|
| `test_b500_rx_kd_rate` | 50 node frames: each recorded (0x01) and acknowledged; no late flag |
| `test_b500_host_during_rx` | 20 chip frames, then 12 node frames with a host request pushed 0.5 to 80 node bits after each node SOF: the node's frame recorded and acknowledged, the host bytes drained, the chip's frame sent and acknowledged, and its end found by the host rule (`own_done`: the 0x81 record, or TXREQ 0 with OVR one higher) |
| `test_b500_hang_probe` | debug probe, not in the regression: the sequence of the 20-bit case, then the PCs of both harts, OVR and TXREQ, logged only |
| `test_b500_error_then_host` | after a stuff error in a node frame and a bit error in an own frame, host requests still drain and their frames go out |
| `test_b500_ack_grid` | 6 node frames at each of -0.79, 0 and +0.79 %: the chip's ACK on the bus covers 0.714 and ends before the node's ACK delimiter sample (1.714 node bits from the slot start); with no RXD delay it starts 0 to 0.15 node bits after the node's slot start.<br>`CAN_RXD_NS` (120, 240) delays only the chip's RXD; the model nodes see the bus at once |
| `test_b500_arb_loss` | the chip and the node start at the same SOF and the chip loses the arbitration: the board's case (extended 0x10000015, base ID 0x400, against standard 0x320), standard 0x400 against 0x320, and the board's case after 21 frames sent first (`B500_NOUT`); the node's frame recorded 0x21 and acknowledged, the chip's frame sent by itself afterwards and acknowledged, the next host request taken |
| `test_b500_host_deadlock` | a host request of 14 bytes written 0, 2, 5 and 10 us after a node frame ends, while hart 0 sends that frame's 18-byte record through the 4-byte output FIFO.<br>`B500_DRAIN=1` (default), the host of `host/pehost` that reads the output FIFO while it waits: every request written and its frame on the bus, acknowledged, TXREQ 0.<br>`B500_DRAIN=0`, in its own simulation, the earlier `fifo_write`: a control that must stall at least once (it stalls at 0 and 2 us, the board stall) |
| `test_b500_sof_race` | at -0.79, 0 and +0.79 % (section "Bus idle and the SOF"): 64 node frames, each 6 node bits plus k = 0..63 ticks after the previous one, so that the SOF falls on every tick of the chip's idle bit, each recorded 0x01 with its identifier and CRC and acknowledged; then 33 races: the chip takes a request while node frame A is on the bus, node frame B starts delta = -30..+2 ticks from the moment the chip would send; A recorded 0x01, B 0x01 (the chip saw B's SOF first) or 0x21 (the chip sent first and lost), the chip's frame sent and acknowledged.<br>`CAN_RXD_NS` as for the ACK grid |
| `test_b500_sof_latency` | RTL only (hart 1's PC): ticks from the fall of RXD to hart 1 at `sof` on three paths, at -0.79 and +0.79 % (the table in section "Bus idle and the SOF"); at most the shortest + 5 on the idle paths, the chip's TXD at most 4 ticks after a node SOF it did not see |

Sources: the frame formats, stuffing, CRC-15, ACK, arbitration and error rules follow
Bosch CAN Specification 2.0 Part B / ISO 11898-1 (classic frames) as also listed under
"Spec references" for `can.pe` below. \
The Part B text and the ISO text were not re-read
for this work; section numbers are therefore not given here.

Rerun of the whole module on commit `b4edcc2` (2026-11-11 21:55, Icarus Verilog 11.0, cocotb 2.0.1, RTL, two simulations sharing the machine): `test_can_gen` TESTS=8 PASS=8 FAIL=0 SKIP=0, 589 s wall; every test listed above passed.

Rerun after fault confinement was added (commit `5bce2b8`, 2026-11-12, same tools, other simulations sharing the machine): `test_can_gen` TESTS=8 PASS=8 FAIL=0 SKIP=0, 915 s of simulation, 15 min 18 s for make. \
The test file changed only in the program size check (256 to 512 words). \
The measured limits are unchanged: 125 and 250 kbit/s TX and RX pass, 500 kbit/s RX only, 1 Mbit/s fails; 333.3 kbit/s passes, 357 kbit/s RX fails, 250 kbit/s with SJW 12 TX fails, 125 kbit/s SP 62.5 % SJW 12 RX fails.

Rerun after the overrun count was added (2026-11-18, RTL `8574ae4`, Icarus Verilog 11.0, cocotb 2.0.1, other simulations sharing the machine): `test_can_gen` TESTS=9 PASS=9 FAIL=0 SKIP=0, 1,586 s; `test_can_fc` TESTS=3 PASS=3 FAIL=0, 431 s. \
The measured limits are unchanged (500 kbit/s TX late, 1 Mbit/s fails). \
Controls of `test_can_gen_overrun`, each a copy of the firmware: without the two `call ovc` the test fails with OVR 0, and counting every frame (no drop-buffer check) fails with OVR 5.

Rerun after the transmit readback moved to the sample point (2026-11-18, RTL of this tree,
`can_gen.pe` of 510 words, Icarus Verilog 11.0, cocotb 2.0.1, other simulations sharing the
machine): `test_can_gen` TESTS=9 PASS=9 FAIL=0 SKIP=0, 177.5 ms simulated, 2,675 s, with the
rows of Measured rates (TX and RX pass from 125 to 500 kbit/s, the late flag of hart 1 0;
1 Mbit/s fails both ways) and the four arbitration cases; `test_can_fc` TESTS=3 PASS=3
FAIL=0, 329 s; `test_can_j7` TESTS=2 PASS=2 FAIL=0, 568 s ([can_j7.md](can_j7.md));
`test_can_dist` TESTS=4 PASS=4 FAIL=0, 185 s (thresholds 150, 126 and 351 clocks, as in
[can_dist.md](can_dist.md); it does not load `can_gen.pe` but uses the bench of
`test_can_gen.py`). A first run of the whole `test_can_gen` failed `test_can_gen_rates` only:
at 1 Mbit/s the new setting TT2 = BIT - SP - 8 came out negative and `settings()` refused
it; it now writes 1 tick there, so the transmitter is late as it must be.

Rerun after the ACK moved to the slot start (2026-11-18, commit `eff7f5a`, RTL of this tree,
`can_gen.pe` of 509 words, Icarus Verilog 11.0, cocotb 2.0.1, two simulations at a time):
`test_can_gen` TESTS=9 PASS=9 FAIL=0 SKIP=0, 177.7 ms simulated, 1,880 s; `test_can_b500`
without the debug probe TESTS=4 PASS=4 FAIL=0, 506 s (the host rule found 4 of the 12
requests of `test_b500_host_during_rx` by TXREQ and OVR, at 20, 40, 50 and 60 node bits);
`test_b500_ack_grid` with `CAN_RXD_NS` 120 and 240 PASS, 75 s each; `test_can_j7` TESTS=2
PASS=2, 629 s; `test_can_fc` TESTS=3 PASS=3, 332 s; `test_can_dist` TESTS=4 PASS=4, 193 s.
In the logged sweeps two results changed: 357 kbit/s now receives (Measured rates), and the
1 Mbit/s transmission, outside the budget, breaks at bus bit 15 instead of 26.

Rerun after the bus idle loop and the RXD watch before the own SOF (2026-11-18, commit
`e8d7184`, `can_gen.pe` of 512 words, same tools, two simulations at a time): `test_can_gen`
TESTS=9 PASS=9, 1,597 s; `test_can_b500` without the debug probe TESTS=8 PASS=7 FAIL=1,
3,404 s: `test_b500_host_deadlock` (a host written like `host/pehost`, under work on that
day) times out at 120 ms, with the same case results on the firmware before the change (run
the same day); `test_b500_ack_grid` and `test_b500_sof_race` with `CAN_RXD_NS` 120 and 240
TESTS=2 PASS=2 each (ACK starts and ends as in the ACK table above, to the third decimal);
`test_can_j7` TESTS=2 PASS=2; `test_can_fc` TESTS=3 PASS=3; `test_can_dist` TESTS=4 PASS=4;
`test/controls_can_j7.sh` 4 of 4 caught; `test/controls_can_tx.sh` the first four caught.
`test_b500_sof_race` and `test_b500_sof_latency` were run again on `60a6f42` (the waits for
the chip's SOF in their calibration bounded, after the control `rx_idle_gap` had hung in it):
both PASS at RXD 0 ns (1,978 s), `test_b500_sof_race` PASS at 120 and 240 ns, and the two
SOF controls caught (CONTROLS_ALL PASS, 2 of 2).

Rerun after the intermission fix (2026-12-23, `can_gen.pe` of
520 words, `src/` unchanged, Icarus Verilog 13.0, cocotb 2.0.1, RTL, `make -B NODUMP=1`, one
simulation at a time on a shared second PC): `test_can_gen` TESTS=11 PASS=11 FAIL=0, 210.4 ms
simulated, 4,238 s (the two new tests 342 and 263 s; `test_can_gen_rates` passes 125 to 500 kbit/s
and fails 1 Mbit/s as before); `test_can_b500` TESTS=9 PASS=9 FAIL=0, 5,511 s, the debug probe
and `test_b500_host_deadlock` included; `test_can_fc` TESTS=3 PASS=3, 599 s (next SOF after the
ACK slot 18.22 bits active, 26.30 to 26.64 passive); `test_can_j7` TESTS=2 PASS=2, 1,166 s;
`test_can_dist` TESTS=4 PASS=4, 405 s; `test_inject_can` TESTS=6 PASS=6, 2,244 s. \
On the firmware
of `854752a2` `test_can_gen_sof_gap` and `test_can_gen_sof_third_bit` FAIL (the second with a stuff
error when the chip's own SOF and the node's frame B collide at 125 kbit/s).

# CAN 2.0A firmware (`firmware/can.pe`)

Classic CAN with standard 11-bit identifiers, data frames only. \
One bit engine sends and
receives, computes bit stuffing and CRC-15 itself, acknowledges good frames, reads back
every bit it sends and stops on lost arbitration or a bit error. \
It uses 131 of the 512 words of
program memory and runs on hart 1 alone (CTRL = 2, START1 = label `hart1`); hart 0 stays
stopped. \
Because one engine does both directions, the chip's own frames are decoded like
any other frame and come back to the host as an echo.

## Pins and transceiver

| Pin | Signal | Direction |
|---|---|---|
| P0 (`uio[0]`) | TXD to the transceiver | output, driven high (recessive) at start |
| P1 (`uio[1]`) | RXD from the transceiver | input |

Dominant = 0 on both. \
Wiring for a 3.3 V transceiver (for example TI SN65HVD230 /
SN65HVD232, TI TCAN334 or NXP TJA1051T/3 with a 3.3 V VIO):

```
chip P0 (TXD) ---- TXD   transceiver   CANH ----+---- bus CANH
chip P1 (RXD) ---- RXD                 CANL ----|---- bus CANL
3.3 V ----------- VCC (VIO)            Rs/S ---- GND (high speed mode)
GND ------------- GND                         120 ohm at each end of the bus
```

The firmware does not use any other pin. \
P0 also feeds back into the chip (pad input)
and is read to tell a lost arbitration from a bit error.

## Host framing

### Host to chip: one transmit request

| Byte | Content |
|---|---|
| c0 | bits 7..6 = ID10 ID9, bits 5..4 = 0, bits 3..0 = n, the number of bytes that follow (2 + data length) |
| b1 | ID8 ..<br>ID1 |
| b2 | ID0, RTR = 0, IDE = 0, r0 = 0, DLC3 ..<br>DLC0 |
| data | DLC bytes, first byte first, each MSB first on the bus |

In Python: `[((id >> 9) << 6) | (2 + len(d)), (id >> 1) & 0xFF, ((id & 1) << 7) | len(d)] + d`.

- The data length must equal the DLC, 0 to 8. \
  Remote frames (RTR = 1) are not supported.
- The firmware reads c0 when the bus is idle, b1 when c0's bits are out, and each later
  byte at the bit where the previous byte ends. \
  A byte that is not in the FIFO by then
  stalls the bus with the current bit level held (it can be dominant). \
  At 125 kbit/s a
  byte lasts 64 us or more, so the host only has to keep the 4-byte FIFO topped up
  (as `test_can.py` does with STATUS polling).

### Chip to host: one record per frame on the bus

| Byte | Content |
|---|---|
| b0 | bits 2..0 = SOF ID10 ID9 (bits 7..3 are left over, mask them) |
| b1 | ID8 ..<br>ID1 |
| b2 | ID0 RTR IDE r0 DLC3..0 |
| data | min(DLC, 8) bytes |
| crc_hi | CRC14 ..<br>CRC7 |
| crc_lo | CRC6 ..<br>CRC0, then the CRC delimiter bit |
| trailer | see below |

`id = ((b0 & 3) << 9) | (b1 << 1) | (b2 >> 7)`. \
The record length is always
`6 + min(b2 & 15, 8)`, so the host can split the stream without markers.

| Trailer | Meaning |
|---|---|
| 0x01 | Received, CRC good, CRC delimiter recessive, ACK sent |
| 0x00 | Received, CRC or delimiter bad: no ACK |
| 0x80 | Own frame sent and ACKed |
| 0x81 | Own frame sent, no ACK |
| 0x40 + x | Own frame stopped: read dominant while sending recessive (lost arbitration).<br>The rest of the record is the winning frame as received, x = 1 if it was good and ACKed |
| 0x20 + x | Own frame stopped: read recessive while sending dominant (bit error).<br>The rest of the record is whatever the bus carried, counted out to the decoded length |

After 0x40 or 0x20 the firmware reads and drops the request bytes it had not used yet,
so the next request starts cleanly. \
It does not retransmit; the host resends.

The chip pushes record bytes as they complete and blocks if the host FIFO (4 bytes) is
full, which would break the bit timing. \
The host has to read during the frame. \
At
125 kbit/s a byte takes 64 us or more.

## What fits, and what was left out

Fits (131 words; 128, the whole memory before it grew to 256, until 2026-11-13): TX with stuffing, CRC-15, readback on every bit, arbitration
loss, bit error, ACK check; RX with hard sync on SOF, resync on every recessive to
dominant edge, destuffing, CRC-15 check, CRC delimiter check, ACK; record framing; the
11-bit bus idle rule before sending; dropping the unused part of a stopped request.

Not done (no room, or not asked):

- Error frames, overload frames, error counters, error passive / bus off (Bosch 2.0A
  §3.1.3, §3.1.4, §7). On an error the firmware just stops sending; it never sends an
  error flag. \
  Stuff errors are not reported; a frame with one fails the CRC instead.
- Automatic retransmission.
- Remote frames and extended (29-bit) frames. \
  On the bus they decode as garbage and get
  no ACK (CRC fails); the record length still follows the decoded b2.
- Form checks of ACK delimiter and EOF, and of IDE and r0 on receive.
- The transmitter does not resynchronize. \
  It does not need to after winning
  arbitration (rule 4 of §8 lets a transmitter skip edges it causes itself), but during
  arbitration against a node more than a few 0.1 % off it can drift.
- A DLC above 8 is received as 8 data bytes (ISO 11898-1 behaviour; Bosch 2.0A §3.1.1
  forbids those values). It cannot be sent.

## Timing

One tick = 40 ns. \
At 125 kbit/s a bit is exactly 200 ticks (8.000 us), at 250 kbit/s
100 ticks, so the firmware's own bit rate has no quantization error; only the 50 MHz
clock tolerance remains.

`twait` ends at an absolute time, so every period below is set by a `tset` at a fixed
number of ticks after an event (`tset X` issued k ticks after a `twait` makes the next
`twait` end k + X ticks after it). The constants and how they follow from the bit time
are in `params()` in `test/test_can.py`; for 125 kbit/s they are the `.equ` defaults.

| Constant | 125 kbit/s | Formula (BIT ticks, SP = 0.75 BIT, W = BIT/8, SPT = TX sample) |
|---|---|---|
| IDLE | 2200 | 11 BIT |
| SP0 | 145 | SP - 5 (SOF poll loop and synchronizer delay) |
| WIN | 73 | BIT - SP + W - 2 |
| RESTW | 123 | BIT - WIN - 4 |
| SPE | 146 | SP - 4 |
| BITD | 194 | BIT - 6 |
| ACKH | 143 | BIT - W - 32 |
| SPT | 98 | SPT - 2 (SPT = 100 at 125k, 35 at 250k) |
| SEG2T | 98 | BIT - SPT - 2 |
| ACKS | 169 | BIT - 31 |

### Receive

- Hard sync: in bus idle the loop polls RXD every 4 ticks; the first dominant level
  starts the bit time and the first sample is 75 % of a bit after the edge.
- After a recessive sample the firmware waits for a falling edge until 1/8 bit after the
  expected end of the bit (window W). \
  An edge restarts the bit time (sample 75 % of a bit
  after it, like a resync with an unlimited jump width). No edge: the next sample is one
  bit after the last. \
  After a dominant sample there is no edge to look for.
- Processing of a bit (destuff, CRC, byte, header) runs after the window and must end
  before the next sample: at most 62.5 % of a bit minus 3 ticks.
- Drift: stuffing allows at most 10 bits between recessive to dominant edges (five equal
  bits, a stuff bit, five more). At +-1 % that is +-10 % of a bit at the sample point,
  inside the 75 % sample point and the 12.5 % late window. \
  8-byte frames at +-1 % pass
  in the test; without resync they would drift 1.3 bits over a 135-bit frame.

### ACK (the hard part)

The ACK decision needs the CRC remainder after the delimiter bit, which is known only
after that bit has been processed. \
The delimiter is recessive, so its processing runs
after the resync window, which ends at A + W (A = start of the ACK slot). \
The path from
there to `low TXD` is fixed for a good frame (30 ticks), so the chip drives TXD low at
A + W + 30 ticks and releases it at A + BIT + 2 ticks (ACKH is set from that path). \
If
another node ACKs first, its edge ends the window early and the chip's ACK starts sooner.

| Rate | ACK start after slot start | ACK end vs slot end |
|---|---|---|
| 125 kbit/s, calculated (model at nominal rate) | 27.5 % + loop delay | +1 % + loop delay |
| 125 kbit/s, measured, rates -1 / 0 / +1 % | 21 % to 36.0 % | -4 % to +9.2 % |
| 250 kbit/s, measured, rates -1 / +1 % | 40.0 % to 49.4 % | -2.6 % to +8.0 % |
| 500 kbit/s | not supported | |

Measured in `test_can_rx` and `test_can_rates` (model transmitter, 120 ns transceiver
loop delay, numbers at the bus). The spread comes from the rate offset: the chip's
bit grid lags or leads the transmitter by up to 10 bits of drift since the last resync
edge. \
The test also checks that the ACK does not cover the transmitter's sample point
of the CRC delimiter before it or of the ACK delimiter after it.

Margin to a transmitter that samples the slot at 75 % / 87.5 % (Linux default for
these rates): 39 % / 51.5 % of a bit at 125 kbit/s, 25.6 % / 38 % at 250 kbit/s, worst
case. \
The ACK ends at most 9.2 % into the ACK delimiter, far before its sample point.

### Transmit

- The chip starts a frame only after 11 recessive bit times (ACK delimiter, 7 EOF bits,
  3 intermission bits, Bosch 2.0A §3.1.1, §3.1.5 and §9.1 rule [6]).
- Each bit: drive at the bit start, read back at SPT (50 % at 125 kbit/s, 35 % at
  250 kbit/s), then decide the next bit before the next bit start. The decision path is
  at most 60 ticks, which sets the 250 kbit/s sample point (BIT - SPT >= 60).
- The readback point is early, but the bus in the target setup is short: the round trip
  (transceiver loop plus twice the cable delay) must be below SPT, 4 us at 125 kbit/s
  and 1.4 us at 250 kbit/s.
- The ACK slot is sampled at the same point inside the slot.

### Rates

| Rate | Result in `test_can_rates` | Limit |
|---|---|---|
| 125 kbit/s | PASS | main rate |
| 250 kbit/s | PASS | TX readback at 35 %, ACK starts at 42 % |
| 500 kbit/s | FAIL | a bit is 50 ticks; the TX decision path (60 ticks) and RX processing do not fit |

500 kbit/s needs about twice the instructions per bit that the ISA gives: each hart
issues one instruction per 2 clocks, and the per-bit work (stuffing, a 15-bit CRC in
8-bit registers without rotate-through-carry, byte and field counting) is 30 to 60
instructions.

## Spec references

Bosch CAN Specification 2.0 (1991), Part A, read from the PDF copy
`http://esd.cs.ucr.edu/webres/can20.pdf`:

| Item | Section | Used as |
|---|---|---|
| Data frame: SOF, arbitration field (ID + RTR), control (IDE/r0 reserved dominant, DLC), data, CRC field, ACK field, EOF | 3.1.1 | frame layout |
| DLC 0..8 admissible, other values may not be used | 3.1.1, DLC table | TX limit; RX of 9..15 as 8 follows ISO 11898-1 (not checked in the ISO text) |
| CRC over destuffed SOF..data, generator x^15+x^14+x^10+x^8+x^7+x^4+x^3+1, shift register with 0x4599, init 0 | 3.1.1 CRC SEQUENCE | firmware and model |
| CRC delimiter one recessive bit | 3.1.1 | checked on RX |
| ACK slot: receivers with matching CRC send dominant; ACK delimiter recessive | 3.1.1 ACK FIELD | ACK |
| EOF seven recessive bits | 3.1.1 | 11-bit idle rule |
| Intermission 3 recessive bits; no SOF during it; bus idle; pending message starts after intermission | 3.1.5 | 11-bit idle rule |
| Stuffing of SOF ..<br>CRC sequence after five equal bits; CRC delimiter, ACK, EOF not stuffed | 5 | stuffing; the stuff bit after the last CRC bit follows from this wording |
| Bit error, stuff error, CRC error, form error, ACK error; no bit error for recessive sent and dominant seen in arbitration or ACK slot | 6.1 | readback codes |
| Bit time segments, sample point at end of PHASE_SEG1 | 8 | sample points |
| Hard sync on SOF; resync rules; transmitter does not resync on its own dominant edges | 8 SYNCHRONIZATION RULES | RX resync, TX free running |
| Oscillator tolerance up to 1.58 %; dominant at 3rd intermission bit is SOF; no SOF before 3 intermission bits | 9.1 | +-1 % test, idle rule |

Unconfirmed: ISO 11898-1:2015 clause numbers and its exact text (not read); the
DLC > 8 rule comes from ISO 11898-1 as commonly described, not from the Bosch text.
The CRC model is checked against a plain polynomial division of the same definition,
not against published frame vectors.

## Test (`test/test_can.py`)

`make -B COCOTB_TEST_MODULES=test_can`. \
The bus model is independent of the firmware:
wired-AND of the chip's TXD (after a 120 ns transceiver loop) and a model node; the model
receiver hard-syncs on SOF and samples at 75 %, destuffs, checks CRC and drives the ACK
slot; the model transmitter sends at a chosen rate offset, checks its own bits and reads
the ACK slot.

| Test | Checks |
|---|---|
| `test_can_tx` | 6 frames from the chip (incl. 8 x 0x00, 8 x 0xFF, DLC 0), model CRC, stuff count, echo record, ACKed and not ACKed trailers |
| `test_can_rx` | 6 frames (incl. a bad CRC frame) at -1, 0, +1 %: records, ACK only for good CRC, ACK start/end vs the slot |
| `test_can_arbitration` | chip 0x125 and model 0x120 start together; chip stops at ID2, ACKs the model frame, reports 0x41, drops its request, then sends again |
| `test_can_bit_error` | RXD stuck recessive: trailer 0x20, request dropped, next frame OK |
| `test_can_rates` | 125, 250, 500 kbit/s: TX with ACK and RX at +-1 % |

Rerun of the whole module on commit `b4edcc2` (2026-11-11 23:01, Icarus Verilog 11.0, cocotb 2.0.1, RTL, two simulations sharing the machine): `test_can` TESTS=5 PASS=5 FAIL=0 SKIP=0, 214 s wall; every test listed above passed.

**Late flag (2026-11-13).** Until then no test of this module read hart 1's late flag, and the flag was set every time the chip started a frame: the idle loop leaves through a `waitp.to` whose period has run out, and SOF went through the `twait` at `tdrv` without a new `tset`. \
That `twait` ended at once, so the frame on the bus was right; only the flag was wrong, which made it useless for what it is for. \
The static deadline check found it ([petime.md](petime.md)). \
Now the first bit of a frame jumps past that `twait` (three more words; the `jmp` takes the tick the late `twait` took, so every TXD edge is where it was relative to the start of the frame). \
The host task of `test_can.py` keeps the late bits of every STATUS byte it reads, and each test asserts they are 0 at its end (`Host.no_late`). \
With the firmware as it was, `test_can_tx` failed at the first frame (`CAN TX 0x123 DEADBEEF: late flag set (STATUS byte 3 & 0x88 = 0x80)`). \
After the change (RTL of `92b38df`, Icarus Verilog 11.0, cocotb 2.0.1): `test_can` TESTS=5 PASS=5 FAIL=0, 36.7 ms simulated, 175 s; late flags 0 in all five tests at 125 and 250 kbit/s, and set at 500 kbit/s, which the table above lists as not supported (the bit does not fit there).

`tools/petime.py` gives `UNDECIDED` for the file, not `PASS`: `proc` sends a record byte with a blocking `txb` and the transmitter takes request bytes with `rxb` inside a bit period, so whether the next `twait` is in time depends on the host (the paragraph on the host FIFO above). \
No path is late by itself any more.

## Real test with Linux SocketCAN (not run)

Needed on the Xilinx side (KD240 or ZCU104, PS CAN = `xlnx,zynq-can-1.0`):

- A CAN PHY on the board side as well. \
  The KD240 / ZCU104 PS CAN pins are logic level
  (MIO or EMIO); the boards do not carry a CAN transceiver on the PS CAN pins as far as
  checked here, so a second 3.3 V transceiver board (for example SN65HVD230) is needed,
  plus the two 120 ohm terminations and a common ground with the chip's transceiver.
- The device tree node for `can0` / `can1` enabled with its MIO/EMIO pins (on ZCU104 the
  PS CAN must be routed in the hardware design).
- Commands:

```
ip link set can0 type can bitrate 125000
ip link set can0 up
candump can0                 # chip -> Linux: host writes a request, candump shows it
cansend can0 123#DEADBEEF    # Linux -> chip: host reads record 0x123 / DE AD BE EF, trailer 0x01
ip -details -statistics link show can0   # error counters: ACK errors if the chip does not ACK
```

- Linux picks the sample point (87.5 % by default for these rates) and the jump width;
  the chip's ACK (from 7 % of the slot at the latest to the slot end + SJW at 125 kbit/s,
  section Timing; 36 % before 2026-11-18) covers it. Check
  `ip -details link show can0` for the actual `sample-point`.
- A host program on the chip side (SPI master, at most clk/8) that keeps the FIFO
  topped up and reads records during frames; `test_can.py`'s `Host` class is the model.
- If Linux sends back to back frames from a fast clock, the chip may miss a frame whose
  SOF comes before its 11-bit idle count ends; crystals within 0.1 % are fine.

# Controls, gate level and sources (both firmwares)

## Controls

Each change was made in a copy of the firmware, on `b4edcc2` (2026-11-12). \
The six controls of the fault confinement are listed under "Fault confinement" above and the three of `can_dist.pe` in `docs/can_dist.md`. \
`test_can.py` reads `CAN_FW`; `test_can_gen.py` had no such variable then (it reads `CAN_GEN_FW` since 2026-11-18), so its runs used a copy of the repository with only `firmware/can_gen.pe` changed. \
All four fail:

| Firmware | Change | Test | Caught by |
|---|---|---|---|
| `can_gen.pe` | CRC-15 polynomial one bit off (`0x8B30` instead of `0x8B32`, the `ldi r6, 0x32` before `crcpoly`) | `test_can_gen_tx` | The model finds the CRC of the first frame wrong and does not acknowledge it; the bit after the ACK slot is then dominant where the model wants the recessive ACK delimiter |
| `can_gen.pe` | Good frames of other nodes not acknowledged (the `low TXD` of the ACK slot replaced by `nop`) | `test_can_gen_rx` | The first frame from the model transmitter (standard ID `0x123`, data `DEADBEEF`, rate offset 0) sees no ACK ("ACK False") |
| `can.pe` | Good frames not acknowledged (the `low TXD` of the ACK slot replaced by `nop`) | `test_can_rx` | The first good frame from the model (ID `0x123`, data `DEADBEEF`, rate offset 0) is not acknowledged ("ACK False") |
| `can.pe` | CRC-15 polynomial one bit off in the bit-serial update (`xor` with `0x30` instead of `0x32` in `proc`) | `test_can_tx` | The first frame the chip sends (ID `0x123`, `DEADBEEF`) decodes with the right ID and data but its CRC field `0x7C80` fails the model's CRC check |

The transmit readback at the sample point, the ACK from the slot start and the SOF handling
have their own controls, `test/controls_can_tx.sh` (a sed on a copy of `can_gen.pe`, selected
with `CAN_GEN_FW` or `CAN_J7_FW`, or a setting moved through the environment; the named test
run alone), 2026-11-18, commit eff7f5a for the first four: all four fail (CONTROLS_ALL PASS,
4 of 4 caught); commit `60a6f42` for the two SOF controls: both fail (CONTROLS_ALL PASS,
2 of 2 caught).

| Control | Change | Test | Caught by |
|---|---|---|---|
| `tx_no_lost_undo` | lost arbitration without the correction of the bookkeeping (`tlf` jumps to `tl2`: bus bits, byte, stored byte, CRC and header length stay as for the recessive bit) | `test_can_gen_arbitration` | the first case (standard 0x125 against the model's 0x120): the chip, receiving with the wrong state, broke the winner's frame; the model saw a dominant bit at its bit 39 and got no ACK |
| `tx_no_biterr_undo` | a bit error leaves the bit, counted before its readback, in the record (`bun` returns at once) | `test_can_j7_sample_point` ([can_j7.md](can_j7.md)) | length 137: status 0x85, record 21 bits where the bits before bit 21 are 20 |
| `tx_old_readback` | the readback 17 ticks (SJW + 1) before the sample point, where it was, through the settings (`CAN_TX_RB_EARLY=17`, sweep from 86 clocks) | `test_can_j7_sample_point` | first length with a bit error 103 clocks, the configured sample point gives 137 |
| `rx_no_fast_ack` | the ACK from the slot start not driven (the `low TXD` of `rcd` made `nop`) | `test_b500_ack_grid` | node rate -0.79 %, frame 0: no ACK from the chip (the CRC is good, so the old ACK in `ev5` is gone too) |
| `tx_blind_sof` | a node SOF in the bit before the chip's own SOF ignored (`txw`'s `jnz sof` made `twait`: the chip sends at the bit end anyway); run with `B500_PHASES=0 B500_RATES=+0.79 %` | `test_b500_sof_race` | 9 of the 33 races at +0.79 % (delta -13 to -4): the chip's frame not acknowledged (0x86), B lost (status 0x23, or not recorded) |
| `rx_idle_gap` | about 15 instructions between two RXD waits of the idle loop, as before the fix (the request test of `idl` made `call state`); run with `B500_DELTAS=` (phases only) and `B500_RATES=+0.79 %` | `test_b500_sof_race` | 14 of the 64 phases at +0.79 %: the frame recorded with a stuff error (0x02) |

## Gate level

On the hardened netlist of commit `7c40aac` (md5 `06966f3f`) in the Tiny Tapeout local-check container (cocotb 2.0.1, Icarus Verilog 13.0), 2026-11-11, with six modules sharing the machine: `test_can_gen` TESTS=8 PASS=8 FAIL=0 (39,064 s wall) and `test_can` TESTS=5 PASS=5 FAIL=0 (18,046 s). \
The test files and both firmwares were the same as in `b4edcc2`. \
That `can_gen.pe` is the 256-word version before fault confinement; the 398-word version (`5bce2b8`) and the later ones (409 and 510 words) have been run on the RTL only. \
Logs outside the repository; `docs/verification.md` section 6 lists the other modules.

## Sources

| Document | Edition | Used for | Kind |
|---|---|---|---|
| Bosch CAN Specification 2.0, Part A | 1991, read from the PDF copy at `esd.cs.ucr.edu/webres/can20.pdf` (sections in "Spec references" above) | `can.pe` and the model of `test_can.py` | original text |
| Bosch CAN Specification 2.0, Part B | 1991, the same PDF | extended frames, remote frames and the error rules of `can_gen.pe` and `test_can_gen.py`; the Part B text was not re-read for that work, so no section numbers are given | original text, not re-read |
| Bosch CAN Specification 2.0, Part A | 1991, the same PDF, read again 2026-11-12 for fault confinement: 3.1.3 (active and passive error flag, error delimiter), 3.1.5 (intermission, suspend transmission), 6.1 and 6.2 (error detection and signalling), 7 (the twelve rules), 8 (resynchronization, used by `test_can_dist.py`); Part B section 8 has the same rules | fault confinement in `can_gen.pe`, `test/can_rules.py` | original text |
| Microchip MCP2515 data sheet DS20001801J | section 6.7 "Error Modes and Error Counters", Figure 6-1, registers TEC/REC/EFLG | second source for the thresholds (128, above 255) and the 128 x 11 recessive bits recovery | vendor data sheet |
| Kvaser, "CAN Error Handling" (kvaser.com/about-can/the-can-protocol/can-error-handling) | read 2026-11-12 | second source for 8 / 1 error points, error passive above 127, bus off above 255, passive error flag of 6 recessive bits; it does not give the exceptions or the recovery | vendor article |
| ST TN1367 (CAN errors management and bus-off recovery) | not opened (the download timed out) | | |
| ISO 11898-1 | 2015 | not read; the rule that a received DLC above 8 means 8 bytes is taken from descriptions of it; its fault confinement text was not read either (paid) | not read |
