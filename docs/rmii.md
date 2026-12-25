# RMII (`firmware/rmii_pb.pe`)

RMII is a setting of the Protocol Block of core 0 (`src/pe_pblock.v`, [pblock.md](pblock.md), LMOD): the dibits on two lanes, TX_EN as the frame-enable pin, CRS_DV as the frame-valid lane, the preamble, the CRC-32, the interframe gap and the address rule are set by `firmware/rmii_pb.pe` and by the host's line settings; there is no RMII hardware of its own. It runs at 10 Mbit/s or 100 Mbit/s (both in simulation; 100 Mbit/s on a real chip is not claimed until a setup and hold budget in both directions, over process, voltage and temperature and including the PHY and the board, closes, see Limits), on the 128-byte frame buffer, with the host commands `FRAME_W`, `FRAME_TX`, `RX_ARM`, `RX_STATUS`, `CAP_R` and the hart instructions `rxarm`, `rxwait`, `rxbytes`, `txframe`, `ld`/`st` at `0x20` + byte, as 10BASE-T ([ethernet_pb.md](ethernet_pb.md)). `firmware/net.pe` answers ARP and ping on RMII with the same binary.

Simulation only: no PHY has been connected.

Source: RMII Specification Rev. 1.2, RMII Consortium (AMD, Broadcom, National Semiconductor, Texas Instruments), 20 March 1998, the copy National Semiconductor published at `www.national.com/appinfo/networks/files/rmii_1_2.pdf` (retrieved from the Internet Archive, 10 pages, MD5 `18d244f7698a49e569ac0750445c306d`). Section numbers below are of that text. The interframe gap of 96 bit times is IEEE 802.3's, not part of RMII.

## Pins

| Signal | Pin | Direction | RMII section |
|---|---|---|---|
| TX_EN | uio P0 | out | 5.4 |
| TXD0 | uio P1 | out | 5.5 |
| TXD1 | uio P2 | out | 5.5 |
| RXD0 | uio P4 | in | 5.3 |
| RXD1 | uio P5 | in | 5.3 |
| CRS_DV | uio P6 | in | 5.2 |
| REF_CLK | the chip clock (`clk`, 50 MHz) | - | 5.1 |
| RX_ER | not used | - | 5.7 (the MAC "is not required to use" it) |

REF_CLK needs no pin: the specification lets the clock come "from an external source" to both the PHY and the MAC (5.1), and the chip clock is that source. The board must give one 50 MHz +-50 ppm clock with a duty cycle of 35 % to 65 % to the chip's clock input and to the PHY's REF_CLK input. P3 and P7 stay free; the other hart can run the PHY's MDIO management on them (`firmware/mdio.pe` has a Clause 22 station).

Between frames the chip drives TX_EN and TXD at 0. After a soft reset it releases them (output enable 0) until the host sets RMII up again; a released pin must read 0 at the PHY (the DP83848C TX_EN input has a pull-down, SNLS266E p. 6; on the TT board the RP2 SDK sets every pin pull-down, [bringup.md](bringup.md)).

`LINE_CFG` (host command `0x42`) does not select RMII: the byte is reserved and selects no unit. `RX_MATCH` (`0x45`) takes its six bytes and keeps none; the station address of the address rule is a setting of `rmii_pb.pe` (below). `test_outputs.test_eth_cfg_old_rmii_values_select_nothing` checks both at the pins.

## Host procedure

The settings live in the Protocol Block and in the line settings, which a soft reset clears. The program memory is kept by a soft reset. The host sets RMII up after reset and again after every soft reset:

1. Stop the harts, load the program with `rmii_pb.pe` from word 512 (alone, or after another program of at most 512 words such as `net.pe`).
2. `DATA_W` at 0x18: `CFG` (bit 2 100 Mbit/s, else 10; bit 1 address filter), then the six bytes of the station address (only with bit 1).
3. `SU_OWN 1`, hart 1 PC 512, soft reset, run hart 1; wait until it halts.
4. `SU_OWN 0` if hart 0 sends and receives with `txframe`/`rxarm` (as `net.pe` does).
5. `LINE_W 1`: CRC width 31, generator `0xEDB88320` (four bytes, low first), residue `0xDEBB20E3`, `TXBASE` `0x40` (transmit area from word 0; bit 6 rx_lock), prefix `0x70`, `0x55`, `0xD5`, no tail; then `LINE_W 0`: `LCFG` `0xDE` (fb_tx, fb_rx, crc_rx, init 1, inverted output, prefix), plus `0x20` (crc_tx) for the chip's FCS.

After that the host sends with `FRAME_W` and `FRAME_TX`, receives with `RX_ARM`, `RX_STATUS` and `CAP_R`, and the owner hart uses `txframe` and `rxarm`. `setup_pb` and the `Bench` adapter in `test/test_su_lmod.py` are this procedure in the tests.

## Bit timing at 50 MHz

- Dibits (6.0, Figure 5): byte bit 0 first, on TXD0/RXD0, bit 1 on TXD1/RXD1.
- 10 Mbit/s: every dibit is held for ten clocks (clocked mode, `DIVI` 10, a bit of two units), so that it "may be sampled every 10th cycle, regardless of the starting cycle within the group" (5.5.2 for TXD, 5.3.2 for RXD). Receive: `EDGE` emode 3 on RXD0 with a bit of two units, sampled in its middle, every RXD0 edge restarting the bit.
- 100 Mbit/s: one dibit per clock (5.5.1, 5.3.1): `DIVI` 1 with `SLNK` seg1 (direct shift) on transmit, `EDGE` emode 3 with a bit of one clock on receive.
- Transmit (5.4, 5.5): TX_EN is high while a word is loaded; then 7 x `0x55`, `0xD5` (the prefix), the bytes from the buffer and, with crc_tx, the CRC-32 FCS. TXD is 00 whenever TX_EN is low. The next frame starts 96 bit times after TX_EN fell (`pe_pulse` GAP: 480 clocks at 10 Mbit/s, 48 at 100).
- Receive (5.2, 5.3): the sync ends at the first repeated 1 on RXD0 with CRS_DV 1; the start pattern then takes 01 01 01 01 01 11 before the first data dibit. The shortest preamble taken is 7 dibits of 01 before the 11 (`test_su_lmod_preamble_len` with 5 to 9; RMII 1.2 5.3.1 sets no minimum). A dibit is data while CRS_DV is 1 in it or in the dibit before; two 0 in a row end the frame (5.2). A frame that ends before its first byte gives no receive event and the receive stays armed (frame rule line 1); frame rule line 0 is the address rule (station address or all ones).

## Frame buffer bandwidth at 100 Mbit/s

| Path | Needed at 100 Mbit/s | Available |
|---|---|---|
| Line read (frame to TXD) | one byte every 4 clocks: one word every 8 clocks | the line units' four-word read cache in front of the shared SRAM (`project.v`, `u_shm`) |
| Line write (RXD to frame) | one word every 8 clocks | the four-word write queue of the shared SRAM; the buffer counts as owned until the queue is empty |
| Host loading a frame (`FRAME_W`) | not streamed: the frame is loaded before `FRAME_TX` | 0.78 MB/s (SPI at clk/8) |
| Firmware (`ld`/`st`) | not streamed: a frame is read and rewritten after it has arrived | one byte per tick per hart |

`test_shm.test_shm_rmii100_stress` sends and receives 128-byte frames at 100 Mbit/s while both harts ask for the SRAM port on 16 of every 18 edges: the frames on TXD and in the buffer are exact and the harts' stores land. Neither the host nor the firmware has to keep pace with the line, because a frame is complete in the buffer before it is sent and before the firmware reads it. The buffer holds 128 bytes (longer frames are counted and checked, only their first 128 bytes are kept), and one frame is received per arm.

## Firmware tick budget

The firmware never handles a bit: the Protocol Block does the dibits, the preamble, the CRC and the gap. The receiver must be armed again before the next frame starts: the interframe gap is 96 bit times, 9.6 us (240 ticks) at 10 Mbit/s and 0.96 us (24 ticks) at 100 Mbit/s, and `net.pe` re-arms right after `txframe` returns. A responder that has to answer every frame of a back-to-back burst needs a second buffer, which the chip does not have.

## Checks

`test/test_rmii.py` holds a PHY model written from the specification text (sections in its docstring), not from the RTL, and the case functions `tx_cases`, `rx_cases` and `net_cases`; `test_rmii_model` checks the model against Figure 4 (preamble 01, SFD ends with 11), Figure 5 (bit order) and the CRC-32 of a frame with its FCS (`zlib`). `test/test_su_lmod.py` runs those cases on the Protocol Block's pins with `rmii_pb.pe` and the host procedure above.

| Test | Checks |
|---|---|
| `test_su_lmod_tx`, `test_su_lmod_tx100` | 60, 1, 127 and 128 bytes with the chip's FCS and one with the host's FCS: every dibit held exactly 10 (1) clocks, the same frame decoded at all ten sampling phases, TX_EN exactly as long as the dibits, TXD 00 while TX_EN is low, two frames sent back to back 96 bit times apart; a soft reset releases TX_EN and TXD, and between frames they stay driven |
| `test_su_lmod_rx`, `test_su_lmod_rx100` | PHY output delay 1 to 19 ns; CRS_DV rising anywhere in the first dibit with up to ten dibits of 00 before the preamble; CRS_DV toggling for 1 to 3 nibbles (5.2); a shortened preamble; a 300-byte frame (length 300, first 128 bytes kept); a bad FCS; too short a preamble (no start); at 100 Mbit/s a false carrier (RXD = 10, no start); the address rule |
| `test_su_lmod_net`, `test_su_lmod_net100` | `firmware/net.pe` unchanged: ARP reply, echo replies to the Linux and Windows default pings and the largest that fits, a request for another IP ignored, each reply checked against the RFC models of `test_net.py`; the turnaround of every exchange against the 96 bit-time gap |
| `test_su_lmod_preamble_len`, `test_su_lmod_zero_len`, `test_su_lmod_feeder_late`, `test_su_lmod_rw` | the shortest preamble, frames that end before their first byte, a late feeder at word boundaries (and a stall as control), the LMOD read-back |
| `test_dual_role.test_pad_one_bit_per_edge_line_units` | at 10 and 100 Mbit/s while a frame is sent: no uio pad changes its output bit and its enable at one edge, no bus line has a zero-width pulse, TX_EN, TXD0 and TXD1 move |
| `test_rx_arm_void.test_rx_void_rmii_capture` | an arm request refused while the capture is armed clears done, ok and len of the frame before; the next frame is taken |

Planted bugs in `test/controls.sh` (entries `lmod*`, `rx_void_line_off_rmii`, `shm_cache_1word`) must make the named tests fail.

Timing: item 12 of `tools/hard_gate.py` (`tools/rmii_io.sh`) reports the setup and hold slack of TX_EN, TXD0 and TXD1 (`uio_out[0]` to `uio_out[2]`) against the PHY's window (information only, below).

## Limits

- Not run with a PHY. The I/O timing at 100 Mbit/s is not verified: RMII asks for 4 ns setup and 2 ns hold at the receiving end around the REF_CLK rising edge (7.4), so the chip's TXD and TX_EN must reach the PHY 2 to 16 ns after the board clock edge, and the PHY's RXD and CRS_DV must be stable at the chip's internal sampling edge. Both depend on the clock insertion delay and the pad and Tiny Tapeout multiplexer delays, which are not known here. At 10 Mbit/s each dibit lasts 200 ns: the receiver takes the phase from the data itself, and under any fixed output delay at least nine of the ten REF_CLK edges inside each transmitted dibit meet setup and hold (200 ns minus the 6 ns window); which of the ten edges the PHY samples is its own choice (5.5.2), so the one edge near a change can still miss.
- **Unverified risk at 100 Mbit/s: the Tiny Tapeout clock and output paths.** The chip clock reaches this block through the Tiny Tapeout input pad and multiplexer, and `uio_out` leaves through the multiplexer and an output pad; neither delay is in this block's STA, and no value for the IHP shuttles was found (2026-11-27). The published figures are for SKY130: "a latency (insertion delay) of up to 10 nanoseconds between the chip's I/O pad and your project's clock" (tinytapeout.com/specs/clock, Tiny Tapeout 4 and later) and, on Tiny Tapeout 3.5 silicon, "the worst round trip latency was measured to be 20 ns" with "delay variance between different IO pins ... less than 2ns" (tinytapeout.com/specs/gpio). With one board clock for the chip and the PHY, TXD and TX_EN change at the PHY about (clock input delay + this block's clock-to-output + output path + board) after a REF_CLK edge; the PHY needs them 4 ns before and 2 ns after each rising edge (DP83848C SNLS266E T2.26.2, T2.26.3; RMII 7.4), a 6 ns keep-out in each 20 ns period. With the SKY130 round trip alone (20 ns) that sum is more than one period, so whether the change lands outside the keep-out depends on values that are not known for IHP; the sum minus whole periods, over all corners and pins, has to stay between 2 and 16 ns after an edge. A board test on the ZCU104 cannot show this: the FPGA build has no Tiny Tapeout multiplexer or pads. At 10 Mbit/s the receiver side is unaffected and at least nine of ten edges per transmitted dibit meet the PHY's window (above).
- Full duplex only: there is no collision detection or backoff (5.6). Set the PHY to full duplex over MDIO.
- One frame per arm and 128 bytes kept, as for 10BASE-T; frames arriving while the firmware works are lost.
- Change the line settings only while the line is idle: a `LINE_W` that would switch while the Protocol Block sends or holds an armed receive is not taken (`cfg_late`, [pblock.md](pblock.md)); a soft reset stops a frame in the next clock (the PHY sends a truncated frame with a bad FCS).
- RX_ER is not read (the PHY replaces the data of an errored frame so that the FCS fails, 5.3.3).
