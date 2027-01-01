# Submission summary for judges

One page: what we claim, how strong the evidence is and how to check it again. \
[The same as a story, in ten minutes](writeup.md).

## What the chip is

- **A protocol is a program, not a block of logic.** It is loaded into SRAM over SPI. \
  The same chip runs all nine protocols that the competition names, and many more, from <!-- num:fw_files -->183<!-- /num --> firmware files.
- **It runs protocols that it was not designed for.** After the circuit was frozen, public random numbers chose 31, and 17 of them were made up for this test. \
  All 31 run in simulation with new programs only, and 13 also ran over real wires ([claim 2](#2-a-new-protocol-is-a-new-program-not-new-hardware)).
- **Four small processors, called harts, run the programs**, two in each of two cores. \
  Each runs one instruction every 40 ns; one instruction can drive a pin, shift a bit, or wait for a level or an exact time.
- **Each core has a Protocol Block** (older records call it the shift unit). \
  It sends and receives the bits of a frame by itself: it shifts them, adds and removes stuff bits, applies a line code such as NRZI or Manchester, and makes and checks the CRC. \
  Firmware sets the rules ([pblock.md](pblock.md)).
- **As a device on a bus, the chip finds when its host reads.** It learns the host's clock and changes its reply at a chosen time before or after the clock edge, in steps of 20 ns. \
  So it finds the earliest and the latest moment at which its reply may change and still be read right. \
  We call the range between them the window.
- **An edge launcher keeps the program for this short.** A program that only counts clocks finds the same window, but is more than twice as long ([comparison](overview.md#with-and-without-the-launcher)).

More: [submission_details.md](submission_details.md#what-the-chip-is), [architecture.md](architecture.md).

## Claims and evidence

### 1. From a device's place the chip finds the two ends of a host's window

The submitted RTL, in an FPGA, against eight hosts and two UART receivers. \
The Zynq is the AMD chip that holds the FPGA. \
AMD built its SPI, I2C and CAN controllers into it as fixed circuits, and AMD's own drivers ran them unchanged. \
On SPI and I2C a small program on the host sends back what it read, and that tells the chip whether a reply was in time. \
The SD card and CAN need no such program: their hosts ask again when something was read wrong.

| Host | Runs | Result |
|---|---|---|
| **SPI**, a microcontroller with our firmware, over wires | 10,000 trials with hidden timing | Before each trial the host drew its timing at random and printed a SHA-256 hash of it.<br>In all <!-- num:ka_true_fit -->9388<!-- /num --> trials with a true hash, both ends were within 50 ns of the place that the hidden numbers give.<br>All <!-- num:ka_false_noticed -->612<!-- /num --> hashes of false numbers were noticed ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)) |
| The same, reads near the rise of the clock | 5,000 trials with hidden timing | All 4,657 trials with true numbers fitted: the early end within 50 ns, the late end within 90 ns.<br>All 343 false ones were noticed ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)) |
| **SPI**, the Zynq's controller | 2 clock speeds | Both ends within 20 ns of the host's own sweep ([evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| **SD card** on SPI, for Zephyr on an STM32G474, its driver unchanged, over wires | 3 clock speeds: 0.664, 1.328 and 2.656 MHz | The driver reads a block again when its check sum is wrong.<br>From these repeats alone the chip found both ends, each within 20 ns of the end that our own host program found.<br>Every byte of the files was right ([evidence](../evidence/board_sdcard_c16c4d8b_20261226/summary.md)) |
| **JTAG**, for ARM's probe firmware on an STM32G474 and OpenOCD, both unchanged, over wires | 21 of 21 searches at two clocks: 1.14 MHz and 1.70 MHz | At 1.70 MHz our ordinary program is too late for the probe: 0 of 100 starts of OpenOCD were right.<br>The chip then moved its data 40 ns earlier at each start.<br>OpenOCD sends one more reset after a wrong check of the chain.<br>From this alone the chip found both ends, and 100 of 100 starts were right ([evidence](../evidence/board_dapjfind_c16c4d8b_20261227/summary.md)) |
| **SWD**, the debug port of ARM microcontrollers, for ARM's probe firmware on an STM32G474 and OpenOCD, both unchanged, over wires | 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz | OpenOCD asks again after a wrong reply.<br>From this alone the chip found both ends, within 59 ns of the two moments at which ARM's code reads.<br>The probe had measured these moments with its own timers, while the chip was silent ([evidence](../evidence/board_dapfind_c16c4d8b_20261227/summary.md)) |
| **I2C**, the Zynq's controller | 7,200 searches at 72 clock speeds, 101 to 379 kHz | The early end, which tells the moment of the read, within 20 ns of the host's own sweep each time ([evidence](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| **I2C**, the controller of an STM32G474, over wires | 2,880 searches at 72 settings, 115 to 355 kHz | Both ends within 40 ns of the host's own sweep, where the chip could reach them.<br>This host allows no change while the clock is high, except just before it falls, so here the early end does not tell when the bit is read ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)) |
| **CAN**, the Zynq's controller, with no program on that side | 7,200 searches at 72 settings, 103 to 335 kbit/s | The same idea with another program: the chip ends the acknowledge bit earlier and earlier.<br>Told only how long a bit is, it found the moment of the read within 56 ns of the one set in the controller ([evidence](../evidence/board_can_sp_27f8cb46_20261225/summary.md)) |
| **UART** receivers, over wires: the serial unit of the STM32G474, and an FT4232H converter that is on the FPGA board | 320 reads at 8 settings; the converter in a run of its own | One low pulse, made longer in steps of 20 ns, shows each read: the returned byte gains a 0 bit.<br>Both ends of all 320 reads were within 40 ns of the place that the manual gives.<br>The converter reads 40 % into the bit; its data sheet does not say where ([evidence](../evidence/board_uart_moment_8c316b21_20261227/README.md)) |

- **What the window is good for:** as an SPI device the chip can set its own reply to the middle. \
  Over the same wires this was right up to 5.5 MHz. \
  A program that waits for the clock edge was right up to 1.125 MHz, one that answers half a bit early up to 3 MHz, and a Protocol Block, used the same way, up to 4.5 MHz ([evidence](../evidence/board_selftune_c16c4d8b_20261226/README.md)).
- **The host's own sweep:** a script on the PC set each delay of the chip's reply in turn, and the host noted which ones it read right. \
  A fault of the chip that moved every reply by the same time would be in both numbers. \
  The sealed SPI trials and the CAN registers are independent of that.
- **Out of reach:** on I2C the chip can move its reply by at most 127 steps (2.54 us). \
  The late end lies beyond that except at the fastest speeds, and the chip reports it as out of reach.
- **Two fixed delays:** on SPI and on CAN the delays of this setup had been measured before, in open trials. \
  How the trials work: [board page](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it).

### 2. A new protocol is a new program, not new hardware

- Three times the RTL was frozen, and then a public random number drew protocols. The first two draws picked <!-- num:heldout_drawn_r3_r4 -->14<!-- /num --> from our own list; the third is below. \
  All were written in firmware only ([heldout/README.md](../heldout/README.md)).
- Their tests also pass on the submitted RTL. \
  It was fixed on 2026-12-22, before the second draw (2026-12-23), so it was not adapted to those picks. \
  The first draw (2026-12-13) was on v1, an earlier version of the circuit; what was added since is in [revisions.md](revisions.md#the-steps).
- Five of the 14 also ran over real wires, against the hardware units of an STM32G474 or against other people's public code ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)).
- From a list that is not ours, the 60 decoders of sigrok that read wires directly, 48 read what the chip sends ([the 60 decoders](../heldout/sigrok_list/README.md)).
- It also reads signals that are not ours: of 255 recordings of sensors, memories, remote controls and other devices, made by other people, the simulated chip reads 248 exactly as sigrok does ([examples/recordings](../examples/recordings/README.md)).
- Seven of these 48 do not run at the protocol's own speed: six run slower and one with its time shortened.
- A public lottery put together twelve protocols that did not exist when the circuit was frozen, and AI agents that had not seen the chip wrote them down: with firmware alone, all 12 pass all their tests, and eight also worked with a microcontroller over real wires ([all twelve](../heldout/invented/README.md)).
- Five faster ones, with bits or clocks of 120 to 340 ns, came from a later draw of the same kind. \
  All five pass all their tests in simulation; each program sets up a Protocol Block. \
  The tests noticed 14 of 15 mistakes planted in the programs ([all five](../heldout/invented_fast/README.md)).
- It can also learn a protocol by listening. A public random number drew 1,000 from a page of rules that we wrote. \
  The chip recorded eight messages of each; a program on the PC found the rules in that record and wrote the firmware. \
  The chip then spoke and understood new messages of 997 of the 1,000 in simulation, and of 997 on real wires, 119 of these only to understand ([examples/by_ear](../examples/by_ear/README.md)).

- An example of a change in firmware alone: on a bus that is never quiet our CAN program sends only when the other side pauses. \
  A changed copy of the program competes for the bus, with no change to the chip ([can.md](can.md#a-node-that-starts-first-2026-12-26)).

More: [flexibility.md](flexibility.md).

### 3. A pin changes in exactly the clock cycle that the firmware asks for

- The simulation tests check the edges on the pins against the clock ([why the timing is exact](overview.md#why-the-timing-is-exact)).
- A program can wait for the end of a fixed period (`twait`). \
  If it gets there too late, the chip sets a flag, and the flag stays set. \
  Most tests that run a program check it at their end ([how many](verification.md#1-rtl-simulation-cocotb)).

### 4. No hart can change another one, except through what they share

- Proved for all four harts and any number of clocks ([verification.md](verification.md)).
- An example in simulation: the search of claim 1 ran on one hart, with UART, I2C and DShot600 on the other three. \
  In <!-- num:sb_settings -->137<!-- /num --> settings of the host no edge of the chip moved by a clock ([evidence](../evidence/search_beside_three_20261226/README.md)). \
  On the FPGA board, with an I2C target in the place of DShot600, the search found both ends within one clock of its run alone and every UART and I2C edge that the chip recorded came at the predicted clock ([evidence](../evidence/board_search_beside_c16c4d8b_20261226/summary.md)).
- To test the proof, <!-- num:nonint_controls -->63<!-- /num --> errors were planted, one at a time. \
  In 44 the circuit was changed. \
  In the other 19 the circuit stayed as it was, but one signal between the cores was left out of the list of shared things, and the proof had to notice it. \
  It found all 63 ([record](../evidence/noninterference_8c316b21_20261225/README.md#does-the-method-see-a-fault)).

### 5. Delay lines give steps of about a nanosecond

- Seen in gate-level simulation with the layout delays of the final netlist, in three corners: slow, typical and fast ([dly.md](dly.md)).

### 6. The layout passes the Tiny Tapeout precheck

- The official GDS action on fifteen commits of the branch that is entered: every job passed, precheck 10 of 10, gate-level test 19 of 19 ([runs](../evidence/official_ci_submission_20261226)).
- A page [runs the gates of this layout in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/gates.html).
- On our machine the same netlist was routed differently, and that layout passes too ([evidence](../evidence/layout_v4_local_9cae4381_20261223)).

### 7. The hardened netlist behaves like its RTL

- A sequential equivalence proof after reset, on the final placed and routed netlist, with the memories left out ([evidence](../evidence/gl_equiv_4ea9936d_20261223)).
- To test it, 15 errors were planted. \
  The proof found 12 in its time limit, and a replay of recorded inputs shows the other 3 ([record](../evidence/gl_equiv_4ea9936d_20261223/mutants_4ea9936d/README.md)).

### 8. The design runs on an FPGA at 50 MHz

- The inputs of 340 simulated tests were played into the FPGA: 130, 50, 121 and 39, as follows.
- First 130 tests. \
  For 94 of them an outside decoder read from the outputs what the test expects. \
  For the other 36, no edge of the outputs was more than one clock off the simulation ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md)).
- Of 50 more tests, 45 gave the simulated outputs in two runs. \
  In the other 5 both sides drive one pin at once, which this replay cannot show ([35 tests](../evidence/board_rest2_8ead8296_20261225/README.md), [10 more](../evidence/board_rest3_8ead8296_20261226/README.md)).
- Of the 130 tests of the 12 protocols that did not exist, 121 gave the simulated outputs in two runs. \
  The other 9, of `inv_cb`, `inv_dp`, `inv_w1` and `inv_w2`, were not replayed: their recordings are too long for the replayer ([evidence](../evidence/board_invented_8ead8296_20261227/README.md), [with `inv_w2`](../evidence/board_fast_second_8ead8296_20261227/README.md)).
- Of the 46 tests of the five faster ones, 39 gave the simulated outputs in two runs ([evidence](../evidence/board_fast_second_8ead8296_20261227/README.md)). \
  The other seven cannot be replayed: the replayer changes its outputs once per clock, and the Protocol Block samples twice.
- Programs of eleven protocols exchanged data over wires with the hardware units of an STM32G474, which check parity, CRC, acknowledge and edges by themselves. \
  In 55 settings the units found no error. \
  In 22 more runs something was wrong on purpose, and it showed each time ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)).
- A PC met it too. Over USB at 12 Mbit/s it found the chip in 3 of 3 runs and read 6,003 reports, none lost ([evidence](../evidence/board_usb_kd240_f5010159_20261228/summary.md)). \
  Over an Ethernet cable the chip answered 1,000 of 1,000 pings, and 300 of 300 TCP connections were right ([evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)).
- Five finished parts of the FPGA board, which we did not make and cannot program, also worked with it: a USB serial converter, through which 5,636,096 bytes went with none wrong, and on I2C a memory, a power monitor, a port expander and a switch ([evidence](../evidence/board_parts_8c316b21_20261227/summary.md)).
- In an 8-hour run the FPGA passed 52 rounds of its board tests, with no outside device connected. \
  The FPGA was loaded again for each step, so this is not one chip powered for eight hours without a break. ([evidence](../evidence/board_soak_v4_8h_20261223)).
- Two more protocols ran in one direction only: the trace unit of the STM32G474 sent SWO, its audio unit sent I2S, and the chip received. \
  In 14 settings nothing was wrong: all 20,000 SWO packets arrived right, and none of the 694,690 I2S frames checked was wrong. \
  In 7 more runs something was wrong on purpose, and it showed each time. ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md)).

### 9. Each instruction does what the manual says

- Proved for each of the 65,536 instruction words, on both harts of a core and from any state of the core ([evidence](../evidence/isa_proof_8c316b21_20261227/README.md)). \
  The model was written by an author who read only the manual.
- The proof looks at one instruction at a time: registers, flags, timers and pins, and what the hart asks of the memories, the FIFOs and the units. \
  What these units then do is outside it; claims 1, 2, 3 and 8 test them.
- To test the proof, 195 circuits were changed, one change at a time; the proof noticed 190; 5 change nothing that a program could notice.
- The author had to choose in 34 places that the manual left open. \
  The manual now says what the circuit does in each.

## Recheck

A new board run needs our boards. \
But everything the hosts printed in the runs is here, and the first command below counts the 10,000 trials of claim 1 again. \
It opens every hash, needs only Python and takes a second. \
[claims.md](claims.md) has the commands for the other claims, with the last line each prints and its time; its claim numbers are those of [submission_details.md](submission_details.md#claims-and-evidence).

```sh
E=evidence/board_known_answer_c16c4d8b_20261225
python3 $E/tools/recount.py $E/run/run_main/vcp.txt.gz
(cd test && make -B)                      # the chip's main test
python3 tools/evidence_check.py check     # recounts the regressions and hashes of evidence/
python3 tools/ledger_check.py check       # the numbers that have a ledger entry, against their raw files
python3 tools/doclinks.py                 # every link and cited path of the documents exists
```

**Would the tests notice a mistake?** We planted <!-- num:sub_controls_caught -->477<!-- /num --> errors, one at a time, in copies of the circuit, the programs and the test settings. \
For each error we named the test that has to find it, and in all 477 cases it did ([evidence](../evidence/controls_e80d7aa8_20261225)).

## How AI tools were used

What the repository shows is in [ai-use.md](ai-use.md). \
The author's own account is still to be written there.
