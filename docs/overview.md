# Four-Hart Protocol Emulator: the full description

This page explains the whole chip: how it works, how it was checked, what it met on the bench and where its limits are. Shorter: the [README](../README.md), and [one page for judges](submission.md).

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
| What is missing, and what failed? | [12 Limits and known issues](#12-limits-and-known-issues) |
| What did it do with real devices? | [Board demonstration](#board-demonstration-earlier-rtl-against-real-devices), and the newer runs in section 8 |
| How do I run it myself? | [13 Repository and how to run it](#13-repository-and-how-to-run-it) |

The [words used on this page](#words-used-on-this-page) are explained below. The design was registered for the contest on 2026-11-02 as "Two-Hart Protocol Emulator" and has since grown to four harts.

## In short

**A chip that speaks bus protocols from firmware: four small processors (two cores of two hardware threads) whose instructions are pin operations timed to the clock, with program memories that are loaded over SPI after the chip is made.**

**What is its own: the chip can sit in a device's place and measure the host.** \
A predictive launcher learns the host's clock and places the chip's reply edge before, on or after the host's clock edge, to one clock (20 ns). \
Stepping that offset finds both ends of the window in which its reply may change and still be read right from the device side. \
The launcher keeps the program for this short: on the board, in 5,000 sealed trials each, a program without it found the window as well, but it needs two harts and 751 words instead of one hart and 274 ([comparison](#with-and-without-the-launcher)).

![Four copies of a two-bit reply under the host's clock, each changing from bit 1 to bit 2 at another moment. The time from the host's read of bit 1, the early end, to its read of bit 2, the late end, is shaded and called the window. The two replies that change inside the window are read right; the one that changes before it and the one that changes after it are read wrong.](fig/fig00_claim.png)

*The chip takes the place of an SPI device and moves its reply in steps of 20 ns. The host sends back what it read; where the reads turn wrong is where the host reads the line.*

How far this is shown, on the submitted RTL in an FPGA:

- **Against a host that hides its timing.** An STM32G474 running our own firmware drew the length of its bit and the moment of its read at random and sealed them before each search. In 10,000 searches both ends were within 50 ns of where the sealed numbers put them in all 9,388 cases with a true seal, and the chip's answer did not fit in any of the 612 cases in which the host had sealed false numbers on purpose. Two fixed delays had been measured before, in 64 open trials ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)). The search then ran for eight hours, 47,522 times, without a wrong answer ([evidence](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225)).
- **Against controllers that are not ours.** The SPI and I2C controllers that AMD built into the Zynq device around the FPGA as fixed circuits, run by AMD's drivers. The chip found the ends of each controller's own sweep within one clock, on I2C at 72 clock speeds from 101 to 379 kHz with 100 searches each ([SPI](../evidence/board_ps_spi_v2_27f8cb46_20261225), [I2C](../evidence/board_i2c_window_27f8cb46_20261225)). Over wires it also found the other window of an STM32G474's I2C controller: 2,880 searches at 72 settings from 115 to 355 kHz, all within two clocks and all but 17 within one ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)).
- **On CAN, with no help from the other side.** The chip moves only the acknowledge bit that every receiver sends. From that it found when the built-in CAN controller of the same device reads, at 72 settings from 103 to 335 kbit/s ([evidence](../evidence/board_can_sp_27f8cb46_20261225)).

In the runs against the Zynq's own controllers no wire leaves the device. [Section 8](#8-measuring-the-other-side) describes each run, the [earlier runs with older RTL](#earlier-runs-with-older-rtl), the calibrated delay lines that go below one clock, and what is and is not new in all this.

An entry for the Jane Street Protocol Emulator ASIC Competition, built for Tiny Tapeout on IHP sg13cmos5l (8x4 tiles, 50 MHz, top module `tt_um_taehyun9999_protocol_emulator`). \
**A one-page summary for judges, with every claim, its evidence and the commands to recheck it, is [docs/submission.md](submission.md).**

- **What it is.** \
  Two barrel CPUs, each with two hardware threads (called *harts*), drive eight protocol pins. \
  One instruction drives a pin, shifts a bit, or waits for a level or for an exact time. \
  Each of the four harts runs one instruction every 40 ns whatever the others do, unless the host or the Protocol Block takes its shared SRAM port at that edge: then the hart waits one tick and a sticky `steal` flag records it ([section 2](#the-five-memories)).
- **Why it is flexible.** \
  A protocol is a program in an SRAM, not a block of logic: 1024 words per core. 183 firmware files cover UART, SPI, I2C, JTAG, SWD, CAN, PS/2, USB and many more. 110 of them were added without changing one line of RTL. \
  The author chose those protocols after the RTL existed; then 14 protocols, drawn by lot in two draws after an RTL freeze, were written in firmware only, and all 14 pass their tests (seven failed at first, three by errors in our test models and four by errors in the firmware; [section 9](#flexibility-what-the-history-shows)). Then a public lottery put together twelve protocols that did not exist when the circuit was frozen, and with firmware alone all 12 pass every test that was fixed before their firmware was written ([all twelve](../heldout/invented/README.md)).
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
| 3 | What is not shown? | [Limits](#12-limits-and-known-issues), [docs/faq.md](faq.md), [docs/verification.md, section 11](verification.md#11-what-is-not-verified) |  |

The five claims of this page: protocols are programs ([section 6](#6-from-source-to-waveform)); edges are exact to the clock ([section 5](#why-the-timing-is-exact)); harts are isolated from each other and can share pins ([section 7](#7-harts-working-together)); the chip can measure the other side ([section 8](#8-measuring-the-other-side)); new protocols need no new hardware ([section 9](#flexibility-what-the-history-shows)).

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
| emulation, bit `c16c4d8b` | the chip's RTL running in an FPGA; no chip has been made. An FPGA configuration file is named by the first eight digits of its MD5 |
| `AGREES`, `PASS`, `DIFFERS` | the verdict of a judging program. Its rule, and for `AGREES` its prediction, were written and time-stamped before the run |

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](fig/chip1_flow.png)

*A protocol is a program. The host loads it over SPI, four harts run it, and the device on the other side sees an ordinary bus. The helpers do bit work that is too fast for one instruction per bit, and place edges more finely than one step.*

[Section 2](#2-the-chip-at-a-glance) shows the whole chip and says what each block does. \
What the chip did on an FPGA board against real devices, with the Vivado captures, is under [Board demonstration](#board-demonstration-earlier-rtl-against-real-devices) below.

**Where the RTL in `src/` stands.** \
This repository calls its four successive submission candidates v1 to v4 ([revisions](revisions.md)); the submitted design is v4. \
The evidence comes from several steps of the RTL: the formal proofs, the regression, the official flow and, since 2026-11-20, many board runs are on the RTL in `src/`, and some results are only on earlier steps; [docs/revisions.md](revisions.md) says which RTL each result is from.

| Check | The RTL in `src/` |
|---|---|
| RTL simulation (cocotb) | On the submitted design (`src/` `8c316b21`, commit `9cae4381`, RTL revision 0x10: two Protocol Blocks, no dedicated line unit, C1 and C2 of v2, the dummy-byte reads of v3 and `pelper` of v4) every run of this tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped, on commit `e2efae78`, and the 73 frozen tests of the fourth blind round in its six modules, run again by the blind rule (73 pass) ([evidence](../evidence/regression_r6_8c316b21_20261225); eight runs were cut off when the PC they ran on shut down, were run again from the start, and both attempts are kept ([first attempts](../evidence/regression_r6_8c316b21_20261225/cut_off_first_attempts)); the 238 runs of the `test_all` plan again on GitHub-hosted runners, every test with the same result, [record](../evidence/ci_test_all_51777783606); earlier 208 runs on `1eecfff2`, [record](../evidence/regression_r3_8c316b21_20261224); 189 runs, [record](../evidence/regression_src_8c316b21); v2: 1,182 tests, [record](../evidence/regression_src_a3aca5e2)) |
| Formal | on the RTL in `src/`, eight scripts, <!-- num:sub_formal_mutants -->77<!-- /num --> of <!-- num:sub_formal_planted -->77<!-- /num --> planted bugs caught in the scripts' own runs: power-on safety of the chip, the SRAM self test, the SRAM collars and the pad register with both Protocol Blocks, without a depth bound; the pins' wired AND; the Protocol Blocks' connections. The unbounded proof of the pad register is on a model of its inputs; on the whole chip it is checked for 24 half-clock steps from reset. <!-- num:sub_formal_scripts_pass -->7<!-- /num --> of the eight end in PASS. The eighth, core isolation, is bounded: no counterexample in <!-- num:sub_formal_coreiso_clocks -->44<!-- /num --> clocks and its reachability control PASS (a trace of 38 clocks); its run stopped before the end of the script, and its six planted bugs were caught in a separate run, <!-- num:sub_formal_coreiso_caught -->6<!-- /num --> of 6 ([evidence](../evidence/formal_src_8c316b21_20261223)). Hart isolation within a core (13 of 13 planted bugs) and the launcher (on its second run, the first having hit its time limit) were proved in a later run ([evidence](../evidence/formal_iso_pel_v4_20261224)). Beside these scripts, the isolation of all four harts from each other is proved without a depth bound, between the cores too ([evidence](../evidence/noninterference_8c316b21_20261225)). The other 20 scripts of `formal/` were run on it under one registration and its additions: 17 pass as whole scripts; su, su_rxn and su_adv0 pass every part in separate pieces (their induction split by property and by case, all unsat) but not as one run, so they count as FAIL; some first results were FAIL, a tool crash or a time limit and are kept beside their reruns; no counterexample ([evidence](../evidence/formal_rest_8c316b21_20261224)) |
| Layout (Tiny Tapeout flow, local) | The official GDS action on a GitHub-hosted runner, for a public copy of the submitted source, built the GDS and passed the precheck and the gate-level test (run 51475500121 with LibreLane 3.1.0; the same netlist routed differently from the local run; the `viewer` job failed because GitHub Pages was off, [evidence](../evidence/official_ci_v4_51475500121)). On eight commits of the branch that is entered every job of the action passed, and the layout was the same ([runs](../evidence/official_ci_submission_20261226)).<br>Locally (LibreLane 3.1.0rc1, the PDK of the official actions) the final placed and routed netlist (MD5 `4ea9936d`) is proved sequentially equivalent to the RTL ([evidence](../evidence/gl_equiv_4ea9936d_20261223)); the gate-level and SDF runs are in [section 10](#10-verification) |
| FPGA boards, v4: finding when a host reads | Against an STM32G474 running our own firmware as SPI host (bit `c16c4d8b`): the chip's search found the two ends of the host's own sweep ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224)). With the host hiding its timing under a seal, all 9,388 true seals fit within 50 ns and all 612 false ones were noticed ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)); in a second run near the rise of the host's clock 4,657 of 4,657 and 343 of 343, with a wider limit for the late end ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)). Eight hours, 47,522 searches, none wrong ([evidence](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225)). A program without the launcher gave the same answers, with 751 words instead of 274 ([evidence](../evidence/board_launcher_compare_c16c4d8b_20261225)).<br>Against the built-in controllers of the Zynq device around the FPGA, with the vendor's drivers (bit `27f8cb46`): SPI ([evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225)), I2C at 72 SCL rates ([evidence](../evidence/board_i2c_window_27f8cb46_20261225); over wires against an STM32G474's I2C controller at 72 settings, [evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)) and, from the acknowledge bit alone, CAN at 72 settings: the read point, the time quantum and the jump width ([evidence](../evidence/board_can_sp_27f8cb46_20261225)) |
| FPGA boards, v4: judged by hardware that is not ours | Eleven protocols over wires against the units of an STM32G474 (bit `c16c4d8b`), which check parity, stop bit, CRC, acknowledge and edges by themselves: 55 settings, no error; 22 controls, each noticed; the registered verdict is FAIL, because our rule for one control was wrong ([why](../evidence/board_g474_units_c16c4d8b_20261226/summary.md#the-row-that-failed), [evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md), [table](board/README.md#judged-by-hardware-that-is-not-ours)). The same list ran ten times in 8.3 hours, and five of 550 rows had errors ([evidence](../evidence/board_g474_soak_c16c4d8b_20261226/summary.md)). Two more protocols the chip only received, SWO from the trace unit and I2S from the SAI audio unit of the same microcontroller: 14 settings, no error; 7 controls, each noticed; not tested: SWO in Manchester code at 500 kbit/s, SWO in NRZ at 1 Mbit/s and the chip's own transmitters ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md), [table](board/README.md#two-protocols-that-the-chip-only-received)) |
| FPGA boards, v4: protocols and self test | With the same built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence](../evidence/board_ps_can_v2_27f8cb46_20261225)); the 24LC02B EEPROM firmware read and written over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time ([evidence](../evidence/board_ps_i2c_v2_add1_27f8cb46_20261225)).<br>With the recorded inputs of simulated tests, which the FPGA itself plays into the chip (a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 PASS, and the last passed when run again; the rows for the functions new in v4 passed 2 of 2 runs after a first attempt failed on its expected values ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md)); eight hours, 52 cycles, `SOAK_END PASS`, two rows run again because the FPGA's logic analyzer had not started ([evidence](../evidence/board_soak_v4_8h_20261223)).<br>The chip's SRAM self test and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence](../evidence/board_selftest_v4_27f8cb46_20261225)).<br>USB full speed with a PC: two runs, `NOT_PASS` both times. The chip's answer started in time, but the D- pin of this FPGA board, whose settings lie in the damaged part of the FPGA, rises 20 to 40 ns late ([evidence](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md), [first run](../evidence/board_usb_reenum_c16c4d8b_20261225/summary.md)); another pin of the damaged part, with a light load, was no later than its neighbour ([evidence](../evidence/board_pin_late_29a6e79a_20261226/summary.md)), but both raise a line to about 1.4 V only, and a pull-up has to do the rest ([evidence](../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)) |
| FPGA boards, earlier RTL | v2 (bits `b9921653`, `278a2d1c`): of the 134 replay rows that passed on v1, 130 PASS at the first judgement; eight hours, 55 cycles; these runs against the replayer only; an STM32G474 as SPI host in a separate run ([evidence](../evidence/board_k3b_v2_504654b1_20261223)).<br>v1 (bit `45bdd3f5`), with real devices attached: a PC's USB host and the KD240's CAN controller, also with errors put in (0 of 28 steps differ), as registered, and SWD and JTAG reads of an STM32F446, where the judge reports differences; its 10BASE-T transmit was judged on the FPGA's own capture (ILA). Its 8-hour run failed after 31 minutes on one SWD read of an STM32F446; repeated, those reads differ in 60 % of runs with the previous bit too, and the cause is not found ([evidence](../evidence/board_submitted_45bdd3f5_20261208), [v1 soak](../evidence/board_soak_45bdd3f5_20261208)). Details: [verification.md, section 9](verification.md#9-fpga-boards) |
| Silicon, real external devices | No silicon.<br>v1 (bit `45bdd3f5`) met a PC's USB host, the KD240's CAN controller and an STM32F446 (SWD, JTAG); v2 (bit `504654b1`) an STM32G474 as SPI host; v4 (bit `c16c4d8b`) the same STM32G474 as SPI host and as I2C host, running our own firmware, and as a debug probe over SWD and JTAG, running ARM's CMSIS-DAP code ([evidence](../evidence/board_dap_c16c4d8b_20261227/README.md)), and (bit `27f8cb46`) the built-in SPI, CAN and I2C controllers of the Zynq device around the FPGA, run by the vendor's drivers, which are not external; a PC's USB host found v4 but could not read it (NOT_PASS; a pin in the damaged part of this FPGA board rises late, [evidence](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)); v3 none |

The same checks on the steps before the submitted RTL: [docs/revisions.md, Evidence of the steps before the submitted RTL](revisions.md#evidence-of-the-steps-before-the-submitted-rtl).

| | |
|---|---|
| Process, area, clock | IHP sg13cmos5l, Tiny Tapeout 8x4 tiles, 50 MHz |
| Execution | 4 harts in 2 cores, one instruction per hart every 40 ns (one *tick* = 2 clocks) |
| Memories (5 SRAM macros) | per core: program 1024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data memory); one capture memory of 512 entries; core 0's shared SRAM also holds the 128-byte frame buffer |
| Firmware | <!-- num:fw_files -->183<!-- /num --> files: <!-- num:fw_hand_written -->169<!-- /num --> hand-written, <!-- num:fw_generated -->14<!-- /num --> generated from tables; the largest uses <!-- num:fw_largest_words -->833<!-- /num --> words |
| Fastest in firmware | UART 3.125 Mbaud full duplex, SPI master 3.125 MHz, I2C target 1 MHz (with clock stretching) |
| On the Protocol Block | USB full speed (12 Mbit/s), `firmware/usb_fs_pb.pe` with the host preset `usb_fs` ([docs/usb_fs.md](usb_fs.md)); 10BASE-T (10 Mbit/s), `firmware/eth_pb.pe` ([docs/ethernet_pb.md](ethernet_pb.md)); on the FPGA board on v1: USB against a PC's host, 10BASE-T transmit with nothing on the wire; receive in simulation only. USB with v4 did not pass on our board, whose D- pin is damaged ([evidence](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)) |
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

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](fig/chip0_full.png)

*The whole chip. Green is the way out to the pins, blue the way in. Every hart reaches all eight pins, and where two of them drive the same pin, a 0 wins, as on an open-drain bus. Not drawn: the general inputs and outputs, the self-test of the memories, the debug unit and the reset logic.*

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

![Five memories between the host above and the cores below: program and shared memory of core 0, the capture memory fed by pins P0 to P7, shared and program memory of core 1.](fig/fig13a_memories.png)

*Each core has its own program memory and shared memory, and a fifth memory records changes on the pins (32 by default, up to 512). They are drawn in their order on the die.*

![Byte map of the shared memory of core 0: data memory from 0x000, used with the host; frame buffer from 0x200, used by the host and the Protocol Block; the other 768 bytes used by programs only. Programs can read and write all 1 KB.](fig/fig13b_sharedmap.png)

*Two areas of 128 bytes have a fixed use: the data memory for settings and results, and the frame buffer for packets. The rest is free for programs; on core 1 the frame buffer area is free too.*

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

*The host controls the chip over SPI (left); the chip meets a real device or host on P0 to P7 (right), and the program decides what each of these pins does. Clock, reset and the delay lines on P0 to P3 are not drawn.*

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

![Core 0. A red path shows one instruction: program memory, the switch that gives hart 0 and hart 1 their turns, hart 0, the pin registers, the eight pins. The host loads the program memory and shares the 1 KB memory with both harts. Core 1 is the same with harts 2 and 3. Below, four clocks of 20 ns: the harts run in turn, and in each clock the next word of the other hart is fetched.](fig/chip2_core.png)

*Inside one core. The red path is one instruction: fetched, run by the hart whose turn it is, written into the pin registers, and on the pins at the end of that 20 ns clock. The two harts take turns, so each runs one instruction every 40 ns.*

All four harts in time, one of them waiting:

![Timing of the four harts: harts 0 and 2 run in one clock, harts 1 and 3 in the next; hart 1 waits for three of its turns while the other three run in all of theirs.](fig/fig03_barrel.png)

*Each hart (processor) has its own fixed clocks and gets one turn every 40 ns. Here hart 1 waits, and the other three still run in every one of their turns.*

A barrel processor gives each thread a fixed turn. \
Here the turn is one clock. \
`slot` in `src/pe_core.v` toggles every clock: the first hart of a core executes in the clocks where it is 0 and the second in the others. \
Both cores step on the same clocks. \
So:

- each hart runs **one instruction every 2 clocks (one tick, 40 ns)**;
- an instruction that waits (`twait`, `waitp`, `rxb` on an empty FIFO) repeats in that hart's own clocks only, so **a waiting hart never delays another**.

### The life of one instruction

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

That no hart can change what another one does (its state, its fetches, its pin registers), or when, is proved for every program, every input and any length of time on the RTL in `src/`: in both directions between the harts of a core and in both directions between the cores ([evidence](../evidence/noninterference_8c316b21_20261225)). The proof leaves out what the harts share, and [architecture.md](architecture.md#what-the-harts-share) lists all of it: the pins, the launcher, the delay registers, the general outputs, the queues, a core's shared memory and its Protocol Block, the event flags and the capture. An older proof covers hart 1 to hart 0 only ([evidence](../evidence/formal_iso_pel_v4_20261224), [verification.md, claim C1](verification.md#claims); earlier on `333edc3a`, [`formal/logs/iso_20261120_044547`](../formal/logs/iso_20261120_044547)).

### One instruction, one edge

![Waveform: the program runs low P0 and later high P0, and the pin goes low and high at the clock edge that ends each of these instructions.](fig/fig04a_output.png)

*An instruction that sets a pin takes effect at the clock edge that ends its own 20 ns clock. Every second clock belongs to hart 1, the other hart of the core.*

**Output.** \
When a hart executes `low P0`, its output and enable registers and the pad registers `pin_out` and `pin_oe` are written at the end of that same clock. \
The pads are driven straight from flip-flops, so an edge has no decode delay that depends on the instruction. \
One exception keeps the pads free of glitches: a push-pull `high` on a released pin enables the pad one clock after it sets the output bit ([docs/dual_role.md](dual_role.md#pad-timing)).

![Waveform: pin P1 changes outside the chip, the copy inside the chip changes at the second clock edge, and the waiting hart sees it there and goes on one turn later.](fig/fig04b_input.png)

*A change on a pin passes two flip-flops, so a program can see it from the second clock edge on. A waiting hart sees it in its next turn and goes on one turn later.*

**Input.** \
A pin passes two flip-flops (`pins_m`, `pins_s`) before any hart or block sees it. \
The change is visible inside the chip 20 to 40 ns after it happened, depending on where in the clock it fell. \
A hart that waits with `waitp` looks at `pins_s` once per tick and goes on in the tick after the level matches.

## 5. The instruction set

![Five instructions drawn as 16-bit words: the first 4 bits give the kind of work, the other 12 bits the pin, register or number](fig/fig05_isa.png)

*One instruction is one 16-bit word: the first 4 bits say what kind of work it is, the other 12 bits give the details, such as the pin, the register or the number. Five of the instructions are shown.*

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
| Data | `ldi` `mov` `add` `sub` `and` `or` `xor` `shl` `shr` `cmp` `test` `adc` `sbc` `cpc` `rlc` `rrc` `par` · `ld` `st` · `ldx` `stx` | Byte arithmetic with Z and C, parity, the 128-byte data memory, and the whole 1 KB of the shared SRAM |
| Control | `jmp` `jz` `jnz` `jc` `jnc` `call` `ret` `djnz` `jtab` `halt` `nop` · `ljmp` `lcall` | Branches inside a segment of 512 words, one level of call, a loop counter, a jump table; `ljmp` and `lcall` reach any of the 1024 words |
| CRC | `crc[.lsb]` *rd, n* · `crcset` `crcpoly` `crcgh` `crcgl` | Any CRC up to 16 bits, n bits per instruction, one unit per hart |
| Launcher | `pelsel` *pin, edge* · `plaunch` *pin, val, off* · `plaunchr` · `pelper` *rd, byte* | Change a pin at a predicted edge plus an offset; read the measured period |
| Delay lines | `dlyw` *sel, rs* · `dlyr` *rd, sel* · `dlyr.cal` *rd* | Set and read the tap of a line; read how many taps one clock is |
| Capture, line mode | `capon` `capoff` · `rxarm` `txframe` `rxwait` `rxbytes` | Start and stop the capture; send and receive frames or packets through the frame buffer, on the Protocol Block in line mode (core 0) |
| Added last ([docs/isa3.md](isa3.md), [docs/tickgen.md](tickgen.md)) | `low.h` `high.h` `rel.h` `shout.h` `wrp.h` `woe.h` · `twait.t` · `waitm` `waite` `evs` `evc` · `tfn` `tfk` `tfm` `twait.f` | A pin write that lands one clock later, so edges fall on every clock (20 ns); a toggle when the period ends; waits on a pin pattern or on event flags; the fractional tick generator.<br>Firmware that uses them: `waitm` in cbm_iec, i2c_target_gen_m, spi_device_mode and x10_tw523; the `.h` writes in usb_ls_h; the fractional tick in ds1302, i2s_frac, spdif_frac and tcp_echo. `twait.t`, `waite`, `evs` and `evc` are used by no protocol firmware yet |

A program written for an earlier core runs unchanged: every firmware file of an earlier commit assembles to the same words with the current assembler (`test/check_asm_compat.py`, by default against the last commit before the instructions added last; `--rev f08b33c` for the 512-word core).

### Why the timing is exact

![Waveform: a program does short, long and medium work, each time the wait fills the rest of the period, and the pin changes at equal intervals.](fig/fig06_twait.png)

*`twait` waits until the period ends, however long the work before it took, so the pin changes at exact intervals. The work must fit in the period; if it does not, a flag records it.*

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

*Follow the red line: `low P0` becomes the word 0x7000, the host loads it over SPI, and when the chip runs it pin P0 goes low, until `high P0` ends the pulse 2 us later. The four lines are an example, not a file of `firmware/`.*

1. **Write** the protocol as assembly, `firmware/<name>.pe`. \
   A label `hart1:` marks where the second hart starts.
2. **Assemble** it: `python3 tools/peasm.py firmware/uart.pe -o uart.hex` prints `23 words, hart1=12`. \
   The assembler is one Python file with no dependency.
3. **Load, start, exchange**: the host steps of the next figure.

### What the host does

![Timeline of host, chip and pins: reset, load program, read status, start, then the chip runs the program and drives the pins by itself while the host sends and reads bytes and reads the results](fig/fig14_hostflow.png)

*The host loads and checks the program while the chip is stopped; after the start command the chip drives the pins by itself, and the host only sends and reads bytes. Reset is a pin, the other steps are the SPI commands listed below, and the pin waveform is only an example.*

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

*The chip is ready 130 clocks (2.6 us) after reset is released, and no hart runs until the host starts it. Not to scale; the clearing covers the data memory and the frame buffer area, the other memories start with unknown contents.*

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

*One UART byte (0x4D, lowest bit first) as `firmware/uart.pe` sends it. `low` makes the start bit, eight `shout` instructions put out the data bits and `high` makes the stop bit; `twait` times each bit.*

Each edge comes from one instruction, one tick after a `twait` returned, so the start bit and every data bit are exactly 50 ticks (100 clocks) wide. \
The test `test_uart_full_duplex` in `test/test.py` measures every edge of this firmware against the clock, while hart 1 of the same file receives on P1 at the same time. \
The general firmware versions read their settings (bit time, mode, parity, address) from the data memory ([docs/uart.md](uart.md), [docs/spi.md](spi.md), [docs/i2c.md](i2c.md)).

## 7. Harts working together

![Three uses of two programs running at once in one chip: UART send and receive, an I2C controller and target on the same two wires, and one program that talks on a bus while the other only reads it and counts errors](fig/fig09a_pairs.png)

*One core runs two programs at the same time, program A on hart 0 and program B on hart 1. The picture shows three uses; the table below adds two more, both ends of one link and a second core.*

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

*Two programs on one wire, here the I2C clock SCL: it is low while either program pulls it low and goes high, through the pull-up resistor, only after both have let go. This is how the target makes the controller wait (clock stretching).*

### Two cores and the peer FIFOs

![Core 0 and core 1 joined by two 4-byte queues: core 0 puts bytes into the upper one and core 1 takes them; the lower one goes the other way.](fig/fig16a_peerpath.png)

*The two cores pass bytes through two 4-byte queues, one in each direction: `txp` puts a byte in and `rxp` takes it out. A hart waits while the queue it needs is full or empty.*

The two cores are the same module with separate programs, shared SRAMs and host FIFOs. \
What connects them:

- **Peer FIFOs.** \
  `txp rs` on one core puts a byte into a 4-byte FIFO that `rxp rd` on the other core takes; there is one FIFO in each direction. \
  `rxp` waits while its FIFO is empty and `txp` while it is full, in that hart's own clocks. \
  A byte written by `txp` is in the FIFO from the next clock. \
  A hart that waits in `rxp` takes it in its next own clock, so the byte stays in the FIFO for one or two clocks (20 or 40 ns).

  ![Timing: hart 0 of core 0 puts a byte into the queue; the waiting hart 2 of core 1 has taken it 40 ns after it entered the queue and uses it in its next turn.](fig/fig16b_peertime.png)

  *The byte is in the queue from the clock after `txp`, and the waiting hart 2 has taken it 40 ns later. Hart 3, whose turn comes sooner, would take it after 20 ns.*

- **The pins.** \
  All four harts drive and read the same P0 to P7 through the wired AND.
- **Shared registers.** \
  The general outputs, the launcher's reference pin and the delay line registers. \
  If both cores write one in the same clock, core 0's value is kept.

Between the cores there is no shared memory. \
Four different protocols on the four harts at once ran in RTL simulation (`test/test_four_protocols.py`, [evidence](../evidence/four_protocols_7d9dca5)): SPI through the shift unit (hart 0), a UART transmitter (hart 1), an I2C master (hart 2) and DShot600 (hart 3), each received right by its model, and every edge of each protocol at the same clock as when its hart runs alone. The search for a host's sampling window ran in the place of SPI too: in <!-- num:sb_settings -->137<!-- /num --> settings of the host neither the search nor the three protocols beside it moved the other by a clock ([evidence](../evidence/search_beside_three_20261226/README.md)); on the FPGA board too, with an I2C target on hart 3 in the place of DShot600, the search found both ends within one clock of its run alone and every UART and I2C edge that the chip recorded came at the predicted clock ([board record](../evidence/board_search_beside_c16c4d8b_20261226/summary.md)). The earlier two-core checks are in [evidence/docs_record_20261211/int5.md](../evidence/docs_record_20261211/int5.md#a).

On the board (ZCU104), with an older RTL (`333edc3a`, bit `0eeefc8d`, 2026-11-23), four harts ran at once, judged by the chip's own capture memory read through the host interface against a simulation committed and time-stamped before each run ([fpga/zcu104_demo/four_harts](../fpga/zcu104_demo/four_harts/README.md)): SPI through the shift unit (hart 0), a UART transmitter (hart 1), WS2812 (hart 2, in place of I2C, which has no target in loop mode) and DShot600 (hart 3); no device received them (loop mode: every pin is the FPGA's pad model). \
- **First run, `FOUR_JUDGE DIFFERS`** ([evidence](../evidence/board_k2_four_harts_0eeefc8d_20261123)). Each protocol decoded to what it sent, and each hart alone equalled the prediction in 100 of 100 repetitions, but every joint run took one of two captures, about half each, so 2 of 100 repetitions equalled the prediction. \
  The cause: the CTRL byte carried only the run bits, and which hart of a core takes the first clock depends on the parity of the clock in which it arrives ([docs/architecture.md](architecture.md)); the host's timing on the board gave both.
- **Second run, `FOUR_JUDGE AGREES`** ([evidence](../evidence/board_k2v2_four_harts_0eeefc8d_20261123)), with three changes made after the first was seen, none in the chip: the starting CTRL byte also carries the soft-reset bit, which fixes the phase (harts 0 and 2 first); the UART bytes come from data memory, as that soft reset empties the FIFOs; the capture is armed after that byte, during a common wait of 2.56 ms. \
  In all 100 repetitions each protocol decoded to what it sent, each protocol's edges in the joint runs were the same as alone, and every capture (512 entries, the clocks between them) equalled the time-stamped prediction to the clock, also with one clock of host delay before the start.

## 8. Measuring the other side

A device firmware usually reacts to the host's clock: wait for the edge, then change the data pin. \
The edge needs two flip-flops to arrive and the hart one tick to act, so the reply comes some clocks after the edge and cannot come before it, unless the firmware counts clocks from an edge one period earlier ([with and without the launcher](#with-and-without-the-launcher)).

![Top, six steps in a row: the other side's clock, measure its period, predict the next edge, add an offset in steps of 20 ns, change the pin, the other side reads. A hart arms the change. Below, the same in time: the clock with one measured period, the next edge predicted one period later, and three replies that change three steps before that edge, on it, and three steps after it.](fig/chip3_launcher.png)

*The launcher measures the period of the host's clock and predicts its next edge (dashed). The reply can then change before, on or after that edge, in steps of 20 ns.*

The predictive launcher `u_pel` does that in hardware. \
It measures the period of a clock on a pin (`pelsel` chooses the pin and the edge) and keeps an estimate with a fraction of 1/256 clock. \
After 32 consistent intervals it predicts when the next edge will come. \
`plaunch pin, val, off` then reserves one pin change at the predicted edge plus `off` clocks, where `off` may be negative. \
The reply edge can sit before, on or after the host's edge, in steps of one clock (20 ns).

This lets a chip in a device's place **find both ends of the window in which its reply may change and still be read right**: the offset is stepped until the host stops reading correctly, on the early side and on the late side. \
Firmware that reacts to the edge it is answering cannot reach the early side. Firmware that measures the period and counts clocks from the edge before can, and at these speeds it finds the same window as the launcher ([with and without the launcher](#with-and-without-the-launcher)).

**How a search runs.** The host reads a few bytes and writes the same bytes back; it does not know why. The chip sends each reply at another offset, first every fourth clock and then every clock across each end, and sees from the bytes that come back whether the host read that reply right. The two ends of the range that works are its answer.

![Two rows, one for the range a PC script found with the STM32G474 host and one for what the chip found by itself. In both, the reply may change at the same 40 positions, from 24 steps before the fall of the host's clock to 15 steps after it; the host reads one bit just before them and the next bit just after them.](fig/fig20_pelwin.png)

*Measured with the submitted RTL in an FPGA, at 1.125 MHz. Position 0 is the fall of the host's clock, and one position is 20 ns. A script on a PC and then the chip by itself found the same 40 positions; each read of the host falls in the remaining 4.4 positions of its clock period. The middle of the range lies 4.5 positions before the clock's fall because signals take time between the two boards.*

**The host sweeps first, then the chip searches.** On 2026-12-24 the host was an STM32G474 running our own firmware, an SPI host that samples in hardware. First a script on the PC set fixed offsets, and the host noted at which ones it read the reply right. That result was time-stamped as the prediction, and then the chip searched by itself, twice. The verdict is `AUTO2_JUDGE AGREES`: at 1.125 MHz -24 to +15 in both runs, as the host had measured; at 562.5 kHz -46 to +37 in the first run and -46 to +38 in the second, within the one clock that had been registered ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224)). The script tried 28 offsets at 1.125 MHz (every one from -28 to -18 and from +11 to +24, and -10, 0 and +5) and 25 at 562.5 kHz (every one from -50 to -40 and from +34 to +46, and 0), 48 reads at each. Against a prediction made for older wiring the verdict of the same run is `DIFFERS` ([the earlier runs](#earlier-runs-with-older-rtl)).

![Two clock speeds. At 1.125 MHz a PC script found, and the chip found in both runs, the same 40 positions, from 24 steps before the fall of the host's clock to 15 after it. At 562.5 kHz the script found 84 positions, from 46 before to 37 after; the chip found the same 84 in run 1 and 85 in run 2, which ended one step later, at 38.](fig/fig21_k3b_v4.png)

*At both clock speeds the chip, trying offsets by itself, found the range in which the host reads its reply right, the same as a script on a PC had found with the same host. Only the second run at the slower clock ended one step (20 ns) later, inside the tolerance of one step that was fixed before the run.*

**The host hides its timing.** On 2026-12-25 the same host drew the length of its bit and the moment of its read at random and sealed them with SHA-256 before each search; the seal was opened only after the chip had answered ([both runs, with figures](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it)). \
In 10,000 trials both ends lay within 2.5 clocks (50 ns) of where the sealed numbers put them in all 9,388 with a true seal, and the answer did not fit in any of the 612 in which the host had sealed false numbers ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)). \
A second run of 5,000 trials hid only read moments near the rise of the host's clock, where an ordinary SPI host reads: 4,657 of 4,657 and 343 of 343. There the late end came up to 4.3 clocks late, inside the wider limit of 4.5 clocks that had been registered for it ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)). \
Two fixed delays were taken from 64 open trials before each run, so the runs show the chip following the host, not the absolute delay. \
You can hide the two numbers yourself: [a page for the browser](demo/README.md) runs the same program on the chip's Verilog, translated into JavaScript.

**Eight hours.** The search against the host of 2026-12-24 ran for eight hours, in five parts between 2026-12-24 21:07 and 2026-12-25 07:43: 47,522 searches, none wrong, and 47,063,000 repeated reads of the result without a difference ([evidence](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225)). The ends stayed within one clock of the host's own sweep. At 562.5 kHz the late end was +37 in three searches of four and +38 in the rest.

**Against a vendor's SPI controller.** On 2026-12-25 the host was the built-in SPI controller of the Zynq device around the FPGA, run by the vendor's unmodified driver. The controller's own sweep gave -22 to +25 clocks at 51.2 clocks per bit and -48 to +50 at 102.4, and the chip's search found the same ends within one clock (`AUTO2_JUDGE AGREES`; no wire leaves the device; [evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225)).

**On I2C** the search ran on 2026-12-25 against the built-in I2C controller of the Zynq device around the FPGA, run by the vendor's unmodified driver ([evidence](../evidence/board_i2c_window_27f8cb46_20261225), [firmware](../fpga/zcu104_demo/i2c_auto/README.md), [figure](board/README.md#the-same-search-on-i2c)). \
The host reads eight registers and writes them back, 48 times, and is not told why. The chip sends the last four bytes of each read with every SDA edge at the predicted SCL fall plus an offset, and learns from the write-back which offsets work. \
From three speeds that were measured first we wrote down a rule: this controller reads SDA 4/22 of a period before SCL falls, plus 30 ns. \
The registered run then used the 72 other speeds between 101 and 379 kHz that the driver can set, with 100 searches at each. All 7,200 answers for the early end, which tells when the controller reads, were within one clock of the controller's own sweep, and the sweep was within 0.83 clock of the rule. The late end lies within the chip's reach at the seven fastest speeds only, 325 to 379 kHz: there the answers were the same as the sweep's, and at the other 65 the chip reported the end as out of reach. \
Both controls came out as planned: when the host spoiled some of its answers, the chip's result moved with them, and with the launcher unused the chip found no end. \
No wire left the device in this run, and faster I2C (1 MHz) was not tried.

**On I2C over wires** the same firmware met an outside host on 2026-12-26: the I2C controller of an STM32G474 microcontroller, run by our own program, with SCL and SDA on a breadboard and 1.5 kOhm pull-ups ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)). \
At 72 settings of the host's clock, 115 to 355 kHz, in 2,863 of 2,880 searches the ends were within one clock of the host's own sweep, and in the other 17 within two; the late end is within the chip's reach at 36 of the settings. \
This host is stricter than the Zynq's controller: a change of SDA while SCL is high spoils the byte. So the early end lies 0.26 to 0.28 us before the fall of SCL at every speed, and the late end at its rise. The chip was not told; it found the other window with the same firmware. \
The settings and the ends were written down and time-stamped before the run, after two shorter measurements had shown how this host behaves.

**On CAN** the program on the other side does not have to help ([evidence](../evidence/board_can_sp_27f8cb46_20261225), [firmware](../fpga/zcu104_demo/can_auto/README.md), [figure](board/README.md#on-can-the-other-side-needs-no-program)). \
Every CAN receiver answers a frame with one bit, the acknowledge. A controller that reads this bit goes on with the next frame; one that does not read it sends an error flag and the same frame again. \
The chip takes the place of the receiver and moves the start and the end of this bit in steps of 40 ns; one search takes about forty such trials. It is told the bit rate and nothing else, and it uses timers, not the launcher. \
It gives five numbers: (1) the earliest and (2) the latest end at which the bit is still read, (3) the latest start at which it is still read, (4) how far the read point moves when the bit starts late (the controller's jump width), and (5) the latest start that does not move it (its time quantum, less a fixed delay). \
On 2026-12-25 the sender was the built-in CAN controller of the Zynq device around the FPGA, run by the vendor's unmodified driver, and its program did nothing but send random frames. The registered run took 72 settings that had not been used before, six at each of 12 bit rates from 103 to 335 kbit/s, with 100 searches at each. At one bit rate the chip is told the same ten bytes for all six settings, so only the controller can make its answers differ. \
Every one of the 7,200 answers for the read point was within 56 ns of the value that the registers give, and the mean of each setting within 20 ns; the shortest time quantum in the plan is 213 ns. The jump width was within 88 ns and the quantum within 54 ns. From the five means and the bit rate, the four values in the controller's registers came out right at 72 of 72 settings; a single search gave them in 7,062 of 7,200 cases. \
In 1,186,904 frames none was lost or doubled, and no error followed an ordinary acknowledge. Both controls came out as planned: told a time that was 160 ns wrong, the chip gave an answer 160 ns off, and without a search there was no error. \
What it does not show: no wire left the device, so there was no transceiver; one controller design; both clocks come from one source; 500 kbit/s and more was not tried; and the chip has to be the only receiver.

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
An earlier version of this page said that only the launcher stays exact when bits get short. That was the limit of our program at the time, 25.0 clocks; a better one reaches the same 14.2 ([correction](../evidence/sim_without_launcher_20261225#correction-short-bits)). \
The limit of 35.8 clocks comes from the subroutine calls of our board firmware, not from the launcher; the program without it did better there. \
With an uneven host clock the program did better in simulation: when every bit was up to 28 ns longer or shorter, the launcher put an end up to 3.3 clocks too close and the program at most 1. A clock that stops for several microseconds inside a transfer defeats both. \
Not tried: an RP2040. \
The simulations and their controls: [evidence](../evidence/sim_without_launcher_20261225).

### Finer than a clock: calibrated delay lines

![Delay lines between the chip logic and pins P0 to P3, and a waveform in which the output edge is moved inside one 20 ns clock in steps of about 1 ns](fig/fig18a_delay.png)

*A delay line between the chip logic and each of the pins P0 to P3 moves an output edge in small steps (taps); without it an edge leaves only at a clock edge, every 20 ns. On an input the effect is the opposite: the chip samples the pin at an earlier instant.*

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

  *How long a tap is depends on the chip, its voltage and its temperature, so the chip sends an edge down a row of 46 taps and counts how many it passes in one clock. The counts are from RTL simulation with the delays of the cell library; with the delays of the final layout the count is 36 or 37 in the fast corner and 15 in the slow one.*

- **Firmware decides.** \
  A program turns taps into time with `tap x 20 ns / cal`, or trains: it sweeps the tap of a line over one clock, counts wrong bytes of a known pattern at each tap, and sets the middle of the longest run without errors. \
  `firmware/dly_train.pe` (220 words) does this, reports the eye to the host, and before each transfer moves the tap in proportion when `cal` has drifted or asks for a new training.

  ![Delay settings 0 to 25 with the result of the test bytes: wrong for 0 to 4, right for 5 to 19, wrong for 20 to 25; the firmware keeps setting 12, the middle](fig/fig18c_train.png)

  *Training: the firmware tries every delay setting within one clock, sends known test bytes at each, and keeps the middle of the longest run that came back right. The settings are one example from simulation (typical corner, data valid for 12 ns).*

- **Off by default.** \
  After reset every line is bypassed. \
  A firmware that never uses `dlyw` runs as before: in ten test modules the record of every pin at every clock is the same file with and without the block.
- **Finer USB edges.** \
  The full-speed transmitter is on a 10 ns grid, so its transitions are 0, 3.33 or 6.67 ns late. \
  With bit 6 of delay line register 0 set, the lines of D+ and D- take a tap for every transition (none, `cal / 6` or `cal / 3`, written by the firmware) and all transitions land on one grid: 0.52 ns of error instead of 6.67 ns over a whole enumeration, in RTL simulation with the delay model, inside the source jitter limits of the specification at the chip core's pins ([docs/usb_fs.md](usb_fs.md#fine-edges-with-the-delay-lines-branch-int5-part-d2)). \
  With the post-route delays of the final netlist of v4, `4ea9936d`, and the Protocol Block firmware, the same kind of test passes in the fast and typical corners (consecutive 0.400 and 0.584 ns) and fails in the slow corner: consecutive 1.220 ns and paired 1.040 ns against the test's own bound of 1.0 ns, inside TDJ1 and TDJ2 ([evidence](../evidence/sdf_tap_4ea9936d_20261224); v2's `a00336ae`: 1.288 and 1.138 ns). In the slow corner a tap of the output lines is 1.17 to 1.29 ns, longer than the bound; with `cal` 15 the firmware sets 3 and 5 taps for the 3.33 and 6.67 ns transitions ((2 cal + 7) / 12 and (2 cal + 4) / 6, rounded down), On the v1 netlist (`d5e01a4c`) these taps came out 0.18 to 0.59 ns late and 0.13 to 0.82 ns early, so that the error between neighbouring edges reached 1.07 and 1.15 ns; the per-edge errors are not extracted for the v2 or v4 netlist. The cause is the tap resolution with the firmware's choice of taps, not the RTL logic: the slow-corner taps of this layout make `cal` 15, where the rule's count for 6.67 ns is 5 taps; the bound and the result are not changed. \
  The Tiny Tapeout multiplexer, the pads and a real host are not in that result.

Behind it: the tests of `test_dly` (11 in RTL simulation, 2 only at gate level with SDF), 27 planted bugs that those tests and the lockstep catch, 4 tests of `test_dly_train` with 13 planted bugs, and claims in the power-on proof. \
Not behind it: the simulation is a delay model (770 ps per tap unless a test sets another). \
The final layout of the RTL in `src/` (46 taps per line) meets timing with every delay cell in place ([evidence](../evidence/physical_v4_9cae4381_20261223)), and its netlist `4ea9936d` is proved equivalent to the RTL ([evidence](../evidence/gl_equiv_4ea9936d_20261223)). \
The final netlist of the RTL in `src/` (v4, `4ea9936d`, 46 taps per line) was simulated with its delays in three corners: the two SDF tests of `test_dly` pass, and a tap is 0.51 to 0.53, 0.75 to 0.78 and 1.18 to 1.25 ns (fast, typical, slow; mean per tap of each of the eight input lines, both edges; [evidence](../evidence/sdf_tap_4ea9936d_20261224)). \
Not shown: local mismatch between chains, anything on silicon. \
Details and limits: [docs/dly.md](dly.md).

### Earlier runs, with older RTL

The first measurement on FPGA boards was made with a program memory of 256 words: offsets -40 to +40 clocks passed, in steps of 4 clocks, earlier ones were read one bit early and later ones one bit late. \
The host was neither modified nor a model: Xilinx AXI Quad SPI under Linux, vendor IP in the second FPGA board. \
A script on the bench PC chose the offset of each step, 4 clocks (80 ns) apart (`fpga/board/skew_sweep.tcl`), the firmware `spi_device_pel.pe` launched its MISO edge at that offset, and pass or fail was the data the host read. \
The pass range matched the range that the simulation, committed before the run, had predicted ([prediction and record](../fpga/board/predictions/sweep50_20261105.en.md)).

On 2026-11-23 the measurement was repeated with `333edc3a` (bit `0eeefc8d`) against another vendor host, the SPI1 peripheral of an STM32G474 running our firmware ([fpga/zcu104_demo/pel_sweep](../fpga/zcu104_demo/pel_sweep/README.md#results-2026-11-23-first-run-differs-second-run-agrees)). \
The launcher, `src/pe_pel.v`, stayed the same from there to v1; v2 changed it (`6033bf35`, 2026-12-20: an armed launch can write a pin's output enable bit instead of its output bit), and of these earlier runs only the chip's own search was repeated with later RTL: with v2 on 2026-12-23 (below) and with the submitted RTL (above). \
The host was the SPI1 peripheral of an STM32G474. It samples MISO at the SCK rise in hardware and was driven by a register-level firmware of ours. \
The prediction was committed and time-stamped (OpenTimestamps) before the board run.

- **First run:** it did not agree with the prediction (`SWEEP_JUDGE DIFFERS`), and no offset passed. \
  The host firmware had turned SPI1 off between the lock read and the judged read, so SCK floated high on the board's pull-up. \
  When the firmware switched SPI1 on again, the extra SCK fall made the launcher learn the clock again inside the judged read. \
  Replayed on the RTL, the board's ILA capture gives the board's bytes; the same stimulus with SCK held low gives the right ones.
- **Second run:** it was registered and time-stamped before it was made, and it changed only where the host firmware switches SPI1 on and off. \
  It agreed (`SWEEP_JUDGE AGREES`):
  - at 1.125 MHz the window was -22 to +20 clocks, against -22 to +21 predicted (each end within 1 clock);
  - at 562.5 kHz it was -44 to +40, against -44 to +40 predicted (within 4 clocks);
  - offsets below the window were read one bit early, and offsets above it one bit late.

Both runs are recorded ([evidence](../evidence/board_pel_sweep_g474_0eeefc8d_20261123)).

Since that run the arithmetic of the period estimate was widened: in an older RTL, with one core, an interval 8 clocks shorter than the estimate could move the estimate the wrong way. A formal property now shows that the update cannot wrap ([docs/architecture.md](architecture.md#predictive-launcher)).

The chip then closed that loop by itself on the board, against the same G474 ([fpga/zcu104_demo/pel_auto](../fpga/zcu104_demo/pel_auto/README.md), [evidence](../evidence/board_k3_pel_auto_0eeefc8d_20261123)). \
The G474 firmware only read four bytes and wrote the same four bytes back; it did not judge them and did not know the offset. \
The chip launched read k at the predicted SCK fall + (k - 16) x 4 clocks (k = 0 to 31), compared each write-back with what it had sent, and after 32 rounds chose the middle of the longest passing run. \
The prediction, the chip firmware and the judgement tool were committed and time-stamped before the run, and the run agreed (`AUTO_JUDGE AGREES`):
- at 1.125 MHz the chip's passing range was -20 to +20 clocks and it chose offset 0; at 562.5 kHz -44 to +40, and it chose -4; both as predicted, to the step, and on the 4-clock grid the same windows as the second sweep above;
- in every round the chip's verdict equals what the G474 had read;
- a write-back with one bit changed (the control) was marked failed by the chip;
- 1000 more reads at the chosen offset, at each rate, came back the same.

The step there is 4 clocks. \
A reactive reply, which changes MISO only after the SCK fall it sees, was run against the same host and bit (K3c, [evidence](../evidence/board_k3c_react_vs_launcher_0eeefc8d_20261123)): it passed at both rates, but cannot reach the part of the window before the fall (its earliest change is 4.1 clocks after it in the simulation; the board did not measure that position), while the launcher's window there runs from -22 to +20 clocks. A reply that counts clocks from the fall one period before reaches all of it ([with and without the launcher](#with-and-without-the-launcher)). In the simulation the reactive reply is the faster one (half periods down to 10 clocks against 12). \
A second firmware then went on to one-clock steps across both ends in the same run, still judged by nothing but the host's write-back (48 rounds: the 32 of the 4-clock grid, then 8 across each end; [evidence](../evidence/board_k3b_pel_auto2_0eeefc8d_20261123)). \
It also agreed with its prediction (`AUTO2_JUDGE AGREES`), the files frozen and time-stamped before the run:
- at 1.125 MHz the chip found the ends -22 and +20 clocks and chose -1; the PC's one-clock sweep above found -22 to +20, the same to the clock;
- at 562.5 kHz it found -44 and +43 and chose -1; the PC's sweep there stepped 4 clocks, passing +40 and failing +44;
- the cells just outside the ends read mixed bytes, as in the PC's sweep (-23 mixed, +21 right in 2 of 10), so an end is not sharper than one clock;
- a write-back of one fine round with one bit changed was marked failed, and 1000 more reads at the chosen offset at each rate came back the same.

The v2 RTL ran the same search on 2026-12-23 with MISO on another pin, against the prediction of the old wiring, and the verdict is `AUTO2_JUDGE DIFFERS` ([evidence](../evidence/board_k3b_v2_504654b1_20261223)): the late end came 5 to 6 clocks earlier than predicted. \
The host then measured the window itself at fixed offsets: every end is within one clock of what the chip had found. \
The chip found the window of the wiring it was in; the prediction was the part that was wrong.

## 9. Protocols

183 firmware files in [`firmware/`](../firmware), with one page per protocol or family in [`docs/`](.) (99 pages) that gives pins, host commands, timing, limits, tests and the planted bugs the tests must catch. `firmware/` also holds the 16 control copies of the fourth blind round (15 with a planted bug and 1 with a changed time constant, listed in [`firmware/controls_r4.txt`](../firmware/controls_r4.txt)), which are not in this count. \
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
In short: all nine are firmware, USB full speed and 10BASE-T on the Protocol Block, with tests in the full regression; UART, SPI, I2C and SWD also ran on FPGA boards with an earlier RTL; on the FPGA board with the RTL of F5t-d66 (bit `ad022a41`, 2026-11-18 and 19) USB (a PC's USB host enumerated the device), 10BASE-T transmit (a PC network card), CAN (the KD240's CAN controller) and SWD (an ST-Link probe read the chip's target, the chip's host read an STM32G474) met real devices ([section 12](#12-limits-and-known-issues), Real external devices); on v1, USB full speed met a PC's USB host, and SWD and JTAG an STM32F446, where the judge reports differences ([evidence](../evidence/board_submitted_45bdd3f5_20261208)); on v4, the submitted RTL, UART, SPI, I2C, CAN and PS/2 met an STM32G474 over wires ([units](../evidence/board_g474_units_c16c4d8b_20261226/summary.md), [PS/2](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)), and SPI, CAN and I2C the built-in controllers of the Zynq device around the FPGA, run by the vendor's drivers ([verification.md, section 9](verification.md#9-fpga-boards)); Ethernet receive has not met a real device.

### Flexibility: what the history shows

The claim "a new protocol needs no new hardware" can be checked in the git history:

| Span of commits | Firmware files | Change in `src/*.v` |
|---|---|---|
| `a2aad45` to `e9ca488` | 13 to 31 (WS2812B, 1-Wire, the bridge and others) | none: the `src/*.v` diff of `a2aad45` and `e9ca488` is empty (`src_v_sha256` `6ccf886b` for both) |
| `f08b33c` to `f34eee1` | 31 to 141: 110 added | none: the `src/*.v` diff of `f08b33c` and `f34eee1` is empty (`src_v_sha256` `9cff5bae` for both) |
| after `f34eee1` | 141 to 183 | the RTL changed (per-hart pin registers, more instructions, deep capture, line units, SRAM data memory, the second core, delay lines); every older firmware still assembles to the same words |

The honest limit of this evidence: the author chose those 110 protocols, after the RTL existed, and nothing was sealed in advance. \
A procedure that removes that choice is written and tooled in [docs/flexibility.md](flexibility.md): freeze the RTL under a tag, draw protocols from a public randomness beacon, implement them with firmware only, record time and failures. \
It **has been run in two rounds**. The first was on the v1 RTL (tag `rtl-freeze-v1`): of 8 protocols drawn from drand round 6723326, five failed at their first run (three through errors in our test models, two through errors in the firmware); by the tests of the round 5 passed and 3 were partial, and all 8 passed after three test model corrections made from their sources without firmware changes ([results](flexibility.md#first-draw-round-3-in-the-records)). On the v2 RTL, changed on 2026-12-20, the same tests gave the same results. In the second, a second draw, the fourth blind round, picked 6 protocols, and all 6 pass by their final runs (73 of 73 frozen tests, on the v2 RTL); 16 of its 46 planted-bug copies were caught only by the sessions' own boundary tests; on the board the six were replayed on the v2 bit, with no sample differing from the simulation, ds1302 and cbm_iec PASS by their decoders and the other four NOJUDGE for want of an independent decoder ([results](flexibility.md#second-draw-round-4-in-the-records)). A list that is not ours was taken whole as well: of sigrok's 60 decoders that read wires directly, 48 read what the chip sends ([all 60](../heldout/sigrok_list/README.md)). A public lottery put together twelve protocols that did not exist when the circuit was frozen, and AI agents that had not seen the chip wrote them down: with firmware alone, all 12 pass all their tests ([all twelve](../heldout/invented/README.md)). \
Protocols faster than a few ticks per bit do not fit in firmware that moves each bit itself; USB full speed, 10BASE-T, RMII and SpaceWire run on the Protocol Block.

## 10. Verification

![Verilog code, gates, layout and FPGA board, each with its checks and the kind of mistake each check catches; copies with a planted bug must fail the tests and proofs](fig/fig11_verif.png)

*Each form of the design has its own checks, and each check catches a different kind of mistake. The FPGA board is an emulation, there is no silicon yet, and the RTL column of the table says which version of the design a result belongs to. The equality proof is made on the final netlist, after place and route.*

The design grew in steps, and not every check was repeated after every step. \
The "RTL" column says which step a result belongs to ([docs/revisions.md](revisions.md)): *`src/`* (the RTL in `src/`, the submitted design: two Protocol Blocks and no dedicated line units), *`333edc3a`* (the RTL with the shift unit, the four blocks added last and the dedicated line units), *46 taps* (the step before the four blocks), *delay lines* (44 taps), *pre-delay* (the two-core RTL before the delay lines), *one-core*, *older*. \
[docs/verification.md](verification.md) states each claim with the strength of its evidence and what it leaves out.

| Step | Result | RTL | Details |
|---|---|---|---|
| cocotb simulation, full regression of the submitted design | 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped (the reason of each is in the evidence's `summary.tsv`), commit `e2efae78`, 2026-12-25 | `src/` | [evidence](../evidence/regression_r6_8c316b21_20261225) |
| The same on GitHub-hosted runners (`test_all`, run 51777783606) | 238 runs, 1,475 tests, 1,434 pass, none fail, 41 skipped, each with the outcome of the run above and to the same simulated nanosecond; `test_mbus_300` is left out (longer than a hosted job may take) | `src/`, public commit `b8e96e0d` | [evidence](../evidence/ci_test_all_51777783606) |
| Formal on the submitted design | eight scripts, 7 of them ending in PASS: power-on and stopped-hart safety, the SRAM self test and its collars, and the pad register with both Protocol Blocks proved without a depth bound; the Protocol Blocks' pin merge and isolation; core isolation bounded in this script (the proof without a bound is a run of its own, [evidence](../evidence/noninterference_8c316b21_20261225)): no counterexample in 44 clocks from reset, its reachability control PASS (38 clocks); its run was stopped at its first planted bug, and the six were caught in a run beside it; 77 of 77 planted bugs caught in the scripts' own runs. The unbounded proof of the pad register is on a model of its inputs; on the whole chip it is checked for 24 half-clock steps from reset. On v2 the core isolation script ended FAIL on its time limit (three planted bugs caught later with 14,400 s) | `src/` | [evidence](../evidence/formal_src_8c316b21_20261223), [v2 record](../evidence/formal_src_a3aca5e2_20261223) |
| Netlist equivalence of the final placed and routed netlist (MD5 `4ea9936d`), SRAM macros cut out | proved in 6,319 s; with the delay cells cut out (`CUT_DLY=1`, every tap free) proved in 6,204 s, and a copy with two taps of one line swapped is not equivalent (trace at frame 83); against the synthesis netlist only buffers, delay cells, drive strengths and fill, decap and antenna cells differ (v2's `a00336ae`: 2,246 and 2,680 s) | `src/` | [evidence](../evidence/gl_equiv_4ea9936d_20261223), [v2 record](../evidence/gl_equiv_a00336ae_20261222) |
| Gate-level simulation of the final netlist | `test/test.py` 19 of 19 without delays, and with the SDF of each of the three corners; with SDF, 21 tests of six other modules in three corners, 63 of 63 verdicts pass; six more tests of those runs are not counted, the same six as in v2 and v1 (three read the RTL hierarchy and fail at once, three return at once at gate level; `not_counted.txt`); the two delay line tests in each corner; the fine-edge USB test fails its own 1.0 ns bound in the slow corner | `src/` | [zero delay](../evidence/gl_test_4ea9936d_20261223), [taps and USB](../evidence/sdf_tap_4ea9936d_20261224), [SDF](../evidence/gl_sdf_test_4ea9936d_20261224), [other modules](../evidence/gl_sdf_rest_4ea9936d_20261224) |
| FPGA board, v4 and v2 (ZCU104) | v4 (replayer bit `8ead8296`): the registered new-function rows failed the first attempt on their expected values (made with the RTL delay model, `dlyr.cal` 153 against the board's 46) and passed 2 of 2 runs after the expected values were made again without that model (registered before the second attempt); of the 132 v2 replay rows on the v4 bit, 131 PASS, 0 FAIL, 1 NOTRUN that passed when run again ([board v4](../evidence/board_v4_8ead8296_20261223/summary.md)); the board self test (bit `27f8cb46`: the SRAM self test and the bring-up) passed 3 of 3 rounds, registered before the run ([evidence](../evidence/board_selftest_v4_27f8cb46_20261225)).<br>v2: an FPGA emulation of the v2 RTL, not a chip, on the ZCU104 rebuilt to place only in the undamaged clock regions Y0 to Y3 (demo bit `b9921653`, replayer bit `278a2d1c`): bit acceptance and the C2 pin-flag test PASS; the full replay of the 134 rows that passed on v1: 130 PASS and 4 SHORT in the first judgement (093_rffe_s1, 093_rffe_s2, 086_psi5_s1: the FPGA line model, a wired AND of chip and replayer, differs from the simulation bench, which gives the chip priority, and the replayer bit has no `uio_out` probe to rebuild the chip-first line; 095_sbw: the chip reads its own pin back while the line models differ); those four rows were run again with a replayer bit that also probes `uio_out` (`80935b99`, the same rebuilt placement): the first judgement was again SHORT, the judge script of that run was then found to lack the line-level step (`line_level.py`) that the v1 PASS of these rows went through, and an offline rejudgement of the same capture with that step and its rule registered on 2026-12-17, unchanged, gives PASS for all four, while its controls behave as registered (a cut capture and an inverted chip output stay SHORT, another row's expectation fails); this is a rejudgement of one capture, not a new board run; the captured waveforms of 133 rows equal those of v1 to the clock, and the one that differs, `007_can`, differs only in the RTL revision byte (STATUS byte 11, `0x0D` against `0x0E`); C1 (`pelsel.oe`) 3 of 3 and an I2C application of C1 with C2 3 of 3, both registered before the run. Eight hours on the v2 bits: 55 cycles in 488 minutes, each loading both bits again for the C2 pin-flag test and the replay rows `055_jtag_idcode` and `000_abz`, all PASS, on the fifth start; the four earlier starts ended on the soak's judge, the cable server and a monitor rule, not on a chip output, and in the passing start the pin gate read the pins a second time 4 times after a cable-server error; no SWD, CAN or Ethernet peer takes part, so it covers less than the v1 eight-hour run, which failed and is not replaced by it ([8 hours v2](../evidence/board_soak_v2_8h_20261222/README.md)). Observed with probes inside the FPGA: pin voltages and external I2C parts are not seen. The registered negative-control prediction of the replay judges was missed: board and simulation detection agree in 193 of 205 pairs (0.941), below its 0.95 bar | `src/` | [board v2](../evidence/board_v2_b9921653_20261222) |
| FPGA board, the v1 RTL (ZCU104, bit `45bdd3f5`) | an FPGA emulation, not a chip, registered before the run: acceptance and the SRAM self test 3 of 3, USB full speed on the Protocol Block enumerated by a PC 3 of 3, 10BASE-T transmit and CAN at 500 kbit/s agree with the protocol, CAN with errors put in agrees in 28 of 28 steps; the STM32F446 SWD and JTAG records equal those of the previous bit, whose judge reports 3 documented values that differ.<br>The registered 8-hour soak failed after 31 minutes on one STM32F446 SWD read; repeated, the reads differ in 60 % of runs on this bit and on the previous one alike, and the bench cause is not found | v1 `src/` (`a5e5cff8`) | [board v1](../evidence/board_submitted_45bdd3f5_20261208), [soak v1](../evidence/board_soak_45bdd3f5_20261208) |
| cocotb simulation of the four blocks added last | their own modules (`test_mbist`, `test_mbist_chip`, `test_dbg`, `test_isa3`, `test_tickgen`, `test_tickgen_chip`, `test_int6_cross`) and a selection of the other modules after each merge and after the fixes; not every module | `333edc3a` | [docs/revisions.md](revisions.md) |
| cocotb simulation, full regression of F5t-d66, the RTL before the area reduction | 141 runs (140 modules; `test_mbist` runs twice, once per SRAM model), 804 tests, 789 pass, none fail, 15 skipped (5 need a netlist with SDF; 10 are the halves of the two `test_mbist` model runs, each test running in one of them), on the tree of `4c72459`, 2026-11-18; `src/` stayed at `3bd13cb7` (F5t-d66) throughout; each job copied the test tree when it started, and three jobs took commits made during the run (`test_reset_release` took `3b61133`, `test_host_bringup` and `test_host_partial` took `ff405ac`: a test fix and a host library fix) | F5t-d66 | [evidence](../evidence/regression_d66_4c72459) |
| cocotb simulation, full regression of `333edc3a` | 151 runs, 864 tests, 846 pass, none fail, 18 skipped (6 need a netlist with SDF; 12 are the halves of the two `test_mbist` model runs), on the tree of `8135119`, 2026-11-22 | `333edc3a` | [evidence](../evidence/regression_int8su_8135119) |
| cocotb simulation, full regression of `c74b3267` (declaration fix, before the shift unit) | 143 runs (142 modules; `test_mbist` runs twice, once per SRAM model), 815 tests, 799 pass, none fail, 16 skipped (6 need a netlist with SDF; 10 are the halves of the two `test_mbist` model runs), on one copy of the tree of `3c7a8cf`, 2026-11-19 (`src/` `c74b3267`; no test, firmware or host file changed after it) | `c74b3267` | [evidence](../evidence/regression_c74b_3c7a8cf) |
| cocotb simulation, full regression of the area-reduced RTL | 141 runs (140 modules; `test_mbist` runs twice, once per SRAM model), 804 tests, 789 pass, none fail, 15 skipped, on the tree of `1ace5f4`, 2026-11-18 (`src/` `e400b30e` of `a4861cf`, the Verilog of `2ad37f2`; no commit during the run); then the eight modules whose files changed after `1ace5f4`, on the tree of `ab7b7a0` (2026-11-19): 43 tests, 41 pass, none fail, 2 skipped, CAN controls 19 of 19 | area-reduced RTL | [evidence](../evidence/regression_area_1ace5f4), [evidence](../evidence/regression_area_changed_ab7b7a0) |
| cocotb simulation, full regression | 130 modules, 715 tests, all pass, none skipped, on commit `80f6218`.<br>See the note below the table | delay lines | [evidence](../evidence/regression_80f6218_20261113) |
| cocotb simulation, later run of the whole tree | 131 modules, 721 tests on commit `2f8eae4`: 718 pass, 2 skipped (they need a netlist with SDF), 1 fails: `test_can_gen_rates`, late on purpose, failed by the late flag check at the end of the test.<br>Marked in `bea5db6`; its module then passes 8 of 8 alone, and the whole tree was not run again | delay lines | [evidence](../evidence/regression_2f8eae4_20261113) |
| cocotb simulation, full regression before the delay lines | 129 modules, 707 tests: 704 pass, 3 fail | pre-delay | [evidence](../evidence/regression_698c6c5_20261113) |
| Planted bugs: every test and proof must reject a broken copy | `test/controls.sh` 43 of 43 caught on the delay-line RTL (the 27 of the delay lines among them), and 13 of 13 in the training firmware; the whole list, 80 of 80 caught, before the delay lines.<br>The four blocks added last brought their own.<br>Four entries of `test/controls.sh` and one of the power-on proof that the fixes of `14e8b4b` had left pointing at old source were re-targeted in `dba923b` and caught; `tools/ctl_apply.sh` finds no planted bug of any list that leaves its file unchanged on `src/` (since 2026-11-24: before, it misread the lists of `test/controls_mbist.sh` and `formal/run_formal_mbist.sh` and did not read three others, [mbist.md](mbist.md#controls-testcontrols_mbistsh)); the MBIST controls run again on `src/`: 9 of 9 caught.<br>On `src/` the 57 entries of the four blocks added last and of the review fixes were run and all caught ([`evidence/controls_int6_5861f2d`](../evidence/controls_int6_5861f2d)).<br>**All fifteen scripts (`test/controls*.sh`) were run again in full on `src/`: 477 of 477 caught** ([evidence](../evidence/controls_e80d7aa8_20261225)). Two of them had first been cut off by the time limit of a slow PC and were run again | `src/`, delay lines, pre-delay | [section 2](verification.md#2-planted-bugs-controls) |
| Formal, one instruction from any state: every instruction word against a model written from the manual | all 65,536 words on both harts of a core, 24 of 24 proofs; of 195 changed circuits the proof noticed 190; 5 change nothing that a program could notice | `src/` | [evidence](../evidence/isa_proof_8c316b21_20261227/README.md) |
| Formal, no depth bound: every hart isolated from the other three | 549 and 331 claims between the cores, 75 and 74 inside a core, each proved in two ways; <!-- num:nonint_controls -->63<!-- /num --> of 63 controls (planted faults and left-out shared signals) caught by a run that breaks a claim | `src/` | [evidence](../evidence/noninterference_8c316b21_20261225) |
| Formal, no depth bound: hart isolation in a core; power-on and stopped-hart safety of the chip | proved (k-induction and PDR), with 13 of 13 and 36 of 36 planted bugs caught (`formal/logs/iso_20261120_044547`, `formal/logs/por_20261120_051925`); hart isolation again on the RTL in `src/`, 13 of 13 ([evidence](../evidence/formal_iso_pel_v4_20261224)) | `333edc3a`; isolation also `src/` | [section 3](verification.md#3-formal-proofs), [`formal/README.md`](../formal/README.md) |
| Formal, no depth bound: the shift unit; the launcher | proved, with 9 of 9 and 8 of 8 planted bugs caught (`formal/logs/su_20261120_011713`, `formal/logs/pel_20261120_013225`) | `333edc3a` | [section 3](verification.md#3-formal-proofs), [`formal/`](../formal) |
| Formal, the blocks added last on their own | SRAM self test: k-induction and BMC pass, 18 of 18 planted bugs caught, and 8 of 8 in the column check; tick generator: proved, 11 of 11 ([docs/mbist.md](mbist.md), [docs/tickgen.md](tickgen.md)) | `333edc3a` | [`formal/logs`](../formal/logs) |
| Formal, bounded: core isolation; the shared SRAM's port arbiter | bounded checks only, not proofs: core isolation is checked for 43 clocks from reset (the reachability control first sees core 1 differ at clock 38), 6 of 6 planted bugs caught; the arbiter for 17 clocks with the short fill and 134 with the full fill, 9 of 10 planted bugs caught, one undecided.<br>No unbounded proof of the arbiter; core isolation has one on the RTL in `src/` (row above) | `333edc3a` | [`formal/logs/coreiso_20261120_082354`](../formal/logs/coreiso_20261120_082354), [`formal/logs/shm_20261120_021055`](../formal/logs/shm_20261120_021055) |
| Formal, USB line unit of `333edc3a` | proved without a depth bound (k-induction) with the rules of the fine edges; loopback bounded to 135 and 220 clocks; 13 of 13 planted bugs caught (`formal/logs/usb_fs_20261120_015658`); in `src/` USB is firmware on the Protocol Block and this proof has no RTL left | `333edc3a` | [docs/usb_fs.md](usb_fs.md) |
| Formal, Ethernet receiver, RMII and SpaceWire line units, capture | proved without a depth bound, with 6, 5, 4 and 19 planted bugs caught (`formal/logs/eth_rx_20261120_013156`, `rmii_20261120_013159`, `spw_20261120_013216`, `capture_20261120_020336`) | `333edc3a` | [section 3](verification.md#3-formal-proofs) |
| Reference model in lockstep (`tools/peiss`), one core and both cores | 3/3 and 1/1 | delay lines | [docs/iss.md](iss.md) |
| Third-party device models (`cocotbext-uart`, `-spi`, `-i2c`) | 14/14: 7 sessions pass, and each of 7 planted faults is seen by the model | pre-delay | [docs/thirdparty.md](thirdparty.md) |
| Static deadline check (`tools/petime.py`) | the 183 firmware files of the submitted tree ([evidence](../evidence/petime_v4_20261225/summary.md)): `PASS` 57, no deadline 43, `VIOLATION` 3 (two false alarms and one meant), `UNDECIDED` 73 (not a pass), and 7 files that the tool cannot read; with every setting at 0, `PASS` 61 and `UNDECIDED` 67 | firmware | [docs/petime.md](petime.md) |
| Gate-level simulation | `test/test.py` 19/19 on the final netlist (MD5 `4ea9936d`) | the RTL in `src/` | [`evidence/gl_test_4ea9936d_20261223`](../evidence/gl_test_4ea9936d_20261223) |
| Netlist equivalence, SRAM macros cut out | Final netlist `4ea9936d`: proved in 6,319 s (6,204 s with the delay cells cut out, and two swapped taps are disproved, [evidence](../evidence/gl_equiv_4ea9936d_20261223)); on `4ea9936d`, of 15 copies with one cell changed, the proof script rejects 12 with a trace and leaves 3 undecided; of the 14 counted copies (`swap_shmwe` is left out, as registered), 12 were caught under the condition set first, so that item was not met, and 14 under the replay rule set afterwards (12 by the script, 2 by a replay from reset; [evidence](../evidence/gl_equiv_4ea9936d_20261223/mutants_4ea9936d/README.md)); on v2's `a00336ae`, of 15 copies, 14 are rejected with a trace and one is left undecided by the proof (a write enable of `u_shm`, `swap_shmwe`); a gate-level simulation of `test_shm` tells it apart on the v2 netlist (2 of 3 tests fail on the changed netlist, 3 of 3 pass on the unchanged one), the unmodified copy proved again.<br>One-core: proved in 289 s; 10 of 10 netlists with one cell changed rejected | the RTL in `src/`, one-core | [section 5](verification.md#5-gate-level-sequential-equivalence) |
| SDF simulation of the final netlist `4ea9936d` (`test/test.py`), fast, typical and slow corners (the v2 netlist `a00336ae` and the v1 netlist `d5e01a4c` passed all three too) | `test/test.py` 19/19 in each of the three corners at 50 MHz, no SDF error | the RTL in `src/` | [evidence](../evidence/gl_sdf_test_4ea9936d_20261224), [v2](../evidence/gl_sdf_test_a00336ae_20261223), [v1](../evidence/gl_sdf_test_d5e01a4c_20261209) |
| SDF simulation of the final netlist `4ea9936d`, three corners | the two SDF tests of `test_dly` 2/2 in each corner; the fine USB edge test of the Protocol Block firmware: fast PASS (consecutive 0.400 ns), typ PASS (0.584 ns), slow **FAIL** on the test's own bound of 1.0 ns (consecutive 1.220 ns, paired 1.040 ns; inside TDJ1 and TDJ2; cause: a slow-corner tap of the output lines (1.17 to 1.29 ns) is longer than the bound, and the 3 and 5 taps the firmware picks with `cal` 15 err in opposite directions; not the RTL logic) | the RTL in `src/` | [evidence](../evidence/sdf_tap_4ea9936d_20261224) |
| Mutation testing of `c74b3267` (`src/` without the shift unit) | 1,126 mutants weighted to the lines the area reduction changed. As first counted: 877 killed, adjusted 78.8 %, raw 78.0 %, both lower bounds (150 survivors not run against all their cases; 41 passing cases missing from the case list); lowest `pe_shm` 39.9 % (31 mutants of its write queue reached by none of the 748 cases run). Counted again with the tests for its gaps (109 more killed) and the 41 cases (3 more): 989 killed, adjusted 88.9 %, raw 88.0 %, still lower bounds (97 undecided), `pe_shm` 91.4 %; `pe_pblock.v` not in its sample (next row) | `c74b3267` | [docs/mutation.md](mutation.md#third-campaign-the-area-reduced-rtl-c74b3267) |
| Mutation testing of the RTL in `src/` (a sample) | 1,652 mutants of every file of `src/` (seed 7, a cap per module): 1,363 killed, 16 equivalent (all proven formally), raw 82.6 %, adjusted 83.4 %, both lower bounds (252 survivors with infected cases not run); after that run further tests caught 200 of the 287 that it did not catch, 75 are proven equivalent and 4 are in a module that the chip does not use; 8 are open, because no document says which behavior is right; measured on `042dc351`, whose `src/` and `macro/` are this tree's; the six test files and the one test added since were not run | `8c316b21` | [docs/mutation.md](mutation.md#fifth-campaign-v4-src-8c316b21) |
| Mutation testing of the shift unit (`src/` `333edc3a`) | every candidate of `pe_pblock.v` and of the lines it changed in three other files, 1,575 mutants: 1,430 killed, 45 equivalent (all proven formally), adjusted 93.9 %, raw 91.2 %, both lower bounds (88 survivors run only against their infected cases of 10 s or less); `pe_pblock` adjusted 93.9 % | `333edc3a` | [docs/mutation.md](mutation.md#fourth-campaign-the-shift-unit-src-333edc3a-mut6-su) |
| Mutation testing, SDF simulation, vendor IP as the host | 738 mutants on an early one-core RTL (98.0 % and 98.9 %); 21/21 per corner; unmodified Xilinx AXI IIC and AXI Quad SPI drove the chip | older | [docs/mutation.md](mutation.md), [section 6](verification.md#sdf-timing-simulation), [section 8](verification.md#8-co-simulation-with-unmodified-vendor-ip) |
| FPGA boards (ZCU104 at 50 MHz, KD240 as peer and host) | one-core RTL: self test sections 1 to 16, 279 passes, 0 fails.<br>Older RTL: 8 hours, 1,252,406 passes, 0 fails.<br>Two-core RTL: the area-reduced RTL without the shift unit (bit `cc9fbbae`) against a PC's USB host, a CAN controller, a PC network card and an STM32G474 (SWD); the RTL of `333edc3a` in the SPI roles: the shift unit as SPI master at 12.5 MHz, mode 3, against an STM32G474 (bit `f6e7c3de`), also for 24 hours (MISO 1,589,690 of 1,589,702 transfers right, 12 wrong within 190 s, each the G474's reply shifted by whole bits (1 to 8), as from a slave without NSS that counted extra SCK edges; in a 30-minute rerun an extra SCK edge between transfers, on the line the chip releases, shifted one transfer by one bit on a slave without NSS and was ignored by a slave with NSS ([analysis](../evidence/board_spi24h_analysis_0eeefc8d_20261123)); that this was the cause of the 24-hour errors is not confirmed) and with the chip's CS as the G474's hardware NSS (20 of 20 with CS, `ff` 10 of 10 without), and as SPI device at 9 MHz (260 of 260 both ways, bit `0eeefc8d`; 18 MHz does not work); with bit `0eeefc8d` also a PC's USB host, CAN with the KD240 at 250 and 500 kbit/s both ways, SWD reading an STM32G474 and 10BASE-T transmit to a PC network card | one-core, older, area-reduced, `333edc3a` (the shift unit in the SPI roles, USB, CAN, SWD, 10BASE-T transmit) | [section 9](verification.md#9-fpga-boards) |
| Static timing and physical checks | [section 11 below](#11-physical-implementation) | pre-delay, delay lines, 46 taps, `333edc3a` |  |

The last full regression is that of the submitted design (239 runs, 1,473 tests, none failed, 38 skipped; the first row of the table above). \
The last one with no test skipped is that of `80f6218` (130 modules, 715 tests, on the RTL with the delay lines); the later run of the whole tree on `2f8eae4` has one failure on the late flag check, explained and fixed in the test. \
The whole account is in [docs/revisions.md](revisions.md#the-regressions-of-the-step-with-the-delay-lines).

Four points about method:

- **A check that cannot fail shows nothing.** \
  Tests and proofs come with broken variants (a wired AND made "high wins", an `adc` without carry, a tap mapping off by one) that must fail.
- **Who judges the pins.** \
  A reading of every test module graded 122 modules; those added since are not graded. \
  In 103 of the 116 modules of the first reading the pins are judged by a model that does not share the firmware's reading of the bus, in 13 by a model of the same author. \
  By the stricter rule of [docs/evidence_grades.md](evidence_grades.md) no module has a third party judging most of its tests; the third-party judging on the two-core RTL is the 14 tests of the table and a CAN board check against a real CAN controller ([docs/can.md](can.md#board-check-2026-11-17)).
- **Where a passing test proves less than its name.** \
  The same reading listed 431 such places ([docs/test_gaps.md](test_gaps.md)). \
  None is a known fault of the design. \
  One was fixed at once and 62 more were worked on since: 35 fixed, 13 partly fixed, and 14 that only lacked a planted bug got one, with 76 planted bugs in `test/controls_gaps.sh`. \
  The rest of the list is the work that remains on the tests.
- **Evidence with hashes.** \
  [`evidence/`](../evidence) holds the logs of the runs this page cites, with a receipt each and the SHA-256 of every file (`tools/evidence_check.py` recounts them). \
  `tools/ledger_check.py` compares the numbers of this page and of `docs/` with [docs/ledger.yaml](ledger.yaml), which names the raw file behind each number or marks it as kept outside the repository (run H1, the H4 runs before H4d and the earlier partial runs with the delay lines are).

The steps of the RTL, what was run on each and every hardening run: [docs/revisions.md](revisions.md); the older steps: [docs/verification.md, Revisions](verification.md#revisions) and [evidence/docs_record_20261211/int5.md](../evidence/docs_record_20261211/int5.md).

## 11. Physical implementation

![Five steps from Verilog code to gates, layout, checks and the GDS file for the factory](fig/fig12_phys.png)

*Synthesis turns the Verilog into gates, place and route gives every gate its place and its wires, and the layout must pass every check before it can be made. The pictures are symbols, not the real layout; the five orange blocks stand for the SRAM macros.*

The design is hardened with the Tiny Tapeout IHP flow (LibreLane): by the official flow on GitHub (run 51475500121: GDS, precheck 10 of 10, gate-level test 19 of 19, worst setup slack 1.634 ns, worst hold slack 0.078 ns), and locally in the flow's container with LibreLane 3.1.0rc1 and the PDK of the official actions.
The local run of the final layout of the RTL in `src/`:

| Item | The final layout of the RTL in `src/` (local) |
|---|---|
| Setup worst slack (slow corner) | 1.674 ns |
| Hold worst slack (fast corner) | 0.079 ns |
| Max slew, capacitance and fanout violations | 0, 0, 1 (one clock tree leaf buffer drives 9 cells; the library's default limit is 8) |
| Utilization (of it standard cells) | 80.7 % (74.4 %) |
| Against the v2 layout (netlist `a00336ae`, commit `6b7d6b93`) | slack in the slow corner 1.813 to 1.674 ns, removal slack in the fast corner 0.276 to 0.118 ns, power 26.9 to 27.6 mW, max fanout items 0 to 1 ([v2 record](../evidence/physical_rc1_6b7d6b93_20261221), [v4](../evidence/physical_v4_9cae4381_20261223)) |
| LVS, routing DRC, antenna, illegal overlaps | 0, 0, 0, 0 |
| Precheck (KLayout DRC and the Tiny Tapeout checks) | passes locally ([evidence](../evidence/layout_v4_local_9cae4381_20261223)); 10 of 10 on the layout of the official flow ([evidence](../evidence/official_ci_v4_51475500121)) |
| Gate-level simulation of the netlist | `test/test.py` 19/19 ([`evidence/gl_test_4ea9936d_20261223`](../evidence/gl_test_4ea9936d_20261223)) |
| Flow setup | `src/config.json` of this tree, with a user SDC |
| Evidence | [`evidence/physical_v4_9cae4381_20261223`](../evidence/physical_v4_9cae4381_20261223) |

Clock 20 ns (50 MHz) in three corners: fast 1.32 V -40 C, typical 1.20 V 25 C, slow 1.08 V 125 C. \
`src/config.json` uses a user SDC (`pe_dly_pnr.sdc` for place and route, `pe_dly.sdc` for signoff) that excepts the paths through the bypass multiplexers and the calibration chain of the delay lines; the official flow runs with it; the organisers (Jane Street) confirmed on 2026-11-21 that a user SDC is taken this way and replaces the default constraints. \
The final netlist (MD5 `4ea9936d`) is proved equivalent to the RTL ([evidence](../evidence/gl_equiv_4ea9936d_20261223)) and was simulated with its layout delays in three corners ([section 10](#10-verification)).

The runs before and after it, and what each changed, are in [docs/revisions.md](revisions.md#hardening-runs). \
`tools/hard_gate.py` reads a run's reports and fails it on the problems the flow lets through as warnings: a resolved setup that differs from the committed one, a netlist of another source tree, slew or capacitance violations on SRAM macro pins, fanout violations outside the clock tree leaves, a slow macro clock pin.

Not verified: RMII at 100 Mbit/s is a simulation result, and support on a real chip is not claimed until a setup and hold budget in both directions over process, voltage and temperature, including the PHY and the board, closes; it depends on the Tiny Tapeout clock input and output paths, whose delays are not in this block's timing analysis and are not known for the IHP shuttles ([docs/rmii.md](rmii.md)).

**Magic DRC.** \
Magic's technology file for this process has no exceptions for the SRAM macros, so it flags their inner layout. \
The final layout has 426,605 items and no illegal overlap, all inside the five SRAM macro boxes ([evidence](../evidence/physical_v4_9cae4381_20261223)). \
`src/config.json` keeps the flow from stopping on them; the signoff DRC is the KLayout deck of the precheck, which passes.

**Power and pins.** \
The static IR analysis of the final layout (typical corner, vectorless, the block's own grid without the Tiny Tapeout power switch) gives 27.6 mW and a worst drop of 1.43 mV ([evidence](../evidence/physical_v4_9cae4381_20261223); v2: 26.9 mW). \
Both are explained, with their limits, in [docs/verification.md, section 11](verification.md#11-what-is-not-verified).

![The final layout, 1.72 mm by 0.71 mm. Along the lower edge the five memories: program and shared memory of core 0, capture memory, shared and program memory of core 1. Above and between them every flip-flop in the color of its block: core 0 947, Protocol Block 0 1,757, core 1 679, Protocol Block 1 589, delay lines 214, capture 147, edge launcher 106, everything else 642.](fig/fig17_die.png)

*The final layout, to scale. One colored mark is one flip-flop (one stored bit), drawn where the tools placed it; its color is the block it belongs to, read from the names in the netlist ([table and script](fig/src/die)). The edge launcher takes 106 of the 5,081 flip-flops.*

The five macros take 295,275 um2, about a quarter of the core area. \
The block is 1724.16 x 710.64 um. The macros stand 15.12 um above its lower edge, those of core 0 on the left, those of core 1 on the right and the capture memory between them; all 43 signal pins are on the upper edge, at its left end. \
They stand in one row at a spacing that is a multiple of the pitch of the block's power stripes, so the same vertical stripes pass through the power columns of every macro ([docs/architecture.md, Memory choice](architecture.md#memory-choice)).

**How the memories get their power.** \
Each memory has a supply for its logic (`VDD!`), one for its cells (`VDDARRAY!`) and ground, all on Metal4. \
Stripes over the full height of the block run through its ground columns and through the four `VDD!` columns in its middle. They are power pins of the block, so the grid of the whole chip reaches them from above. \
The `VDDARRAY!` columns have no such pin. They are fed inside the block: the pieces of stripe over them are joined to the four `VDD!` stripes by a strap on Metal3 below each memory. \
`src/pdn_cfg.tcl` draws all of this itself, in place of the step `ExtendPowerStripes` of Tiny Tapeout's SRAM example, and stops the flow when a supply pin of a memory is not reached. The LEF files of the memories are the unchanged ones of the PDK. \
The layout matches its netlist in LVS, and the power report says that all shapes of both supplies are connected ([report](../evidence/physical_v4_9cae4381_20261223/irdrop.rpt)). \
We described this connection to the organisers. On 2026-12-14 they called it reasonable and said that Tiny Tapeout has the last word; if a change of the power grid is asked for, it can be made after the deadline. \
Comments in `src/pdn_cfg.tcl` still call two of these parts experiments and "not a submission path". They were written when the parts were first tried; the submitted layout uses both.


The metrics and reports of the final layout are in [`evidence/physical_v4_9cae4381_20261223`](../evidence/physical_v4_9cae4381_20261223) (v2: [`evidence/physical_rc1_6b7d6b93_20261221`](../evidence/physical_rc1_6b7d6b93_20261221)), its gate-level test in [`evidence/gl_test_4ea9936d_20261223`](../evidence/gl_test_4ea9936d_20261223). \
For the one-core RTL they are in [`evidence/physical_422ec10`](../evidence/physical_422ec10) (setup 1.267 ns, hold 0.101 ns, no slew or capacitance violation, utilization 43.9 %); only the full path reports of that run are outside the repository.

## 12. Limits and known issues

| Item | State |
|---|---|
| Three defects in the submitted RTL | A launch that changes an enable bit (`pelsel.oe`) is undone after one clock if the hart that armed it executes a `.h` pin write in the clock in which it fires. A pin conflict that begins and ends while the last byte of a `CONT_R` is on its way to the host is reported by no read. When the Protocol Block is a device and the host lifts the select line for less than 40 ns, the first bit after that can be wrong.<br>Found on 2026-12-27, after the freeze; no program in the repository is affected, and all three can be avoided ([errata.md](errata.md)) |
| Real external devices | With the submitted RTL (bit `c16c4d8b`) an STM32G474 met the chip over wires: its hardware units in eleven protocols, SWO and I2S that the chip only received, and five drawn protocols and PS/2 ([units](../evidence/board_g474_units_c16c4d8b_20261226/summary.md), [SWO and I2S](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md), [drawn and PS/2](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)).<br>Earlier, four protocols met one on the FPGA board, on bit `ad022a41` of F5t-d66's RTL ([docs/brief.md](brief.md)).<br>USB, CAN and 10BASE-T transmit on 2026-11-18: a PC's USB host found `usb_dev.pe` 10 of 10 times (8 configured with no error) and configured it 3 of 3 more times on 2026-11-19; the KD240's CAN controller through a transceiver, 250 kbit/s both ways with every frame exact; a PC network card, 50 of 50 10BASE-T frames byte-exact.<br>The bit of the area-reduced RTL (`1ea8457`, bit `cc9fbbae`; its Verilog differs from `src/` of this tree only by SRAM input buffers that are wires on the FPGA and the two declaration lines of `a3aed55`) met the same three: CAN 50 of 50 and 20 of 20 exact and 10BASE-T 50 of 50 byte-exact on 2026-11-18, the USB host 3 of 3 configured on 2026-11-19 (0 of 3 on 2026-11-18 while the PC's hub port was out of service, where the F5t-d66 bit failed too); bring-up 15 PASS, 0 FAIL, 1 SKIP and the SRAM self test 10 of 10 ([evidence](../evidence/board_area_cc9fbbae_20261118), [evidence](../evidence/board_usb_replug_20261119)).<br>SWD on 2026-11-19, both ways, on bit `ad022a41`: an ST-Link V2-1 with OpenOCD read its DPIDR 10 of 10 times at 480 kHz and 5 of 5 at 240 and at 100 kHz, and failed at 950 kHz, below the simulated limit of that firmware; and the chip as SWD host (`swd_host.pe`) read the DPIDR of an MCU, an STM32G474 on a NUCLEO-G474RE, 20 of 20 times, while with P0/P1 taken off the pins by the board's loop mode and with the SWDIO wire unplugged it read no reply 5 of 5 times each; on the area-reduced bit `cc9fbbae`, `swd_host_gen.pe` powered up the MCU's debug domain and read its CPUID (`0x410FC241`, Cortex-M4) and DBGMCU_IDCODE (`0x20036469`, STM32G47x) through the MEM-AP ([docs/swd.md](swd.md), [evidence](../evidence/board_swd_stlink_20261119), [evidence](../evidence/board_swd_host_g474_20261119), [evidence](../evidence/board_swd_mem_g474_cc9fbbae_20261119)).<br>Not yet: a PC sending to the chip's Ethernet receiver (the receiver parts were fitted later, on the KD240 setup, and a receive run on a KD240 bit is named in [evidence/board_submitted_45bdd3f5_20261208](../evidence/board_submitted_45bdd3f5_20261208/summary.md), but its record is not in this repository), a JTAG adapter, a PS/2 device, an LED or a sensor.<br>For the rest the other side was a simulation model, vendor IP in co-simulation, or the second FPGA board<br>On 2026-11-23 bit `0eeefc8d` (`333edc3a`) also met an STM32G474 as encoder hardware (TIM3 and TIM2 counting the chip's A, B and Z as predicted, [evidence](../evidence/board_abz_g474_0eeefc8d_20261123)) and as SPI master reading and writing the chip as a W25Q flash, an FRAM and an SD card, byte for byte as predicted in a second run after our G474 firmware's inverted CS made the first differ ([evidence](../evidence/board_spidev_g474_0eeefc8d_20261123)); the same evening it read and wrote the chip as a Microwire EEPROM (93LC46B) and, as an SPI slave with hardware NSS, an edge counter and its CRC unit, saw exactly the errors the chip put in on purpose and read the chip's general SPI master in modes 0 to 3 and LSB first, all as predicted ([SPI modes](../evidence/board_smg_g474_0eeefc8d_20261123), [Microwire](../evidence/board_mw_g474_0eeefc8d_20261123), [errors](../evidence/board_inject_g474_0eeefc8d_20261123)); in all of these the G474 runs our firmware. |
| An error with no known cause | A 24-hour SPI run of an earlier version (`333edc3a`, its shift unit as SPI master at 12.5 MHz against an STM32G474) read 12 of 1,589,702 transfers wrong, all within 190 s. The cause is not found ([the run](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz)). |
| Errors in 8 hours, with the submitted RTL | In an 8-hour run against an STM32G474, five of 550 rows had errors, in two of the ten rounds: some of what the chip sent as UART or as SPI controller did not arrive, or arrived wrong. The likely cause is our test bench, not the chip, but that is not proved ([the rows](../evidence/board_g474_soak_c16c4d8b_20261226/summary.md#the-rows-that-failed)) |
| The RTL in `src/` is new | It is `333edc3a` with the shift unit grown into the Protocol Block, a second Protocol Block in core 1 and the dedicated line units removed ([revisions.md](revisions.md)).<br>On it: the full regression (239 runs, none fail; eight runs cut off by a PC shutdown and run again), eight formal scripts (7 of them ending in PASS; core isolation bounded, no counterexample in 44 clocks from reset, its run stopped at its first planted bug and its six caught in a run beside it; 77 of 77 planted bugs caught in the scripts' own runs), the sequential equivalence of its final netlist, the AXI co-simulations ([section 10](#10-verification)) and an FPGA emulation against the FPGA's own replayer (real devices: those of the v1 RTL, and on the v2 RTL an STM32G474 as SPI host, [evidence](../evidence/board_k3b_v2_504654b1_20261223); on v4 the same host, over [SPI](../evidence/board_k3b_v4_c16c4d8b_20261224) and over [I2C](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md), and the built-in SPI, I2C and CAN controllers of the Zynq device around the FPGA; none on v3).<br>Repeated on it since: hart isolation within a core and the launcher proof ([evidence](../evidence/formal_iso_pel_v4_20261224)); the other 20 formal scripts, 17 of which pass as whole scripts and three only in pieces ([evidence](../evidence/formal_rest_8c316b21_20261224)); and the launcher sweep against an STM32G474 ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224)).<br>Not repeated on it: the Linux-host board runs.<br>The registered 8-hour soak of the v1 RTL's bit `45bdd3f5` failed after 31 minutes on one SWD read of an STM32F446; repeated, those reads differ in 60 % of runs with the previous bit `60158602` too, and the bench cause is not found ([v1 soak](../evidence/board_soak_45bdd3f5_20261208)). The 8-hour self test of bit `0eeefc8d` (`333edc3a`) failed in 1 of 10,240 rounds, in the bring-up spi check's 32-entry capture, and was not repeated ([evidence](../evidence/board_selftest_soak_0eeefc8d_20261123)).<br>Mutation testing ran on `c74b3267`, the two-core RTL before the shift unit (adjusted 78.8 %, a lower bound, as first counted; 88.9 % counted again with the gap tests), and on `333edc3a` for the shift unit and the lines it changed (adjusted 93.9 %, a lower bound).<br>At gate level its final netlist ran `test/test.py` without delays and with the SDF of the fast and slow corners, and 21 tests of six other modules with the SDF of each corner (63 of 63 verdicts); the other modules not |
| A program cannot see an empty queue | `txb.nb` tells a program that the queue to the host is full; nothing tells it that the queue is empty. A protocol whose next step has to wait until the host has read everything needs a wire from `uo[1]` (data for the host) to a free input `ui[7:3]` ([found with `inv_ds`](../heldout/invented/inv_ds/repair/repair.md)). |
| Delay lines | Most tests use a delay model in RTL simulation (770 ps per tap by default).<br>With the SDF of the final netlist in three corners the calibration count and every tap were measured ([docs/dly.md](dly.md#sdf-gate-level-run-of-the-final-netlist)); the fine USB edge test fails in the slow corner on its own bound of 1.0 ns.<br>Nothing is on silicon.<br>No test receives USB with an input line on, and the training firmware has only met the delay model |
| Proofs of the new blocks | The isolation of the harts and of the cores is proved without a bound on the RTL in `src/` ([evidence](../evidence/noninterference_8c316b21_20261225)); the script of `formal/` for the cores is an older check, to a bounded depth only: on the RTL in `src/` 44 clocks from reset, the first difference of core 1 possible at clock 38 ([evidence](../evidence/formal_src_8c316b21_20261223)). The shared SRAM arbiter is checked to a bounded depth only, on `333edc3a` (core isolation then 43 clocks from reset) and again on the RTL in `src/`, with one planted bug undecided both times ([evidence](../evidence/formal_rest_8c316b21_20261224)). |
| Layout margins | No layout has comfortable margins.<br>The final layout of the RTL in `src/` has a hold slack of 0.079 ns in the fast corner and a setup slack of 1.674 ns in the slow corner, with no slew or capacitance violation and one fanout item (a clock tree leaf buffer drives 9 cells, one above the library's default limit of 8); its removal slack in the fast corner is 0.118 ns ([evidence](../evidence/physical_v4_9cae4381_20261223)) |
| Four harts together | Four different protocols at once in RTL simulation (`test/test_four_protocols.py`: SPI by the shift unit, UART, I2C, DShot600, each protocol's edges at the same clocks as alone) and on the board (SPI, UART, WS2812, DShot600, in loop mode with no receiving device, judged by the chip's own capture; equal to the prediction to the clock once the start phase was fixed, [evidence](../evidence/board_k2v2_four_harts_0eeefc8d_20261123)).<br>The capture and line mode serve core 0 only.<br>A host read or the Protocol Block can take the shared SRAM port from a hart for one tick ([docs/host_read_steal.md](host_read_steal.md)) |
| I2C target, a START or STOP while it sends | Found and corrected on 2026-12-24, in firmware only. The twelve target firmware files did not see a START or STOP that the controller put in place of a data bit the target was sending (0 of 26 and 0 of 26 cases passed with `i2c_target_gen.pe`), and could then disturb other devices on the bus ([evidence](../evidence/i2c_midread_start_8c316b21_20261224)).<br>All twelve see it now: `test_i2c_midread` 9 of 9, `test_i2c_midsend_a` 6 of 6, `test_i2c_midsend_b` 7 of 7 ([evidence](../evidence/r4_rerun_20261224)). What remains: there is no spike filter, so an SDA line pulled low by anything while SCL is high and the target sends a 1 is taken for a START ([docs/i2c.md](i2c.md)). Not run on a board |
| RXN tail bit count | One register of the Protocol Block (`r_tln`), not one per RX FIFO entry: a tail word still unread when the next frame's tail word is pushed reads the newer count. The firmware must read each tail word before the next frame ends; `test_su_rxn_tail_reg` fixes the behaviour ([docs/pblock.md](pblock.md)). |
| Two tests that skip by design | `tools/sim_gap_check.py` passes with no open entries. `test_ds1302_edge_count_1000` and `test_cbm_iec_edge_debug` skip under the default conditions (count_1000 needs DS1302_SCALED, edge_debug needs CBM_IEC_CASE; [the run with the tree's own arguments](../evidence/edge_default_8c316b21_20261224)); a run that names them runs them anyway and fails, on v2 and v4 alike ([the x64 folder](../evidence/x64_8c316b21_a3aca5e2_20261224)). `test_mbus_edge_longest_answer` has its v4 run in the x64 folder and a second run in [x64_add3](../evidence/x64_add3_8c316b21_20261224). Every other test of the tree has a passing run on the RTL in `src/` with its current files |
| Speed | One data bit costs a few instructions, so firmware protocols top out near 3 MHz.<br>USB full speed, firmware on the Protocol Block, has edges on a 10 ns grid; with the fine edges of the delay lines, gate-level simulation of the final netlist at the chip core's pins (no multiplexer, pads, board or host) keeps the source jitter limits TDJ1 and TDJ2 in three corners and fails the test's own bound of 1.0 ns in the slow corner (1.220 ns, [evidence](../evidence/sdf_tap_4ea9936d_20261224)) |
| SRAM macros on silicon | No evidence that the macros work on CMOS5L beyond the PDK providing them.<br>The self test lets the host find a failing macro, and core 1 runs firmware from its own memories if one of core 0 fails, but nothing replaces a failing macro, and the self test has met only the PDK model and a fault model in simulation and, on the FPGA board, the memories that stand in for the macros ([evidence](../evidence/board_selftest_v4_27f8cb46_20261225/summary.md)) |
| Power of the memory cells | The cell supply of the five memories has no power pin of its own on the block; a Metal3 strap inside the block feeds it ([how](#11-physical-implementation)).<br>LVS and the power report are clean. The organisers found it reasonable; no answer from Tiny Tapeout has reached us yet |
| Search for a host's window | The host's clock has to run evenly inside a transfer. In simulation bits up to 14 ns longer or shorter leave both ends within 2 clocks. At 28 ns the program of the board runs had both ends within 2 clocks in only 6 of 12 searches, and the program without the launcher in 12 of 12. A clock that now and then stops for 0.35 us or more inside a transfer gives a wrong window in most searches with our board firmware, with the launcher or without. A wrong answer cannot always be told from the record of the search ([evidence](../evidence/sim_without_launcher_20261225#hosts-with-an-uneven-clock))<br>On the board an SD card host without DMA, which stops its clock for about 0.4 us or longer after every byte, showed this: the search did not work, and the files were right only thanks to the driver's repeats and the ordinary way of answering ([record](../evidence/board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)) |
| Launcher after a clock change | The launcher keeps its period estimate and lock over a pause, so when the host changes its clock by less than 8 clocks it follows the new period slowly, staying locked with no `err`: at a period of 100 clocks the predicted edge is up to 33 clocks off and more than 1 clock off for up to 72 edges (`test/test_pel_step.py`). A host that changes its clock soft-resets the chip; a firmware can look away twice with `pelsel` ([architecture.md](architecture.md#predictive-launcher)) |
| Resolution and levels | 8 protocol pins, 20 ns clock grid (finer only through the delay lines), logic levels only: no voltage, threshold, slew or pull-up control |
| Flexibility evidence | The frozen-RTL and held-out procedure of [docs/flexibility.md](flexibility.md) has been run in two rounds; the first with 8 picks from a list the author wrote while the RTL still changed; 3 of the 8 passed only after test model corrections; the picks ran in simulation, and two of them, SeaTalk 1 and the PlayStation pad, also over wires against an STM32G474 ([over wires](flexibility.md#the-drawn-protocols-over-wires)); as a replay on the board three of them: `tcp_echo` and `hx711` on the submitted RTL, both passing, and `sbw` on the v2 bit, SHORT in the first judgement ([results](flexibility.md#first-draw-round-3-in-the-records)); the second with 6 picks, all passing (73 of 73 frozen tests on the v2 RTL), replayed on the v2 bit with two of them judged by a decoder, and three of them, M-Bus, DS1302 and HDQ, also over wires against an STM32G474 ([results](flexibility.md#second-draw-round-4-in-the-records)); of sigrok's 60 wire-level decoders, a list that is not ours, 48 read what the chip sends in simulation, six of these at a lower speed than the protocol's own and one with its time shortened ([all 60](../heldout/sigrok_list/README.md)); a public lottery put together twelve protocols that did not exist when the circuit was frozen, and AI agents that had not seen the chip wrote them down: with firmware alone, all 12 pass all their tests ([all twelve](../heldout/invented/README.md)) |
| Flow, coverage | The GitHub `gds` workflow ran on the two-core RTL, last on `333edc3a` (run 44564070634); the official GDS action on a GitHub-hosted runner, for a public copy of the submitted source, passed GDS, precheck and the gate-level test (run 51475500121, [evidence](../evidence/official_ci_v4_51475500121); its `viewer` job failed because GitHub Pages is off); its `viewer` job fails on the Pages of a private repository, so every run is shown as failed; the GitHub `test` workflow runs `test/test.py` only; `test_all` ran every module but the single test `test_mbus_300` once, on the public commit `b8e96e0d` (run 51777783606, [evidence](../evidence/ci_test_all_51777783606)).<br>Line and toggle coverage under Verilator only: line 90.5 %, toggle 78.8 % of `src/` (`8c316b21`) over the 213 runs with the chip's `test/Makefile` ([verification.md](verification.md#line-and-toggle-coverage-verilator)); the 25 runs with a test bench of their own are left out; no FSM coverage |
| Static deadline check | `tools/petime.py` gives a guarantee only with `PASS`.<br>That holds for 57 of the 183 firmware files (61 when every setting is 0); 43 more have no deadline to check, and 7 cannot be read by the tool.<br>The late flag at run time stays the last word ([docs/petime.md](petime.md)) |
| Clock duty | The half-clock outputs of the Protocol Block (10BASE-T, USB full speed) use the falling clock edge and assume a clock high time of 45 to 55 %; the organisers (Jane Street) had the demo board's clock measured at 60 MHz: 50 % duty, jitter below what could be measured; 50 MHz was not measured, and the board firmware makes it the same way, an even divider of 2 (read and run from the firmware, not measured). The chip's multiplexer and pads add, in the organisers' words, "a few ns of jitter", which nobody has measured: USB full-speed transmit: with the fine edges on ([evidence/usb_fw_fine_20261123](../evidence/usb_fw_fine_20261123) measures 0.354 to 0.439 ns paired in three corners on `333edc3a`; in the RTL in `src/` the fine edges are the first lines of `firmware/usb_fs_pb.pe`) the clock grid adds at most 1.13 ns (SDF, slow corner, [docs/usb_fs.md](usb_fs.md)), so the receiver's paired-transition tolerance TJR2 (9 ns) holds up to about 3.9 ns of multiplexer and pad jitter per edge at 50 % duty, and the source limit TDJ2 (4 ns) up to about 1.4 ns; with them off the grid adds 6.67 ns and TJR2 holds only up to about 1.2 ns; the USB runs on the FPGA board do not include that jitter ([docs/reset_clock.md](reset_clock.md)) |
| 10BASE-T frequency | The bit rate is clk / 5 exactly, so its error is the board crystal's: the organisers measured one demo board at +92 ppm, close to the ±100 ppm limit. A claim of conformance needs clk from a dedicated oscillator, as they advised |
| Reset | If the first synchronizer flip-flop takes a marginal release one clock late, the whole chip starts one clock later together, so a host should send a soft reset before the first start.<br>Seen in RTL simulation; the final layout meets recovery and removal of the internal reset in the three corners ([evidence](../evidence/physical_v4_9cae4381_20261223)) |
| AI use | The author's own account of how AI tools were used is still to be written ([docs/ai-use.md](ai-use.md)) |

The full list is in [docs/verification.md, section 11](verification.md#11-what-is-not-verified). \
Thirteen questions a reviewer may ask, weaknesses included: [docs/faq.md](faq.md).

## Board demonstration: earlier RTL against real devices

The screens below are of bits `cc9fbbae` and `f6e7c3de` (earlier RTL). The submitted RTL ran against the FPGA's own replayer, in the launcher search against an STM32G474 running our own firmware, over SPI and over I2C (section 8), in eleven protocols against the hardware units of that microcontroller, as the receiver of SWO and I2S from two more of its units, and against the built-in SPI, CAN and I2C controllers of the Zynq device around the FPGA; which RTL met which real device is in the table at the top of this page ([verification.md, section 9](verification.md#9-fpga-boards)). \
The RTL of `c74b3267` runs on a ZCU104 FPGA board at 50 MHz (bit `cc9fbbae`, built from `1ea8457`; its Verilog differs from `c74b3267` only by SRAM input buffers that are wires on the FPGA and the two declaration lines of `a3aed55`, and from `333edc3a` also by the shift unit, which these runs do not use). \
The shift unit's own run, SPI master against an STM32G474, uses `333edc3a`, the RTL with the shift unit (bit `f6e7c3de`, built from `63329d9`: `src/` `333edc3a` and an SPI pad mode of the FPGA wrapper; the chip reads back `RTL_REV` `0x07`). \
The protocol pins come out on the PMOD connector J55 and go to the other device through a breadboard; the whole wiring is drawn below, and each subsection starts with the setup of its own protocol. \
Each row below has two screens, both taken during the run it shows (2026-11-19 with bit `cc9fbbae`; the shift unit on 2026-11-20 with bit `f6e7c3de`). Bit `0eeefc8d` of `333edc3a` ran USB, CAN, SWD and 10BASE-T transmit again on 2026-11-23, with its own ILA captures in [its evidence](../evidence/board_retest_submitted_0eeefc8d_20261123); the screens here are not from that run.

- **ILA.** \
  The Vivado 2023.1 Hardware Manager screen of the ILA inside the FPGA, at the chip's pads: `pad_in[7:0]`, `pad_oe`, `uio_out`, 16,384 samples at 50 MHz (327 us). \
  The top image is the whole capture; the red boxes mark the parts shown enlarged below it, each enlargement a Vivado screen of its own. \
  The boxes and their labels are the only marks added.
- **The other side.** \
  The other device's own tool, showing what that device received from the chip.

| Protocol | The chip | The other side | Result |
|---|---|---|---|
| [SWD](#swd-the-chip-reads-an-stm32g474) | debugger, `swd_host_gen.pe` | STM32G474RE on a NUCLEO-G474RE | read DPIDR `0x2BA01477`, CPUID `0x410FC241` and DBGMCU_IDCODE `0x20036469` through the MEM-AP; DPIDR 20 of 20; with P0/P1 taken off the pins by the board's loop mode, no reply 0 of 3 (with the SWDIO wire pulled, 0 of 5 on bit `ad022a41`) |
| [USB low speed](#usb-a-pc-enumerates-the-chip) | device, `usb_dev.pe` | a PC's xHCI host (Linux) behind a hub | enumerated and configured 10 of 10, no kernel error |
| [CAN 2.0, 500 kbit/s](#can-the-chip-and-the-kd240-at-500-kbits) | node, `can_gen.pe` | the KD240's CAN controller through an SN65HVD230 transceiver (it runs 496,031 bit/s, sample point 0.714) | chip to KD240 4 of 4 acknowledged, KD240 to chip 3 of 3; TEC, REC and overruns 0 |
| [10BASE-T transmit](#10base-t-a-pc-network-card-receives-the-chip) | the dedicated line unit of an earlier RTL ([revisions.md](revisions.md)), `net.pe` | a PC network card | 20 of 20 UDP frames received |
| [SPI by the shift unit, 12.5 MHz](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | SPI master, mode 3, `SPI_FW` of `test_su_chip.py` | SPI1 of an STM32G474RE on a NUCLEO-G474RE, as slave | 32 bytes right on the G474 30 of 30; MISO right 10 of 10 at SMP 1 and 2, one bit late at SMP 3 |
| [SPI by the shift unit, 24 hours](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | the same, unattended for 24 hours (2026-11-20 to 21; no ILA, so no screens) | the same | MISO right 1,589,690 of 1,589,702 at 12.5 MHz, SMP 1; 12 wrong, all within 190 s, each the G474's reply shifted by whole bits (1 to 8), as from a slave without NSS that counted extra SCK edges; in a 30-minute rerun an extra SCK edge between transfers, on the line the chip releases, shifted one transfer by one bit on a slave without NSS and was ignored by a slave with NSS ([analysis](../evidence/board_spi24h_analysis_0eeefc8d_20261123)); that this was the cause of the 24-hour errors is not confirmed; MOSI right in 1,508,596 of 1,508,599 lines recorded, none recorded for 4,410 s; at 25 MHz only SMP 3 is right |
| [SPI by the shift unit, hardware NSS](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | the same with the chip's CS (P3, J55-2) on PA4 as the G474's hardware NSS (2026-11-21; the ILA captured one transfer with CS and one without) | the same, firmware `main_nss.c` | CS low: MISO right 20 of 20 at 50 ms and 104 of 104 at 50 to 500 ms between transfers, one G474 line per transfer; CS held high (control): MISO `ff` 10 of 10, nothing received; ILA: 256 of 256 SCK rises inside the CS low of 1,050 samples |
| [SPI device, the shift unit as slave](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | external clock mode, mode 3, `early`, `su_spi_slave.pe`; PADS bit 18 brings SCK and CS in (bit `0eeefc8d`, 2026-11-22) | SPI1 of the same G474 as master, `g474_spi_master` | 9 MHz: both directions right 260 of 260 with the G474's pins at medium speed, MOSI 59 and MISO 57 of 60 at very high speed; 18 MHz and 9 MHz without `early`: 0 of 20 and 0 of 10 |

<img src="board/wiring.png" width="100%" alt="Block diagram of the wiring. This chip, in an FPGA board (ZCU104), uses J55 pins 5, 7 and 8 for one device at a time: an STM32 over SWD or SPI, or a PC over USB through 220 ohm and 220 pF. Pins 2 and 4 go through a CAN transceiver to a KD240, and pins 1 and 3 through 33 ohm and 0.1 uF to a PC network card.">

The outside devices of this section all connect to J55, a pin header on the FPGA board; SWD, SPI and USB share pins 5 and 7 (SPI also uses pin 8), so only one of them is connected at a time. Ground, 3.3 V and the 1.5 kΩ pull-up on pin 7 are not drawn. \
Every wire, breadboard hole and part value is in [docs/board/wiring.md](board/wiring.md).

### SWD: the chip reads an STM32G474

<img src="board/setup_swd.png" width="100%" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up.">

*The chip is the debugger: it drives the clock, and both sides take turns on the one data wire, which a 1.5 kΩ resistor pulls up to 3.3 V. J55 is a pin header on the FPGA board; ground is shared and not drawn.*

The setup: J55-5 (SWCLK) and J55-7 (SWDIO) go through breadboard columns 16 and 15 to CN7-15 (PA14) and CN7-13 (PA13) of the NUCLEO-G474RE, with R5 1.5 kΩ as the SWDIO pull-up and GND shared.

<img src="board/swd_host_ila.png" width="100%" alt="Vivado ILA of an SWD read by the chip: whole capture, packet, header and ACK, data and parity">

<img src="board/swd_host_cubeprogrammer.png" width="70%" alt="STM32CubeProgrammer reads 0x20036469 at 0xE0042000">

Above, the ILA: an SWD read of DPIDR by the chip, enlarged at the packet, the request header with its turnaround and ACK, and the data with its parity. \
Below, STM32CubeProgrammer, through the NUCLEO's own ST-LINK, reads `0x20036469` at `0xE0042000`, the DBGMCU_IDCODE the chip read.

### USB: a PC enumerates the chip

<img src="board/setup_usb.png" width="100%" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device. J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up.">

*The chip is a USB device on a PC's port: each of the two data wires, D+ and D-, passes a 220 Ω resistor, with 220 pF to ground on the PC's side. The 1.5 kΩ pull-up on D- tells the PC that this is a low-speed device.*

The setup: J55-5 (D+) and J55-7 (D-) go through R3, R4 220 Ω with C1, C2 220 pF to GND, D- has the 1.5 kΩ low-speed pull-up, and a USB-A cable without VBUS goes to a hub on the PC.

<img src="board/usb_ila.png" width="100%" alt="Vivado ILA of a USB transaction: host packet and the chip's reply">

<img src="board/usb_wireshark.png" width="70%" alt="Wireshark shows the chip's device descriptor">

Above, the ILA: one transaction, the PC's packet and the chip's reply (`pad_oe` shows when the chip drives D+ and D-). \
Below, Wireshark on the PC's usbmon: the DEVICE descriptor the chip sent, `1209:0001`, USB 1.10.

### CAN: the chip and the KD240 at 500 kbit/s

<img src="board/setup_can.png" width="100%" alt="CAN setup: this chip, in an FPGA board (ZCU104), sends TXD from J55-2 and receives RXD on J55-4 through a CAN transceiver, whose CANH and CANL go to a KD240 board, the other CAN node, at 500 kbit/s.">

*The chip and the CAN controller of another board, the KD240, exchange frames on a real CAN bus. A transceiver turns the chip's two one-way signals, TXD and RXD, into the two bus wires, CANH and CANL.*

The setup: J55-2 (TXD) and J55-4 (RXD) go to an SN65HVD230 transceiver module, whose CANH and CANL go as a twisted pair to J18 of the KD240, with 120 Ω at both ends and a common GND.

<img src="board/can_ila.png" width="100%" alt="Vivado ILA of a CAN frame sent by the chip">

<img src="board/can_wireshark.png" width="70%" alt="Wireshark shows the frames on the KD240's can0">

Above, the ILA: a frame the chip sent, enlarged at SOF, identifier and control field, the data field, and CRC, the ACK slot the KD240 drives, and EOF. \
Below, Wireshark on the KD240's `can0`: the chip's frames `0x100`, `0x10000001`, `0x102`, `0x10000003` and the KD240's own `0x123`, `0x18FF1234`, `0x7FF` (these appear twice, the capture also records the KD240's own transmissions).

### 10BASE-T: a PC network card receives the chip

<img src="board/setup_eth.png" width="100%" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card.">

*Here the chip only sends: TD+ and TD- each go through 33 Ω and 0.1 µF in series to wires 3 and 6 of a LAN cable, and a PC's network card receives. There is no ground wire; the capacitors pass only the changing signal.*

The setup: J55-1 (TD+) and J55-3 (TD-) go through R1, R2 33 Ω and C4, C5 0.1 µF to screws 3 and 6 of an RJ45 terminal adapter, and a LAN cable goes to the PC's network card.

<img src="board/eth_ila.png" width="100%" alt="Vivado ILA of a 10BASE-T frame">

<img src="board/eth_wireshark.png" width="70%" alt="Wireshark shows 20 UDP frames from the chip">

Above, the ILA: one frame of about 61 us, enlarged at the start of the preamble (Manchester at 10 Mbit/s) and at the end of the frame. \
Below, Wireshark on the PC: 20 frames from `02:00:00:00:00:01`, UDP port 9999, payload `PE chip 10BASE-T #0000` and on.

### SPI: the shift unit against an STM32G474 at 12.5 MHz

<img src="board/setup_su_spi.png" width="100%" alt="SPI setup: this chip, in an FPGA board (ZCU104), is the SPI master at 12.5 MHz. Data out goes from J55-5 to PA7 of an STM32, data in comes from PA6 to J55-7, and the clock goes from J55-8 to PA5.">

*The chip is the SPI master: the clock and the data out go from the chip to the STM32, and the STM32's data comes back on the third wire. The wires go straight across with no part in series; ground is shared and not drawn.*

The setup: J55-5 (P0, MOSI) and J55-7 (P1, MISO) go through breadboard columns 16 and 15 to D11 (PA7) and D12 (PA6) of the NUCLEO-G474RE, J55-8 (P2, SCK) goes straight to D13 (PA5), and GND is shared. \
The STM32 ran at 144 MHz, its SPI1 in mode 3 with software NSS, and printed what it received on its virtual COM port. \
R3 and R4 (220 Ω) of the USB block are taken off, since with C1 and C2 they make an RC longer than half an SCK period, and so is the CAN wire on J55-2, since pad 4 carries CS in the SPI pad mode.

<img src="board/su_spi_ila.png" width="100%" alt="Vivado ILA of an SPI transfer by the shift unit: whole capture, the 32-byte transfer, the first bytes">

The ILA: one transfer of 32 bytes with the chip driving SCK, enlarged at the whole transfer and at its first bytes; SCK is high between bytes and has 256 rising and 256 falling edges, no other edge. \
The other side is the G474's own output on its VCP: `SPI 32 bytes:` and the bytes of `SU SPI 12.5 MHz from the PE chip`, 30 times of 30 ([log](../evidence/board_su_spi_f6e7c3de_20261120/logs/vcp_repeat_m3_gap2.txt)). \
The other way, the chip stored the G474's MISO bytes `00` to `1f` right 10 of 10 times with the sample delay SMP 1 and 10 of 10 with SMP 2; with SMP 3 it read each byte one bit late, 10 times of 10, a sample point past the end of the window. \
The first runs, in mode 0, failed by one or two bits on the G474 side while the ILA showed exactly 256 SCK edges: the FPGA pull-up of J55 pad 7 holds SCK high while the chip releases the pin during a load, and a mode 0 slave counts that rise as a bit; mode 3 on both sides removed it ([fpga/zcu104_demo/g474_spi_slave](../fpga/zcu104_demo/g474_spi_slave/README.md), [evidence](../evidence/board_su_spi_f6e7c3de_20261120)).

The same setup then ran unattended for 24 hours (2026-11-20 14:01 to 11-21 14:01, [evidence](../evidence/board_su_spi_weekend_f6e7c3de_20261120), [counts](../evidence/board_su_spi_weekend_f6e7c3de_20261120/counts.txt)). \
First a map of SCK by sample delay, 20 transfers each, MISO only: at 6.25 MHz SMP 0 was right 19 of 20 times (the first transfer of the map was seven bits late) and SMP 1 20 of 20; at 12.5 MHz SMP 1 and SMP 2 were right 20 of 20; at 25 MHz only SMP 3 was right, 20 of 20. \
Every other cell was 0 of 20, each byte read one bit early or late (two bits early at 25 MHz SMP 0): the window of right samples moves with SCK, and at 25 MHz it holds one sample delay only, with no margin on either side. \
Then 12.5 MHz at SMP 1 for 24 hours: the chip read the G474's MISO bytes right in 1,589,690 of 1,589,702 transfers, with no timeout. \
The 12 wrong transfers all lie between about 16:23:44 and 16:26:54 on 11-20 (190 s), each the bytes `00` to `1f` shifted late by 1 to 8 bits; outside those 190 s none was wrong. \
In that time, at 16:24:22, the PC's USB hub that carries the NUCLEO's ST-LINK disconnected and came back, about 38 s after the first wrong transfer; a second such event at 17:07:17 brought no wrong transfer. \
The cause is not found: the errors begin before the hub event, and a touch of the breadboard or the cables at that time is suspected but was not checked. \
On the MOSI side the G474 printed 1,508,599 lines that the PC recorded, and 1,508,596 of them are the 32 bytes sent. \
Of the other three, two are in the first second of the record (one bit shifted, and one cut after 29 bytes), where the logger read 84 buffered lines at once that may include transfers of the map, and the third is right but for one garbled character in front of it, the first line after the logger reopened the device. \
From 15:27:09 to 16:40:39 (4,410 s) the first logger read nothing, so no MOSI line exists for the 190 s of the MISO errors; its replacement reopens the device after a re-enumeration.

On 2026-11-21 the chip's CS went to the G474 as well: J55-2 (P3, pad 4) to A2 (PA4), with the G474 firmware changed in three places only, PA4 as SPI1_NSS (AF5), `SSM` = 0 in SPI1_CR1 (hardware NSS) and the banner ([main_nss.c](../fpga/zcu104_demo/g474_spi_slave/main_nss.c), [evidence](../evidence/board_su_spi_nss_f6e7c3de_20261121), [counts](../evidence/board_su_spi_nss_f6e7c3de_20261121/counts.txt)). \
The control image is `SPI_FW` with `low 3` changed to `high 3`, so CS stays high through the same transfer. \
With 50 ms between transfers the chip read MISO `00` to `1f` in 20 of 20 transfers with CS and `ff` (the pull-up; the G474 did not drive MISO) in 10 of 10 without, and the G474 printed one line per transfer with CS, 20, and none for the control; 104 more transfers with CS at 50 to 500 ms between them were right 104 of 104. \
All 130 lines the G474 printed are the 32 bytes sent. \
A first run with the board's older copy of `su_spi_run.py`, without the 50 ms wait, read 6 of 20 right: the known back-to-back effect of the G474 firmware above, not of NSS. \
Two Vivado ILA captures followed (23:50 and 23:58, [decode](../evidence/board_su_spi_nss_f6e7c3de_20261121/ila/decode.txt)): with CS, CS was low for 1,050 samples (21.0 us at 50 MHz) and all 256 SCK rising edges lay inside it, none outside; without CS, CS stayed high over all 16,384 samples while SCK rose 256 times. At the SCK rises the pads read MOSI `SU SPI 12.5 MHz from the PE chip` in both, and MISO `00` to `1f` with CS, all ones without; the G474 printed one line for the capture with CS and none for the other. CS raised in the middle of a transfer was not tried. \
The flash read before this load confirms that the 24-hour run used the mode 3 firmware: its first 1,001 bytes equal `g474_spi_slave.bin` (MD5 `9d844cd8`).

On 2026-11-22 the roles turned: the shift unit as SPI device in external clock mode (mode 3, `early`) and SPI1 of the G474 as master, on the same wires, with PADS bit 18 of the FPGA wrapper giving the chip the master's SCK (pad 7) and CS (pad 4) as inputs (bit `0eeefc8d`, built from `e28ae09`; [su_spi_slave](../fpga/zcu104_demo/su_spi_slave/README.md), [evidence](../evidence/board_su_spi_device_0eeefc8d_20261122), [counts](../evidence/board_su_spi_device_0eeefc8d_20261122/counts.txt)). \
At 9 MHz (144 MHz / 16) the chip stored the G474's 32 bytes and the G474 read the chip's 32 bytes right in 260 of 260 transfers once the G474's pins were set to medium speed; at very high speed 59 and 57 of 60. \
At 18 MHz, and at 9 MHz without `early`, no transfer was right (0 of 20, 0 of 10). In simulation the chip shows the next bit 62 to 80 ns after the master's sampling edge, so 18 MHz (a 55.6 ns period) reads MISO one bit late, as predicted; that MOSI failed as well is not in the clean simulation, and a model of crosstalk from MISO onto SCK reproduces it: the settings that fail are those where MISO changes while SCK is high. \
A Vivado ILA capture of one right transfer at very high speed shows both strings at the pads and one 20 ns high pulse on CS at a falling SCK edge, which the NSS captures, with the chip driving SCK, do not have.

Click an image for the full size. \
Not shown here: SWD with the chip as the target (an ST-Link V2-1 probe with OpenOCD read the chip's DPIDR 10 of 10 times at 480 kHz, on F5t-d66's bit `ad022a41`; no ILA capture of it yet), and 10BASE-T receive (the receiver parts were fitted later, on the KD240 setup, and a receive run on a KD240 bit is named in [evidence/board_submitted_45bdd3f5_20261208](../evidence/board_submitted_45bdd3f5_20261208/summary.md), but its record is not in this repository). \
The logs, captures and ILA samples behind the table: [evidence](../evidence/board_ila_gui_cc9fbbae_20261119). \
The earlier runs and their numbers are under [Real external devices](#12-limits-and-known-issues) and in [docs/brief.md](brief.md).

The setup in photos: the ZCU104 with the J55 and PMOD cables at its lower edge, the KD240 with its CAN transceiver module, the NUCLEO-G474RE with the J55 cables and the breadboard wiring, the RJ45 jack module of 10BASE-T (wired from the breadboard, the cable to the PC), the breadboard up close, and the ST-Link V2-1 probe. Labels with serial numbers are blurred.

| | | | | | |
|---|---|---|---|---|---|
| <img src="board/photos/05_zcu104.jpg" width="150" alt="ZCU104 with the J55 and PMOD cables"> | <img src="board/photos/06_kd240_can.jpg" width="150" alt="KD240 with the CAN transceiver module"> | <img src="board/photos/07_nucleo_g474.jpg" width="150" alt="NUCLEO-G474RE, J55 cables and breadboard wiring"> | <img src="board/photos/08_eth_jack.jpg" width="150" alt="RJ45 jack module of 10BASE-T and the cable to the PC"> | <img src="board/photos/09_breadboard.jpg" width="150" alt="breadboard up close"> | <img src="board/photos/01_swd_target_stlink_v21.jpg" width="150" alt="ST-Link V2-1 probe"> |

### Board 1 on 2026-11-27: an earlier step of the Protocol Block RTL, new pins for S1 and USB D+

These runs use two earlier steps of the Protocol Block RTL (`535cab7e` and `d03e8749`, not hardened), not the RTL in `src/` ([evidence](../evidence/board_int9_s1m9u_20261127)). \
Pins of J55 on board 1 that are damaged: J55-1, J55-2, J55-3 and J55-5 (found 2026-11-25 and 26), J55-7 (its input read a low level as 1 with one bit) and J55-4 (found on 2026-11-27 by the pin health gate: its input read 0 with the FPGA's pull-up and pull-down while the line was pulled up; with no wire on it after the move it read 0 in 27 gates and 1 in one, so the gates no longer judge it). The wrapper never drives them. \
Two wrapper maps move the signals off them: `s1m9` takes S1, the chip input of the STM32G474 row, on J87-8 (M9) through 220 Ω; `s1m9u` also takes USB D+ on J87-6 (M8) through 33 Ω, with the 1.5 kΩ full-speed pull-up on the cable side (D- stays on J55-6 through 33 Ω). The 10BASE-T transmit pins are not used in these maps.

| Run | The chip | The other side | Result |
|---|---|---|---|
| S1 on J87-8 | input `pad_in[3]`, both bits of map `s1m9` (`b5e3a119`, `32aceafc`) | an STM32G474 pin driving 0, 1 and released, its ADC on the same row | `S1_READS_OK` with both bits |
| USB full speed (board bundle 4e, `usb_fs`) | device, on the RTL of `RTL_REV` `0x0A` and before (its USB hardware and firmware are in [revisions.md](revisions.md)), bit `03b12aa0` (map `s1m9u`) | a PC's xHCI host behind a hub, the HID device opened by a reader on the PC | enumerated as a full-speed HID device and configured 5 of 5; about 125 reports per second (2,001 in 16 s) in every run; the ILA: SYNC, EOP, turnaround 4.32 bit times (prediction 4.20 to 5.88), no overlap of chip and host |

The USB run is the board baseline of the dedicated unit before step 4b of the absorption (USB onto the Protocol Block); the same wiring and bench will run USB on the block after 4b. Board bundle 4e (`usb_fs`) is a name of the bench, not step 4e of the absorption (selection logic and names). \
Two changes were made after seeing results, and the earlier verdicts are kept in the evidence: \
1. The ILA judge of the USB run read the chip's first sample (J, one clock before the first K, as that RTL drove it) as part of the SYNC and called the first run DIFFERS; it now reads the SYNC from the first K and measures the turnaround to the first K, like the prediction, and edited copies of the capture with a broken SYNC still fail it. \
2. The next attempt was configured but took no report in any run, because Linux polls a HID device only while it is open; a reader on the PC was added to the bench, and the run judge was not changed.

**The same afternoon, with the RTL this branch publishes** (`10a3853f`, bit `82bc7cf2`, map `s1m9u`; [evidence](../evidence/board_int9_m_82bc7cf2_20261127)): USB full speed again with the firmware of that RTL (its FINE_PRE lines included), `B4E_JUDGE AGREES` 5 of 5 with ILA AGREES; then an ILA regression meant to cover six items ran three: S1 `S1_READS_OK`, G5-a `AGREES`, and the F446 JTAG/SWD script v2 `DIFFERS` in the same way as on 2026-11-26 (the debug TAP's IDCODE `0x4BA00477` right; the boundary-scan IDCODE differs from the manual; the script's SWD part read no DPIDR). \
During that third item the ZCU104 stopped answering, its JTAG chain included, and was recovered by a power cycle; the remaining three items then ran: F446 JTAG-DP `INCOMPLETE` as on 2026-11-26; the J87 bundle as before (CAN 500 kbit/s 4 of 4 acknowledged, SWD target 5 of 7 speeds, KD240 UART; USB low speed skipped with this wiring); and the F446 SWD host with short SWCLK high **did not pass**: 0 of 21 sessions, NO MODEL (it passed 23 of 23 before the rewiring that morning). \
*Provisional hypothesis, waiting for its test:* its capture matches the coupling seen on 2026-11-26 (the target counts one extra SWCLK edge at some of its SWDIO falls), and the new S1 jumper lies across the SWCLK row; the morning's bit, run on today's wiring, failed the same way (NO MODEL), which rules out a difference of the bits; moving or shaking the jumper is what would confirm a wiring cause, not done yet ([analysis](../evidence/board_int9_m_82bc7cf2_20261127)). (Superseded the same evening: S1 is static during the SWD test, so the jumper cannot couple into S3; reseating the S3 path brought the first answer back, 17 of 23 sessions and still not passed, see below.) \
**That evening, with the RXN RTL** (`45aba6af`, the `src/` of `90786402`; bit `173b7c38`, map `s1m9u`; [evidence](../evidence/board_int9_rxn_173b7c38_20261127)): the same items again, every verdict as with `82bc7cf2` except the F446 SWD host. During the run the user pressed the SWD clock path (S3) fully home; afterwards that test reached 17 of 23 sessions with a correct first answer (0 of 23 before the press), its failures now scattered in the middle instead of on the first transaction. It is still **not passed**; the result supports a loose S3 contact without establishing it. The S1 jumper of the provisional hypothesis above is ruled out as the coupling line, because the G474 holds S1 still during the SWD tests. \
Two causes of the ZCU104 stops of this day were found: the board's fan plug had come out of its header (the PL reached 101 C; plugged back in at 16:36), and the USB script's exit handler wrote the chip's registers while the PL held a health bit with no slave at those addresses, which hangs the PS (17:31, reproduced at 17:40). The scripts now access the chip only after a confirmed load of the chip bit; a USB run with the fix (17:54) ended with `RESTORE_NO_MMIO` and no stop. \
The captures below are the saved ILA data reopened in Vivado without the board. The first one is redrawn from its CSV, with D+ on J87-6 and D- on J55-6: the chip starts its answer, an ACK, 19 samples (380 ns, 4.56 bit times, to within a quarter of a bit) after the PC's packet ends. That RTL enabled its pins one sample earlier, at the idle level, so the wires do not show it.

<img src="board/int9_usbfs_wave.png" width="100%" alt="Waveform of the USB wires D+ and D-. The PC's packet ends, the wires are idle for 380 ns, and then the chip starts to answer, inside the 167 to 542 ns that USB 2.0 allows.">

*A full-speed USB device must start its answer 167 to 542 ns (2 to 6.5 bit times) after the PC's packet ends; here the chip started after 380 ns. Captured on the FPGA board, 20 ns per sample, with an earlier RTL, not the submitted one.*

<img src="board/int9_s1_ila.png" width="100%" alt="Vivado ILA, reopened: S1 on J87-8 falls at the trigger when the G474 drives 0">

<img src="board/int9_g5a_ila.png" width="100%" alt="Vivado ILA, reopened: the G474 SPI1 MOSI burst on S0 read by the Protocol Block's P6, with the first 0x55 bytes enlarged">

<img src="board/int9_f446_jtag_ila.png" width="100%" alt="Vivado ILA, reopened: the chip's JTAG scan of the F446, TCK cycles enlarged">

### 4a: SpaceWire on the Protocol Block, board loop test (2026-11-28)

The Protocol Block's SpaceWire firmware (`firmware/spw_pb.pe` with fix A, loaded over SPI) ran on board 1 against a third-party SpaceWire codec, SpaceWire Light (LGPL-2.1-or-later), placed in the FPGA wrapper outside the chip boundary at 60 MHz and 10 Mbit/s (bit `2d74296b`, RTL `66bc7ba3`; [evidence](../evidence/board_spwloop_2d74296b_20261128)). \
The checks and their predictions, from a simulation of the same loop, were fixed before the board run: the link came up in all four tests; C1, packets both ways, matched 208 of 208 characters with no error; F1, the peer holding its receive FIFO, stopped the chip without a credit error and then matched 201 of 201; E1b, one data bit flipped on a bit boundary, made the chip leave Run with a parity error (LERR 0x20) and come back, as predicted. \
E1, a 100 ns inversion of D not aligned to a bit, gave the predicted verdict (not a clean parity error) with another cause code (0x10, an escape error, against 0x02 in the simulation); that this code depends on the phase of the inversion was written down before the run. \
*Limits:* the loop is inside one FPGA, the peer is a third-party codec and not a separate device, and there are no LVDS drivers, cables or line delays. \
*Open:* the peer's own error count was the opposite of the simulation in both injections (disconnect against parity), and its cause is not known. \
Fix A of the firmware is an improvement outside the reset judgement (the firmware before it passes that judgement too); it shortens the time from the stop of transmission to the first reset fall from 660 to 460 ns. \
The captures below were taken for the figures in two later runs, whose results agree; the saved ILA data are reopened in Vivado without the board. `spw_peer_probe` bits: [7] D and [6] S from the chip, [5] D and [4] S to the chip, [3] Run, [2] Connecting, [1] Started of the peer, [0] injection.

<img src="board/int9_spwloop_link_ila.png" width="100%" alt="Vivado ILA, reopened: link start, the chip sends Nulls, the peer goes Started, Connecting and Run">

<img src="board/int9_spwloop_c1_ila.png" width="100%" alt="Vivado ILA, reopened: data characters both ways in Run">

<img src="board/int9_spwloop_e1b_ila.png" width="100%" alt="Vivado ILA, reopened: one injected cell, the link leaves Run and starts again">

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
(cd test && make -B)                                     # test.py, 19 tests, about two minutes (109 s in the regression)
python3 tools/ci_shards.py runs test_su test_mbist       # the make command of each module (test_mbist has a test bench of its own)
python3 tools/ci_shards.py run test_su test_mbist        # run them (26 s and 29 + 30 s in the regression); logs and results.xml in test/out/
python3 tools/ci_shards.py run --all                     # every module, one after another; the last full run in which all pass (130 modules) took 85,259 s of test time added up
```

- Proofs (Yosys, Z3, ABC): the `formal/run_formal_*.sh` scripts, `run_equiv_fsm.sh`, and `run_equiv_gl.sh <netlist>` with `PDK_ROOT` set ([formal/README.md](../formal/README.md#tools)).
- Evidence and numbers: `python3 tools/evidence_check.py check`, `python3 tools/ledger_check.py check`.
- GDS: the `gds` GitHub workflow, or locally with Tiny Tapeout's `tt-support-tools` in `tt/`: `python tt/tt_tool.py --create-user-config --ihp`, then `--harden --ihp`.
- Use the chip: clock 50 MHz, host SPI mode 0 with SCK at or below 6.25 MHz, CS_N high for at least four clocks (80 ns) between transactions, pull-ups on P0 to P7 for open-drain protocols. \
  Wait 130 clocks after reset. \
  Write the program with `0x10`, set the hart 1 start with `0x02`, soft reset with `0x01` value `0x04`, then start with `0x01` value `0x01` (hart 0) or `0x03` (harts 0 and 1). \
  STATUS (`0x03`) returns the ID `0x50` as its sixth byte and the RTL revision as its twelfth (byte 11; values in [docs/architecture.md](architecture.md#status-revision-byte-and-dropped-writes)).
- Check a hardening run before citing it: `tools/macro_clk_slew.sh runs/wokwi` (direct SRAM clock pin slew), `tools/half_cycle_paths.sh runs/wokwi`, `tools/pair_skew.sh runs/wokwi` and `tools/rmii_io.sh runs/wokwi` (all need docker), then `python3 tools/hard_gate.py check runs/wokwi` (13 items, listed in its help text); `stamp` records the source tree a run was made from, `verify-src` refuses a netlist of another tree. Items 1 to 6 and 8 to 11 pass or fail; three items never fail the gate (2026-11-27):
  - [7] `pair_skew` is a regression alarm (ALARM, not a failure). For each pair of the function table (USB D+/D- on `uio_out[0]/[1]`, Ethernet TD+/TD- and SpaceWire D/S on `uio_out[4]/[5]`) its source is the last output registers of the two pins through which the Protocol Blocks drive them (`core_pin_out`, `core_pin_x`, `core_pin_oe`: bits 0 and 1 for USB, `pad_p45` bits 4 and 5 for TD and SpW); the dedicated units (`u_eth`, `u_usb`, `u_spw`) are gone since step 4 (`gpo[5:4]` on `uo_out[6]/[7]` are two independent GPIO bits, not a pair). Each line says whether the late and the early path start at the same register or at two. Per corner, source, launch edge and transition polarity the value is max(A_late - B_early, B_late - A_early), a conservative upper bound (no common-path credit); the differential pairs take the opposite polarities. The alarm is at 0.3 ns: introduced in `9fb3b36b` (2026-11-14, the first `hard_gate.py`) from item P-10 of review panel round 1, which gives no numeric basis; it is a project gate, not a physical limit. The USB value is the bypass path of the delay lines (their tap paths are false paths in the SDC).
  - [12] `rmii_io` is information only: setup and hold slack of TX_EN, TXD0 and TXD1 against the PHY window (DP83848C: setup 4 ns, hold 2 ns) with an assumed board skew of 1 ns, REF_CLK assumed to be the chip clock (one board clock), and the Tiny Tapeout clock and output paths not in the STA ([rmii.md, Limits](rmii.md#limits)). 100 Mbit/s RMII on silicon is not claimed until setup and hold close over PVT with the PHY and the board.
  - [13] `pair_spec` compares each pair with its budget; no pair budget is closed yet, so every pair is OPEN with its measured value; the item never passes while a budget is open.
- Figures of this page: drawn by hand in draw.io, sources in [`docs/fig/src/`](fig/src) and [`docs/board/src/`](board/src) (export command in [`docs/fig/src/README.md`](fig/src/README.md)); no figure carries a number of the evidence.

### Documents

| Page | Content |
|---|---|
| [docs/architecture.md](architecture.md) | Reference: pins, timing, every instruction and its encoding, host SPI commands, memory map, shared SRAM, two cores, capture, launcher, line mode |
| [docs/submission.md](submission.md), [docs/revisions.md](revisions.md) | One page for judges: claims, evidence, commands, what is not shown; which RTL each result belongs to, and the hardening runs |
| [evidence/docs_record_20261211/int5.md](../evidence/docs_record_20261211/int5.md), [docs/dly.md](dly.md) | The steps from the one-core RTL to the two-core RTL with the results of each; the delay lines |
| [docs/mbist.md](mbist.md), [docs/debug.md](debug.md), [docs/tickgen.md](tickgen.md), [docs/isa3.md](isa3.md) | The four blocks added last: SRAM self test, debug unit, fractional tick generator, instruction additions |
| [docs/verification.md](verification.md), [docs/brief.md](brief.md) | Claims, evidence and what is not verified; the protocols the brief names, one by one |
| [docs/novelty.md](novelty.md), [docs/flexibility.md](flexibility.md), [docs/faq.md](faq.md) | What is new and prior art; adding protocols without an RTL change; ten questions a reviewer may ask |
| [docs/evidence_grades.md](evidence_grades.md), [docs/test_gaps.md](test_gaps.md), [docs/ledger.yaml](ledger.yaml) | Who judges the pins in each test module; gaps found in the tests; the numbers with their raw evidence |
| [docs/reset_clock.md](reset_clock.md), [docs/ai-use.md](ai-use.md), [docs/info.md](info.md) | Clock duty and reset release; use of AI tools; the Tiny Tapeout datasheet page |
| [test/README.md](../test/README.md), [formal/README.md](../formal/README.md), [evidence/README.md](../evidence/README.md) | How to run the tests and the proofs; what each evidence folder holds |

The other pages of [`docs/`](.) are one per protocol or tool and are linked where this page uses them.

## Tiny Tapeout

Tiny Tapeout is an educational project that makes it easier and cheaper to get digital and analog designs manufactured on a real chip: https://tinytapeout.com. \
See the [FAQ](https://tinytapeout.com/faq/) and the guide to [hardening locally](https://www.tinytapeout.com/guides/local-hardening/).
