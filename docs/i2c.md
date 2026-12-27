# I2C master and target

![Timing diagram of SCL and SDA. After START, SDA carries 1 0 0 0 0 1 0 0 (address 0x42, write) from the controller in blue, then an ACK where the chip pulls SDA low in green, then 0 0 0 0 0 0 0 0 (register number 0) and another ACK by the chip, then a repeated START.](fig/wave_i2c.png)

*The controller sends START and the address 0x42 with the write bit; the chip, as the target, pulls SDA low for ACK (green), then acknowledges the register number in the same way before the controller starts again. \
The short spike before each ACK is real: the controller lets go of SDA about 0.8 us before the chip pulls it low. \
Recorded on an FPGA that holds the submitted RTL: the inputs of the simulated test were played into the chip, and its pins were recorded ([the data](fig/src/README.md#the-waveforms)).*

| File | Role | Words | Checked on a board |
|---|---|---|---|
| `firmware/i2c_master.pe` | First master: one address and one length per command | 78 of 512 | yes: against the I2C unit of an STM32G474 as target, which stretches the clock at random, 7,000 messages at 100 and 417 kHz ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)) |
| `firmware/i2c_master_gen.pe` | General master (this page, G4) | 254 of 512 | yes: FPGA board self test (ZCU104 chip, KD240 peer, bit 1110d, 2026-11-10: 508 passes, 0 fails), section 13, Fast-mode write, read, write then Sr read, address NACK and scan against the peer target 0x42 (pins moved to P6/P7 with `.equ`) |
| `firmware/i2c_target.pe` | Target 0x42, 4 registers, skew knob | 134 of 512 | yes |
| `firmware/i2c_target_gen.pe` | General target (this page, G5) | 157 of 512 | **no, simulation only** |
| `firmware/i2c_target_gen_m.pe` | The same with `waitm` while SCL is high (section Waiting on SCL and SDA together) | 158 of 512 | **no, simulation only** |

The two older files and their tests (`test/test.py` `test_i2c_master`, `test/test_device.py`) are unchanged; `i2c_target.pe` keeps its board-checked timing. \
Each new firmware runs on hart 0 alone (CTRL = 1). \
Load it, write its settings with DATA_W (`0x12`) while both harts are stopped, soft reset, run. \
A setting left at 0 means the default; the firmware writes the default back, so DATA_R shows the values in use.

Specification: NXP UM10204, *I2C-bus specification and user manual*, Rev. \
7.0, 1 October 2021. \
Section numbers below refer to it.

## Pins

| Pin | Master | Target |
|---|---|---|
| `uio[0]` (P0) | SCL | |
| `uio[1]` (P1) | SDA | |
| `uio[6]` (P6) | | SCL |
| `uio[7]` (P7) | | SDA |
| `ui_in[7:3]` | | N, the skew knob (0 to 31) |

Both firmwares only pull a line low or release it (open drain); the lines need pull-up resistors (UM10204 7.1). \
The cocotb bench models released lines as pulled high and fails a test if the chip ever drives SCL or SDA high.

## Master (`firmware/i2c_master_gen.pe`)

### Settings (data memory)

| Address | Name | Meaning | Default |
|---|---|---|---|
| `0x00`, `0x01` | T_LOW | SCL LOW phase in ticks (40 ns), high byte first.<br>Also the bus free time before a START (tBUF) and the SCL HIGH time before a repeated START (tSU;STA) | 120 |
| `0x02`, `0x03` | T_HIGH | SCL HIGH phase in ticks, counted from the rise the chip sees.<br>Also tHD;STA and tSU;STO | 122 |
| `0x04`, `0x05` | T_TO | Clock stretching timeout: the longest wait for SCL to rise after the chip releases it, in ticks (65535 = 2.6 ms) | 65535 |
| `0x08` to `0x0F` | | Firmware work bytes | |

Times on the bus, measured in simulation (no stretching): tLOW = T_LOW + 2 ticks, tHIGH = T_HIGH + 7 ticks, tHD;STA = T_HIGH + 4, tSU;STO = T_HIGH + 7, tSU;STA = T_LOW + 9, tBUF ≥ T_LOW. \
The firmware changes SDA 2 to 3 ticks after its own SCL fall (tHD;DAT 80 to 120 ns; UM10204 asks for 0 ns or more, Table 11). \
Because tLOW ≥ 4.7 us also covers tSU;STA and tBUF, and tHIGH covers tHD;STA and tSU;STO, two values are enough for every Table 11 minimum.

| Speed | T_LOW, T_HIGH | Measured fSCL (max) | tLOW / tHIGH | tVD;DAT (longest) | Table 11 check |
|---|---|---|---|---|---|
| Standard-mode (default) | 120, 122 | 99.6 kHz | 4.88 / 5.16 us | 0.76 us | pass (Sm) |
| Fast-mode | 34, 20 | 396.8 kHz | 1.44 / 1.08 us | 0.76 us | pass (Fm) |
| Fast-mode Plus | 11, 4 | 1000 kHz | 0.52 / 0.44 us | 13 us | the minimums pass (Fm+); tVD;DAT is above the Fm+ maximum of 0.45 us |
| Fastest the firmware can clock | 1, 1 | 1316 kHz | 0.28 / 0.44 us | 15 us | data correct; tLOW is below the Fm+ minimum, so outside every mode |

At Fast-mode Plus the first bit after a START comes from the command parsing code, which is longer than T_LOW: that LOW phase is longer (still legal) and the hart's late flag (STATUS byte 3 bit 3) is set. \
SDA changes late in that LOW phase, 13 us after the SCL fall (15 us at the fastest setting), so the controller does not meet the Fm+ tVD;DAT maximum of 0.45 us there; `test_i2c_master_speeds` judges tVD;DAT at Sm and Fm (0.76 us against 3.45 and 0.9 us) and only logs it at Fm+ and at the fastest setting. \
At 100 and 400 kHz the late flag stays clear. \
The numbers are those of the full regression of the tree of `2f8eae4` (2026-11-13).

### Commands (host FIFO)

| Command | Bytes | Bus sequence |
|---|---|---|
| 7-bit transaction | `0x01, A, WL, RL, d1 .. dWL` | WL > 0: S, A+W, WL bytes.<br>RL > 0: then Sr (S when WL = 0), A+R, RL bytes, the last one NACKed.<br>Then P.<br>WL = RL = 0: S, A+W, P |
| 10-bit transaction | `0x02, AH, AL, WL, RL, d1 .. dWL` | S, `11110 AH W`, AL, WL bytes; RL > 0: Sr, `11110 AH R`, RL bytes; P (3.1.11, Figures 14 and 15).<br>AH = A9..A8, AL = A7..A0 |
| Scan | `0x03, F, L` | For each 7-bit address F to L: S, address+W, P |
| Bus clear | `0x04` | SCL low, nine clock pulses with SDA released, P (3.1.16).<br>No bus free check first |

WL and RL are 0 to 255. \
The write bytes may follow at any pace: while the FIFO is empty the chip holds SCL low (a master may), then gives a full T_LOW again so that tSU;DAT still holds. \
Read bytes go to the host as they arrive; a full output FIFO also holds SCL low. \
Command byte values are not checked further: 0 runs as `0x01`, 5 and above as `0x04`.

Replies (chip to host):

| Command | Reply |
|---|---|
| `0x01`, `0x02` | RL data bytes, then STATUS.<br>Bytes not read because of an error come as `0xFF` |
| `0x03` | Each address that ACKed (0 to 127), then STATUS (bit 7 set, so the host reads until a byte ≥ `0x80`) |
| `0x04` | STATUS |

| STATUS | Meaning | Bus action |
|---|---|---|
| `0xA0` | done | P sent |
| `0xA1` | address NACK (first or, for 10-bit, second address byte, or the read address after Sr) | P sent |
| `0xA2` | data NACK on a write byte | P sent |
| `0xA3` | arbitration lost | SDA and SCL released at once, no P (the winner owns the bus) |
| `0xA4` | clock stretching timeout (SCL not high within T_TO) | SDA and SCL released |
| `0xA5` | bus busy: SDA low, or SCL low within T_LOW, before the START | nothing sent |

After any error the write bytes still in the FIFO are read and dropped, so the next command is in step.

### Bus behavior

- START only on a free bus: SDA high, SCL high for T_LOW, SDA still high; else `0xA5`. \
  There is no START/STOP monitor, so another master that holds both lines high for longer than T_LOW in the middle of its transfer is not seen as busy.
- Clock synchronization (3.1.7): the HIGH phase ends after T_HIGH or as soon as SCL is low, whichever comes first (another master pulled it low); the LOW phase counts from the chip's own pull, and the release waits for SCL to go high, so a slower master or a stretching target keeps SCL low as long as it wants. \
  Clock stretching (3.1.9) at bit and byte level is followed the same way, up to T_TO.
- Arbitration (3.1.8): on every bit the chip sends (address bytes, write data), SDA is read in the HIGH phase; when the chip released SDA but reads 0, it stops driving both lines and reports `0xA3`. \
  It is not checked on bits it reads, on its ACK/NACK bits or on Sr and P (3.1.8 calls those cases undefined). \
  A repeated START also checks that SDA is still high before pulling it low.
- Device ID (3.1.17) and other combined formats with one write and one read part fit the `0x01` command (for example device ID = `0x01, 0x7C, 1, 3, target address byte`); this use was not tested.

## Target (`firmware/i2c_target_gen.pe`)

**Simulation only, not checked on a board.** The board-checked target is `firmware/i2c_target.pe`.

### Settings (data memory)

| Address | Name | Meaning | Default |
|---|---|---|---|
| `0x00` | ADDR | Own 7-bit address | `0x42` |
| `0x01` | GC | Nonzero: answer the general call address | 0 (ignore) |
| `0x02` | STR | Nonzero: clock stretching | 0 (never touches SCL) |
| `0x03` | STEP | Skew step in ticks, 2 or more | 4 |
| `0x04` | TSU | Ticks SDA is held before a stretched SCL is released | 32 (1.28 us) |
| `0x05` | PTR | Register pointer.<br>The host may preset it; the firmware keeps it current | 0 |
| `0x06` | | Own address byte, write form (firmware work byte) | |
| `0x10` to `0x1F` | | Registers 0 to 15.<br>Register index = pointer mod 16 | |

The host presets registers with DATA_W before the run and reads them with DATA_R at any time, also while a master writes them.

### Protocol

- Write: S, ADDR+W, register address byte, data bytes. \
  Each data byte goes to register (pointer mod 16) and the pointer counts up.
- Read: S, ADDR+R, then registers from the pointer on, while the master ACKs. \
  With a register address first: S, ADDR+W, register address, Sr, ADDR+R, data.
- Another address gets no ACK. \
  A START or STOP ends the transfer wherever it comes (3.1.10 note 4): inside a byte the target receives, inside a byte it sends, and in the clock of the master's ACK. \
  After a START the target takes the next byte as an address.
- While the target sends a 0 it holds SDA low, so neither a START nor a STOP can appear on the bus. \
  A master that wants to leave there clocks on until it sees SDA high, at the latest in the clock of its own ACK (nine clocks from any place, the bus clear of 3.1.16), and its START in that clock is seen.
- The pointer goes up when a register is loaded to be sent, at the ACK of the address and at every ACK of the master, so a byte that was cut short counts as read.
- General call (3.1.13), only with GC set. \
  The address byte `0x00` is ACKed, then the second byte:

| Second byte | Target |
|---|---|
| `0x06` | ACK, software reset (3.1.14): pointer = 0, given to the host.<br>Further bytes: no ACK |
| `0x04` | ACK, given to the host (the target has no hardware address part to take in).<br>Further bytes: no ACK |
| odd (hardware general call, bit B = 1) | ACK, the byte (master address) and every following data byte go to the host, each ACKed |
| `0x00` and other even codes | no ACK (3.1.13: "devices must ignore them") |

General call bytes go to the host output FIFO (4 bytes). \
When it is full, the byte gets no ACK; with STR set the target holds SCL low until the host has read a byte (measured: SCL held 0.28 ms by a host that started reading 0.4 ms after the transfer began). \
Header `0x01` (START byte, 3.1.15) is never ACKed.

### Clock stretching (STR)

At every SCL fall after which the target changes SDA (ACK, release after ACK, each data bit it sends, release for the master's ACK), the target pulls SCL low as soon as it sees the fall, waits the skew delay, decides (address, general call, FIFO), changes SDA, keeps SDA stable for TSU and releases SCL. \
After the 8th bit of an address it pulls SCL low before it knows whether the address is its own and lets go again if not. \
With TSU = 32 ticks a stretched release meets the 1250 ns set-up time that UM10204 Table 11 note 4 asks of a stretching device on a Standard-mode bus. \
Received bytes are stored during the 9th clock, after the ACK, so storing never delays the ACK.

### Skew knob

N = `ui_in[7:3]` is read at every SCL fall where the target changes SDA. \
That change comes N x STEP ticks later than with N = 0 (measured exact for STEP 4 and 6, N up to 31 and 20, both hart phases). \
Without stretching a large N moves SDA past the next SCL rise, which is what the knob is for (find where a master samples). \
With stretching the master waits instead. \
Unlike `i2c_target.pe`, N = 0 adds no STEP delay, so the N = 0 response is faster: SCL fall (at the pin) to SDA change (at the pin) 410 to 830 ns, against 450 to 910 ns for `i2c_target.pe` (`test_device.py` `test_i2c_target_skew`); both measured with SCL LOW = HIGH = 6.4 us and the host changing SDA 160 ns after its SCL fall.

### Measured speeds

The test host clocks a symmetric SCL (LOW = HIGH = half period), changes SDA 40 ns after its SCL fall and samples SDA when it sees SCL high; it writes four registers and reads them back, at both hart phases, N = 0.

| Half period | Without stretching | With stretching |
|---|---|---|
| 1300 ns (385 kHz) | pass | |
| 1000 ns (500 kHz) | pass | |
| 900 ns (556 kHz) | pass | |
| 800 ns (625 kHz) | FAIL (late ACK) | |
| 600 ns (833 kHz) | | pass |
| 500 ns (1000 kHz) | | pass |
| 450 ns (1111 kHz) | | FAIL (SCL rises before the target pulls it) |

For comparison, `i2c_target.pe` in `test_device.py` `test_i2c_target_max_speed` (same host shape, half period stepped 2.4, 2.0, 1.6, 1.4, 1.2, 1.0, 0.8 us): 1.0 us pass, 0.8 us fail.

With N = 31 at 400 kHz (Table 11 Fast-mode shape) the read fails without stretching and passes with it; the bus then still meets every Fast-mode minimum. \
At 100 and 400 kHz with Table 11 shaped clocks (LOW 5.3 / HIGH 4.7 us and 1.3 / 1.2 us) the target passes without stretching; its tVD;DAT was 740 and 840 ns (limits 3.45 and 0.9 us).

<a id="waiting-on-scl-and-sda-together-i2c_target_gen_mpe-int6"></a>

### Waiting on SCL and SDA together (`i2c_target_gen_m.pe`)

While SCL is high, `i2c_target_gen.pe` polls SCL and SDA in turn (`waitp.to` with an expired
timer, a loop of five instructions, 10 clocks) to tell the end of the bit from a repeated START
or a STOP. \
`i2c_target_gen_m.pe` sleeps in one `waitm.ne` on both pins instead and reads SCL with
`shin` when it wakes (two instructions to the end of a bit, as the original after its poll);
the rest is the same except that it does not look for a START or STOP in the bytes it sends. \
With it every target test of `test/test_i2c.py` passes
(`I2C_TARGET_FW=i2c_target_gen_m.pe`, 6 of 6). \
A first form read the pins with `rdp` and
tested the SCL bit, three instructions more: the general call test then failed on tSU;DAT
(SDA 60 ns before the SCL rise at Fast-mode), because that path already needs about 900 ns
from the eighth SCL fall to its ACK.

`test_i2c_target_sr_hold` writes two registers and reads them back through a repeated START at
LOW and HIGH of 500 ns with stretching on. \
The target enters its receive loop when it releases
SCL, so the SDA fall of the Sr comes tSU;STA after that; tSU;STA is swept over 260 to 450 ns in
10 ns steps (one polling loop) for every hold [measured, RTL, Icarus 11]:

| Firmware | Hold of the Sr read right at every set-up | First failure |
|---|---|---|
| `i2c_target_gen.pe` | 300, 260, 200, 160, 120 ns | 100 ns at tSU;STA 320 ns |
| `i2c_target_gen_m.pe` | 300 down to 80 ns | 60 ns at tSU;STA 260 ns |

UM10204 Table 11 asks tHD;STA of at least 260 ns in Fast-mode Plus, so both are inside it; the
waitm form takes about 40 ns off the worst case and no longer depends on where the SDA change
falls in a loop.

### Launcher window (`i2c_target_pelwin.pe`, r5)

`firmware/i2c_target_pelwin.pe` is a target whose read data finds the instant at which the host samples SDA. \
In every byte it sends, bit 7 is put by `shout.od` right after the SCL fall, as in `i2c_target_gen.pe`; bits 6 to 0 are put by the predictive launcher in open-drain mode (`pelsel.oe`, the reference is the SCL fall, [architecture.md](architecture.md#predictive-launcher)) at the predicted SCL fall plus (N - 16) × 4 clocks, N = GPI (0 to 31) read at the start of every byte sent. \
The host reads the byte right for the N whose SDA change still comes before its sampling instant, so the ends of that range give the instant in steps of 4 clocks (80 ns), without measuring set-up or hold. \
The launcher must be locked first by a read at a steady SCL period (32 SCL fall intervals, about four bytes); before that only bit 7 of each byte is put.

`test/test_i2c_pelwin.py`, after a lock on a 48-byte read: in Fast-mode (SCL 2,500 ns, the host samples 120 ns after the rise) the byte is read right for N = 3 to 30, in Standard-mode (SCL 10,000 ns, sampling 4,020 ns after the rise) for N = 8 to 31; both are the ranges computed before the run (`test/pelwin_expect.py`) [measured, RTL, Icarus 11]. \
A control that puts bits 6 to 0 with `shout.od` after the fall reads right for all 32 N, so the range comes from the launch offset. \
Limits of this file (not of `i2c_target_gen.pe`): for N below 18 a repeated START made in the high time of a 1 bit followed by a 0 bit is not seen, and in that case the target may pull SDA before a STOP; a launch cannot be cancelled, so a bit armed before a START or STOP inside a byte still goes out; Standard and Fast mode only; no clock stretching and no general call. \
The bus model has no rise time, so the late rise of a released SDA is applied to the host's input only; a START or STOP inside a byte was not tested. \
This file has not run on a board; the next one has.

### The chip finds the window by itself (`i2c_target_pel_auto.pe`)

[`fpga/zcu104_demo/i2c_auto/i2c_target_pel_auto.pe`](../fpga/zcu104_demo/i2c_auto/README.md) is a target with eight registers that searches the window without a script. \
The host reads the eight registers and writes back what it read, 48 times. \
The first four bytes of a read go out as from any target, and the launcher learns the SCL period meanwhile; bits 6 to 0 of the next four go out at the predicted SCL fall plus an offset: 32 offsets 8 clocks apart, then 8 offsets one clock apart across each end. \
A write-back that is right means that the offset works. \
The result, both ends and the measured period, can then be read from the same registers. \
On the board it met the hard I2C controller of the Zynq device around the FPGA at 72 SCL rates from 101 to 379 kHz ([evidence](../evidence/board_i2c_window_27f8cb46_20261225/summary.md), [figure](board/README.md#the-same-search-on-i2c)) and, over wires with pull-ups, the I2C controller of an STM32G474 at 72 settings from 115 to 355 kHz ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)). \
Limits: Standard and Fast mode only, no clock stretching and no general call; the offsets end at 127 clocks, so below 317 kHz the late end is out of reach (the chip then gives +127); a pause of SCL inside a byte of more than 4,095 ticks of 40 ns ends the byte.

## Supported and not supported

### Master

| Feature | Status | Reason or limit |
|---|---|---|
| Write, read, write then read with Sr, any address, 0 to 255 bytes each way | yes | |
| 7-bit and 10-bit addresses | yes | |
| Address scan | yes | probes with address+W only (no read probe); a 10-bit target ACKs the 7-bit probe of its `11110XX` byte, as 3.1.11 says it must |
| Speeds | Sm and Fm meet Table 11; Fm+ meets its minimums but not the tVD;DAT maximum (13 us after a START, above) | top clock 1316 kHz (T_LOW = T_HIGH = 1), set by the instructions per bit |
| Clock stretching, clock synchronization | yes | timeout at most 65535 ticks = 2.6 ms (16-bit timer at one tick per unit).<br>The SMBus 25 to 35 ms timeout does not fit this firmware.<br>`tpre` (docs/architecture.md, Timer) makes the timer unit 2^n ticks, up to 335.5 ms, and is tested on its own (`test_isa2.py`); this firmware does not use it, so a longer timeout is allowed by the RTL but not tested. |
| Arbitration lost, NACK, timeout, bus busy reported | yes | arbitration checked on bits the chip sends only |
| Bus clear | yes | |
| More than one Sr per transaction, read then write, several messages | no | one write and one read part per command; not written |
| Bus busy from a START/STOP monitor | no | not written; the free-bus check is SCL and SDA high for T_LOW |
| Switch to target mode after a lost arbitration (3.1.8) | no | a separate firmware is the target |
| Hs-mode, Ultra Fast-mode | no | top clock 1.3 MHz |

### Target

| Feature | Status | Reason or limit |
|---|---|---|
| Own address from the data memory | yes | 7-bit only |
| Register map with register address byte, auto increment | yes | 16 registers: the firmware keeps its settings (7 bytes) and registers in the 32 data memory bytes at `0x00` to `0x1F` (the frame buffer cannot be written with DATA_W; the 96 bytes at `0xA0` to `0xFF` came with the 512-word design and are not used) |
| Host preset and read of the registers | yes | DATA_W only while the harts are stopped (hardware rule) |
| General call | yes (`0x06`, `0x04`, hardware general call) | `0x06` resets the pointer only |
| START or STOP while the target sends | yes, in a bit sent as 1 and in the clock of the master's ACK | a bit sent as 0 holds SDA low: neither can be on the bus, the master clocks on until SDA is high (above).<br>There is no spike filter: SDA pulled low by anything while SCL is high and a 1 is sent is a START, as in a received byte.<br>Before 2026-12-24 this firmware saw neither (0 of 26 START and 0 of 26 STOP cases passed, [evidence](../evidence/i2c_midread_start_8c316b21_20261224)), and eleven other target files sent the same way; since the change of the twelve files the cases pass ([evidence](../evidence/r4_rerun_20261224)) |
| Clock stretching | yes, optional | the target pulls SCL at most 400 ns (measured) after an SCL fall, so the master's tLOW must be longer than that |
| Skew knob | yes | |
| 10-bit target address | no | not asked; it would fit (157 of 512 words are used) |
| Speed without stretching | 556 kHz with a symmetric clock (half period 900 ns pass, 800 ns fail) | SDA changes 410 to 830 ns after the SCL fall at N = 0 in `test_i2c_target_skew`, and at most 840 ns (tVD;DAT) with the Table 11 Fast-mode clock: within the Fast-mode tVD;DAT of 0.9 us, not within the Fast-mode Plus 0.45 us |
| Speed with stretching | 1 MHz with a symmetric clock (half period 500 ns pass, 450 ns fail) | see clock stretching |

## Tests

`test/test_i2c.py`, run as `COCOTB_TEST_MODULES=test_i2c` from a private build folder. \
The models are written from UM10204, not from the firmware:

- `Target`: decodes the bus edge by edge (3.1.4 START/STOP, 3.1.5 bytes, 3.1.6 ACK), 7-bit or 10-bit address (3.1.11, including the rule that only the target addressed before an Sr answers `11110XX R`), register pointer with auto increment, optional byte-level and bit-level stretching (3.1.9), optional NACK after k bytes.
- `Controller`: a master that counts its own LOW and HIGH periods, waits while SCL is held low, follows an earlier SCL fall (3.1.7), checks arbitration on every bit it sends (3.1.8) and can join another master's START in the same moment. \
  It is the second master that wins arbitration, and the host for the target tests.
- `Monitor`: records every SCL/SDA edge, decodes S, Sr, P and bytes with ACK/NACK, and checks fSCL, tLOW, tHIGH, tHD;STA, tSU;STA, tSU;STO, tBUF and tSU;DAT against Table 11 for the mode under test.

| Test | Checks |
|---|---|
| `test_i2c_master_default_100k` | defaults written back; write, read, write then read with Sr; exact bus decode; Sm timing |
| `test_i2c_master_speeds` | 100 kHz, 400 kHz, 1 MHz settings meet the Sm, Fm, Fm+ minimums; tVD;DAT judged at Sm and Fm, logged at Fm+; fastest setting moves data correctly |
| `test_i2c_master_10bit` | 10-bit write, read, write then read; wrong second byte (A1 but no A2); unused `11110XX`; a second 10-bit target with the same A7..A0 and a 7-bit target stay quiet |
| `test_i2c_master_nack` | address NACK and data NACK with STOP, dropped write bytes, read filler, next command in step |
| `test_i2c_master_scan` | four targets (one stretching, one 10-bit) found in order; exact bus decode |
| `test_i2c_master_stretch_timeout` | byte-level 20 us and bit-level 6 us stretching followed; 0xA4 after T_TO = 100 us with filler after one good byte; 0xA5 while SCL is held; a target left driving SDA low gives 0xA5 until the bus clear command frees it |
| `test_i2c_master_arbitration` | a second master starting in the same moment wins in the address and in the data; 0xA3; the winner's transfer completes unharmed; SDA or SCL held low gives 0xA5 and no START |
| `test_i2c_target_defaults` | defaults written back, address 0x42, general call ignored |
| `test_i2c_target_regs` | address from data memory, register pointer, auto increment with wrap, current-address read, DATA_W preset and DATA_R, wrong addresses, Sm and Fm timing, tVD;DAT |
| `test_i2c_target_general_call` | `0x06`, `0x04`, `0x00`, other even codes, hardware general call, START byte, full FIFO without and with stretching, GC = 0 |
| `test_i2c_target_speed_and_stretch` | fastest SCL without and with stretching; N = 31 at 400 kHz fails without and passes with stretching |
| `test_i2c_target_skew` | SDA changes move by exactly N x STEP ticks for STEP 4 and 6, both hart phases |

`test/test_i2c_midread.py` (`COCOTB_TEST_MODULES=test_i2c_midread`) has a controller that leaves a read inside a byte. \
Every case is followed by a new address and the bytes it must return:

| Test | Checks |
|---|---|
| `test_i2c_midread_start`, `test_i2c_midread_stop` | repeated START, or STOP and START, after 0 to 7 bits of a 0xFF byte; Fm (both hart phases), Fm+ with stretching, Sm |
| `test_i2c_midread_ack_slot` | the same in the clock of the master's ACK |
| `test_i2c_midread_held_low` | the target sends a 0: the master clocks on until SDA is high and makes its START there |
| `test_i2c_midread_other_address` | the new address is another device's: no ACK, the chip pulls SDA in none of the nine clocks |
| `test_i2c_midread_fmp_setup` | Fm+: tSU;STA and tSU;STO swept from 260 to 450 ns |
| `test_i2c_midread_normal`, `test_i2c_midread_host_hold` | controls: reads that end with NACK, a bus clear, the master's ACK changing 1 to 80 ns after the SCL fall |
| `test_i2c_midread_speed` | the fastest clock in 20 and 10 ns steps, tVD;DAT per kind of edge |

Result: 12 of 12 pass, 360 s wall time, 68.3 ms simulated (Icarus, RTL).

Rerun of the whole module on commit `b4edcc2` (2026-11-11 22:31, Icarus Verilog 11.0, cocotb 2.0.1, RTL, two simulations sharing the machine): `test_i2c` TESTS=12 PASS=12 FAIL=0 SKIP=0, 392 s wall; every test listed above passed.

`I2C_MASTER_FW` and `I2C_TARGET_FW` select other firmware files (an absolute path works) for planted-bug checks. \
Four planted bugs were each caught by the named test: master without the arbitration check (`test_i2c_master_arbitration`), master that ACKs the last read byte (`test_i2c_master_default_100k`), target that ACKs general call `0x00` (`test_i2c_target_general_call`), target that stores to the wrong register (`test_i2c_target_regs`).

## Gate level

`test_i2c` on the hardened netlist of commit `7c40aac` (md5 `06966f3f`) in the Tiny Tapeout local-check container (cocotb 2.0.1, Icarus Verilog 13.0), 2026-11-11: TESTS=12 PASS=10 FAIL=2, 8,133 s wall with six modules sharing the machine. \
That copy had the test file from before commit `8af03d1`, which still read `u_core.slot` to find the hart slot; the netlist has no such hierarchy, and both failures (`test_i2c_target_speed_and_stretch`, `test_i2c_target_skew`) are that `AttributeError`, raised at the first hart-slot alignment of each test, so those two tests did not reach their speed and skew checks on the netlist. \
The other 10 tests and both firmwares were checked on the netlist; the module has not been rerun at gate level with the current test file. \
Log outside the repository; `docs/verification.md` section 6 lists the other modules.

