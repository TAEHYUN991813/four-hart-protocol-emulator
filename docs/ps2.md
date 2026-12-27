# PS/2

![Timing diagram of CLK and DAT, both driven by the keyboard in blue. DAT carries start 0, the bits 0 0 1 1 1 0 0 0 of 0x1C, parity 0 and stop 1. Short marks below DAT show the eleven falling CLK edges where the chip reads.](fig/wave_ps2.png)

*The keyboard drives both CLK and DAT and sends 0x1C (key A pressed): a start bit, eight data bits with the lowest first, odd parity and a stop bit. \
The chip, as host, only listens here and reads DAT at each falling edge of CLK. \
Recorded on an FPGA that holds the submitted RTL: the inputs of the simulated test were played into the chip, and its pins were recorded ([the data](fig/src/README.md#the-waveforms)).*

| File | Role | Words |
|---|---|---|
| `firmware/ps2_host.pe` | PS/2 host (the 8042 side of a PC): receives bytes from a keyboard or mouse, checks parity and the start and stop bits, asks for a resend after an error, sends bytes with inhibit and request to send, and holds the device off while the host FIFO is full.<br>One hart. | 105 of 512 |
| `firmware/ps2_device.pe` | PS/2 keyboard: sends scan codes from the host FIFO, takes commands from the PS/2 host with the ack bit and answers them as a keyboard does (0xFA, 0xEE echo, 0xFE resend, 0xFF reset then 0xAA), and stops and sends the byte again when the host inhibits in the middle of it.<br>One hart. | 108 of 512 |
| `firmware/ps2_loop.pe` | Both on one chip at the same time: hart 0 is the host on P0/P1, hart 1 the keyboard on P2/P3, the two pin pairs wired together outside the chip. | 245 of 512 (hart 1 starts at word 130) |

Word counts are from `tools/peasm.py`. \
This protocol was not part of the design when the RTL was written. \
It uses only existing instructions (`low`/`rel`, `shout.lsb.od`, `shin.lsb`, `waitp.to`, `tset`/`twait`, the CRC unit as a parity counter, host FIFO, `ld`/`st` in the loopback); the RTL is unchanged. \
Checked in simulation; the keyboard also on a board, as said under Limits.

## Source

IBM's PS/2 Hardware Interface Technical Reference, where the interface is defined, is not openly published. \
The timing here comes from one secondary source based on it:

- Adam Chapweske, "The PS/2 Mouse/Keyboard Protocol" (computer-engineering.org, 1999; mirror: burtonsys.com/ps2_chapweske.htm), and the keyboard commands from the same author's "The PS/2 Keyboard Interface" (computer-engineering.org, 2003).

The IBM text itself was not checked.

| Item | Chapweske | Firmware |
|---|---|---|
| Frame | 11 bits: start 0, 8 data LSB first, odd parity, stop 1 | same |
| Clock (device makes it) | 10 to 16.7 kHz, high 30 to 50 us, low 30 to 50 us | device: low 39.92 us, high 40.08 us (1996 and 2004 clocks, measured), period exactly 80 us (12.5 kHz) |
| Device to host data | changes while CLK is high: at least 5 us after the rise, 5 to 25 us before the fall; the host reads it while CLK is low | device: 20 us after the rise, 20 us before the fall; the host reads it within 0.25 us after the fall |
| Before a device sends | CLK continuously high for at least 50 us | 60 us |
| Inhibit | host holds CLK low for at least 100 us; a device inhibited before the 11th clock aborts and sends the byte again when CLK is released | host: 120 us.<br>Device: looks at CLK just before each falling edge, sends the byte again after 60 us of CLK high |
| Request to send | CLK low at least 100 us, DAT low, CLK released; the device starts clocking within 15 ms, the packet takes at most 2 ms | host gives up after 15.7 ms.<br>Device polls the bus continuously and starts 20 us after the release |
| Host to device data | the host changes DAT only while CLK is low; the device reads it while CLK is high | host: 0.20 to 0.24 us after each fall (measured).<br>Device: 20 us after each rise |
| Ack | after the stop bit the device pulls DAT low and gives one more clock | same |
| DAT not released for the stop bit | the device clocks on until DAT is released, then reports an error | same; the error is the answer 0xFE without an ack |
| Keyboard answers | 0xFF reset: 0xFA, then 0xAA (BAT); 0xEE echo: 0xEE; 0xFE resend: the last byte again, unless that was 0xFE; an invalid byte: 0xFE; others 0xFA; the output buffer is cleared when a command arrives | same; every byte with good parity and stop is valid.<br>0xAA follows the 0xFA at once (a real keyboard runs its self test first) |
| Host after a parity error | the 8042 sends 0xFE (resend) | same, also after a bad start or stop bit |

## Pins

| Firmware | CLK | DAT |
|---|---|---|
| `ps2_host.pe`, `ps2_device.pe` | `uio[0]` (P0) | `uio[1]` (P1) |
| `ps2_loop.pe` host (hart 0) | P0 | P1 |
| `ps2_loop.pe` keyboard (hart 1) | P2 | P3 |

All lines are open drain: the firmware only drives them low (`low`, `shout.od`) or releases them (`rel`), so the board needs pull-ups (the PS/2 connector of a keyboard has its own; 5 to 10 k on the host side). \
The pins are `.equ` values.

### Two harts on one chip

`pin_out` and `pin_oe` in `src/pe_core.v` are one register each, shared by the two harts. \
Each pin instruction rewrites one bit of them in the cycle of the hart that runs it, so the two harts can drive different pins without disturbing each other. \
On the same pin they cannot both hold the line: a `rel` from one hart clears the enable bit that a `low` from the other hart set, and the last write wins. \
PS/2 needs a true wired-AND on CLK (the host holds CLK low while the device releases it after a clock pulse; that is how an inhibit is seen), so the loopback gives each side its own pins and joins them outside the chip: P0 to P2, P1 to P3. \
The test does the same with a wired-AND of the two pins of each net. \
The control `m6` below runs the same firmware with both sides on P0/P1.

The host FIFO has one reader, so in the loopback hart 0 takes all host commands and hands keyboard bytes to hart 1 through a ring in the data memory (`0x00` to `0x0F`, HEAD `0x10` written by hart 0, TAIL `0x11` by hart 1). \
The keyboard hart does not write the FIFO; everything it sends shows up in the host's reports.

## Host interface

### `ps2_host.pe`

| Direction | Bytes |
|---|---|
| Host to chip | each byte is sent to the PS/2 device |
| Chip to host | two bytes per event: status, then the byte |

| Status | Meaning |
|---|---|
| `0x00` | byte received from the device; `+1` parity error, `+2` start or stop bit wrong (then the chip sends 0xFE) |
| `0x04` | frame cut short: no clock edge for 100 us; the byte holds the bits so far |
| `0x80` | byte sent and acknowledged |
| `0x81` | byte sent, no ack |
| `0x82` | the device gave no clock within 15.7 ms |

A byte that arrives from the host while a frame is coming in from the device is sent at the next data bit: the chip inhibits in the middle of that frame (a keyboard drops it and clears its buffer, as for any command). \
While the output FIFO is full the chip holds CLK low, so the device keeps its bytes instead of sending them into a full FIFO.

### `ps2_device.pe`

| Direction | Bytes |
|---|---|
| Host to chip | each byte is a byte (scan code) to send to the PS/2 host |
| Chip to host | two bytes for each byte the PS/2 host sent: status (bit 0 parity error, bit 1 stop bit error), then the byte |

The chip answers the PS/2 host by itself (table above). \
Bytes that need more than 0xFA, such as the two ID bytes after 0xF2, are written to the FIFO by the host after it has seen the report. \
A received byte clears the output buffer: the byte waiting or to be sent again and the bytes still in the FIFO are dropped. \
At start the chip sends 0xAA. \
`txb` waits for room, so the host should read the reports; the chip does not watch the bus meanwhile.

### `ps2_loop.pe`

| Host to chip | Meaning |
|---|---|
| `0x01 v` | the host side sends v to the keyboard side |
| `0x02 v` | v goes into the keyboard buffer and the keyboard side sends it to the host side |

The chip answers with the reports of `ps2_host.pe`, plus `0x40 v` when the keyboard buffer was full and v was not taken. \
Every command starts with an inhibit of 120 us, so a key queued while the keyboard is sending makes it send that byte again, and `0x01` in the middle of a byte makes the keyboard drop it.

## Parity

The parity is not counted bit by bit. \
Each hart's CRC unit with polynomial `0x0001` keeps in bit 0 the XOR of every bit fed in: for the LSB-first form the register shifts right and XORs the polynomial when `crc[0] ^ bit` is 1, so a register that starts at 0 never holds more than bit 0. \
`crc.lsb r0,8` gives the parity of a byte in one instruction, and `crc.lsb r2,1` adds the received parity bit.

## Tests

`test/test_ps2.py` (cocotb). \
The keyboard model and the host model are written from the Chapweske tables above, not from the firmware; only the FIFO byte formats come from the firmware files. \
The keyboard model runs at the corners of the clock ranges, and the host model inhibits at the start bit, in the data, at the parity and stop bits and after the 11th clock. \
A log of every CLK and DAT edge is checked afterwards: the device's clock halves (30 to 50 us), where DAT changes against the clock (5 to 25 us before the fall, at least 5 us after the rise, never while CLK is low), the 50 us of idle before each byte, the host's inhibit before each request to send (timed from the chip's own pin driver), and that the host never changes DAT while the keyboard holds CLK high. \
Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_ps2

One run of the whole module on 2026-11-11: TESTS=12 PASS=12 FAIL=0, 177 ms of simulated time (about 27 minutes of wall time on a loaded machine; `COCOTB_TEST_FILTER` runs one test). \
`test/test.py` passed 19 of 19 on the same branch.

Rerun of the whole module on commit `b4edcc2` (2026-11-11 22:38, Icarus Verilog 11.0, cocotb 2.0.1, RTL, two simulations sharing the machine): `test_ps2` TESTS=12 PASS=12 FAIL=0 SKIP=0, 946 s wall; every test listed above passed.

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_ps2_device_keys` | Device: 0xAA at start, then 14 scan codes from the FIFO (`1C F0 1C 00 FF 80 01 7F` and 6 random) | PASS: all 15 bytes with good start, parity and stop.<br>Clock low 39.92 us, high 40.08 us; DAT 19.96 to 20.08 us before the fall and 20.08 to 20.12 us after the rise; CLK high at least 81 us before each start bit; 0 timing errors |
| `test_ps2_device_commands` | Device: the host model sends `ED 02 EE FE FF FE F4` | PASS: answers `FA`, `FA`, `EE`, `EE` (resend of the echo), `FA AA`, `AA`, `FA`; one report `(00, byte)` each.<br>Device clock while receiving: low 39.92 us, high 40.08 us; first clock 20.3 us after CLK is released; packet 880 us (limit 2 ms) |
| `test_ps2_device_inhibit` | Device: the host model holds CLK low for 110 us after fall 1, 4, 9, 10 and 11 of a byte; then a key with a second key queued behind it, and inhibit plus request to send (`ED`) after fall 5 | PASS: after falls 1 to 10 the frame is cut and the whole byte follows once; after fall 11 nothing is repeated.<br>With `ED`, only `FA` comes back (the cut key and the queued one are dropped), report `(00, ED)` |
| `test_ps2_device_errors` | Device: `ED` with the wrong parity, `ED` again, `F4` with DAT held low two clocks past the stop bit, then `FE` | PASS: ack, answer `FE`, report `(01, ED)`; ack, `FA`, `(00, ED)`; no ack, two extra clocks, `FE`, `(02, F4)`; resend gives `FA`, not its own `FE` |
| `test_ps2_host_receive` | Host: 8 bytes from the keyboard model at each clock setting (low / high / DAT before the fall, us): 40/40/20, 30/30/25 (16.7 kHz, DAT 5 us after the rise), 50/50/5 (10 kHz), 30/50/5 | PASS: 32 reports `(00, byte)`, all right |
| `test_ps2_host_send` | Host: `ED 02 EE FF FE F4` written to the FIFO | PASS: each `(80, byte)` then the keyboard's answers (`FA`, `FA`, `EE`, `FA AA`, `AA`, `FA`); the keyboard got all six with good parity and stop; CLK low 120.16 us before each request to send; DAT never changed while the keyboard held CLK high |
| `test_ps2_host_parity` | Host: the keyboard sends `1C` with the wrong parity | PASS: `(01, 1C)`, `(80, FE)`, `(00, 1C)`: the host asked for it again and got it |
| `test_ps2_host_inhibit_mid_frame` | Host: `EE` written to the FIFO while the keyboard is sending `1C` (3 clocks in), `32` queued behind it | PASS: the keyboard saw the inhibit after 4 clocks and stopped, got `EE` and answered `EE`; `1C` and `32` were dropped as the keyboard clears its buffer; reports `(80, EE)`, `(00, EE)`, nothing more |
| `test_ps2_host_flow_control` | Host: 6 bytes from the keyboard, the FIFO not read for 9 ms | PASS: 3 bytes went through, then CLK was held low for 6309 us; after reading, all 6 in order, no frame cut |
| `test_ps2_host_no_device` | Host: `55` with nothing on the bus | PASS: `(82, 55)` after 15968 us, both lines released |
| `test_ps2_loop` | Loopback: 0xAA at start, 4 keys with `02`, then `01` with `ED EE FF FE 02` | PASS: 16 reports right.<br>11 device frames on the wired bus: low 39.92 us, high 40.08 us, DAT 19.96 to 20.08 us before the fall, 0 timing errors; host CLK low before a request to send 120.28 to 141.92 us |
| `test_ps2_loop_errors_and_inhibit` | Loopback: the test forces bit 2 of `1C` low on the wire; `01 EE` while the keyboard sends `1C` with `32` queued; `02 32` while it sends `1C` | PASS: `(01, 18)`, `(80, FE)`, `(00, 1C)`; `(80, EE)`, `(00, EE)` and nothing left; `(00, 1C)`, `(00, 32)` with the host's CLK low 120.8 us in the middle of the first `1C` |

The keyboard model follows the source in what it does itself: it aborts on an inhibit before the 11th clock, clears its buffer on a command and clocks on while DAT is held low at the stop bit. \
The models see the firmware only through the bus and the FIFO bytes; only the monitor that times how long the chip holds CLK low reads the chip's pin driver.

Controls (the same tests with a changed firmware, run 2026-11-11; all 7 runs fail):

| Change | Test | Caught by |
|---|---|---|
| `m1` device: `addi r2, 1` removed, so the parity is even | `test_ps2_device_keys` | the host model: all 15 frames have a parity error |
| `m2` host: `shout.od` instead of `shout.lsb.od`, data MSB first | `test_ps2_host_send` | the keyboard gets `77` for `EE` and answers `FA` (the `ED` and `02` before it were also reversed, but any byte other than `EE`/`FE`/`FF` is answered `FA`) |
| `m3` device: no CLK check before a fall | `test_ps2_device_inhibit` | the device clocks on through the inhibit; the host model sees a cut frame and a broken one, and the byte never arrives whole |
| `m4` host: inhibit 80 us instead of 120 us | `test_ps2_host_send` | the check of the source's 100 us: CLK low 80.2 us before each of the 6 requests to send.<br>The keyboard model itself still answers, so only the timing check shows it |
| `m5` device: no resend branch, `FE` answered with `FA` | `test_ps2_device_commands` | answer `FA` instead of the echoed `EE` |
| `m6` loopback with both harts on P0/P1 (`DCLK`, `DDAT` = 0, 1) | `test_ps2_loop` | the 16 reports are all right, but every device frame has an 11th clock low of 0.70 us: the host's `rel CLK` after its report releases the low the keyboard hart holds |
| | `test_ps2_loop_errors_and_inhibit` | the wire bit flip still works, but `01 EE` during a key gives `(82, BB)`, `(02, 32)` and 4 bytes left in the FIFO: on one pin the keyboard hart's `rel CLK` undoes the host hart's inhibit and the other way round |

`m6` is why the loopback uses two pin pairs.

## Limits

- On the FPGA board, on 2026-12-26, `ps2_device.pe` was the keyboard of an STM32G474: its timer unit TIM3 captured every falling clock edge and its DMA read or wrote the data line there. \
  Keyboard to G474: 6,000 of 6,000 scan-code frames right; G474 to keyboard: 2,000 of 2,000 commands acknowledged, 2,000 answered right; 1,100 of 1,100 frames stopped by the G474 and sent again right; 2 of 2 controls noticed ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)). \
  The host `ps2_host.pe` did not run on the board. \
  The chip there is the submitted design in an FPGA, not silicon.
- 0xAA after a reset follows the 0xFA at once; a keyboard sends it after its self test (500 to 750 ms after power on).
- The device answers every byte with good parity and stop as a valid command; it has no scan code tables, typematic repeat or LED state of its own. \
  The host gets every command byte as a report and can add answers through the FIFO.
- The host waits 15.7 ms for the first device clock, a little more than the 15 ms of the source.
- `ps2_device.pe` waits for room in the output FIFO after each received byte and does not watch the bus meanwhile; `ps2_host.pe` holds CLK low instead, so its device waits.
- Mouse packets are bytes like any other for the host; the mouse command set is not modelled.

## Gate level

Not run at gate level: `test_ps2` was not among the modules run on the netlist of commit `7c40aac` on 2026-11-11 (`docs/verification.md`, section 6).
