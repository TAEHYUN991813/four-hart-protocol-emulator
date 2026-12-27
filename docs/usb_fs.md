# USB full speed on the Protocol Block (`firmware/usb_fs_pb.pe`)

![Timing diagram of D+ and D-. First a host packet in blue: sync and IN, then address 0. After a gray gap the chip's packet in green: DATA1, the bytes 12 01 00 02 00 00 00 08, then CRC. One bit lasts 83 ns.](fig/wave_usb.png)

*The host sends an IN token to address 0, endpoint 0; after a short gap the chip, as the device, answers with a DATA1 packet holding the first 8 bytes of its device descriptor (12 01 00 02 00 00 00 08) and its CRC. \
Each packet starts with a sync pattern and ends with both lines low. \
From the simulation of the USB test (`test_usb_fs_turn_pb`) on the submitted RTL, not from a board ([the data](fig/src/README.md#the-waveforms)).*

USB 2.0 full speed (12 Mb/s) needs 4.17 clocks per bit at the fixed 50 MHz chip clock, about two hart ticks, so the bit-level work (NRZI, bit stuffing, SYNC, EOP, clock recovery, CRC16) is done by the generic Protocol Block of core 0 in line mode ([pblock.md](pblock.md)) and the firmware handles whole packets. \
The chip has no USB hardware: a host preset (`usb_fs` of `tools/line_presets.py`, written with `LINE_W`) and the firmware's own writes of the block's registers set it up, and the packets go through the frame buffer, the host commands `FRAME_TX`, `RX_ARM`, `RX_STATUS` and the hart instructions `txframe`, `rxarm`, `rxwait`, `rxbytes` that every line-mode protocol uses.

`firmware/usb_fs_pb.pe` is a full-speed HID device on that block: it answers every request of a Linux-like enumeration within the bus turnaround and sends interrupt IN reports. \
On the FPGA board a PC's USB host enumerated it on the v1 RTL in 3 of 3 runs ([evidence](../evidence/board_submitted_45bdd3f5_20261208)); not yet on v2 or on a chip. \
What a test on the chip needs is in [Demonstration with a Linux host](#demonstration-with-a-linux-host).

Spec references are to USB 2.0 (usb_20.pdf from usb.org, the 2025-06-03 package used for `docs/usb_ls.md`).

## 1. Bit timing at 50 MHz

One full-speed bit is 83.33 ns, 4.167 clocks. \
The chip clock stays at 50 MHz, so every edge the chip sends is on a clock grid and off the ideal USB grid by a quantization error.

### Source jitter: what the spec asks and what the grid gives

USB 2.0 7.1.13.1.1 measures data jitter as the time between transitions minus N x TPERIOD. \
Table 7-9 limits it for a full-speed source to TDJ1 = +-3.5 ns between consecutive transitions and TDJ2 = +-4 ns between paired transitions (J-to-K to the next J-to-K), frequency tolerance included; TFDEOP = -2 to +5 ns from the last transition to the SE0 of the EOP. \
A receiver must decode transitions with TJR1 = +-18.5 ns (consecutive) and TJR2 = +-9 ns (paired) of jitter (Table 7-9; Table 7-4 derives these from the source plus five hubs at 3.0 / 1.0 ns each), within a quarter bit of the nominal edge (7.1.15.1).

| Output grid | Bit lengths | Edge error, peak to peak | Any interval vs N bits | vs source TDJ1 / TDJ2 | vs receiver TJR1 / TJR2 |
|---|---|---|---|---|---|
| Rising edges only (20 ns) | 80, 100 ns (4 or 5 clocks, 25 clocks per 6 bits) | 16.67 ns | up to 16.67 ns | exceeds both | 16.67 < 18.5, but 16.67 > 9: **paired fails** |
| Both edges (10 ns) | 90, 80, 80 ns (25 half clocks per 3 bits) | 6.67 ns | up to 6.67 ns | exceeds by 3.17 / 2.67 ns | 6.67 < 18.5 and 6.67 < 9 |

(`test_usb_fs_model` computes the second row from the bit pattern; the first row is the same calculation on a 20 ns grid. Frequency adds nothing: 250 ns per 3 bits is exactly 12.000 Mb/s, so the rate error is the clock crystal's, a few tens of ppm against +-2500 ppm of TFDRATE, 7.1.11.)

**Decision: send on both clock edges, and put the fine edges of the delay lines on top.** The rising-edge-only output is outside the receiver's paired-transition tolerance (16.67 ns against TJR2 9 ns). \
With both edges every transition is 0, 3.33 or 6.67 ns after the ideal grid: inside what every compliant receiver must accept, but outside the source limits of Table 7-9 by up to 3.2 ns. \
The fine edges below bring the error under 1 ns.

### How the edges are made

- The Protocol Block counts bits in half clocks with a fraction: `DIVI` 8, `DIVK` 1, `DIVM` 3 give a bit of 8 1/3 half clocks, so three bits are 9, 8 and 8 half clocks (`finit` 2 sets where the pattern starts). \
  The table mode with `W00` to `W11` and `LVL` makes NRZI on D+ (P0) and D- (P1), and the stuffing setting inserts a 0 after six 1s ([pblock.md](pblock.md); the host preset and the firmware's settings are listed in `tools/line_presets.py`).
- The half-clock output: each pad is the XOR of a rising-edge and a falling-edge flip-flop (`core_pin_x` in `src/project.v`), so a pin changes at most once per half clock and never shows a glitch.
- The SYNC is the prefix byte 0x80, the CRC16 of a DATA packet is appended by the block (generator 0xA001 reflected, `crc_skip` 1: the PID is not in it), the EOP is the line-mode tail (SE0 for two bit units) and the second tail entry TAIL2 (J for one unit), then the lanes are released with J on the outputs.
- With TXBASE bit 7 (fast start) the first K of the SYNC is at the pad three clocks after the clock of `txframe`; the output enable of D+ rises in the same clock as the first K.

Measured at the pins (`test_pbfw_tx_pb`, 54 packets of an enumeration): SE0 166.15 to 166.93 ns (TFEOPT 160 to 175 ns), the driven J after it 83 to 94 ns, the pins released after that J with J on the outputs; with the fine edges below the consecutive and paired interval errors are 0.517 ns.

### Fine edges with the delay lines (branch `int5` part D2)

The quantization error is known for every transition: its bit boundary is 0, 3.33 or 6.67 ns after the ideal grid, and the bit counter's fraction says which. \
Delaying a transition by 6.67, 3.33 or 0 ns puts all of them on one grid, 6.67 ns after the ideal one. \
The delay lines of P0 and P1 ([dly.md](dly.md)) can do that, and the calibration value says how many taps 3.33 and 6.67 ns are on this chip at this moment.

- **Hardware.** The Protocol Block gives the 2-bit tap select of the next transition (`su_tsel`: 0, 1 or 2 thirds of a half clock) and the pins that take it (`FSEL`, page 2 sel 30, with `CLKC` bit 0). \
  With bit 6 of delay line register 0 set, the output and enable lines of those pins take one tap, chosen by the select: 0, the tap of register 0, or the tap of register 1. \
  The enable bit of register 0 turns the lines on. \
  A firmware that leaves bit 6 clear gets the clock grid.
- **Firmware.** `firmware/usb_fs_pb.pe` does this in its first lines (`FINE_PRE`): it reads `dlyr.cal` and writes the taps, `(2 cal + 7) / 12` for 3.33 ns into register 0 with bits 7 and 6, `(2 cal + 4) / 6` for 6.67 ns into register 1 (`cal + 0.5` over 6 and over 3, rounded; two subtraction loops). \
  Out of range, it leaves the lines off.
- **When the tap changes.** The tap select comes from flip-flops and changes between transitions, so a line switches between taps that hold the same level (`test_su_usb_tsel_vs_ref` compares the select with the recorded reference trace, `test_su_chip_fine_edges` the pins).

Measured in RTL simulation, where a tap is a delay model (`test_pbfw_tx_pb`, the device firmware with its `FINE_PRE` lines): consecutive and paired interval errors 0.517 ns (TDJ1 3.5 ns, TDJ2 4 ns). \
With the layout delays of the final netlist of v4 (`4ea9936d`, the SDF of three corners, `test_usb_fs_fw_fine_sdf_pb`, [evidence](../evidence/sdf_tap_4ea9936d_20261224)): fast PASS, consecutive 0.400 ns and paired 0.358 ns; typ PASS, 0.584 and 0.521 ns; slow **FAIL**: consecutive 1.220 ns and paired 1.040 ns, over the test's own bound of 1.0 ns on both errors (`test/test_usb_fs.py` line 661) (in the slow corner v2's netlist `a00336ae` gave 1.288 and 1.138 ns, [record](../evidence/sdf_tap_a00336ae_20261223), and v1's netlist `d5e01a4c` 1.072 and 1.146 ns). \
The slow values are inside the source limits TDJ1 3.5 ns and TDJ2 4 ns, and the end of packet is inside its limits: SE0 166.6 to 167.9 ns (TFEOPT 160 to 175 ns), last transition to SE0 -0.73 to -0.16 ns (TFDEOP -2 to 5 ns). \
The bound of the test is not changed. \
In the slow corner a tap of the output lines is 1.17 to 1.29 ns, longer than the bound; with `cal` 15 the firmware sets 3 and 5 taps for the 3.33 and 6.67 ns transitions ((2 cal + 7) / 12 and (2 cal + 4) / 6, rounded down), On the v1 netlist (`d5e01a4c`) these taps came out 0.18 to 0.59 ns late and 0.13 to 0.82 ns early, so that the error between neighbouring edges reached 1.07 and 1.15 ns; the per-edge errors are not extracted for the v2 or v4 netlist. \
The cause is the tap resolution with the firmware's choice of taps, not the RTL logic: the slow-corner taps of this layout make `cal` 15, where the rule's count for 6.67 ns is 5 taps; the bound and the result are not changed ([dly.md](dly.md#sdf-gate-level-run-of-the-final-netlist)).

## 2. Receiver: clock recovery and tolerance

- D+ and D- pass through the synchronizers of the protocol pins on both clock edges, so every clock brings two samples 10 ns apart, and through the Protocol Block's input realign stage (3 clocks from the pin to its logic in all).
- EDGE emode 3 on D+: every edge restarts the bit with the fraction at `finit` 0 (bits of 8, 8, 9 half clocks after it), so the sample of each bit is set by the last edge; at most seven bit times pass without one (six 1s and a stuffed 0).
- SYNC: `ECNT` 3 alternating bits, then a repeated bit ends the sync; with SPVH bit 6 (`se_on`) and `se_val` 0 only a repeated K does (KJKJKJKK, 7.1.10), so a broken SYNC ending in J J is not taken (`test_su_sync_end`). \
  `ECNT` 3 lets the receive be armed up to four bits into a SYNC (`test_usb_pb_rx_late_arm`), which the firmware needs after a SETUP or OUT token.
- Stuffing: the receive destuffs after six 1s; a 1 where the stuffed 0 belongs sets the stuffing error, and with SPVH bit 4 (`sbad`) that frame's line-mode ok is 0 (`test_usb_pb_rx_stuff_value_line_sbad`).
- EOP: the lane rule (LPAT 0x63, both lanes low, `LRUN` 2) reports SE0 and, with EDGE bit 4 (`eend`), the frame ends at that event; with SPMH bit 7 (`rbw`) every received byte is in the buffer in its clock, so the bytes are there at `rxwait`. \
  A partial byte after the last whole one (dribble, 7.1.9.1) is dropped (`test_pbfw_dribble_pb`).
- Bus reset: SPMH bit 6 (`qevt`) with QIET 129 makes 2.6 us of SE0 outside a frame a receive event of length 0 (`test_usb_pb_reset_qevt`: one event 2.60 to 2.70 us after the SE0 began, none in idle J).

Measured: `test_su_usb_rx` takes every packet at the nominal rate with 2 ns of edge jitter and at +-0.25 % (TFDRATE) with 18 ns of uniform edge jitter (TJR1 is 18.5 ns); `test_usb_pb_rx_dcd` decodes with duty-cycle distortion up to +-15 ns at both rates and fails at +-17.5 ns (the assert is inside the specification, up to +-9.25 ns). \
`test_usb_fs_rate_jitter_pb` runs enumeration and reports with the host at +-0.25 % and duty-cycle distortion of +-9.25 ns (consecutive transitions 18.5 ns off: TJR1), uniform +-4.5 ns on every edge (paired up to 9 ns: TJR2), and +-7 ns distortion plus +-2.25 ns uniform: all five pass, every answer 3.21 to 5.53 bit times after the host's EOP.

## 3. Pins and electrical side

| Pin | Use with `usb_fs_pb.pe` |
|---|---|
| `uio[0]` (P0) | D+ (Protocol Block lane, bidirectional) |
| `uio[1]` (P1) | D- (Protocol Block lane, bidirectional) |
| `uio[2]` (P2) | firmware: drives the 1.5 kOhm D+ pull-up (high = attached) |

The Protocol Block drives P0 and P1 through the pad stage like a hart's pin registers (the wired AND of [dual_role.md](dual_role.md#pad-timing)); between packets it releases them. \
The harts still read both lines, as the firmware does to recognize a bus reset. \
The other protocol pins work as before.

**Decision: D+ and D- directly on two `uio` pins, not an external transceiver interface.** D+ and D- must be driven and read on the same wire, and only `uio` pins are bidirectional. \
The IHP IO cells run at 3.3 V (`iovdd` 3.3 V in the PDK's IO library), the level full speed uses (VOH 2.8 V or more), and the single-ended inputs give J, K and SE0 directly; the same two pins are used by the low-speed firmware (`docs/usb_ls.md`), so one board wiring serves both. \
An external transceiver (VP/VM/OE type) would give a differential receiver, a defined driver impedance and edge rate, but needs about six fixed-direction pins of the eight protocol pins and does not reduce the timing quantization. \
What the direct connection leaves to the board: a series resistor per line so that the driver impedance is near ZDRV 28 to 44 Ohm (Table 7-9), the 1.5 kOhm pull-up, and edge rates of 4 to 20 ns (TFR, TFF); the pad drive strength in the Tiny Tapeout pad ring is not known here, so these are to be measured on the board.

## 4. Interface

### Host procedure

1. `CTRL` 0 (stop), `PROG_W` with `usb_fs_pb.pe`, `SU_OWN` 0 (hart 0 owns the Protocol Block).
2. `CTRL` soft reset (it clears the line settings), then the commands of `python3 tools/line_presets.py show usb_fs`: `LINE_CFG` 0 and one `LINE_W` of 15 bytes (frame buffer send and receive, the CRC16, TXBASE 0x90: fast start, word 16 = frame byte 32, `crc_skip` 1, the SYNC prefix 0x80, the EOP tail).
3. `CTRL 0x01`: the firmware writes the block's own registers and its descriptors, drives P2 high (attach) and waits for the bus reset.

### Hart instructions

| Instruction | Use |
|---|---|
| `rxarm` | arm the receive for one packet |
| `rxwait` | wait until the receive has ended; Z=0 if the CRC16 is good and there was no stuffing error (see the ok bit below) |
| `rxbytes rd` | received length in bytes, PID and CRC included |
| `txframe rs` | send `rs` bytes from frame byte 32, the CRC16 appended; `0x81` to `0x83` send the immediate bytes ACK `0xD2`, NAK `0x5A`, STALL `0x1E` without touching the buffer |

**The ok bit (ABI).** In this mode the ok bit of `RX_STATUS` (and the Z of `rxwait`) means only that the CRC16 of a DATA packet is good and the packet had no stuffing error. \
Tokens and handshakes carry no CRC16, so their ok bit has no meaning; the firmware reads it on the DATA path only.

**Tokens.** Two frame rule lines match an IN token to endpoint 0 and to endpoint 1 of the device's address on all three bytes (PID, address and endpoint, CRC5), a third line marks a packet of more than 3 bytes; the firmware reads the hits with one `pbread` (page 2 sel 26) and rewrites the lines when the address changes. \
A token with a bad CRC5 or PID check, a short token and a token of more than 3 bytes are not answered. \
SETUP and OUT tokens are compared by the firmware (byte 2 against the constant of the address, worked out with the CRC unit); after every arm the firmware writes 0x01 to bytes 0 and 2 of the receive buffer, so a short token cannot match on bytes of an earlier packet. \
A handshake is taken only with a length of 1. \
Tokens to other endpoints of the address get no answer (not a STALL; `test_usb_fs_other_ep_pb`).

**SOF.** SOF packets reach the firmware (no frame rule drops them); it clears the expected DATA handshake on them, so a token 2 bit times after a good or a bad SOF is answered (`test_pbfw_row19_pb`).

### Frame buffer

| Frame bytes | `ld`/`st` | Use |
|---|---|---|
| 0 to 31 | `0x20` to `0x3F` | the received packet, PID first (the first 32 bytes; `len` counts all) |
| 32 to 127 | `0x40` to `0x9F` | the packet to send, PID first (CRC16 not included) |

TXBASE bit 6 (`rx_lock`) is clear in the preset, so stores (`st`) and `FRAME_W` to the frame buffer go on while the receive is armed: the firmware prepares its next packet while it listens (`test_pbfw_store_while_rx_pb`: a hart stores on nearly every tick while a 23-byte packet arrives, and both land).

## 5. Device firmware (`firmware/usb_fs_pb.pe`)

One hart (hart 0), 657 words in two segments: the device logic from word 0, the Protocol Block setup and the frame-rule writes from word 512. \
The firmware writes its descriptors into memory at start.

| Item | Value |
|---|---|
| Device | VID 0x1209 PID 0x0001 (pid.codes test PID), bcdUSB 2.00, full speed, bMaxPacketSize0 8, no strings |
| Configuration | 1, bus powered, 100 mA; one HID interface (class 3, no boot protocol) |
| HID | report descriptor of 21 bytes: vendor usage page 0xFF00, one input report of 2 bytes |
| Endpoint 1 | interrupt IN, 2 bytes, every 10 ms: `{sequence number, gpi}` (`gpi` = `ui[7:3]` when the report was prepared) |
| Requests | GET_DESCRIPTOR (device, configuration, HID report), SET_ADDRESS, SET_CONFIGURATION (0 or 1), GET_CONFIGURATION, GET_STATUS; any other request is answered with STALL in its data or status stage (9.2.7), for example SET_IDLE and GET_DESCRIPTOR(string) |

### How it meets the turnaround

- The answer to the next IN of each endpoint is ready before the token comes: `r3` (endpoint 0) and `r4` (endpoint 1) hold the `txframe` operand, a packet length or NAK / STALL. \
  The packet itself is already in the buffer from byte 32.
- The IN path is one `pbread` of the frame rules' hits after `rxwait` (endpoint 0 8 instructions to `txframe`, endpoint 1 10).
- Everything that is not an IN or a DATA re-arms the receive at once, so a DATA that follows a SETUP or OUT two bit times later is not missed.
- One packet buffer serves both endpoints: during a control transfer it holds the endpoint 0 packet and endpoint 1 answers NAK; afterwards the report is put back. \
  Data toggles: endpoint 0 starts every data and status stage with DATA1; endpoint 1 starts with DATA0 after SET_CONFIGURATION; a packet not acknowledged is sent again with the same toggle, so a lost ACK cannot skip data.
- SET_ADDRESS takes effect when the host acknowledges the status packet (9.4.6). \
  If that ACK is lost, the next SETUP to the new address commits it.
- Bus reset: the receive event of length 0 with SE0 on both pins returns the firmware to address 0, unconfigured, and it waits for J. \
  USB 2.0 7.1.7.5 (page 153): a reset "must be driven for a minimum of 10ms" (TDRST), a full-speed device that sees SE0 for more than 2.5 us (TDETRST) "may treat that signal as a reset", and "the reset must have taken effect before the reset signaling ends". \
  The 10 ms reset is tested as such (`test_usb_fs_bus_reset_tdrst_pb`: the firmware's address state, read over the host SPI, is at address 0 0.1 ms into the SE0 and 0.1 ms before its end; SET_ADDRESS works 10 ms after it, TRSTRCY). \
  The firmware's reset event comes 2.58 us into an SE0 (QIET 129) and it then reads both pins, so a shorter SE0 that ends before that read is not taken as a reset. \
  Measured in simulation, host SE0 lengths in 0.1 us steps, each two or three times with the same result: with 50 us of idle bus before the SE0, 3.8 us is not a reset and 3.9 us and longer are; right after a reset and SET_ADDRESS the firmware is still busy: an SE0 of 4.0 us is not taken, 5 us is, in every run. \
  `test_usb_fs_line_limits_pb` uses 2.4 us (address kept) and 5 us (reset) as the project's short regression stimuli; they are properties of this firmware, not the USB 2.0 reset condition and not a compliance judgement.

Measured with the host's start phase swept over 0 to 35 ns in 5 ns steps (`test_pbfw_phase_pb`, 96 answers), from the host's SE0-to-J to the chip's first K: endpoint 1 IN 3.88 to 4.66, endpoint 0 IN 2.92 to 3.64, the ACK of a status OUT 4.84 to 5.56 and of a SETUP 3.90 to 4.68 bit times, the latest 0.94 bit inside TRSPIPD1 (6.5) and the earliest 0.92 bit above TIPD (2). \
The enumeration, the damaged packets of `test_usb_fs_errors_pb` and the tokens to other endpoints stay within 2.92 to 5.60 bit times. \
`turn_judge` in the test checks every answer against the bounds, with planted answers at 6.51 and 1.99 bit times and an output enable at the host's EOP as its controls.

### Re-enumeration on a board with a fixed pull-up (`usb_fs_pb_reenum.pe`, r5)

On the board the 1.5 kOhm D+ pull-up is wired to 3.3 V, not to P2, so `high PU` changes nothing there and the bus shows an attached device as soon as the board has power; after a host has given up enumerating, loading the chip again never shows the host a disconnect. \
`firmware/usb_fs_pb_reenum.pe` is `usb_fs_pb.pe` with one step added at the very start: `low DP` and `low DM` drive both lines to 0 against the pull-up (SE0) for 10 ms, then `rel DP` and `rel DM` release them. \
SE0 for more than 2.5 us at the host's port is a disconnect, and the J that follows is an attach, after which the host resets and enumerates the device (USB 2.0 7.1.7.3, 9.1.2). \
Every later line is that of `usb_fs_pb.pe`.

`test/test_usb_fs_pb_reenum.py`, with the SE0 shortened to 200 us for the simulation: the chip drives SE0 for 200.16 us, releases both lines 40 ns after it ends and drives neither line to 1 in between; the host of `test_usb_fs.py` then enumerates it as in section 6 (56 answers, EOP to SOP 2.92 to 5.60 bit times) [measured, RTL, Icarus 11]. \
The control, `usb_fs_pb.pe` unchanged, drives no SE0 before the attach. \
The simulation sees only the chip's pad outputs and enables: whether the pads overcome the fixed pull-up (about 2.2 mA) and whether a real PC enumerates the device again are known only from a board.

**With a PC, on the FPGA board (2026-12-25, bit `c16c4d8b`, the submitted RTL, registered and run once): NOT_PASS.** A Linux PC had given up on this port the day before. \
When the firmware released the two wires, the PC found a new full-speed device, so it had seen them go low as a disconnect. \
The chip then answered none of its requests ("Device not responding to setup address"), and the run was stopped as registered. \
In that bit the routes of the D- pin pass rows of the FPGA whose configuration has been damaged since 2026-12-22. \
In simulation under the board's conditions the chip answers the first request, and with its D- input held at 0 it is as silent as on the board ([evidence](../evidence/board_usb_reenum_c16c4d8b_20261225/summary.md)).

**The second run, the same evening (bit `29a6e79a`, those two routes moved, registered and run once): NOT_PASS again.** The PC found a new device three times and could not read it. \
This time the chip's first answer was captured. \
It started 4.32 bit times after the PC's packet, inside the 2 to 6.5 that the standard asks for, but the D- pin of the board rose 20 to 40 ns after the chip drove it, and one bit lasts 83 ns. \
Before the damage, with earlier RTL, the same pin rose within the same 20 ns sample. \
The bits that set its drive strength and slew rate lie in the damaged part of the FPGA too. \
That they make the pin slow is an inference ([evidence](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)). \
On 2026-12-26 another pin of the damaged part, with a light load, was not late ([evidence](../evidence/board_pin_late_29a6e79a_20261226/summary.md)). \
The edges that the PC drives reach the FPGA on D- within 3 ns of those on D+ on average, so only the rises that the FPGA drives into the cable are late. \
A weak pin would look like this. \
Later that day we measured three other pins of the same board with a microcontroller's converter: they pull a line down properly but raise it to about 1.4 V only, and a pull-up resistor does the rest ([evidence](../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)). \
D+ has such a resistor, D- has none. \
We have not measured the two USB pins themselves, so this explanation is an inference.

## 6. Tests

The reference is a full-speed host written from USB 2.0 and independent of the RTL (`test/test_usb_fs.py`): the line coding of `test_usb.py` (NRZI, stuffing, SYNC, CRC5, CRC16, token format, checked there against the crcdes.pdf examples) and the full-speed levels and timing, a host with jitter and rate offset, a receiver that decodes the chip's packets from the edge times inside +-1/4 bit (7.1.15.1) and measures their jitter, the transaction rules of chapter 8 (handshakes, toggles, retries, timeout 16 to 18 bit times) and the requests of chapter 9 and HID 1.11. \
The idle bus follows the pull resistors: J while the chip drives P2 high, SE0 otherwise.

| Test | What it checks |
|---|---|
| `test_usb_fs_model` | quantization bound from the bit pattern (6.67 ns, 80 and 90 ns bits, 250 ns per 3 bits), descriptor layout (chapter 9) |
| `test_usb_fs_turn_pb` | reset, GET_DESCRIPTOR(device, 64) at address 0, reset, SET_ADDRESS(7), address 0 no longer answers, device (18), configuration (9, 34, 255), string (STALL), endpoint 1 before configuration (NAK), SET_REPORT with a data stage (STALL), SET_CONFIGURATION, GET_CONFIGURATION, GET_STATUS, SET_IDLE (STALL), HID report descriptor, SOF tokens between transfers, 6 interrupt IN reports, a report sent again without ACK, other address and endpoint get no answer; every turnaround judged |
| `test_usb_fs_rate_jitter_pb` | five host conditions (section 2) through SET_ADDRESS, configuration, SET_CONFIGURATION and reports |
| `test_usb_fs_errors_pb` | bad CRC5, bad PID check, bad CRC16, stuffing error: no answer; a damaged ACK in a control read: the same packet again, and the transfer completes; reads that end on a full packet (wLength 8 and 16); a SET_ADDRESS whose status ACK is lost: the device takes the new address at the next SETUP to it |
| `test_usb_fs_line_limits_pb` | a SETUP DATA0 whose EOP is 82 ns of SE0 (TFEOPR, the shortest a receiver must take) is acknowledged and its control read completes; the project's short regression stimuli for the bus reset: SE0 of 2.4 us keeps address 7, SE0 of 5 us returns the device to address 0 (section 5; not the 7.1.7.5 reset) |
| `test_usb_fs_bus_reset_tdrst_pb` | the 7.1.7.5 reset: SET_ADDRESS(7), then 10 ms of SE0 (TDRST); detection: the firmware's address byte (DATA_R) is at address 0 0.1 ms into the SE0 and 0.1 ms before its end; recovery: 10 ms after the SE0 (TRSTRCY) address 7 is silent, address 0 returns the device descriptor, SET_ADDRESS(7) works again |
| `test_usb_fs_other_ep_pb` | tokens to our address with a good CRC5 for endpoints the firmware does not answer: no answer, and endpoint 1 and endpoint 0 work after them |
| `test_usb_fs_fw_fine_sdf_pb` | gate level with SDF delays only (`test/run_sdf_gl.sh`): the device descriptor read, the chip's transitions against TDJ1, TDJ2, TFEOPT and TFDEOP |
| `test_usb_pb_fw` | SOF reaching the firmware (`row19`), short packets with two controls (`short`, `short_control_mark`, `short_control_len`), turnaround at 8 host phases (`phase`), transmit jitter, fine edges, output enable and own echo (`tx`), soft reset in a send (`softrst`), dribble (`dribble`), stores while receiving (`store_while_rx`) |
| `test_usb_pb_rx_cases`, `test_usb_pb_rx_flush`, `test_usb_pb_probe` | the receive settings alone: stuffing value error, duty-cycle distortion, late arming, the last byte and the CRC at the frame end, the done time and the bus-reset event, each with a control |
| `test_su_usb_rx`, `test_su_sync_end` | the edge-resynchronized receive at the rate and jitter limits; the SYNC end on a repeated K |
| `test_su_usb_ref` | the transmit pins (D+, D-, oe, tap select) half clock by half clock against the recorded reference trace `docs/line_unit_record/usb_ref_trace_pe_usb_fs.json` |
| `test_clock_duty` `test_duty_usb_fs_tx_pb` | the chip's packets at a clock high time of 40 to 60 %: every edge at phase 0 or H, decode, the jitter the duty adds |

Planted bugs (`test/controls.sh`): `usb_rx_write_lost_on_store` (a receive word at the edge of a hart's store is not queued, `src/pe_shm.v`; `test_pbfw_store_while_rx_pb`), the delay line ones `d2_taps_swapped`, `d2_fine_without_usb`, `d2_fine_bit_not_read`, `pad_fine_not_su`, and the receive ones `rxs_*` (`test_su_usb_rx`).

## 7. Formal

The proofs of the Protocol Block (`formal/run_formal_su*.sh`, [pblock.md](pblock.md)) do not reach the length of a USB bit sequence: the half-clock property 4h is bounded at depth 14, while seven full-speed bits take about 45 clocks (docs/pblock.md, Formal in the chip). \
The USB behaviour rests on the simulation judgements of section 6. \
The chip-level power-on proof (`formal/pe_por_props.sv`) covers P0 and P1 like every other pad.

## 8. Limits

- Without the fine edges the chip is not a compliant full-speed source: transitions are up to 6.67 ns off (TDJ1 3.5 ns, TDJ2 4 ns, TFDEOP -2 to +5 ns), inside the receiver tolerance of a host connected directly or through at most two hubs (section 1). \
  With the fine edges the error is about 0.5 ns in RTL simulation with a delay model. \
  With the layout delays of the final netlist of v4 the fine-edge test fails in the slow corner: consecutive 1.220 ns and paired 1.040 ns against the test's own bound of 1.0 ns, inside TDJ1 and TDJ2 (section 1, [evidence](../evidence/sdf_tap_4ea9936d_20261224)): a slow-corner tap of the output lines (1.17 to 1.29 ns) is longer than the bound, and the taps the firmware picks with `cal` 15 err in opposite directions on neighbouring edges. \
  Each edge's rounding error can be up to half a tap (0.58 to 0.64 ns on the output lines in the slow corner); when two neighbouring edges err by that much in opposite directions, the error between them is about one tap, 1.17 to 1.29 ns, above 1.0 ns. \
  No rule that picks the taps from `cal` alone avoids this: over `cal` 12 to 45 and the output-line to calibration-chain tap ratios 0.911 to 1.042 of the v4 taps, the best integer tap pair of each `cal` still allows 0.992 to 1.684 ns, at or below 1.0 ns only for `cal` 40, 43 and 44 ([evidence](../evidence/fw_tap_rule_4ea9936d_20261224); v2: 1.186 to 1.765 ns, [record](../evidence/fw_tap_rule_a00336ae_20261223)). \
  The test's bound of 1.0 ns is therefore a known limit of this design, set by the tap resolution and not by a fault of the layout; the USB limits TDJ1 and TDJ2 are met. \
  None of this has run on silicon.
- The electrical side (driver impedance, edge rates, crossover voltage) depends on the pads and the board and is not verified.
- Packets: up to 32 received bytes are stored (`len` counts all); the device firmware uses 8-byte packets on both endpoints.
- The firmware does not handle suspend, resume or remote wakeup, has no string descriptors, supports one configuration and one interface, and has no OUT endpoint besides endpoint 0. \
  Control writes with a data stage are answered with STALL.
- The turnaround grows in steps with the number of instructions from `rxwait` to `txframe`, not by 0.48 bit per instruction: with the host phase swept over 0 to 35 ns an IN path of 12 instructions answered within 4.84 to 5.62 bit times and one of 13 within 5.38 to 6.34 bit times; at the host phases 10 and 15 ns the one more instruction moved the packet by 0.72 bit time (6.28 and 6.22 against 5.56 and 5.50), as the start of the packet then waits for the next step of the transmitter's start grid.
- An ACK placed between a token and its DATA (not a USB transaction) leaves the expected DATA handshake set; an SOF placed there clears it.
- The receive clock recovery and the falling-edge output of the Protocol Block have not run on silicon. \
  The FPGA board runs in which a PC configured the USB full speed device are of v1 and earlier RTL revisions ([revisions.md](revisions.md)); the one run of the submitted RTL with a PC did not pass (section 5).

## Demonstration with a Linux host

Not done with the chip. \
What it needs:

- The chip on the Tiny Tapeout demo board with a 50 MHz clock from the RP2040 (12 MHz crystal, PLL 1500 MHz / 6 / 5 = 50.000 MHz exactly; the crystal's tens of ppm are far inside +-0.25 %).
- A USB device connector (micro-B or a cut cable) wired to the `uio` PMOD with short leads (less than 10 cm): D+ through a 22 to 27 Ohm series resistor to `uio[0]`, D- through the same to `uio[1]`, a 1.5 kOhm resistor from D+ (connector side of the series resistor) to `uio[2]`, ground to the board ground. \
  VBUS is not connected to the chip; the board is powered on its own (for a product, VBUS would have to be sensed before attaching, 7.2.1). \
  An ESD array at the connector (for example a USBLC6-2) is advisable.
- The host directly or through at most two hubs (section 1). \
  On a Kria KV260 the USB ports pass one on-board hub, which fits.
- Over the host SPI: the procedure of section 4 (`PROG_W` with `usb_fs_pb.pe`, `SU_OWN 0`, `CTRL` soft reset, the `usb_fs` preset, `CTRL 0x01`).
- On the Linux host: `dmesg` should show a new full-speed device and `hid-generic`; `lsusb -d 1209:0001 -v` the descriptors; `xxd /dev/hidrawN` two bytes every 10 ms, the first counting up, the second `ui[7:3]`.
- To measure on the bench: the driver impedance and edge rates with the chosen series resistors (ZDRV 28 to 44 Ohm, TFR/TFF 4 to 20 ns, Table 7-9), and the eye at the host connector.
