# Delay lines of P0 to P3

Branch `int5d`, part D1 of the plan of `int5` ([int5.md](../evidence/docs_record_20261211/int5.md)). The chip's clock is 20 ns and every pin edge it makes or takes falls on a clock edge (10 ns for the half-clock units of the Protocol Block). The delay lines add a step of about a nanosecond for four pins: the firmware can place the output edges of P0 to P3 later than the clock edge and can move the instant at which an input is sampled earlier, in taps of 0.5 to 1.2 ns depending on voltage, temperature and process. A calibration circuit measures how many taps one clock is on this chip right now, so a firmware can turn taps into nanoseconds and can notice a drift.

After reset every line is bypassed. A firmware that never writes a delay line register runs on a chip that behaves, clock for clock, like the one without the lines: one multiplexer cell was added to each of the twelve pin paths.

What is built is the hardware, the three instructions, the assembler and reference model rows and the tests (part D1), and a training firmware with retraining rules, `firmware/dly_train.pe` (part D3, [below](#training-firmware)). The finer USB edges (part D2 of the plan) use the lines of P0 and P1 and bit 6 of register 0; they are described in [usb_fs.md](usb_fs.md#fine-edges-with-the-delay-lines-branch-int5-part-d2).

## Structure

```mermaid
flowchart LR
  padreg["pad registers: output and enable of P0..P3"]
  out["output line: 46 taps, tap multiplexer"]
  oe["enable line: 46 taps, tap multiplexer"]
  byp1["bypass multiplexers"]
  pins["uio_out, uio_oe 0..3"]
  uin["uio_in 0..3"]
  inl["input line: 46 taps, tap multiplexer"]
  byp2["bypass multiplexer"]
  sync["synchronizers: pins_m, usbn_m"]
  regs["8 registers: enable, tap"]
  cal["calibration: chain of 46 taps, sampled once in 64 clocks"]
  cores["both cores: dlyw, dlyr, dlyr.cal"]
  padreg --> out
  padreg --> oe
  padreg --> byp1
  out --> byp1
  oe --> byp1
  byp1 --> pins
  uin --> inl
  uin --> byp2
  inl --> byp2
  byp2 --> sync
  cores --> regs
  regs --> out
  regs --> oe
  regs --> inl
  cal --> regs
  cal --> cores
```

`src/pe_dly.v` (`u_dly` in the top level):

- A **tap** is two `sg13cmos5l_dlygate4sd3_1` cells in a row. A **line** is a chain of 46 taps, a tap multiplexer (sixteen `sg13cmos5l_mux4_1` in three levels, 48 inputs) that picks the signal behind 0 to 46 taps, and a bypass multiplexer (`sg13cmos5l_mux2_1`) that picks the undelayed signal or the tap multiplexer's.
- Each of P0 to P3 has three lines: one for its output bit, one for its output enable, one for its input. The output line and the enable line of a pin take the **same tap** from one register and the same enable, so the two pad bits are delayed alike. The pad rule of [dual_role.md](dual_role.md#pad-timing) (a pad never changes its output and its enable at one edge in the two moves where the step in between would be low) therefore holds behind the lines: two changes that left the pad registers one clock apart reach the pad one clock apart.
- The output lines sit behind the pad registers, so they delay whoever drives the pin. The input lines sit in front of both synchronizers of the pin (the rising-edge one for the cores, the capture and the launcher, and the falling-edge one for the Protocol Block's edge timing).
- The lines are not gated: a bypassed line's chain still follows its pin.
- Twelve lines and the calibration chain are 13 x 46 x 2 = 1,196 delay cells, 192 tap multiplexer cells and 12 bypass cells.
- The chains had 44 taps (1,144 delay cells) until commit `9f0336f`; the hardening runs H4 to H4d are of that RTL ([Hardening](#hardening)).

## Registers and instructions

Eight registers, one byte each: `{enable, 0, tap[5:0]}`. Bit 6 is not kept and reads 0, except in register 0, where it turns the fine USB edges on (part D2): while it is set and USB is selected, the output and enable lines of P0 and P1 are on with the enable bit of register 0 and take, transition by transition, tap 0, the tap of register 0 or the tap of register 1 ([usb_fs.md](usb_fs.md#fine-edges-with-the-delay-lines-branch-int5-part-d2)). Outside USB the bit changes nothing.

| Register | Line |
|---|---|
| 0 to 3 | output bit and output enable of P0 to P3 |
| 4 to 7 | input of P0 to P3 |

- `tap` = k selects the signal behind k taps, k = 0 to 46; a value of 47 to 63 selects 46. With the line on and tap 0 the signal still passes the tap multiplexer (three cells) and is not the bypassed path.
- `enable` = 0 bypasses the line. The registers are 0 after reset and after a soft reset (host CTRL bit 2).
- A write that turns a line off takes effect one clock later (the line select is a flip-flop of its own, so the bypass multiplexers are driven from flip-flops). A write that turns a line on takes effect once the line's input has been still for three clocks and `cal` is in range, as a change of the calibration range does ([Calibration](#calibration)); the tap register itself changes one clock after the write.
- All four harts share the registers. Two cores writing the same register in the same clock: core 0's byte stays, as for the general outputs and the launcher reference. Writes of two different registers in one clock both land. A read in the clock of a write sees the old byte.

Instructions, on opcode `0xF` beside `ljmp`, `lcall`, `ldx` and `stx` ([architecture.md](architecture.md#1024-word-program-branch-int5)), one tick each, flags untouched:

| Instruction | Word | Meaning |
|---|---|---|
| `dlyw sel, rs` | `1111 0 sss 1000 1 ccc` | register `sel` (c) = `rs` (s) |
| `dlyr rd, sel` | `1111 0 ddd 0000 1 ccc` | `rd` = register `sel` |
| `dlyr.cal rd` | `1111 0 ddd 0100 1 000` | `rd` = `{in range, 0, cal[5:0]}` (`ccc` = 1 to 3 is `pelper`, the launcher's period, since v4, [architecture.md](architecture.md#period-estimate-in-a-firmware-v4)) |

No firmware of the repository used opcode `0xF` bit 3 before, and every firmware file assembles to the same words as before (`test/check_asm_compat.py`, below).

STATUS byte 11, the RTL revision, is `0x02` on an RTL with the delay lines, `0x03` since the fine USB edges of part D2, `0x04` since branch int6 and `0x05` since its fixes of 2026-11-14, which include the rule that a line follows the calibration range only while its pin is still (`0x01` before, [architecture.md](architecture.md#status-revision-byte-and-dropped-writes)). The host has no command for the delay line registers; the revision tells a host program whether a firmware that uses `dlyw` can run. [host_read_steal.md](host_read_steal.md) had named revision 2 for its new read commands; they were built later and came with revision `0x0F`.

## Rules for a firmware

- Write a register only while its pin has been still for longer than the line is long, and keep the pin still for one more clock: the bypass multiplexer and the tap multiplexer then switch between equal levels. Three clocks of quiet cover the slow corner (46 taps are 54.7 ns there by the liberty). A write while an edge is inside the chain can make a short pulse on an output or a wrong sample on an input.
- The chip's own switch between delaying and bypassed (when `cal` leaves or re-enters the range) waits for the same quiet. Since the CDC check of 2026-11-26 it reads the pin through three flip-flops and compares the second and third, so no possibly metastable first-stage value reaches the decision: it sees pin changes from five to two clocks before the switch, and a change in the last two clocks before it is not seen (before: three to one clocks, the last one not seen). It was and is safe only for a line shorter than about three clocks: a tap of at most about 3 x `cal` taps. A line set to a longer tap (possible near the lower end of the range, `cal` 12 to 15, where 46 taps are more than three clocks, and below it) can still hold an edge when the range changes, and that switch can then cut a pulse on the pin. The taps of the fine USB edges (`cal` / 6 and `cal` / 3) are far below this. A firmware that sets a longer tap must accept a possible short pulse when the calibration leaves or re-enters the range while that line is in use.
- An output line whose input changes at least every two clocks is never still for three clocks, and an input line (P0 to P3 in) that changes at least every three clocks is never still for its four clocks (since 2026-11-26, the three synchronizer stages), so such a line does not follow a change of the range: it keeps delaying with its tap after `cal` leaves the range, until its input pauses. `dlyr.cal` bit 7 tells that the range is left, not whether a line has followed; no register reads the line select. A firmware that must fall back to the 20 ns grid pauses the pin for three clocks, or writes the register with the enable bit clear.
- Even between equal levels a multiplexer cell may show a very short pulse when its select changes (the simulation has none; whether the library's cells do is not known here). So write the registers of an output where such a pulse does no harm: before the pin is enabled, or between transfers on a line whose receiver is not listening. For an input the select changes right after a clock edge, a whole clock before the next sample.
- An edge that goes through a line set to tap k comes k taps late in both directions; a pulse keeps its width. A pulse shorter than one tap (about a nanosecond) may not pass a chain.
- A delay is given in taps. In nanoseconds it is `tap x 20 / cal` (next section), which a firmware or the host works out from `dlyr.cal`.
- The delay of a line that is on with tap 0 is the tap multiplexer's, three `mux4_1` (0.2 to 1.0 ns by the liberty, corner and input dependent), not 0.

## Calibration

A delay cell's delay changes by a factor of 2.2 between the fast and the slow corner (table below), so a tap number alone says little. The calibration circuit measures the taps against the clock:

- A chain of 46 taps of its own. Once in 64 clocks a flip-flop toggles into it; at the next clock edge all 46 taps are sampled. A tap the edge has passed shows the new level, the others the old one.
- `cal` is the number of taps before the first one that differs from tap 1: the taps one edge passes in one clock, less the share of the flip-flop's clock-to-output and setup times. If no tap differs (the edge left the chain within a clock, or did not reach tap 1), `cal` is 46.
- The samples go through two flip-flop stages before they are counted, since the tap the edge is passing at the clock edge can be metastable. `cal` and the "in range" flag are registers written once per measurement.
- `cal` is **in range** from 12 to 45. Outside, `dlyr.cal` has bit 7 clear. Out of range a line is bypassed, whatever its register holds, once its input has been still for three clocks; back in range it delays again under the same condition. This is the rule the firmware keeps for its writes ([Rules for a firmware](#rules-for-a-firmware)), so the bypass multiplexer switches between equal levels. It has two limits. A line whose input changes at least every two clocks is never still and keeps its tap while `cal` is out of range, for as long as its input keeps changing. And the rule looks back two clock edges only, so a line longer than about three clocks (a tap of more than about 3 x `cal` taps) can still hold an edge at the switch, and the switch can cut that pulse. An output line watches its output and enable bits (the line of P0 also those of P1 while fine USB edges are on). An input line compares the two flip-flops `in_m` and `in_s` that follow its pin: a pin change in the clock before the switch is not seen there, and `in_m`, the first flip-flop after the asynchronous pin, feeds this check directly (a one-flip-flop synchronizer, the one exception to the two flip-flops of every other input path: a metastable `in_m` can reach the line select `on_q` in the same clock; it matters only in a clock in which the line select and the range disagree). A register write that turns a line off, and a soft reset, still bypass one clock later. Before this rule (panel review of 2026-11-14), an RTL simulation with the tap delay forced from 300 to 770 ps showed a 10.8 ns pulse on P0 in 4 of 6 returns into the range (`test_dly_cal_switch_no_runt`, tap 40, so a line of about 1.5 clocks at 770 ps); none since in that test. A line longer than three clocks is not covered by it. The rule costs 24 flip-flops. The upper limit is the last count the chain can tell from "no tap differs" (46 taps, so 45). The range holds the liberty's 16.8 (slow) to 37.3 (fast) taps per clock, which the RTL simulation reads as 16 and 37, and the values read with the delays of the final layout: 15 in the slow corner, 3 above the lower limit, and 36 or 37 in the fast corner, 8 below the upper limit ([SDF gate-level run of the final netlist](#sdf-gate-level-run-of-the-final-netlist)). A value outside the range means the chain is broken or the corner is outside what the library describes, and the safe answer is the 20 ns grid the chip has without the lines, which a line reaches once its input pauses for three clocks (above).
- **Why 46 taps and a limit of 45.** In the SDF simulation of the final netlist of v4 (`4ea9936d`), fast corner, `dlyr.cal` reads 36 and 37 in turn (a tap of 504.0 to 546.9 ps over the output, enable and input lines, [below](#sdf-gate-level-run-of-the-final-netlist)). `cal` can step by one (last point below), so a chip one tap per clock faster than that corner reads 38 at times. The limit of 45 is 8 above the largest reading of the fast corner; a tap would have to be 20 / 46 = 0.435 ns, 13.7 % less than the shortest mean tap of that corner (504.0 ps), before the count leaves the range. Below the limit a line is bypassed, so a chain needs one tap more than the limit: 46.
- The first value is there four clocks after reset; a soft reset does not restart the calibration.
- The measured edge alternates between rising and falling (the flip-flop toggles), so `cal` can step by one between measurements where the two edges differ; near a tap boundary it can also step by one from jitter. A firmware that needs a steady value reads it a few times.

Figures from the liberty files (`tools/dlytaps.py`, input slew 0.06 ns, load 0.004 pF, no wire):

| Corner | One delay cell | One tap | Taps in 20 ns | 46 taps |
|---|---|---|---|---|
| fast, 1.32 V, -40 C | 0.264 to 0.271 ns | 0.536 ns | 37.3 | 24.6 ns |
| typical, 1.20 V, 25 C | 0.377 to 0.392 ns | 0.769 ns | 26.0 | 35.4 ns |
| slow, 1.08 V, 125 C | 0.579 to 0.609 ns | 1.188 ns | 16.8 | 54.7 ns |

With a slower input edge and a larger load (0.1 ns, 0.008 pF) the same table gives 0.590, 0.839 and 1.279 ns per tap. The taps of a layout differ from both sets of figures (in the final netlist `4ea9936d` of v4 0.51 to 0.53, 0.75 to 0.78 and 1.18 to 1.25 ns, the mean per tap of each of the eight input lines for both edges, one tap step 0.48 to 0.55, 0.70 to 0.82 and 1.10 to 1.32 ns, [evidence](../evidence/sdf_tap_4ea9936d_20261224)); the calibration measures what is there.

46 taps, not the 40 of the first sketch: at the fast corner 40 taps are 21.4 ns by the liberty, barely more than a clock, and 20.2 ns with the smallest fast corner tap of the final layout of v4 (504.0 ps).

## Simulation model

In RTL simulation a tap is a delay of `u_dly.tap_ps` picoseconds (`assign #`), 770 after reset: the typical corner of the plan (the liberty gives 0.769 ns). A test sets the variable to another corner. The tap multiplexers and the bypass multiplexers are the same structure as in the netlist, without delay. So the simulation shows which tap a register value selects, that the three lines of a pin follow the right registers, the calibration count, the bypass rules and the firmware interface; it does not show the delay of the multiplexers, the difference between a rising and a falling edge, the mismatch between two chains, or anything of the layout.

In any other synthesis than the hardening flow (the formal scripts, an FPGA build) a tap is a wire: `cal` reads 46, out of range, and every line stays bypassed. The hardening flow defines `PE_DLY_CELLS` (`src/config.json`) and gets the library cells.

The reference model (`tools/peiss`) has the eight registers, the write rule of the two cores and a fixed `dlyr.cal` of `0x99` (in range, 25); it has no delay, so the lockstep tests write the registers with the enable bit 0.

## Eye training

The routine the plan describes, as `test/test_dly.py` runs it inside the test (part D1; SCK on P3, data in on P2 through its input line, register 6). The firmware file that grew out of it is the [next section](#training-firmware).

```
cal = dlyr.cal & 0x3F
for tap in 0 .. cal:                 ; one clock of range
    dlyw 6, 0x80 | tap
    errors = 0
    repeat 8: pulse SCK, sample the pin, count a wrong level
    map[tap] = errors                ; data memory 0xA0 + tap, the host reads it with DATA_R
find the longest run of taps with 0 errors
dlyw 6, 0x80 | (last tap of the run - (length - 1) / 2)     ; line off if there is no such tap
report the tap, the run length (the eye width in taps) and cal to the host
```

It is 72 words. An input line makes the pin look later to the chip, so a larger tap samples an earlier instant of the pin: the routine moves the sampling instant back by up to one clock.

## Training firmware

`firmware/dly_train.pe` (part D3 of the plan, 220 words, hart 0) is the routine above as a firmware of its own, for an input line and for an output line, with a report to the host and a rule for what to do when the calibration value moves afterwards. It runs a small serial link on which the chip is the clock source, so that the training and the transfers that use the trained tap share one bit routine: P3 = SCK, P2 = DIN through its input line (register 6), P1 = DOUT through its output line (register 1).

One byte on the link: DOUT gets the first bit a bit period before the first SCK rise; then per bit (8 ticks, 320 ns) SCK rises, one tick later DOUT gets the next bit, two ticks after the rise the firmware samples DIN, three ticks after it SCK falls. MSB first. In the simulation the chip takes the DIN pin 40 ns after the SCK rise at the pins with the line off (the test measures it).

**Commands** (bytes from the host FIFO) and what comes back:

| Command | What the firmware does | Bytes to the host |
|---|---|---|
| `1` | trains the input line of DIN | the report |
| `2` | trains the output line of DOUT with the host's help | after each tap `0x80 \| tap`, to which the host answers with the number of wrong bytes the receiver saw; then the report |
| `3`, n | checks the calibration, then transfers n bytes (1 to 255): each byte from the host is sent on DOUT and the byte sampled on DIN goes back | one status byte, then (status 0 or 1) n bytes |

**Training.**

```
line off (after QUIET ticks of rest)
c = dlyr.cal
if bit 7 of c is clear:  report 1, c, 0, 0            ; out of range: the line stays off
cal = c & 0x3F
for tap in 0 .. cal:
    register = 0x80 | tap                             ; written while the link rests
    wrong = 0
    repeat M (4): send the byte PAT (0xA5) and receive a byte
        input line: wrong += 1 if the byte received is not PAT
    output line: send 0x80 | tap to the host, wrong = the host's answer
    MAP[tap] = wrong                                  ; data memory 0xA0 + tap
    keep the longest run of taps with wrong = 0 (the first of equal ones)
if there is such a run:
    register = 0x80 | (last tap of the run - (length - 1) / 2)
    report 0, 0x80 | cal, that tap, the length, MAP[0 .. cal]
else:
    line off
    report 2, 0x80 | cal, 0, 0, MAP[0 .. cal]
```

The report is `code, the dlyr.cal byte, tap, eye width in taps` and then the error map, one byte per tap from 0 to `cal`, except with code 1. The width and `cal` together give the eye in nanoseconds, `width x 20 / cal`, whatever the corner. The map and a record per line stay in the data memory for `DATA_R`: at `0x10` (input line) and `0x18` (output line) the bytes `trained, trained tap, cal at the training, cal the present tap was set for, present tap, width`.

For the output line the chip cannot see what the receiver took, so the host has to: it reads the receiver's result after the M bytes of each tap and passes the count of wrong bytes. That is the host-assisted training of the plan. The same sweep, map and choice are used.

The choice is the middle of the longest good run that the sweep saw. A run that touches tap 0 or tap `cal` may go on outside the range of one clock; the firmware then still takes the middle of the part it saw, which is a tap with at least half that run on either side, not the middle of the eye.

**When the calibration value moves.** A trained tap is a delay in taps; voltage and temperature change what a tap is. Before every transfer (command 3) the firmware reads `dlyr.cal` and answers with one status byte:

| Status | Condition | What the firmware did |
|---|---|---|
| 0 | `cal` is less than `DRIFT` (2) taps from the value the present tap of each trained line was set for, or no line is trained | nothing; the bytes move |
| 1 | `cal` is `DRIFT` or more from that value for a trained line, and less than `RELIM` (6) from its value at the training | that line's register = `round(trained tap x cal / cal at the training)`, written while the link rests; the bytes move |
| 2 | `cal` is `RELIM` or more from its value at the training of a line | nothing is written and no byte moves, at every command 3 until the host trains that line again (or `cal` comes back) |
| 3 | `cal` is out of range, so the chip has bypassed every line | both registers 0, both lines marked not trained, no byte moves; later transfers run bypassed with status 0 |

The new tap is always worked out from the trained pair, not from the last one, so rounding does not add up over several moves; it keeps `tap x 20 / cal`, the delay in nanoseconds, to half a tap. `DRIFT` is 2 because `cal` can step by one between two measurements with nothing having changed ([Calibration](#calibration)); it is the plan's "more than one tap". `RELIM` is a choice: the proportion only follows the chip's own delay cells, not what the other device or the board did with the same change of temperature, so beyond a quarter of a typical `cal` the firmware asks for a new measurement instead. Both are `.equ` values of the file. The plan's other two reasons to train again, a fixed interval and too many receive errors, are left to the host, which sees the data and sends command 1 or 2 when it wants.

**The rule for register writes.** Every write of a register goes through one routine that first waits `QUIET` (4) ticks in which the hart changes no pin, with SCK low. The hart's next pin change is the first DOUT bit of the next byte, 8 ticks after the write at the earliest, and the next SCK rise comes a bit period after that. So the firmware's own pins are still for 160 ns before and 320 ns after a write (the rule above asks for three clocks before and one after); the other device must leave DIN alone in that time, that is, hold or release its data well within 160 ns of the last SCK fall. The status 3 path writes both registers 0 after the same wait. The output line's register is written between bytes, when SCK is low and a receiver that samples on SCK edges is not listening.

**Deadlines.** `tools/petime.py firmware/dly_train.pe`: `PASS`, 3 `twait` reached, all always in time, least margin 2 ticks (63,537 states, registers joined at anchors after 64 states). The tool does not model the instructions on opcode `0xF` and steps over `dlyr.cal r7` as if it wrote nothing; the verdict still covers every run because nothing else writes r7 before it, so the tool carries r7 as unknown from the start. To get a verdict at all, the two loops whose counts depend on data keep their counters in the data memory (the run lengths of the sweep, the quotient of the proportion), which the tool treats as unknown bytes instead of following every value. `test/check_asm_compat.py --rev int5b`: the 144 older files assemble to the same 32,624 words; the new file is listed as new.

**What it is not.** The link format is the firmware's own, made so that one bit routine serves the training and the transfers. A firmware for a real protocol would take the sweep, the choice and the status rule and put its own transfer in the place of the pattern bytes. The pins must be among P0 to P3.

## Verification

All on the tree of `eabbb5e` (`src/` as in `687b030`), 2026-11-13: Icarus Verilog 11.0, cocotb 2.0.1, each module in its own copy of a `git archive`, three simulations at a time on a shared machine. Logs are outside the repository except the formal ones (`formal/logs/int5d_20261113/`). The numbers of the regression, the planted bugs and the proofs are in [int5.md](../evidence/docs_record_20261211/int5.md#d1-delay-lines-of-p0-to-p3); this section says what was checked and how.

**`test/test_dly.py`**, 9 of 9 pass in RTL simulation (8 on the tree of `eabbb5e`; `test_dly_fine_bit_outside_usb` came with part D2). The module has two more tests that run only at gate level with SDF ([below](#sdf-gate-level-run-of-the-final-netlist)). The table describes the tests as they are now, for 46 taps: after the change from 44 to 46 taps (`9f0336f`) `test` (19 of 19), `test_dly` (9 of 9), `test_dly_train` (4 of 4) and `test_usb_fs` (12 of 12) were run again on the RTL, and the 34 planted bugs of the delay lines and of the fine USB edges (`d_*`, `d2_*`, `a_chip_dly_*`) were all caught again (logs outside the repository); the other runs of this section were not repeated and are of the 44-tap RTL. The expected values are the liberty figures and the rules of this page, not read from the RTL. Every delay is measured at the pins, against P4 or P5 (no line), which the same instruction changes at the same clock edge.

| Test | What it judges |
|---|---|
| `test_dly_registers` | 0 after reset; each of the eight registers keeps its own byte, bit 6 reads 0 except in register 0; `dlyr.cal` is in range with 25 or 26; soft reset and `rst_n` clear them |
| `test_dly_output_taps` | every register value 0x80 to 0xBF on every pin, and values with the enable bit clear: the edges made by the output bit and those made by the enable both come tap x 770 ps after P4's (46 taps at most, 0 when off), each pin by its own register; then release to high and back on all four pins with four different taps: the output and the enable of a pad change exactly one clock apart |
| `test_dly_input_taps` | per pin: an edge 100 ps more than tap x 770 ps before a clock edge is taken at that edge, one 100 ps less a clock later (taps 0, 1, 7, 13, 25, 26, 44, 46, 63 as 46, and off); the limit of another pin stays 0 |
| `test_dly_calibration_corners` | `dlyr.cal` with taps of 536, 770 and 1,188 ps: read `0xA5` (37), `0x99` (25), `0x90` (16); the lines then delay by the corner's tap |
| `test_dly_calibration_out_of_range` | taps of 300 ps and 2.1 ns: `dlyr.cal` reads `0x2E` (46) and `0x09`, bit 7 clear, and lines whose registers are on do not delay, outputs and input; back at 770 ps they delay again |
| `test_dly_reset_bypass` | lines that delay are bypassed after a soft reset and after `rst_n`, registers 0 |
| `test_dly_cal_switch_no_runt` | P0 toggles through its line at tap 40 while the tap delay goes to 300 ps and back to 770 ps six times: the line switches both ways each time and no pulse on P0 is shorter than 15 ns (before the rule: four of 10.8 ns) |
| `test_dly_core0_wins` | harts 0 and 2 write register 2 in one clock: core 0's byte; a tick later core 1 alone: its byte; registers 3 and 5 written in one clock both land |
| `test_dly_skew_training` | the routine above against a device whose data is valid for 12 ns |
| `test_dly_fine_bit_outside_usb` | bit 6 of register 0 set while USB is not selected: P0 and P1 take the taps and enable bits of their own registers |

The training test first finds the chip's sampling instant with the line off by moving the device's window in 1 ns steps (40 ns after the SCK edge), then puts the middle of the window d = 0.3 to 18.3 ns before it. For each d the error map must be 0 exactly at the taps with d - 6 ns < tap x 770 ps <= d + 6 ns, the reported width that count, the chosen tap the middle of the run, and 32 reads with it all right; where the whole eye is inside the one-clock range (d = 6.3 to 12.3 ns) the chosen tap times 770 ps is within one tap of d. The control in the same test: with the line off all 8 reads are wrong for every d of 6.3 ns and more.

| d (ns) | 0.3 | 1.3 | 2.3 | 3.3 | 4.3 | 5.3 | 6.3 | 7.3 | 8.3 | 9.3 | 10.3 | 11.3 | 12.3 | 13.3 | 14.3 | 15.3 | 16.3 | 17.3 | 18.3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| wrong of 8, line off | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| tap chosen | 4 | 5 | 5 | 6 | 7 | 7 | 8 | 10 | 11 | 12 | 14 | 15 | 16 | 18 | 18 | 19 | 20 | 20 | 21 |
| eye width (taps) | 9 | 10 | 11 | 13 | 14 | 15 | 15 | 16 | 16 | 15 | 16 | 16 | 15 | 16 | 15 | 13 | 12 | 11 | 10 |

**`test/test_dly_train.py`**, 4 of 4 pass (the firmware and the test of `54ee494`, 2026-11-13, one run of the module in a copy of the tree: 37.5 ms simulated, 404 s). The firmware is `firmware/dly_train.pe` as it is in the tree. The expected values are worked out in the test from the delays it puts on the pins and from the rules of [Training firmware](#training-firmware), not read from the firmware:

- The device on DIN shows the wrong level after every SCK rise, the right bit from x after the rise for w, then the wrong level again. The test first finds the chip's sampling instant S0 with the line off, as `test_dly` does (40 ns after the SCK rise). With an input line at tap k the chip samples S0 - k x tap after the rise, so a byte must be right exactly when that instant is inside the window. The window can move from byte to byte, which gives taps where 2 of the 4 bytes are wrong.
- The receiver on DOUT takes the pin `late` after every SCK rise: a receiver whose clock arrives later than its data and that needs hold time. The chip changes DOUT 40 ns after the rise, so with an output line at tap k a byte must be right exactly when 40 ns + k x tap > `late`.
- The tap that must be set is the middle of the longest run of good taps of that expected map; `cal` must be the taps per clock of the tap delay the test set.

| Test | What it judges |
|---|---|
| `test_train_input_corners` | twelve windows at the three corners (table below): code 0, `cal`, the error map tap for tap, the eye width, the tap, the record and the map in the data memory; where the whole eye is inside the range (9 of the 12) the tap times the tap delay is within one tap of d. Before any training the bytes read are wrong exactly where the window misses S0 (9 of 10 windows), after each training 6 bytes of other data are right. A device that is never valid: code 2, every tap with 4 wrong bytes, the register 0 |
| `test_train_out_of_range` | taps of 300 ps and 2.1 ns (`dlyr.cal` `0x2E` and `0x09`): command 1 and command 2 both answer `1, cal byte, 0, 0` and nothing else, no question to the host, both registers stay 0, and the bytes read bypassed are right (the window is placed for that). Back at 770 ps the same command trains |
| `test_train_retrain_rule` | a window of 3 ns, 15.3 ns before S0, trained at 770 ps (tap 20, `cal` 25), then the tap delay of the simulation is changed between transfers (table below): status 0, 1, 2 and 3 as the rule says, the register and the record after each, the bytes right after status 0 and 1, no SCK edge and no register write with status 2 and 3 |
| `test_train_output_host_assisted` | `late` = 52.3 ns at the typical and the slow corner, 30 ns (every tap good) and 70 ns (no tap good, fast corner): the firmware asks after every tap 0 to `cal` in order, the map is the one the host passed and the one expected, the tap, the width, the code (0, 0, 0, 2), the register and the record. Before any training the receiver gets every byte rotated by one bit at 52.3 and 70 ns; after the training at 52.3 ns it gets all 6 bytes |

Every test also records each edge of SCK, DIN and DOUT and each change of the two registers, and at its end requires that no register changed within three clocks after or one clock before a pin edge (the firmware's own soft reset by the host left out), and that the late flag is clear.

Input line (d: middle of the window before S0; w: its width; jitter: the window moves by that much, alternating from byte to byte):

| Corner | d (ns) | w (ns) | jitter (ns) | `cal` | good taps | tap set | eye width (taps) | read right before training |
|---|---|---|---|---|---|---|---|---|
| typical, 770 ps | 0.3 | 12 | 0 | 25 | 0 to 8 | 4 | 9 | yes |
| typical | 9.3 | 12 | 0 | 25 | 5 to 19 | 12 | 15 | no |
| typical | 15.3 | 12 | 0 | 25 | 13 to 25 | 19 | 13 | no |
| typical | 7.3 | 3 | 0 | 25 | 8 to 11 | 10 | 4 | no |
| typical | 10.3 | 8 | 0.7 | 25 | 10 to 17 (8, 9, 18, 19: 2 of 4 wrong) | 14 | 8 | no |
| typical | 18.3 | 5 | 0 | 25 | 21 to 25 | 23 | 5 | no |
| fast, 536 ps | 9.3 | 12 | 0 | 37 | 7 to 28 | 18 | 22 | no |
| fast | 4.3 | 3 | 0 | 37 | 6 to 10 | 8 | 5 | no |
| fast | 16.3 | 6 | 0.4 | 37 | 26 to 35 (25, 36: 2 of 4 wrong) | 31 | 10 | no |
| slow, 1,188 ps | 9.3 | 12 | 0 | 16 | 3 to 12 | 8 | 10 | no |
| slow | 14.3 | 4 | 0 | 16 | 11 to 13 | 12 | 3 | no |
| slow | 3.3 | 5 | 0 | 16 | 1 to 4 | 3 | 4 | no |

The same window of 12 ns at d = 9.3 ns comes out as tap 12, 18 and 8 at the three corners: 9.2, 9.6 and 9.5 ns, and as an eye of 15 x 20 / 25 = 12.0, 22 x 20 / 37 = 11.9 and 10 x 20 / 16 = 12.5 ns.

Retraining rule (one firmware run; the tap delay is the simulation's `tap_ps`):

| Tap delay | `cal` | Status | Tap after | Tap x tap delay | Bytes |
|---|---|---|---|---|---|
| 770 ps (training) | 25 | | 20 | 15.4 ns | right |
| 800 ps | 25 | 0 | 20 | 16.0 ns | right |
| 880 ps | 22 | 1 | 18 = round(20 x 22 / 25) | 15.8 ns | right |
| 700 ps | 28 | 1 | 22 = round(20 x 28 / 25) | 15.4 ns | right |
| 690 ps | 28 | 0 | 22 | 15.2 ns | right |
| 1,188 ps | 16 | 2, twice | 22 (not written) | | none moved |
| 1,188 ps, after command 1 | 16 | 0 | 13 | 15.4 ns | right |
| 2.1 ns | 9, out of range | 3 | both registers 0 | | none moved; the next transfer has status 0 and reads wrong, bypassed |

The control in the same test: a copy of the firmware assembled with `DRIFT` and `RELIM` out of reach keeps tap 20 at 880 ps (17.6 ns, outside the window, which ends at 16.8 ns) and reads all 6 bytes wrong with status 0.

Output line: at `late` = 52.3 ns the good taps are 16 to 25 at the typical corner (tap 21 set, width 10) and 11 to 16 at the slow corner (tap 14, width 6); at 30 ns all 26 taps are good (tap 13); at 70 ns none (code 2).

**Planted bugs in the firmware.** `test/controls.sh` takes a firmware file in place of an RTL file for the lines `f_train_*`: one line of `dly_train.pe` changed, the RTL as it is. 13 of 13 caught (on a copy of `d5201ad`, each with the one test named): the end of the run chosen in place of its middle (input line: tap 8 for 4; output line: tap 25 for 21), the wrong bytes not counted (a map of zeros), the map stored one byte further, the output line's register written for the input line, the range check left out (code 0 at a tap of 300 ps), the drift condition inverted (status 1 where 0 is due), the `RELIM` limit ignored (status 1 for 2), the proportion without the ratio (tap 20 kept at 880 ps) and without the rounding (17 for 18), the out-of-range path left out (status 2 for 3), the host's answer not taken, and, in the RTL, every tap one too far (`f_train_rtl_tap_off_by_one`, run under the name `d_fwtrain_tap_off_by_one`: the map of the first window ends one tap early). Each fails by an assertion of the test on that effect, none by a timeout.

**Bypass.** With no register written the chip must behave as before. Two checks: 40 test modules that existed on `int5b` pass with the same number of tests as in its full regression, and for ten of them (`test`, `test_usb_fs`, `test_usb`, `test_spi`, `test_i2c`, `test_dual_role`, `test_uart`, `test_core1`, `test_can`, `test_eth`) the record of every pin at every clock (`test/edge_log.v`: `uio_out`, `uio_oe`, `uo_out[7:2]`, run bits, the test's drive) is the same file, byte for byte, on `int5b` `7db2927` and on this RTL.

**Planted bugs.** `test/controls.sh` has 27 for the delay lines (24 `d_*`, 3 `a_chip_dly_*` for the lockstep), each caught by its test: a tap mapping off by one, two taps swapped, the last multiplexer level miswired, the enable line on another register or one tap off, an output or the inputs not through the lines, a reset value that is not bypass, a soft reset that leaves the registers or the line select, the range check ignored (each side), the comparison of the calibration inverted, one tap more counted, the sample one clock late, `dlyr.cal` unreadable, bit 6, core 1 winning, core 1's write lost, and the training against a tap mapping off by one. The pad rule check alone (the edge checks before it switched off in a copy of the test) fails with the enable one tap off: changes 19,230 and 20,770 ps apart.

**Lockstep.** `test/test_iss_chip.py` compares the eight registers with the reference model in every clock of 30 random two-core programs and needs both cores to write one register in the same clock (11 such clocks with the default seeds).

**Formal.** The power-on proof has the DLY claims of `formal/README.md` (registers 0 and no line on before START, `dlyw` only from a hart that acts, no line on after a soft reset); the hart isolation and core isolation miters take the registers as a channel and claim that hart 0's, and core 0's, writes are the same in both copies and land.

**Not covered.** The training firmware has met only the test's two models, a window on DIN and a late sample on DOUT, with the simulation's tap delay; no test trains against one of the repository's device firmwares or a protocol model, with noise, with an eye that has two separate good runs, or with `cal` flickering by one between reads. The check of the register write rule has no planted bug of its own: by a count of the instructions, those between a transfer and a write already take longer than the checked distance, so a copy of the firmware without the `QUIET` wait would pass it. The falling-edge synchronizers of P0 and P1 (the USB receiver's second samples) get the delayed pin by the same wire as the rising-edge ones, but no test receives USB with an input line on. The nine RTL tests of `test_dly` skip at gate level because their expectations are the model's 770 ps; at gate level two tests of their own measure `dlyr.cal` and every tap with the SDF of the final netlist ([SDF gate-level run of the final netlist](#sdf-gate-level-run-of-the-final-netlist)). The training firmware, the lockstep and the planted bugs were not run at gate level. The multiplexer delays, edge asymmetry and mismatch between chains are not in the RTL model.

## Synthesis

Yosys 0.9 with the typical liberty, hierarchy kept, macros left out (the method of [int5.md](../evidence/docs_record_20261211/int5.md)): 322,458 um2 on `int5b` (`7db2927`), 365,417 um2 for the RTL of `f5f5660` (46 taps and the fine USB edges of part D2; run again 2026-11-14), +42,959 um2. The middle column is the same run on the first RTL with the lines (44 taps, `src/` of `687b030`): 362,856 um2, +40,398.

| Part | Cells | Area, 44 taps (`687b030`) | Area, 46 taps and D2 (`f5f5660`) |
|---|---|---|---|
| Chains (13 x 46 taps; 13 x 44 before) | 1,196 `dlygate4sd3_1` (1,144) | 18,681 um2 | 19,530 um2 |
| Tap multiplexers (12 lines) | 192 `mux4_1` | 7,316 um2 | 7,316 um2 |
| Bypass multiplexers | 12 `mux2_1` | 218 um2 | 218 um2 |
| Registers, calibration counter and flip-flops, read ports (`pe_dly` itself) | 177 flip-flops and logic (166) | 14,188 um2 | 15,135 um2 |
| Decode and ports in the two cores | | 533 um2 | 686 um2 |
| `pe_usb_fs` (part D2: the delay of the next transition) | | -91 um2 | 415 um2 |

The other modules differ by -448 um2 (44 taps) and -341 um2 (46 taps) in sum from the `int5b` run (the same source text; the mapping of `pe_eth_rx`, `pe_eth_tx`, `pe_hostif`, `pe_pel` and `pe_spw` came out slightly different), which is in the totals.

All 1,144 delay cells, 192 + 12 multiplexer cells of the 44-tap RTL are in the netlist after a flat synthesis too, with the system Yosys 0.9 and with the Yosys of the flow's container image (0.66, with the ABC script that buffers and sizes): they are instantiated by name with `keep`, and no optimization merged or removed one. The flat synthesis of the container gives 290,887 um2 on `int5b` and 331,252 um2 for the 44-tap RTL; it was not repeated with 46 taps.

Checked on the 44-tap RTL and not again since: `iverilog -Wall` elaborates the test bench with the same warnings as on `int5b` (the inherited time scale of the modules without one). The Yosys runs print the same warnings as on `int5b`. Verilator 5.055 `-Wall` with `PE_DLY_CELLS` adds one warning from `src/pe_dly.v`, the file name not matching its second module.

## Hardening

The final layout of the RTL in `src/` closes timing in all three corners ([evidence](../evidence/physical_v4_9cae4381_20261223)); the first layout with the delay lines to do so was run H4d, at the end of the section. This section is what `src/config.json` sets, what a hardening run has to show, and what the H4 runs showed.

**Keeping the cells.** The chains are library cells instantiated by name, so synthesis has nothing to optimize in them. `RSZ_DONT_TOUCH_RX` marks the delay cells after the first of each chain (`dlyc0` of the later taps, every `dlyc1`) and the nets inside the chains (`dlym` between the two cells of a later tap, every `dlyo`) as "don't touch" for every resizer step (design repair, timing repair after placement, clock tree and routing), so no delay cell is resized or removed and no buffer is inserted inside a chain. The tap multiplexers (`dlyx`), the bypass multiplexers (`dlyb`) and the first cell of each chain are not marked: with them marked the flow stops with RSZ-3006 at global placement (see **Don't-touch** below), so the resizer may change their size. In the layout of `333edc3a` two of the twelve bypass multiplexers became `mux2_2` (the other ten stayed `mux2_1`). Its expression did not yet name the chain nets (`dlym` and `dlyo` were added on 2026-11-26), but no cell was inserted in a chain there either: all 598 pairs of `dlyc0` and `dlyc1` are wired directly.

**Timing.** A line that is on is late on purpose, and the calibration flip-flops sample taps the edge has not reached. Static timing analysis reports both as setup violations. In a flat synthesis of the 44-tap RTL without wires (container Yosys, OpenSTA 2.7.0, clock 20 ns, 4 ns input and output delay, 0.25 ns uncertainty, ideal clock; only the paths of the clock group, since without a buffer tree the reset of this RTL fails recovery in such a run with or without the lines):

| Corner | `int5b` worst slack | With the lines, no exception | With the two exceptions |
|---|---|---|---|
| slow | 4.805 ns | -49.149 ns, 43 endpoints | 4.825 ns, 0 endpoints |
| typical | 5.149 ns | -28.582 ns, 33 endpoints | 5.156 ns, 0 endpoints |
| fast | 5.357 ns | -17.312 ns, 20 endpoints | 5.358 ns, 0 endpoints |

The endpoints are `uio_out[3:0]`, `uio_oe[3:0]`, the six synchronizer flip-flops of P0 to P3 and the calibration flip-flops of the taps past one clock (29 slow, 19 typical, 6 fast). The two exceptions are at the end of `src/pe_dly.sdc`: a false path through input A1 of every bypass multiplexer (every path of a line that is on), and one through the calibration chain. The bypassed path stays constrained; it is one `mux2_1` longer than before: `uio_out[0]`, the falling-edge output of the USB unit, arrives at 10.853 ns instead of 10.598 ns in the slow run (+0.255 ns).

The flow stops on setup violations at the typical corner, so the delay lines need one of two things:

- **Without a user SDC** (the alternative to the user SDC of the next item, which `src/config.json` sets and the official flow ran with; the organisers (Jane Street) confirmed on 2026-11-21 that a user SDC is taken through these two variables): `SETUP_VIOLATION_CORNERS` with the match-nothing entry turns setup violations into warnings in every corner. Costs: the flow no longer stops on a real setup violation, its setup numbers include the delay line endpoints, and its timing repair works on paths it cannot fix. The real slack is then read from the flow's per-endpoint report with the endpoints above left out, or from an OpenSTA run on the final netlist and parasitics with the two exceptions.
- **With a user SDC**: `PNR_SDC_FILE` and `SIGNOFF_SDC_FILE` set to `src/pe_dly.sdc` (the flow's default constraints, unchanged, plus the two exceptions) and `SETUP_VIOLATION_CORNERS` removed. The checker stays as strict as before and the repair steps do not see the delay line paths. This is the cleaner of the two and the only part that needs an SDC; the don't-touch setting and the cell instantiation do not.

To check in a hardening run:

1. The lint step passes with `PE_DLY_CELLS` (without the define it must stop on the simulation model's delays).
2. The resizer steps log 1,188 instances (585 `dlyc0`, 598 `dlyc1`, 5 `sram_clkb`) and 1,170 nets (585 `dlym`, 585 `dlyo`) as matched by `RSZ_DONT_TOUCH_RX` (measured on 2026-11-26 with this expression on a reduced build of the int9 line; the layout of `333edc3a`, with the older expression, logs the same 1,188 instances and no net), and the final netlist has 1,196 `dlygate4sd3_1` in `u_dly` (1,144 with the 44-tap RTL of runs H4 to H4d) with the two cells of each tap still in a row (no buffer between two taps, no cell of another size). In the typical SDF of `333edc3a` one tap is 0.740 to 0.786 ns (12 lines of 46 taps, line means 0.747 to 0.751 ns).
3. With way (a): the list of violating endpoints is the one above and nothing else; the slack of every other endpoint; how long the timing repair steps ran and how many cells they added compared with the last run without the lines. With way (b): no setup violation, and the slack of `uio_out[0]`, `uio_out[1]`, `uo_out[6]`, `uo_out[7]` against the last run (half-clock outputs, the tightest paths of the design; each of the first two has one more cell).
4. Hold at the synchronizers of P0 to P3, max slew and max capacitance inside the chains (the cells cannot be resized there), antenna on the chain nets.
5. Where the placer put the three chains of a pin: the output line and the enable line of one pin should have the same wire lengths tap for tap; their difference is a skew between the two pad bits.
6. The SDF gate-level run of the plan: `dlyr.cal` at the three corners (36 or 37 fast, 25 or 26 typical, about 16 slow by the liberty), and the edge of a pin moving by the corner's tap. The final netlist reads 36 or 37, 24 or 25 and 15 ([below](#sdf-gate-level-run-of-the-final-netlist)); run H4d read 38 or 39, 25 or 26 and 16.

### Runs H4 to H4d

Four hardening runs were made on 2026-11-13 with the RTL as it then was: 44 taps per line and 1,144 delay cells (`src/*.v` of `dbf86bc`). Everything said about the layout and its netlist from here to the end of the section is of that RTL. The 46-tap RTL was hardened later as H5 (above, [Why 46 taps](#calibration)) and, with the Protocol Blocks, as the final layout of the RTL in `src/` ([evidence](../evidence/physical_v4_9cae4381_20261223)); the SDF run of the final netlist is the next section. Their setup is not the one in `src/config.json`. They take the second way above: `src/pe_dly.sdc` as the user SDC for place and route and for signoff, with `SETUP_VIOLATION_CORNERS` removed. These are local runs; the organisers confirmed on 2026-11-21 that a user SDC is taken this way. The metrics, signoff summaries and logs of run H4d are in `evidence/physical_h4d_2401643`; those of the three runs before it are on the author's machine only.

**Don't-touch.** With the expression of `src/config.json` the design repair step stopped with error RSZ-3006: the resizer could not insert a buffer in front of a pin marked don't-touch (a bypass multiplexer, a tap multiplexer, or the first delay cell of a chain, in three attempts). The runs that went through mark only the delay cells after the first of each chain and the nets inside the chains. So the multiplexers and the first cell of each chain are open to the resizer, and point 2 of the list above does not hold as written.

**The first three runs missed setup in the slow corner.** With the repair margins of run H1 the worst slack after routing was -0.351 ns on 10 endpoints, all on register to register paths that start at `u_eth.req` of the Ethernet transmitter; none goes through a delay line. Naming all three corners for the repair steps and a setup margin of 0.5 ns did not close it. The cause was measured on the same netlist: the wire estimate the repair steps work with before routing is 3.06 ns more optimistic on the worst path than the extracted wires after routing, and the hold buffers come on top.

**Run H4d closes it.** Its one change is the setup slack margin of the two repair steps (`PL_RESIZER_SETUP_SLACK_MARGIN`, `GRT_RESIZER_SETUP_SLACK_MARGIN`), 3.5 ns each, so the repair works until the estimate has more margin than its error.

| | slow | typical | fast |
|---|---|---|---|
| Setup worst slack | 0.737 ns | 3.632 ns | 4.311 ns |
| Hold worst slack | 0.538 ns | 0.238 ns | 0.066 ns |
| Setup and hold violations | 0 | 0 | 0 |
| Max slew violations | 6 | 5 | 0 |
| Max capacitance violations | 0 | 0 | 0 |

- **Cells.** The final netlist has 572 `dlyc0` and 572 `dlyc1` cells. Of the 572 `dlyc0` inputs, 559 are driven by the output of the tap before and 13 are the heads of the chains: no buffer stands between two taps. The flow added 3,816 hold buffers elsewhere.
- **Flow.** LVS, routing DRC and antenna report 0. The gate-level `test/test.py` without delays passes 19/19 (every line bypassed). The Tiny Tapeout precheck passes (KLayout DRC with 0 errors, pin, boundary and forbidden layer checks).
- **Slew.** The max slew violations are all on data input pins of the `u_shm` macro (`A_DIN`, limit 0.595 ns, worst 0.821 ns in the slow corner), none inside a chain. The run before the margin change has the same count.
- **Area.** Utilization 62.2 % (58.5 % in H1, without the lines).
- **Point 6** of the list, the SDF gate-level run, is the next section. **Point 5**, where the placer put the chains, was not looked at in the layout; the SDF run gives the electrical result (chain to chain, below).
- **Not looked at:** the slack of the half-clock outputs of point 3.

### SDF gate-level run of the final netlist

The final netlist of the RTL in `src/`, v4 (md5 `4ea9936d`, 46 taps per line), was simulated with the SDF of each of its three signoff corners on 2026-12-23 (`test/run_sdf_gl.sh`, Icarus Verilog 13; logs in [`evidence/sdf_tap_4ea9936d_20261224`](../evidence/sdf_tap_4ea9936d_20261224)). No run reported an SDF error. The same runs on the v2 netlist (`a00336ae`) are in [its record](../evidence/sdf_tap_a00336ae_20261223).

`test/test_dly.py` has two tests that run only with SDF, `test_dly_sdf_output_taps` and `test_dly_sdf_input_taps`. They read `dlyr.cal` eight times, then set every tap from 0 to 46 on the four pins at once and measure, for the bypass and for each tap, the six edges a pin makes against P4 (output bit and enable) and the way from the pin to the output of the bypass multiplexer (input). The expected value of each edge is added up from the SDF itself by `test/dly_sdf.py` (the IOPATH of every cell and the INTERCONNECT of every wire on the path), not taken from the liberty table above. Both tests pass in all three corners.

| Corner | `dlyr.cal`, 8 reads | Output line, rise / fall (ps per tap) | Enable line, rise / fall | Input line, rise / fall | One tap step, smallest to largest | Tap 0 later than the bypass: output and enable / input |
|---|---|---|---|---|---|---|
| fast | 36 or 37 | 504.0 to 526.6 / 514.9 to 541.6 | 506.6 to 532.2 / 517.7 to 546.9 | 511.1 to 513.1 / 521.1 to 526.1 | 479 to 604 ps | 531 to 813 / 371 to 459 ps |
| typical | 24 or 25 | 735.3 to 775.9 / 770.7 to 804.0 | 739.4 to 783.1 / 771.4 to 812.9 | 746.5 to 750.0 / 777.1 to 781.4 | 699 to 914 ps | 800 to 1,263 / 551 to 719 ps |
| slow | 15, all eight | 1,165.3 to 1,229.6 / 1,228.7 to 1,287.6 | 1,170.1 to 1,241.4 / 1,232.9 to 1,300.5 | 1,182.5 to 1,189.0 / 1,243.9 to 1,249.7 | 1,100 to 1,464 ps | 1,320 to 2,043 / 891 to 1,137 ps |

The per-tap columns are the shift from tap 0 to tap 46 divided by 46, smallest to largest over the four pins (`line_table.txt` in the evidence folder, derived from the logs).

- **Monotonic.** Every step from one tap to the next is later: the smallest is 479 ps (fast).
- **Calibration.** `cal` is 36 or 37 (fast), 24 or 25 (typical) and 15 (slow), inside the range of 12 to 45 ([Calibration](#calibration)).
- **Tap 0 is not the bypass.** A line that is on with tap 0 is later than the bypassed path; the difference holds the multiplexer cells and also the different wires and buffers of the two paths. In the slow corner it is above 2 ns on one kind of enable line (rising, up to 2,043 ps).
- **USB fine edges.** With the same netlist and SDF, the fine-edge test of the USB firmware on the Protocol Block ([usb_fs.md](usb_fs.md#fine-edges-with-the-delay-lines-branch-int5-part-d2)) passes in the fast and typical corners and fails in the slow corner on the test's own bound of 1.0 ns (consecutive 1.220 ns, paired 1.040 ns, [evidence](../evidence/sdf_tap_4ea9936d_20261224); v2: 1.288 and 1.138 ns). In the slow corner a tap of the output lines is 1.17 to 1.29 ns on average ([`line_table.txt`](../evidence/sdf_tap_4ea9936d_20261224/line_table.txt)), longer than the bound; with `cal` 15 the firmware sets 3 and 5 taps for the 3.33 and 6.67 ns transitions ((2 cal + 7) / 12 and (2 cal + 4) / 6, rounded down), whose rounding errors fall in opposite directions on neighbouring edges, which gives the 1.220 and 1.040 ns above. The cause is the tap resolution with the firmware's choice of taps, not the RTL logic: the slow-corner taps of this layout make `cal` 15, where the rule's count for 6.67 ns is 5 taps rather than 6; the bound and the result are not changed.

Not in this run: a register write while an edge is inside a chain, a pulse of a multiplexer on a select change (the tests write the registers while the pins are still), and any timing check of a cell (Icarus Verilog does not evaluate them).

### Gate-level equivalence

The final netlist (`4ea9936d`) is proved sequentially equivalent to the RTL in `src/`: 6,319 s by default, 6,204 s with its 1,196 delay cells cut out (`CUT_DLY=1`), and a copy with two taps of one line swapped is not equivalent (trace in frame 83) ([evidence](../evidence/gl_equiv_4ea9936d_20261223); v2's `a00336ae`: 2,246 and 2,680 s, [record](../evidence/gl_equiv_a00336ae_20261222)). The method was first run on the H4d netlist (44 taps), with the results below (`formal/run_equiv_gl.sh`, 2026-11-14, logs in `formal/logs/equiv_gl_20261114/`; method and tables in [verification.md, section 5](verification.md#5-gate-level-sequential-equivalence) and `formal/README.md`):

- **Default method: PROVED, 315 s.** The RTL's taps are wires and the netlist's delay cells are buffers from the liberty. The calibration value is then 44 on both sides, out of range, so every line stays bypassed: the proof covers the bypassed chip and the line registers (which `dlyr` reads back) and says nothing about the tap multiplexers or the wiring from the tap registers to them.
- **`CUT_DLY=1`: PROVED, 335 s.** The RTL is read with `PE_DLY_CELLS`, and the 1,144 delay cells are cut out of both sides like the SRAM macros: their 1,144 input pins are compared and their outputs are 1,144 free inputs shared by the two sides. The calibration value and every tap can then take any value, the lines switch on, and the proof holds for any delay of the chains. The 3,816 hold buffers of the same cell type stay buffers.
- **Control.** A copy of the netlist with inputs A1 and A2 of the first tap multiplexer of P0's output line swapped (taps 1 and 2 exchanged) is PROVED by the default method (295 s), which cannot see it, and is NOT EQUIVALENT with `CUT_DLY=1` (a trace in frame 83, 615 s).
- The netlist's `u_dly` has 572 + 572 delay cells, all 559 tap-to-tap connections without a buffer, 192 `mux4_1` and 12 bypass multiplexers, two of which the flow resized to `mux2_2`.

The proof is about logic, not delay: that a tap delays by the right amount is the SDF run above. The list above is of the H4d netlist (44 taps, `src/` of `bea5db6`); the final netlist's numbers are in the paragraph before it.

The organisers (Jane Street) answered on 2026-11-21 that a user SDC is set by `PNR_SDC_FILE` and `SIGNOFF_SDC_FILE` and "replaces the default constraints completely, so it has to define the clocks and I/O constraints itself", and that "it only covers your block, not timing through the chip's mux and pads". `src/pe_dly.sdc` holds the default SDC of LibreLane 3.1.0.dev4 (`scripts/base.sdc`, the one the Tiny Tapeout flow uses when there is no user SDC) line for line, and adds a hold uncertainty of 0.10 ns (the default is 0.25 ns) and the two false paths; `src/pe_dly_pnr.sdc` adds a hold uncertainty of 0.20 ns on the SRAM clock pins (0.30 ns on those of the capture memory) for place and route. Three comments in `src/` predate both the switch to the user SDC (`b620162`) and that answer: item (b) of the note in `src/config.json` ("if Tiny Tapeout accepts one") and lines 3 to 5 of `src/pe_dly.sdc` and `src/pe_dly_pnr.sdc` ("Not used by src/config.json as it stands"); `src/` is frozen, so they stay as they are.

## Limits, and what only silicon shows

- The tap is not a constant: 0.54 to 1.19 ns across the corners by the liberty, 0.51 to 1.25 ns on the input lines and 0.50 to 1.30 ns on the output and enable lines with the delays of the final netlist of v4. `cal` gives the scale, to one tap.
- Rising and falling edges take different times through a delay cell (the two ends of each range in the table), so a pulse changes its width slightly in a long chain; tap by tap the two cells of a tap do not cancel it.
- The output line and the enable line of a pin are separate chains. Their mismatch (local variation, placement) is a skew between the output bit and the enable at the pad; the pad rule keeps the two changes a clock apart, so a skew far below a clock does not make a pulse.
- The lines of different pins do not match either, and Tiny Tapeout's multiplexer and the pads add their own pin-to-pin differences, which the chip cannot measure.
- The calibration chain is one more chain: it tells the taps per clock of itself, close to but not the same as each line's.
- The fine USB edges: a rule that picks the taps from `cal` alone cannot hold the fine-edge test's bound of 1.0 ns in the slow corner. Each edge's rounding error can be up to half a tap (0.58 to 0.64 ns on the output lines in the slow corner of v4, half the mean tap of [`line_table.txt`](../evidence/sdf_tap_4ea9936d_20261224/line_table.txt)); when two neighbouring edges err by that much in opposite directions, the error between them is about one tap, 1.17 to 1.29 ns, above 1.0 ns. No rule that picks the taps from `cal` alone avoids this: over `cal` 12 to 45 and the output-line to calibration-chain tap ratios 0.911 to 1.042 of the v4 taps, the best integer tap pair of each `cal` still allows 0.992 to 1.684 ns, at or below 1.0 ns only for `cal` 40, 43 and 44 ([evidence](../evidence/fw_tap_rule_4ea9936d_20261224); v2: 1.186 to 1.765 ns, [record](../evidence/fw_tap_rule_a00336ae_20261223)). The test's bound of 1.0 ns is therefore a known limit of this design, set by the tap resolution and not by a fault of the layout; the USB limits TDJ1 and TDJ2 are met. ([usb_fs.md](usb_fs.md#8-limits))
- A sample of a tap in transition can be metastable; two flip-flop stages and the "first tap that differs" rule make a wrong `cal` unlikely and off by one tap, not excluded.
- Supply noise and temperature move the delay while a line is in use. A firmware that depends on a trained tap reads `dlyr.cal` again from time to time and follows it or trains again when it has moved ([Training firmware](#training-firmware)). The proportion follows the calibration chain only: how the other device, the board and the pads move with the same temperature is not in it.
- Known limit of `333edc3a` (int8_su) and of the Protocol Block RTL before the CDC fix of 2026-11-26: the still detector of the chip's own switch compares the first synchronizer stage of each input pin (in_m) with the second, so a metastable first-stage value reaches the decision logic and the bypass select flip-flop (`on_q`) through logic; a wrong decision can switch the line while an edge is in the chain and cut a pulse. It matters only when `cal` crosses the range limit while the pin is changing.
- Writing a register while an edge is in the chain can make a pulse (rule above); nothing in the chip prevents it. Whether the multiplexer cells pulse on a select change between equal inputs is a property of the cells that neither the simulation nor static timing shows.
- The RTL simulation model has none of these effects. The final netlist of v4 (46 taps) was simulated with its SDF in three corners ([SDF gate-level run](#sdf-gate-level-run-of-the-final-netlist)), which gives the taps of that layout and the rise and fall difference; local variation, supply noise and the multiplexer pulse are not in an SDF. Silicon has not been seen. The training firmware was run against the RTL model only: its error maps have sharp edges because the model has no jitter but the one the test adds, and on silicon the 4 bytes per tap of the default setting may be too few to see a marginal tap.

## Differences from the plan

| Plan | Built | Why |
|---|---|---|
| The calibration flip-flop toggles in every clock and the taps are sampled in every clock | One edge in 64 clocks | In the slow corner the chain is 2.7 clocks long, so with a toggle per clock several edges are in it at once; one edge at a time gives a plain thermometer code. It also keeps 92 delay cells from toggling at 25 MHz for nothing, and in simulation the every-clock chain made `test.py` take 151 s instead of 49 s (52 s now) |
| One sampling stage | Two stages before the count; `cal` and the range flag are registers | The tap being passed can be metastable, and the range flag switches all twelve bypass multiplexers |
| The bypass select is the register bit and the range check | A flip-flop per register (`on_q`): off one clock after the write or a soft reset; on, and following the range, only once the line's input has been still for three clocks | The select of a bypass multiplexer comes straight from a flip-flop: no decode glitch can reach a pin |
| Tap multiplexer left to synthesis, bypass multiplexer by hand | Both from instantiated cells | A tap multiplexer made of `mux4_1` cells cannot pass a change of an input that is not selected; logic that synthesis restructures can |
| 40 taps, 44 recommended | 46 (44 until `9f0336f`) | Fast corner: the limit of 45 is 8 taps above the 36 or 37 taps per clock of the final netlist ([Calibration](#calibration)) |
| Chains excluded from timing by a user SDC | Don't-touch by `RSZ_DONT_TOUCH_RX`; timing without a user SDC by `SETUP_VIOLATION_CORNERS`, with one by `src/pe_dly.sdc` | A user SDC is accepted (the organisers, 2026-11-21); it must define the clock and I/O constraints itself, which `src/pe_dly.sdc` does by holding LibreLane's default constraints unchanged |
| Training routine with the error map in the extended area (`stx`, `0x100` + tap) and the eye width at `0x1FF` (part D3) | Map at `0xA0` + tap and a record per line at `0x10` and `0x18` in the data memory; report through the host FIFO | `DATA_R` reaches the data memory, not the extended area, and the map of at most 46 bytes fits in it |
| A sample per repeat, M repeats per tap | M pattern bytes per tap, a wrong byte counts once | One bit routine for the training and the transfers; a byte compare is one instruction |
| Train again when `dlyr.cal` differs by more than one tap, at a fixed interval, or when receive errors pass a threshold | Before every transfer: 2 taps or more moves the tap in proportion, 6 or more from the training asks the host for a new training, out of range clears the registers. No interval, no error threshold | The proportion keeps the delay in nanoseconds without the other device having to send the pattern again; a new training needs the host to put the other device in pattern mode, so the firmware asks instead of starting one; the host sees the data errors and can send the command itself |
| Output side: host-assisted, the host passes pass or fail | The host passes the receiver's count of wrong bytes per tap | The same map and choice as for the input line |
| `test_device` skew tests get a tap knob (part D3) | Not done | `test/test_device.py` is unchanged; the tap knob is in `test_dly_train` on the firmware's own link |
| Skew training against a device that delays its data by 0 to 18 ns | A device whose data is valid for 12 ns, its window placed 0.3 to 18.3 ns before the sampling instant | A bit that stays valid for a whole bit time has no eye narrower than the one-clock range of a line; the window gives the routine two edges to find |
