# USB low-speed firmware (`firmware/usb_ls.pe`)

Sends and receives USB low-speed (1.5 Mb/s) packets. The host supplies and checks
PID and CRC; the firmware does the line coding. 106 of 512 words, one hart
(`harts=1`), so the receiver never decodes the chip's own packet.

`firmware/usb_ls_h.pe` is the same with its transmitter edges on the 20 ns grid of the
`.h` pin writes (section ".h bit boundaries" under TX timing).

A second firmware, `firmware/usb_dev.pe`, is a low-speed device that checks and makes
the CRCs and answers within the bus turnaround by itself; see "Device firmware" below.

## Pins and framing

| Pin | Line |
|---|---|
| P0 | D+ |
| P1 | D- |

- Low-speed J = D- high, D+ low (differential 0); K = D+ high, D- low; SE0 = both low
  (USB 2.0 Table 7-2). The pins are released when idle; the bus pull-up holds J.
- TX: the host writes `L`, then `L` packet bytes (PID first, CRC included). The chip
  drives J for 20 ticks (40 clocks, measured with test/edge_log.v), then SYNC, data LSB first, EOP (SE0 2 bits, J 1 bit), then
  releases both pins.
- RX: the first K starts a packet. Bytes from the PID on go to the host FIFO as they
  complete (SYNC is not passed). After EOP one trailer byte follows: the number of
  bytes decoded, plus 0x80 on a bit stuffing error. A byte that finds the host FIFO
  full is dropped, so trailer > bytes read means bytes were lost.

## Spec points used (USB 2.0, usb_20.pdf from usb.org, 2025-06-03 package)

| Item | Section | Value used |
|---|---|---|
| J/K/SE0 levels for low-speed | 7.1.7.1, Table 7-2 | J = D- high |
| SOP, EOP = SE0 2 bits, J 1 bit, then Hi-Z | 7.1.7.4.1, Figure 7-30 | |
| NRZI: 0 = change, 1 = no change | 7.1.8 | |
| Stuff a 0 after six 1s, counting from the SYNC's last 1; stuff even before EOP | 7.1.9 | |
| Seven 1s = stuffing error; accept six 1s (dribble) before EOP | 7.1.9.1 | |
| SYNC = KJKJKJKK (data 00000001) | 7.1.10 | |
| TLDRATE 1.5 Mb/s +-1.5 % | 7.1.11, Table 7-10 | |
| Source jitter: function TUDJ1 +-95 ns, TUDJ2 +-150 ns; host TDDJ1 +-25 ns, TDDJ2 +-14 ns | 7.1.13.1.1, Table 7-10 | |
| TLEOPT 1.25 to 1.50 us (source SE0); TLEOPR 670 ns (receiver) | 7.1.13.2.1, Table 7-10 | |
| Receiver: decode edges within +-1/4 bit; jitter budgets | 7.1.15.1, Table 7-5 | |
| Turnaround: device response within 6.5 bit (TRSPIPD1), host 7.5 bit | 7.1.18.1 | |
| CRC5 / CRC16 seed, polynomial, inverted MSb first | 8.3.5 | |
| Token = PID, ADDR 7, ENDP 4, CRC5 | 8.4.1 | |

CRC test vectors are the published examples in the USB-IF paper "Cyclic Redundancy
Checks in USB" (crcdes.pdf, usb.org). Nothing above is unconfirmed.

## TX timing

`twait` is absolute, and `tset X` issued k ticks after a `twait` ends the next one
k + X ticks later. `wbit` issues `tset` 3 or 4 ticks after `twait` so the bit times
repeat 17, 17, 16 ticks (680, 680, 640 ns): 50 ticks = 3 bits = 2.000 us, an exact mean
of 1.5 Mb/s. Each edge is 0, 13.3 or 26.7 ns after the ideal grid. The worst code path
between two `twait`s (byte boundary: `rxb`, reload, next bit) is 15 ticks, under the
16-tick period.

Measured (`test_usb_tx`, edges in ps from the pins):

| | Result |
|---|---|
| Mean rate error over a packet | 0.000 % to -0.059 % (finite span; exact over 3 bits) |
| Edge vs nominal grid from SOP | 26.7 ns max |
| Edge vs best-fit line | 17.2 ns max |
| Any edge-to-edge interval vs N bits | 26.7 ns max |
| EOP SE0 | 1320 or 1360 ns (TLEOPT 1.25 to 1.50 us) |
| J after SE0 | 680 or 640 ns, then pins released |

This meets the function (upstream port) limits, +-95 / +-150 ns. It does not meet the
host (downstream port) limits of +-25 ns next / +-14 ns paired: 26.7 ns is the 40 ns
tick quantization of a 666.7 ns bit. That needs a 20 ns step, which the ISA has:
the `.h` pin writes land one clock later (docs/isa3.md), used by `usb_ls_h.pe` below.

<a id="h-bit-boundaries-firmwareusb_ls_hpe-int6"></a>

### `.h` bit boundaries (`firmware/usb_ls_h.pe`)

`usb_ls_h.pe` is `usb_ls.pe` with another `wbit` and the release at the end of a packet;
the receiver is the same. 118 of 512 words. The bit times repeat 16, 17, 17 ticks and the
second and third pin writes of each three bits are `wrp.h` (one clock late), so the
boundaries fall on clocks 0, 33, 67 and 100 of every three bits (ideal 0, 33.33, 66.67,
100): each edge is within 1/3 clock (6.7 ns) of the ideal grid. Every path of `wbit`
writes in the third tick after its `twait`, so only `.h` moves an edge; the release at
the end (`wend`) takes the same tick and form. `tools/petime.py` gives the same verdict
as for `usb_ls.pe` (UNDECIDED only on the host FIFO `rxb`, least margin 7 timer units
against 9).

`test_usb_tx_h` sends the five packets of `test_usb_tx` from both firmwares and measures
every data transition before the EOP as an interval minus N bit times, consecutive and
paired (USB 2.0 7.1.13.1.1: J-to-K to the next J-to-K) [measured, RTL, Icarus 11]:

| Firmware | Edge vs grid | Consecutive (TDDJ1 +-25 ns) | Paired (TDDJ2 +-14 ns) | SE0 / J after it |
|---|---|---|---|---|
| `usb_ls.pe` | 26.7 ns | 26.7 ns (outside) | 26.7 ns (outside) | 1320 to 1360 / 640 to 680 ns |
| `usb_ls_h.pe` | 6.7 ns | 13.3 ns | 13.3 ns | 1320 to 1340 / 660 to 680 ns |

All five packets decode with both, and the rate (+-1.5 %), TLEOPT and the one-bit J are
checked for both. `usb_ls_h.pe` meets the host limits of Table 7-10 for the transmitter's
edges; the other host duties (keep-alive, SOF, a low-speed host's port) are not in either
firmware. The whole module with this test: TESTS=7 PASS=7 FAIL=0 (2026-11-18, RTL `8574ae4`,
Icarus Verilog 11.0, cocotb 2.0.1). The first run of the test found a fault in the firmware, not the test: the two
17-tick `tset` values were one tick long (18-tick periods, a J of 720 ns after the EOP);
`petime` cannot see it because a long period is never late.

On the board (by the board session; logs, the judging script and the feeding program in
[`fpga/zcu104_demo/logs/usbtx`](../fpga/zcu104_demo/logs/usbtx) and
[`fpga/zcu104_demo/host`](../fpga/zcu104_demo/host)): the ZCU104 demo build of the full configuration with MBIST
and the run-time SPI speed (bit `03fd016a`) ran both firmwares, the same words as here, with the five packets of
`test_usb_tx_h`, and an ILA took 16,384 samples of D+ and D- at 50 MHz. In all 10 captures
the bytes of the script's own NRZI decoding, the SYNC, and the PID, address and endpoint,
CRC5 and data bytes of sigrok-cli's `usb_packet` decoder equal the packet sent, with no CRC
error. The largest distance of an edge from the 1.5 Mb/s grid is 26.7 ns for `usb_ls.pe` and
6.7 ns for `usb_ls_h.pe`, the values of the table, and the 8 x 0xFF packet shows its stuffed
bits as 7-bit intervals (232 and 234 clocks) [measured, board]. The host fed the FIFO by the
bit stream's timing (Host FIFO limits below). Later the board session added a third verdict
to the judging script: every edge within the design grid (26.7 ns for `usb_ls.pe`, 6.7 ns
for `usb_ls_h.pe`), else GRID FAIL. Run again on the 10 captures above, it gives GRID OK for
all; on the build with the MBIST collars (bit `32814bfd`,
`usbtx_r4` to `usbtx_r6` in [`fpga/zcu104_demo/logs/mbloc_531cc01`](../fpga/zcu104_demo/logs/mbloc_531cc01)) three rounds of the 10 packets,
30 captures, pass the bytes, sigrok and the grid, with the largest grid distance again 26.7
and 6.7 ns [measured, board]. The bus must idle at J: D+ low (the host's
pull-down) and D- pulled up. A pin model that pulls both lines up shows D+ high, which the
firmware's idle loop takes for a K, the start of a received packet, so it never empties the
transmit FIFO.

## RX timing

Each edge restarts the timer. The decision for the next bit is a `waitp.to` timeout
about 1.5 bit after the edge (`EDGE`); an edge before the timeout is a 0, none is a 1.
Further 1s use 16-tick steps, so the decision drifts early by up to 0.3 bit over six 1s
at -1.5 %. That is the safe direction: code after a timeout takes up to 10 ticks before
the next `waitp`, so a late decision would detect the next edge late. After six 1s the
stuffed edge gets its own longer timeout (`STUFF`).

`test_usb_rx_margin` (11-byte DATA0 of 0xFF, 12 stuffed bits, 3 seeds per point, uniform
random edge jitter):

| Edge jitter | Rates that decode |
|---|---|
| 0 | -6.0 % to +4.5 % |
| +-75 ns | -3.0 % to +4.5 % |
| +-150 ns | -1.5 % to +3.0 % |

The spec points (+-1.5 % with up to +-150 ns, close to TUJR1 = 152 ns) pass.
`test_usb_rx` also passes all seven packets at 0 and +-1.5 %.

EOP: from J, SE0 is seen at the next decision (mid-bit). From K, D+ falling is first
taken as an edge, and SE0 is seen at the decision 1.5 bit later. An SE0 shorter than
about 1.1 us after a K is therefore missed, while TLEOPR allows 670 ns. Normal sources
send 1.25 us or more.

SYNC is not checked: any K starts a packet.

## Host FIFO limits

The FIFOs hold 4 bytes each way. One USB byte takes 5.3 us or more.

- TX, host writes L and the packet in one SPI burst at clk/8 without polling: up to
  6 packet bytes (`test_usb_tx_burst_limit`; 7 bytes lose one byte). This covers
  handshakes, tokens and DATA with up to 3 payload bytes. A lost byte stalls the
  firmware mid-packet, and a soft reset recovers it.
- TX, longer packets: the host reads the FIFO count (short STATUS, 5 bytes) and writes
  the free slots in one burst, repeatedly. 11-byte packets pass this way at clk/8 with a
  host that sends its SPI bytes back to back, as the test bench does. The board's host is
  slower: one SPI byte takes about 128 clocks from C (64 of SCK at clk/8, the rest register
  access) and 29 us from Python. From C, this loop ran the FIFO empty at the 4th byte of
  the 7- and 11-byte packets, and the packet stopped there (sigrok: CRC16 error). The board
  host now computes from the bit stream when the chip takes each byte (usb_feed.c "paced"
  in the board session's tree, above). Writing byte k when the chip takes byte k-2 passed
  the first 10 captures, but on a later build 1 of 10 stopped from its 6th byte: a gap of
  414 clocks, Linux scheduling the host late. Writing byte j once the chip has taken byte
  j-3 (the FIFO at most 3 of 4 full) gave the right bytes in 30 of 30, yet three captures
  had edges up to 146.7 and 46.7 ns off the grid: the FIFO ran empty for 2 to 5 clocks at
  byte boundaries, which a check of the bytes alone does not see (hence the grid verdict
  above). The same timing with one change passes every check: when the host is late, it
  sends the bytes already allowed, up to 3, in one SPI transaction with one command byte
  instead of one transaction each; 30 of 30 packets of up to 11 bytes [measured, board]. A host must keep the FIFO from running
  empty at every byte boundary, not only on average.
- RX, host not reading during the packet: 4 bytes are kept, and the trailer waits in
  the firmware until the host reads (`test_usb_rx_fifo_limit`: 3 and 4 bytes complete,
  7 bytes give the first 4 plus trailer 7). Tokens, handshakes and zero-length DATA
  fit.
- RX, longer packets: the host polls and reads during the packet. 11-byte packets pass
  this way at clk/8.

## Missing for enumeration with a real PC host

(For `usb_ls.pe`. `usb_dev.pe` below answers within the turnaround, checks and makes the
CRCs, and detects bus reset and keep-alive; the electrical items stay. `usb_dev.pe` has since
been enumerated by a PC on the FPGA board, with the electrical parts on a breadboard: see the
board paragraph at the end of this page.)

- Response time: a device must answer within 6.5 bit times (4.3 us) of the host EOP.
  A round trip through host SPI (read the packet and trailer, decide, write a reply)
  takes far longer. ACK/NAK and the IN data reply must come from the firmware itself
  (a preloaded reply, or automatic ACK after a good DATA). The firmware cannot check
  CRC16 at line rate in the space left.
- D- 1.5 kOhm pull-up for a device (host side 15 kOhm pull-downs), 3.3 V levels, and
  edge rates of 75 to 300 ns (Table 7-10 TLR/TLF), which need series resistors and
  capacitors on the chip pins.
- Bus reset (SE0 10 ms or more) and suspend (3 ms idle) detection, which the firmware
  does not do. As a host, keep-alive EOPs every 1 ms (11.8.4.1) and reset are also
  missing.
- The data toggle, the address after SET_ADDRESS, and the descriptors are host software.

# Device firmware (`firmware/usb_dev.pe`)

Checked in simulation, and on a board against a PC's USB host (below). A USB low-speed device (function) that
answers the host by itself within the bus turnaround time: it checks the CRC5 of
tokens and the CRC16 of data packets, makes the CRC16 of its own data packets, filters
tokens by address and endpoint, and sends ACK, NAK, STALL or DATA as the state bytes in
the data memory say. It detects bus reset and keep-alive. Host software (over SPI) arms
the endpoints and answers the device requests; it is only needed between transactions,
because every time-critical answer comes from the firmware. 258 of 512 words, one hart
(`harts=1`, START1 0). Pins as above: P0 = D+, P1 = D-. `firmware/usb_ls.pe` is unchanged.

## What the firmware does

- Receive: the same edge-timed decoder as `usb_ls.pe`, but the start of the packet is
  found by searching for the K K that ends SYNC, so a packet that starts while the
  firmware is still busy with the previous one is still read (the host may send the
  DATA packet 2 bit times after its token, TIPD). Each byte is stored in the data memory;
  more than 11 bytes are dropped. An EOP after a K is seen 200 ns after D+ falls (D- still
  low), after a J at the next bit decision.
- Token (3 bytes): CRC5 checked with `crc.lsb` (polynomial 0x14 reflected, init 0x1F;
  the register is set at the start of every packet), then address = ADDR and endpoint = 0
  or EPN. Another address or endpoint: no answer (8.3.1).
- IN: the state byte is the PID to send. NAK or STALL: that handshake. DATA0 or DATA1:
  the record at the IN pointer (`n`, then `n` data bytes, n = 0 to 8) is sent with that
  PID and a CRC16 the chip computes (`crc.lsb`, 0xA001, init 0xFFFF, sent inverted). The
  host ACK sets the state to NAK; with no ACK the state stays and the next IN sends the
  same packet again (8.6.4).
- OUT: if the OUT state is DATA0 or DATA1 the data packet goes straight into HOLD. After
  the data packet: its length must be 3 to 11 bytes (PID, 0 to 8 data bytes, CRC16), any
  other length gets no answer and sets STAT bit 0; then CRC16 checked (residue 0xB001); a
  bad CRC gets no answer. NAK or STALL
  state: that handshake. The expected DATA PID: ACK, the state becomes NAK and PSLOT =
  8 - data length. The other DATA PID (a repeat): ACK and dropped (8.4.6.3).
- SETUP to endpoint 0: always taken (8.4.6.4): EP0 IN := NAK, EP0 OUT := DATA0, STAT
  bit 3; the DATA0 is then taken like an OUT. SETUP to another endpoint: no answer.
- The first SYNC edge of an answer is TURN ticks after the EOP decision (`.equ TURN`,
  100 = 4 us), or later if the work takes longer (STATUS late flag, hart 0).
- Idle: an SE0 of 240 ns or more sets STAT bit 6 (keep-alive: a low-speed EOP, Table 7-2
  note 4 and 11.8.4.1). An SE0 that lasts about 2.6 us or more is a bus reset (TDETRST
  2.5 us, 7.1.7.5): ADDR := 0 and STAT bit 7, before the reset ends.
- Between packets the firmware takes host pokes from the FIFO.

## Data memory

The host writes 0x17 to 0x1F with DATA_W before the run (soft reset keeps the data
memory, power-on reset clears it, and 0 is not a valid state), reads everything with
DATA_R at any time, and changes bytes at run time with pokes.

| Address | Name | Meaning | Power-on / usual start |
|---|---|---|---|
| 0x00-0x0A | | received packet, PID first (the firmware's) | |
| 0x01-0x0B | | packet being sent, first byte at the highest address (the firmware's) | |
| 0x0C | PSLOT | PID of a DATA packet taken into HOLD, then 8 - its data length | |
| 0x0D-0x14 | HOLD | data bytes of the last taken SETUP or OUT | |
| 0x15-0x16 | | its CRC16 bytes | |
| 0x17 | ADDR | device address x 2 (bit 0 = 0). 0 after a bus reset | 0 |
| 0x18 | EPN | the second endpoint number, 1 to 15; 0 = endpoint 0 only | 0 |
| 0x19 | STAT | sticky flags, see below; the host clears them with a poke | 0 |
| 0x1A | EP0 IN | IN state of endpoint 0 | NAK 0x5A |
| 0x1B | EP0 IN pointer | address (0x20-0x9F frame buffer, or data memory) of the IN record | |
| 0x1C | EP0 OUT | OUT state of endpoint 0 | NAK 0x5A |
| 0x1D-0x1F | EPN IN, IN pointer, OUT | the same for endpoint EPN | NAK 0x5A, -, NAK 0x5A |

State values (the PID bytes of Table 8-1):

| State | IN token | Data packet after OUT or SETUP (good CRC16) |
|---|---|---|
| 0x5A NAK | NAK | NAK |
| 0x1E STALL | STALL | STALL |
| 0xC3 DATA0 / 0x4B DATA1 | send the IN record with this PID; host ACK: state = NAK | this PID: take into HOLD, ACK, state = NAK; the other one: ACK, drop |

STAT: bit 0 bad packet (PID check, unknown PID, token not 3 bytes, bad SYNC, seven 1s in
J), bit 1 CRC error (token CRC5 or data CRC16; seven 1s in K end up here because the rest
of the packet is decoded on and fails its CRC), bit 3 SETUP token for this device,
bit 6 SE0 seen while idle (keep-alive; also set at the start of a reset), bit 7 bus reset.

## Host software

- Poke: FIFO_W with two bytes, address then value, in one SPI transaction (the firmware
  waits for the second byte and hears nothing on the bus meanwhile). The firmware takes
  it between packets; when the STATUS in-count is back to 0 the byte is written.
- IN: write the record into the frame buffer with FRAME_W (it does not need the harts
  stopped; the firmware only reads the frame buffer), poke the pointer, then poke the
  state DATA0 or DATA1. When DATA_R reads NAK in the state, the host has ACKed the
  packet. The data toggle is kept by host software: alternate the PID per ACKed packet.
  A transfer longer than 8 bytes is one record per packet, armed one after the other;
  it ends with a short packet (a zero-length record when the length is a multiple of 8
  and less than requested).
- OUT: poke the state with the DATA PID expected next. NAK read back: 8 - PSLOT bytes in
  HOLD. Read HOLD before arming any OUT state again (one HOLD for both endpoints; a SETUP
  always overwrites it).
- SETUP: STAT bit 3 set and EP0 OUT reads NAK: the 8 request bytes are in HOLD. Clear
  STAT, then arm EP0 IN (control read) or EP0 OUT (control write) for the data stage, and
  the other direction with DATA1 for the status stage; or STALL both for an unsupported
  request.
- SET_ADDRESS: arm EP0 IN with a zero-length record and DATA1 (the status stage); when
  it reads NAK, poke ADDR = new address x 2 (9.4.6: the address changes after the status
  stage; the host then waits at least 2 ms, 9.2.6.3).

Enumeration as tested (`test_usb_dev_enumeration`): bus reset (SE0 50 us); GET_DESCRIPTOR
(device, wLength 64) at address 0: SETUP ACKed, three IN packets 8 + 8 + 2 bytes (DATA1,
DATA0, DATA1, CRC16 by the chip, checked by the host model), zero-length OUT status
ACKed; SET_ADDRESS(7): SETUP ACKed, zero-length DATA1 IN; address 0 then gets no answer;
GET_DESCRIPTOR(device, wLength 18) at address 7 returns the same 18 bytes. The device
descriptor is in the frame buffer as three records.

## Turnaround (measured)

USB 2.0 7.1.18.1: a device answers no earlier than 2 bit times (TIPD) and, for a
low-speed device (which must have a captive cable, 7.1.1.2), no later than 7.5 bit
times (TRSPIPD2) after the SE0-to-J of the host's EOP; 6.5 bit times (TRSPIPD1) is the
limit with a detachable cable. `test_usb_dev_turnaround`, delay from the host's SE0-to-J
to the device's first K in bit times (666.7 ns), min..max over five token bodies (so the
host packet ends in J or in K):

| Answer | Shipped TURN = 100 | TURN = 1 (as early as the firmware can) |
|---|---|---|
| NAK to IN | 4.57..4.85 | 1.93..2.21 |
| STALL to IN | 4.55..4.81 | 2.15..2.41 |
| NAK to OUT data | 4.55..4.59 | 2.15..2.19 |
| STALL to OUT data | 4.65..4.69 | 2.85..2.89 |
| ACK to OUT, 0 / 4 / 8 data bytes | 4.56..4.76 | 2.40..4.52 |
| ACK to SETUP data | 4.55..4.86 | 4.31..4.62 |
| DATA, 0 bytes, to IN | 4.55..4.84 | 3.59..3.88 |
| DATA, 4 bytes | 5.03..5.32 | 5.03..5.32 |
| DATA, 6 bytes | 5.75..6.04 | 5.75..6.04 |
| DATA, 8 bytes | 6.47..6.76 | 6.47..6.76 |

Every answer is inside 2 to 7.5 bit times with the shipped TURN, so a minimal device
fits the turnaround. DATA answers with 3 or more bytes are limited by the firmware, not
by TURN: copying a byte into the send buffer and through `crc.lsb` takes 6 ticks
(0.36 bit), and an 8-byte DATA packet starts 6.47 to 6.76 bit times after the EOP,
inside TRSPIPD2 (7.5) but above TRSPIPD1 (6.5) for some token bodies. With TURN = 1 the
fastest handshakes come before 2 bit times, which is why TURN is 100. The STATUS late
flag is set after any answer that needed more than TURN: `test_usb_dev_late_flag` reads
it after each kind of answer (one load each, the flag is sticky) and finds 0 after every
handshake, after the ACK of OUT and SETUP data up to 8 bytes and after DATA answers of 0
to 2 bytes, and 1 after DATA answers of 3 to 8 bytes. `tools/petime.py` reports the same
as a `VIOLATION` (`worst-path`, 103 instructions in `TURN` = 100 on the path of a 3-byte
DATA answer, [petime.md](petime.md)); for this firmware the flag means "this answer
started later than TURN", not a fault. The table was measured again on 2026-11-13 after
the length check below; the answers to OUT and SETUP data in the TURN = 1 column are two
ticks (0.12 bit) later than before, the column of the shipped TURN is unchanged.

**Over-long DATA packets (2026-11-13).** The CRC16 loop of a received DATA packet ran
once for every byte the packet was longer than its PID, and the receive buffer keeps 11
bytes. A packet of 12 bytes or more therefore had its CRC16 computed over the first ten
bytes received and the settings stored behind the buffer, which fails for any packet that
was not made for it, so such a packet got no answer (the 24-byte case of
`test_usb_dev_errors`). The static deadline check pointed at the loop (up to 256 rounds
inside TURN). `test_usb_dev_late_flag` showed it can be reached: with the first ten bytes
chosen so that this CRC16 comes out right, the device ACKed a 12-byte packet (4.59 bit
times), a 20-byte one late (6.65, late flag 1), a 25-byte one after 7.81 bit times, past
the 7.5 allowed, and a 51-byte one after 14.07. Now a DATA packet that is not 3 to 11
bytes long gets no answer (two more words; the same test: no answer, STAT bit 0, the
endpoint stays armed, late flag 0, also for packets of 1 and 2 bytes). What is left: the
byte count is 8 bits wide and not saturated, so a packet of 259 to 267 bytes counts as 3
to 11; its CRC16 is then computed over its first bytes only, within TURN.

Before the 200 ns SE0 check after a K was added, an EOP after a K was seen about one bit
later and 7-byte DATA answers reached 7.58 bit times; the measurement drove that change.

## Timing

- Transmit: the bit loop of `usb_ls.pe` (17, 17, 16 ticks). `test_usb_dev_in_data`:
  rate error 0.000 to -0.080 % per packet, edges within 26.7 ns of the nominal grid,
  EOP SE0 1320 or 1360 ns.
- Receive (`test_usb_dev_rx_margin`, uniform jitter on every edge, so an interval moves
  by up to twice the value; a device receiver must take +-75 ns to the next transition,
  TDJR1, Table 7-10; token and data 2 bit times apart):

| Jitter per edge | Asserted (+-1.5 %, 3 seeds each) | Sweep (one seed per rate) |
|---|---|---|
| 0 | pass | -3.0 % and +3.0 % pass; +-4.5 %, +-6.0 % fail |
| +-40 ns | pass | |
| +-75 ns (intervals +-150 ns, twice TDJR1) | pass | +3.0 % pass; -3.0 %, +-4.5 % fail |
| +-100 ns | not asserted | +1.5 %, +3.0 % pass; -1.5 %, -3.0 % fail |
| +-150 ns | not asserted | +1.5 % pass; -1.5 % fails |

  The spec point (TLDRATE +-1.5 % with TDJR1 +-75 ns between transitions) passes; the
  asserted +-75 ns per edge gives intervals up to twice TDJR1. Failures appear first at
  negative rate offsets (a slower host). `usb_ls.pe` passes +-150 ns in
  `test_usb_rx_margin` with one 8 x 0xFF packet (few edges); a point here needs a token
  and two data packets with many edges to pass, so the two numbers are not comparable.

- Bus reset: `test_usb_dev_reset_keepalive` sweeps the SE0 from 2.0 us in 100 ns steps:
  2.5 us and shorter are not a reset, 2.6 us and longer are; 500 us is a reset.

## What fits, and what was left out

| Item | Status | Limit or reason |
|---|---|---|
| Line coding, NRZI, bit stuffing, SYNC, EOP | yes | as `usb_ls.pe`; SYNC found by its K K end |
| Speed | low-speed 1.5 Mb/s | full-speed is 12 Mb/s, 2.1 ticks per bit: one bit of the loop needs 10 or more instructions |
| Token CRC5 check | yes | STAT bit 1 |
| Data CRC16 check (OUT, SETUP) and generation (IN) | yes | |
| CRC5 generation (sending tokens) | no | a device never sends tokens; host role is `usb_ls.pe` with host-supplied CRC; not written |
| Address filter (ADDR), endpoint filter (0 and EPN) | yes | one more endpoint only: each endpoint needs 3 bytes, and the 32 data memory bytes at `0x00` to `0x1F` that the firmware uses are full (it does not use the 96 bytes at `0xA0` to `0xFF`) |
| ACK, NAK, STALL by state, DATA toggle check on OUT | yes | |
| DATA toggle for IN | host software | the firmware sends the PID in the state; this saved the toggle logic |
| IN packet 0 to 8 bytes | yes | one record per packet; host software arms each packet (no multi-packet transfer in firmware) |
| SETUP always taken | yes | |
| Answering requests (GET_DESCRIPTOR, SET_ADDRESS, ...) | host software | not parsed in firmware; it is not time-critical (the device NAKs until armed) |
| Bus reset detection | yes | about 2.6 us measured |
| Keep-alive detection | yes | STAT bit 6 (a flag, not a counter: no byte left in the 32 data memory bytes the firmware uses) |
| Suspend (3 ms idle), resume, remote wakeup | no | host software can watch STAT bit 6; not written |
| Events through the FIFO | no | host software polls DATA_R; the FIFO carries pokes only |
| Isochronous, PRE, SOF | no | not used by a low-speed device |
| Response time setting at run time | no | `.equ TURN` only (3 more words) |
| D- 1.5 kOhm pull-up, 3.3 V levels, edge rates | outside the chip | as for `usb_ls.pe` |

The firmware only reads the frame buffer and keeps everything it writes in the data memory
(the 32 bytes at `0x00` to `0x1F`; stores it does not need go to `0xA0` and up, where
nothing reads them). A firmware store to the frame buffer in the same clock as a host FRAME_W word
drops the host's word (`src/project.v`, the capture memory write port takes the store),
so a receive buffer there could lose descriptor bytes the host is writing. That is why
HOLD and the receive buffer share the small data memory and why there is one HOLD.

## CRC settings (G11)

The firmware uses exactly the `crc` instruction settings that `firmware/crc.pe` takes and
that `test/test.py` `test_crc_standard_check_values` checks against the catalogue:

| CRC | `crcpoly` | `crcset` | Direction | Final | Check value of "123456789" |
|---|---|---|---|---|---|
| CRC-16/USB | 0xA001 | 0xFFFF | `crc.lsb` (LSB = 1) | xor 0xFFFF | 0xB4C8 (register 0x4B37) |
| CRC-5/USB | 0x0014 | 0x001F | `crc.lsb` (LSB = 1) | xor 0x1F | 0x19 (register 0x0006) |

`usb_dev.pe` loads 0x00/0x14 and 0x00/0x1F at the start of each packet (CRC5) and
0xA0/0x01 and 0xFF/0xFF in `c16` (CRC16). On receive it compares the register after the
CRC bytes with the residue of a good packet (0x06, 0xB001) instead of inverting; on
transmit it sends `crcgl`, `crcgh` xor 0xFF. `test_usb_gen_model` checks these settings
and residues with the bit model of `test.py`, and the line model reproduces the
crcdes.pdf packets. `test.test_crc_standard_check_values` was run again for this
(PASS, registers above).

## Tests (`test/test_usb_gen.py`)

The reference is a low-speed host model written from USB 2.0 chapters 7 and 8: the line
functions of `test_usb.py` (NRZI, stuffing, SYNC, EOP, CRC5/CRC16, token format, checked
there against crcdes.pdf) and, in this file, the PID check, handshake rules (Tables 8-4,
8-6, 8.4.6.4), data toggle, control transfers with NAK retries, turnaround and host
timeout (16 to 18 bit times, 7.1.19.1), keep-alive and reset. The host model decodes the
device's packets from the pin edges and checks CRC16 and PIDs itself.

| Test | What it checks | Result | Sim time | Wall time |
|---|---|---|---|---|
| `test_usb_gen_model` | line model against crcdes.pdf; CRC-5/USB, CRC-16/USB check values and residues with the `test.py` bit model | PASS | 0 | 0 s |
| `test_usb_dev_handshakes` | ADDR / EPN 0/0, 5/1, 127/15, 42/6: NAK and STALL to IN, other address and endpoint get no answer, OUT taken (ACK, HOLD, PSLOT), NAK until armed, repeated toggle ACKed and dropped, STALL to OUT | PASS | 7.6 ms | 44 s |
| `test_usb_dev_in_data` | DATA0/DATA1 with 0 to 8 bytes, CRC16 from the chip checked by the host model, host ACK -> NAK, no ACK -> same packet again; transmit timing | PASS | 3.1 ms | 17 s |
| `test_usb_dev_turnaround` | 17 kinds of answer x 5 token bodies, shipped TURN and TURN = 1; asserts 2 to 7.5 bit times | PASS | 28.0 ms | 174 s |
| `test_usb_dev_enumeration` | bus reset, GET_DESCRIPTOR(device) at address 0, SET_ADDRESS(7), GET_DESCRIPTOR(device) at 7, with host software over SPI | PASS | 4.3 ms | 25 s |
| `test_usb_dev_reset_keepalive` | three keep-alives set only STAT bit 6; SE0 sweep 2.0 to 3.3 us; 500 us reset; answers at address 0 after it | PASS | 3.6 ms | 19 s |
| `test_usb_dev_errors` | token CRC5, data CRC16, PID check, 4-byte token, seven 1s in K and in J, 24-byte packet (settings not overwritten): no answer, STAT set | PASS | 2.3 ms | 12 s |
| `test_usb_dev_rx_margin` | spec points and sweep, see Timing | PASS | 57.4 ms | 364 s |
| `test_usb_dev_late_flag` (added 2026-11-13) | the late flag after each kind of answer; DATA packets of 12, 20, 25 and 51 bytes with a CRC16 made to fit, and of 1 and 2 bytes, after an armed OUT | PASS | 31.5 ms | 169 s |

All 8 PASS in one run (`COCOTB_TEST_MODULES=test_usb_gen`), 658 s; the margin test
was run again alone after its sweep was widened (PASS, 364 s, numbers above).
`test_usb.py` (6 tests, `usb_ls.pe`) still passes, 92 s.

Rerun of the whole module on commit `b4edcc2` (2026-11-11 22:28, Icarus Verilog 11.0, cocotb 2.0.1, RTL, two simulations sharing the machine): `test_usb_gen` TESTS=8 PASS=8 FAIL=0 SKIP=0, 631 s wall; every test listed above passed.

Rerun with the length check and the ninth test (2026-11-13, RTL of `92b38df`, same tools, three simulations sharing the machine): `test_usb_gen` TESTS=9 PASS=9 FAIL=0 SKIP=0, 138.2 ms simulated, 756 s wall. On the firmware as it was, `test_usb_dev_late_flag` fails with `over-long DATA0 of 12 bytes (answer, bit times, late, STAT, OUT state): ('ACK', 4.59, 0, 0, 90)`.

Rerun of the whole module on commit `b4edcc2` (2026-11-12 00:26, Icarus Verilog 11.0, cocotb 2.0.1, RTL, two simulations sharing the machine): `test_usb` TESTS=6 PASS=6 FAIL=0 SKIP=0, 68 s wall: `test_usb_tx`, `test_usb_rx`, `test_usb_rx_margin`, `test_usb_rx_fifo_limit`, `test_usb_rx_stuff_error` and `test_usb_tx_burst_limit` all passed.

## Controls

Each change was made in a copy of the firmware, on `b4edcc2` (2026-11-12). `test_usb.py` reads `USB_FW`; `test_usb_gen.py` has no such variable, so its run used a copy of the repository with only `firmware/usb_dev.pe` changed. Both fail:

| Firmware | Change | Test | Caught by |
|---|---|---|---|
| `usb_ls.pe` | No stuffed 0 after six 1s on transmit (`t1: djnz r2, tw` replaced by `jmp tw`) | `test_usb_tx` | The first three packets (SETUP token, ACK, a 7-byte DATA1 with no stuffed bit) decode right; the next one, which needs a stuffed bit, fails with "missing stuffed bit". `test_usb_tx_burst_limit`, which the name filter also selects, passes with this change |
| `usb_dev.pe` | CRC-16 register started at 0 instead of `0xFFFF` (`ldi r0, 0xFF` before `crcset` in `c16` replaced by `ldi r0, 0`) | `test_usb_dev_in_data` | The 0-byte DATA0 still passes; the 1-byte DATA1 (`4B 30`, CRC bytes `00 14`) fails the host model's CRC-16 check |

## Gate level

`test_usb` (`usb_ls.pe`) on the hardened netlist of commit `7c40aac` (md5 `06966f3f`) in the Tiny Tapeout local-check container (cocotb 2.0.1, Icarus Verilog 13.0), 2026-11-11: TESTS=6 PASS=6 FAIL=0, 1,979 s wall with six modules sharing the machine; test file and firmware the same as in `b4edcc2`. `test_usb_gen` (`usb_dev.pe`) was started on the same netlist on 2026-11-11 with a test file and firmware the same as in `b4edcc2`; when this page was written (2026-11-12 00:40) it had passed 7 of its 8 tests, every one except `test_usb_dev_rx_margin`, which was still running. Logs outside the repository; `docs/verification.md` section 6 lists the other modules.

Board: the transmitters of `usb_ls.pe` and `usb_ls_h.pe` have sent the five test packets on the FPGA board, decoded by sigrok (section ".h bit boundaries"). `usb_dev.pe` has been enumerated by a real PC host on bit `ad022a41`, built from F5t-d66's RTL (2026-11-18, through the breadboard's series resistors, D- pull-up and capacitors): the host found the device 10 of 10 times, 8 reached configuration 1 with no host error, 1 after the host's own retry, 1 failed SET_CONFIGURATION (-75). The chip-side log of the two runs that went wrong shows a descriptor cut short, which points at the board host's Python feeder (about 6 us per access) rather than the chip; that is not yet separated ([record](../fpga/zcu104_demo/logs/usb_enum_f5t_20261118/RESULT.md)). On 2026-11-19, after the PC's hub port had been out of service and the cable was plugged in again, the host configured it 3 of 3 times on `ad022a41` (one after the host's own retry) and 3 of 3 times on `cc9fbbae`, the bit of the area-reduced RTL `1ea8457` ([record](../fpga/zcu104_demo/logs/usb_replug_20261119/RESULT.md)); the 0 of 3 of that bit on 2026-11-18 came while the port was out of service ([record](../fpga/zcu104_demo/logs/area_cc9fbbae_20261118/RESULT.md)). The receivers of `usb_ls.pe` and `usb_ls_h.pe` have not been run on the board.
