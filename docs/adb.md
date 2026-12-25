# Apple Desktop Bus

| File | Role | Words |
|---|---|---|
| `firmware/adb.pe` | Hart 0: an ADB device (default address 2, handler 1): attention and sync detection, command byte, Talk registers 0 to 3, Listen registers 0 to 3 with the address and handler changes of register 3, service request on the stop bit, Flush, Send Reset and global reset. Hart 1: a host run by host commands (global reset, any command, Talk with the reply, Listen with a data packet). | 342 of 512 (hart 1 starts at word 175) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`low`/`rel`, `shin`, `waitp`, `waitp.to`, `tset`/`tsetr`/`twait`, the host FIFO and the data memory); the RTL is unchanged. Both harts share one open-drain line, so the host can talk to the device on one chip. Checked in simulation only, not on a board.

The timing comes from the Apple IIgs Hardware Reference, 2nd edition, chapter 6 (original Apple text; Table 6-8, Table 6-9, Figures 6-10 to 6-12). Register 3's bit layout and the Listen register 3 handler codes come from Microchip AN591 and the TMK ADB notes (secondary).

| Spec item | Source | Firmware |
|---|---|---|
| Bit cell 70..130 us; "0" low 60..70 %, "1" low 30..40 % of the cell | Table 6-8 | 100 us cells on 5 us slots: 1 = 7 slots low, 0 = 13 |
| Attention 560..1040 us, sync 60..70 % of a cell; the falling edge after sync starts the command | Table 6-8, "Attention and Sync" | host 800 us and 65 us; device takes 560 us of low as an attention |
| Global reset: low at least 2.8 ms (2.8..5.2) | Table 6-8, "Global Reset" | host 3 ms; device at 2.8 ms |
| Command packet: attention, sync, command byte, stop bit 0; data packet: start bit 1, 2..8 bytes, stop bit 0 | Figure 6-10 | `send` (both), `rxp` (both) |
| Command byte AAAA 0000 Send Reset, AAAA 0001 Flush, AAAA 10rr Listen, AAAA 11rr Talk; AAAA = bits 11..8 of register 3 | Table 6-9 | device decode after `nsrq` |
| Stop bit to start bit 140..260 us | Table 6-8 | Talk answered 200 us after the stop bit; host Listen data 200 us after it |
| Service request: a device holds the stop bit low; the stop lengthens by at least 140 us beyond its cell (140..260) | "Service Request", Table 6-8 | device: 300 us of low in all while register 0 holds new data and SRQ is enabled, unless the command is its own Talk; host reports it |
| Register 3: bit 14 exceptional event, 13 SRQ enable, 11..8 address, 7..0 handler; Listen 3 with FEh moves the address, 00h sets the address and the flags; Talk 0 only with new data | AN591, TMK | `ls3`..`ls5`, `talk` |

Not implemented: the random address in Talk register 3 and the collision detection of address resolution, the activator (FDh) and self-test (FFh) handler codes, device-specific Flush beyond clearing the pending data, more than one device per chip.

## Pins

| Constant | Default | Use |
|---|---|---|
| `ADB` | P0 | the ADB data line, open drain (external pull-up) |

## Host interface

Host commands (FIFO) and answers: `01h` global reset [0]; `02h c` command c only [Srq]; `03h c` Talk c [status (0 data, 1 no answer), Srq, n, n bytes]; `04h c n` and n bytes, Listen [Srq].

| Address | Use |
|---|---|
| `0x00..0x07` | device registers 0 to 3, high byte first |
| `0x08` | device: register 0 holds new data (set by the host keys or by a Listen 0) |
| `0x09`, `0x0A` | device default address (0: 2) and handler (0: 1) |
| `0x0B` | device: 1 = two host FIFO bytes become register 0 with new data (device-only use) |
| `0x0C`, `0x0D`, `0x0E` | device counts: commands for it, service requests, resets |

## Timing

The device polls the line with `shin` while idle, takes 560 us of low as an attention and samples every bit 50 us after its fall. A packet ends when no fall comes within 100 us of a rise, so the host waits 300 us after its data packet before the next command (the device is still closing the packet). Sampling at 50 us reads a 0 right while 60 % of the cell is more than 50 us and a 1 right while 40 % is less, so cells of about 84 to 124 us are taken (Table 6-8 allows 70 to 130 us); checked at 90 and 110 us.

On one chip the two harts write the same pin register, so a hart releasing the line would cut the other hart's low: the device releases the line only after its own lows, and the service request is not tested on one chip (it needs the host's release not to end the device's low, which the next integrated RTL with per-hart drives provides).

## Words

| Part | Words |
|---|---|
| Device: defaults, reset, idle (keys) | 35 |
| attention, sync, command, Srq, decode | 82 |
| Talk, Listen, register 3 | 56 |
| global reset | 2 |
| Host: commands | 75 |
| shared: command packet entry, packet send, packet receive | 92 |
| Total | 342 |

## Tests

`test/test_adb.py` (cocotb). The host and device models are written from the sources above. Only the defaults, the host commands and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_adb

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_adb_device` | The device against the host model: global reset, Talk 3, Talk 0 without data, keys from the FIFO and Talk 0, a service request on a command to another address, Listen 2 and Talk 2, Listen 3 to a new address (FEh) and a new handler, Flush, Send Reset; reply timing; host cells of 90 and 110 us | PASS: Talk 3 `62 01` after the global reset; stop bit to start bit 10079 clocks (201.6 us; 140..260 us); cells 4986..5012 clocks, a 1 low 0.347..0.349 and a 0 low 0.646..0.648 of a cell; Talk 0 silent without data; service request: stop bit low 15054 clocks (301 us; at least 240 us); keys 12h 34h by Talk 0, once; Listen 3 FEh moved it to address 5, handler 3; read with 90 and 110 us host cells; Send Reset back to address 2; counters (13, 1, 3) |
| `test_adb_host` | The host against the device model: global reset, Talk with replies 150, 200 and 250 us after the stop bit, a silent device, Listen; the low of every command stop bit against 60 to 70 % of the measured cell | PASS: global reset 3000 us (2.8..5.2 ms); attention 800 us, sync 65.4 us; command cells 4992..5002 clocks, lows 0.348..0.649 of a cell; stop bit 65 us low; all three replies read, a silent device status 1; Listen data packet 201.3 us after the stop bit |
| `test_adb_srq_host` | A device model holding the stop bit 300, 240 and 360 us from its fall (the 140..260 us of Table 6-8 beyond the 100 us cell), then a command nobody holds | PASS: the host reports the service request for all three and none for the last |
| `test_adb_loopback` | Both harts: Talk 3, Listen 2 and Talk 2, Listen 3 to address 7, Send Reset | PASS: `62 01`; `01 02` written and read back; `67 01` at address 7; `62 01` after Send Reset |

## Controls

Each change was made in a copy of `adb.pe` and run with `ADB_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| Device answers Talk 0 without new data | `test_adb_device` | Talk 0 answered without data |
| Device never holds the stop bit (no service request) | `test_adb_device` | stop bit low 3250 clocks (65 us), no service request |
| Host attention 400 us instead of 800 us | `test_adb_host` | the device model takes no attention: no answer to Talk |
| Device answers Talk 96 us after the stop bit instead of 200 us | `test_adb_device` | stop to start 5129 clocks (102.6 us; 140 us minimum) |

## Limits

- One device on the chip; no address resolution with random addresses or collision detection.
- Bit cells of about 84 to 124 us only (a fixed sample point at 50 us), not the full 70 to 130 us.
- The service request is checked against models only (see Timing).
- The host waits 300 us after a Listen data packet before it reports, to let the device close the packet.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Apple IIgs Hardware Reference | 2nd edition (Addison-Wesley, 1989), chapter 6, Tables 6-8 and 6-9, Figures 6-10 to 6-12 | timing, packets, commands, global reset, service request (original text) |
| Microchip AN591, "Apple Desktop Bus (ADB)" | DS00591B | register 3 bits, Listen register 3 (secondary) |
| TMK keyboard firmware, `tmk_core/protocol/adb.c` notes | master branch, read on 2026-11-12 | register 3 bits, handler codes, the same timing quoted from the IIgs reference (secondary) |
