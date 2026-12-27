# Submission summary for judges

One page: what we claim, how strong the evidence is, how to check it again, and what is not shown. [The same as a story, in ten minutes](writeup.md).

## What the chip is

- **A protocol is a program, not a block of logic.** It is loaded into SRAM over SPI. The same chip runs UART, SPI, I2C, CAN, USB, SWD and many more from <!-- num:fw_files -->183<!-- /num --> firmware files.
- **Four small processors, called harts, run the programs**, two in each of two cores. Each runs one instruction every 40 ns; one instruction can drive a pin, shift a bit, or wait for a level or an exact time.
- **Each core has a Protocol Block** (older records call it the shift unit). It sends and receives the bits of a frame by itself: it shifts them, adds and removes stuff bits, applies a line code such as NRZI or Manchester, and makes and checks the CRC. Firmware sets the rules ([pblock.md](pblock.md)).
- **As a device on a bus, the chip finds when its host reads.** It learns the host's clock and changes its reply at a chosen time before or after the clock edge, in steps of 20 ns. So it finds the earliest and the latest moment at which its reply may change and still be read right. We call the range between them the window.
- **An edge launcher keeps the program for this short.** A program that only counts clocks finds the same window, but is more than twice as long ([comparison](overview.md#with-and-without-the-launcher)).

More: [submission_details.md](submission_details.md#what-the-chip-is), [architecture.md](architecture.md).

## Claims and evidence

### 1. From a device's place the chip finds the two ends of a host's window

The submitted RTL, in an FPGA, against six hosts and two UART receivers. The Zynq is the AMD chip that holds the FPGA. AMD built its SPI, I2C and CAN controllers into it as fixed circuits, and AMD's own drivers ran them unchanged. On SPI and I2C a small program on the host sends back what it read, and that tells the chip whether a reply was in time. The SD card and CAN need no such program: their hosts ask again when something was read wrong.

| Host | Runs | Result |
|---|---|---|
| **SPI**, a microcontroller with our firmware, over wires | 10,000 trials with hidden timing | Before each trial the host drew its timing at random and printed a SHA-256 hash of it. In all <!-- num:ka_true_fit -->9388<!-- /num --> trials with a true hash, both ends were within 50 ns of the place that the hidden numbers give. All <!-- num:ka_false_noticed -->612<!-- /num --> hashes of false numbers were noticed ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)) |
| The same, reads near the rise of the clock | 5,000 trials with hidden timing | All 4,657 trials with true numbers fitted: the early end within 50 ns, the late end within 90 ns. All 343 false ones were noticed ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)) |
| **SPI**, the Zynq's controller | 2 clock speeds | Both ends within 20 ns of the host's own sweep ([evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| **SD card** on SPI, for Zephyr on an STM32G474, its driver unchanged, over wires | 3 clock speeds: 0.664, 1.328 and 2.656 MHz | The driver reads a block again when its check sum is wrong. From these repeats alone the chip found both ends, each within 20 ns of the end that our own host program found. Every byte of the files was right ([evidence](../evidence/board_sdcard_c16c4d8b_20261226/summary.md)) |
| **JTAG**, for ARM's probe firmware on an STM32G474 and OpenOCD, both unchanged, over wires | 21 of 21 searches at two clocks: 1.14 MHz and 1.70 MHz | At 1.70 MHz our ordinary program is too late for the probe: 0 of 100 starts of OpenOCD were right. The chip then moved its data 40 ns earlier at each start. OpenOCD sends one more reset after a wrong check of the chain. From this alone the chip found both ends, and 100 of 100 starts were right ([evidence](../evidence/board_dapjfind_c16c4d8b_20261227/summary.md)) |
| **SWD**, the debug port of ARM microcontrollers, for ARM's probe firmware on an STM32G474 and OpenOCD, both unchanged, over wires | 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz | OpenOCD asks again after a wrong reply. From this alone the chip found both ends, within 59 ns of the two moments at which ARM's code reads. The probe had measured these moments with its own timers, while the chip was silent ([evidence](../evidence/board_dapfind_c16c4d8b_20261227/summary.md)) |
| **I2C**, the Zynq's controller | 7,200 searches at 72 clock speeds, 101 to 379 kHz | The early end, which tells the moment of the read, within 20 ns of the host's own sweep each time ([evidence](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| **I2C**, the controller of an STM32G474, over wires | 2,880 searches at 72 settings, 115 to 355 kHz | Both ends within 40 ns of the host's own sweep, where the chip could reach them. This host allows no change while the clock is high, except just before it falls, so here the early end does not tell when the bit is read ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)) |
| **CAN**, the Zynq's controller, with no program on that side | 7,200 searches at 72 settings, 103 to 335 kbit/s | The same idea with another program: the chip ends the acknowledge bit earlier and earlier. Told only how long a bit is, it found the moment of the read within 56 ns of the one set in the controller ([evidence](../evidence/board_can_sp_27f8cb46_20261225/summary.md)) |
| **UART** receivers, over wires: the serial unit of the STM32G474, and an FT4232H converter that is on the FPGA board | 320 reads at 8 settings; the converter in a run of its own | One low pulse, made longer in steps of 20 ns, shows each read: the returned byte gains a 0 bit. Both ends of all 320 reads were within 40 ns of the place that the manual gives. The converter reads 40 % into the bit; its data sheet does not say where ([evidence](../evidence/board_uart_moment_8c316b21_20261227/README.md)) |

- **What the window is good for:** as an SPI device the chip can set its own reply to the middle. Over the same wires this was right up to 5.5 MHz. A program that waits for the clock edge was right up to 1.125 MHz, one that answers half a bit early up to 3 MHz, and the chip's shifter, used the same way, up to 4.5 MHz ([evidence](../evidence/board_selftune_c16c4d8b_20261226/README.md)).
- **The host's own sweep:** a script on the PC set each delay of the chip's reply in turn, and the host noted which ones it read right. A fault of the chip that moved every reply by the same time would be in both numbers. The sealed SPI trials and the CAN registers do not have this weakness.
- **Out of reach:** on I2C the chip can move its reply by at most 127 steps (2.54 us). The late end lies beyond that except at the fastest speeds, and the chip reports it as out of reach.
- **Two fixed delays:** on SPI and on CAN the delays of this setup had been measured before, in open trials. So these runs show that the chip follows the host, not that it knows the absolute delay. How the trials work: [board page](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it).
- **A host without DMA that pauses after every byte:** our first corrected card program failed with it ([evidence](../evidence/board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)); a third version passed, with 3 of 253 blocks refused instead of 214 ([evidence](../evidence/board_sdcard_third_c16c4d8b_20261227/summary.md)).

### 2. A new protocol is a new program, not new hardware

- Twice the RTL was frozen, and then a draw by lot picked protocols, <!-- num:heldout_drawn_r3_r4 -->14<!-- /num --> in all. All were written in firmware only ([heldout/README.md](../heldout/README.md)).
- Their tests also pass on the submitted RTL. It was fixed on 2026-12-22, before the second draw (2026-12-23), so it was not adapted to those picks. The first draw (2026-12-13) was on v1; what was added since is in [revisions.md](revisions.md#the-steps).
- Five of the 14 also ran over real wires, against the hardware units of an STM32G474 or against other people's public code ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)).
- Seven of the 14 failed at first: three through errors in our test models, four through errors in the firmware.
- From a list that is not ours, the 60 decoders of sigrok that read wires directly, 48 read what the chip sends ([the 60 decoders](../heldout/sigrok_list/README.md)).
- Seven of these 48 do not run at the protocol's own speed: six run slower and one with its time shortened.
- A public lottery put together twelve protocols that did not exist when the circuit was frozen, and AI agents that had not seen the chip wrote them down: with firmware alone, all 12 pass all their tests, and eight also worked with a microcontroller over real wires ([all twelve](../heldout/invented/README.md)).
- Five faster ones, with bits or clocks of 120 to 340 ns, came from a later draw of the same kind. All five pass all their tests in simulation; each program sets up a Protocol Block. The tests noticed 14 of 15 mistakes planted in the programs ([all five](../heldout/invented_fast/README.md)).

- Nine of the 17 programs, those that did not run over wires, then met second tests that new agents wrote from the text and the bench alone: 8 of the nine programs pass all of their second tests, and 89 of 90 tests pass; corrected after a judge's decision and frozen again, the tests of `inv_q1` all pass (12 of 12); the tests noticed 23 of the 27 planted mistakes of the first round; the corrected tests of `inv_q1` noticed 2 of 3 ([evidence](../evidence/second_tests_8c316b21_20261227/README.md)).
- A real CAN controller showed that our CAN program always gave way on a full bus. A changed copy of the program competes for the bus, with no change to the chip ([can.md](can.md#a-node-that-starts-first-2026-12-26)).

More: [flexibility.md](flexibility.md).

### 3. An edge lands where the firmware says, to the clock

- The simulation tests check the edges on the pins against the clock ([why the timing is exact](overview.md#why-the-timing-is-exact)).
- A program can wait for the end of a fixed period (`twait`). If it gets there too late, the chip sets a flag, and the flag stays set. Most tests that run a program check it at their end ([how many](verification.md#1-rtl-simulation-cocotb)).

### 4. No hart can change another one, except through what they share

- Proved for all four harts and any number of clocks ([verification.md](verification.md)).
- An example in simulation: the search of claim 1 ran on one hart, with UART, I2C and DShot600 on the other three. In <!-- num:sb_settings -->137<!-- /num --> settings of the host no edge of the chip moved by a clock ([evidence](../evidence/search_beside_three_20261226/README.md)). On the FPGA board, with an I2C target in the place of DShot600, the search found both ends within one clock of its run alone and every UART and I2C edge that the chip recorded came at the predicted clock ([evidence](../evidence/board_search_beside_c16c4d8b_20261226/summary.md)).
- To test the proof, <!-- num:nonint_controls -->63<!-- /num --> errors were planted, one at a time. In 44 the circuit was changed. In the other 19 the circuit stayed as it was, but one signal between the cores was left out of the list of shared things, and the proof had to notice it. In the end it found all 63. Its first run had found 51 of 57; it then got a better start for its search, and six errors were added ([both runs](../evidence/noninterference_8c316b21_20261225/README.md#does-the-method-see-a-fault)).

### 5. Delay lines give steps of about a nanosecond

- Seen in gate-level simulation with the layout delays of the final netlist, in three corners ([dly.md](dly.md)).

### 6. The layout passes the Tiny Tapeout precheck

- The official GDS action on eight commits of the branch that is entered: every job passed, precheck 10 of 10, gate-level test 19 of 19 ([runs](../evidence/official_ci_submission_20261226)).
- On our machine the same netlist was routed differently, and that layout passes too ([evidence](../evidence/layout_v4_local_9cae4381_20261223)).

### 7. The hardened netlist behaves like its RTL

- A sequential equivalence proof after reset, on the final placed and routed netlist, with the memories left out ([evidence](../evidence/gl_equiv_4ea9936d_20261223)).
- To test it, 15 errors were planted. The proof found 12 of 15 in its time limit, two short of the goal that we had set before; a replay of recorded inputs, added afterwards, shows the other 3 ([record](../evidence/gl_equiv_4ea9936d_20261223/mutants_4ea9936d/README.md)).

### 8. The design runs on an FPGA at 50 MHz

- The inputs of 130 simulated tests were played into the FPGA. For 94 of them an outside decoder read from the outputs what the test expects. For the other 36, no edge of the outputs was more than one clock off the simulation ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md)).
- Of 50 more tests, 45 gave the simulated outputs in two runs. The other 5 count as failed: there both sides drive one pin at once, which this replay cannot show ([first set](../evidence/board_rest1_8ead8296_20261225/README.md), [second](../evidence/board_rest2_8ead8296_20261225/README.md), [third](../evidence/board_rest3_8ead8296_20261226/README.md)).
- Of the 130 tests of the 12 protocols that did not exist, 121 gave the simulated outputs in two runs. The other 9, of `inv_cb`, `inv_dp`, `inv_w1` and `inv_w2`, were not replayed: their recordings are too long for the replayer ([evidence](../evidence/board_invented_8ead8296_20261227/README.md), [with `inv_w2`](../evidence/board_fast_second_8ead8296_20261227/README.md)).
- Of the 46 tests of the five faster ones, 39 gave the simulated outputs in two runs ([evidence](../evidence/board_fast_second_8ead8296_20261227/README.md)). In an earlier run 37 of these 39 had, and two had failed by an error of our own tools ([why](../evidence/board_fast_first_8ead8296_20261227/README.md)). The other seven cannot be replayed: the replayer changes its outputs once per clock, and the Protocol Block samples twice.
- Programs of eleven protocols exchanged data over wires with the hardware units of an STM32G474, which check parity, CRC, acknowledge and edges by themselves. In 55 settings the units found no error. In 22 more runs something was wrong on purpose, and it showed each time ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)). The registered verdict is FAIL all the same, because our rule for one of these 22 was wrong ([why](../evidence/board_g474_units_c16c4d8b_20261226/summary.md#the-row-that-failed)).
- Five finished parts of the FPGA board, which we did not make and cannot program, also worked with it: a USB serial converter, through which 5,636,096 bytes went with none wrong, and on I2C a memory, a power monitor, a port expander and a switch ([evidence](../evidence/board_parts_8c316b21_20261227/summary.md)).
- In an 8-hour run the FPGA passed 52 rounds of its board tests, with no outside device connected. The bit was loaded again for each step, so this is not one chip powered for eight hours without a break. In five rounds the test equipment failed and a step was repeated, by a rule written before the run ([evidence](../evidence/board_soak_v4_8h_20261223)).
- The list against the STM32G474 then ran for 8.3 hours: ten rounds with new data each time, 550 rows. Five of them had errors, so this run failed ([evidence](../evidence/board_g474_soak_c16c4d8b_20261226/summary.md)).
- Two more protocols ran in one direction only: the trace unit of the STM32G474 sent SWO, its audio unit sent I2S, and the chip received. In 14 settings nothing was wrong: all 20,000 SWO packets arrived right, and none of the 694,690 I2S frames checked was wrong. In 7 more runs something was wrong on purpose, and it showed each time. Not tested: SWO in Manchester code at 500 kbit/s, SWO in NRZ at 1 Mbit/s and the chip's own SWO and I2S transmitters ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md)).

### 9. Each instruction does what the manual says

- Proved for each of the 65,536 instruction words, on both harts of a core and from any state of the core ([evidence](../evidence/isa_proof_8c316b21_20261227/README.md)). The model was written by an author who read only the manual.
- The proof looks at one instruction at a time: registers, flags, timers and pins, and what the hart asks of the memories, the FIFOs and the units. What these units then do is outside it; claims 1, 2, 3 and 8 test them.
- To test the proof, 195 circuits were changed, one change at a time; the proof noticed 190; 5 change nothing that a program could notice.
- The author had to choose in 34 places that the manual left open. The manual now says what the circuit does in each.

## Recheck

A new board run needs our boards. But everything the hosts printed in the runs is here, and the first command below counts the 10,000 trials of claim 1 again. It opens every hash, needs only Python and takes a second. [claims.md](claims.md) has the commands for the other claims, with the last line each prints and its time; its claim numbers are those of [submission_details.md](submission_details.md#claims-and-evidence).

```sh
E=evidence/board_known_answer_c16c4d8b_20261225
python3 $E/tools/recount.py $E/run/run_main/vcp.txt.gz
(cd test && make -B)                      # the chip's main test
python3 tools/evidence_check.py check     # recounts the regressions and hashes of evidence/
python3 tools/ledger_check.py check       # the numbers that have a ledger entry, against their raw files
python3 tools/doclinks.py                 # every link and cited path of the documents exists
```

**Would the tests notice a mistake?** We planted <!-- num:sub_controls_caught -->477<!-- /num --> errors, one at a time, in copies of the circuit, the programs and the test settings. For each error we named the test that has to find it, and in all 477 cases it did ([evidence](../evidence/controls_e80d7aa8_20261225)).

## What is not shown

- **No silicon.** Every hardware result is the circuit in an FPGA.
- **Three known defects.** A `.h` pin write in the very clock of an open-drain launch undoes the launch after 20 ns, a short pin conflict during a read of the conflict flags can go unreported, and after a select pulse of less than 40 ns the Protocol Block as a device can send one wrong bit. No program here is affected ([errata](errata.md)).
- **Few outside devices met the submitted RTL.** On the FPGA board five finished parts did, a USB serial converter and four I2C parts. Off the board one did, an STM32G474. It ran our own program, for the SD card Zephyr, and for SWD and JTAG the probe code of ARM. As SPI controller the chip sent only clock and data there, at up to 1 MHz. The three pins of our FPGA that we measured raise a line to about 1.4 V only, and only two lines had a pull-up resistor. The SPI, I2C and CAN controllers built into the Zynq chip ran AMD's drivers, but no wire left that chip. USB, Ethernet, and SWD as a host met earlier RTL.
- **USB with the submitted RTL failed on our board.** Twice a PC noticed the chip and could not read it.
  - The chip's first answer started in time, but one of the two USB pins of the FPGA rises 20 to 40 ns late, where a bit lasts 83 ns.
  - Our FPGA was damaged on 2026-12-22 or before. Three other pins, measured since, raise a line to about 1.4 V only; a pull-up resistor has to do the rest ([measurement](../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)). The late USB pin has no such resistor. We have not measured the USB pins themselves, so the cause is not proved.
  - With earlier RTL, before the damage, the same wiring passed 3 of 3 ([record](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)).
- **Three 8-hour board runs failed.** The registered run of the v1 RTL stopped after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes on one SWD read; the cause is not known. The 8-hour self test of the bit of `333edc3a` failed one round of 10,240 and was not repeated ([both](submission_details.md#what-is-not-shown)). With the submitted RTL and an STM32G474, five of 550 rows had errors; the likely cause is our test bench, not the chip, but that is not proved ([record](../evidence/board_g474_soak_c16c4d8b_20261226/summary.md#the-rows-that-failed)). A second run, with both likely causes removed, passed with none of 550 rows wrong ([record](../evidence/board_g474_soak2_c16c4d8b_20261226/summary.md)); that does not prove the cause. The submitted RTL passed 8 hours with no outside device connected, and 8 hours of repeated searches against the STM32G474 with no wrong answer ([record](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225/summary.md)).
- **A 24-hour SPI run of an earlier version had 12 wrong transfers.** The shift unit, the first form of the Protocol Block, read 1,589,690 of 1,589,702 transfers from an STM32G474 right at 12.5 MHz. The 12 wrong ones all fall within 190 s, and the cause is not found ([record](overview.md#spi-the-shift-unit-against-an-stm32g474-at-125-mhz)).
- **An uneven host clock can give a wrong window.** In simulation, with each bit of the host's clock up to 28 ns longer or shorter, the program of the board runs had both ends within two steps in only 6 of 12 searches; the program without the launcher had 12 of 12. A clock that stops for long inside a transfer defeats both, and a wrong answer cannot be told from the record alone ([table](../evidence/sim_without_launcher_20261225/README.md)).
- **One simulation of fine USB edges misses our own limit** with the delays of the slowest silicon. The edges stay inside the limits of USB.
- **The layout uses our own timing files** (`src/pe_dly_pnr.sdc`, `src/pe_dly.sdc`). The organisers confirmed on 2026-11-21 that this is allowed.
- **Coverage was measured in a run of its own**, with Verilator: line <!-- num:cov_line_pct -->90.5<!-- /num --> %, toggle <!-- num:cov_toggle_pct -->78.8<!-- /num --> % of the RTL in `src/`. FSM coverage was not measured ([how](verification.md#line-and-toggle-coverage-verilator)).
- **Not measured:** the clock jitter through the chip's multiplexer and pads.

Every limit, with its evidence: [submission_details.md](submission_details.md#what-is-not-shown), [overview.md, section 12](overview.md#12-limits-and-known-issues). Which version of the RTL each result belongs to: [revisions.md](revisions.md).

## How AI tools were used

What the repository shows is in [ai-use.md](ai-use.md). The author's own account is still to be written there.
