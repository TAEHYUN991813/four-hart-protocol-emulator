# JTAG TAP target

| File | Role | Words |
|---|---|---|
| `firmware/jtag_tap.pe` | JTAG TAP target: the chip is the device a JTAG host scans. 16-state TAP controller, 4-bit instruction register, IDCODE (32 bits from the data memory), BYPASS, and an 8-bit USER register that captures the general inputs and updates the general outputs. One hart. | 268 of 512 |
| `firmware/jtag.pe` + `firmware/jtag_tap.pe` | One-chip loopback: the two files one after the other. `jtag_tap.pe` starts with the label `hart1`, so hart 0 runs the general JTAG adapter and hart 1 the TAP, on the same four pins. | 349 of 512 (hart 1 starts at word 81) |

Word counts are from `tools/peasm.py`. This protocol was not part of the design when the RTL was written. It uses only existing instructions (`waitp`, `shin`/`shin.lsb`, `shout.lsb`, `rel`, `gpi`/`gpo`, `ld`/`st`, `call`/`ret`); the RTL is unchanged. `jtag.pe` is not changed, and no separate loopback file is kept: `cat firmware/jtag.pe firmware/jtag_tap.pe` is the image (the test assembles the two texts the same way). Checked in simulation only, not on a board.

## Source

IEEE Std 1149.1 itself was not available (it is sold by IEEE). The firmware and the test models follow two Texas Instruments documents that describe it and state that they follow IEEE Std 1149.1-1990:

- [P] "IEEE Std 1149.1 (JTAG) Testability Primer", SSYA002C, 1997, chapter 3.
- [S] SN54BCT8244A / SN74BCT8244A data sheet, SCBS042E (revised July 1996), "state diagram description", "register overview" and "bypass register".

| Spec item | Source | Firmware |
|---|---|---|
| 16 states, the next state from TMS at the rising edge of TCK | [P] Figure 3-3; [S] state diagram description | one block of code per state: wait for TCK low, wait for TCK high, sample TMS, branch |
| TMS and TDI are sampled on the rising edge of TCK, TDO changes on the falling edge | [P] Test Access Port and Operation; [S] TCK terminal | `shin` right after `waitp TCK,1`; `shout.lsb` / `rel` right after `waitp TCK,0` |
| Test-Logic-Reset in at most five TCKs with TMS high, from any state | [P] Figure 3-3 text; [S] Test-Logic-Reset | every state goes toward Test-Logic-Reset on TMS 1 |
| Powers up in Test-Logic-Reset; there the IR selects IDCODE (or BYPASS) | [S] Test-Logic-Reset; [P] IDCODE instruction ("immediately available ... after the TAP has been reset") | starts in `tlr`; leaving it enters the IDCODE blocks |
| Capture-xR loads on the rising edge that leaves it; Shift-xR shifts on every rising edge in it, the last one on the edge that leaves it | [S] Capture-DR, Shift-DR, Capture-IR, Shift-IR | capture code after the sampling in Capture-xR; the shift after each rising edge in the shift loops |
| TDO becomes active on the first falling edge in Shift-xR with the register's LSB, and high impedance on the first falling edge in Exit1-xR | [S] Shift-DR, Exit1-DR, Shift-IR, Exit1-IR | `shout.lsb` in the shift loops, `rel TDO` in Exit1 |
| Exit1, Pause, Exit2: back to Shift-xR without a new capture | [S] Exit1-DR, Exit2-DR, Pause-DR | Exit1 is entered with `call` from the shift loop; `ret` from Exit2 resumes the shift where it stopped |
| Update-xR acts on the falling edge after it is entered | [S] Update-DR, Update-IR | USER to gpo; the new instruction picks the next blocks |
| IR at least 2 bits, captures a value whose two LSBs are 01 | [P] Instruction Register | 4 bits, captures 0001 |
| BYPASS is all ones and selects a one-bit register | [P] BYPASS; [S] bypass register ("captures a logic 0") | captures 0; also selected by every unused code |
| IDCODE register: 32 bits, version 31..28, part 27..12, manufacturer 11..1, bit 0 = 1 | [P] Figure 3-8 | from the data memory; bit 0 is set to 1 at start |

Not implemented: the boundary-scan register and the SAMPLE/PRELOAD and EXTEST instructions, which 1149.1 requires ([P] "three are required"), TRST, and the other optional instructions. The firmware is a TAP with its registers, not a compliant 1149.1 device. That unused codes select BYPASS is a choice made here; the rule for unused codes was not checked in the sources ([S]'s device also defaults the codes it does not support to BYPASS).

## Pins

| Pin | Use |
|---|---|
| `uio[0]` (P0) | TCK, input |
| `uio[1]` (P1) | TMS, input |
| `uio[2]` (P2) | TDI, input |
| `uio[3]` (P3) | TDO, driven from the first falling edge of TCK in Shift-IR / Shift-DR to the first falling edge in Exit1-IR / Exit1-DR, released otherwise. Needs a pull-up |

These are the pin numbers of `jtag.pe`, so one cable fits both. They are `.equ` values (`TAP_TCK`, `TAP_TMS`, `TAP_TDI`, `TAP_TDO`), not run-time settings.

### Two harts on one chip

`pin_out` and `pin_oe` in `src/pe_core.v` are one register each, shared by the two harts, but `low`, `high`, `rel`, `shout` change only the bit of the pin they name, in the cycle of the hart that runs them (the harts own alternate cycles, so neither works on a stale copy). Two harts disturb each other only on a pin both of them write (`docs/lin.md` "Pins", `docs/ps2.md`). In the loopback each pin has one writer: `jtag.pe` on hart 0 writes P0, P1 and P2 and only reads P3; `jtag_tap.pe` on hart 1 writes only P3 and reads P0 to P2 through the pad. So the same four pins work with no wire outside the chip, which `test_tap_loopback` shows. Neither firmware uses `wrp` or `woe`, which would rewrite all eight bits.

Review B asked for the target's pins to move. The reason given there is the FPGA board, not the harts: the board's peer (`fpga/common/pe_peer.v`) always drives P1 (its UART TX) and drives P4 while P5 is low. A board run must therefore keep TMS off P1 for both firmwares. That needs no new file: the assembler's `defines` override the `.equ` values, and `assemble(jtag.pe + jtag_tap.pe, {"TMS": 5, "TAP_TMS": 5})` gives TCK P0, TMS P5, TDI P2, TDO P3 (the pins review B named); `test_tap_loopback` runs that image too. Not run on the board.

## Instructions and registers

| IR (4 bits) | Register | Length | Capture-DR | Update-DR |
|---|---|---|---|---|
| `0001` IDCODE | device identification | 32 | the four bytes at data memory `0x10` to `0x13`, LSB first, bit 0 set to 1 | nothing |
| `0010` USER | user register | 8 | `{0, 0, 0, gpi}`: bits 4..0 are `ui[7:3]` | bits 5..0 to gpo (`uo[7:2]`); held until the next update or a soft reset |
| `1111` and every other code | BYPASS | 1 | 0 | nothing |

Capture-IR loads `0001`. Test-Logic-Reset selects IDCODE.

Data memory (host `DATA_W` before the run):

| Address | Use |
|---|---|
| `0x10` to `0x13` | IDCODE, byte 0 (bits 7..0) first. The firmware sets bit 0 of `0x10` at start, so `0x00000000` reads as `0x00000001` |

`jtag.pe` uses `0x00` to `0x02`, so the loopback image needs no other layout.

## How it works

Each TAP state is a block of code: `waitp TCK,0` and the state's falling-edge action, `waitp TCK,1`, `shin.lsb r4,TMS` (Z = 1 when TMS is 0), a branch to the next state's block. The data-register states (Run-Test/Idle to Update-DR) exist three times, once for each register, so the current instruction is held by the program counter: Update-IR compares the new IR once and jumps into one of the three copies, and no other state decodes it.

- USER (8 bits) is one register, r0. After each falling edge `shout.lsb r0,TDO` puts out bit 0 and rotates r0 right; after the rising edge `shl r0` undoes the rotate and `shin.lsb r0,TDI` shifts right with TDI into bit 7.
- IDCODE (32 bits) is r0 to r3, one shift loop per byte with a bit count, so the bytes never move; after 32 bits the loop is back at r0, which now holds the first 8 TDI bits. The register is loaded in Select-DR-Scan: its value is a constant, so this is the same as loading it at the capture edge.
- BYPASS (1 bit) is bit 0 of r0: `shout.lsb` rotates right and `shin` shifts left with TDI into bit 0, so only bit 0 changes.
- IR (4 bits): `shin.lsb r6,TDI` keeps the register in bits 7..4 of r6, for the compare in Update-IR. TDO comes from four one-bit cells, bit 0 of r0, r1, r2, r3, used in turn by four copies of the shift block: each cell puts out its bit and takes TDI in its place, so it is read four shifts after it was written.
- Exit1-xR is entered with `call` from the shift loop. Exit2-xR returns with `ret` when TMS is 0, so the shift goes on where it stopped (bit and byte); Update-xR is a plain jump. These blocks call nothing (the hart has one call level).

The longest code between two rising edges of TCK is 9 instructions (a Shift-IR or IDCODE byte step that exits to Exit1-xR): that and the two input synchronizer flip-flops set the speed below.

## Timing (measured)

Measured by the test's bus monitor. The host model's TCK has a 50 % duty; TMS and TDI change with the falling edge and TDO is sampled at the rising edge with no setup margin, so "lead" below is the margin a real host's setup time must fit in.

Two runs on 2026-11-11 (the second with more periods; each period uses its own random data, so the two runs place the critical cycles at different phases):

| TCK period | Result | TDO change after the falling edge (latest) | TDO valid before the rising edge (least) |
|---|---|---|---|
| 1000 ns to 560 ns (1 to 1.79 MHz) | pass, both runs | 120 ns | 380 ns at 1000 ns, 160 ns at 560 ns |
| 520 ns to 415 ns | pass, both runs (430 and 415 ns in the second only) | 120 to 190 ns | 120 ns at 520 ns, 18 ns at 415 ns |
| **410 ns (2.44 MHz)** | **pass, both runs** | 190 ns | 15 ns |
| 405 ns | pass (second run only) | 195 ns | 8 ns |
| 400 ns | fail, both runs: Exit1-DR releases TDO after the rising edge | | |
| 390 ns, 380 ns | fail in the first run, pass in the second | | |
| 370 ns to 280 ns | fail, both runs (TDO late, bits lost) | | |

**Fastest TCK that passes: 410 ns, 2.44 MHz** (every period from 1000 ns down to 410 ns passed in both runs; periods that are not a whole number of 40 ns ticks sweep the phase between TCK and the core clock). Below that the result depends on where the critical cycles fall against the core clock. TCK may stop low for any time (the Pause scans and the host model's gaps between operations).

With the `jtag.pe` host on the same chip (its TDO sample is one tick before its own TCK rise, `docs/jtag.md`), the loopback passes at HALF 10 (default, 1.25 MHz), 8, 7 and 6 (**2.08 MHz**) with hart 0's late flag clear, and fails at HALF 5 (2.5 MHz) and 4 (the IDCODE comes back wrong), the same in both runs: the two harts share one clock, so the phase is fixed. A loopback must set `jtag.pe`'s HALF (data memory `0x00`/`0x01`) to 6 or more. With TMS on P5 instead of P1 (both firmwares, by `defines`) HALF 10 passes too.

## Words

| Part | Words |
|---|---|
| Start: release TDO, IDCODE bit 0 | 5 |
| Test-Logic-Reset | 4 |
| IDCODE: Run-Test/Idle, Select-DR-Scan (loads r0..r3), Capture-DR | 17 |
| IDCODE: Shift-DR, one loop per byte | 56 |
| IDCODE: Exit1-DR, Pause-DR, Exit2-DR, Update-DR | 19 |
| USER: all DR states | 43 |
| BYPASS: all DR states | 41 |
| Select-IR-Scan, Capture-IR | 15 |
| Shift-IR, four cells | 36 |
| Exit1-IR, Pause-IR, Exit2-IR | 15 |
| Update-IR: compare and enter the instruction's blocks | 17 |
| Total | 268 |

The DR states once per instruction, the IDCODE loop per byte and the four IR cells cost words; they keep every path between two rising edges of TCK at 9 instructions or fewer.

## Tests

`test/test_jtag_tap.py` (cocotb). The host model and the reference TAP are written from [P] and [S] (see the module docstring), not from the firmware: the host drives TMS and TDI with the falling edge, samples TDO at the rising edge and parks TCK low; the reference TAP follows Figure 3-3 and the register rules. A monitor on the pins runs the reference at every TCK edge and records an error when TDO is driven outside Shift-xR, differs from the reference, or changes (level or enable) while TCK is high. Only the host interface (instruction codes, the IDCODE address, the USER capture and update pins, the capture value beyond its two LSBs) is taken from this document. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_jtag_tap

Run of the whole module on 2026-11-11 (final files): **TESTS=6 PASS=6 FAIL=0**, 19.9 ms of simulated time, 178 s of wall time on the loaded server (183 s with the build). `COCOTB_TEST_FILTER` runs one test.

| Test | What | Result (2026-11-11) | Simulated / wall |
|---|---|---|---|
| `test_tap_reset_and_idcode` | Five IDCODE values from the data memory (0x4BA00477, 0x13631093, 0, 0xFFFFFFFE, 0x80000001): a DR scan straight after power-up (Test-Logic-Reset, one TMS 0), then after five TMS 1; 40-bit scans; a second capture | PASS: each value read back, 0 as 0x00000001 and 0xFFFFFFFE as 0xFFFFFFFF; after 32 bits the TDI bits; the register captured again; 630 TCK cycles, 0 monitor errors | 2.1 ms / 16 s |
| `test_tap_registers` | IR capture; IR scans of 4, 5, 8, 13 bits; USER with 8 gpi values and scans of 1 to 20 bits; Capture-IR -> Exit1-IR -> Update-IR; BYPASS for 1111, 0000, 0011, 0110, 1000, 1110 with 1, 2, 9 bits; IDCODE again | PASS: capture 0001 (LSBs 01); the IR is a 4-bit shift register (capture, then the first TDI bits) and takes the last 4 bits; USER captures gpi, puts TDI out 8 bits later and updates gpo; the unshifted IR loads 0001 (IDCODE); BYPASS gives 0 then TDI one bit late; gpo kept; 505 TCK cycles, 0 monitor errors | 1.8 ms / 15 s |
| `test_tap_pause` | IDCODE, USER, BYPASS and IR scans split through Exit1, Pause (2 cycles), Exit2 back to Shift at 21 places (every IR bit position, IDCODE byte boundaries); Capture -> Exit1 -> Pause -> Exit2 -> Shift; Exit2 -> Update | PASS: every split scan equals the unsplit one; 558 TCK cycles, 0 monitor errors | 1.9 ms / 16 s |
| `test_tap_reset_from_every_state` | Each of the 16 states reached from Run-Test/Idle with USER, then with BYPASS selected; five TMS 1; Run-Test/Idle; DR scan | PASS: IDCODE after all 32 | 2.8 ms / 24 s |
| `test_tap_tck_speed` | The workload (reset, IDCODE, IR, USER with gpo, 20-bit USER, BYPASS, 40-bit IDCODE) at 25 periods from 1000 to 280 ns, a slow reset between | PASS (asserts 410 ns and slower pass): table above | 3.3 ms / 31 s |
| `test_tap_loopback` | `jtag.pe` + `jtag_tap.pe`, 349 words: reset, IDCODE, IR USER, 24-bit USER with gpo, BYPASS 17 bits, IDCODE 40 bits, at HALF 10, 8, 7, 6, 5, 4; then with TMS on P5 | PASS: HALF 10 to 6 right with 0 monitor errors and hart 0's late flag clear; HALF 5 and 4 fail; P5 at HALF 10 right | 8.0 ms / 76 s |

`test/test.py` and `test/test_jtag.py` were not run again: no file they use was changed.

## Controls

Each change was made in a copy of `jtag_tap.pe` outside `firmware/` (generated by string replacement into the run directory) and run with `TAP_FW` pointing at it, 2026-11-11. All five fail:

| Change | Test | Caught by |
|---|---|---|
| `t1` BYPASS: `shout.lsb` moved after `waitp TCK,1` (TDO changes on the rising edge) | `test_tap_registers` | a 1-bit BYPASS scan gives 1: TDO is not yet driven at the first rising edge (pulled high) |
| `t2` BYPASS captures 1 | `test_tap_registers` | the 1-bit BYPASS scan gives 1, not 0 |
| `t3` Capture-IR loads 0000 | `test_tap_registers` | IR capture LSBs `00`, not `01` |
| `t4` Select-IR-Scan with TMS 1 goes to Run-Test/Idle instead of Test-Logic-Reset | `test_tap_reset_from_every_state` | after five TMS 1 the TAP is not in step: the IDCODE scan reads 0xFFFFFFFF (TDO not driven) |
| `t5` Test-Logic-Reset leaves with BYPASS selected | `test_tap_reset_and_idcode` | IDCODE bit 0 reads 0 after power-up |

## 2026-12-27: a debugger that is not ours

The submitted RTL in an FPGA (bit `c16c4d8b`, 50 MHz) ran `jtag_tap.pe` with the pin numbers of TMS and TDO exchanged, because the chip can drive only two wires of this bench. The debugger was not ours. ARM's CMSIS-DAP firmware 2.1.2 ran unchanged on an STM32G474 and made every edge on the wires; OpenOCD, also unchanged, ran on the PC. The rows, their amounts and the rules had a time stamp before the run ([record](../evidence/board_dap_c16c4d8b_20261227/README.md)).

| Program of the chip | TCK in a run of bits, kHz | Average with the pauses, kHz | Connections of OpenOCD right | Scans by ARM's code alone | Commands answered right |
|---|---|---|---|---|---|
| TMS and TDO exchanged | 452 | 418 | 20 of 20 | 20,017 | 1,808 of 1,808 |
| TMS and TDO exchanged | 825 | 718 | 20 of 20 | 20,019 | 1,800 of 1,800 |
| TMS and TDO exchanged | 1,137 | 944 | 20 of 20 | 20,020 | 1,747 of 1,747 |

- A connection is a new start of OpenOCD. It finds one device in the chain, checks IDCODE and the capture value of the instruction register, sends 60 random bits through BYPASS, and exchanges two values with USER.
- The scans of ARM's code alone are random: all three registers, random lengths, pauses inside a scan, unknown instruction codes, resets.
- USER both ways: 300 of 300 exchanges right. A value scanned in came out at the chip's pins, and the value on its input pins came back in the next scan. Bit 4 is not compared, because that input is TCK here.
- 2 of 2 planted mistakes were noticed by OpenOCD: a wrong bit in the IDCODE, and a wrong capture value.
- CMSIS-DAP has a command of its own for the IDCODE. It sends the instruction code of ARM's debug ports, `1110`, which is BYPASS here; so the IDCODE was read by a plain scan.
- In a development run before the registration JTAG failed at 1.70 MHz: on this bench a 1 from the chip rises too slowly for that clock ([the count, bit by bit](../evidence/board_dap_c16c4d8b_20261227/README.md#what-ran-on-the-board-before)). So we claim nothing above 1.14 MHz.

## 2026-12-27: the chip finds when the host reads TDO

`jtag_tap_find.pe` is `jtag_tap.pe` with a search and with loops that can change TDO before the falling edge of TCK. A host cannot see when TDO changes, as long as each bit is there when it reads it. At 1.70 MHz OpenOCD with ARM's probe firmware, both unchanged, had 0 of 100 starts right with the ordinary program and 100 of 100 after the search. [Picture and tables](board/README.md#a-debugger-that-fails-and-works-after-the-chip-has-searched), [evidence](../evidence/board_dapjfind_c16c4d8b_20261227/summary.md), [program](../evidence/board_dapjfind_c16c4d8b_20261227/tools/jtag_search/jtag_tap_find.pe).

With this setting the chip is not a device by the rule of IEEE 1149.1 for TDO. In a chain with other devices use the ordinary program. The program with the search is also slower: with the ordinary timing it passes the speed test of `test/test_jtag_tap.py` up to 1.25 MHz, and the ordinary program passes it up to 2.44 MHz.

## Limits

- Not a compliant 1149.1 device: no boundary-scan register, SAMPLE/PRELOAD or EXTEST, no TRST (above).
- TCK at most 2.44 MHz against the host model (410 ns; faster periods depend on phase), 2.08 MHz against `jtag.pe` on the same chip (measured above). The firmware polls TCK; there is no RTCK output to tell a host to wait. The host must also allow for TDO changing up to 190 ns after the falling edge at that speed (120 ns at 1.79 MHz and slower).
- IDCODE and the IR codes are fixed per image (IDCODE from the data memory, codes from `.equ`); the IR capture value is `0001`.
- USER captures 5 input bits and updates 6 output bits; bits 7..5 of the capture are 0 and bits 7..6 of an update are dropped.
- The data memory is read only at start (`DATA_W` writes only while both harts are stopped anyway).
- Not tested: SVF, a chain with other devices on a board, and gate-level simulation.
