# MIPI RFFE and SPMI

| File | Role | Words |
|---|---|---|
| `firmware/rffe.pe` | Hart 0 is an RFFE master run by host commands: SSC, the 13-bit command frame with odd parity, Register Write, Register Read, Register 0 Write, Extended Register Write and Read of 1 to 16 bytes, a lone command frame (SPMI state commands), bus park cycles, read frames checked for parity. Hart 1 is an RFFE slave with 32 registers: its USID and the broadcast SID 0, all five register commands, No Response Frames above 1Fh, parity errors handled as RFFE Table 11 says, USID programming through registers 1Dh to 1Fh, and in SPMI mode the state commands RESET, SLEEP, SHUTDOWN and WAKEUP. The two harts on the same two pins are a loopback. | 377 of 512 (hart 0 174, hart 1 203) |

No RTL change: existing instructions only (`twait` grid, `high`/`low`/`rel`, `shout`, `shin`, `waitp`, `rdp`, the CRC unit as a parity counter, `ld`/`st` with a register address, host FIFO). Checked in simulation only, not on a board. SCLK is lowered: the master runs at 500 kHz (962 kHz checked), the slave follows up to 714 kHz; RFFE allows 32 kHz to 26 MHz.

## Sources

| Source | Used for |
|---|---|
| "MIPI Alliance Specification for RF Front-End Control Interface (RFFE)" v1.10, 26 July 2011, a copy hosted on TI's public E2E forum (its pages carry the stamp "MIPI Alliance Member Confidential"; MIPI does not publish the text) | 4.2.2 data written on the rising edge by master and slaves and read on the falling edge; 4.2.2.1 and 6.2.4 bus park (the device letting go drives SDATA 0 while SCLK is high and releases at the falling edge); 6.2.1 SSC (SDATA 1 for one SCLK period, then 0 for one, SCLK low; no tolerance given), 266 (the timing between SCLKint and SCLK is implementation-specific) and Table 2 (SCLK duty cycle 45 to 55 %, the nearest numeric limit for the SSC width); 6.1 MSB first; 6.2.2 command frame SA3..SA0 C7..C0 P, data frame D7..D0 P, No Response Frame of nine 0s; 6.2.3 odd parity with the examples 0x63 (P = 1) and 0x4C (P = 0); Table 12 command codes; 6.7.2 byte count and address increment; 6.5 SID 0 is broadcast, writes only; Table 11 error handling; 6.8.3 / Table 14 USID programming; Table 15 registers 1Ch..1Fh; 5.1 the pull-down in the master; Annex B (Table 25) the frame layer shared with SPMI |
| TI LM8335 data sheet, SNVS840B (June 2012, revised May 2013), "MIPI RFFE interface", Figures 4 and 5, AC table | an RFFE v1.10 slave: SSC, SA3..SA0, the command, P, bus park 0; SCLK 0.032 to 26 MHz; broadcast SID 0000b; USID reprogrammed by the Register Write USID sequence; writes above 1Fh have no effect |
| Linux `include/linux/spmi.h`, `drivers/spmi/spmi.c` (master, 2026-11-11) | SPMI command codes: RESET 10h, SLEEP 11h, SHUTDOWN 12h, WAKEUP 13h, Extended and Register commands with the same codes as RFFE |
| MIPI "SPMI System Power Management Interface" overview slides r01 (2012) | SPMI SCLK 32 kHz to 26 MHz (HS), odd parity, ACK/NACK only in SPMI v2.0 |

## Pins

| Pin | Use |
|---|---|
| P0 (`M_SCLK`, `S_SCLK`) | SCLK, driven by the master (push-pull, idle low) |
| P1 (`M_SDATA`, `S_SDATA`) | SDATA, driven by whoever owns it, otherwise held low by a pull-down |

RFFE puts the pull-down in the master (5.1); the chip has none, so the board needs one (the bench holds released lines low for these tests). The master drives SDATA from the SSC to its bus park; the slave drives it only for the data frames of a read and its bus park. Each hart touches SDATA only while it owns the line, so both harts can use the same pin (a `rel` from a hart that does not own the line would drop the other's drive; neither does that).

## Timing

Master: one period of the `twait` grid is half an SCLK period (data memory `0x00`, default 25 ticks = 500 kHz). Every SCLK edge comes one tick after a grid boundary, so the high and low times are exactly the half period (50 clocks); SDATA changes one tick after the rising edge, read bits are taken one tick after the falling edge, and at the bus park SDATA is released one tick (2 clocks) after the falling edge. The SSC is SDATA 1 for two grid periods and 0 for two, then the first rising edge. Since branch `int3` ([revisions](verification.md#revisions)) a push-pull `high` from release is enabled one clock after the instruction ([dual_role.md](dual_role.md#pad-timing)); the SSC rises from the idle bus, which the pull-down holds low, so its 1 lasts one SCLK period less one clock (99 of 100 clocks at 500 kHz, 51 of 52 at 962 kHz), and its 0 a full period. RFFE v1.10 6.2.1 asks for one SCLKint period and gives no tolerance, and leaves the timing between SCLKint and SCLK to the implementation (266); the nearest numeric limit, the SCLK duty cycle of Table 2 (45 to 55 % of the period), allows an edge 5 % of the period off, and the clock is 1 % (500 kHz) or 1.9 % (962 kHz). The grid is restarted with `tsetr` at the start of each sequence, so an idle bus never makes a `twait` late. The longest code between two edges is 13 ticks (after a read frame), so the half period can be as short as 13 ticks (962 kHz).

Slave: it follows SCLK with `waitp`. An SSC is SDATA rising while SCLK is low: data only changes while SCLK is high, and the master raises SCLK a tick before it changes SDATA, so the two synchronised inputs never show a data change as an SSC. It reads bits after it sees the falling edge, drives read bits 5 to 6 clocks after it sees the rising edge (7 for a 1 driven from release, by the pad rule) and lets go 5 to 6 clocks after the falling edge at the end of its bus park. After the command frame of a write it has one SCLK period to decode the command before the next falling edge; this sets its limit: right at 714 kHz, wrong at 833 kHz and 1 MHz.

| Parameter | Value |
|---|---|
| Master SCLK | 100 clocks = 2 us (500 kHz), high and low 50 each; 52 clocks (962 kHz) at half period 13 |
| Master SSC | SDATA 1 for one SCLK period less one clock (pad rule), 0 for one, SCLK low, then the first rise one period later |
| Master SDATA release at bus park | 2 clocks after the falling edge (RFFE: 10 ns at full speed) |
| Slave drive / release | 5 to 7 clocks (7: a 1 from release, pad rule) after the rising edge / 5 to 6 after the falling edge |
| Slave SCLK | right up to 714 kHz |

## Host interface

Master (hart 0), host commands and answers:

| Command | Host bytes | Answer |
|---|---|---|
| Register Write (010 a) | `01 sa a d` | 0 |
| Register Read (011 a) | `02 sa a` | status, data |
| Register 0 Write (1 d6..d0) | `03 sa d` | 0 |
| Extended Register Write (0000 BC) | `04 sa a n d1..dn` (n 1..16) | 0 |
| Extended Register Read (0010 BC) | `05 sa a n` | status, n bytes |
| A command frame alone (e.g. SPMI 10h..13h) | `06 sa c` | 0 |

Status 0: every read frame had odd parity; 1: one had even parity (the bytes are still given). Data memory `0x00`: half SCLK period in ticks (0 = 25); `0xA0`-`0xAF`: the bytes of the current command.

Slave (hart 1), data memory:

| Address | Use |
|---|---|
| `0xC0`-`0xDF` | registers 00h to 1Fh (host `DATA_W` before the run); 1Dh PRODUCT_ID, 1Eh MANUFACTURER_ID[7:0], 1Fh {00, MANUFACTURER_ID[9:8], USID} |
| `0x01` | bit 0: SPMI mode (state commands 10h..13h taken; RFFE: reserved, ignored) |
| `0x02` | last state command |
| `0x03` | sequences taken |
| `0x04` | parity errors |
| `0x05` | USID programming step (0, 1 after 1Dh, 2 after 1Eh) |
| `0x06` | the USID in use (copied from register 1Fh at start and on a change) |

Registers 1Dh..1Fh are not written by Register Writes; such writes are the USID programming steps (RFFE 6.8.3 method 1): PRODUCT_ID to 1Dh, MANUFACTURER_ID[7:0] to 1Eh, {00, MANUFACTURER_ID[9:8], new USID} to 1Fh, each addressed to the slave's USID or broadcast, with no other command for the slave in between. An Extended Register Write of three bytes from 1Dh does the same (method 2). Register 0 Write keeps bit 7 of register 0.

## Words

| Part | Words |
|---|---|
| Hart 0: set-up | 10 |
| Hart 0: host command, command byte | 43 |
| Hart 0: SSC, command frame | 21 |
| Hart 0: dispatch, bus park, answer | 12 |
| Hart 0: Register Write and Extended Write frames | 11 |
| Hart 0: reads (bus park, frames, parity status, the slave's bus park, answer) | 27 |
| Hart 0: bits out, frame with parity, bus park, frame in | 50 |
| Hart 1: set-up | 9 |
| Hart 1: SSC, SA, command frame, address match | 29 |
| Hart 1: command decode | 16 |
| Hart 1: Extended Write | 10 |
| Hart 1: Extended Read, Register 0 Write, Register Write and Read entry | 26 |
| Hart 1: read frames, No Response Frames, bus park | 30 |
| Hart 1: end, SPMI state commands, errors | 15 |
| Hart 1: bits in, frame in with parity | 26 |
| Hart 1: register store with the USID steps | 42 |
| Total (`tools/peasm.py`) | 377 |

## Tests

`test/test_rffe.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_rffe

The models are written from the sources above, not from the firmware: frame builders with odd parity, a master model (SSC, frames, its bus park, reads with the slave's bus park, any SCLK and change point), a slave model (SSC detection, frames read at falling edges, reads answered at rising edges with its own bus park), and checks on the recorded SCLK, SDATA and chip SDATA enable: SCLK high and low times, every SSC shape, every SDATA change while SCLK is high, every release within 2 clocks of a falling edge (master) or after a falling edge (slave). Only pins, host bytes and data memory addresses come from the firmware header.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `b4edcc2`; wall times with two simulations sharing a machine at load about 22):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_rffe_model` | the model alone: 6.2.3 parity examples, command frame bits, odd parity of every data frame | PASS | | 1 s |
| `test_rffe_slave` | hart 1 (USID 5), model master at 500 kHz: Register Write and Read, Register 0 Write, Extended Write of 4 and Read of 4 across 1Fh, broadcast write, broadcast read, another USID, a command parity error, a data parity error in an Extended Write, USID programming 5 to 9 and a wrong order | PASS | every write landed or not as RFFE says; reads right; 20h and 21h read as nine 0s; broadcast read not answered; the bad data byte dropped, the others written; 2 parity errors counted; USID 9 answers, the wrong order changes nothing; slave drives 5 to 6 clocks after a rising edge and lets go 5 to 6 after a falling edge, only while SCLK is high; late flags 0 | 23 s |
| `test_rffe_slave_speed` | hart 1: writes, reads and extended pairs at 1 MHz, 833 kHz, 714 kHz | PASS | right at 714 kHz; wrong at 833 kHz and 1 MHz (reported) | 20 s |
| `test_rffe_spmi_state` | hart 1 in SPMI mode: SLEEP to the USID, WAKEUP broadcast, 1Ah; then in RFFE mode SHUTDOWN | PASS | 11h and 13h taken, 1Ah not, 12h ignored in RFFE mode | 15 s |
| `test_rffe_master` | hart 0 at its default 500 kHz, model slave USID 5: every host command | PASS | the model decoded 43h + A7, 64h, D5h, 02h + 10 DE AD BE, 23h + 08, 11h, all with odd parity; answers `0, 0 34, 0, 0, 0 38 39 3A 3B, 0`; SCLK high and low 50 clocks; 6 SSCs of one period high and one low; release 2 clocks after the falling edge; late flag 0 | 10 s |
| `test_rffe_master_fast` | hart 0 at half period 13 ticks (962 kHz); a read whose frame has even parity | PASS | write decoded; the read gives status 1 with the data; SCLK half 26 clocks; late flag 0 | 9 s |
| `test_rffe_loopback` | both harts on the same pins: write and read, Extended Write 2 and Read 3, USID 5 to 12 by method 1, read on 12 | PASS | answers `0, 0 66, 0, 0 12 34 0C, 0 0 0, 0 66`; no parity errors | 13 s |

On the RTL of branch `int3` (the pad rule of [dual_role.md](dual_role.md#pad-timing); run on branch `int3fix`, whose `src/` is that of `0a07d60`) all seven tests pass. Every SSC of the master is 99 clocks high and 100 low at 500 kHz, 51 and 52 at 962 kHz; the master tests check this to the clock as one SCLK period less the clock of the rule, and against 5 % of the period (Table 2 duty); until they did, they asked for 100 and 52 clocks and failed on int3. The slave drives 5 to 7 clocks after a rising edge (7: a 1 driven from release); the slave speed limit is the same (right at 714 kHz).

## Controls

Each control is a copy of `rffe.pe` with one planted change, run with `RFFE_FW=<path>`. All fail, each at the check it aims at.

| Planted change | Test | First failure |
|---|---|---|
| The master sends even parity (`ldi r2, 0x80` -> `0x00` in `mpar`) | `test_rffe_master` | the model slave decodes the Register Write data frame with a wrong parity: `[(167, False)]` |
| The slave does not check data frame parity in an Extended Write | `test_rffe_slave` | the byte with the wrong parity is written: `[161, 162, 163]` instead of `[161, 122, 163]` |
| The master lets go of SDATA at the rising edge of the bus park instead of driving 0 for the first half | `test_rffe_master` | bus park check: SDATA released 52 clocks after the last falling edge, i.e. while SCLK is high |
| The slave takes a new USID at 1Fh without the 1Dh and 1Eh steps | `test_rffe_slave` | the wrong order changes the USID: the read at USID 9 gets no answer `(0, False)` |
| The master's SSC rises one tick late (a `nop` before its `high`) | `test_rffe_master` | `SSC high 97 clocks`: inside 5 % of the period, the clock check finds it |

The RTL without the first half of the pad rule (the change of `test/controls.sh` `w12_up_both`) fails `test_rffe_master` with `SSC high 100 clocks`, the int2 value: the clock check follows the rule.

## Limits

- SCLK lowered to 1 MHz and below (master 962 kHz, slave 714 kHz); RFFE full speed is 26 MHz and its TSDATAZ (10 ns) is far below a tick.
- Not implemented: Extended Register Write/Read Long (0011x), Masked Write and SREAD of RFFE 2.x, group SIDs, trigger registers and PM_TRIG power modes (register 1Ch is a plain register), interrupts.
- SPMI: only the shared frame layer and the four state commands; no bus arbitration, no multi-master, no ACK/NACK of SPMI 2.0 (its rules were found only in patents), no Master Read/Write or DDB commands.
- A new SSC in the middle of a sequence is not detected: the slave finishes the frames it counts, then waits for the next SSC.
- The slave has 32 registers (Extended addresses above 1Fh answer nine 0s and drop writes).
- Simulation only: no board, no gate-level run.
