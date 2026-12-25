# AVSBus

| File | Role | Words |
|---|---|---|
| `firmware/avsbus.pe` | Hart 0: a one-rail AVSBus slave in 3-wire mode (StartCode, 32-bit sub-frames, CRC-3, SlaveAck, StatusResponse, the Status Response frame after idle, back-to-back frames, 34-clock resynchronization, the alert on SData). Hart 1: a master run by host commands (one frame with both CRCs checked, resynchronization, the alert level). | 503 of 512 (hart 1 starts at word 324) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`shin` as a pin test, `shout`, `high`/`low`/`rel`, `tsetr`/`twait`, the CRC unit as a CRC-3, the host FIFO, the data memory); the RTL is unchanged. The two harts can face each other on one chip. Checked in simulation only, not on a board.

Section and table numbers are those of the PMBus Power System Management Protocol Specification Part III (AVSBus), Revision 1.3.1, 13 March 2015.

| Spec item | Section | Firmware |
|---|---|---|
| The master keeps AVS_MData high when it has nothing to send; the slave keeps AVS_SData high except to signal an alert, which it does by holding it low while the bus is idle | 5.2, 5.5 | slave `sidle`; master `high MD` |
| 34 clock pulses with MData high resynchronize the slave | 5.6 | slave ones counter in `bk1` |
| A suspended clock is held low | 5.8 | master `low CLK` |
| A transmitter launches a bit at the clock rise, a receiver captures it at the fall | 6.1, 6.2 | `bk1` (slave), `mb2` (master) |
| SlaveAck 00b done, 01b unavailable, 10b bad CRC, 11b good CRC but invalid; StatusResponse VDone, StatusAlert, AVS_Control, two manufacturer bits | 6.7, 6.8 | `sa`, `sresp` |
| CRC-3 x^3 + x + 1 over the first 29 bits, the register at 0 | 6.9 | the CRC unit, polynomial 6000h; the slave feeds each incoming bit as it arrives |
| Voltage writes outside VOUT_MIN..VOUT_MAX get 11b | 6.10 | `exe` |
| Write and commit (00b) applies the value, write and hold (01b) keeps it pending | 6.11 | `ev2`, `ehold` |
| Master sub-frame: 01, Cmd, CmdGroup, CmdDataType, Select, CmdData (all 1s in a read), CRC; slave sub-frame: SlaveAck, 0, StatusResponse, 21 1s or CmdData and 5 1s, CRC; it follows the master sub-frame | 7.1, 7.2, Table 5 | `blk`, `exe`, `mfr` |
| A master sub-frame may start together with the slave sub-frame of the previous frame | 7.3 | the slave answers in the next block whatever the master sends in it |
| During the first master sub-frame after idle the slave sends a Status Response frame (prefix 00b with an alert, 11b without, 0, StatusResponse, 1s, CRC) | 7.4 | `sidle` |
| Data types: voltage 1 mV/LSB, transition rate, current, temperature (read only), voltage reset (data 0), power mode (000b, 011b..111b), status (write 1 to clear, VDone bit 15), version 0000b with select 1111b | 8.1 to 8.9 | `exe`, `erd` |

The clock is lowered: Table 3 gives tp 20 to 200 ns (5 to 50 MHz); here it is 40 kHz (312 ticks per half period), because the slave decodes a sub-frame and builds its answer between the last fall of the master sub-frame and the next rise (half a clock period).

Not implemented: 2-wire mode, more than one rail, CmdGroup 1 (answered 11b), the bus timeout, manufacturer-specific data types.

## Pins

| Constant | Default | Use |
|---|---|---|
| `CLK` | P2 | AVS_Clock, master output |
| `MD` | P3 | AVS_MData, master output |
| `SD` | P4 | AVS_SData, slave output |

## Timing

The slave polls the clock with `shin` (four ticks per poll), launches its bit right after it sees a rise and takes MData right after it sees a fall. After the 32nd fall of a master sub-frame it has half a clock period to check the StartCode and the CRC, execute the command, build the slave sub-frame and its CRC: at 40 kHz that is 312 ticks. The master runs its clock from the timer, 312 ticks per half period by default.

## Host interface

Master (hart 1) commands (FIFO) and answers: `01h c s dh dl`, one frame with c = Cmd << 5 | CmdGroup << 4 | CmdDataType and s = Select [status frame byte 0 (prefix, 0, StatusResponse), slave sub-frame byte 0 (SlaveAck, 0, StatusResponse), data high, data low, CRC flags (bit 0 status frame right, bit 1 slave sub-frame right)]; `02h`, 40 clocks with MData high [SData level]; `03h` [SData level while idle: 0 means an alert].

| Address | Use |
|---|---|
| `0x00..0x07` | slave: voltage, reset voltage, VOUT_MIN, VOUT_MAX (high byte first; 0 for VOUT_MAX: 900, 900, 600, 1200 mV) |
| `0x08..0x0E` | slave: transition rate, current, temperature, power mode |
| `0x0F`, `0x10` | slave: AVSBus status (VDone is added when read) |
| `0x13`, `0x14` | slave counts: master sub-frames, bad CRCs |
| `0x1D`, `0x1E` | master: clock half period in ticks (0: 312) |

## Words

| Part | Words |
|---|---|
| Slave: defaults | 25 |
| idle, alert level, Status Response frame, StartCode | 34 |
| 32-bit blocks, resynchronization, StartCode and CRC check, answer | 57 |
| StatusResponse, CRC-3 of the answer, clock edge waits | 40 |
| command execution: fields, voltage range, writes | 124 |
| reads, status, version | 44 |
| Master: defaults, commands, resynchronization, alert | 40 |
| frame: sub-frame and CRC, 64 clocks, answers | 128 |
| CRC check | 11 |
| Total | 503 |

## Tests

`test/test_avsbus.py` (cocotb). The master and slave models are written from the specification sections above. Only the defaults, the clock rate, the host commands and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_avsbus

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_avs_slave` | Master model at 312 ticks per half period: the status frame, voltage read, write and commit, out of range above and below, write and hold, a bad CRC, CmdGroup 1, current and temperature, current write, power mode, version, status, rail 3, voltage reset | PASS: status frame `11 0 10100`, 1s, CRC right; voltage 900 -> 1000 by write and commit; 1500 and 500 -> 11b; hold 800 not applied; bad CRC -> 10b; group 1 -> 11b; current 150, temperature 450; current write 11b; power mode 001b -> 11b, 011b set; version 0 with select 1111b only; status 8000h; rail 3 -> 11b; reset to 900; every slave sub-frame CRC right; SData set at least 613 clocks (12.26 us) before the capturing fall, so launched within 11 clocks of the rise even for the first bit after a decode; 23 sub-frames, 1 bad CRC |
| `test_avs_overlap_resync_alert` | An alert (status bit OCW set), its clearing by a status write; three sub-frames back to back (7.3); a frame broken after 10 bits, then 40 clocks of 1s (5.6), then a frame | PASS: SData low while idle with OCW set, status frame prefix 00 and StatusAlert, cleared by writing 4000h; each back-to-back sub-frame answered in the next 32 clocks; the frame after the resynchronization answered |
| `test_avs_master` | The master against the slave model: a read, a write, a SlaveAck 11b, a read of data 0F0Fh; resynchronization; the alert level | PASS: read and write sub-frames bit for bit with the CRC-3; MData 1 during the slave sub-frame and at idle; clock 1248 clocks per period (312 ticks per half period); MData set 620 clocks before each fall; the clock low when suspended; answers and CRC flags passed to the host; with one wrong CRC bit in the slave sub-frame the flags read 1, with one in the status frame 2, with none 3; resynchronization 40 clocks; the alert level read |
| `test_avs_loopback` | Both harts: read, write 1100 mV, read, write 2000 mV | PASS: 900 mV read (`03 84`), 1100 written (00b) and read back (`04 4C`), 2000 mV answered 11b; every status frame `11 0 10100` and both CRCs right (flags 3) |

## Controls

Each change was made in a copy of `avsbus.pe` and run with `AVS_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| Slave without the VOUT_MAX check | `test_avs_slave` | 1500 mV accepted (00b instead of 11b) |
| Slave never shows an alert (idle level and prefix always 1) | `test_avs_overlap_resync_alert` | SData high while idle with OCW set |
| Master drives MData low during the slave sub-frame | `test_avs_master` | MData not 1 during the slave sub-frame |

## Limits

- 40 kHz instead of 5 to 50 MHz.
- One rail; CmdGroup 1 and manufacturer data types answered 11b.
- The slave does not time out a frame left half-way; it relies on the 34-clock resynchronization.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| PMBus Power System Management Protocol Specification Part III (AVSBus) | Revision 1.3.1, 13 March 2015 | everything above (original text) |
