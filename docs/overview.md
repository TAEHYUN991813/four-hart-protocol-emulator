# Four-Hart Protocol Emulator: the full description

This page explains the whole chip: how it works, how it was checked, and what it met on the bench. \
Shorter: the [README](../README.md), and [one page for judges](submission.md).

| You want to know | Read |
|---|---|
| What problem does it solve, and how? | [1 The problem and the approach](#1-the-problem-and-the-approach) |
| What is in the chip, and what do its pins do? | [2 The chip at a glance](#2-the-chip-at-a-glance), [3 Pins](#3-pins) |
| Why is its timing exact? | [4 How it runs](#4-how-it-runs-four-harts-on-alternating-clocks), [why the timing is exact](#why-the-timing-is-exact) |
| What does a program look like? | [5 The instruction set](#5-the-instruction-set), [6 From source to waveform](#6-from-source-to-waveform) |
| What can several harts do together? | [7 Harts working together](#7-harts-working-together) |
| How does it find the moment at which the other side reads? | [8 Measuring the other side](#8-measuring-the-other-side) |
| Which protocols does it run, and who chose them? | [9 Protocols](#9-protocols) |
| How was it checked? | [10 Verification](#10-verification) |
| Does it fit, and how fast is it? | [11 Physical implementation](#11-physical-implementation) |
| What does a user have to keep to? | [12 Conditions of use](#12-conditions-of-use) |
| What did it do with real devices? | [Board runs, with figures](board/README.md), and [section 8](#8-measuring-the-other-side) |
| How do I run it myself? | [13 Repository and how to run it](#13-repository-and-how-to-run-it) |

The [words used on this page](#words-used-on-this-page) are explained below.

## In short

**A chip that speaks bus protocols from firmware: four small processors (two cores of two hardware threads) whose instructions are pin operations timed to the clock, with program memories that are loaded over SPI after the chip is made.**

**What is its own: the chip can sit in a device's place and measure the host.** \
A predictive launcher learns the host's clock and places the chip's reply edge before, on or after the host's clock edge, to one clock (20 ns). \
Stepping that offset finds both ends of the window in which its reply may change and still be read right from the device side. \
The launcher keeps the program for this short: on the board, in 5,000 sealed trials each, a program without it found the window as well, but it needs two harts and 751 words instead of one hart and 274 ([comparison](#with-and-without-the-launcher)).

<img src="site/assets/hero_en.png" width="667" alt="Seven tries, one below the other, under the host's clock. In each try the chip changes its reply from bit 1 to bit 2 one step later. Two red lines mark the moments when the host reads bit 1 and bit 2. The first try changes before the first line and the last one after the second line: both are read wrong. The five changes between the lines are read right.">

*The chip takes the place of an SPI device and moves its reply in steps of 20 ns. \
The host sends back what it read; where the reads turn wrong is where the host reads the line.*

How far this is shown, on the submitted RTL in an FPGA:

- **Against a host that hides its timing.** An STM32G474 running our own firmware drew the length of its bit and the moment of its read at random and sealed them before each search. \
  In 10,000 searches both ends were within 50 ns of where the sealed numbers put them in all 9,388 cases with a true seal, and the chip's answer did not fit in any of the 612 cases in which the host had sealed false numbers on purpose. \
  Two fixed delays had been measured before, in 64 open trials ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)). \
  The search then ran for eight hours, 47,522 times, without a wrong answer ([evidence](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225)).
- **Against controllers that are not ours.** The SPI and I2C controllers that AMD built into the Zynq device around the FPGA as fixed circuits, run by AMD's drivers. \
  The chip found the ends of each controller's own sweep within one clock, on I2C at 72 clock speeds from 101 to 379 kHz with 100 searches each ([SPI](../evidence/board_ps_spi_v2_27f8cb46_20261225), [I2C](../evidence/board_i2c_window_27f8cb46_20261225)). \
  Over wires it also found the other window of an STM32G474's I2C controller: 2,880 searches at 72 settings from 115 to 355 kHz, all within two clocks and all but 17 within one ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)).
- **On CAN, with no help from the other side.** The chip moves only the acknowledge bit that every receiver sends. \
  From that it found when the built-in CAN controller of the same device reads, at 72 settings from 103 to 335 kbit/s ([evidence](../evidence/board_can_sp_27f8cb46_20261225)).

In the runs against the Zynq's own controllers no wire leaves the device. \
[Section 8](#8-measuring-the-other-side) describes each run, the calibrated delay lines that go below one clock, and what is and is not new in all this.

An entry for the Jane Street Protocol Emulator ASIC Competition, built for Tiny Tapeout on IHP sg13cmos5l (8x4 tiles, 50 MHz, top module `tt_um_taehyun9999_protocol_emulator`). \
**A one-page summary for judges, with every claim, its evidence and the commands to recheck it, is [docs/submission.md](submission.md).**

- **What it is.** \
  Two barrel CPUs, each with two hardware threads (called *harts*), drive eight protocol pins. \
  One instruction drives a pin, shifts a bit, or waits for a level or for an exact time. \
  Each of the four harts runs one instruction every 40 ns whatever the others do, unless the host or the Protocol Block takes its shared SRAM port at that edge: then the hart waits one tick and a sticky `steal` flag records it ([section 2](#the-five-memories)).
- **Why it is flexible.** \
  A protocol is a program in an SRAM, not a block of logic: 1024 words per core. \
  183 firmware files cover UART, SPI, I2C, JTAG, SWD, CAN, PS/2, USB and many more. \
  110 of them were added to an earlier version without changing one line of its RTL. \
  The author chose those protocols after the RTL existed; then 14 protocols, drawn by lot in two draws after an RTL freeze, were written in firmware only, and all 14 pass their tests ([section 9](#flexibility-a-new-protocol-is-only-firmware)). \
  Then a public lottery put together twelve protocols that did not exist when the circuit was frozen, and with firmware alone all 12 pass every test that was fixed before their firmware was written; five faster ones from a later draw pass theirs too. Three of the twelve have a second program as well, for a rule of their text that no test looks at ([all twelve](../heldout/invented/README.md)).
- **Also in the RTL.** \
  An SRAM self test, a debug unit (breakpoints, single steps, instructions injected by the host), a fractional tick generator per hart and a few instruction additions. \
  Each has a precedent (the RP2040 PIO has a fractional divider and instruction injection, memory BIST is standard), so they are bring-up and debugging aids, not claims of novelty ([docs/novelty.md](novelty.md#what-this-leaves)). \
  Core 0 also has the Protocol Block: general line logic (lanes, half-clock units, a waveform table, stuffing, sample point, line mode, pulses, frame rules, a symbol layer) that firmware sets up per protocol, so the chip has no dedicated line unit; core 1 has a smaller copy ([docs/pblock.md](pblock.md)).

## For a judge: fifteen minutes

| Min | Question | Read | Run |
|---|---|---|---|
| 4 | What is in the chip and why is its timing exact? | [The chip at a glance](#2-the-chip-at-a-glance), [How it runs](#4-how-it-runs-four-harts-on-alternating-clocks), [Why the timing is exact](#why-the-timing-is-exact) | `python3 tools/peasm.py firmware/uart.pe -o /tmp/uart.hex` prints `23 words, hart1=12` |
| 4 | Does it really find when a host reads? | [The board runs, with figures](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it) | open [the page for the browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/) ([what runs in it](demo/README.md)), hide two numbers and let the chip find them; a search takes less than a minute |
| 4 | What stands behind the claims? | [docs/submission.md](submission.md), the table of [section 10](#10-verification), [evidence/README.md](../evidence/README.md) | from a clone or a copy of the tree (git questions about earlier commits are answered from a record in `evidence/`), `python3 tools/evidence_check.py check` recounts the regressions; `python3 tools/ledger_check.py check` compares the numbers of this page with their raw files; `cd test && make -B` runs `test.py` (19 tests) |

Five things that this page shows: protocols are programs ([section 6](#6-from-source-to-waveform)); edges are exact to the clock ([section 5](#why-the-timing-is-exact)); harts are isolated from each other and can share pins ([section 7](#7-harts-working-together)); the chip can measure the other side ([section 8](#8-measuring-the-other-side)); new protocols need no new hardware ([section 9](#flexibility-a-new-protocol-is-only-firmware)).

### Words used on this page

| Word | Meaning here |
|---|---|
| host | the computer or microcontroller that controls the chip over SPI: it loads the programs and exchanges data bytes |
| firmware | a program for the chip, written in the assembly language of this chip (`firmware/*.pe`) |
| hart | hardware thread: one of the four processors, each with its own registers, timer and program counter |
| core | a barrel CPU with two harts, its own program memory, data memory and host FIFOs (core 0: harts 0 and 1, core 1: harts 2 and 3) |
| tick | the time one hart needs for one instruction: 2 clocks = 40 ns at 50 MHz |
| protocol pins | the eight bidirectional pins P0 to P7 (`uio[7:0]`) on which every firmware protocol runs |
| Protocol Block | general line hardware that firmware sets up for a protocol too fast for one instruction per bit; core 0 has the full one, core 1 a smaller copy |
| offset, window | how far the chip moves its reply from the host's clock edge, in clocks of 20 ns; the window is the range of offsets at which the host still reads the reply right |
| v1 to v4 | the four successive submission candidates of the RTL; v4 is the submitted one ([revisions](revisions.md)) |
| emulation, bit `c16c4d8b` | the chip's RTL running in an FPGA.<br>An FPGA configuration file is named by the first eight digits of its MD5 |
| `AGREES`, `PASS` | the verdict of a judging program.<br>Its rule, and for `AGREES` its prediction, were written and time-stamped before the run; where one was changed later, [verification.md says so](verification.md#rules-changed-after-results-were-seen) |

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](fig/chip1_flow.png)

*A protocol is a program. \
The host loads it over SPI, four harts run it, and the device on the other side sees an ordinary bus. \
The helpers do bit work that is too fast for one instruction per bit, and place edges more finely than one step.*

[Section 2](#2-the-chip-at-a-glance) shows the whole chip and says what each block does. \
What the chip did on an FPGA board against real devices, with the Vivado captures, is in [Board runs, with figures](board/README.md).

**What was checked on the submitted design.** \
The submitted design is the RTL in `src/` (git tree `8c316b21`; some records call it v4). \
[docs/revisions.md](revisions.md) says which circuit each record in `evidence/` belongs to.

| Check | The submitted design |
|---|---|
| RTL simulation (cocotb) | On the submitted design (`src/` `8c316b21`, commit `9cae4381`, RTL revision 0x10) every run of this tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped, on commit `e2efae78`, and the 73 frozen tests of the second draw (round 4 in the records) in its six modules, run again by the blind rule (73 pass) ([evidence](../evidence/regression_r6_8c316b21_20261225); the 238 runs of the `test_all` plan again on GitHub-hosted runners, every test with the same result, [record](../evidence/ci_test_all_51777783606)) |
| Formal | on the RTL in `src/`, eight scripts, <!-- num:sub_formal_mutants -->77<!-- /num --> of <!-- num:sub_formal_planted -->77<!-- /num --> planted bugs caught in the scripts' own runs: power-on safety of the chip, the SRAM self test, the SRAM collars and the pad register with both Protocol Blocks, without a depth bound; the pins' wired AND; the Protocol Blocks' connections.<br>The unbounded proof of the pad register is on a model of its inputs; on the whole chip it is checked for 24 half-clock steps from reset.<br><!-- num:sub_formal_scripts_pass -->7<!-- /num --> of the eight end in PASS.<br>The eighth, core isolation, is bounded: no counterexample in <!-- num:sub_formal_coreiso_clocks -->44<!-- /num --> clocks and its reachability control PASS (a trace of 38 clocks); its six planted bugs were caught in a separate run, <!-- num:sub_formal_coreiso_caught -->6<!-- /num --> of 6 ([evidence](../evidence/formal_src_8c316b21_20261223)).<br>Hart isolation within a core (13 of 13 planted bugs) and the launcher were proved in a later run ([evidence](../evidence/formal_iso_pel_v4_20261224)).<br>Beside these scripts, the isolation of all four harts from each other is proved without a depth bound, between the cores too ([evidence](../evidence/noninterference_8c316b21_20261225)).<br>The other 20 scripts of `formal/` were run on it under one registration and its additions: 17 pass as whole scripts; su, su_rxn and su_adv0 pass every part in separate pieces (their induction split by property and by case, all unsat) but not as one run; no counterexample ([evidence](../evidence/formal_rest_8c316b21_20261224)) |
| Layout (Tiny Tapeout flow, official and local) | The official GDS action on a GitHub-hosted runner, for a public copy of the submitted source, built the GDS and passed the precheck and the gate-level test (run 51475500121 with LibreLane 3.1.0; the same netlist routed differently from the local run, [evidence](../evidence/official_ci_v4_51475500121)).<br>On fifteen commits of the branch that is entered every job of the action passed, and the layout was the same ([runs](../evidence/official_ci_submission_20261226)).<br>Locally (LibreLane 3.1.0rc1, the PDK of the official actions) the final placed and routed netlist (MD5 `4ea9936d`) is proved sequentially equivalent to the RTL ([evidence](../evidence/gl_equiv_4ea9936d_20261223)); the gate-level and SDF runs are in [section 10](#10-verification) |
| FPGA boards: finding when a host reads | Against an STM32G474 running our own firmware as SPI host (bit `c16c4d8b`): the chip's search found the two ends of the host's own sweep ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224)).<br>With the host hiding its timing under a seal, all 9,388 true seals fit within 50 ns and all 612 false ones were noticed ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)); in a second run near the rise of the host's clock 4,657 of 4,657 and 343 of 343, with a wider limit for the late end ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)).<br>Eight hours, 47,522 searches, none wrong ([evidence](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225)).<br>A program without the launcher gave the same answers, with 751 words instead of 274 ([evidence](../evidence/board_launcher_compare_c16c4d8b_20261225)).<br>Against the built-in controllers of the Zynq device around the FPGA, with the vendor's drivers (bit `27f8cb46`): SPI ([evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225)), I2C at 72 SCL rates ([evidence](../evidence/board_i2c_window_27f8cb46_20261225); over wires against an STM32G474's I2C controller at 72 settings, [evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)) and, from the acknowledge bit alone, CAN at 72 settings: the read point, the time quantum and the jump width ([evidence](../evidence/board_can_sp_27f8cb46_20261225)) |
| FPGA boards: judged by hardware that is not ours | Eleven protocols over wires against the units of an STM32G474 (bit `c16c4d8b`), which check parity, stop bit, CRC, acknowledge and edges by themselves: 55 settings at the registered speeds, no error; 22 controls, each noticed, one of them by a rule changed after the run ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md), [table](board/README.md#judged-by-hardware-that-is-not-ours)).<br>Two more protocols the chip only received, SWO from the trace unit and I2S from the SAI audio unit of the same microcontroller: 14 settings, no error; 7 controls, each noticed ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md), [table](board/README.md#two-protocols-that-the-chip-only-received)) |
| FPGA boards: protocols and self test | With the same built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence](../evidence/board_ps_can_v2_27f8cb46_20261225)); the 24LC02B EEPROM firmware read and written over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time ([evidence](../evidence/board_ps_i2c_v2_add1_27f8cb46_20261225)).<br>With the recorded inputs of simulated tests, which the FPGA itself plays into the chip (a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 PASS in one run, and the last in a run of its own; the rows for its newest functions passed 2 of 2 runs ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md)); eight hours, 52 cycles, `SOAK_END PASS` ([evidence](../evidence/board_soak_v4_8h_20261223)).<br>The chip's SRAM self test and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence](../evidence/board_selftest_v4_27f8cb46_20261225)).<br>USB full speed with a PC, on the KD240 board (bit `f5010159`): the PC found the chip in 3 of 3 runs and read 2,001 reports in each, none lost ([evidence](../evidence/board_usb_kd240_f5010159_20261228/summary.md))<br>10BASE-T with the TCP/IP of a Linux PC, on the same board (bit `8d3493e8`): 1,000 of 1,000 pings and 200 of 200 UDP packets answered, 300 of 300 TCP connections right ([evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)) |
| Real external devices | An STM32G474 as SPI host and as I2C host, running our own firmware, and as a debug probe over SWD and JTAG, running ARM's CMSIS-DAP code ([evidence](../evidence/board_dap_c16c4d8b_20261227/README.md)); a PC's USB host ([evidence](../evidence/board_usb_kd240_f5010159_20261228/summary.md)); a PC's network card with the TCP/IP of Linux ([evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)); and the built-in SPI, CAN and I2C controllers of the Zynq device around the FPGA, run by the vendor's drivers, which are not external.<br>Earlier versions also met a CAN controller on another board and a PC's network card ([setups and screens](board/earlier_versions.md)) |

| | |
|---|---|
| Process, area, clock | IHP sg13cmos5l, Tiny Tapeout 8x4 tiles, 50 MHz |
| Execution | 4 harts in 2 cores, one instruction per hart every 40 ns (one *tick* = 2 clocks) |
| Memories (5 SRAM macros) | per core: program 1024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data memory); one capture memory of 512 entries; core 0's shared SRAM also holds the 128-byte frame buffer |
| Firmware | <!-- num:fw_files -->183<!-- /num --> files: <!-- num:fw_hand_written -->169<!-- /num --> hand-written, <!-- num:fw_generated -->14<!-- /num --> generated from tables; the largest uses <!-- num:fw_largest_words -->833<!-- /num --> words (a small web server for a board run, outside this folder, has 886) |
| Fastest in firmware | Without the Protocol Block, in simulation: UART 3.125 Mbaud full duplex (on the FPGA board as well), SPI master 3.125 MHz, I2C target 1 MHz (with clock stretching) |
| On the Protocol Block | USB full speed (12 Mbit/s), `firmware/usb_fs_pb.pe` with the host preset `usb_fs` ([docs/usb_fs.md](usb_fs.md)); 10BASE-T (10 Mbit/s), `firmware/eth_pb.pe` ([docs/ethernet_pb.md](ethernet_pb.md)); on FPGA boards: USB against a PC's host, and 10BASE-T both ways with a PC's network card ([evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)). |
| On the Protocol Block, simulation only | RMII (10 and 100 Mbit/s), `firmware/rmii_pb.pe`; SpaceWire, `firmware/spw_pb.pe`; RMII 100 Mbit/s on a real chip is not claimed (I/O timing budget open, [docs/rmii.md](rmii.md)) |
| Finer than a clock | calibrated delay lines on P0 to P3, 46 taps of 0.5 to 1.3 ns (about 1 ns each; the range is over the three corners); a delay model in RTL simulation, and the layout delays of the final netlist in gate-level simulation |

## 1. The problem and the approach

A protocol emulator stands in for one side of a digital link: it plays the EEPROM, the debug probe, the sensor or the bus master, with edges at the times the real part would make them. \
The competition asks for a chip that can do this for protocols that were not known when it was made.

A chip of fixed blocks supports what its blocks support and nothing after fabrication. \
A general CPU with GPIO supports anything in principle, but its edges come when the software gets to them.

This design takes a third way:

1. **Protocols are programs.** \
   The program memory is an SRAM that the host fills over SPI. \
   A new protocol is a new file, not a new chip.
2. **Instructions are pin operations.** \
   `low`, `high`, `rel`, `shout`, `shin` and `waitp` act on one pin in one tick, so a protocol reads almost like its timing diagram.
3. **Time is exact by construction**, unless a hart loses its shared SRAM port for a tick (the `steal` flag, [section 2](#the-five-memories)). \
   Each hart owns every second clock. \
   A period timer (`tset`, `twait`) places edges at exact multiples of a period however long the code in between took.
4. **Several harts.** \
   One protocol often needs two things at once (send and receive, clock and data, bus and watchdog), or the chip must be two devices at once. \
   Two harts on shared pins give that without interrupts, and the second core gives a second pair with its own program.
5. **Hardware only where firmware cannot reach.** \
   A tick is 40 ns. \
   Small blocks help below that: an edge launcher that predicts the other side's clock, the Protocol Block that firmware sets up for fast protocols, and delay lines for steps of about a nanosecond.

Differences from the RP2040 PIO, TI's PRU and other programmable I/O engines: [docs/novelty.md](novelty.md#prior-art).

## 2. The chip at a glance

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs, reads and writes part of the shared memories, and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](fig/chip0_full.png)

*The whole chip. \
Green is the way out to the pins, blue the way in. \
Every hart reaches all eight pins, and where two of them drive the same pin, a 0 wins, as on an open-drain bus. \
Not drawn: the general inputs and outputs, the self-test of the memories, the debug unit and the reset logic.*

The table gives each block its instance name in `src/project.v`.

| Block | File | What it does |
|---|---|---|
| `u_host` | `src/pe_hostif.v` | SPI device for the host: loads and reads the program memories, starts and stops the four harts, moves FIFO bytes, reads status, sets up the capture and line mode |
| `u_core`, `u_core1` | `src/pe_core.v`, `src/pe_hart_regs.v`, `src/pe_rf.v` | The two barrel CPUs, the same module twice: harts 0 and 1, harts 2 and 3.<br>Each hart has eight byte registers r0 to r7, Z and C flags, a one-level call, a 16-bit timer and a 16-bit CRC unit |
| `u_prog`, `u_prog1` | `src/pe_progmem1k.v` | Program memory of each core: one IHP SRAM macro, 1024 words of 16 bits, in two segments of 512.<br>One word is one instruction |
| `u_shm`, `u_shm1` | `src/pe_shm.v` | Shared SRAM of each core: one macro of 512 x 16 bits, 1 KB.<br>It holds the 128-byte data memory, and in `u_shm` the 128-byte frame buffer of line mode.<br>The block also decides who gets the single port of the macro at each clock edge |
| `u_in_fifo`, `u_out_fifo`, and the same with `1` | `src/pe_fifo.v` | Four bytes each way between the host and each core (`rxb`, `txb`) |
| `u_p01`, `u_p10` | `src/pe_fifo.v` | Peer FIFOs, four bytes each way between the two cores (`txp`, `rxp`) |
| pad registers | in `src/pe_core.v` | Each hart has its own output and enable register for P0 to P7.<br>A pin is the wired AND of all four; the pad flip-flops that form it are those of `u_core` |
| synchronizers | in `src/project.v` | Two flip-flops on every input pin (`pins_s`, `gpi_s`), and two on the release of `rst_n` (`rst_m`, `rst_s`) |
| `u_dly` | `src/pe_dly.v` | Delay lines of P0 to P3: one each for the output bit, the enable and the input of a pin, 46 taps, with a calibration chain.<br>Bypassed after reset ([section 8](#finer-than-a-clock-calibrated-delay-lines)) |
| `u_pel` | `src/pe_pel.v` | Predictive edge launcher: learns the period of a clock on a pin and changes a pin at the predicted edge plus an offset.<br>One launcher, armed by any hart |
| `u_capture`, `u_capmem` | `src/pe_capture.v`, `src/pe_progmem.v` | A logic analyzer on the protocol pins that stores only changes with a time delta, in its own SRAM macro: 32 entries by default, or 512 with a trigger and pre-trigger ([docs/capture.md](capture.md)) |
| `u_mbist` | `src/pe_mbist.v` | SRAM self test: March C- or March SS on one of the five macros through its BIST port, started and read by the host (`0x48`, `0x49`, [docs/mbist.md](mbist.md)) |
| `u_dbg` | `src/pe_dbg.v` | Debug unit: a breakpoint per hart, single steps and instructions injected by the host (`0x50`, `0x51`, [docs/debug.md](debug.md)) |
| `u_tg0`, `u_tg1` in each core | `src/pe_tickgen.v` | Fractional tick generator per hart: ticks at fclk / (N + k/M) for `twait.f` ([docs/tickgen.md](tickgen.md)) |

Each core has its own program, shared SRAM and host FIFOs, so a firmware runs unchanged on either. \
The capture, line mode and the frame buffer belong to core 0; on core 1 the instructions for them do nothing. \
The launcher, the delay line registers, the general outputs and the pins are shared by all four harts.

### The five memories

![Five memories between the host above and the cores below: program and shared memory of core 0, the capture memory fed by pins P0 to P7, shared and program memory of core 1. Of the 1 KB of shared memory the host reaches 256 bytes in core 0 and 128 in core 1.](fig/fig13a_memories.png)

*Each core has its own program memory and shared memory, and a fifth memory records changes on the pins (32 by default, up to 512). \
They are drawn in their order on the die.*

![Byte map of the shared memory of core 0: data memory from 0x000, used with the host; frame buffer from 0x200, used by the host and the Protocol Block; the other 768 bytes used by programs only. Programs can read and write all 1 KB.](fig/fig13b_sharedmap.png)

*Two areas of 128 bytes have a fixed use: the data memory for settings and results, and the frame buffer for packets. \
The rest is free for programs; on core 1 the frame buffer area is free too.*

All larger storage is in five SRAM macros of the IHP PDK, each with one port and a synchronous read:

- **Program memory.** \
  A hart only fetches. \
  The host writes and reads a program while both harts of that core are stopped; a word written while one runs is dropped and a sticky flag in the status says so.
- **Shared SRAM.** \
  `ld` and `st` reach the data memory and, on core 0, the frame buffer; `ldx` and `stx` reach all 1024 bytes. \
  A store by one hart is seen by a load of the other hart of the core in the next tick.
- **One port, several users.** \
  Only the hart that owns a clock can ask for the shared SRAM in it. \
  The host and the Protocol Block can need the same edge; then the hart waits one tick and a sticky *steal* flag records it. \
  The host's reads are made ahead at free edges and the Protocol Block works through a small cache and queue, so this is rare ([docs/architecture.md, Shared SRAM](architecture.md#shared-sram)).
- **Capture memory.** \
  Only the capture writes it and only the host reads it.

## 3. Pins

![Pin map: SPI and a data-ready pin to the host on the left, eight two-way protocol pins P0 to P7 to the outside device on the right, five general inputs and six general outputs below.](fig/fig02_pins.png)

*The host controls the chip over SPI (left); the chip meets a real device or host on P0 to P7 (right), and the program decides what each of these pins does. \
Clock, reset and the delay lines on P0 to P3 are not drawn.*

| Pin | Use |
|---|---|
| `ui[0]`, `ui[1]`, `ui[2]` | Host SPI: SCK, CS_N, MOSI (mode 0, SCK at most clk/8 = 6.25 MHz) |
| `ui[3]` to `ui[7]` | General inputs gpi0 to gpi4, read by firmware with `gpi` |
| `uo[0]` | Host SPI: MISO |
| `uo[1]` | High while the firmware of core 0 has a byte for the host.<br>Core 1's count is in its status |
| `uo[2]` to `uo[7]` | General outputs gpo0 to gpo5, written by firmware with `gpo` |
| `uio[0]` to `uio[7]` | Protocol pins P0 to P7.<br>Each can be an input, push-pull or open drain, per instruction.<br>P0 to P3 pass a delay line on the way out and on the way in: the outputs behind the USB pin selection, the inputs in front of the synchronizers |

No pin belongs to a dedicated unit: `LINE_CFG` is taken and ignored, and 10BASE-T, RMII, USB full speed and SpaceWire are firmware on the Protocol Block that use P0 to P7 like the other protocols ([docs/architecture.md, Pins](architecture.md#pins)).

The host never drives the protocol pins, and firmware never touches the host SPI pins. \
Which protocol signal sits on which of P0 to P7 is a constant in each firmware file (for example `.equ TX, 0`).

## 4. How it runs: four harts on alternating clocks

![Core 0. A red path shows one instruction: program memory, the switch that gives hart 0 and hart 1 their turns, hart 0, the pin registers, the eight pins. The host loads the program memory and reaches 256 bytes of the 1 KB shared memory; both harts reach all of it. Core 1 works the same way with harts 2 and 3 and drives the same pins. Below, four clocks of 20 ns: the harts run in turn, and in each clock the next word of the other hart is fetched. The harts change places at each rising edge of the clock.](fig/chip2_core.png)

*Inside one core. \
The red path is one instruction: fetched, run by the hart whose turn it is, written into the pin registers, and on the pins at the end of that 20 ns clock. \
The two harts take turns, so each runs one instruction every 40 ns.*

All four harts in time, one of them waiting:

![Timing of the four harts: harts 0 and 2 run in one clock, harts 1 and 3 in the next; hart 1 waits for three of its turns while the other three run in all of theirs.](fig/fig03_barrel.png)

*Each hart (processor) has its own fixed clocks and gets one turn every 40 ns. \
Here hart 1 waits, and the other three still run in every one of their turns.*

A barrel processor gives each thread a fixed turn. \
Here the turn is one clock. \
`slot` in `src/pe_core.v` toggles every clock: the first hart of a core executes in the clocks where it is 0 and the second in the others. \
Both cores step on the same clocks. \
So:

- each hart runs **one instruction every 2 clocks (one tick, 40 ns)**;
- an instruction that waits (`twait`, `waitp`, `rxb` on an empty FIFO) repeats in that hart's own clocks only, so **a waiting hart never delays another**.

### The life of one instruction

![Word 7 of the program memory, 0x6205, is fetched. It means djnz r1, 5: take 1 from r1 and go to word 5 if the result is not 0. The ALU computes 8 - 1 = 7, r1 becomes 7, and word 5 is asked for next. Below, the clock as a waveform and the two harts of the core: while one runs an instruction, the next word of the other arrives.](fig/core_inside.png)

*The last line of a loop that runs eight times, in its first round. \
The ALU adds, compares and shifts; the two harts of a core use it in turn.*

Three clocks, of which the hart owns the first and the third:

1. **Address.** \
   While a hart executes an instruction, the program SRAM of its core is given that hart's next PC.
2. **Word.** \
   The SRAM is synchronous: the word comes out during the next clock, which belongs to the other hart of the core, and is registered at the end of it.
3. **Execute.** \
   In the hart's next own clock the word is decoded and executed. \
   Registers, flags, the timer and the hart's pin registers are written at the clock edge that ends this clock (the byte of a load and a `.h` pin write one clock later).

So the one-clock delay of the SRAM is hidden in the other hart's turn, and nothing in these steps depends on what the instruction is or on what any other hart does. \
A load from the shared SRAM takes the same route for its data.

That no hart can change what another one does (its state, its fetches, its pin registers), or when, is proved for every program, every input and any length of time on the RTL in `src/`: in both directions between the harts of a core and in both directions between the cores ([evidence](../evidence/noninterference_8c316b21_20261225)). \
The proof leaves out what the harts share, and [architecture.md](architecture.md#what-the-harts-share) lists all of it: the pins, the launcher, the delay registers, the general outputs, the queues, a core's shared memory and its Protocol Block, the event flags and the capture.

### One instruction, one edge

![Waveform: the program runs low P0 and later high P0, and the pin goes low and high at the clock edge that ends each of these instructions.](fig/fig04a_output.png)

*An instruction that sets a pin takes effect at the clock edge that ends its own 20 ns clock. \
Every second clock belongs to hart 1, the other hart of the core.*

**Output.** \
When a hart executes `low P0`, its output and enable registers and the pad registers `pin_out` and `pin_oe` are written at the end of that same clock. \
The pads are driven straight from flip-flops, so an edge has no decode delay that depends on the instruction. \
One exception keeps the pads free of glitches: a push-pull `high` on a released pin enables the pad one clock after it sets the output bit ([docs/dual_role.md](dual_role.md#pad-timing)).

![Waveform: pin P1 changes outside the chip, the copy inside the chip changes at the second clock edge, and the waiting hart sees it there and goes on one turn later.](fig/fig04b_input.png)

*A change on a pin passes two flip-flops, so a program can see it from the second clock edge on. \
A waiting hart sees it in its next turn and goes on one turn later.*

**Input.** \
A pin passes two flip-flops (`pins_m`, `pins_s`) before any hart or block sees it. \
The change is visible inside the chip 20 to 40 ns after it happened, depending on where in the clock it fell. \
A hart that waits with `waitp` looks at `pins_s` once per tick and goes on in the tick after the level matches.

## 5. The instruction set

*New to assembly? [The instructions, one by one](instructions/README.md) starts with an ordinary program, a sum, and has an example that runs for every instruction.*

![Five instructions drawn as 16-bit words: the first 4 bits give the kind of work, the other 12 bits the pin, register or number](fig/fig05_isa.png)

*One instruction is one 16-bit word: the first 4 bits say what kind of work it is, the other 12 bits give the details, such as the pin, the register or the number. \
Five of the instructions are shown.*

Every instruction is one 16-bit word with the opcode in bits 15 to 12; all encodings are in [docs/architecture.md](architecture.md#encoding). \
The groups:

| Group | Instructions | What they are for |
|---|---|---|
| Pin, one bit | `low` `high` `rel` *pin* | Drive low, drive high, release (open drain high) |
| Pin, serial | `shout[.lsb][.od]` *rd, pin* · `shin[.lsb]` *rd, pin* | Put the next bit of a register on a pin, or take a pin into a register, and rotate the register: one data bit per instruction |
| Pin, whole port | `rdp` `wrp` `woe` `gpo` `gpi` | Read or write all eight pins, the enables, the general outputs and inputs |
| Wait for a level | `waitp[.to][.frz]` *pin, level* · `waitp2` | Stop until a pin (or one of two pins) has a level; `.to` gives up when the timer ends, `.frz` freezes the timer at the match so that firmware can measure a pulse |
| Time | `tset` *ticks* · `tsetr` · `twait` · `tpre` · `tgeth` `tgetl` | A period timer per hart, see below |
| Host and peer bytes | `rxb[.nb]` `txb[.nb]` · `rxp[.nb]` `txp[.nb]` | A byte from or to the host FIFO of the core, or the FIFOs between the two cores |
| Data | `ldi` `mov` `add` `addi` `sub` `and` `or` `xor` `shl` `shr` `cmp` `cmpi` `test` `adc` `sbc` `cpc` `rlc` `rrc` `par` · `ld` `st` · `ldx` `stx` | Byte arithmetic with Z and C, parity, the 128-byte data memory, and the whole 1 KB of the shared SRAM |
| Control | `jmp` `jz` `jnz` `jc` `jnc` `call` `ret` `djnz` `jtab` `halt` `nop` · `ljmp` `lcall` | Branches inside a segment of 512 words, one level of call, a loop counter, a jump table; `ljmp` and `lcall` reach any of the 1024 words |
| CRC | `crc[.lsb]` *rd, n* · `crcset` `crcpoly` `crcgh` `crcgl` | Any CRC up to 16 bits, n bits per instruction, one unit per hart |
| Launcher | `pelsel` *pin, edge* · `plaunch` *pin, val, off* · `plaunchr` · `pelper` *rd, byte* | Change a pin at a predicted edge plus an offset; read the measured period |
| Delay lines | `dlyw` *sel, rs* · `dlyr` *rd, sel* · `dlyr.cal` *rd* | Set and read the tap of a line; read how many taps one clock is |
| Capture, line mode | `capon` `capoff` · `rxarm` `txframe` `rxwait` `rxbytes` · `pbread` `pbwrite` | Start and stop the capture; send and receive frames or packets through the frame buffer, on the Protocol Block in line mode (core 0); read and write the registers of a core's Protocol Block |
| Added last ([docs/isa3.md](isa3.md), [docs/tickgen.md](tickgen.md)) | `low.h` `high.h` `rel.h` `shout.h` `wrp.h` `woe.h` · `twait.t` · `waitm` `waite` `evs` `evc` · `tfn` `tfk` `tfm` `twait.f` | A pin write that lands one clock later, so edges fall on every clock (20 ns); a toggle when the period ends; waits on a pin pattern or on event flags; the fractional tick generator.<br>Firmware that uses them: `waitm` in cbm_iec, i2c_target_gen_m, spi_device_mode and x10_tw523; the `.h` writes in usb_ls_h; the fractional tick in clkfollow_tx, ds1302, i2s_frac, spdif_frac and tcp_echo.<br>`twait.t`, `waite`, `evs` and `evc` are used by no protocol firmware yet |

A program written for an earlier core runs unchanged: every firmware file of an earlier commit assembles to the same words with the current assembler (`test/check_asm_compat.py`, by default against the last commit before the instructions added last; `--rev f08b33c` for the 512-word core).

### Why the timing is exact

![Waveform: a program does short, long and medium work, each time the wait fills the rest of the period, and the pin changes at equal intervals.](fig/fig06_twait.png)

*`twait` waits until the period ends, however long the work before it took, so the pin changes at exact intervals. \
The work must fit in the period; if it does not, a flag records it.*

Three properties together make an edge land where the firmware says, to the clock:

1. **Every instruction that does not wait takes exactly one tick.** \
   There is no cache, no interrupt and no pipeline stall. \
   (The one case where a hart loses a tick without asking, a steal of the shared SRAM port, sets a flag.)
2. **`twait` waits until the period ends, not for a number of ticks.** \
   `tset P` starts a period of P ticks. \
   Each `twait` returns exactly P ticks after the previous one returned, however many instructions ran in between (as long as they fit in P). \
   The cost of the loop does not add up from bit to bit.
3. **If the firmware is too slow, it says so.** \
   A `twait` that finds its period already over does not wait for another one (it returns at the next timer unit) and sets a sticky *late* flag that the host reads in the status. \
   [`tools/petime.py`](petime.md) answers the same question for a firmware file before it is loaded.

`tpre n` makes the timer unit 2^n ticks, so periods reach 335 ms ([docs/architecture.md, Timing](architecture.md#timing)).

## 6. From source to waveform

![A four-line program on the host PC becomes four 16-bit words, which are loaded over SPI into the program memory of the chip and run as a 2 us low pulse on pin P0](fig/fig07_flow.png)

*Follow the red line: `low P0` becomes the word 0x7000, the host loads it over SPI, and when the chip runs it pin P0 goes low, until `high P0` ends the pulse 2 us later. \
The four lines are an example, not a file of `firmware/`.*

1. **Write** the protocol as assembly, `firmware/<name>.pe`. \
   A label `hart1:` marks where the second hart starts.
2. **Assemble** it: `python3 tools/peasm.py firmware/uart.pe -o uart.hex` prints `23 words, hart1=12`. \
   The assembler is one Python file with no dependency.
3. **Load, start, exchange**: the host steps of the next figure.

### What the host does

![Timeline of host, chip and pins: reset, load program, read status, start, then the chip runs the program and drives the pins by itself while the host sends and reads bytes and reads the results](fig/fig14_hostflow.png)

*The host loads and checks the program while the chip is stopped; after the start command the chip drives the pins by itself, and the host only sends and reads bytes. \
Reset is a pin, the other steps are the SPI commands listed below, and the pin waveform is only an example.*

Every host action is one SPI transaction: a command byte, then its data bytes. \
A transaction ends when CS_N has been high for four clocks in a row (80 ns at 50 MHz); a shorter high pulse is taken as a glitch and ignored.

| Step | Core 0 | Core 1 | What happens in the chip |
|---|---|---|---|
| Load the program | `0x10` PROG_W | `0x14` | words go into `u_prog` or `u_prog1` while that core is stopped |
| Settings for the firmware | `0x12` DATA_W | `0x16` | bytes go into the data memory (a bit time, a mode, an address), so one image serves many configurations |
| Where the second hart starts | `0x02` START1 | `0x04` START3 | the first hart of a core starts at word 0 |
| Check | `0x03` STATUS | `0x05` STATUS2 | 16 bytes: run and halted bits, PCs, FIFO counts, late, steal and dropped-write flags, capture state, an ID (`0x50`, `0x51`) and the RTL revision (byte 11) |
| Soft reset, then run | `0x01` CTRL | the same byte | value `0x04` clears PCs, flags, timers, pin registers and FIFOs of both cores; the memories keep their contents.<br>Then bits 0 and 1 run harts 0 and 1, bits 3 and 4 harts 2 and 3 |
| Bytes in and out while it runs | `0x20` FIFO_W, `0x21` FIFO_R | `0x22`, `0x23` | the firmware takes them with `rxb` and gives them with `txb` |
| Results | `0x13` DATA_R | `0x17` | the data memory, at any time |
| Watch the pins | `0x30` CAP_CFG, `0x31` CAP_ARM, `0x32` CAP_R | | which pins, the time unit, a trigger; then the recorded changes |
| Test an SRAM macro | `0x48` MBIST, `0x49` MBIST_R | | March C- or March SS on one macro of either core, then the first failing address and bits |
| Debug a hart | `0x50` DBG_W, `0x51` DBG_R | | breakpoints, single steps and injected instructions for any of the four harts |

Nothing in these steps depends on the protocol. \
All host commands are listed in [docs/architecture.md, Host SPI](architecture.md#host-spi); a host library for the Tiny Tapeout demo board is in [`host/`](../host) ([docs/bringup.md](bringup.md)).

### Reset and power-up

![Timing after reset: for 130 clocks the chip clears its data memory and the host waits; then the host loads a program and starts it, and only then do the harts run.](fig/fig15_reset.png)

*The chip is ready 130 clocks (2.6 us) after reset is released, and no hart runs until the host starts it. \
Not to scale; the clearing covers the data memory and the frame buffer area, the other memories start with unknown contents.*

- **`rst_n` low** resets every flip-flop at once, with or without a clock. \
  All outputs are 0, no protocol pin is enabled, every delay line is bypassed.
- **The release is synchronized.** \
  `rst_n` passes two flip-flops (`rst_m`, `rst_s`), and every block is reset by `rst_s`: all blocks leave reset at the second rising clock edge after `rst_n` rises ([docs/reset_clock.md](reset_clock.md#branch-int5b-with-the-reset-synchronizer)).
- **Zero fill.** \
  An SRAM macro has no reset. \
  In the first 128 clocks each shared SRAM writes 0 to its data memory and its frame buffer area; a host waits 130 clocks (2.6 us) after `rst_n`. \
  The other bytes and the program memories start with unknown contents.
- **Nothing runs by itself.** \
  The harts are stopped until the host sets their run bits. \
  The documented start is: load, soft reset, run.

### Example: a UART transmitter in twelve words

This is hart 0 of [`firmware/uart.pe`](../firmware/uart.pe) with the address and the assembled word of each instruction (the comments are added here):

```asm
                .equ BIT, 50          ; bit time in ticks: 50 x 40 ns = 2 us, 500 kbaud
                .equ TX, 0            ; TX is pin P0

 0  7001            high TX           ; idle level
 1  b000    tx:     rxb r0            ; wait for a byte from the host
 2  9032            tset BIT          ; start the period timer
 3  7000            low TX            ; start bit
 4  1208            ldi r1, 8         ; 8 data bits
 5  0002    txbit:  twait             ; wait for the end of this bit period
 6  700c            shout.lsb r0, TX  ; next data bit to the pin, LSB first
 7  6205            djnz r1, txbit    ; 8 times
 8  0002            twait
 9  7001            high TX           ; stop bit
10  0002            twait
11  5001            jmp tx
```

![Waveform of one UART byte on pin P0 with the instruction that makes each bit: low, eight times shout, then high](fig/fig08_uart.png)

*One UART byte (0x4D, lowest bit first) as `firmware/uart.pe` sends it. \
`low` makes the start bit, eight `shout` instructions put out the data bits and `high` makes the stop bit; `twait` times each bit.*

Each edge comes from one instruction, one tick after a `twait` returned, so the start bit and every data bit are exactly 50 ticks (100 clocks) wide. \
The test `test_uart_full_duplex` in `test/test.py` measures every edge of this firmware against the clock, while hart 1 of the same file receives on P1 at the same time. \
The general firmware versions read their settings (bit time, mode, parity, address) from the data memory ([docs/uart.md](uart.md), [docs/spi.md](spi.md), [docs/i2c.md](i2c.md)).

## 7. Harts working together

![Three uses of two programs running at once in one chip: UART send and receive, an I2C controller and target on the same two wires, and one program that talks on a bus while the other only reads it and counts errors](fig/fig09a_pairs.png)

*One core runs two programs at the same time, program A on hart 0 and program B on hart 1. \
The picture shows three uses; the table below adds two more, both ends of one link and a second core.*

| Pattern | Example | Where |
|---|---|---|
| 1.<br>Two directions at once | UART: hart 0 transmits while hart 1 receives, full duplex down to 8 ticks a bit (3.125 Mbaud) | [docs/uart.md](uart.md) |
| 2.<br>Both ends of one link | Hart 0 is an SWD debugger and hart 1 the SWD target it debugs, in one program of 428 words on the same two pins.<br>Also JTAG adapter and TAP, PS/2 host and keyboard, Modbus master and slave | [docs/swd.md](swd.md), [docs/jtag_tap.md](jtag_tap.md) |
| 3.<br>Two devices on the same wires | An I2C controller and an I2C target on the same SCL and SDA, with clock stretching, or a fault injector that pulls a line low at a chosen bit | [docs/dual_role.md](dual_role.md) |
| 4.<br>One works, one watches | A *witness* hart reads the lines and counts rule violations (a STOP inside a byte, a short clock phase, a framing error) | [docs/witness.md](witness.md) |
| 5.<br>Two cores | The same UART firmware on both cores at once, on P0, P1 and on P2, P3, each with its own host FIFOs | `test/test_core1.py` |

Pattern 3 works because **each hart has its own pin registers and a pin is the wired AND of all of them**: the pin is low if any hart drives it low, high if one drives it high and none low, and an input if all release it. \
This is how chips share an open-drain line, built into the pad logic.

![Timing of two programs that share one wire: program A lets go first, but the wire stays low until program B also lets go](fig/fig09b_sharedpin.png)

*Two programs on one wire, here the I2C clock SCL: it is low while either program pulls it low and goes high, through the pull-up resistor, only after both have let go. \
This is how the target makes the controller wait (clock stretching).*

### Two cores and the peer FIFOs

![Core 0 and core 1 joined by two 4-byte queues: core 0 puts bytes into the upper one and core 1 takes them; the lower one goes the other way.](fig/fig16a_peerpath.png)

*The two cores pass bytes through two 4-byte queues, one in each direction: `txp` puts a byte in and `rxp` takes it out. \
A hart waits while the queue it needs is full or empty.*

The two cores are the same module with separate programs, shared SRAMs and host FIFOs. \
What connects them:

- **Peer FIFOs.** \
  `txp rs` on one core puts a byte into a 4-byte FIFO that `rxp rd` on the other core takes; there is one FIFO in each direction. \
  `rxp` waits while its FIFO is empty and `txp` while it is full, in that hart's own clocks. \
  A byte written by `txp` is in the FIFO from the next clock. \
  A hart that waits in `rxp` takes it in its next own clock, so the byte stays in the FIFO for one or two clocks (20 or 40 ns).

  ![Timing: hart 0 of core 0 puts a byte into the queue; the waiting hart 2 of core 1 has taken it 40 ns after it entered the queue and uses it in its next turn.](fig/fig16b_peertime.png)

  *The byte is in the queue from the clock after `txp`, and the waiting hart 2 has taken it 40 ns later. \
  Hart 3, whose turn comes sooner, would take it after 20 ns.*

- **The pins.** \
  All four harts drive and read the same P0 to P7 through the wired AND.
- **Shared registers.** \
  The general outputs, the launcher's reference pin and the delay line registers. \
  If both cores write one in the same clock, core 0's value is kept.

Between the cores there is no shared memory. \
Four different protocols on the four harts at once ran in RTL simulation (`test/test_four_protocols.py`, 1 of 1 in the [regression of the submitted design](../evidence/regression_r6_8c316b21_20261225/summary.tsv)): SPI through the Protocol Block (hart 0), a UART transmitter (hart 1), an I2C master (hart 2) and DShot600 (hart 3), each received right by its model, and every edge of each protocol at the same clock as when its hart runs alone. \
The search for a host's sampling window ran in the place of SPI too: in <!-- num:sb_settings -->137<!-- /num --> settings of the host neither the search nor the three protocols beside it moved the other by a clock ([evidence](../evidence/search_beside_three_20261226/README.md)); on the FPGA board too, with an I2C target on hart 3 in the place of DShot600, the search found both ends within one clock of its run alone and every UART and I2C edge that the chip recorded came at the predicted clock ([board record](../evidence/board_search_beside_c16c4d8b_20261226/summary.md)).

## 8. Measuring the other side

A device firmware usually reacts to the host's clock: wait for the edge, then change the data pin. \
The edge needs two flip-flops to arrive and the hart one tick to act, so the reply comes some clocks after the edge and cannot come before it, unless the firmware counts clocks from an edge one period earlier ([with and without the launcher](#with-and-without-the-launcher)).

![Top, six steps in a row: the other side's clock, measure its period, predict the next edge, add an offset in steps of 20 ns, change the pin, the other side reads. A hart arms the change. Below, the same in time: the clock with one measured period, the next edge predicted one period later, and three replies that change three steps before that edge, on it, and three steps after it.](fig/chip3_launcher.png)

*The launcher measures the period of the host's clock and predicts its next edge (dashed). \
The reply can then change before, on or after that edge, in steps of 20 ns.*

The predictive launcher `u_pel` does that in hardware. \
It measures the period of a clock on a pin (`pelsel` chooses the pin and the edge) and keeps an estimate with a fraction of 1/256 clock. \
After 32 consistent intervals it predicts when the next edge will come. \
`plaunch pin, val, off` then reserves one pin change at the predicted edge plus `off` clocks, where `off` may be negative. \
The reply edge can sit before, on or after the host's edge, in steps of one clock (20 ns).

This lets a chip in a device's place **find both ends of the window in which its reply may change and still be read right**: the offset is stepped until the host stops reading correctly, on the early side and on the late side. \
Firmware that reacts to the edge it is answering cannot reach the early side. \
Firmware that measures the period and counts clocks from the edge before can, and at these speeds it finds the same window as the launcher ([with and without the launcher](#with-and-without-the-launcher)).

**How a search runs.** The host reads a few bytes and writes the same bytes back; it does not know why. \
The chip sends each reply at another offset, first every fourth clock and then every clock across each end, and sees from the bytes that come back whether the host read that reply right. \
The two ends of the range that works are its answer.

![Two rows, one for the range a PC script found with the STM32G474 host and one for what the chip found by itself. In both, the reply may change at the same 40 positions, from 24 steps before the fall of the host's clock to 15 steps after it; the host reads one bit just before them and the next bit just after them.](fig/fig20_pelwin.png)

*Measured with the submitted RTL in an FPGA, at 1.125 MHz. \
Position 0 is the fall of the host's clock, and one position is 20 ns. \
A script on a PC and then the chip by itself found the same 40 positions; each read of the host falls in the remaining 4.4 positions of its clock period. \
The middle of the range lies 4.5 positions before the clock's fall because signals take time between the two boards.*

**The host sweeps first, then the chip searches.** On 2026-12-24 the host was an STM32G474 running our own firmware, an SPI host that samples in hardware. \
First a script on the PC set fixed offsets, and the host noted at which ones it read the reply right. \
That result was time-stamped as the prediction, and then the chip searched by itself, twice. \
The verdict is `AUTO2_JUDGE AGREES`: at 1.125 MHz -24 to +15 in both runs, as the host had measured; at 562.5 kHz -46 to +37 in the first run and -46 to +38 in the second, within the one clock that had been registered ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224)). \
The script tried 28 offsets at 1.125 MHz (every one from -28 to -18 and from +11 to +24, and -10, 0 and +5) and 25 at 562.5 kHz (every one from -50 to -40 and from +34 to +46, and 0), 48 reads at each.

![Two clock speeds. At 1.125 MHz a PC script found, and the chip found in both runs, the same 40 positions, from 24 steps before the fall of the host's clock to 15 after it. At 562.5 kHz the script found 84 positions, from 46 before to 37 after; the chip found the same 84 in run 1 and 85 in run 2, which ended one step later, at 38.](fig/fig21_k3b_v4.png)

*At both clock speeds the chip, trying offsets by itself, found the range in which the host reads its reply right, the same as a script on a PC had found with the same host. \
Only the second run at the slower clock ended one step (20 ns) later, inside the tolerance of one step that was fixed before the run.*

**The host hides its timing.** On 2026-12-25 the same host drew the length of its bit and the moment of its read at random and sealed them with SHA-256 before each search; the seal was opened only after the chip had answered ([both runs, with figures](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it)). \
In 10,000 trials both ends lay within 2.5 clocks (50 ns) of where the sealed numbers put them in all 9,388 with a true seal, and the answer did not fit in any of the 612 in which the host had sealed false numbers ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)). \
A second run of 5,000 trials hid only read moments near the rise of the host's clock, where an ordinary SPI host reads: 4,657 of 4,657 and 343 of 343. \
There the late end came up to 4.3 clocks (about 85 ns) late, inside the wider limit of 4.5 clocks that had been registered for it ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)). \
Two fixed delays were taken from 64 open trials before each run, so the runs show the chip following the host, not the absolute delay. \
You can hide the two numbers yourself: [a page for the browser](demo/README.md) runs the same program on the chip's Verilog, translated into JavaScript.

**Eight hours.** The search against the host of 2026-12-24 ran for eight hours, in five parts between 2026-12-24 21:07 and 2026-12-25 07:43: 47,522 searches, none wrong, and 47,063,000 repeated reads of the result without a difference ([evidence](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225)). \
The ends stayed within one clock of the host's own sweep. \
At 562.5 kHz the late end was +37 in three searches of four and +38 in the rest.

**Against a vendor's SPI controller.** On 2026-12-25 the host was the built-in SPI controller of the Zynq device around the FPGA, run by the vendor's unmodified driver. \
The controller's own sweep gave -22 to +25 clocks at 51.2 clocks per bit and -48 to +50 at 102.4, and the chip's search found the same ends within one clock (`AUTO2_JUDGE AGREES`; no wire leaves the device; [evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225)).

**On I2C** the search ran on 2026-12-25 against the built-in I2C controller of the Zynq device around the FPGA, run by the vendor's unmodified driver ([evidence](../evidence/board_i2c_window_27f8cb46_20261225), [firmware](../fpga/zcu104_demo/i2c_auto/README.md), [figure](board/README.md#the-same-search-on-i2c)). \
The host reads eight registers and writes them back, 48 times, and is not told why. \
The chip sends the last four bytes of each read with every SDA edge at the predicted SCL fall plus an offset, and learns from the write-back which offsets work. \
From three speeds that were measured first we wrote down a rule: this controller reads SDA 4/22 of a period before SCL falls, plus 30 ns. \
The registered run then used the 72 other speeds between 101 and 379 kHz that the driver can set, with 100 searches at each. \
All 7,200 answers for the early end, which tells when the controller reads, were within one clock of the controller's own sweep, and the sweep was within 0.83 clock of the rule. \
The late end lies within the chip's reach at the seven fastest speeds only, 325 to 379 kHz: there the answers were the same as the sweep's, and at the other 65 the chip reported the end as out of reach. \
Both controls came out as planned: when the host spoiled some of its answers, the chip's result moved with them, and with the launcher unused the chip found no end. \
No wire left the device in this run, and faster I2C (1 MHz) was not tried.

**On I2C over wires** the same firmware met an outside host on 2026-12-26: the I2C controller of an STM32G474 microcontroller, run by our own program, with SCL and SDA on a breadboard and 1.5 kOhm pull-ups ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)). \
At 72 settings of the host's clock, 115 to 355 kHz, in 2,863 of 2,880 searches the ends were within one clock of the host's own sweep, and in the other 17 within two; the late end is within the chip's reach at 36 of the settings. \
This host is stricter than the Zynq's controller: a change of SDA while SCL is high spoils the byte. \
So the early end lies 0.26 to 0.28 us before the fall of SCL at every speed, and the late end at its rise. \
The chip was not told; it found the other window with the same firmware. \
The settings and the ends were written down and time-stamped before the run, after two shorter measurements had shown how this host behaves.

**On CAN** the program on the other side does not have to help ([evidence](../evidence/board_can_sp_27f8cb46_20261225), [firmware](../fpga/zcu104_demo/can_auto/README.md), [figure](board/README.md#on-can-the-other-side-needs-no-program)). \
Every CAN receiver answers a frame with one bit, the acknowledge. \
A controller that reads this bit goes on with the next frame; one that does not read it sends an error flag and the same frame again. \
The chip takes the place of the receiver and moves the start and the end of this bit in steps of 40 ns; one search takes about forty such trials. \
It is told the bit rate and nothing else, and it uses timers, not the launcher. \
It gives five numbers: (1) the earliest and (2) the latest end at which the bit is still read, (3) the latest start at which it is still read, (4) how far the read point moves when the bit starts late (the controller's jump width), and (5) the latest start that does not move it (its time quantum, less a fixed delay). \
On 2026-12-25 the sender was the built-in CAN controller of the Zynq device around the FPGA, run by the vendor's unmodified driver, and its program did nothing but send random frames. \
The registered run took 72 settings that had not been used before, six at each of 12 bit rates from 103 to 335 kbit/s, with 100 searches at each. \
At one bit rate the chip is told the same ten bytes for all six settings, so only the controller can make its answers differ. \
Every one of the 7,200 answers for the read point was within 56 ns of the value that the registers give, and the mean of each setting within 20 ns; the shortest time quantum in the plan is 213 ns. \
The jump width was within 88 ns and the quantum within 54 ns. \
From the five means and the bit rate, the four values in the controller's registers came out right at 72 of 72 settings; a single search gave them in 7,062 of 7,200 cases. \
In 1,186,904 frames none was lost or doubled, and no error followed an ordinary acknowledge. \
Both controls came out as planned: told a time that was 160 ns wrong, the chip gave an answer 160 ns off, and without a search there was no error. \
What it does not show: no wire left the device, so there was no transceiver; one controller design; both clocks come from one source; 500 kbit/s and more was not tried; and the chip has to be the only receiver.

The same search also ran against the host of an SD card, against ARM's debug probe over SWD and JTAG, and against UART receivers ([table](writeup.md#is-the-answer-true)).

As I2C controller, stepping the offset and judging each step on the chip is shown in simulation only: `margin_i2c.pe` steps its own SDA edge as I2C controller and writes the target's window into the data memory as an eye and a shmoo ([docs/margin.md](margin.md)). \
Built on the same idea, also in simulation: `can_dist.pe` finds another CAN node's sample point by disturbing its frames ([docs/can_dist.md](can_dist.md)), the `inject_*.pe` files put a chosen error at a chosen bit ([docs/inject.md](inject.md)), and rule checkers are generated from one timing table per protocol ([docs/spec_tables.md](spec_tables.md)).

Finding a timing margin by a sweep is not new, and other entries to this competition do it too. \
What is different here is the side (a device's place, against an unmodified vendor host), a reply edge that can come before the host's edge, and the prediction committed before the run. \
Entry by entry: [docs/novelty.md](novelty.md#the-measuring-idea).

### With and without the launcher

**The search does not need the launcher: a longer program does the same.** \
We wrote the same search again without any launcher instruction: the program measures how long a bit lasts and counts clocks from the fall one bit earlier. \
On 2026-12-25 the two versions took turns on the board, 5,000 hidden settings each, against the same STM32G474; the plan, with "the same" as its prediction, was stamped before the run ([evidence](../evidence/board_launcher_compare_c16c4d8b_20261225)).

| | With the launcher | Without it |
|---|---|---|
| Harts | 1 | 2 |
| Program | 274 words | 751 words |
| Board: sealed trials answered right (true settings within 50 ns at both ends, false ones noticed) | 5,000 of 5,000 | 5,000 of 5,000 |
| Board: error of the host's read moment, mean and largest | 5.6 and 27.8 ns | 5.4 and 22.3 ns |
| Board: the same worked out from the early end | 5.8 and 32.2 ns | 7.3 and 32.1 ns |
| Simulation: largest error of a placed edge | 0.9 clock | 0.9 clock well before the fall, 3.3 clocks around it |
| Simulation: shortest bit, firmware as on the board | 35.8 clocks | 27.4 clocks |
| Simulation: shortest bit, fastest programs, one hart each | 14.2 clocks, 409 words | 14.2 clocks, 964 words |

So what the launcher saves is program: about two thirds of the words in the board firmware, which also needs a second hart without it, and more than half in the fastest programs. \
The shortest bit of the two fastest programs is the same, 14.2 clocks ([both programs](../evidence/sim_without_launcher_20261225#the-shortest-bits-two-programs)). \
The limit of 35.8 clocks comes from the subroutine calls of our board firmware, not from the launcher; the program without it did better there. \
With an uneven host clock the program did better in simulation: when every bit was up to 28 ns longer or shorter, the launcher put an end up to 3.3 clocks too close and the program at most 1. \
A clock that stops for several microseconds inside a transfer defeats both. \
Not tried: an RP2040. \
The simulations and their controls: [evidence](../evidence/sim_without_launcher_20261225).

### Finer than a clock: calibrated delay lines

![Delay lines between the chip logic and pins P0 to P3, and a waveform in which the output edge is moved by taps, about 25 in one 20 ns clock](fig/fig18a_delay.png)

*A delay line between the chip logic and each of the pins P0 to P3 moves an output edge in small steps (taps); without it an edge leaves only at a clock edge, every 20 ns. \
On an input the effect is the opposite: the chip samples the pin at an earlier instant.*

The launcher's step is one clock, 20 ns. \
The delay lines `u_dly` add a step of about a nanosecond on four pins, as hardware and firmware together:

- **Hardware delays.** \
  P0 to P3 each have three chains of 46 taps: for the output bit, for the enable and for the input. \
  An output edge can leave up to 46 taps after the clock edge; an input line makes the pin look later, so the sampling instant moves earlier. \
  The output and enable lines of a pin always take the same tap, so the pad rule above holds behind them.
- **Hardware measures.** \
  A tap is two delay cells, 0.54 ns in the fast corner and 1.19 ns in the slow one by the library, so a tap number alone says little. \
  A further chain of the same taps is sampled one clock after an edge entered it. \
  The chip repeats this once in 64 clocks. \
  The count, `cal`, is how many taps one clock is on this chip at this moment (`dlyr.cal`). \
  Outside 12 to 45 the chip bypasses a line once its input has been still for three clocks; a line whose input keeps changing keeps its tap until it pauses ([docs/dly.md](dly.md#calibration)). \
  With the layout delays of the final netlist `cal` is 36 or 37 in the fast corner, 8 below the top of the range ([docs/dly.md](dly.md#calibration)).

  ![Three rows of 46 taps with the part an edge passes in one clock: 37 taps in a fast chip, 25 in a typical one and 16 in a slow one, so one tap is about 0.5, 0.8 or 1.2 ns](fig/fig18b_count.png)

  *How long a tap is depends on the chip, its voltage and its temperature, so the chip sends an edge down a row of 46 taps and counts how many it passes in one clock. \
  The counts are from RTL simulation with the delays of the cell library; with the delays of the final layout the count is 36 or 37 in the fast corner and 15 in the slow one.*

- **Firmware decides.** \
  A program turns taps into time with `tap x 20 ns / cal`, or trains: it sweeps the tap of a line over one clock, counts wrong bytes of a known pattern at each tap, and sets the middle of the longest run without errors. \
  `firmware/dly_train.pe` (220 words) does this, reports the eye to the host, and before each transfer moves the tap in proportion when `cal` has drifted or asks for a new training.

  ![Delay settings 0 to 25 with the result of the test bytes: wrong for 0 to 4, right for 5 to 19, wrong for 20 to 25; the firmware keeps setting 12, the middle](fig/fig18c_train.png)

  *Training: the firmware tries every delay setting within one clock, sends known test bytes at each, and keeps the middle of the longest run that came back right. \
  The settings are one example from simulation (typical corner, data valid for 12 ns).*

- **Off by default.** \
  After reset every line is bypassed. \
  A firmware that never uses `dlyw` runs as before: in ten test modules, run on an earlier version, the record of every pin at every clock is the same file with and without the block.
- **Finer USB edges.** \
  The full-speed transmitter is on a 10 ns grid, so its transitions are 0, 3.33 or 6.67 ns late. \
  With bit 6 of delay line register 0 set, the lines of D+ and D- take a tap for every transition (none, `cal / 6` or `cal / 3`, written by the firmware) and all transitions land on one grid: 0.52 ns of error instead of 6.67 ns over a whole enumeration, in RTL simulation with the delay model, inside the source jitter limits of the specification at the chip core's pins ([docs/usb_fs.md](usb_fs.md#fine-edges-with-the-delay-lines-branch-int5-part-d2)). \
  With the delays of the final layout and the Protocol Block firmware the largest error between two edges is 0.400 ns with fast, 0.584 ns with typical and 1.220 ns with slow silicon (paired 1.040 ns; the test's own bound is 1.0 ns), inside TDJ1 and TDJ2 of the specification in all three ([evidence](../evidence/sdf_tap_4ea9936d_20261224)). \
  With slow silicon one tap of the output lines is 1.17 to 1.29 ns long, so the steps are coarser there. \
  The Tiny Tapeout multiplexer, the pads and a real host are not in that result.

Behind it: the tests of `test_dly` (11 in RTL simulation, 2 only at gate level with SDF), 27 planted bugs that those tests and the lockstep catch, 4 tests of `test_dly_train` with 13 planted bugs, and claims in the power-on proof. \
The RTL simulation uses a delay model (770 ps per tap unless a test sets another). \
The final layout of the RTL in `src/` (46 taps per line) meets timing with every delay cell in place ([evidence](../evidence/physical_v4_9cae4381_20261223)), and its netlist `4ea9936d` is proved equivalent to the RTL ([evidence](../evidence/gl_equiv_4ea9936d_20261223)). \
That netlist was simulated with its delays in three corners: the two SDF tests of `test_dly` pass, and a tap is 0.51 to 0.53, 0.75 to 0.78 and 1.18 to 1.25 ns (fast, typical, slow; mean per tap of each of the eight input lines, both edges; [evidence](../evidence/sdf_tap_4ea9936d_20261224)). \
Mismatch between the chains of one chip is not in these numbers. \
Details and limits: [docs/dly.md](dly.md).

## 9. Protocols

183 firmware files in [`firmware/`](../firmware), with one page per protocol or family in [`docs/`](.) (99 pages) that gives pins, host commands, timing, limits, tests and the planted bugs the tests must catch. \
`firmware/` also holds the 16 control copies of the second draw, round 4 in the records (15 with a planted bug and 1 with a changed time constant, listed in [`firmware/controls_r4.txt`](../firmware/controls_r4.txt)), which are not in this count. \
Every firmware is checked in simulation; [protocols.md](protocols.md) names, per page, the FPGA board runs with their RTL and other side, and the replays of recorded inputs on the submitted RTL in the FPGA, which have no other side.

| Family | Protocols (page) |
|---|---|
| Serial basics | [UART](uart.md) · [SPI](spi.md) · [I2C](i2c.md) · [I2C sniffer](i2c_sniff.md) · [I2C device maps: EDID, QSFP, IPMB](i2c_maps.md) · [SMBus](smbus.md) · [PMBus](pmbus.md) · [I3C](i3c.md) · [I2C-to-UART bridge](bridge.md) · [HDLC](hdlc.md) · [SLIP, PPP](slip_ppp.md) · [MIDI](midi.md) |
| Debug and programming | [JTAG](jtag.md) · [JTAG TAP](jtag_tap.md) · [cJTAG](cjtag.md) · [SWD](swd.md) · [SWD multi-drop](swd_md.md) · [SWO](swo.md) · [UPDI](updi.md) · [AVR ISP](avrisp.md) · [PIC ICSP](picicsp.md) |
| USB and Ethernet | [USB low speed](usb_ls.md) · [USB full speed](usb_fs.md) · [USB PD](usbpd.md) · [10BASE-T: ARP, ping, UDP](net.md) · [RMII](rmii.md) · [MDIO](mdio.md) |
| Automotive | [CAN](can.md) · [LIN](lin.md) · [K-Line](kline.md) · [J1850](j1850.md) · [J1708](j1708.md) · [SENT](sent.md) · [PSI5](psi5.md) |
| Industrial, building, avionics, space | [Modbus slave](modbus.md) · [Modbus master](modbus_master.md) · [PROFIBUS](profibus.md) · [IO-Link](iolink.md) · [DALI](dali.md) · [DMX512](dmx.md) · [RDM](rdm.md) · [KNX](knx.md) · [SDI-12](sdi12.md) · [ARINC 429](arinc429.md) · [MIL-STD-1553](mil1553.md) · [SpaceWire](spacewire.md) · [DCC](dcc.md) |
| Platform management | [PECI](peci.md) · [AVSBus](avsbus.md) · [SGPIO](sgpio.md) · [RFFE](rffe.md) |
| Memories and devices seen from the bus | [24LC02 EEPROM](eeprom24.md) · [24LC256, FRAM](eeprom256_fram.md) · [93LC46](eeprom93.md) · [W25Q flash](w25q.md) · [W25Q quad](w25q_quad.md) · [SD card, SPI](sdspi.md) · [SD card, SD bus](sdnative.md) · [TMP102](tmp102.md) · [1-Wire](onewire.md) · [SHT1x sensor, host side](sht1x.md) · [ZACwire (TSic sensors), reader](zacwire.md) · [DS18B20](ds18b20.md) · [PCA9555](pca9555.md) · [nRF24L01+](nrf24.md) · [ISO 7816 smart card](iso7816.md) |
| Encoders and motion | [SSI, BiSS](ssi_biss.md) · [EnDat](endat.md) · [A/B/Z](abz.md) · [Servo, fan PWM](servo.md) · [DShot](dshot.md) · [XY2-100](xy2.md) · [S.BUS, CRSF](rcser.md) |
| Audio, video, light | [I2S](i2s.md) · [S/PDIF](spdif.md) · [PDM](pdm.md) · [VGA](vga.md) · [Display drivers](display.md) · [WS2812](ws2812.md) · [APA102, SK6812](led.md) |
| Human interface and consumer | [PS/2](ps2.md) · [ADB](adb.md) · [Game pads](gamepad.md) · [Keypad](keypad.md) · [Wiegand](wiegand.md) · [HDMI-CEC](cec.md) · [Infrared: NEC, RC-5](ir.md) · [Infrared: RC-6, SIRC, JVC](ir2.md) · [Qi](qi.md) · [433 MHz OOK](ook.md) · [Morse](morse.md) |
| Time | [DCF77, IRIG-B](timecode.md) · [NMEA, PPS](nmea_pps.md) |
| Generated from a table | [`tools/pegen.py`](pegen.md): WS2812, NEC and DALI transmitters from a table of line levels |

**The protocols the brief names** (UART, SPI, I2C, USB, 10 Mbit Ethernet, JTAG, SWD, PS/2, CAN), each with what the chip does, its tests, what ran on a board and its limits, are in one table: [docs/brief.md](brief.md). \
In short: all nine are firmware, USB full speed and 10BASE-T on the Protocol Block, with tests in the full regression. \
With the submitted circuit in an FPGA, all nine ran over real wires: UART, SPI, I2C and CAN with the units of an STM32G474 ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)), SWD and JTAG with a debug probe that runs ARM's code ([evidence](../evidence/board_dap_c16c4d8b_20261227/README.md)), PS/2 with the STM32G474 ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)), and USB full speed ([evidence](../evidence/board_usb_kd240_f5010159_20261228/summary.md)) and 10BASE-T ([evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)) with a PC.

### Flexibility: a new protocol is only firmware

Between two commits, `f08b33c` and `f34eee1`, 110 firmware files were added and `src/*.v` did not change (`src_v_sha256` `9cff5bae` for both). \
The author chose those protocols; a procedure takes that choice away: the RTL is frozen under a tag, a public source of random numbers draws the protocols, and they are written as firmware only ([docs/flexibility.md](flexibility.md)). \
It **has been run twice with protocols that exist**, and twice more with protocols that did not. \
Of 8 protocols drawn from drand round 6723326, all 8 pass their tests; for three of them the test model was corrected after its results had been seen, without a change of the firmware ([what changed](verification.md#rules-changed-after-results-were-seen), [results](flexibility.md#first-draw-round-3-in-the-records)). \
Of 6 protocols in a second draw, all 6 pass (73 of 73 frozen tests, [results](flexibility.md#second-draw-round-4-in-the-records)). \
The draws were made with earlier versions of the circuit; the same tests pass on the submitted one ([regression](../evidence/regression_r6_8c316b21_20261225)), and five of the protocols also ran over real wires with it ([record](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)). \
A list that is not ours was taken whole as well: of sigrok's 60 decoders that read wires directly, 48 read what the chip sends ([all 60](../heldout/sigrok_list/README.md)). \
A public lottery put together twelve protocols that did not exist when the circuit was frozen, and AI agents that had not seen the chip wrote them down: with firmware alone, all 12 pass all their tests ([all twelve](../heldout/invented/README.md)), and so do [five faster ones](../heldout/invented_fast/README.md) from a later draw. \
Protocols faster than a few ticks per bit do not fit in firmware that moves each bit itself; USB full speed, 10BASE-T, RMII and SpaceWire run on the Protocol Block.

## 10. Verification

![Verilog code, gates, layout and FPGA board, each with its checks and the kind of mistake each check catches; copies with a planted bug must fail the tests and proofs](fig/fig11_verif.png)

*Each form of the design has its own checks, and each check catches a different kind of mistake. \
On the FPGA board the circuit runs in an FPGA. \
The equality proof is made on the final netlist, after place and route.*

Every result in this table is on the submitted design. \
[docs/verification.md](verification.md) states each claim with the strength of its evidence and what it covers.

| Question | Check | Result | Details |
|---|---|---|---|
| Does every program speak its protocol? | simulation of the whole chip with each program (cocotb) | 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped (the reason of each is in the evidence's `summary.tsv`), commit `e2efae78`, 2026-12-25 | [evidence](../evidence/regression_r6_8c316b21_20261225) |
| Is it the same on another computer? | the same runs on servers of GitHub (`test_all`, run 51777783606) | 238 runs, 1,475 tests, 1,434 pass, none fail, 41 skipped, each with the outcome of the run above and to the same simulated nanosecond; `test_mbus_300` is left out (longer than a hosted job may take) | [evidence](../evidence/ci_test_all_51777783606) |
| Do models that we did not write agree? | `cocotbext-uart`, `-spi` and `-i2c` as the other side | 14/14: 7 sessions pass, and each of 7 planted faults is seen by the model | [docs/thirdparty.md](thirdparty.md) |
| Would the checks notice a mistake? | errors planted on purpose, one at a time (`test/controls*.sh`) | 477 of 477 caught | [evidence](../evidence/controls_e80d7aa8_20261225) |
| How many changes of the circuit do the tests notice? | mutation testing, a sample from every file of `src/` | 1,652 mutants of every file of `src/` (seed 7, a cap per module): 1,363 killed, 16 equivalent (all proven formally), raw 82.6 %, adjusted 83.4 %, both lower bounds (252 survivors with infected cases not run); after that run further tests caught 200 of the 287 that it did not catch, 75 are proven equivalent and 4 are in a module that the chip does not use; 8 are open, because no document says which behavior is right; measured on `042dc351`, whose `src/` and `macro/` are this tree's; the six test files and the one test added since were not run | [docs/mutation.md](mutation.md#fifth-campaign-v4-src-8c316b21) |
| Does every instruction do what the manual says? | proof from any state, against a model written from the manual | all 65,536 words on both harts of a core, 24 of 24 proofs; of 195 changed circuits the proof noticed 190; 5 change nothing that a program could notice | [evidence](../evidence/isa_proof_8c316b21_20261227/README.md) |
| Can one program disturb another? | proof without a depth bound, every hart against the other three | 549 and 331 claims between the cores, 75 and 74 inside a core, each proved in two ways; <!-- num:nonint_controls -->63<!-- /num --> of 63 controls (planted faults and left-out shared signals) caught by a run that breaks a claim | [evidence](../evidence/noninterference_8c316b21_20261225) |
| Do the blocks keep their rules? | 30 formal scripts: power-on and stopped-hart safety, the SRAM self test, the pad register, the launcher, the Protocol Blocks, the capture, the queues, the tick generator and others | 26 of the 30 pass as whole scripts; three (`su`, `su_rxn`, `su_adv0`) are proved in parts; the isolation of the two cores from reset is checked for 44 clocks (the proof above has no such bound).<br>No property has a counterexample. Where a script checks only a bounded depth, its record says so | [eight](../evidence/formal_src_8c316b21_20261223), [two](../evidence/formal_iso_pel_v4_20261224) and [twenty](../evidence/formal_rest_8c316b21_20261224) scripts, [section 3](verification.md#3-formal-proofs) |
| Is the layout the same circuit as the source? | proof that the final netlist (MD5 `4ea9936d`) equals the RTL, SRAM macros cut out | proved in 6,319 s; of 15 copies with one cell changed, the proof script rejects 12 with a trace and leaves 3 undecided; of the 14 counted copies (`swap_shmwe` is left out, as registered), all are caught, 12 by the script and 2 by a replay from reset, a rule set after the script's result ([what changed](verification.md#rules-changed-after-results-were-seen); [evidence](../evidence/gl_equiv_4ea9936d_20261223/mutants_4ea9936d/README.md)) | [evidence](../evidence/gl_equiv_4ea9936d_20261223) |
| Does the layout work with its real delays? | simulation of the final netlist, without delays and with those of three corners | `test/test.py` 19 of 19 without delays, and with the SDF of each of the three corners; with SDF, 21 tests of six other modules in three corners, 63 of 63 verdicts pass; six more tests of those runs are not counted (three read the RTL hierarchy, which the netlist does not have, three return at once at gate level; `not_counted.txt`); the two delay line tests in each corner.<br>The fine USB edge test of the Protocol Block firmware: fast PASS (consecutive 0.400 ns), typ PASS (0.584 ns), slow above the test's own bound of 1.0 ns (consecutive 1.220 ns, paired 1.040 ns; inside TDJ1 and TDJ2; a slow-corner tap of the output lines (1.17 to 1.29 ns) is longer than the bound, and the 3 and 5 taps the firmware picks with `cal` 15 err in opposite directions) | [zero delay](../evidence/gl_test_4ea9936d_20261223), [taps and USB](../evidence/sdf_tap_4ea9936d_20261224), [SDF](../evidence/gl_sdf_test_4ea9936d_20261224), [other modules](../evidence/gl_sdf_rest_4ea9936d_20261224) |
| Does a program keep its deadlines? | `tools/petime.py`, a calculation from the program text | the 183 firmware files of the submitted tree ([evidence](../evidence/petime_v4_20261225/summary.md)): `PASS` 57, no deadline 43, `VIOLATION` 3 (two false alarms and one meant), `UNDECIDED` 73 (not a pass), and 7 files that the tool cannot read; with every setting at 0, `PASS` 61, `VIOLATION` 5 (two more programs with a period of 0, which their pages forbid) and `UNDECIDED` 67 | [docs/petime.md](petime.md) |
| Does it work with real devices? | the same RTL in an FPGA at 50 MHz | all nine protocols that the competition names ran over real wires, with a microcontroller's own units, a debug probe or a PC at the other end | [table and figures](board/README.md) |

Three points about method:

- **A check that cannot fail shows nothing.** \
  Tests and proofs come with broken variants (a wired AND made "high wins", an `adc` without carry, a tap mapping off by one) that must fail.
- **Who judges the pins.** \
  In 103 of the 116 test modules that were read for this in November 2026, the pins are judged by a model that does not share the firmware's reading of the bus, in 13 by a model of the same author ([docs/evidence_grades.md](evidence_grades.md)). \
  Outside decoders and real devices judge many protocols as well ([sigrok's decoders](../heldout/sigrok_list/README.md), [boards](board/README.md)).
- **Evidence with hashes.** \
  [`evidence/`](../evidence) holds the logs of the runs this page cites, with a receipt each and the SHA-256 of every file (`tools/evidence_check.py` recounts them). \
  `tools/ledger_check.py` compares the numbers of this page and of `docs/` with [docs/ledger.yaml](ledger.yaml), which names the raw file behind each number or marks it as kept outside the repository.

## 11. Physical implementation

![Five steps from Verilog code to gates, layout, checks and the GDS file for the factory](fig/fig12_phys.png)

*Synthesis turns the Verilog into gates, place and route gives every gate its place and its wires, and the layout must pass every check before it can be made. \
The pictures are symbols, not the real layout; the five orange blocks stand for the SRAM macros.*

The design is hardened with the Tiny Tapeout IHP flow (LibreLane): by the official flow on GitHub (run 51475500121: GDS, precheck 10 of 10, gate-level test 19 of 19, worst setup slack 1.634 ns, worst hold slack 0.078 ns), and locally in the flow's container with LibreLane 3.1.0rc1 and the PDK of the official actions.
The local run of the final layout of the RTL in `src/`:

| Item | The final layout of the RTL in `src/` (local) |
|---|---|
| Setup worst slack (slow corner) | 1.674 ns |
| Hold worst slack (fast corner) | 0.079 ns |
| Max slew, capacitance and fanout violations | 0, 0, 1 (one clock tree leaf buffer drives 9 cells; the library's default limit is 8) |
| Utilization (of it standard cells) | 80.7 % (74.4 %) |
| LVS, routing DRC, antenna, illegal overlaps | 0, 0, 0, 0 |
| Precheck (KLayout DRC and the Tiny Tapeout checks) | passes locally ([evidence](../evidence/layout_v4_local_9cae4381_20261223)); 10 of 10 on the layout of the official flow ([evidence](../evidence/official_ci_v4_51475500121)) |
| Gate-level simulation of the netlist | `test/test.py` 19/19 ([`evidence/gl_test_4ea9936d_20261223`](../evidence/gl_test_4ea9936d_20261223)) |
| Flow setup | `src/config.json` of this tree, with a user SDC |
| Evidence | [`evidence/physical_v4_9cae4381_20261223`](../evidence/physical_v4_9cae4381_20261223) |

Clock 20 ns (50 MHz) in three corners: fast 1.32 V -40 C, typical 1.20 V 25 C, slow 1.08 V 125 C. \
`src/config.json` uses a user SDC (`pe_dly_pnr.sdc` for place and route, `pe_dly.sdc` for signoff) that excepts the paths through the bypass multiplexers and the calibration chain of the delay lines; the official flow runs with it; the organisers (Jane Street) confirmed on 2026-11-21 that a user SDC is taken this way and replaces the default constraints. \
The final netlist (MD5 `4ea9936d`) is proved equivalent to the RTL ([evidence](../evidence/gl_equiv_4ea9936d_20261223)) and was simulated with its layout delays in three corners ([section 10](#10-verification)).

`tools/hard_gate.py` reads a run's reports and fails it on the problems the flow lets through as warnings: a resolved setup that differs from the committed one, a netlist of another source tree, slew or capacitance violations on SRAM macro pins, fanout violations outside the clock tree leaves, a slow macro clock pin.

RMII at 100 Mbit/s is a simulation result: on a chip it depends on the delays of the Tiny Tapeout clock input and output paths, which are not in this block's timing analysis ([docs/rmii.md](rmii.md)).

**Magic DRC.** \
Magic's technology file for this process has no exceptions for the SRAM macros, so it flags their inner layout. \
The final layout has 426,605 items and no illegal overlap, all inside the five SRAM macro boxes ([evidence](../evidence/physical_v4_9cae4381_20261223)). \
`src/config.json` keeps the flow from stopping on them; the signoff DRC is the KLayout deck of the precheck, which passes.

**Power and pins.** \
The static IR analysis of the final layout (typical corner, vectorless, the block's own grid without the Tiny Tapeout power switch) gives 27.6 mW and a worst drop of 1.43 mV ([evidence](../evidence/physical_v4_9cae4381_20261223)). \
Both are explained, with their limits, in [docs/verification.md, section 11](verification.md#11-what-is-not-verified).

![The final layout, 1.72 mm by 0.71 mm. Along the lower edge the five memories: program and shared memory of core 0, capture memory, shared and program memory of core 1. Above and between them every flip-flop in the color of its block: core 0 947, Protocol Block 0 1,757, core 1 679, Protocol Block 1 589, delay lines 214, capture 147, edge launcher 106, everything else 642.](fig/fig17_die.png)

*The final layout, to scale. \
One colored mark is one flip-flop (one stored bit), drawn where the tools placed it; its color is the block it belongs to, read from the names in the netlist ([table and script](fig/src/die)). \
The edge launcher takes 106 of the 5,081 flip-flops.*

**[Run this layout in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/gates.html):** the page computes its logic cell by cell (45,300 cells, without delays), lights up the ones that switch, and lets you break one ([what runs in it](demo/README.md#run-the-finished-layout)).

The five macros take 295,275 um2, about a quarter of the core area. \
The block is 1724.16 x 710.64 um. \
The macros stand 15.12 um above its lower edge, those of core 0 on the left, those of core 1 on the right and the capture memory between them; all 43 signal pins are on the upper edge, at its left end. \
They stand in one row at a spacing that is a multiple of the pitch of the block's power stripes, so the same vertical stripes pass through the power columns of every macro ([docs/architecture.md, Memory choice](architecture.md#memory-choice)).

**How the memories get their power.** \
Each memory has a supply for its logic (`VDD!`), one for its cells (`VDDARRAY!`) and ground, all on Metal4. \
Stripes over the full height of the block run through its ground columns and through the four `VDD!` columns in its middle. \
They are power pins of the block, so the grid of the whole chip reaches them from above. \
The `VDDARRAY!` columns have no such pin. \
They are fed inside the block: the pieces of stripe over them are joined to the four `VDD!` stripes by a strap on Metal3 below each memory. \
`src/pdn_cfg.tcl` draws all of this itself, in place of the step `ExtendPowerStripes` of Tiny Tapeout's SRAM example, and stops the flow when a supply pin of a memory is not reached. \
The LEF files of the memories are the unchanged ones of the PDK. \
The layout matches its netlist in LVS, and the power report says that all shapes of both supplies are connected ([report](../evidence/physical_v4_9cae4381_20261223/irdrop.rpt)). \
We described this connection to the organisers. \
On 2026-12-14 they called it reasonable and said that Tiny Tapeout has the last word; if a change of the power grid is asked for, it can be made after the deadline. \
Two of these parts are named "experiment" in the comments of `src/pdn_cfg.tcl`; the submitted layout uses both.

The metrics and reports of the final layout are in [`evidence/physical_v4_9cae4381_20261223`](../evidence/physical_v4_9cae4381_20261223), its gate-level test in [`evidence/gl_test_4ea9936d_20261223`](../evidence/gl_test_4ea9936d_20261223).

## 12. Conditions of use

| Item | What to keep to |
|---|---|
| Pins and levels | 8 protocol pins, a grid of 20 ns (finer through the delay lines), logic levels only.<br>RS-485, CAN and the like need a transceiver |
| Speed | A program that moves each bit itself sends up to about 3 Mbit/s; faster buses use the Protocol Block, one in each core |
| Search for a host's window | The host's clock runs evenly inside a transfer.<br>A host that changes its clock resets the chip first ([launcher](architecture.md#predictive-launcher)) |
| Reset | The host sends a soft reset before the first start |
| Clock | High for 45 to 55 % of the time, for the half-clock outputs of the Protocol Block.<br>For 10BASE-T the clock comes from an oscillator within 100 ppm |
| Queue to the host | `txb.nb` tells a program that the queue is full.<br>A program that has to wait until the host has read everything uses a wire from `uo[1]` to a free input `ui[7:3]` |
| Tail bits of a received frame | The program reads each tail word before the next frame ends ([pblock.md](pblock.md)) |
| `.h` pin writes, conflict flags, short select pulses | [errata.md](errata.md) says how to use them |

Thirteen questions a reviewer may ask: [docs/faq.md](faq.md).

## 13. Repository and how to run it

| Folder | Content |
|---|---|
| [`src/`](../src) | RTL (Verilog; two files are port-only views of the SRAM macros) and the flow setup |
| [`firmware/`](../firmware) | 183 programs; `firmware/gen/` holds the generated ones with their tables |
| [`tools/`](../tools) | `peasm.py` assembler, `petime.py` static deadline check, `peiss` reference model, `pegen.py` and `specgen.py` generators, mutation scripts; checks of the repository itself: `ledger_check.py`, `evidence_check.py`, `doclinks.py` (with <!-- num:doclinks_historical -->27<!-- /num --> known paths of earlier revisions, or named as absent by the verbatim session documents of the fourth blind round, in `tools/doclinks_historical.txt`), `ci_shards.py`, `hard_gate.py` |
| [`host/`](../host) | `pehost` host library for the Tiny Tapeout demo board (MicroPython) and a 15-step bring-up script, checked in simulation, not yet run on a board |
| [`test/`](../test), [`formal/`](../formal), [`cosim/`](../cosim) | cocotb tests and planted-bug scripts; properties, proof scripts and logs; co-simulation with Xilinx AXI IIC and AXI Quad SPI |
| [`fpga/`](../fpga), [`evidence/`](../evidence) | FPGA builds, board scripts and predictions written before board runs; run logs with receipts and hashes |
| [`spec/`](../spec), [`heldout/`](../heldout), [`macro/`](../macro) | Timing tables for the generated judges; candidates for the held-out draw; the SRAM macro views of the PDK |
| [`docs/`](.) | One page per protocol and the pages below |

```sh
python3 tools/peasm.py firmware/uart.pe -o /tmp/uart.hex  # prints: 23 words, hart1=12
sudo apt install iverilog                                # Icarus Verilog (the RTL runs used 11.0)
pip install -r test/requirements.txt                     # cocotb 2.0.1, test/README.md
(cd test && make -B)                                     # test.py, 19 tests, 3 to 17 minutes, depending on the computer
python3 tools/ci_shards.py runs test_su test_mbist       # the make command of each module (test_mbist has a test bench of its own)
python3 tools/ci_shards.py run test_su test_mbist        # run them (about a minute each); logs and results.xml in test/out/
python3 tools/ci_shards.py run --all                     # every module, one after another: about seven days of test time (the 239 runs of the submitted design, added up)
```

- Proofs (Yosys, Z3, ABC): the `formal/run_formal_*.sh` scripts, `run_equiv_fsm.sh`, and `run_equiv_gl.sh <netlist>` with `PDK_ROOT` set ([formal/README.md](../formal/README.md#tools)).
- Evidence and numbers: `python3 tools/evidence_check.py check`, `python3 tools/ledger_check.py check`.
- GDS: the `gds` GitHub workflow, or locally with Tiny Tapeout's `tt-support-tools` in `tt/`: `python tt/tt_tool.py --create-user-config --ihp`, then `--harden --ihp`.
- Use the chip: clock 50 MHz, host SPI mode 0 with SCK at or below 6.25 MHz, CS_N high for at least four clocks (80 ns) between transactions, pull-ups on P0 to P7 for open-drain protocols. \
  Wait 130 clocks after reset. \
  Write the program with `0x10`, set the hart 1 start with `0x02`, soft reset with `0x01` value `0x04`, then start with `0x01` value `0x01` (hart 0) or `0x03` (harts 0 and 1). \
  STATUS (`0x03`) returns the ID `0x50` as its sixth byte and the RTL revision as its twelfth (byte 11; values in [docs/architecture.md](architecture.md#status-revision-byte-and-dropped-writes)).
- Check a hardening run: `python3 tools/hard_gate.py check runs/wokwi` reads its reports; the help text lists the 13 items and the scripts whose output it needs.
- Figures of this page: drawn by hand in draw.io, sources in [`docs/fig/src/`](fig/src) and [`docs/board/src/`](board/src) (export command in [`docs/fig/src/README.md`](fig/src/README.md)); the numbers in a figure are those of the text beside it.

### Documents

| Page | Content |
|---|---|
| [docs/architecture.md](architecture.md) | Reference: pins, timing, every instruction and its encoding, host SPI commands, memory map, shared SRAM, two cores, capture, launcher, line mode |
| [docs/submission.md](submission.md), [docs/revisions.md](revisions.md) | One page for judges: claims, evidence, commands; which RTL each result belongs to, and the hardening runs |
| [evidence/docs_record_20261211/int5.md](../evidence/docs_record_20261211/int5.md), [docs/dly.md](dly.md) | The steps from the one-core RTL to the two-core RTL with the results of each; the delay lines |
| [docs/mbist.md](mbist.md), [docs/debug.md](debug.md), [docs/tickgen.md](tickgen.md), [docs/isa3.md](isa3.md) | The four blocks added last: SRAM self test, debug unit, fractional tick generator, instruction additions |
| [docs/verification.md](verification.md), [docs/brief.md](brief.md) | Claims, evidence and what each check covers; the protocols the brief names, one by one |
| [docs/novelty.md](novelty.md), [docs/flexibility.md](flexibility.md), [docs/faq.md](faq.md) | What is new and prior art; adding protocols without an RTL change; thirteen questions a reviewer may ask |
| [docs/evidence_grades.md](evidence_grades.md), [docs/test_gaps.md](test_gaps.md), [docs/ledger.yaml](ledger.yaml) | Who judges the pins in each test module; gaps found in the tests; the numbers with their raw evidence |
| [docs/reset_clock.md](reset_clock.md), [docs/ai-use.md](ai-use.md), [docs/info.md](info.md) | Clock duty and reset release; use of AI tools; the Tiny Tapeout datasheet page |
| [test/README.md](../test/README.md), [formal/README.md](../formal/README.md), [evidence/README.md](../evidence/README.md) | How to run the tests and the proofs; what each evidence folder holds |

The other pages of [`docs/`](.) are one per protocol or tool and are linked where this page uses them.

## Tiny Tapeout

Tiny Tapeout is an educational project that makes it easier and cheaper to get digital and analog designs manufactured on a real chip: https://tinytapeout.com. \
See the [FAQ](https://tinytapeout.com/faq/) and the guide to [hardening locally](https://www.tinytapeout.com/guides/local-hardening/).
