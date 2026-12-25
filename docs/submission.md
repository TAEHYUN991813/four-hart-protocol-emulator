# Submission summary for judges

One page: what is claimed, how strong the evidence is, how to recheck it, and what is not shown. The long version, with every grade, RTL revision and limit, is [submission_details.md](submission_details.md); [revisions.md](revisions.md) says which RTL every result belongs to.

## The claim

**A protocol chip that finds when its host reads: in a device's place it learns the host's clock and puts its reply edge at a chosen offset before or after the clock edge, so it finds both ends of the host's sampling window.** A predictive edge launcher keeps the program for this short; a program that only counts clocks finds the same window, but is more than twice as long ([comparison](overview.md#with-and-without-the-launcher)). Around that: four harts in two cores whose instructions are pin operations on an exact clock grid, programs in SRAM loaded over SPI, and calibrated delay lines. A protocol is a program, not a block of logic.

## What the chip is

Each hart runs one instruction every 40 ns; one instruction drives a pin, shifts a bit or waits for a level or an exact time. The same chip runs UART, SPI, I2C, CAN, USB, SWD and many more from <!-- num:fw_files -->183<!-- /num --> firmware files. More: [submission_details.md](submission_details.md#what-the-chip-is), [architecture.md](architecture.md).

## Claims and evidence

| # | Claim | Evidence, in one sentence | Where |
|---|---|---|---|
| 1 | From a device's place the chip finds both ends of a host's sampling window | On the submitted RTL in an FPGA, the chip's own search found the same ends as the host's sweep. In 10,000 trials the host hid its timing under a seal. In <!-- num:ka_true_fit -->9388<!-- /num --> of them the seal was true, and both ends were each time within 50 ns of where the sealed numbers put them (two fixed delays, 12 and 119 ns, had been measured before in open trials); in the other <!-- num:ka_false_noticed -->612<!-- /num --> the host had sealed false numbers on purpose, and each was noticed. On a second bus, I2C, it found when a vendor's controller and driver read, at 72 clock speeds from 101 to 379 kHz: all 7,200 answers for the early end of the window, which tells the moment of the read, were within 20 ns of the controller's own sweep; the late end is within the chip's reach at the seven fastest speeds only ([evidence](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)). Over wires, against an STM32G474's I2C controller, the same firmware found the two ends of a different window, at 72 settings from 115 to 355 kHz ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)). On CAN the other side needs no program that helps: from the one bit that every receiver sends, the chip found when a vendor's controller reads, at 72 settings from 103 to 335 kbit/s ([evidence](../evidence/board_can_sp_27f8cb46_20261225/summary.md)). | [board page](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it) |
| 2 | A new protocol is a new program, not new hardware | The <!-- num:heldout_drawn_r3_r4 -->14<!-- /num --> protocols of two draws by lot, made after the RTL was frozen, were all written in firmware only, and their tests pass on the submitted RTL. Seven of them failed at first: three through errors in our test models, four through errors in the firmware. From a list that is not ours, the 60 decoders of sigrok that read wires directly, 48 read what the chip sends. | [flexibility.md](flexibility.md), [heldout/README.md](../heldout/README.md), [the 60 decoders](../heldout/sigrok_list/README.md) |
| 3 | An edge lands where the firmware says, to the clock | The simulation tests check the edges on the pins against the clock. A firmware that misses its period also sets a sticky late flag, and most of the tests that run a firmware read it at their end. | [overview.md](overview.md#why-the-timing-is-exact), [how many read it](verification.md#1-rtl-simulation-cocotb) |
| 4 | No hart can change another one, except through what they share | A proof without a depth bound for all four harts; its <!-- num:nonint_controls -->63<!-- /num --> controls were all caught. | [verification.md](verification.md) |
| 5 | Delay lines give steps of about a nanosecond | Gate-level simulation with the layout delays of the final netlist, in three corners. | [dly.md](dly.md) |
| 6 | The layout passes the Tiny Tapeout precheck | The layout of this repository passes the precheck on our machine ([evidence](../evidence/layout_v4_local_9cae4381_20261223)). The official GDS action, run on a public copy of the submitted source, routed the same netlist differently, and its layout passes too: precheck 10 of 10, gate-level test 19 of 19. | [evidence](../evidence/official_ci_v4_51475500121) |
| 7 | The hardened netlist behaves like its RTL | A sequential equivalence proof after reset on the final placed and routed netlist. | [evidence](../evidence/gl_equiv_4ea9936d_20261223) |
| 8 | The design runs on an FPGA at 50 MHz | The inputs of 130 simulated tests were played into the ZCU104: for 94 an outside decoder read from the outputs what the test expects, and the outputs of the other 36 were those of the simulation at every sample, within one clock. In 8 hours the submitted bit passed every row of 52 cycles of its board tests (two cycles needed a registered retry of the test equipment, [8 hours](../evidence/board_soak_v4_8h_20261223)). | [evidence](../evidence/board_v4_8ead8296_20261223/summary.md) |

## Recheck

[claims.md](claims.md) gives the commands that check the claims again from this repository, with the last line each prints and its time. The board results need the boards.

```sh
(cd test && make -B)                      # the chip's main test
python3 tools/evidence_check.py check     # recounts the regressions and hashes of evidence/
python3 tools/ledger_check.py check       # the numbers that have a ledger entry, against their raw files
python3 tools/doclinks.py                 # every link and cited path of the documents exists
```

Would the tests notice a mistake? All <!-- num:sub_controls_caught -->477<!-- /num --> errors planted one at a time in copies of the submitted design were caught by the test named for them ([evidence](../evidence/controls_e80d7aa8_20261225)).

## What is not shown

- **No silicon.** Every hardware result is the circuit in an FPGA.
- **Few outside devices on the submitted RTL**: one, an STM32G474 running our own firmware, on real wires, over SPI and over I2C. It also met the hard SPI, I2C and CAN controllers of the Zynq device around the FPGA, run by the vendor's drivers, but no wire left that device. USB, Ethernet, SWD and an outside CAN controller met earlier RTL.
- **USB with the submitted RTL did not pass on our board.** In two runs a PC noticed the chip and could not read it. In the second run we recorded the chip's first answer: it started in time, but one of the two USB pins of the FPGA rises 20 to 40 ns late, where a bit lasts 83 ns. The settings of that pin lie in a part of our FPGA that was damaged on 2026-12-22 or before. On 2026-12-26 another pin of the damaged part, with a light load, was not late ([test](../evidence/board_pin_late_29a6e79a_20261226/summary.md)). So the cause is not proved. With earlier RTL, before the damage, the same wiring passed 3 of 3 ([record](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)).
- **8-hour board runs**: an earlier RTL failed after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes on one SWD read (the cause is not known); the submitted RTL passed 8 hours, but with no outside device connected.
- **The USB fine-edge test fails its own bound in the slow corner**, while staying inside the USB limits.
- **The flow uses a user SDC** (`src/pe_dly.sdc`), which the organisers confirmed is taken this way.
- **Coverage is measured with Verilator only**, not in the regression of record: line <!-- num:cov_line_pct -->90.5<!-- /num --> %, toggle <!-- num:cov_toggle_pct -->78.8<!-- /num --> % of the RTL in `src/`, and no FSM coverage ([how](verification.md#line-and-toggle-coverage-verilator)). The clock jitter through the chip's multiplexer and pads is not measured.

Every limit, with its evidence: [submission_details.md](submission_details.md#what-is-not-shown), [overview.md, section 12](overview.md#12-limits-and-known-issues).

## How AI tools were used

What the repository shows is in [ai-use.md](ai-use.md). The author's own account is still to be written there.
