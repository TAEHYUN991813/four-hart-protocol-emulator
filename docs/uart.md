# UART

![Timing diagram of two UART lines. P1, driven by the other side in blue, carries a start bit, the bits 1 1 0 1 0 0 1 0 of 0x4B, and a stop bit. P0, driven by the chip in green, carries a start bit, the bits 0 0 0 1 0 0 1 0 of 0x48, and a stop bit. One bit lasts 2 microseconds.](fig/wave_uart.png)

*The other side sends 'K' on P1 while the chip sends 'H' on P0, both at 500 kbit/s: a low start bit, eight data bits with the lowest first, and a high stop bit. \
Green lines are driven by the chip, blue lines by the other side. \
Recorded on an FPGA that holds the submitted RTL: the inputs of the simulated test were played into the chip, and its pins were recorded ([the data](fig/src/README.md#the-waveforms)).*

| File | Role | Words |
|---|---|---|
| `firmware/uart_gen.pe` | General UART: 5 to 8 data bits, parity none / odd / even, 1 or 2 stop bits, bit time from the data memory or measured (autobaud), framing error, parity error, break and overrun reported.<br>Hart 0 transmits, hart 1 receives, at the same time. | 213 of 512 (hart 1 starts at word 41) |
| `firmware/uart.pe` | Original fixed 8N1 bridge (bit time is an assemble-time `.equ`), used by `fpga/gen_script.py` and `test/test.py`.<br>Every TX edge comes one tick after a period boundary, so the start bit and each data bit are exactly BIT ticks (`test_uart_full_duplex` checks every edge to the clock). | 23 |
| `firmware/autobaud.pe` | Original receive-only autobaud demo.<br>Kept unchanged. | 38 |

`uart_gen.pe` is checked on the FPGA board self test (ZCU104 chip, KD240 peer, bit 1110d, 2026-11-10: 508 passes, 0 fails): sections 10 to 12 run 8N1, 7E1 and 6O1 against the peer UART, with parity errors, a break and the late flag.

A UART program that sends back what it receives (`fpga/zcu104_demo/g474_units/chip/uart_echo.pe`) met the USART of an STM32G474 at 115,200 bit/s, 1 and 3.125 Mbaud, without parity and with odd and even parity: 18,400,000 characters, none wrong ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)).

Start both harts together (CTRL `0x01` with value 3): the transmitter clears `READY` in its first instruction and waits for the receiver to set it.

## Pins

| Pin | Use |
|---|---|
| `uio[0]` (P0) | TX, driven high when idle |
| `uio[1]` (P1) | RX |

The pin numbers are `.equ TX` and `.equ RX`. \
They cannot be run-time settings, because a pin number is a field of the `low`/`high`/`shout`/`shin`/`waitp` instructions.

## Settings (data memory, host `DATA_W` before the run)

| Address | Name | Meaning | Value 0 means |
|---|---|---|---|
| `0x00`, `0x01` | `BITH`, `BITL` | Bit time in ticks (one tick = 2 clocks = 40 ns at 50 MHz), 16 bits, high byte first.<br>Range 8 to 43690. | 50 ticks (`.equ BIT`, 500 kbaud) |
| `0x02` | `NBITS` | Data bits, 5 to 8 | 8 |
| `0x03` | `PAR` | 0 none, 1 odd, 2 even | none |
| `0x04` | `STOP` | Stop bits sent, 1 or 2 | 1 |
| `0x05` | `AUTO` | 1: measure the bit time first (see Autobaud) | off |
| `0x06` | `READY` | Written by the firmware: 1 once the bit time is final | |
| `0x07` | `OVR` | Written by the firmware: received characters dropped because the FIFO to the host was full.<br>Cleared at start, stops at 255. | |
| `0x08` | | Firmware scratch | |

With all eight bytes 0 the firmware behaves like `uart.pe` (50 ticks, 8N1). \
The receiver writes the values it uses back to `0x00` to `0x04` (defaults filled in, or the measured bit time), so `DATA_R` shows them. \
Examples of bit times: 115200 baud = 217 ticks, 1 Mbaud = 25 ticks.

## Host interface (FIFO)

Host to TX: every byte written with `FIFO_W` (`0x20`) is sent as one frame; bits above `NBITS` are ignored. \
When the next byte is already in the FIFO at the stop bit, its start bit follows the last stop bit directly; otherwise the line stays idle until a byte comes.

RX to host (`FIFO_R`, `0x21`):

| Bytes | Meaning |
|---|---|
| `c` (not `0xFF`) | Character `c`, no error |
| `0xFF 0xFF` | Character `0xFF` (only possible with 8 data bits) |
| `0xFF 0x01 c` | Framing error: the first stop bit was low |
| `0xFF 0x02 c` | Parity error |
| `0xFF 0x03 c` | Framing and parity error |
| `0xFF 0x04 0x00` | Break: start, data, parity and first stop bit all low |

This is the same idea as `PARMRK` in POSIX terminals: an escape byte that is doubled when it is data. \
A plain character costs one FIFO byte. \
After a framing error or a break the receiver waits until the line is high before it looks for the next start edge. \
`0xFF 0xFF` and the error reports are never split: their second and third bytes wait for room in the FIFO.

## Frame timing

Transmitter: every edge of a frame is an exact multiple of the bit time after the start edge (the test checks each edge to the picosecond).

Receiver: it waits for the falling edge of the start bit, then samples each bit in its middle: the first sample comes B + B/2 ticks after the tick in which the start edge is seen (a timer wait of B + B/2 - 5 plus 5 fixed instructions), the next ones every B ticks. \
It checks only the first stop bit, whatever `STOP` says, so it accepts frames with one or two stop bits. \
Data bits are shifted into the CRC register with the polynomial `1 << (NBITS + 7)`, which right-aligns them in one `crc.lsb` instruction for every data length, and the parity is accumulated with an `xor` per bit.

## Autobaud

With `AUTO = 1` the receiver waits for a training character whose data bits 0 to 3 are 1, 0, 1, 0 (for example `0x55`, `'U'`, in any of the formats). \
It measures the time from the start edge to the falling edge of data bit 3 (four bit times) with the frozen timer, so B = (elapsed + 3) / 4 rounded, then writes B to `BITH`/`BITL`, sets `READY` and uses B for both directions. \
The training character is consumed (not sent to the host). \
The line must then stay high for two bit times (the stop bit counts) before the next character; the test leaves two idle bit times after the stop bit. \
Bytes the host writes before `READY` wait in the FIFO and are sent at the measured speed.

## Supported, not supported, limits

| Item | Status |
|---|---|
| Data bits 5, 6, 7, 8 | Supported, tested (all four) |
| Parity none, odd, even | Supported, tested |
| Stop bits 1, 2 (transmit) | Supported, tested; the receiver checks the first stop bit |
| Bit time from the data memory | Supported, 8 to 43690 ticks, tested at 8 to 20, 25, 29, 37, 45, 50, 300, 43690 |
| Autobaud | Supported, tested at 12, 25, 25.5, 61.25, 104, 433 and 16383 ticks (sender bit times; the measured value was the sender's rounded to an integer each time) |
| Framing error, parity error, both, break | Reported in the RX stream, tested in 8E1, 7O2, 8N1 |
| Overrun | Counted at `0x07`, tested (6 characters into a 4-byte FIFO: 4 delivered, `OVR` = 2) |
| Full duplex | Supported, both harts at once |
| **Fastest full-duplex bit time** | **8 ticks (320 ns, 3.125 Mbaud)**, measured for 8N1, 8E1, 8O2, 7E1, 5N1, 5O2 with 4 frames back to back in each direction, 2 phases of the sender.<br>At 7 ticks the receiver fails (its first-sample timer wait, B + B/2 - 5 = 5 ticks, is shorter than the 5 or 6 instructions it runs in that wait; hart 1 late flag set) while the transmitter's frames are still right and the hart 0 late flag stays clear. |
| `0xFF`, or a parity error report, followed back to back by a character | Works down to 8 ticks (measured, 8N1 / 8E1 and 8E1 / 7O2) |
| Receiver rate tolerance | At 50 ticks, 8E1 (stop bit sampled 10.5 bit times after the start edge), 4 sender phases: sender bit time -4 % to +5 % passes, -5 % and +6 % fail.<br>The -4.0 % is the limit itself: at 15 sender phases -3.9 % passes and -4.1 % fails ([measured](../evidence/uart_rate_limit_8c316b21_20261225)).<br>A receiver sampling exactly in the middle passes from -4.5 % to +5 % for this frame; this one samples two to three ticks later. |
| Slowest bit time | 43690 ticks set (B + B/2 is computed in 16 bits), 16383 ticks with autobaud (four bit times must fit the 16-bit timer); both tested.<br>Longer bit times would need `tpre` (a timer unit of 2^n ticks, tested on its own in `test_isa2.py`), which this firmware does not use: allowed by the RTL, not tested |
| Data bits above 8 | Not supported: the alignment polynomial `1 << (NBITS + 7)` does not fit 16 bits and the data path is one byte |
| Data bits 1 to 4 | Not supported (not tested) |
| Sending a break or a deliberate parity / framing error | Not supported: every byte value from the host is data; the host-to-TX stream has no escape code |
| Bit time below 8 ticks | Not supported (see the fastest bit time) |
| Fractional bit time | Not in this firmware: whole ticks (40 ns steps).<br>115200 baud is 217.01 ticks, so 217 is 0.005 % off.<br>The tick generator (`tfn`, `tfk`, `tfm`, docs/tickgen.md) makes N + k/M periods and is used and tested by `i2s_frac.pe` and `spdif_frac.pe`; a UART on it is allowed by the RTL, not tested |
| Characters arriving while a `0xFF 0xFF` or error report waits for FIFO space | Lost and not counted in `OVR` (the report bytes after the first wait for room so a report is never split) |
| RTS/CTS flow control, RS-485 direction pin, 9-bit / address mode, LIN | Not supported: not requested, and both harts are already in use |
| Pins at run time | Not in `uart.pe`: the pin numbers of `shin`, `shout` and `waitp` are instruction fields.<br>`waitm`, `rdp` and `wrp` take a mask or the whole port from a register, so the RTL allows a UART whose pins are chosen at run time; none is written or tested |

## Tests

`test/test_uart.py` (cocotb). \
The line model is written from the asynchronous frame definition (start bit, data LSB first, optional even or odd parity, stop bits, sample in the middle, a stop bit sampled low is a framing error, a break is a whole frame low), not from the firmware; only the report format above is taken from this document. \
The model also checks that every edge of a transmitted frame sits on a multiple of the bit time. \
Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_uart

| Test | What |
|---|---|
| `test_uart_formats` | 9 settings (8N1 defaults, 8E1, 8O2, 7E1, 7O2, 6N2, 6E1, 5O1, 5N2; 20 to 300 ticks), full duplex, `0x00` / `0xFF` / all-ones values |
| `test_uart_errors` | Framing, parity, both, break (long low), zero data with a low stop bit, `0xFF`, recovery after each; 8E1, 7O2, 8N1 |
| `test_uart_overrun` | `OVR` count |
| `test_uart_autobaud` | 6 sender bit times including 25.5 and 61.25 ticks, measured value, full duplex at the measured speed, TX bytes held until `READY` |
| `test_uart_rate_tolerance` | Sender -7 % to +7 %, 4 phases |
| `test_uart_max_speed` | Bit time sweep 14 down to the first failure, 6 formats |
| `test_uart_report_speed` | `0xFF` and a parity error followed back to back |
| `test_uart_slowest` | 43690 ticks set, 16383 ticks autobaud |

Results are printed as `UART ...` lines. \
`UART_FW` selects another firmware file (for planted-bug checks).

Rerun of the whole module on commit `b4edcc2` (2026-11-11 22:54, Icarus Verilog 11.0, cocotb 2.0.1, RTL, two simulations sharing the machine): `test_uart` TESTS=8 PASS=8 FAIL=0 SKIP=0, 420 s wall; every test listed above passed.

## Controls

Each change was made in a copy of `uart_gen.pe` and run with `UART_FW` pointing at it, on `b4edcc2` (2026-11-12). \
Both fail at the check they aim at:

| Change | Test | Caught by |
|---|---|---|
| The transmitter always sends even parity (`and r6, r4` replaced by `ldi r6, 0`, so the odd formats get the wrong parity bit) | `test_uart_formats` | 8N1 and 8E1 pass; at 8O2 (37 ticks) the line model finds the parity bit wrong in all four frames the chip sent, data, stop bits and edge grid right |
| The receiver ignores a low stop bit (the `jz rxferr` after the stop-bit sample replaced by `nop`) | `test_uart_errors` | The frame with a low stop bit (8E1) comes back as the character `43` followed by `FF 02 FF`, the model wants the framing report `FF 01 43` |

## Gate level

`test_uart` on the hardened netlist of commit `7c40aac` (md5 `06966f3f`) in the Tiny Tapeout local-check container (cocotb 2.0.1, Icarus Verilog 13.0), 2026-11-11: TESTS=8 PASS=8 FAIL=0, 11,968 s wall with six modules sharing the machine. \
The test file and `uart_gen.pe` were the same as in `b4edcc2`. \
Log outside the repository; `docs/verification.md` section 6 lists the other modules.

## Sources

| Document | Edition | Used for | Kind |
|---|---|---|---|
| none named | | The line model of `test/test_uart.py` is written from the usual asynchronous start-stop frame (start bit, 5 to 8 data bits LSB first, optional even or odd parity, stop bits, sampling in the middle of each bit, a low stop bit is a framing error, a whole low frame is a break), as its docstring and Frame timing above state.<br>Neither the test nor its commit (`fc9e284`) cites a standard for it. | common definition, no specification text |
| POSIX terminal interface, `PARMRK` | not recorded | only the idea of an escape byte that is doubled when it is data (Host interface above) | named for comparison |
