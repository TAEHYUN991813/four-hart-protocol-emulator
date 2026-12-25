# Submission summary for judges

One page: what we claim, how strong the evidence is, how to check it again, and what is not shown.

## What the chip is

- **A protocol is a program, not a block of logic.** It is loaded into SRAM over SPI. The same chip runs UART, SPI, I2C, CAN, USB, SWD and many more from <!-- num:fw_files -->183<!-- /num --> firmware files.
- **Four small processors, called harts, run the programs**, two in each of two cores. Each runs one instruction every 40 ns; one instruction can drive a pin, shift a bit, or wait for a level or an exact time.
- **As a device on a bus, the chip finds when its host reads.** It learns the host's clock and changes its reply at a chosen time before or after the clock edge, in steps of 20 ns. So it finds the host's sampling window: the times between which the reply may change and still be read right.
- **An edge launcher keeps the program for this short.** A program that only counts clocks finds the same window, but is more than twice as long ([comparison](overview.md#with-and-without-the-launcher)).

More: [submission_details.md](submission_details.md#what-the-chip-is), [architecture.md](architecture.md).

## Claims and evidence

### 1. From a device's place the chip finds the ends of a host's sampling window

The submitted RTL, in an FPGA, against five hosts. The Zynq is the AMD chip that holds the FPGA; its own SPI, I2C and CAN controllers ran with their vendor's drivers. On SPI and I2C the host sends back what it read, and that tells the chip whether a reply was in time.

| Host | Runs | Result |
|---|---|---|
| **SPI**, a microcontroller with our firmware, over wires | 10,000 trials with hidden timing | Before each trial the host chose its timing at random and printed the SHA-256 hash of it, so it could not change it later. In all <!-- num:ka_true_fit -->9388<!-- /num --> trials with a true hash, both ends were within 50 ns of the place that the hidden numbers give. In the other <!-- num:ka_false_noticed -->612<!-- /num --> the hash was of false numbers on purpose, and no answer fitted them ([evidence](../evidence/board_known_answer_c16c4d8b_20261225/summary.md)) |
| The same | 5,000 trials more | The first trials left out reads close to the rise of the clock. These were all there: the early end within 50 ns, the late end within 90 ns ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)) |
| **SPI**, the Zynq's controller | 2 clock speeds | Both ends within 20 ns of what the controller found when it tested every delay itself ([evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| **I2C**, the Zynq's controller | 7,200 searches at 72 clock speeds, 101 to 379 kHz | The early end, which tells the moment of the read, within 20 ns of the controller's own test each time. The late end is out of the chip's reach, except at the seven fastest speeds ([evidence](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| **I2C**, the controller of an STM32G474, over wires | 2,880 searches at 72 settings, 115 to 355 kHz | This controller has a different window. The same program found the ends within its reach, each within 40 ns of the host's own test; the late end is within reach at 36 settings ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)) |
| **CAN**, the Zynq's controller. No program on that side helps the chip | 7,200 searches at 72 settings, 103 to 335 kbit/s | Told how long a bit is, the chip found the moment of the read within 56 ns of the one set in the controller. It moved only the one bit that every receiver sends ([evidence](../evidence/board_can_sp_27f8cb46_20261225/summary.md)) |

On SPI and on CAN two fixed delays had been measured before, in open trials. So these runs show that the chip follows the host, not that it knows the absolute delay. How the trials work: [board page](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it).

### 2. A new protocol is a new program, not new hardware

- Twice the RTL was frozen, and then a draw by lot picked protocols, <!-- num:heldout_drawn_r3_r4 -->14<!-- /num --> in all. All were written in firmware only. Their tests also pass on the submitted RTL, which is a later version ([heldout/README.md](../heldout/README.md)).
- Seven of them failed at first: three through errors in our test models, four through errors in the firmware.
- From a list that is not ours, the 60 decoders of sigrok that read wires directly, 48 read what the chip sends ([the 60 decoders](../heldout/sigrok_list/README.md)).

More: [flexibility.md](flexibility.md).

### 3. An edge lands where the firmware says, to the clock

- The simulation tests check the edges on the pins against the clock ([why the timing is exact](overview.md#why-the-timing-is-exact)).
- If a program misses the end of a period, the chip sets a flag that stays set. Most of the tests that run a program read it at their end ([how many](verification.md#1-rtl-simulation-cocotb)).

### 4. No hart can change another one, except through what they share

- Proved for all four harts and any number of clocks ([verification.md](verification.md)).
- To test the proof, <!-- num:nonint_controls -->63<!-- /num --> errors were planted one at a time, 44 in the circuit and 19 in the list of what the harts share. The first run found 51 of 57. With a better start for its search, and six errors more, it found all 63 ([both runs](../evidence/noninterference_8c316b21_20261225/README.md#does-the-method-see-a-fault)).

### 5. Delay lines give steps of about a nanosecond

- Seen in gate-level simulation with the layout delays of the final netlist, in three corners ([dly.md](dly.md)).

### 6. The layout passes the Tiny Tapeout precheck

- The official GDS action on a public copy of the submitted source: precheck 10 of 10, gate-level test 19 of 19 ([evidence](../evidence/official_ci_v4_51475500121)).
- On our machine the same netlist was routed differently, and that layout passes too ([evidence](../evidence/layout_v4_local_9cae4381_20261223)).

### 7. The hardened netlist behaves like its RTL

- A sequential equivalence proof after reset, on the final placed and routed netlist, with the memories left out ([evidence](../evidence/gl_equiv_4ea9936d_20261223)). Of 15 errors planted to test this proof it found 12 in the time it had. A replay of a test's inputs found two more, and one stayed undecided ([record](../evidence/gl_equiv_4ea9936d_20261223/mutants_4ea9936d/README.md)).

### 8. The design runs on an FPGA at 50 MHz

- The inputs of 130 simulated tests were played into the FPGA. For 94 of them an outside decoder read from the outputs what the test expects. The outputs of the other 36 were those of the simulation at every sample, within one clock ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md)).
- Of 50 more tests, 45 gave the simulated outputs in two runs. The other 5 count as failed: there both sides drive one pin at once, which this replay cannot show ([first set](../evidence/board_rest1_8ead8296_20261225/README.md), [second](../evidence/board_rest2_8ead8296_20261225/README.md), [third](../evidence/board_rest3_8ead8296_20261226/README.md)).
- In an 8-hour run the FPGA passed 52 rounds of its board tests, with no outside device connected. In five rounds the test equipment failed and a step was repeated, by a rule written before the run ([evidence](../evidence/board_soak_v4_8h_20261223)).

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

**Would the tests notice a mistake?** We planted <!-- num:sub_controls_caught -->477<!-- /num --> errors, one at a time, in copies of the circuit, the programs and the test settings. Each was caught by the test named for it ([evidence](../evidence/controls_e80d7aa8_20261225)).

## What is not shown

- **No silicon.** Every hardware result is the circuit in an FPGA.
- **Few outside devices met the submitted RTL.** One did over real wires, an STM32G474 with our own firmware, on SPI and I2C. The hard SPI, I2C and CAN controllers of the Zynq device around the FPGA ran their vendor's drivers, but no wire left that device. USB, Ethernet, SWD and an outside CAN controller met earlier RTL.
- **USB with the submitted RTL failed on our board.** Twice a PC noticed the chip and could not read it.
  - The chip's first answer started in time, but one of the two USB pins of the FPGA rises 20 to 40 ns late, where a bit lasts 83 ns.
  - The settings of that pin lie in a part of our FPGA that was damaged on 2026-12-22 or before. Another pin of that part, with a light load, was not late ([test](../evidence/board_pin_late_29a6e79a_20261226/summary.md)). So the cause is not proved.
  - With earlier RTL, before the damage, the same wiring passed 3 of 3 ([record](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)).
- **One 8-hour board run failed.** An earlier RTL stopped after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes on one SWD read; the cause is not known. The submitted RTL passed 8 hours, but with no outside device connected.
- **One simulation of fine USB edges misses our own limit** with the delays of the slowest silicon. The edges stay inside the limits of USB.
- **The layout uses our own timing files** (`src/pe_dly_pnr.sdc`, `src/pe_dly.sdc`). The organisers confirmed on 2026-11-21 that this is allowed.
- **Coverage was measured in a run of its own**, with Verilator: line <!-- num:cov_line_pct -->90.5<!-- /num --> %, toggle <!-- num:cov_toggle_pct -->78.8<!-- /num --> % of the RTL in `src/`. FSM coverage was not measured ([how](verification.md#line-and-toggle-coverage-verilator)).
- **Not measured:** the clock jitter through the chip's multiplexer and pads.

Every limit, with its evidence: [submission_details.md](submission_details.md#what-is-not-shown), [overview.md, section 12](overview.md#12-limits-and-known-issues). Which version of the RTL each result belongs to: [revisions.md](revisions.md).

## How AI tools were used

What the repository shows is in [ai-use.md](ai-use.md). The author's own account is still to be written there.
