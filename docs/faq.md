# Questions a reviewer may ask

Each answer starts with the short form; the details and the evidence follow. Where the answer is a weakness, it says so. Questions 11 to 13 are about the main measurement, how the chip finds the moment when the host reads.

## 1. Which RTL is submitted, when was it frozen, and what shows flexibility on that RTL?

**The files in `src/` (git tree `8c316b21`), unchanged since commit `9cae4381` of 2026-12-22.** The chip reports them as revision `0x10`, and we call them v4. [revisions.md](revisions.md) tells what v1 and v2 were and what changed.

What was checked on this version:

- 239 regression runs with 1,473 tests: none fail, 38 are skipped for stated reasons ([evidence](../evidence/regression_r6_8c316b21_20261225)).
- Eight proof scripts: seven pass. The eighth checks that the two cores cannot disturb each other, but only for a limited number of clocks. A separate proof covers any number of clocks ([evidence](../evidence/noninterference_8c316b21_20261225)).
- Each of the 65,536 instruction words is proved to do what the manual says, from any state of a core ([evidence](../evidence/isa_proof_8c316b21_20261227/README.md)).
- The netlist of the final layout is proved equivalent to these files ([overview, section 10](overview.md#10-verification)).
- Tiny Tapeout's official flow passes on them ([runs](../evidence/official_ci_submission_20261226)).

What shows flexibility:

- **Protocols that we did not choose.** Twice the circuit was frozen first, and then a public source of random numbers (drand) picked protocols from our list of 28 candidates: 8, and later 6 more. All 14 run in simulation as firmware, without a change to the circuit, and their tests also pass on the submitted version. Seven of the 14 failed at first: three because of errors in our test models, four because of errors in the firmware. The weak point is that the list was ours ([rules and every result](flexibility.md)).
- **A list that is not ours.** Of the 60 decoders of sigrok that read wires directly, 48 read what the chip sends ([all 60](../heldout/sigrok_list/README.md)). A public lottery put together twelve protocols that did not exist when the circuit was frozen, and AI agents that had not seen the chip wrote them down: with firmware alone, all 12 pass all their tests, and eight also worked with a microcontroller over real wires ([all twelve](../heldout/invented/README.md)).

## 2. How is this different from the RP2040 PIO or TI's PRU?

**It is closest to PIO: a small instruction set for pins, with programs loaded at run time. The difference that we claim is a use: acting as a device, the chip finds the moment at which the other side reads its reply.**

What this chip has and PIO has not:

- Each hart, one of four small processors, has its own turn every 40 ns, whatever the others run. Only what they share, such as the common memory, can make it wait. That is proved for every program ([verification.md](verification.md), C1).
- Waits have a timeout, and a timer stops on a match, which measures a pulse.
- A period timer without drift (`twait`) sets a flag when the firmware was late. Such a flag is not new: PTARM and FlexPRET raise an exception ([novelty.md](novelty.md#time-predictable-processors)).
- Each hart has a CRC unit: 1 to 8 bits per instruction, with the polynomial in two registers.
- The two harts of a core share a data memory.
- The edge launcher predicts the next clock edge of the other side and changes a pin a chosen time before or after it.

PIO has side-set, automatic push and pull, eight state machines, DMA and a faster clock. The PRU is far faster and has far more memory.

Not claimed as new: the event flags, the tick generators and the debug unit, because PIO has counterparts (IRQ flags, a fractional clock divider, `SMx_INSTR`) ([novelty.md](novelty.md#what-this-leaves)). Barrel execution and deadline timers are also in other entries to this competition.

Could a PIO make the same measurement? Perhaps; we tried none. On this chip a program that only counts clocks found the same range of reply moments as one with the launcher, at the speeds of our board tests, in 751 words on two harts instead of 274 on one ([overview](overview.md#with-and-without-the-launcher)). [novelty.md](novelty.md) compares the chip with earlier work: PIO, PRU, FlexIO, XMOS, GTM, Bus Pirate and others.

## 3. How would the chip be used for hardware debugging and reverse engineering?

**It can record a bus, listen to it, stand in for a device, and measure when the other side reads.**

- **Record.** The capture stores each change of the pins with the time since the change before, so 32 entries cover a long trace. A deep mode keeps 512 entries, with a pattern or edge trigger and up to 448 entries before it ([capture.md](capture.md)).
- **Listen.** Firmware finds the baud rate of a UART ([uart.md](uart.md)), reads along on an I2C bus up to Fast-mode Plus ([i2c_sniff.md](i2c_sniff.md)), and counts rule violations on an I2C or UART bus ([witness.md](witness.md)). The last two ran in simulation only.
- **Measure.** In the place of a device the chip finds the moment of the host's read ([pictures](board/README.md)).
- **A real case, with an early version.** With the chip as an SPI device, every reply was shifted after one timeout. The cause was the Linux `spi-xilinx` driver, which left bytes in its receive FIFO. After a change that empties the FIFO, on the board 86 of 91 transfer pairs passed; the other five were the ones that timed out. Why they time out is not found ([verification.md section 8](verification.md#8-co-simulation-with-unmodified-vendor-ip)).

Limits:

- 8 protocol pins, 20 ns resolution. The delay lines of P0 to P3 are finer, but that was shown in simulation only.
- Logic levels only: the chip cannot measure or set a voltage, a threshold or a pull-up.
- A host that changes its clock should reset the chip first, because the launcher has learned the old period. After a small change it follows slowly and sets no error flag ([architecture.md](architecture.md#predictive-launcher)). After a larger one the first read was wrong in all 11 cases we simulated ([table](../evidence/sim_without_launcher_20261225/tables/clock_change.txt)).

## 4. How many protocols ran in hardware, and can the results be reproduced?

**The submitted version met outside controllers on SPI, I2C and CAN, and 90 of its 99 protocol pages ran in FPGA tests. Every hardware result is from an FPGA; there is no silicon.**

- **Controllers that are not ours, built into the Zynq device as fixed circuits.** The [SPI](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md), [I2C](../evidence/board_ps_i2c_v2_add1_27f8cb46_20261225/summary.md) and [CAN](../evidence/board_ps_can_v2_27f8cb46_20261225/summary.md) controllers of the Zynq device that holds the FPGA, each run by the vendor's driver. No wire leaves the device.
- **Real wires.** An STM32G474 with our own firmware, as SPI host ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224)) and as I2C host ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)). Its hardware units also judged eleven protocols of the chip: UART, CAN, I2C, SMBus, SPI, LIN, smart card, DMX512, Modbus, encoder signals and a servo pulse ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)). Two more of its units sent SWO and I2S, and the chip received them without an error; the chip's own SWO and I2S transmitters were not tested ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md)). Five drawn protocols and PS/2 also ran against it, checked by its units or by public code that we did not write ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)). As a target for SWD and JTAG the chip met ARM's probe code and OpenOCD, both unchanged ([evidence](../evidence/board_dap_c16c4d8b_20261227/README.md)).
- **Replays.** The recorded inputs of simulated tests were played into the chip. The first 130 tests agree with the decoder or with the simulation ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md)). Of 50 more, 45 gave the simulated outputs, and 5 count as failed. Of the protocols that did not exist, 160 tests gave the simulated outputs, 39 of them in a second registration, because in the first our own tools had made two of them fail ([README](../README.md#how-it-was-tested)).
- **Failed.** USB with the submitted version, twice: a PC noticed the chip as a new device and could not read it. With an earlier version, an 8-hour run stopped after 31 minutes, because a read of an STM32F446 over SWD failed. With the submitted version five of 550 rows had errors in an 8-hour run against an STM32G474. For this last one the likely cause is our test bench, not the chip; none of the three causes is proved ([README](../README.md#not-done-and-what-failed)).
- **Earlier versions** met a PC over USB, a KD240 board over CAN, a PC network card over 10BASE-T, and an STM32 over SWD and SPI ([setups](board/README.md#setups-and-screens-of-earlier-versions)).

No LED or sensor has been attached, and no PS/2 device of a maker: in the PS/2 run the chip was the keyboard and the microcontroller the host. [protocols.md](protocols.md) says for each protocol where it ran.

Can the results be reproduced?

- **Simulation:** yes, with the commands in the README. On GitHub's machines the workflow `test_all` gave the same result for every test (238 of the 239 runs, [evidence](../evidence/ci_test_all_51777783606)).
- **Layout:** yes. Tiny Tapeout's `gds` action built the GDS and passed the precheck (10 of 10) and the gate-level test (19 of 19) on a GitHub machine, from this source; only the viewer job failed, because GitHub Pages was off (run 51475500121, [evidence](../evidence/official_ci_v4_51475500121)). On eight commits of the branch that is entered every job passed, with the same layout ([runs](../evidence/official_ci_submission_20261226)).
- **Board runs** need the board. `evidence/` holds the verdicts and judges of the runs that we cite, and [claims.md](claims.md) names the command that checks each claim; the 15,000 trials of the main measurement can be counted again one by one. Some captures and logs are not in the repository; [verification.md](verification.md) marks them.

## 5. How do you know the test models do not share the firmware's misreading of a specification?

**For many protocols we cannot rule it out, because model and firmware have the same author.** In the random draws three of the 14 protocols failed at first because our test model was wrong. These checks do not depend on that author:

- **Decoders by others.** 48 of sigrok's 60 decoders read what the chip sends (question 1). In an earlier test sigrok agreed byte for byte on 21 of 22 protocols (WS2812B differs because of the decoder's 50 % duty rule) and on 10 of 10 board captures, and it flagged 5 of 5 broken waveforms ([sigrok.md](sigrok.md)).
- **Vendor IP as it is.** In co-simulation, AMD's AXI IIC showed that our I2C model was wrong by three to four steps of the reply delay: the model assumed that the clock stays low for 4.52 us, and in the IP it is 5.01 us. The co-simulation itself is within one to two steps of the board.
- **Real controllers** on SPI, I2C and CAN, the hardware units of an STM32G474 in eleven protocols, and public code of others (libmbus, arduino-ds1302, hdq_python) against three drawn protocols (question 4).
- **Predictions sealed before a board run** and kept with the result, also where the board missed them ([English summary](../fpga/board/predictions/sweep50_20261105.en.md) of the Korean original `fpga/board/predictions/sweep50_20261105.md`).

How strong is each test? Of the 116 modules of the regression of 2026-11-12, 103 judge the pins with a model written from a cited source, such as a specification or a data sheet, and 13 check the design against its own description. [evidence_grades.md](evidence_grades.md) applies a stricter rule to 122 modules: 81 compare cited numbers, 40 do not, and in one most tests have a judge that the author did not write. Later modules are not graded.

Four standards cost money and were not read: SAE J2716, IEC 62386, the HDMI CEC supplement and the text of IEEE 1149.1. Their pages say so and name the sources used instead ([sent.md](sent.md), [dali.md](dali.md), [cec.md](cec.md), [jtag.md](jtag.md)).

## 6. What if the SRAM macro does not work on CMOS5L silicon?

**Then no firmware runs on a core whose program memory fails. The other core has its own memories and still runs.** It runs the same firmware files, except those that need the capture or the full Protocol Block, which only core 0 has. Nothing replaces a failing macro.

The chip has five macros: a program memory (1024x16) and a shared memory (512x16) for each core, and a capture memory (512x16). There is no silicon evidence for any of them ([verification.md](verification.md) C8). The IHP PDK provides them for sg13cmos5l. Tiny Tapeout's memory page reports a 1024x8 macro taped out and tested, not these two on CMOS5L.

What is checked without silicon:

- the PDK's functional model in the simulations without delays, and its timed model with the delays of the final layout in three corners ([how](verification.md#sdf-timing-simulation), [evidence](../evidence/gl_sdf_test_4ea9936d_20261224))
- the slew limit of the macro pins in the signoff timing
- program words read back over the host link, on both cores (`test/test_mem512.py`, `test/test_core1.py`)
- a proof that nothing a hart does reaches a pin or a memory before the host starts it, whatever the memory holds

On silicon, the bring-up script first writes memories and reads them back: both program memories in full, and the data and capture memories of core 0 ([bringup.md](bringup.md)). A self test on the chip can then find the first bad address and bits of each of the five memories ([mbist.md](mbist.md)). So far it ran in simulation and in the FPGA, where other memories stand in for the macros, with the submitted version too ([evidence](../evidence/board_selftest_v4_27f8cb46_20261225/summary.md)).

## 7. What are the timing margins at 50 MHz, and what are the I/O assumptions?

**Setup and hold are met in all three corners. The hold margin is small.**

| Worst slack | Our run (LibreLane 3.1.0rc1) | Official run on GitHub (LibreLane 3.1.0) |
|---|---|---|
| Setup, slow corner | 1.674 ns | 1.634 ns |
| Hold, fast corner | 0.079 ns | 0.078 ns |

The two runs have the same netlist (MD5 `4ea9936d`) and routed it differently ([ours](../evidence/physical_v4_9cae4381_20261223), [official](../evidence/official_ci_v4_51475500121)). In ours, 80.7 % of the area is filled. No pin breaks its slew or capacitance limit; one clock buffer drives 9 inputs, where the library's default limit is 8. The delay lines have their own timing constraints (`src/pe_dly_pnr.sdc`, `src/pe_dly.sdc`), which the organisers accepted on 2026-11-21.

With the delays of the layout, the netlist passes `test/test.py` 19/19 in the fast, typical and slow corners ([evidence](../evidence/gl_sdf_test_4ea9936d_20261224)). The simulator does not check setup and hold, so the static timing decides ([verification.md sections 6 and 10](verification.md#10-static-timing-and-physical-checks)).

**The I/O delays are assumptions.** They are the flow's defaults (4 ns, 5 % derate), not taken from the Tiny Tapeout multiplexer; that is open. For protocols without a clock two other things matter more: how far the high and low times of a pin differ when it changes on the falling clock edge, and the skew between the two wires of a pair. Neither is measured on the final layout.

## 8. Does USB full speed meet the specification?

**It is not claimed.** USB full speed is firmware on the Protocol Block ([usb_fs.md](usb_fs.md)). Its edges lie on a 10 ns grid, up to 6.667 ns from the ideal time; the standard allows a full-speed source 3.5 ns (TDJ1).

The delay lines bring the edges closer. With the delays of the final layout, in gate-level simulation, the error between one edge and the next is 0.400, 0.584 and 1.220 ns in the fast, typical and slow corner ([evidence](../evidence/sdf_tap_4ea9936d_20261224)). That is inside the standard's limits, but in the slow corner over our own limit of 1.0 ns. It is the chip core alone: the multiplexer, the pads, the board and a real host are not in it.

On our FPGA board USB failed with the submitted version (question 4); an earlier version worked with a PC.

## 9. Where was AI used, and how was its output checked?

[ai-use.md](ai-use.md) gives what the repository shows: at commit `7466e99`, all 448 commits of this project carry the author name `Claude Code`, and 446 of them a `Co-Authored-By:` line naming a Claude model. The author's own account, which tools were used for what, which decisions were the author's, what was done by hand, which checks were used as gates for AI output and where it was wrong, and what the AI was not allowed to do, is still five TODO(author) items on that page; this FAQ cannot answer for the author. The checks that exist are planted bugs that every test and proof must catch, formal proofs, unmodified vendor IP, predictions sealed before a board run, and the boards ([verification.md](verification.md)).

## 10. Why two cores of two harts, and not four threads in one barrel?

**Because the fastest rates here are set by instructions per bit.** Two harts that take turns get one instruction every 40 ns each. Four in one barrel would get one every 80 ns, and by our estimate the fastest firmware here (SPI at 3.125 MHz, UART at 3.125 Mbaud in both directions, CAN at 333.3 kbit/s both ways) would run at about half its speed. So the chip has two such cores, each with its own program memory, shared memory and host queues ([int5.md](../evidence/docs_record_20261211/int5.md)).

- **Two harts make a pair:** I2C controller and target, SWD host and target, or a bridge from I2C to UART. The second core can run a second pair on other pins.
- **Four at once, in simulation:** SPI on the Protocol Block, UART, I2C and DShot600 ran together, each edge at the same clock as when its hart runs alone (`test/test_four_protocols.py`). The search for a host's sampling point did the same in the place of SPI ([record](../evidence/search_beside_three_20261226/README.md)), and on the FPGA board too, with an I2C target in the place of DShot600 ([board record](../evidence/board_search_beside_c16c4d8b_20261226/summary.md)).
- **Four at once, on the board, with an earlier version:** SPI, UART, WS2812 and DShot600 ran in a loop, with the chip's own capture as the judge and no device connected. The first run differed from its prediction, because the harts can start in either of two phases. With the phase fixed, all 100 repetitions equalled the simulation to the clock ([evidence](../evidence/board_k2v2_four_harts_0eeefc8d_20261123)).

No hart can change another one except through [what they share](architecture.md#what-the-harts-share). The capture and the frame path of the Protocol Block serve core 0 only.

## 11. What does the measurement need from the host?

The chip has to learn what the host read. In most of our runs a small program on the host sends each reading back in the next transfer; the search itself runs on the chip. Nothing else of the host has to change: the built-in SPI and I2C controllers of the Zynq device ran with their vendor's drivers as they are ([SPI](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md), [I2C](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)).

A host that cannot be given such a program, and shows in no other way what it read, cannot be measured like this. On some buses the other side shows it by itself. A CAN controller that does not read the acknowledge bit of a receiver raises an error and sends the frame again; from that alone the chip found the read point of a built-in CAN controller whose program only sent frames ([picture](board/README.md#on-can-the-other-side-needs-no-program), [evidence](../evidence/board_can_sp_27f8cb46_20261225/summary.md)). An SD card on SPI gets the same sign from Zephyr's SD driver, which reads a block again when its check sum is wrong. In the place of such a card the chip, in an FPGA, found when an STM32G474 reads, with the driver unchanged and no program of ours on the host ([board runs](board/README.md#an-sd-card-with-no-program-of-ours-on-the-host), [evidence](../evidence/board_sdcard_c16c4d8b_20261226/summary.md)). The driver prints a line "Bad data CRC" for each repeat, so the search shows in the host's log. OpenOCD, which debugs microcontrollers, asks again after a wrong reply too; in the place of a microcontroller the chip found when ARM's probe firmware reads ([board runs](board/README.md#a-debugger-with-no-program-of-ours-behind-it), [evidence](../evidence/board_dapfind_c16c4d8b_20261227/summary.md)). A USB host acknowledges a packet only when its check sum is right; we have not measured one. In the other direction, with the chip as the host, no program is needed on the device: an I2C device acknowledges a byte or does not, and [`margin_i2c.pe`](margin.md) finds the device's limits from that, in simulation so far.

## 12. How good is the answer without the 64 trials with known settings?

The chip reports at which steps the host reads right. This list needs no such trials, and it was the same as the host's own list in all 15,000 trials with hidden settings.

The 64 trials are needed to turn the two ends of the list into the moment of the read and the length of the bit inside the host. The wires, the pins and the host's input add a fixed delay to each end: 0.62 clocks (12 ns) to the earliest step and 5.94 clocks (119 ns) to the latest one, in this setup. Without them every read would come out 119 ns too early and every bit 106 ns too short, each time by the same amount. A change of the host's timing would still show in full: over the 10,000 trials the two ends followed the hidden settings with slopes of 0.999 and 1.000 ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)).

## 13. Is the edge launcher needed for this, and what does it cost?

It is not needed. A program without it, which counts clocks from the edge before, was right in 5,000 of 5,000 trials, as was the program with it. But it takes two harts and 751 words instead of one hart and 274 ([comparison](overview.md#with-and-without-the-launcher)).

The chip has one launcher (`src/pe_pel.v`) for all four harts. Synthesised alone it takes 14,575 um² of standard cells, of them 92 flip-flops. The whole chip without its memories takes 547,800 um² in the same way, so the launcher is 2.7 % of it (`tools/area/area1.sh`, typical corner, before placement).
