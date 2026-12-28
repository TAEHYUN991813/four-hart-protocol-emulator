# 10BASE-T (`firmware/eth_pb.pe`)

![Timing diagram of TD+ on pin P4 and TD- on pin P5, both driven by the chip in green, TD- the inverse of TD+. Above them the bits 1 0 1 0 1 0 1 0 (end of preamble), 1 0 1 0 1 0 1 1 (start of frame 0xD5, highlighted) and 1 1 1 1 1 1 1 1 (destination 0xFF). One bit lasts 100 ns.](fig/wave_eth.png)

*The chip sends the end of the preamble (0x55), the start-of-frame byte 0xD5 and the first byte of a broadcast destination (0xFF) on the differential pair TD+ and TD-. \
Each bit is a change in its middle, up for 1 and down for 0, at 10 Mbit/s. \
From the simulation of the Ethernet test (`test_eth_pb`) on the submitted RTL, not from a board ([the data](fig/src/README.md#the-waveforms)).*

10BASE-T is a setting of the Protocol Block of core 0 (`src/pe_pblock.v`, [pblock.md](pblock.md)): the
Manchester line code, the end of frame, the link pulses, the receiver and the address filter are
set by `firmware/eth_pb.pe` and by the host's line settings; there is no Ethernet hardware of its
own. \
**With a PC, on the KD240 FPGA board (2026-12-28, bit `8d3493e8`, the submitted RTL).** A cable joined the chip to a USB network card of a Linux PC, whose TCP/IP was unchanged. \
It got an answer to 1,000 of 1,000 pings and 200 of 200 UDP packets. \
300 of 300 TCP connections brought back every byte, and so did 50 of 50 while 5 % of the frames were dropped on purpose ([evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)).

Line rules: IEEE 802.3 Clause 14 and 7.3.1.1 as quoted in [architecture.md](architecture.md)
(the 802.3 text itself was not read for this page; the interframe gap of 96 bit times, 4.4.2, is
not checked here).

## Pins

| Signal | Pin |
|---|---|
| TD+ | uio P4 (out) |
| TD- | uio P5 (out, the complement of P4 in a frame) |
| receive line (one level from a receiver, 0 while the line is quiet) | uio P6 (in) |

A 10BASE-T receiver chip gives a quiet line as 0. \
On the KD240 board the FPGA pin reads one wire of the pair, which rests at 1, and [`rx_squelch.v`](../fpga/kd240_chip/rxsq/rx_squelch.v) beside the chip makes the 0. \
Ping and UDP work without it; a program that waits for a quiet line before it sends again needs it.

10BASE-T uses three of the eight protocol pins. \
A capture of the uio pins (`CAP_*`) records P4 to
P6 while 10BASE-T is set up: P4 and P5 read 0 between frames and P6 reads the receive line.

Between frames the chip drives P4 and P5 at 0 (`SMP.pz`). \
After a soft reset it releases them
(output enable 0) until the host sets 10BASE-T up again. \
On the TT board a released pin reads 0
(the RP2 SDK sets every pin pull-down, [bringup.md](bringup.md)); another board needs a pull-down
on P4 and P5 (a DP83848 TX_EN input has one, SNLS266E p. 6).

## Host procedure

The settings live in the Protocol Block and in the line settings, which a soft reset clears. \
The
program memory is kept by a soft reset. \
The host sets 10BASE-T up after reset and again after
every soft reset:

1. Stop the harts, load the program with `eth_pb.pe` from word 512 (alone, or after another
   program of at most 512 words such as `net.pe`).
2. `DATA_W` at 0x18: `CFG` (bit 0 link pulses, bit 1 address filter), then the six bytes of the
   station address (only with bit 1).
3. `SU_OWN 1`, hart 1 PC 512, soft reset, run hart 1; wait until it halts.
4. `SU_OWN 0` if hart 0 sends and receives with `txframe`/`rxarm` (as `net.pe` does).
5. `LINE_W 1`: CRC width 31, generator `0xEDB88320` (four bytes, low first), residue `0xDEBB20E3`,
   `TXBASE` `0x40` (transmit area from word 0; bit 6 rx_lock: while a receive is armed, `FRAME_W` and
   a hart's buffer store are dropped), prefix `0x70`, `0x55`, `0xD5`, `TAIL` `0x95` (TD+ 1, TD- 0
   for 6 units: 300 ns); then `LINE_W 0`: `LCFG` `0xDE` (fb_tx, fb_rx, crc_rx, init 1, inverted
   output, prefix), plus `0x20` (crc_tx) for the chip's FCS.

After that the host sends with `FRAME_W` and `FRAME_TX`, receives with `RX_ARM`, `RX_STATUS` and
`CAP_R`, and the owner hart uses `txframe` and `rxarm`. \
`test/eth_pb_mode.py` is this procedure in
the tests.

## What the chip does

- Transmit: a frame is the prefix (7 x `0x55`, `0xD5`), the buffer bytes and, with crc_tx, the
  FCS; every bit cell is 100 ns, the edges on a 50 ns grid; TP_IDL holds TD+ 1, TD- 0 for 300 ns
  after the last cell.
- Receive: EDGE emode 2 on P6. \
  A middle edge is expected 8 to 14 half clocks after the last one,
  an edge within 2 half clocks of a middle edge is noise, 16 alternating bits come before the
  sync, and the sync ends only on a repeated 1 (the 11 of the SFD; SPVH bit 6 and bit 5): a
  preamble that ends in a repeated 0 does not start a frame. \
  18 half clocks after the last
  middle edge end the frame (edges between bits do not restart that count). \
  `RX_STATUS` reports done, FCS ok and the length; `RX_ARM 0` cancels and clears them.
- Address filter (`CFG` bit 1): a frame rule compares the first six bytes with the station
  address, takes all ones too, and drops any other frame (the receive stays armed).
- Link pulses (`CFG` bit 0): 100 ns on TD+, every 800,000 clocks (16 ms). \
  The first pulse comes
  800,001 clocks after the last write of `eth_pb.pe` to the pulse module; after a frame the first
  pulse comes 800,016 clocks after the start of TP_IDL (inside 16 +- 8 ms).
- `txframe` lengths 0x81 to 0xFF send one immediate-byte frame (pe_pblock.v 1546 to 1548); firmware for
  10BASE-T must not use them. \
  The host's `FRAME_TX` ignores lengths above 128.
- Response time of `net.pe` (ARP request end to the first reply edge): 14,360 ns in the
  simulation.

## Tests

`ETH_PB=1 make COCOTB_TEST_MODULES=eth_pb_mode,test_eth,test_eth_rx,test_net,test_udp` runs the
10BASE-T tests on these settings (`test/tb.v` `ETH_PB`: TD+/TD- read from P4/P5 as the board sees
them, the receive line on P6; `tools/ci_shards.py` runs each module this way). The link pulse
clocks are judged by `test_eth_pb2` (above).
`test_eth_pb` checks transmitted frames and the broken preamble, `test_eth_pb2` the link pulse
clocks and the quiet state with link pulses off.
