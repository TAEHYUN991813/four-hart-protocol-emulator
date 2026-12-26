# LIN

| File | Role | Words |
|---|---|---|
| `firmware/lin.pe` | LIN 2.2A master on hart 0 and slave on hart 1, on one open-drain wire or on the TXD and RXD pins of a LIN transceiver. The master sends the header and sends or receives the response for the host, sends wake-up signals and reports those it sees. The slave answers or takes the frames in a table in the data memory, measures the bit time on every sync byte (auto-baud), catches a break that starts inside a byte, goes to bus sleep on the go to sleep command or after bus inactivity, and wakes up on a wake-up signal or wakes the bus itself. | 391 of 512 (hart 1 starts at word 163) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`low`/`rel`, `shout.lsb.od`, `shin.lsb`, `tset`/`tsetr`/`twait`, `waitp.to.frz` with `tgeth`/`tgetl`, the CRC unit, `ld`/`st`, `gpi`, host FIFO); the RTL is unchanged. Checked in simulation only, not on a board.

Section numbers below are those of the LIN Specification Package Revision 2.2A (December 31, 2010).

| Spec item | Section | Firmware |
|---|---|---|
| Byte field: start bit dominant, 8 data bits LSB first, stop bit recessive | 2.3.1, Figure 2.4 | `txbyte`, `mrx`, `srx` |
| Break: at least 13 nominal bits dominant, then a delimiter of at least 1 bit | 2.3.1.1 | 16930 ticks (13.002 bits measured), delimiter two bit times |
| Slave break detection threshold: 11 bits | 2.3.1.1, Table 2.3 | 14323 ticks; also while it waits for a byte field (2.3.1.2) |
| Break detection while the slave expects a byte field; desired: also when the break is partially superimposed with a data byte | 2.3.1.2 | `srx`: a dominant stop bit followed by enough dominant time for 11 bits since the last recessive bit |
| Sync byte 0x55 | 2.3.1.2 | sent by the master, measured by the slave |
| Protected identifier, P0 = ID0^ID1^ID2^ID4, P1 = NOT(ID1^ID3^ID4^ID5) | 2.3.1.3, Table 2.4 | `pid`, shared |
| Classic checksum (data) and enhanced checksum (PID and data), inverted 8 bit sum with carry | 2.3.1.5, 2.8.3 | per frame: `c` bit 7 (master), table bit 7 (slave) |
| Response space and inter-byte spaces not negative | 2.3.1 | measured: master publishing 0.000 bits, slave publishing 0.50 bits |
| Bit time measured on the sync byte, falling edges 8 bits apart | 6.4.2 | slave auto-baud |
| Sample point between 7/16 and 9/16 of a bit, from the start bit's falling edge | 6.4.3, Table 6.4 | middle of each bit, each byte field resynchronized |
| Readback while sending, mismatch stops the transmission | 2.5.2.2 | both harts, every data bit; from RXD with a transceiver |
| Unknown PID or framing error: the slave quits the frame | Figure 2.14 | wrong parity counts as unknown |
| Response error after a response that was too short | Figure 2.14, 2.7.3 | slave counter `SERR` |
| Go to sleep: master request frame (0x3C), first data byte 0, the rest 0xFF; slaves read only the first | 2.6.3, Table 2.1 | the slave always receives 0x3C; the master sends it as an ordinary frame |
| Bus sleep after 4 to 10 s without a transition | 2.6.3, Figure 2.15 | 5.0 s (`IDLH` x `IDLL` periods) |
| Wake-up signal: dominant 250 us to 5 ms, valid with the rising edge | 2.6.2, Table 2.3 | `wakeup`: 1.0 ms, both harts |
| Wake-up detection: a dominant pulse longer than 150 us followed by a rising edge; ready within 100 ms | 2.6.2, Figure 2.16 | slave in bus sleep, master while idle (status 6) |
| A new wake-up signal after 150 to 250 ms without a break; at least 1.5 s after three; a slave sends one block of three | 2.6.2, Figures 2.17, 2.18, Table 2.3 | 199 ms, then 1.6 s in all after the third |
| A slave whose wake-up signal meets the master's break recognizes the break | 2.6.2 | the bus still dominant one bit after its own signal is taken as a break |

Not implemented: event triggered and sporadic frames (2.3.3.2, 2.3.3.3), schedule tables (2.4), the diagnostic transport layer (chapter 3 onward). The host is the master's schedule: each command is one frame slot.

## Pins

Two assembler constants choose the pins: `TXD`, which the firmware drives, and `RXD`, which it reads. Every edge, bit sample and readback comes from `RXD`.

| Variant | Constants | Pins |
|---|---|---|
| One wire (default) | `TXD` = `RXD` = 0 | `uio[0]` (P0) is the LIN bus, open drain: driven low (dominant) or released (recessive). Needs a pull-up. |
| Transceiver | `TXD` = 0, `RXD` = 1 (`assemble(text, {"RXD": 1})`) | P0 drives the transceiver's TXD input, P1 reads its RXD output. |

Both harts use the same pins. Each hart drives them through its own output and enable registers and a pin is the wired AND of the two (`docs/dual_role.md`), so the master hart and the slave hart are two nodes on one bus: a dominant bit of either wins. LIN has one sender at a time anyway (2.3.3.1: one publisher per frame; the master alone sends the header), and `low`, `rel` and `shout.od` change only the one bit of the pin they name. On the RTL of branch `mem512` ([revisions](verification.md#revisions)) the harts shared one `pin_out`/`pin_oe` register pair, so two harts sending at once got the later write instead of the dominant level; `test_lin_two_publishers` shows the difference (Tests, Limits). The test bus outside the chip is a real wired-AND, so a model node can collide with the chip.

### Transceiver

A LIN transceiver turns the logic-level TXD into the bus and the bus into RXD; one pin cannot do both (once another node pulls the bus dominant, RXD would pull the pin low and hold TXD dominant). The TXD/RXD variant drives TXD open drain like the one-wire bus, so TXD needs a pull-up: the TJA1021 has only a weak pull-down on TXD (RPD(TXD) 140 kOhm minimum, Table 7) and its section 7.8 mentions an external pull-up on TXD. Its RXD is open drain (Table 3) and needs a pull-up too. The firmware does not drive SLP_N: the transceiver stays in Normal mode, and the firmware's bus sleep is the protocol state of 2.6, not the transceiver's Sleep mode.

The test model (`XcvrBus` in `test/test_lin.py`) is written from the TJA1021 data sheet (NXP, Rev. 9, 10 February 2023):

| Model | Value | Data sheet |
|---|---|---|
| Bus edge | linear over the full swing in 28.125 us: 10 % to 90 % in 22.5 us | tf, tr at most 22.5 us (Table 8; taken as 10 % to 90 %) |
| TXD edge to the start of the bus edge | falling 5 us, rising 6 us | ttx_pd at most 6 us, ttx_sym -2.5 to +2.5 us |
| Receiver thresholds | dominant below 0.4125 VBAT, recessive above 0.5875 VBAT | dominant at most 0.4 VBAT, recessive at least 0.6 VBAT, center 0.475 to 0.525, hysteresis at most 0.175 VBAT (Table 7) |
| Bus to RXD | falling 6 us, rising 4 us | trx_pd at most 6 us, trx_sym -2 to +2 us |
| Result at 20 kbit/s | duty cycle delta1 0.3986, delta2 0.5727 | delta1 at least 0.396, delta2 at most 0.581 (Table 8) |
| TXD to RXD, measured in the test | falling 27.52 us, rising 26.52 us | |

The model takes the slowest edge the data sheet allows, and delays that keep the duty cycles inside Table 8. Model nodes drive and read the modelled bus directly (P2 shows it read at 0.5 VBAT), and the frame reader judges the frames there; the chip sees the bus only through the model's receiver.

The firmware needs no change of timing for this: the readback samples RXD at the end of each bit, 52.08 us after the TXD edge, and the loop delay is 27.5 us at most; the slave measures the bit time between falling edges of RXD, which are all delayed alike; the response space on the bus grows by the loop delay (slave publishing: 1.032 bits, against 0.50 on one wire).

## Timing

One bit is 1302 ticks of 40 ns: 19201.2 bit/s.

Measured on the bus by the test's frame reader (`test_lin_master`, `test_lin_loopback`), in nominal bits of 52.083 us:

| | Firmware | Measured |
|---|---|---|
| Bit time (master) | 1302 ticks | 0.99994 nominal bits (+0.006 % rate; FTOL_RES_MASTER is 0.5 %) |
| Break (master) | 16930 ticks | 13.002 bits (at least 13) |
| Break delimiter (master) | two bit times | 2.002 bits (at least 1) |
| Header (master) | | 35.003 bits (THeader_Maximum 47.6) |
| Response space, master publishing | right after the PID | 0.000 bits: the first data byte starts where the PID's stop bit ends |
| Response space, slave publishing | half a bit after the PID's stop bit | 0.504 bits |
| Slave response bit time | measured on the sync byte | 0.999 to 1.000 of the master's at -21 % to +18 % (FTOL_SYNC is 2 %) |
| Break threshold (slave) | 14323 ticks, 11.0 nominal bits | +18 % master found, +19 % not |
| Sample point | half a bit after the start edge, then every bit | |
| No-response timeout (master), per byte | 65535 ticks, 50.3 bits | |
| Wake-up signal (both) | 25000 ticks | 1000.0 us measured (250 us to 5 ms) |
| Wake-up detection (both) | 3750 ticks | 150 us |
| One period of the long waits | 65538 ticks: `tsetr` 0xFFFF, `waitp.to`, `jnz`, `djnz` | silences of 2 and 5 periods measured as 131097 and 327729 ticks: 21 and 39 ticks over, the instructions around the waits |
| Bus idle timeout (slave) | `IDLH` x `IDLL` = 9 x 212 periods | 5.0019 s (4 to 10 s) |
| Silence after a wake-up signal (slave) | `W2H` x `W2L` = 1 x 76 periods | 199.2 ms (150 to 250 ms) |
| Silence after the third (slave) | `W2` + `W3H` x `W3L` = 76 + 3 x 178 periods | 1599.1 ms (at least 1.5 s) |

Every byte field the chip sends is on a `twait` grid of one bit: each of its edges comes two ticks after a period boundary, so the start bit and every data bit are exactly one bit time, to the clock (`test_lin_slave` and `test_lin_master` check every edge of the byte fields the chip sends). `txbyte` is called inside the period before the start bit and waits for its end; it returns inside the stop bit, and the master ends that stop bit with a `twait` before it reports a status or listens for a response. Each data bit is read back at the end of its bit time, where the bus has settled even with slow LIN edges; a dominant pulse that ends before the end of a recessive bit is therefore not seen as a bit error.

The long waits count periods of 65538 ticks (the timer is 16 bits: 2.6 ms at most) in two nested loops, so each is set by two assembler constants of at most 255. The simulations run the same code with 2 to 5 periods in place of the defaults (`IDLH`, `IDLL`, `W2H`, `W2L`, `W3H`, `W3L` given to the assembler); the measured durations are the period count plus the few dozen ticks of the instructions around the waits, and the defaults are that period times their count. A 4 s simulation would take Icarus about 11 hours at the speed of these runs.

## Master (hart 0)

Host to chip (FIFO): `c`, `n`, then the `n` data bytes when the master publishes.

| Byte | Meaning |
|---|---|
| `c` bits 5..0 | Frame identifier, 0 to 63 |
| `c` bit 6 | 1: the master publishes the response, 0: a slave does |
| `c` bit 7 | 1: classic checksum (LIN 1.x slaves, and identifiers 0x3C and 0x3D, 2.3.1.5), 0: enhanced |
| `n` | Data bytes, 1 to 8. `n` = 0 with `c` = 0: send a wake-up signal. Any other value: the command is ignored and nothing is sent. |

The data bytes are taken into the data memory before the break, so the line timing does not depend on the host. The go to sleep command is an ordinary frame: `c` = 0xFC (0x3C, the master publishes, classic), `n` = 8, data 0x00 and seven 0xFF. After each command the chip answers one status byte:

| Status | Meaning |
|---|---|
| 0 | OK. When a slave published, the `n` data bytes follow. Also the answer to the wake-up command. |
| 1 | No response: no start bit within 65535 ticks after the header |
| 2 | Response too short: the same after at least one byte of the response |
| 3 | Framing error: a stop bit was dominant |
| 4 | Checksum error |
| 5 | Bit error: a bit the master sent read back different; the master stopped after that byte |
| 6 | Not an answer: while waiting for a command the master saw a wake-up signal on the bus (dominant longer than 150 us, then recessive) |

The master compares the received checksum with the inverted sum exactly. Adding the received checksum with carry and testing for 0xFF, as in the 2.8.3 example, also accepts 0xFF where 0x00 is due (sum 0xFF: 0xFF + 0xFF with the carry added is 0xFF again).

While it waits for a command, the master polls the host FIFO (`rxb.nb`) and the bus in turn, every 5 ticks (200 ns). Any dominant pulse longer than 150 us there is reported as status 6, also one that is not a wake-up signal, such as a response that comes after the master gave up. After status 3 or 5 another node may still be sending, so the master first waits until the bus has been recessive for 65535 ticks. Status 6 can come between a command and its status when both happen at once; it is never a frame status.

## Slave (hart 1)

Data memory, written by the host with `DATA_W` before the run and read with `DATA_R` at any time:

| Address | Use |
|---|---|
| `0x13` SNUM | Number of table entries, 0 to 9 |
| `0xA0` + 10 k | Entry k: byte 0 bits 5..0 frame identifier, bit 6 1 = publish (the slave sends the response), 0 = subscribe, bit 7 1 = classic checksum; byte 1 n (1 to 8); bytes 2 to 9 the data |
| `0x0A`, `0x0B` | STH, STL: the bit time measured on the last sync byte, ticks |
| `0x0E` | SHDR: headers seen (break and a sync byte of plausible length) |
| `0x0F` | SOK: frames published or received without error |
| `0x10` | SERR: frames with an error in the response: framing, checksum, readback, or a response cut short by the next break |
| `0x14` | SSLP: 1 in bus sleep, 0 operational |
| `0x15` | SWK: wake-up signals (or breaks) that woke the slave from bus sleep |
| `0x16` | SWS: wake-up signals the slave sent |
| `0x00` to `0x09`, `0x0C`, `0x0D`, `0x11`, `0x12`, `0x17` to `0x1F` | Used by the firmware |

For a subscribed frame the bytes are collected apart and copied into the entry only when the checksum is right (2.2.4), so a bad frame leaves the old data. A PID whose parity is wrong, or whose identifier is not in the table, is ignored: no response, no counter but SHDR. Identifiers in the table must differ. Identifier 0x3C (master request frame) is received in any case, as classic with 8 bytes; when it is not in the table the bytes stay in the firmware's buffer. A slave never publishes 0x3C.

### Break inside a byte

2.3.1.2 requires a slave to find a break while it waits for a byte field, and calls it desired, not required, to find one that is partially superimposed with a data byte. `srx` does both. A break that starts inside a byte makes the stop bit dominant. At the stop bit sample the bus has then been dominant since the end of the last recessive data bit: z + 0.5 bits for a byte whose z top bits (bit 7 down) are 0, or 9.5 bits for a 0 byte, whose start bit is dominant too. The slave waits 21 - 2z more nominal half bits (3 for a 0 byte), one `waitp.to` of 651 ticks each: a recessive level on the way is a framing error, otherwise 11 bits are reached and the frame is a new header, as for a break between bytes. The count needs no multiplication: z comes from shifting the byte left until a 1 drops out, two half bits off each time.

### Bus sleep and wake-up

| Event | What the slave does |
|---|---|
| Go to sleep received: identifier 0x3C, right classic checksum, first data byte 0 | counts it in SOK, then bus sleep (SSLP = 1) |
| No falling edge for `IDLH` x `IDLL` periods (5.0 s) while waiting for a break | bus sleep |
| In bus sleep: a dominant pulse longer than 150 us, then the rising edge | SWK + 1, operational at once; a break counts as one, so the header it starts is lost (2.6.2 warns the master of this) |
| In bus sleep: a shorter dominant pulse | stays in bus sleep |
| In bus sleep: `ui[3]` high (gpi bit 0, `WAKEIN`) | sends a wake-up signal (SWS + 1), then waits 199 ms for bus activity; up to three signals, then 1.6 s in all of silence and bus sleep again, where `ui[3]` still high starts the next block (Figure 2.18) |
| Any falling edge during those waits | operational; if it is a break, the frame is answered |
| The bus still dominant one bit after its own wake-up signal | another node is driving it, such as the master's break: taken as a break |

In bus sleep the hart polls RXD and `ui[3]` every 6 ticks (240 ns) and answers nothing. `ui[3]` is a level: the slave asks for wake-ups as long as it is high and the bus sleeps.

### Auto-baud

The slave counts ticks from the falling edge of the sync byte's start bit to the falling edge of bit 7, 8 bits later (6.4.2), with the timer frozen by `waitp.frz` on that edge, rounds the count divided by 8, and uses it for the PID and the response of that frame, sending and receiving. A count outside 8192 to 13311 ticks is not a sync byte and the frame is ignored.

| Master bit rate | Result | Why |
|---|---|---|
| -15 % to +15 % | works: tested at -15, -10, -2, 0, +2, +10, +15 % | |
| up to +18.2 % | works: tested at +16, +18 % | the master's 13-bit break is still at least 11 nominal bits long |
| above +18.2 % | the break is not seen: tested at +19, +20 % | 13 / 11 = 1.182: the threshold is fixed in nominal bits, as 2.3.1.1 asks |
| down to -21.7 % | works: tested at -18, -21 % | |
| below -21.7 % | the sync byte is not accepted: tested at -22, -25 % | 8 bits are 13312 ticks or more, outside the accepted window |

The specification asks a synchronizing slave to cope with a clock that is up to 14 % off before synchronization (FTOL_UNSYNC, Table 6.1) and to send within 2 % of the master after it (FTOL_SYNC, Table 6.2). Here the master is off instead of the slave, which is the same ratio seen from the bus. In the tests the measured bit time was within one tick of the master's (1094 to 1648 ticks), and the slave's response bit time was 0.999 to 1.000 of the master's.

## Words

Counted by the assembler (`tools/peasm.py`) from the label addresses.

| Part | Words |
|---|---|
| Master: command, header, publish, receive, status (hart 0) | 99 |
| Master: wake-up command `mbus` | 5 |
| Master: quiet wait after status 3 or 5 `mqt` | 7 |
| Master: wake-up watch while idle `mwk` | 8 |
| Master byte receiver with timeout `mrx` | 14 |
| Shared: byte sender with readback `txbyte` | 12 |
| Shared: protected identifier `pid` | 11 |
| Shared: wake-up signal `wakeup` | 7 |
| Slave: idle wait with the bus idle timeout, break detection | 14 |
| Slave: break found inside a byte `sbreak`, sync byte measurement, bit time and half bit time | 47 |
| Slave: PID check, table search, master request frame, subscribe, publish, counters, go to sleep | 87 |
| Slave: bus sleep, wake-up reception, wake-up signals sent | 40 |
| Slave: wait for an edge with a long timeout `swait` | 8 |
| Slave byte receiver with break detection `srx` | 32 |
| Total | 391 |

The pins, the break inside a byte and sleep with wake-up took 98 words over the 292 of the first version (TXD/RXD: 0, they are assembler constants). Putting the byte fields on the bit grid (commit `c0e6599`) took one more: `txbyte` waits for the period before its start bit (+1), the master ends the PID's stop bit before a slave response and the checksum's stop bit before its status (+2) and drops one `twait` from the header (-1), and the slave drops the `twait` at `spub` (-1).

`pid` uses the CRC unit as a parity unit. The CRC register is an affine function of the bits fed in, so some polynomial can leave a parity of chosen bits in a chosen register bit. A search over all 65536 polynomials found that polynomial `0x0F74` with start value `0xFFFF` and seven LSB-first steps (`crc.lsb r0,7`) leave P0 in bit 6 and P1 in bit 7, the inversion of P1 coming from the start value. The PID is then the identifier OR the register's low byte AND 0xC0: 11 words and 11 ticks for both parity bits. A first draft that counted the bits in a loop took 28 words for the two. The routine sets the polynomial and start value on every call, so it works from either hart whatever the hart's CRC unit held before (LIN uses the CRC unit for nothing else); `test_lin_pid_parity` runs it for all 64 identifiers.

## Tests

`test/test_lin.py` (cocotb). The models are written from the specification, not from the firmware: a frame reader that finds breaks of 11 nominal bits or more (also one that begins inside a byte), measures the bit time on the sync byte and requires every bit to be stable between 7/16 and 9/16 of its bit time; a master model that drives headers and responses at any bit rate, with options to break the frame on purpose; a slave model that does not synchronize (fixed bit rate) and answers its frames after a response space; the TJA1021 model above. They share P0 with the chip as a wired-AND, or the modelled bus behind the transceiver. Only the host interface (commands, status bytes, data memory addresses, the assembler constants for the pins and the long waits) is taken from this document. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_lin

Each test is run on its own (`COCOTB_TESTCASE` matches the whole name; `COCOTB_TEST_FILTER` is a regular expression searched in the name, so `test_lin_slave` there would also pick the other `test_lin_slave_*` tests); `test_lin_slave` simulates 86 ms and took about 14 minutes on an idle machine.

The results below are from the RTL of branch `mem512` unless a row says otherwise. On the integrated design (branch `int1`, commit `9ff59e6`: per-hart pin registers, extended instructions, deep capture, and the 391-word `lin.pe` with the byte fields on the bit grid) all 13 tests were run again on 2026-11-11 and pass, `test_lin_two_publishers` included (five groups of two or three tests, 854 to 1,283 s each on a shared machine).

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_lin_pid_parity` | The firmware's `pid` routine for identifiers 0 to 63, against Table 2.4. Also checks the model: equations (1) and (2) give Table 2.4, the checksum of the 2.8.3 data is 0xE6. | PASS: 64 of 64 |
| `test_lin_slave` | Hart 1 alone, master model at 19200 bit/s. Publish 0x10 (enhanced, the 2.8.3 data), 0x3D (classic, 8 bytes), 0x05 (one byte 0xFF, checksum 0x00). Subscribe 0x11 (enhanced) and 0x3C (classic). Wrong responses: checksum + 1, classic checksum on an enhanced frame and the reverse, 0xFF where 0x00 is due. PIDs with P0, P1 or both flipped, an unknown identifier, a 10-bit dominant level, a response cut short by the next break, a collision while the slave sends. | PASS: every response right, response space 0.504 bits, every edge of its byte fields a whole number of its measured bit times (1302 ticks) after the start edge, no edge inside a sample window; the 4 wrong responses rejected with the old data kept; 4 wrong-parity PIDs and the unknown one ignored; the 10-bit level not taken as a break; the new break caught where a byte was due and the next frame answered; sending stopped after the collided byte. Counters (headers, ok, errors) end at (19, 8, 6), late flags 0 |
| `test_lin_slave_autobaud` | Master model off by -15, -10, -2, 0, +2, +10, +15 %: one frame the slave publishes, one it receives | PASS: measured bit time within one tick of the model's, response at 0.999 to 1.000 of the master's bit time, data received |
| `test_lin_slave_autobaud_limits` | +16, +18, +19, +20, -18, -21, -22, -25 % | PASS: works at +16, +18, -18, -21 %; no answer at +19, +20 % (break too short) and -22, -25 % (sync byte outside the window), as computed above |
| `test_lin_master` | Hart 0 alone, slave model. Receive with the slave model at 0, +2, -2 %; 0x3D classic with an 8-bit response space and 3-bit inter-byte spaces; one byte 0xFF. Publish 0x11 enhanced, 0x3C classic, one byte. No response, a response cut after 2 bytes, a dominant stop bit, a checksum one bit off, a classic checksum on an enhanced frame, 0xFF where 0x00 is due, commands with n = 0 and 9, a collision while the master publishes. | PASS: break 13.002, delimiter 2.002, header 35.003 nominal bits, bit time 0.99994, every edge of the byte fields it sends a whole number of 1302 ticks after the start edge; status 0 with the right data in every good case, then 1, 2, 3, 4, 4, 4, 5; the n = 0 and 9 commands left the bus idle; after status 3 the next command waited out the master's quiet time and passed |
| `test_lin_loopback` | Both harts on P0 with the slave table of `test_lin_slave`, and a slave model 1 % fast on the same wire publishing 0x22. Eight frames from the chip master: chip slave publishes (0x10, 0x3D, 0x05), chip slave receives (0x11, 0x3C, then 0x11 with the classic checksum), the model publishes (0x22), nobody answers (0x20). | PASS: statuses 0 and 1 as expected, every frame on the bus meets 2.3, the chip slave kept the data of the wrong-checksum frame; counters (8, 5, 1), late flags 0 |
| `test_lin_xcvr_master` | Hart 0 alone, assembled with `RXD` = 1, through the TJA1021 model to the slave model: receive 0x10 and 0x3D (classic, 8-bit response space, 3-bit inter-byte spaces), publish 0x11 and 0x3C, no response, a checksum one bit off, and a collision over bit 0 of data 1 found on RXD. Also checks the model's duty cycles against Table 8. | PASS: duty cycles 0.3986 and 0.5727; on the bus break 13.021, delimiter 1.983, bit 0.99994, header 35.003 nominal bits (the falling edges are 1 us earlier than the rising ones); statuses 0, 0, 0, 0, 1, 4 and 5 for the collision, after which the master stopped; TXD to RXD 27.52 us falling, 26.52 us rising; late flags 0 |
| `test_lin_xcvr_slave` | Hart 1 alone, `RXD` = 1, TJA1021 model, master model: publish 0x10 and 0x3D, subscribe 0x11 with the right checksum and with checksum + 1, auto-baud at -10 and +10 %, a collision over bit 1 of data 1 while the slave sends. | PASS: responses right, response space 1.032 bits; the wrong checksum rejected with the old data kept; bit time measured 1447 ticks at -10 % (model 1446.8) and 1184 at +10 % (1183.7), response bit time 0.9994 and 0.9993 of the master's; sending stopped after the collided byte; counters (9, 7, 2), late flags 0 |
| `test_lin_slave_break_in_byte` | Hart 1 alone. While it receives 0x11, a dominant level begins inside a data byte, then a delimiter, sync and PID 0x10: 0xFF after data bit 0 (z = 7) and after bit 6 (z = 1), 0x80 from its stop bit (z = 0), 0xA5 after bit 5 (z = 2), all 13 bits; 0xFF after bit 3 (z = 4) for 12 bits (a break) and for 10 bits (not one). | PASS: the five breaks caught where the byte was due, the frame after each answered, the response before it counted as an error when a byte of it had arrived; the 10-bit level a framing error, the header behind it not answered, the next one answered; the entry of 0x11 never changed; counters (12, 6, 5), late flags 0 |
| `test_lin_slave_sleep` | Hart 1 alone, waits shortened (`IDLH` x `IDLL` = 4 periods): go to sleep with 0x3C not in the table; a 100 us dominant pulse; a 300 us wake-up signal; go to sleep with checksum + 1; a master request with first byte 0x01; bus inactivity; a header in bus sleep, then another. | PASS: asleep after go to sleep; still asleep after 100 us; awake 12.2 us (as read over SPI) after the end of the 300 us signal; the two wrong go to sleep frames left it operational (checksum error counted, the 0x01 request counted ok); asleep 10.531 ms after the last stop bit sample, 4 periods being 10.486 ms; the header in bus sleep woke it and was not answered, the next one was; counters (6, 5, 1), (sleep, woken, sent) (0, 2, 0), late flags 0 |
| `test_lin_slave_wakeup` | Hart 1 alone, `W2` = 2, `W3` = 3 periods: `ui[3]` high in bus sleep, four wake-up signals unanswered, a header 2 ms after the fourth; then, in bus sleep again, the master model's break starting 0.5 ms into the slave's wake-up signal. Also computes the default silences from the measured period. | PASS: four signals of 1000.0 us, silences 131097, 131097 and 327729 ticks (2, 2 and 5 periods); the header 2 ms after the fourth answered and no fifth signal; back in bus sleep by the shortened idle timeout; the overlapping break (22.60 bits dominant in all) taken and its frame answered; defaults 199.24 ms and 1599.1 ms; (sleep, woken, sent) (0, 0, 5), late flags 0 |
| `test_lin_wake_loopback` | Both harts on P0, waits shortened: the chip master sends go to sleep (`c` = 0xFC) and the wake-up command; a model node's 100 us and 300 us dominant pulses while the master is idle; go to sleep again and `ui[3]` high: the chip slave's wake-up signal, then a header from the master. | PASS: the wake-up command answered 0 with a 1000.0 us signal and woke the chip slave; nothing reported for 100 us, status 6 for 300 us and for the chip slave's signal; the header after it answered by the chip slave; (sleep, woken, sent) (0, 1, 1), late flags 0 |
| `test_lin_two_publishers` | Both harts publish the response of one identifier: the master (`c` bit 6) and the chip slave (its table), half a bit later. 0x21: the master's first byte 0x00 against the slave's 0xFF; 0x22: 0xFF against 0x55. On a wired-AND the dominant bits win: for 0x21 the master finishes (status 0, the frame on the bus is its own) and the slave counts an error; for 0x22 the master reports a bit error and the slave finishes. Skipped unless `src/pe_core.v` has an enable register per hart (`oe1_q`, branches `adv` and `int1`). | On the integrated design (branch `int1`): PASS: 0x21 status 0 and the master's frame on the bus (break 13.002, header 35.003 nominal bits), slave counters (1, 0, 1); 0x22 status 5, then (2, 1, 1). Earlier on a copy of the adv branch's RTL (working tree of 2026-11-11 on commit 589d42c, `pe_core.v` md5 b0b5b4cc, given with `SRC_DIR`): the same. Skipped on the RTL of branch `mem512`; picked there by `COCOTB_TESTCASE` (cocotb 2.0 then runs a skipped test): FAIL, as it should: for 0x21 the master reads back the slave's recessive bits and reports status 5, and the bus carries the slave's 0xFF with 8 edges inside sample windows |

`test/test.py` was run again after these changes: 19 of 19 PASS.

## Controls

Each change was made in a copy of `lin.pe` and run with `LIN_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| Checksum sum without the carry (`addi r5, 1` removed in all four sums) | `test_lin_slave`, `test_lin_master` | the slave sends checksum 0x98 for the 2.8.3 data (0x96 is right); the master answers status 4 to a correct response |
| P1 inverted (`pid` returns PID XOR 0x80) | `test_lin_pid_parity`, `test_lin_master` | 64 of 64 PIDs differ from Table 2.4; the master sends 0xD0 for identifier 0x10, the slave model ignores it, status 1 |
| The slave does not check the parity of the PID it receives | `test_lin_slave` | the slave answers a PID with P0 flipped |
| Received checksum added with carry and compared with 0xFF, master and slave | `test_lin_slave`, `test_lin_master` | checksum 0xFF accepted where 0x00 is due (data 0xFF): the slave takes the data, the master answers status 0 |
| No auto-baud: the slave always uses 1302 ticks | `test_lin_slave_autobaud` | no answer with the master 15 % slow |
| Readback from TXD instead of RXD (`shin.lsb r4, TXD` in `txbyte`) | `test_lin_xcvr_master`, `test_lin_xcvr_slave` | the collision is not seen: the master answers status 0 and sends all 5 byte fields; the slave sends all 9 |
| No break inside a byte: a dominant stop bit of a byte other than 0 is only a framing error (the code before this change) | `test_lin_slave_break_in_byte` | the first case: the frame after the break is not answered, counters (1, 0, 1) |
| Every dominant stop bit waits only 1.5 bits more, as for a 0 byte | `test_lin_slave_break_in_byte` | the 10-bit level is taken as a break and the header behind it answered (18 falling edges after its PID) |
| Go to sleep not recognized (`sok` compares the identifier with 0x7F) | `test_lin_slave_sleep` | still operational after go to sleep: (sleep, woken, sent) (0, 0, 0) |
| No wake-up threshold in bus sleep (`tset 1` in place of 150 us) | `test_lin_slave_sleep` | the 100 us pulse wakes it: (0, 1, 0) |
| No bus idle timeout (the time-up branch waits again) | `test_lin_slave_sleep` | no bus sleep 30 ms after the last frame |
| One wake-up signal per block (`ldi r4, 1`) | `test_lin_slave_wakeup` | silences 327729, 327729, 327729 ticks: 5 periods after every signal |
| The bus still dominant after its own wake-up signal treated as any edge (`jz swk2` in place of `jz swbrk`) | `test_lin_slave_wakeup` | the overlapping break is missed and its frame not answered, counters (2, 2, 0) |
| No 150 us threshold in the master's idle watch (`tset 1`) | `test_lin_wake_loopback` | the master reports the 100 us pulse |

The first five were run on the 292-word version.

## Limits

- Two harts sending at once: since branch `adv` a pin is the wired AND of the two harts' drives, so the dominant level wins as on the bus, and `test_lin_two_publishers` passes on the integrated RTL (Tests). On the RTL of branch `mem512` the harts shared one `pin_out`/`pin_oe` register pair and the later write won; the test is skipped there.
- A break that begins while the slave is itself sending (the master's break over a response) or inside the sync byte is not caught: the slave stops at the readback error, or drops the sync measurement, and waits for the next break, so the frame after it is missed. 2.3.1.2 asks for the case where the slave expects a byte field, which `srx` covers, also inside a byte.
- The long waits (5.0 s, 199 ms, 1.6 s) were simulated with 2 to 5 periods only; the defaults are the measured period times their count. They follow the 50 MHz clock: the 5.0 s timeout stays within 4 to 10 s for a clock between 0.51 and 1.25 times 50 MHz, the 199 ms silence within 150 to 250 ms between 0.80 and 1.32 times.
- Bus sleep is a protocol state: the hart keeps polling, nothing is powered down, and the transceiver's SLP_N, INH and WAKE_N are not used. `ui[3]` is a level, not an edge.
- While it waits for a command the master reports any dominant pulse longer than 150 us, not only wake-up signals (Master).
- Readback is sampled once per bit, at its end. Behind a transceiver the TXD to RXD delay must stay below one bit: 27.5 us in the slowest model, 52.08 us bit.
- The transceiver is a model written from the TJA1021 data sheet. The data sheet text gives ttx_pd without its measurement point, so the model takes it as the delay to the start of the bus edge and checks the result against the duty cycles of Table 8. Not tested: a real transceiver and bus (ground shift, the transceiver's filters, other parts such as the MCP2003B), gate-level simulation.
- On the FPGA board, on 2026-12-26, against the USART of an STM32G474 in LIN mode as master, without a transceiver: 2,800 frames at 19,200 and 9,600 bit/s, none wrong ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)).
- Not implemented: event triggered and sporadic frames, schedule tables, the diagnostic transport layer.
