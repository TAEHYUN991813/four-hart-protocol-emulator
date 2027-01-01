# Verification

What was checked on the submitted design, how, and under which conditions.

## The checks at a glance

| Question | How it was checked | Result |
|---|---|---|
| Does every program speak its protocol? | The whole chip was simulated with each program, against models of the other side; some runs simulate one block alone ([1](#1-rtl-simulation-cocotb)) | 239 runs with 1,473 tests: none fails, 38 are skipped. Servers of GitHub gave the same result for every test they ran ([evidence](../evidence/ci_test_all_51777783606)). Model and program have the same author, so a rule misread in both would pass; outside decoders and real devices check some of them ([FAQ 5](faq.md#5-how-do-you-know-the-test-models-do-not-share-the-firmwares-misreading-of-a-specification)) |
| Would a test notice a mistake? | Bugs were planted on purpose, one at a time, in copies of the circuit, the programs and the test settings ([2](#2-planted-bugs-controls)) | All <!-- num:sub_controls_caught -->477<!-- /num --> were caught |
| Can one program disturb another? | Formal proof, for every input and without a limit in time ([C1](#claims)) | No, except through what they share, such as the pins and a common memory: proved for all four harts, in every direction. 63 of 63 planted errors were found |
| Is the layout the same circuit as the source? | Proof that the final netlist equals the RTL ([5](#5-gate-level-sequential-equivalence)); simulation of the netlist with the delays of the layout ([6](#6-gate-level-simulation)) | Proved after reset, with the memories left out. Of 15 errors planted to test this proof it found 12 in the time it had, and a replay of recorded inputs, added afterwards, shows the other three. The chip's main test passes, 19 of 19, with the delays of the slow, typical and fast corners. One USB test places edges in steps of about 1 ns: its largest error is within 1.0 ns in the fast and typical corners and 1.220 ns in the slow corner |
| Does the layout run at 50 MHz and pass the checks of Tiny Tapeout? | The official Tiny Tapeout flow ([10](#10-static-timing-and-physical-checks)) | It passes: 10 of 10 checks, 1.634 ns of setup and 0.078 ns of hold to spare at 50 MHz |
| Does it work with real devices? | The submitted RTL ran in an FPGA at 50 MHz ([9](#9-fpga-boards)) | Among the other sides: the hardware units of an STM32G474, the SPI, I2C and CAN controllers of a Zynq device, a PC's USB host, the TCP/IP of a PC over Ethernet, ARM's debug probe code and finished parts such as an EEPROM and a USB serial converter |
| Were the rules set before the results? | Plans were written before the runs and time-stamped by an outside service ([Time stamps](#time-stamps-of-the-records)) | <!-- num:ots_proofs -->301<!-- /num --> files carry a proof of their time. The outside date comes up to a few hours after the stamp, so for runs of a few minutes the order rests on our own logs. Rules changed after a result are [listed](#rules-changed-after-results-were-seen) |

The rest of this page gives each claim, its evidence, how strong the evidence is and what it leaves out.

## 0. The RTL in `src/`

The submitted design is v4: the RTL in `src/`, git tree `8c316b21` (commit `9cae4381`), `RTL_REV` `0x10`. \
It has two cores of two harts, a Protocol Block in each core, SRAM for programs and data, and delay lines on four pins. \
[revisions.md](revisions.md) says which version every other result belongs to.

**Commit hashes.** The design was developed in a private repository; this public repository has its final tree. A commit hash on these pages names a revision of that repository. [`private_history_map.tsv`](private_history_map.tsv) gives, for every cited commit, the git tree ids of `src/`, `firmware/`, `test/`, `macro/` and `gl/` and a digest of `src/*.v`. A tree id depends only on the files under it, so `git rev-parse HEAD:src` (here `8c316b21`) or `python3 tools/private_history_map.py src-v` compares a tree with a row without that repository. A command that is given one of those commits (`--rev` of `tools/struct_check.py` and `tools/loop_check.py`, the seed-1 recipe of [`tools/mutation/README.md`](../tools/mutation/README.md)) needs the history.

The grades of evidence:

- **Proof.** A formal tool shows the property for every input sequence (unbounded), or for every sequence up to a stated depth (bounded). The author writes the properties.
- **Hardware.** The RTL running in a real FPGA at speed. An FPGA is not the ASIC. The programs on the other side are mostly the author's; [section 9](#9-fpga-boards) says where the other side's hardware or code is not.
- **Independent model.** Simulation against something that does not share the author's reading of the bus: unmodified vendor IP, PDK models, or a protocol model written from the text of a cited specification rather than from the firmware. Such a model is only as independent as its reading of the specification; each protocol page cites the sections it used.
- **Same-author model.** Simulation against expectations written by whoever wrote the design (the author, with AI assistance, see `docs/ai-use.md`). The design and the check can share a misreading of a specification.
- **Tool check.** Static timing, DRC and LVS from the Tiny Tapeout flow.

Logs that are not committed are marked "outside the repository"; those results come from the author's records and cannot be recomputed here. The other logs are in [`evidence/`](../evidence/README.md) with their SHA-256. `python3 tools/evidence_check.py check` recomputes the regression summaries from the archived `results.xml` files.

## Claims

| # | Claim | Evidence | Strength | Not covered |
|---|---|---|---|---|
| C1 | No hart can change another one, except through [what they share](architecture.md#what-the-harts-share): whatever the others run, its state, its own pin output and enable registers, its fetches and its requests are the same | [All four directions](../evidence/noninterference_8c316b21_20261225); hart 1 to hart 0 [also](../evidence/formal_iso_pel_v4_20261224) | Proof, unbounded. All four directions: each claim in two ways, 63 of 63 controls caught. Hart 1 to hart 0: k-induction and PDR, 13 of 13 planted bugs caught | The pins, the launcher, the delay registers, the general outputs, the queues, the event flags and the shared memory (its bytes and its waits) are shared on purpose ([section 3](#3-formal-proofs)) |
| C2 | Each firmware does its protocol correctly at the pins | `test/test_*.py`, one page per protocol in `docs/` ([section 1](#1-rtl-simulation-cocotb)) | Simulation: every run of the full regression passes ([evidence](../evidence/regression_r6_8c316b21_20261225)). Models from the specification text or from the same author | Not every protocol has met a real device ([section 11](#11-what-is-not-verified)). Not every test module ran at gate level ([section 6](#6-gate-level-simulation)) |
| C3 | Protocols can be added without changing the RTL | Protocols drawn by lot after the RTL was frozen were all written in firmware only, and their tests pass on the RTL in `src/` ([flexibility.md](flexibility.md)). M-Bus, SeaTalk 1, DS1302, HDQ and PlayStation pad also passed over wires against an STM32G474 ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)) | Simulation and hardware | Protocols faster than the 40 ns tick allows need hardware; WS2812B and 1-Wire have not met a real part |
| C4 | The netlist behaves like the RTL | Sequential equivalence and simulation of the final netlist, MD5 `4ea9936d` ([sections 5](#5-gate-level-sequential-equivalence) and [6](#6-gate-level-simulation)) | Proof, unbounded after reset: 6,319 s, and 6,204 s with its 1,196 delay cells cut out (`CUT_DLY=1`) | The inside of the SRAM macros; the delays themselves (no proof; measured by the SDF runs); the chip outputs during reset (the first steps) |
| C5 | The chip meets timing at 50 MHz | Static timing of the final layout in three corners ([evidence](../evidence/physical_v4_9cae4381_20261223)) and SDF simulation of its netlist | Tool check: setup worst slack 1.674 ns (slow), hold 0.079 ns (fast) in the local run; 1.634 ns and 0.078 ns in the official flow | The SDF simulation does not evaluate setup and hold checks; input and output delays are the flow's defaults; one RC corner |
| C6 | The layout passes the Tiny Tapeout checks | The official GDS action on a public copy of the submitted source ([evidence](../evidence/official_ci_v4_51475500121)) and the local flow ([evidence](../evidence/physical_v4_9cae4381_20261223)) | Tool check: LVS 0, routing DRC 0, antenna 0, illegal overlaps 0; precheck 10 of 10; gate-level test 19 of 19 | Magic DRC items inside the macros are waived; the antenna and density decks of KLayout are not run |
| C7 | The design works in hardware at speed | The submitted RTL in an FPGA ([section 9](#9-fpga-boards)) | Hardware | The SRAM is a block RAM in the FPGA; pin voltages are not seen |

## Proved, not proved, and tried to break

Proved by a formal tool:

- Each of the 65,536 instruction words does what [architecture.md](architecture.md#instructions) and [isa3.md](isa3.md) say, on both harts of a core, from any state of the core: registers, flags, timers, pins, and what the hart asks of the memories, the FIFOs and the units. The model was written from the manual alone. To test the proof, 195 circuits were changed; the proof noticed 190; 5 change nothing that a program could notice ([evidence](../evidence/isa_proof_8c316b21_20261227/README.md), with what it leaves out).
- No hart can change another one except through what they share (C1), unbounded, in both directions inside a core and between the cores.
- Power-on and stopped-hart safety of the whole chip: from a chip reset until the host's START no hart effect leaves the core, whatever the program memory holds, and a hart that may not act changes nothing. Unbounded (`formal/README.md`).
- The launcher's firing rules and its estimator update, the FIFO against a shift model and the capture block against a reference model, unbounded.
- The hardened netlist is sequentially equivalent to the RTL after reset (C4).

![On the left the manual, from which a model is written without looking at the circuit, and below it the circuit in Verilog. Both go into a proof in the middle: for all 65,536 instruction words and any state, are registers, flags and pins the same? Two results on the right: same, and, in red, 34 places that the manual left open, after which the manual was corrected. Below, a dashed bar: copies of the circuit changed on purpose must be caught.](fig/isa_proof.png)

*The proof of the instruction set. A model written from the manual alone is compared with the circuit. They agree; the 34 places that the manual had left open are in the manual now.*

Not proved, only simulated or run on the boards:

- That each firmware implements its protocol (C2) and that new protocols work (C3).
- That a firmware keeps its periods: the [static deadline check](#static-deadline-check) passes 57 of the 183 firmware files; for the others the late flag is read in simulation, in the tests that read it.
- Timing (C5): static timing, and simulation with the SDF delays of the three corners.
- The SRAM macro itself: simulation uses its model, the power-on proof and the gate-level equivalence leave its read data free, and timing uses its library.

Tried to break:

- <!-- num:sub_controls_caught -->477<!-- /num --> planted bugs of the control scripts, and planted bugs that property proofs must catch ([section 2](#2-planted-bugs-controls), [section 3](#3-formal-proofs)).
- One-cell changes of the final netlist that the equivalence proof must reject ([section 5](#5-gate-level-sequential-equivalence)).
- Edge-of-spec stimulus: the Ethernet receiver passes with +-9 ns of edge jitter and +-200 ppm of clock offset, and at +-14 ns, above its limit of +-10 ns, it loses frames, as expected (`test_rx_jitter_margin_monte_carlo` in `test/test_eth_rx.py`); speed sweeps up to the first failure (UART, SPI, I2C, JTAG, SWD, CAN, WS2812B).
- Faults injected into the vendor IP co-simulation ([section 8](#8-co-simulation-with-unmodified-vendor-ip), on v1).
- Predictions written and time-stamped before a board run ([section 9](#9-fpga-boards)).

## 1. RTL simulation (cocotb)

Method: each module loads one or more firmwares into the RTL over the host SPI link, runs them and judges the pins with a model of the other side of the bus. The SRAM program memory is the PDK's functional model (`macro/RM_IHPSG13_1P_512x16_c2_bm_bist/`, compiled with `-DFUNCTIONAL`), so the test benches run the real macro wrapper with zero delays. Tools: cocotb 2.0.1, Icarus Verilog 11.0.

**Full regression**, every run of `tools/ci_shards.py` on commit `e2efae78`, 2026-12-25 ([evidence](../evidence/regression_r6_8c316b21_20261225)): 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped, and the 73 frozen tests of the fourth blind round in its six modules, run again by the blind rule (73 pass). By the registered verdict: PASS under 1, 2', 3 and 4 by judge (b) of addendum ADD1 ([what the addendum changed](#rules-changed-after-results-were-seen)); a second counter of the result files says ALL EQUAL. `test_mbus_300_ack` had no registration of its own.

**On GitHub** the `test_all` workflow ran its whole plan on the public commit `b8e96e0d`, with the same `src/`, `test/` and `firmware/` (run 51777783606): 238 runs, 1,475 tests, 1,434 pass, none fail, 41 skipped. Every test had the same outcome as in the regression above, to the same simulated nanosecond, although the simulator there is Icarus Verilog 12.0 ([evidence](../evidence/ci_test_all_51777783606)). The longest run, `test_mbus_300` (about 12,840 s on the author's machine), is not in that plan.

What the modules check and against which model (the protocol and design checks; `test/` holds more files):

| Module | Other side of the bus |
|---|---|
| `test` | design checks: program load and read-back, ALU and branches, soft reset, hart timing independence, UART, SPI master, I2C master, JTAG IDCODE, auto-baud, capture, late flag, data memory, CRC against six catalogue check values |
| `test_mem512` | design checks: fetch across word 255/256, branch targets with bit 8, PROG_R of 512 words, data bytes `0xA0` to `0xFF`, soft reset, one-chip SWD host and target |
| `test_capture_deep` | design checks of the deep capture: UART and I2C waveforms rebuilt from the entries and decoded, pattern and edge triggers, pre-trigger boundary and ring wrap, 512-entry fill, fillers, the old capture unchanged ([capture.md](capture.md)) |
| `test_isa2` | design checks of the extended instructions against Python models of their documented meaning: all 256 parity values, carries at the byte edges, `jtab` across word 256 and past 511, prescaled periods measured on a pin ([architecture.md](architecture.md#extended-instructions)) |
| `test_iss_diff` | the RTL against the instruction-set reference model `tools/peiss` (same author), clock by clock, on random programs with random pins and host traffic, and on two firmwares ([iss.md](iss.md)) |
| `test_device` | I2C target and SPI device with the response skew knob |
| `test_pel` | predictive launcher and the SPI device that uses it |
| `test_pel_model` | the launcher's period estimate, lock and launch times after every edge against a cycle model of the RTL header's update computed without a width, to the clock: learning, restart, pauses (fractions 255/256 and 0), soft reset, offsets -128 to 127, the shortest consistent interval (8 clocks short), period steps of +7 and -8 clocks, and a period ramp that takes `dph` to 58 clocks |
| `test_net` | ARP and ping responder |
| `test_outputs` | design checks of outputs no other test read, found by the mutation testing: the general outputs `uo[7:2]`, the data-ready pin, `rdp` of all eight pins, the repeating RX_STATUS and PEL_R pairs, `capon`/`capoff` from firmware, every host register at power-on ([mutation.md](mutation.md)) |
| `test_dly` | design checks of the delay lines of P0 to P3: the registers, the edge of a pin moving by tap x 770 ps for the output bit and for the enable, the input lines, the calibration value at three corners and out of range, bypass after reset and soft reset, core 0 winning a write, an eye training routine; expected values from the liberty and [dly.md](dly.md), RTL simulation only |
| `test_reset_sync` | design checks of the reset synchronizer: `rst_n` released at 24 points of the clock period, the blocks' reset rises exactly at the second clock edge after it; reset with the clock stopped; a 2 ns pulse; a second reset during the release ([architecture.md](architecture.md#timing)) |
| `test_status_ext` | design checks of STATUS byte 11 (RTL revision) and byte 6 bit 4 (a PROG_W or DATA_W dropped while a hart of its core ran), both cores ([architecture.md](architecture.md#status-revision-byte-and-dropped-writes)) |
| `test_uart` | UART frame model |
| `test_spi` | SPI mode definitions (CPOL/CPHA) |
| `test_i2c` | NXP UM10204 target, controller and bus timing checker |
| `test_dual_role` | the UM10204 bus monitor of `test_i2c` on one chip whose harts are the I2C controller and the target on the same two pins; the wired-AND table of the two harts' drives; a fault one hart puts on the other hart's line ([dual_role.md](dual_role.md)) |
| `test_jtag` | IEEE 1149.1 TAP state machine (one and two TAPs) |
| `test_swd`, `test_swd_gen` | ADIv5 (Arm IHI 0031G) SW-DP model |
| `test_can`, `test_can_gen` | ISO 11898-1 / Bosch CAN 2.0 bus and node models (wired-AND) |
| `test_usb`, `test_usb_gen` | USB 2.0 low-speed line, host and device models |
| `test_usb_fs` | USB 2.0 full-speed host with jitter and rate offset; the chip's packets decoded from the edge times and their jitter measured ([usb_fs.md](usb_fs.md)) |
| `test_spw` | SpaceWire node model from ECSS-E-ST-50-12C Rev.1 (DS encoder and decoder, parity, first Null, link state machine with its timers, both credit counts), against `firmware/spw_pb.pe` on the Protocol Block ([spacewire.md](spacewire.md)) |
| `test_rmii` | RMII PHY model from the RMII Specification Rev. 1.2; this module checks the model against the specification text, and `test_su_lmod` runs its cases on `firmware/rmii_pb.pe` ([rmii.md](rmii.md)) |
| `test_eth` | 10BASE-T decoded from the TD+/TD- edge times only (IEEE 802.3 Clause 14) |
| `test_eth_rx` | independent Manchester encoder driving `ui[7]`, with jitter and clock offset |
| `test_ws2812` | WS2812B-V5 datasheet timing windows and an LED chain model |
| `test_onewire` | DS18B20 datasheet and Maxim AN126/AN187 device models, several on one wire |
| `test_bridge` | UM10204 controller and monitor, UART frame decoder |
| `test_lin` | LIN 2.2A master, slave and frame-reader models, a TJA1021 transceiver model ([lin.md](lin.md)) |
| `test_ps2` | PS/2 keyboard and host models written from Chapweske's description of the IBM interface ([ps2.md](ps2.md)) |
| `test_tmp102` | TMP102 data sheet (TI SBOS397I) model, the access order of the Linux `tmp102` driver, conversions in real time ([tmp102.md](tmp102.md)) |
| `test_pegen` | receivers written from the WS2812B, NEC infrared and DALI definitions (DALI from secondary sources) |
| `test_hdlc` | RFC 1662 encoder, decoder and FCS-16 table ([hdlc.md](hdlc.md)) |
| `test_wiegand` | reader and panel models from the SIA AC-01 times as reader data sheets quote them ([wiegand.md](wiegand.md)) |
| `test_modbus` | Modbus RTU master from MODBUS over Serial Line V1.02 and the Application Protocol V1.1b3 ([modbus.md](modbus.md)) |
| `test_smbus` | SMBus 3.2 target and controller models: PEC (CRC-8), word protocol, clock low timeout ([smbus.md](smbus.md)) |
| `test_ir` | NEC and RC-5 models from Vishay's "Data Formats for IR Remote Control" ([ir.md](ir.md)) |
| `test_midi` | MIDI 1.0 line and message model with running status and real-time bytes ([midi.md](midi.md)) |
| `test_jtag_tap` | JTAG host and TAP reference model from TI's IEEE 1149.1 primer; one-chip loopback with `jtag.pe` ([jtag_tap.md](jtag_tap.md)) |
| `test_dmx` | DMX512 receiver and controller models from Microchip AN1076, which cites ANSI E1.11 ([dmx.md](dmx.md)) |
| `test_mdio` | Clause 22 PHY, station and bus reader models from the TI DP83848C data sheet ([mdio.md](mdio.md)) |
| `test_w25q` | SPI host and flash models from the Winbond W25Q128JV data sheet ([w25q.md](w25q.md)) |
| `test_sent` | SAE J2716 model from published descriptions (Allegro AN296244 and others): tick widths, CRC-4, calibration ([sent.md](sent.md)) |
| `test_dshot` | DShot600 ESC model from public descriptions and the Betaflight decoder ([dshot.md](dshot.md)) |
| `test_dali` | DALI master and gear models from descriptions of IEC 62386 (TI SLAA422A and others); one-chip loopback with the generated forward transmitter ([dali.md](dali.md)) |
| `test_cec` | CEC initiator and follower models on one wired-AND line, with the times of the Linux `cec-pin.c` adapter ([cec.md](cec.md)) |
| `test_eeprom24` | 24LC02B data sheet model, the UM10204 controller and the retry order of the Linux `at24` driver ([eeprom24.md](eeprom24.md)) |
| `test_ds18b20` | 1-Wire master from the DS18B20 data sheet and Maxim AN187 at the corners of the timing table, other device models for Search ROM, one-chip loopback with `onewire.pe` ([ds18b20.md](ds18b20.md)) |
| `test_i2c_sniff` | the UM10204 bus decoder of `test_i2c` as the reference for the sniffer's events ([i2c_sniff.md](i2c_sniff.md)) |
| `test_symmetry` | design check: the same firmware run by hart 0 alone and by hart 1 alone (only the run bits differ, START1 = 0) must give the same pin changes moved by one clock, the same out FIFO bytes, data memory and late flag; UART, SPI, I2C, WS2812B, JTAG, SWD, DShot, USB, 1-Wire, Wiegand, CRC |

The design checks, `test_device`, `test_pel` and `test_symmetry` check the design against its own description (same author). The protocol modules judge the pins with models written from the specification cited in the module's first line and in the protocol page (`docs/<protocol>.md`).

Bit widths are judged to the clock: `test/edge_log.v` (`make EDGE_LOG=<file>`) logs every pin change with its clock number and `test/edge_audit.py` lists the edge intervals per test and pin; the tests of `uart.pe`, `lin.pe`, `swd_host.pe` and `swd_host_gen.pe` assert that each bit is exactly its bit time in clocks.

Third-party decode ([sigrok.md](sigrok.md), [evidence](../evidence/sigrok_v4_8c316b21_20261225/README.md)): 21 of 22 cases agree with our models byte by byte or frame by frame with sigrok's libsigrokdecode 0.5.3 (WS2812B does not, because of the decoder's 50 % duty rule), and 5 of 5 broken waveforms are flagged. Of the 60 sigrok decoders that read wires, [48 decode the chip's pins](../heldout/sigrok_list/README.md).

Reproduce one module: `cd test && make -B COCOTB_TEST_MODULES=test_i2c` (see `test/README.md`). The GitHub `test` workflow runs only the `test` module; `test_all`, started by hand, runs them all.

### Three judges from one timing table

[spec_tables.md](spec_tables.md). The timing and order rules of I2C (UM10204 Rev. 7.0), UART (TL16C550C, S12SCIV5), SPI (S12SPIV4) and 1-Wire at standard speed (DS18B20, Maxim AN126) are written once, in tables (`spec/*.json`) that cite a clause or table for every rule. `tools/specgen.py` generates three judges from each: a witness firmware for hart 1, a cocotb judge and a judge built on sigrok's protocol decoders. `test/test_spec.py` drives seeded random waveforms, normal and broken, onto the pins, and the judges must agree violation by violation. The witness can read a time up to 5.5 ticks short and misses edges while it reports noise. The tables and the generator have one author, and the comparison is simulation only.

### Third-party device models

[thirdparty.md](thirdparty.md). `test/test_thirdparty.py` puts `uart.pe`, `spi_master.pe`, `spi_device.pe`, `i2c_master.pe` and `i2c_target.pe` against device models that other people wrote: `cocotbext-uart` 0.1.4, `cocotbext-spi` 0.6.2 and `cocotbext-i2c` 0.1.2 (MIT, from PyPI, not in this repository). What the model receives, stores or reads back decides the test. 14 tests, all pass in the regression above; controls plant faults that must show in the model's result. The models check function, not timing, and without the packages the module reports its tests as skipped.

### Static deadline check

[petime.md](petime.md). `tools/petime.py` reads a firmware file and decides for every `twait` a hart can reach whether the timer can already have run out when the `twait` arrives, the one event that sets the late flag. `test/test_petime.py` (7 tests, in the regression) checks this rule against the RTL.

On the 183 firmware files of the submitted tree, with the data memory unknown ([evidence](../evidence/petime_v4_20261225/summary.md)):

| Verdict | Files | Meaning |
|---|---|---|
| `PASS` | 57 | no run of that image is late |
| `NO-DEADLINE` | 43 | no `twait`: the firmware keeps time another way, which the tool does not check |
| `VIOLATION` | 3 | two false alarms and one use of the flag that the firmware's page describes |
| `UNDECIDED` | 73 | not a pass: the deadline depends on something the tool cannot bound, such as the host's FIFO traffic, a pin or a setting |
| not read | 7 | the tool cannot read the file |

The check is outside the chip and covers one image and one setting of the data memory at a time.

**Late flag in the tests.** Of the 1,364 test declarations of the submitted tree, 1,064 carry `@no_late_at_end`, 19 `@late_only_by_wait`, 41 `@late_on_purpose`, and 240 none of the three.

| Decorator | What it does |
|---|---|
| `@no_late_at_end` | after the test body has passed, reads STATUS and STATUS2 and fails the test if a late bit of any hart is set, or was set in a status read of the bench before |
| `@late_only_by_wait` | the firmware lets the period timer run while it waits for the host or the other device, so the first `twait` after the wait is late by design; the flag is not read |
| `@late_on_purpose` | the test drives the firmware past its period (speed sweeps), tests the flag itself, or the firmware's page gives the flag another meaning |
| none | 177 of the 240 simulate one block without a hart; the other 63 simulate the whole chip and were run again with the read added: all pass ([evidence](../evidence/test_bench_faults_8c316b21_20261225)) |

`LATE_TRACE=1` (`test/late_trace.py`, RTL only) tells the two kinds of late `twait` apart: the hart stood at a blocking instruction, or its own instructions did not fit the period.

### Line and toggle coverage (Verilator)

Measured 2026-12-24 to 25 with Verilator 5.053 and cocotb 2.0.1 on commit `e80d7aa8`, which has the `src/`, `macro/` and `tools/ci_shards.py` of this tree ([evidence](../evidence/coverage_verilator_v4_e80d7aa8_20261225), with the later changes of `test/` and `firmware/`). The method was registered before the runs. The 213 runs that use the chip's `test/Makefile` ran; the 25 runs with a test bench of their own are left out.

Line and toggle coverage under Verilator only, on the RTL in `src/` (`8c316b21`): line 90.5 %, toggle 78.8 % over the 213 runs with the chip's `test/Makefile`; that is, line 909 of 1,004 points (90.5 %) and toggle 23,883 of 30,320 (78.8 %).

| Kind | Points hit | Points | Share |
|---|---|---|---|
| Line (one point per block of statements) | 909 | 1,004 | 90.5 % |
| Toggle (one point per bit and direction of each signal) | 23,883 | 30,320 | 78.8 % |

There is no pass mark for these numbers, and no test was added to raise them. \
The lowest files are `pe_shm.v` (line 25 of 38, 65.8 %; toggle 64.0 %), `pe_pblock.v` (line 409 of 484, 84.5 %; toggle 6,946 of 10,860, 64.0 %) and `pe_frule.v` (toggle 72.9 %). \
Most of what they miss is in the instances of core 1: of the 75 line points of `pe_pblock.v` no run hit, 70 are in core 1's Protocol Block, and 10 of the 13 of `pe_shm.v` are in core 1's shared memory. Some are settings that core 1 holds at 0; others are functions that no chip-level test uses on core 1. The unit benches that test these blocks directly are among the 25 runs left out.

Verilator's branch points are given for reference only (1,854 of 2,210, 83.9 %); the SRAM models and the test benches are not counted, and there is no FSM coverage. \
Under Verilator 1,240 tests ran, for the coverage only, and 24 were skipped. The test verdicts of record are those of Icarus Verilog. A few tests give another verdict under Verilator, because the two simulators order events at one instant, start unwritten memory and treat forced nets differently (`runs.tsv` of the evidence).

## 2. Planted bugs (controls)

A check that cannot fail shows nothing, so most checks come with a deliberately broken variant that must fail. \
For SpaceWire, the `spw_pb_*` controls break `firmware/spw_pb.pe`, which does on the Protocol Block what `firmware/spw.pe` did with a line unit.

| Where | Planted bugs | Result |
|---|---|---|
| All fifteen scripts `test/controls*.sh` (commit `e80d7aa8`, src `8c316b21`; 2026-12-24 to 25) | copies of the circuit, the firmware or a test setting with one error | <!-- num:sub_controls_caught -->477<!-- /num --> of 477 caught: 476 by a failing judgement, one (`shm_no_zero_fill`) by an undefined value on a pin ([evidence](../evidence/controls_e80d7aa8_20261225)) |
| Protocol firmwares | wrong variants (bit order, timing, missing checks), selected with `*_FW` variables | each fails; listed at the end of each protocol page |
| Formal proofs | one planted error per script case | [section 3](#3-formal-proofs) |
| Netlist equivalence | one standard cell or one connection changed | [section 5](#5-gate-level-sequential-equivalence) |
| Instruction set proof | 195 changed circuits | 190 noticed, 5 change nothing that a program could notice ([evidence](../evidence/isa_proof_8c316b21_20261227/README.md)) |

**Mutation testing** changes the source automatically ([mutation.md](mutation.md#fifth-campaign-v4-src-8c316b21)). The fifth campaign, on `src/` `8c316b21` (measured on `042dc351`, the same `src/` and `macro/`; six test files and one test added since were not run), took a sample of 1,652 mutants of every file of `src/` (seed 7, a cap per module), two of which do not compile: raw score 82.6 % and adjusted 83.4 % (registered: 83.6 %, [corrected since](mutation.md#equivalent-mutants-checked-again-fifth-campaign)), both lower bounds, with 252 survivors undecided at that time. After that run further tests caught 200 of the 287 that it did not catch, 75 are proven equivalent and 4 are in a module that the chip does not use; 8 are open, because no document says which behavior is right ([account](mutation.md#the-252-undecided-survivors-fifth-campaign)). The netlist is not mutated.

## 3. Formal proofs

Tools: Yosys (YoWASP 0.55) with yosys-smtbmc and Z3 or Bitwuzla, and ABC (`formal/README.md`, Tools). The author writes the properties; the solvers are independent. All runs below are on the RTL in `src/`.

**Whole chip and instruction set**

| Proof | What it shows | Result | Evidence |
|---|---|---|---|
| Isolation of all four harts | Two copies of the chip in which one core runs any two programs: every register of the other core and of the blocks that serve it alone stays equal. The same for the two harts of a core, both ways | 549 and 331 claims between the cores, 75 and 74 inside a core, without a depth bound; 63 of 63 controls caught | [noninterference](../evidence/noninterference_8c316b21_20261225) |
| Hart isolation (`run_formal_iso.sh`) | Two copies of a core that differ only in what hart 1 sees: hart 0's state, pin registers, fetches and requests stay equal | k-induction and PDR without a depth bound, BMC 12; 13 of 13 planted bugs caught. Effects through the shared launcher, the reference pin and the delay registers are outside it. An added control on the launcher's enable-bit path is caught, by the induction step | [iso](../evidence/formal_iso_pel_v4_20261224) |
| Power-on and stopped-hart safety (`por`) | No hart effect leaves the core before START; a hart that may not act changes nothing | k-induction and PDR, unbounded; 35 of 35 | [formal_src](../evidence/formal_src_8c316b21_20261223) |
| Core isolation (`coreiso`) | The two cores do not change each other's state | bounded: no counterexample in 44 clocks from reset; 6 planted bugs, <!-- num:sub_formal_coreiso_caught -->6<!-- /num --> caught, in a run beside the registered one. The unbounded proof is the first row | [formal_src](../evidence/formal_src_8c316b21_20261223) |
| Instruction set | [Above](#proved-not-proved-and-tried-to-break) | all 65,536 words, both harts | [isa_proof](../evidence/isa_proof_8c316b21_20261227/README.md) |

What the harts share, and so what isolation does not cover: the pins, the launcher, the delay registers, the general outputs, the queues between the cores; inside a core also the queues to the host, the event flags, the shared memory (its bytes, and waits of one turn while the host or a frame uses it), the Protocol Block and the capture unit ([architecture.md](architecture.md#what-the-harts-share)).

**Single blocks**

| Script (`formal/run_formal_*.sh`) | What it checks | Planted bugs caught |
|---|---|---|
| `mbist`, `mbist_col2` | the SRAM self-test sequencer and the SRAM collars against their model | 18 of 18, 8 of 8 |
| `pad_pb_model`, `pad_pb` (bounded, 24 steps) | the pad register with the Protocol Blocks | 3 of 3, 3 of 3 |
| `pb_merge`, `pbiso` | the wired AND of the two Protocol Blocks' pins; each block takes its hart-side inputs from its own core only | 6 of 6, 4 of 4 |
| `pel` | the launcher's firing rules and estimator update, k-induction and BMC | 8 of 8 |
| `pelper` | the values that `pelper` reads | 3 of 3 |
| `run_formal.sh` | the FIFO against a shift model, no depth bound | 4 of 4 |
| `capture` | the capture unit against a reference model, unbounded | 19 of 19 |
| `tickgen` | the tick generator | 11 of 11 |
| `shm` (bounded) | the shared SRAM arbiter; one planted bug and two proof steps stay undecided, as the script allows | 9 of 10 |
| `pulse`, `sym`, `pad`, `frule` | the pulse unit, the symbol layer, the pad stage and the frame rule unit | 9 of 9, 10 of 10, 4 of 4, 8 of 8 |
| `su_rxgate`, `su_pdbl`, `su_line`, `su_rbp` | rules of the Protocol Block: receive gate, lane pair flag, line mode, frame stop | 3 of 3, 2 of 2, 17 of 17, 3 of 3 |
| `su_pins`, `su_fast`, `su_hm`, `su_ctlrej` (BMC, bounded) | pins of the Protocol Block, direct shift mode, half-clock units, refused writes inside a frame | 4 of 4, 13 of 13, 4 of 4, none planted |

The Protocol Block's three largest scripts, `su`, `su_rxn` and `su_adv0` (the block of core 1), are proved in parts, not as one run of the script: the induction step is split by property and by case, and every part passes; `su` 15 of 15 and `su_rxn` 3 of 3 planted bugs caught. The 20 scripts of [formal_rest](../evidence/formal_rest_8c316b21_20261224/README.md) are `pelper`, `run_formal.sh`, `capture`, `tickgen`, `shm`, `pulse`, `sym`, `pad`, `frule` and all the `su` scripts; 17 of them pass as whole scripts. No property has a counterexample. Some passed only with a longer time limit or another solver, registered run by run.

## 4. Equivalence of the v2 and v4 RTL

The RTL in `src/` (v4, `8c316b21`) is proved sequentially equivalent after reset to the v2 RTL (`a3aca5e2`) while the host does not send DATA_RD (0x18, 0x1C) or CAP_RD (0x36) and the firmware does not execute a `pelper` word, in two steps through the v3 RTL: v3 to v4 in 1,699 s, v2 to v3 in 1,563 s (SRAM macros and delay cells cut out on both sides). For v2 to v3 the constraint is on the command bytes. Two controls with a STATUS byte changed so that the constraints do not hide it were found NOT EQUIVALENT by the proof itself (frames 227 and 229), and known inputs played on the same AIGs show the difference at step 1,705 and none on the proved pairs ([evidence](../evidence/equiv_rtl_v2v4_8c316b21_20261223)).

Whatever synthesis re-encodes is covered by the netlist equivalence of section 5.

## 5. Gate-level sequential equivalence

`formal/run_equiv_gl.sh` builds one miter of the RTL and the final netlist (standard cells modelled from the liberty file), holds reset for the first three steps (one step is one clock edge), then lets every input run free and compares `uo_out`, `uio_out` and `uio_oe` on every step from step 4 on. The SRAM macros are cut out of both sides: their input pins are compared on every step from step 0, and their read data is one free input shared by the two sides. So the proof covers any memory content and any read data. It does not show that a macro behaves like its model. The method and the argument are in `formal/README.md`, [Gate-level equivalence](../formal/README.md#gate-level-equivalence-run_equiv_glsh).

Result on the final placed and routed netlist, MD5 `4ea9936d` ([evidence](../evidence/gl_equiv_4ea9936d_20261223)):

| Run | Result |
|---|---|
| Delay cells as buffers, every line bypassed | proved, 6,319 s |
| Sequential equivalence with the delay cells cut out (`CUT_DLY=1`, every tap free) proved in 6,204 s: 1,196 delay cells on each side | proved |
| Control: inputs of one tap multiplexer swapped | not equivalent (frame 83) |
| Control: connections of two delay cells in the middle of a chain exchanged | not equivalent (frame 0) |

With `CUT_DLY=1` the proof covers the tap multiplexers and the order in which the delay cells are connected. That the layout is connected as this netlist is the job of LVS; the delay of the cells is that of the SDF simulation.

**One-cell controls.** 15 kinds of change, on the chip pin side, on macro input paths and on the reset synchronizer, each in a copy of the netlist, at most 14,400 s per proof ([evidence](../evidence/gl_equiv_4ea9936d_20261223/mutants_4ea9936d/README.md)). The unmodified copy is PROVED on both machines (7,994 s and 2,037 s). The script gives 12 KILLED-CEX and 3 KILLED-UNDECIDED (`swap_shmaddr0`, `swap_shmwe`, `and_or_shm1we`). 14 copies count, and all 14 are caught: 12 by the script and 2 by a replay of `test_shm` inputs from reset. That a counterexample from reset counts whichever method finds it was decided after the script's result ([the rule before and after](#rules-changed-after-results-were-seen)). `swap_shmwe` is left out of the count, as registered; a replay shows a counterexample for it too.

## 6. Gate-level simulation

To run the gate-level test yourself (after the setup of the README's Try it):

```sh
pip install ciel && ciel enable --pdk-root ~/pdk --pdk-family ihp-sg13 e73adb4045731ddec21634146d536380057f6a26   # the IHP PDK of the official flow, 1.2 GB
(cd test && cp ../gl/tt_um_taehyun9999_protocol_emulator.v gate_level_netlist.v && make -B GATES=yes PDK_ROOT=~/pdk)   # gate level, Icarus Verilog 13.0 (release v13.0 of github.com/TinyTapeout/iverilog)
```

The netlist is the final one of the RTL in `src/`, MD5 `4ea9936d`, with the standard cells from the PDK Verilog. Without delays `test/test.py` passes 19/19 ([evidence](../evidence/gl_test_4ea9936d_20261223)), and so does the gate-level test of the official flow ([evidence](../evidence/official_ci_v4_51475500121)). `test_iss_diff` and a few tests that read the RTL hierarchy cannot run on a netlist.

### SDF timing simulation

The same bench with the delays of one signoff corner back-annotated (`test/run_sdf_gl.sh <slow|typ|fast|none> <modules> [filter]`; `FLOW=<run folder>` takes the netlist and the SDF from `runs/wokwi/final/`), Icarus Verilog 13.

**Setup and hold are not shown by these runs.** Icarus does not evaluate the timing checks (`$setuphold`, `$width`, `$recrem`) of any cell, so a violation gives no X: late data is seen only when a test reads a wrong value. Setup and hold are judged by the signoff static timing ([section 10](#10-static-timing-and-physical-checks)).

For Icarus, `test/sdf_for_icarus.py` renames escaped instance names and merges the 16 per-bit clock-to-output delays of each SRAM macro into one (the largest); the macro's timing checks are left out. The SRAM model in these runs is the PDK's timed one. A few benches read pins differently when `SDF_CORNER` is set, because two pins driven in one clock no longer change at the same instant.

<a id="final-netlist-a00336ae-sdf-runs"></a>
#### Final netlist 4ea9936d (v4), SDF runs

Run on 2026-12-23 and 24 with the SDF of each of the three corners ([SDF files](../evidence/sdf_final_4ea9936d_20261224)). No run reported an SDF error.

| Run | Result | Evidence |
|---|---|---|
| `test/test.py` at 50 MHz | 19/19 in fast, typical and slow | [gl_sdf_test](../evidence/gl_sdf_test_4ea9936d_20261224) |
| 21 tests of six other modules, in 10 groups per corner | 63 of 63 verdicts pass. The three `test_usb_fs` groups are judged by a rule for the output enable order that took the place of an earlier one ([before and after](#rules-changed-after-results-were-seen)) | [gl_sdf_rest](../evidence/gl_sdf_rest_4ea9936d_20261224) |
| The two SDF tests of `test_dly` | 2/2 in each corner | [sdf_tap](../evidence/sdf_tap_4ea9936d_20261224) |
| With the SDF of the official layout (same netlist, other routing), groups G1, T2, T1fix, G9 and G5 | sdf_errors 0 in all 15 runs; the 21 counted verdicts pass except slow T2, above the 1.0 ns bound, as predicted (`nx` 1.2183 ns, `pr` 1.0393 ns) | [gl_sdf_official](../evidence/gl_sdf_official_4ea9936d_20261225) |

The fine edges, with the test's own bound of 1.0 ns ([evidence](../evidence/sdf_tap_4ea9936d_20261224)):

| Corner | `test_dly.py`, SDF tests | `test_usb_fs_fw_fine_sdf_pb` (consecutive / paired error) |
|---|---|---|
| fast | 2/2 | PASS (0.400 / 0.358 ns) |
| typ | 2/2 | PASS (0.584 / 0.521 ns) |
| slow | 2/2 | 1.220 / 1.040 ns: above the test's own bound of 1.0 ns, inside TDJ1 3.5 ns and TDJ2 4 ns |

The 21 tests:

| Module | Tests |
|---|---|
| `test_sdf.py` | `test_sdf_sram_clock_to_output`, `test_sdf_clock_to_pin`, `test_sdf_reset_release_arrival`, `test_sdf_hold_margin`, `test_sdf_tight_hold` |
| `test_core1.py` | `test_core1_host_commands`, `test_peer_fifo`, `test_shared_regs_core0_wins`, `test_two_uart_bridges` |
| `test_shm.py` | `test_shm_zero_fill`, `test_shm_host_read_ahead`, `test_shm_rmii100_stress` |
| `test_reset_sync.py` | `test_release_sweep_chip_answers`, `test_assert_without_clock` |
| `test_reset_release.py` | `test_release_time_sweep_pins` |
| `test_usb_fs.py` | `test_usb_fs_turn_pb`, `test_usb_fs_other_ep_pb`, `test_usb_fs_errors_pb`, `test_usb_fs_line_limits_pb`, `test_usb_fs_rate_jitter_pb`, `test_usb_fs_bus_reset_tdrst_pb` |

Six more tests of these runs are not counted: three read the RTL hierarchy (`u_core`), and three of `test_reset_release` return at once on a netlist and measure nothing there.

**Delay lines.** With the SDF, `dlyr.cal` reads 36 or 37 in the fast corner, 24 or 25 in the typical corner and 15 in the slow corner; every tap is later than the one before (smallest step 479 ps, fast corner). The values per line are in [dly.md](dly.md#sdf-gate-level-run-of-the-final-netlist).

**USB fine edges.** In the slow corner a tap of the output lines (1.17 to 1.29 ns on average, [`line_table.txt`](../evidence/sdf_tap_4ea9936d_20261224/line_table.txt)) is longer than the bound, and the 3 and 5 taps the firmware picks with `cal` 15 err in opposite directions ([usb_fs.md](usb_fs.md#fine-edges-with-the-delay-lines-branch-int5-part-d2)). The RTL logic is not the cause.

**Hold observation.** `test_sdf_tight_hold` checks that the D input of each of twelve flip-flops with little hold slack changes at least 6 times in each corner; it passes in fast, typical and slow ([stimulus check](../evidence/tight_extra_zd_4ea9936d_20261224)). This observes when D changes; it is not a hold check.

## 7. SystemVerilog bench with assertions

`verif_sv/` holds one SV/XSim bench, `tb_uart.sv` with `uart_env_pkg.sv` (`run_xsim_uart.sh`). It judges `firmware/uart.pe` with a host agent, a monitor, a driver at -3 to +3 % of the bit rate, a scoreboard, a covergroup and SVA. Its result is from an earlier version (two cores, before v1): 3 of 3 tests with seeds 2026 and 7, 212 bytes matched, coverage 100 %; three broken firmwares and a control assertion each fail.

## 8. Co-simulation with unmodified vendor IP

The other side of the bus is Xilinx IP, unmodified, from the Vivado 2023.1 libraries, so this check does not share the author's reading of the bus specification. It was last run on an earlier version, v1 (tree `a5e5cff8`, commit `1b250683`; logs outside the repository).

- `cosim/axi_iic/`: AXI IIC v2.1 as I2C controller against `i2c_target.pe`, the target's response delay N swept 0 to 31 against the clock phase (320 runs per sweep).
- `cosim/axi_quad_spi/`: AXI Quad SPI v3.2 with a model of the Linux `spi-xilinx` driver, against `spi_device.pe` and `spi_device_pel.pe`, with fault injection.

I2C target, highest response delay N that still passes (lower N is faster):

| Chip clock | cocotb model (same author) | AXI IIC co-simulation | KD240 board, AXI IIC under Linux (256-word design) |
|---|---|---|---|
| 48 MHz | 22 | 24 | 25 |
| 50 MHz | 23 (sealed before the board run) | 25 | 27 |

The cocotb model gives two steps less than the co-simulation, because its SCL low time is shorter (4.52 us modelled, 5.01 us from AXI IIC). Sources: `cosim/axi_iic/README.md`, `fpga/board/predictions/sweep50_20261105.md` ([English summary](../fpga/board/predictions/sweep50_20261105.en.md)).

AXI Quad SPI: after a timeout the original Linux driver leaves data in the RX FIFO, and every later reply is shifted. `cosim/axi_quad_spi/spi-xilinx-rx-drain.patch` drains the RX FIFO and recovers in simulation and on the board (91 transfer pairs: 86 pass, and the others are the timed-out pairs themselves). Resetting both FIFOs does not work: in the `Async_Clk` configuration the first byte written after the TX FIFO reset is lost. The IP had raised its interrupt, so the timeouts come from the Linux side; their cause is not known. The READMEs in `cosim/` begin with an English summary; the notes after it are in Korean.

## 9. FPGA boards

The chip RTL runs in an FPGA, mostly on a ZCU104, clocked at 50 MHz, with the SRAM replaced by a block RAM model with the same ports (`fpga/common/RM_IHPSG13_1P_512x16_c2_bm_bist_fpga.v`). Results are read by the other side and through Vivado VIO and ILA. Probes inside the FPGA do not see pin voltages. [board/README.md](board/README.md) has the figures, and runs that are not repeated below: an SD card read by an unchanged driver, the finished parts of the FPGA board, a web page shown by Chrome, and protocols that did not exist on real wires.

### The submitted RTL

Every row is the RTL in `src/` in an FPGA. The evidence folder of a row says whether rules and predictions were written down and time-stamped before its run.

| Run | Content | Result |
|---|---|---|
| New functions and replay, bit `8ead8296` | the functions added since v2, and the replay rows of v2 | new functions passed 2 of 2 runs, with expected values made without the RTL delay model ([the change](#rules-changed-after-results-were-seen)); the 132 replay rows pass, one of them in a run of its own ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md)) |
| Eight hours, bit `8ead8296` | the pin-flag test and five replay rows, the bit loaded again at each step; no SWD, CAN or Ethernet peer | PASS, 52 cycles, no alarm ([evidence](../evidence/board_soak_v4_8h_20261223)) |
| Eight new-firmware rows, bit `8ead8296` | replay of spi_device_mode, can_gen, modbus256, modbus_master256, dmx512_tx and dmx512_rx | both runs PASS, VCCINT at most 4,875 mA ([evidence](../evidence/board_newfw_8ead8296_20261224)) |
| Replay of 35 firmware rows | recorded inputs played in | PASS 2 of 2: the 35 rows give the simulated outputs, their expected-value controls fail and their 30 input controls are within 4 clocks of the prediction; VCCINT at most 5,250 mA. Not in the set: `rffe`, `sbw`, `usb_dev`, `usb_ls` and `usb_ls_h`, where chip and test side drive one pin with different values, which the replayer does not resolve ([evidence](../evidence/board_rest2_8ead8296_20261225)) |
| Replay of 10 more firmware rows | as above | PASS 2 of 2; 5 input controls within 4 clocks; VCCINT at most 5,125 mA. Rows not in the list are named in its registration with the reason ([evidence](../evidence/board_rest3_8ead8296_20261226)) |
| Replay of the new firmware of the sigrok list | the 20 new firmware of `heldout/sigrok_list/` | PASS 2 of 2 (35 windows a run); 11 input controls within 4 clocks; VCCINT at most 5,125 mA ([evidence](../evidence/board_sg_8ead8296_20261226)) |
| Replay of the 12 protocols that did not exist | the frozen tests, in 3 sets; the other side does not react to the chip | PASS 2 of 2 in each set: 121 of the 130 frozen tests of the 12 protocols that did not exist give the outputs of their simulation; 60 input-control results of 60 within 4 clocks; VCCINT at most 5,125 mA. 9 tests of `inv_cb`, `inv_dp`, `inv_w1` and `inv_w2` were not replayed: their recordings are too long ([115 of the tests](../evidence/board_invented_8ead8296_20261227), [6 of `inv_w2`](../evidence/board_fast_second_8ead8296_20261227)) |
| Replay of the 5 faster protocols that did not exist, with 6 tests of `inv_w2` | second registration ([before and after](#rules-changed-after-results-were-seen)) | PASS 2 of 2: 39 of the 46 frozen tests and the 6 tests of `inv_w2`; 90 input-control results of 90 within 4 clocks; VCCINT at most 5,000 mA. 7 of the 46 tests cannot be replayed ([evidence](../evidence/board_fast_second_8ead8296_20261227)) |
| The search for the reply window against an STM32G474, bit `c16c4d8b` | a host sweep at fixed offsets, stamped as the prediction; then the chip searches by itself (`spi_device_pel_auto2.pe`) | `AUTO2_JUDGE AGREES`: ends -24 and +15 clocks at 1.125 MHz in both runs (host sweep -24 to +15), -46 and +37, then +38 at 562.5 kHz (host sweep -46 to +37), within the registered one clock ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224)) |
| The same search for eight hours | two rates in turn; one search in a hundred is a control | `REP_JUDGE AGREES` in all five parts: 47,522 searches, 0 wrong; 47,063,000 repeated reads, 0 different; 459 of 459 controls caught ([evidence](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225)) |
| The host hides its timing, the chip finds it | per trial the G474 draws a bit length (0.56 to 1.1 MHz) and a read moment and seals them; one seal in 16 is false | `KA_JUDGE AGREES`: all 9,388 true seals fit within 2.5 clocks at both ends, all 612 false ones were noticed; read moment off by 5.7 ns on average, 29.2 ns at most ([evidence](../evidence/board_known_answer_c16c4d8b_20261225)) |
| The same, reading close to the host's SCK rise | read moments from 28 ns before to 69 ns after the rise; a wider limit for the late end, set before the run | `KA_JUDGE AGREES`: 4,657 of 4,657 true seals, 343 of 343 false ones; from the early end off by 6.1 ns on average, 30.5 ns at most; the late end up to 4.27 clocks late ([evidence](../evidence/board_known_answer_zone_c16c4d8b_20261225)) |
| The search with and without the launcher | 5,000 sealed trials per firmware | `CMP_JUDGE SAME`: no wrong answer with either; read moment off by 5.62 ns on average with the launcher, 5.38 ns without ([evidence](../evidence/board_launcher_compare_c16c4d8b_20261225)) |
| The search while three other harts run UART and I2C | hart 1 `uart.pe`, hart 2 `i2c_master.pe`, hart 3 `i2c_target.pe` | `BESIDE_JUDGE AGREES`: ends alone and together within one clock; every captured UART and I2C edge at the predicted clock; 43,301 refill rounds, every I2C reply right; 9322 of 9322 true seals, 678 of 678 false ones noticed. P4 to P7 are on no pin of the board; nobody received the UART ([evidence](../evidence/board_search_beside_c16c4d8b_20261226/summary.md)) |
| The search against the SPI controller of a Zynq device, bit `27f8cb46` | joined inside the device; the vendor's unmodified driver | `AUTO2_JUDGE AGREES`: the controller's sweep -22 to +25 clocks at 51.2 clocks per bit and -48 to +50 at 102.4; the chip -23 to +25 twice, -49 to +50 and -48 to +50; 1,000 repeated reads per rate, 0 different. No outside device, wire or Linux driver ([evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| CAN with the Zynq's controller | `can_gen.pe` and the vendor's driver, 20 frames each way per rate | 40 of 40 frames right at 125 and at 250 kbit/s, both error counts 0. Two controls, with time limits of an addendum ([before and after](#rules-changed-after-results-were-seen)). Two nodes, no transceiver ([evidence](../evidence/board_ps_can_v2_27f8cb46_20261225/summary.md)) |
| EEPROM with the Zynq's I2C controller | `eeprom24.pe` and the vendor's driver: 256 bytes read, 32 page writes, read again | right at 100 and at 400 kHz; both controls as registered. No Linux driver, outside device, wire or pull-up ([evidence](../evidence/board_ps_i2c_v2_add1_27f8cb46_20261225/summary.md)) |
| The search on I2C, Zynq controller | 72 SCL rates from 101 to 379 kHz, 100 searches each, then the host's sweep | `I2C_WINDOW_JUDGE PASS`: all 7,200 answers for the early end within one clock of the host's sweep; the late end the same at the 7 rates where the sweep reaches it, out of reach in 6,500 of 6,500 searches at the others; 816,552 transfers, none unacknowledged; controls noticed. No outside device or wire, no rate above 400 kHz ([evidence](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| The search on I2C over wires, STM32G474 | breadboard with 1.5 kOhm pull-ups; 72 timing settings, 40 searches each | `I2C_WINDOW_JUDGE PASS`: 2,863 of 2,880 searches within one clock of the host's sweep, the other 17 within two; the late end out of reach in 1,440 of 1,440 searches at 36 settings; 376,992 transfers, none unacknowledged. No rate above 400 kHz, no Linux driver ([evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)) |
| Bit timing of a CAN controller from the acknowledge bit, bit `27f8cb46` | the chip as the only receiver; 72 settings at 12 bit rates from 103 to 335 kbit/s, 100 searches each | `CAN_SP_JUDGE PASS`: read point within 1.40 ticks of 40 ns, jump width within 2.20, time quantum within 1.33; the four register values from the means of a setting at 72 of 72, from a single search in 7,062 of 7,200; 1,186,904 frames, none lost or doubled. No transceiver, wire or second receiver ([evidence](../evidence/board_can_sp_27f8cb46_20261225/summary.md)) |
| USB full speed with a PC's USB host, bit `f5010159`, KD240 board | `usb_fs_pb_reenum.pe`, three runs | `USB_REENUM_JUDGE PASS`: a new full-speed device in each run, 2,001 reports in 16 s in each, no gap in their counter, no kernel error. It is the second registered run; the first met 9 of the 10 items ([before and after](#rules-changed-after-results-were-seen), [evidence](../evidence/board_usb_kd240_f5010159_20261228/summary.md)) |
| 10BASE-T with the TCP/IP of a Linux PC, bit `8d3493e8`, KD240 board | `net.pe` and a TCP echo server beside `eth_pb.pe`, ten phases; the receive line passes `rx_squelch.v`, which gives 0 while the line is quiet, as a 10BASE-T receiver does | `KD_TCP_JUDGE AGREES`: 1,000 of 1,000 pings, 200 of 200 UDP packets, 300 of 300 TCP connections, 50 of 50 with 5 % of the frames dropped on purpose; 4 of 4 planted mistakes noticed. It is the third registered run; what changed between them is in the table ([before and after](#rules-changed-after-results-were-seen), [evidence](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)) |
| Eleven protocols judged by the hardware units of an STM32G474, bit `c16c4d8b` | USART1, FDCAN3, I2C2, SPI1, TIM2 and TIM3, 55 settings | 18,400,000 UART characters, 35,100 CAN frames, 7,000 I2C and 11,000 SMBus messages, 64,960 SPI transfers, 2,800 LIN frames, 1,602 smart card exchanges, 601 DMX512 packets, 910 Modbus requests, 26,241 encoder edges, 60,000 servo pulses, none wrong. 22 controls, each noticed; one rule changed after the run ([before and after](#rules-changed-after-results-were-seen)). Outside it: SPI device above 1.125 MHz by the program's own reply, and the Protocol Block as SPI device at 4.5 MHz in modes 1 and 2, where 8 of 60 answers were read wrong ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md), [the 8 of 60](../evidence/board_g474_units_c16c4d8b_20261226/registration/PREREG_units.md), in Korean) |
| The same list for eight hours | 10 rounds, new seeds each round | `SOAK_JUDGE PASS`: 550 rows and 220 controls as wanted: 184 million UART characters, 351,000 CAN frames, 649,600 SPI transfers, 70,000 I2C and 110,000 SMBus messages, none wrong. An earlier eight-hour run, with another treatment of the second board on the wires: 545 of 550 rows and all 220 controls ([its folder](../evidence/board_g474_soak_c16c4d8b_20261226/summary.md)) ([evidence](../evidence/board_g474_soak2_c16c4d8b_20261226/summary.md)) |
| SWO and I2S received from an STM32G474 | `swo.pe` and `i2s.pe` | `UNITS_JUDGE PASS`: 14 settings, SWO 20,000 of 20,000 packets right, I2S 694,690 frames and none wrong; 7 controls noticed. Not run: Manchester SWO at 500 kbit/s, NRZ SWO at 1 Mbit/s, the chip's own SWO and I2S transmitters ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md)) |
| Five protocols from the lottery, and PS/2 | STM32G474 units and unchanged public code | `UNITS_JUDGE PASS`: 31 of 31 rows: M-Bus, SeaTalk 1, DS1302, HDQ, PlayStation pad and PS/2; every control noticed. Not run: the chip as PS/2 host, the pad's acknowledge line, a SeaTalk collision ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)) |
| A device that measures its host and then sets its reply | `spi_device_selftune.pe` against SPI1 of the G474, 1.125 to 5.5 MHz | `TUNE_JUDGE PASS`: the program that measured its host first was right at 1.125, 2.25, 3.0, 4.5, 5.0 and 5.5 MHz; the one that waits for the falling clock edge was right at 1.125 MHz, not always right at 2.25 MHz and wrong at 3.0 and 4.5 MHz ([evidence](../evidence/board_selftune_c16c4d8b_20261226/README.md)) |
| The chip as the target of a debugger, SWD and JTAG | ARM's CMSIS-DAP 2.1.2 on a G474 with OpenOCD, both unchanged | `DAP_JUDGE PASS 9 rows`. SWD: 100,005 transfers and 100 connections, none wrong. JTAG: 60,056 scans and 60 connections, none wrong. 6 of 6 controls noticed ([evidence](../evidence/board_dap_c16c4d8b_20261227/README.md)) |
| The chip finds when a debug probe reads its reply, SWD | same probe code | `FIND_JUDGE PASS 8 rows`: 300 of 300 searches right, largest distance to ARM's reading 59 ns (limit 60 ns by the chip's numbers, 66 ns by the timer's); 53 of 53 searches with a planted mistake judged wrong ([evidence](../evidence/board_dapfind_c16c4d8b_20261227/summary.md)) |
| The same over JTAG | `jtag_tap_find.pe` against the ordinary `jtag_tap.pe` | `JFIND_JUDGE PASS 57 rows, 10 verdicts`. At 1.70 MHz 0 of 100 starts of OpenOCD right with the ordinary program, 100 of 100 after a search; 21 of 21 searches right ([evidence](../evidence/board_dapjfind_c16c4d8b_20261227/summary.md)) |
| Board self test, bit `27f8cb46`, no header pin driven | SRAM self test (five macros, March C- and March SS) and the bring-up of `host/pehost`, three rounds | `SELFTEST_JUDGE PASS 3 of 3 rounds`: each time the SRAM self test 10 of 10 and the bring-up 15 PASS, 0 FAIL, 1 SKIP ([evidence](../evidence/board_selftest_v4_27f8cb46_20261225)) |
| How well the board's pins drive a line (a diagnosis, not registered) | three pins turned at once | all three pull down to 0 to 0.5 V, and up to about 1.4 V only: with a 1.5 kOhm pull-up 3.3 V is reached. So this board cannot send a clock over the lines without a pull-up ([evidence](../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)) |

### Results only on earlier versions

The self-test host and peer of these runs are the author's logic unless a real part is named.

| Run | Version | Result |
|---|---|---|
| SRAM self test, USB full speed on the Protocol Block, 10BASE-T transmit, CAN at 500 kbit/s with and without errors put in; SWD and JTAG reads of an STM32F446 | v1 | SRAM self test 3 of 3, USB, Ethernet and CAN agree with their rules, CAN with errors 0 of 28 steps differ; the STM32F446 reads give the same records as on the bit before (49 checks, 2 expectations missing) ([evidence](../evidence/board_submitted_45bdd3f5_20261208)) |
| The chip as SPI master (shift unit) against an STM32G474, 12.5 MHz, 24 hours | `333edc3a`, before v1 | 24 hours: MISO 1,589,690 of 1,589,702 right; with hardware NSS 104 of 104 at 50 to 500 ms between transfers ([evidence](../evidence/board_su_spi_weekend_f6e7c3de_20261120), [NSS](../evidence/board_su_spi_nss_f6e7c3de_20261121), [analysis](../evidence/board_spi24h_analysis_0eeefc8d_20261123)) |
| The chip as SWD host reading an STM32G474, and 10BASE-T transmit to a PC | `333edc3a` | DPIDR 20 of 20; 20 of 20 frames captured with the link up ([evidence](../evidence/board_retest_submitted_0eeefc8d_20261123)) |
| ABZ, W25Q, FRAM and SD card, Microwire, SPI errors put in on purpose, `spi_master_gen` in all modes, against the G474 | `333edc3a` | each `AGREES` ([ABZ](../evidence/board_abz_g474_0eeefc8d_20261123), [SPI devices](../evidence/board_spidev_g474_0eeefc8d_20261123), [Microwire](../evidence/board_mw_g474_0eeefc8d_20261123), [errors](../evidence/board_inject_g474_0eeefc8d_20261123), [modes](../evidence/board_smg_g474_0eeefc8d_20261123)) |
| A reply by the launcher against a reactive reply | `333edc3a` | `K3C_JUDGE AGREES`: `pel8` window -22 to +20 clocks ([evidence](../evidence/board_k3c_react_vs_launcher_0eeefc8d_20261123)) |
| USB and CAN to real devices | `333edc3a` and the version before it | USB configured 10 of 10; CAN with a KD240 at 250 and 500 kbit/s ([evidence](../evidence/board_retest_submitted_0eeefc8d_20261123), [the version before](../evidence/board_area_cc9fbbae_20261118)) |
| Hosts of Linux: AXI IIC and AXI Quad SPI on a KD240, response delay N swept | 256-word design | I2C target N 0 to 27 all pass; SPI device N 0 to 16 all pass, N 17 15/20; SPI device with the launcher N 6 to 26 all pass |

## 10. Static timing and physical checks

The flow is the Tiny Tapeout IHP flow (LibreLane); signoff timing runs in three corners (fast 1.32 V -40 C, typical 1.20 V 25 C, slow 1.08 V 125 C), clock 20 ns (50 MHz).

**Official flow.** The official GDS action on a GitHub-hosted runner, for a public copy of the submitted source (run 51475500121, with the `src/`, `macro/` and `info.yaml` of this repository), built the GDS and passed the precheck (10 of 10) and the gate-level test (19 of 19), with worst slacks of 1.634 ns setup and 0.078 ns hold ([evidence](../evidence/official_ci_v4_51475500121)). On fifteen commits of the entered branch all four jobs passed, with the same layout ([runs](../evidence/official_ci_submission_20261226)).

**Local flow** (LibreLane 3.1.0rc1, a user SDC; [evidence](../evidence/physical_v4_9cae4381_20261223)):

In short, setup worst slack 1.674 ns (slow), 3.127 ns (typ), 3.975 ns (fast); hold 0.079 ns (fast), 0.171 ns (typ), 0.330 ns (slow); utilization 80.7 %, of which standard cells 74.4 %.

| Item | Result |
|---|---|
| Setup worst slack | 1.674 ns (slow), 3.127 ns (typ), 3.975 ns (fast) |
| Hold worst slack | 0.079 ns (fast), 0.171 ns (typ), 0.330 ns (slow) |
| Recovery, removal | 3.152 ns (slow), 0.118 ns (fast) |
| Setup, hold, slew, capacitance violations | none |
| Max fanout | one clock tree leaf buffer drives 9 cells, one above the library's default limit of 8 (its capacitance and slew are within limits) |
| LVS, routing DRC, antenna | 0, 0, 0 |
| Utilization | 80.7 %, of which standard cells 74.4 % |

The precheck passes on this layout too ([evidence](../evidence/layout_v4_local_9cae4381_20261223)). Its netlist and LEF are byte for byte those of the official run; its GDS, OAS and SPEF are not: the official run used LibreLane 3.1.0 and routed the same netlist differently (46 of 260 metrics differ besides the 10 run times, no violation count differs; setup worst slack 1.634 ns against 1.674 ns locally, slow corner).

## The last verification of v4 (16 items)

The checks that the previous version, v2, had passed were run again on v4 with the same criteria: 16 items, all PASS on 2026-12-24 at 01:58, some of them by a rule or an expected value that was changed after a first result ([list](#rules-changed-after-results-were-seen)). RTL `src/` `8c316b21`, final netlist MD5 `4ea9936d`, GDS `54fab8aa`, replayer bit `8ead8296`.

| Item | Result on v4 | Evidence |
|---|---|---|
| Full RTL regression | 239 runs, 1,473 tests, none fail, on `e2efae78` (the newest record) | [regression_r6_8c316b21_20261225](../evidence/regression_r6_8c316b21_20261225) |
| Gate level, no delays | test/test.py 19 of 19 | [gl_test_4ea9936d_20261223](../evidence/gl_test_4ea9936d_20261223) |
| RTL against netlist, sequential equivalence | proved, also with the delay cells cut out | [gl_equiv_4ea9936d_20261223](../evidence/gl_equiv_4ea9936d_20261223) |
| Controls of that proof | the two swapped taps not equivalent; one-cell mutants see [section 5](#5-gate-level-sequential-equivalence) | [gl_equiv_4ea9936d_20261223](../evidence/gl_equiv_4ea9936d_20261223) |
| v2 RTL against v4 RTL | equivalent under the conditions of [section 4](#4-equivalence-of-the-v2-and-v4-rtl); its controls caught | [equiv_rtl_v2v4_8c316b21_20261223](../evidence/equiv_rtl_v2v4_8c316b21_20261223) |
| SDF, the runs of the table (G1, G3 to G10, T2) | 63 of 63 counted verdicts pass (21 tests at three corners); six tests left out | [gl_sdf_rest_4ea9936d_20261224](../evidence/gl_sdf_rest_4ea9936d_20261224) |
| SDF, test/test.py at slow, typ, fast | 19 of 19 at each corner | [gl_sdf_test_4ea9936d_20261224](../evidence/gl_sdf_test_4ea9936d_20261224) |
| SDF, G2 tight hold, three corners | PASS | [gl_sdf_rest_4ea9936d_20261224](../evidence/gl_sdf_rest_4ea9936d_20261224) |
| G2 stimulus check | the added stimulus leaves its flip-flop still without delays and moves it at every SDF corner, as registered | [tight_extra_zd_4ea9936d_20261224](../evidence/tight_extra_zd_4ea9936d_20261224) |
| SDF, T1fix, three corners | PASS | [sdf_tap_4ea9936d_20261224](../evidence/sdf_tap_4ea9936d_20261224) |
| Tap rule model against the v4 delays | the model matches the v4 delays (this does not mean that the 1.0 ns limit is met) | [fw_tap_rule_4ea9936d_20261224](../evidence/fw_tap_rule_4ea9936d_20261224) |
| Formal, the eight scripts | seven end in PASS, core isolation bounded with its control PASS | [formal_src_8c316b21_20261223](../evidence/formal_src_8c316b21_20261223) |
| FPGA board, new functions and replay of the v2 rows | PASS; the expected values of the new functions were made without the RTL delay model ([before and after](#rules-changed-after-results-were-seen)) | [board_v4_8ead8296_20261223](../evidence/board_v4_8ead8296_20261223) |
| FPGA board, 8 hours | PASS, 52 cycles, no alarm | [board_soak_v4_8h_20261223](../evidence/board_soak_v4_8h_20261223) |
| Layout checks (STA, IR drop, DRC inside the macros, recovery and removal) | PASS | [physical_v4_9cae4381_20261223](../evidence/physical_v4_9cae4381_20261223) |
| FPGA board, the eight new-firmware rows | both runs PASS, VCCINT at most 4,875 mA, no alarm | [board_newfw_8ead8296_20261224](../evidence/board_newfw_8ead8296_20261224) |

**Known limits**, named in the registrations before the runs:
- slow corner, T2: the USB fine-edge error is 1.220 ns and 1.040 ns, above the test's 1.0 ns limit.
- `test_four_harts_wired_and` (G3) and two tests of `test_reset_sync` (G5) read an RTL name (`u_core`) and cannot run on the netlist. They are left out of the counts.

## Rules changed after results were seen

The rules of a registered run were written down before it started. This table lists every case that we know of in this repository where a judging rule, an expected value or a criterion was changed after a result had been seen: what it was before and what it was after. The result is always the one by the rule after the change; by the rule before it, some items had another result or none, and the folders in the last column keep those. The rows that begin with "Before the stamp" are changes made after development runs or rehearsals, before the registration was time-stamped.

| Item | Rule before | Rule after | Why it was changed | Result by the rule after | Where |
|---|---|---|---|---|---|
| Web server over a serial line with Linux and Chrome, when our script `slip_tun.py` may end (2026-12-27) | as soon as it is told to | after it has written down the last answer; the judge is unchanged; a second registration, with other seeds, stamped before its run | in one of 15 rows the script had ended before the last answer was recorded | second run PASS, 15 of 15 rows (the first: 14 of 15) | [board_web2_ec9efff6_20261227/README.md](../evidence/board_web2_ec9efff6_20261227/README.md) |
| USB full speed with a PC, KD240 board, when the script reads the new device's speed and driver (2026-12-28) | once, at a fixed time after the start | it waits up to 30 s for the new device, then reads; the judge is unchanged; a second registration, stamped before its run | in one of three rounds the device was not there yet at that time | second run PASS, 10 of 10 items (the first: 9 of 10) | [board_usb_kd240_f5010159_20261228/summary.md](../evidence/board_usb_kd240_f5010159_20261228/summary.md) |
| Ethernet with a PC, KD240 board, what runs on the board (2026-12-28; the amounts, seeds and judge are the same in all three registered runs) | first: link pulses off in the settings; the receive pin goes straight to the chip; the TCP program of the draw. Second: link pulses on, `rx_squelch.v` beside the chip, and a TCP program that sends at most 64 bytes again at a time | third: also, when a new connection comes while one is open, the program asks the old partner and does not refuse the new one; each time a new registration, stamped before its run | in the first the network card saw no link; in the second the program held a connection whose end it had missed and refused the next ones | third run AGREES, 10 of 10 phases (the second: 8 of 10, with 200 of 300 connections right in `tcp` and 22 of 50 in `loss`) | [board_kd240_tcp_8d3493e8_20261228/summary.md](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md) |
| Replay of the five faster protocols that did not exist, expected values and predictions of the controls (2026-12-27) | every pin as in the simulation, each input control within 4 clocks of its prediction, with the values of a first registration | the same rule. The expected values of eight rows are made with the rounding of the table that is played, and the predictions with the AND of both sides on a shared wire; a second registration, stamped before its run | the values of the first registration were rounded another way than the table that is played | PASS, 2 of 2 runs | [first registration](../evidence/board_fast_first_8ead8296_20261227/README.md), [second registration](../evidence/board_fast_second_8ead8296_20261227/README.md) |
| The same mutants, what counts as proven equal (2026-12-27) | one proof, that the changed chip and the chip behave the same at every pin | a second proof is needed as well: the inputs in the circuit that are left without a value reach no register, no memory and no pin | a count found 34 such bits, in the original too | all 56 have both proofs | [RULES_ADD5.md](../evidence/mutation_open252_8c316b21_20261227/RULES_ADD5.md) |
| The fifth mutation campaign, the 19 mutants that it had called equivalent (2026-12-27) | the formal check of the campaign says "equivalent" | a second tool says so too, which also compares the pins that are tied to a constant and does not take a delay line for a wire | a test written for other mutants told one of the 19 apart | 16 are equivalent, three are not: the adjusted score is 83.4 % (83.6 % by the rule before) | [mutation.md](mutation.md#equivalent-mutants-checked-again-fifth-campaign) |
| Whole-chip proofs for the mutants that the fifth campaign had left undecided, the controls (2026-12-27) | the proof tool must call none of its 56 controls equal | the same, and a control has to differ at a pin in a test that sees only the pins; 26 of the 56 were replaced by a written rule, stamped before the second round | one control, `project_000`, changes a register inside the chip and no pin | second round, from the start: none of the 56 called equal (two ended in an error of the tool), and all 35 proofs that rest on it came out equal | [mutation_open252_8c316b21_20261227/summary.md](../evidence/mutation_open252_8c316b21_20261227/summary.md#the-controls) |
| Eleven protocols against the hardware units of an STM32G474, the control with a wrong SMBus polynomial (2026-12-26) | the microcontroller and the chip refuse every code made with it | the judge finds from the seed which codes are right by chance: these have to be taken, all others refused; stamped for the run of eight hours, before it started | a code has 8 bits, so about one in 256 is right by chance; two of 40 messages of the chip were | all 77 rows meet it on the same data (76 of 77 meet the rule before) | [board_g474_units_c16c4d8b_20261226/summary.md](../evidence/board_g474_units_c16c4d8b_20261226/summary.md) |
| Mutant controls of the v4 netlist equivalence | the script catches each of the 14 copies that count (set on 2026-12-23 at 21:49) | a counterexample from reset found by any method counts (the replay rule, decided after the script's result) | the script gave no decision on two of the 14 | 14 of 14: 12 by the script, 2 by a replay | [gl_equiv_4ea9936d_20261223/README.md](../evidence/gl_equiv_4ea9936d_20261223/README.md); [section 5](#5-gate-level-sequential-equivalence) |
| USB output enable order at gate level with SDF (G6, G7, G8) | the first judging rule of `test_usb_fs.py`, `test_usb_pb_fw.py` | the rule and test files of ADD3, which count only under the conditions of the director's decision; ADD3 was stamped after its runs started, the rule and files before | the first rule judged when the output enables come, the new one judges what the bus shows: the first changes of D+ and D- in one answer | PASS, smallest margin 2.0 ps | [gl_sdf_rest_4ea9936d_20261224/README.md](../evidence/gl_sdf_rest_4ea9936d_20261224/README.md) |
| Regression r3, criterion 2 | a line that names the firmware file, in each run that is expected to load one | criterion 2' (ADD2 after 4 results, ADD3 after 13 ended runs) | 7 runs print no such line, and 10 print joined names | PASS under criteria 1, 2', 3 and 4; criterion 2 is not met in these 17 runs | [regression_r3_8c316b21_20261224/README.md](../evidence/regression_r3_8c316b21_20261224/README.md) |
| Third blind round, outcome by the tests of the round | the tests as each pick's model session wrote them | the same tests with three corrections of the test models, each decided by the model's session and cross-reviewed; no firmware was changed for them | the source, or the test's own contract, says otherwise in these three places | 8 of 8, three of them with the corrected model | [flexibility.md](flexibility.md#first-draw-round-3-in-the-records) |
| FPGA board v4, the registered new-function rows | expected values made with the RTL delay model | expected values made without that model (ADD1, stamped before the runs that count) | `dlyr.cal` is 153 in that model and 46 on the board | PASS, 2 of 2 runs | [board_v4_8ead8296_20261223/summary.md](../evidence/board_v4_8ead8296_20261223/summary.md) |
| Claims batch B, four rows | the values of docs/claims.md | the values the registration gave | docs/claims.md still had the values of v2 at that commit | 23 rows, 0 not as expected | [claims_B_8c316b21_20261224/README.md](../evidence/claims_B_8c316b21_20261224/README.md) line 5 |
| The other 20 formal scripts on v4 | `judge.py` on each whole script, default arguments | the same judge; the same copy with longer limits, another solver, or the induction split by property and by case, registered one by one (ADD1 to ADD11) | the default limits and solver were not enough for some of the scripts | 17 of 20 PASS as whole scripts; su, su_rxn and su_adv0 are proved in pieces, not as whole scripts | [formal_rest_8c316b21_20261224/README.md](../evidence/formal_rest_8c316b21_20261224/README.md), the results table |
| USB full speed on the board, earlier RTL (2026-11-27) | the ILA judge `ila_usbfs.py` as it was | the judge reads the SYNC from the first K; edited copies with a broken SYNC still fail it | the judge counted the J one clock before the first K into the SYNC | AGREES | [board_int9_s1m9u_20261127/README.md](../evidence/board_int9_s1m9u_20261127/README.md) |
| Privacy step of `tools/merge_precheck.sh` (the merge rehearsal of 2026-12-24) | every e-mail-shaped string counts, except the earlier listed file-name forms | the author address of the commits, exactly, is left out; other noreply addresses still count | that address is public as the author of the commits | PASS in the precheck of the merge commit | `tools/merge_precheck.sh` (comment beside the sed) |
| Eight hours on the v2 bits (2026-12-22) | the soak's judge, its retry and its monitor rule as first registered | a corrected judge, retry and monitor rule, changed between starts, each time-stamped (ADD1 to ADD4); the pass criterion not changed | the judge misread the line `C2_PADS PASS`, a pin read can come back without a value from the cable server, and the monitor took a bit being loaded for a fault | PASS, 55 cycles in the fifth start | [board_soak_v2_8h_20261222/README.md](../evidence/board_soak_v2_8h_20261222/README.md) |
| Input controls of the new-firmware run on the v2 bit (2026-12-23) | the first mismatch within 4 clocks of one fixed prediction | within 4 clocks of the prediction at the capture's own heartbeat phase; a retry when the cable server shows no target (ADD1, stamped before the runs that count) | the place of the first mismatch depends on the heartbeat phase | PASS, 2 of 2 runs | [board_newfw_278a2d1c_20261223/README.md](../evidence/board_newfw_278a2d1c_20261223/README.md) |
| Replay on the v2 bits, four rows (2026-12-22) | the judge script of that run | the same with the line-level step registered on 2026-12-17; the step and its rule unchanged | the script had left that step out | PASS for the four: a judgement of the same capture, not a new board run | [board_v2_b9921653_20261222/summary.md](../evidence/board_v2_b9921653_20261222/summary.md) |
| Launcher proof on the v4 RTL (2026-12-24) | a time limit of 900 s | a time limit of 7,200 s (ADD1, stamped before the second run) | the bounded check had reached step 20 of 24 at the limit, without a counterexample | PASS, the bounded check in 787 s | [formal_iso_pel_v4_20261224/README.md](../evidence/formal_iso_pel_v4_20261224/README.md) |
| The last full regression, eight runs that a PC shutdown cut off (2026-12-25) | judge (a): the first attempt of every run | judge (b): a run that was cut off is made again from the start (ADD1, stamped before the reruns) | a run that was cut off has no result | PASS by (b); the folder keeps the verdict of (a) beside it | [regression_r6_8c316b21_20261225/README.md](../evidence/regression_r6_8c316b21_20261225/README.md) |
| CAN with errors put in, the witness run (2026-12-10) | the judge's pattern for the KD240's bus-error counter takes digits only | the pattern also takes a minus sign | the counter was printed as a negative number | 0 of 28 steps differ in a supplementary judgement; the registered one gives no verdict | [board_witness_20261210/README.md](../evidence/board_witness_20261210/README.md) |
| TMP102, a read across the end of a conversion (2026-12-23; a test, not a registration) | the inputs 7FF0h and 0010h as the expected results | the inputs 7FF0h and 0008h, their results read once through the model first | 0010h in the input format reads 0020h | the firmware passes | [tmp102_midread_8c316b21_20261223/README.md](../evidence/tmp102_midread_8c316b21_20261223/README.md) |
| Controls of the CAN run with the Zynq's controller (2026-12-25) | the two controls, with a time limit on the board longer than the one on the PC | the same two controls alone, with limits of 5 s (ADD1, stamped before) | the chip repeats a frame that nobody acknowledges, so only a time limit ends the control | PASS | [board_ps_can_v2_27f8cb46_20261225/summary.md](../evidence/board_ps_can_v2_27f8cb46_20261225/summary.md) section 2 |
| Firmware tap rule with the v4 delays (2026-12-23) | none for v4 | the model has to agree with the three gate-level results: within 1.0 ns with fast and typical silicon, above it with slow | the condition was written when these three results were known | PASS, which says that the model fits the delays and not that the 1.0 ns limit holds | [fw_tap_rule_4ea9936d_20261224/README.md](../evidence/fw_tap_rule_4ea9936d_20261224/README.md) |
| Before the stamp: the host that hides its timing, the limit | 1.5 clocks, a value noted from the simulation | 2.5 clocks | a development run of 4,000 open settings: 4 above 1.5, none above 2 | `KA_JUDGE AGREES`; the largest distance in the registered run is 1.74 clocks | [PREREG_known_answer.md](../evidence/board_known_answer_c16c4d8b_20261225/registration/PREREG_known_answer.md) section 8.3 |
| Before the stamp: the same close to the host's clock edge, the late end | +4.0 clocks, the limit first named | +4.5 clocks | 260 development trials, the largest +3.66 | `KA_JUDGE AGREES`; 2 of 4,657 true seals came later than +4.0 (the largest 4.27), so the rule before would not have held | [board_known_answer_zone_c16c4d8b_20261225/summary.md](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md) line 20 |
| Before the stamp: the search on I2C, chip against host | all searches within 1 clock | all within 2 clocks and 99 of 100 within 1; the chip now searches before the host sweeps | set after two rehearsals, both within 1 clock | `I2C_WINDOW_JUDGE PASS`; more than 1 clock in 0 of 7,200, so the rule before would have held too | [board_i2c_window_27f8cb46_20261225/summary.md](../evidence/board_i2c_window_27f8cb46_20261225/summary.md) lines 16 and 51 |
| Before the stamp: the bit timing of a CAN controller | no frame left unsent; 99 of 100 searches within 2 ticks of a prediction from the registers | the frames the host put in equal those the chip counted; the ordinary acknowledge 40 ns later, so four constants one lower; the fraction of the bit time added to the prediction; 2.5 ticks, and a new condition, the mean of a setting within 1 tick; bit lengths at which the two clocks keep one phase left out | four rehearsals: the count of frames, a largest distance of 2.27 ticks, and one setting not found again | `CAN_SP_JUDGE PASS` on 72 settings that were not used before | [PREREG_can_sp.md](../evidence/board_can_sp_27f8cb46_20261225/registration/PREREG_can_sp.md) section 2, items 4 and 5 |
| Before the stamp: a device that sets its reply to its host; the program that waits for the clock, at 2.25 MHz | at least 1,000 of 2,000 reads wrong | this row is only reported; the same rule at 3.0 MHz stays | a development run: 523 | `TUNE_JUDGE PASS`; the row had 459 wrong reads in the registered run, so the rule before would not have held | [PREREG_selftune.md](../evidence/board_selftune_c16c4d8b_20261226/registration/PREREG_selftune.md), the point "What was changed because of them" |
| Before the stamp: HDQ over wires, the noise flag of the microcontroller's UART | no noise flag on a byte that was read | the flag is counted and not judged; what was read is judged as before | a simulation of both sides: the flag stood 2 to 8 times in each read, because a 0 of the chip ends where the UART takes its samples | `UNITS_JUDGE PASS`; the flag stood 5,115 and 5,525 times in the two rows, so the rule before would not have held; all 640 register pairs were right in each | [PREREG_lottery_g474.md](../evidence/board_g474_lottery_c16c4d8b_20261226/registration/PREREG_lottery_g474.md), the rule `hdq_<baud>_<x>` |
| Before the stamp: invented protocols on real wires, the controls | a row fails when the chip does not take a command of the computer beside it | an error of the computer's script does not fail a control; with the right program it still fails the row | a chip with a planted mistake may refuse commands, and the judge notices the mistake all the same | `INV_JUDGE PASS`; in one control, `ctl_dp_store`, the chip did not take 60 of the computer's commands, so the rule before would not have held | [PREREG_inv_wires.md](../evidence/board_invented_c16c4d8b_20261227/registration/PREREG_inv_wires.md), "What was measured before" |
| Before the stamp: UART receivers, the number of looks | the number counts when its 95 % interval holds exactly one whole number | it counts when it is within 0.25 of a whole number and the interval ends less than 0.5 to each side of it | simulated runs of a perfect receiver with 10 looks: no answer in 5 of 40 | `UM_JUDGE conv PASS`; 10 looks, between 9.96 and 9.99: the interval holds no whole number, so the rule before would have given no answer | [PREREG_uart_moment.md](../evidence/board_uart_moment_8c316b21_20261227/registration/PREREG_uart_moment.md), "Changed before the registration" |
| Before the stamp: the search on SWD, where the true moments come from | the chip's reply set to each place in turn, and the right answers of the probe counted | a timer of the probe's microcontroller makes the fall while the chip is silent, and ARM's code reads it | in the simulation of the plan the count had no clear end at 1000 kHz, and both sides of the comparison came from the chip | `FIND_JUDGE PASS`; the largest distance 59 ns, limit 66 ns | [notes](../evidence/board_dapfind_c16c4d8b_20261227/simulation/notes.txt) points 1 and 2 |

English summaries of five Korean registrations (what was registered, the criteria, what changed, the verdict) are in their folders: [regression r3](../evidence/regression_r3_8c316b21_20261224/registration/SUMMARY_en.md), [USB output enable rule](../evidence/gl_sdf_rest_4ea9936d_20261224/registration/SUMMARY_en.md), [netlist mutants](../evidence/gl_equiv_4ea9936d_20261223/mutants_4ea9936d/registration/SUMMARY_en.md), [board v4](../evidence/board_v4_8ead8296_20261223/registration/SUMMARY_en.md), [K3b on v2](../evidence/board_k3b_v2_504654b1_20261223/registration/SUMMARY_en.md). The stamped Korean originals are the record.

## Time stamps of the records

Git dates are set by whoever commits, so the times in this repository rest on OpenTimestamps proofs (`*.ots`), time stamps from an outside service: 338 proofs stamp <!-- num:ots_proofs -->301<!-- /num --> different files, the registrations, predictions and scripts of board runs, the held-out commitments, the freeze record and the record of the blind draw. Every proof was compared with its file. All were also followed to a Bitcoin block, last on the evening of 27 December, and the two of [examples/by_ear](../examples/by_ear/results/time_stamp/) on 1 January: all of them reached one ([evidence](../evidence/ots_verify_20261227/README.md)). For all files but three the stamped bytes are in this repository; those three no longer match their proofs, as the READMEs of their folders say: `evidence/board_k3b_v2_504654b1_20261223/registration/PREREG_k3b_v2_sub2.md` had the serial number of a debug probe removed, `evidence/gl_sdf_official_4ea9936d_20261225/registration/PREREG_sdf_official_v4.md` the account name and address of a remote PC, and `evidence/mutation_v4_042dc351_20261227/registration/PREREG_mut_v4_ADD2.md.txt` the account name of a remote PC.

A proof shows only that the file existed before the time of its block, and a block usually comes within about three hours of the request, so a run that started a few minutes after its registration cannot be shown by the proof to come after it. The blocks come before the two draws (2.9 days and 9.6 hours before) and before the blind board runs (4 to 7.4 hours before); for the full regressions and the 8-hour runs the block falls while the run was going; for the short board runs, such as the window search of 2026-12-24 (11:05 to 11:23, block at 12:40), it comes after them. The table of every main registered run with its block is in [evidence/ots_verify_20261227/README.md](../evidence/ots_verify_20261227/README.md).

Earlier, 66 proofs were checked on 2026-12-10 against the bytes of their files and against the Bitcoin blocks they reach ([evidence](../evidence/ots_verify_20261210)); five more are those of the blind draw: `heldout/commitment_v4.json.ots` (the draw from drand round 6723326, published 2026-12-13T03:00Z) and `heldout/freeze_record_v1.json.ots` (the frozen digest, the trees and the judges that draw is judged against) were sent to the calendars on 2026-12-10, and the upgraded copy of the latter, `heldout/freeze_record_v1.json.upgraded.ots`, reaches Bitcoin block 979513 at 2026-12-10T05:40:36Z ([evidence](../evidence/freeze_anchor_20261210)); `heldout/record.json.ots` (the draw's record) and `heldout/draw_v4/ASSIGN_blind3_20261214.md.ots` (which session wrote the model and which the firmware of each pick) were submitted on 2026-12-13T15:10Z. The last three belong to the v2 board runs of 2026-12-22 ([evidence](../evidence/board_v2_b9921653_20261222)). Each proof is checked without this repository's history (OpenTimestamps client, `pip install opentimestamps-client`).

```sh
ots --no-bitcoin verify -f heldout/commitment_v4.json heldout/commitment_v4.json.ots
ots --no-bitcoin verify -f heldout/freeze_record_v1.json heldout/freeze_record_v1.json.upgraded.ots
python3 tools/freeze_check.py manifest --rev rtl-freeze-v1 | grep ^digest   # a5124f78e8e19be0..., the frozen_digest of heldout/freeze_record_v1.json
# (the RTL frozen for the blind draw, src/ a5e5cff8; needs the history and its tag. src/ has changed since: on HEAD, src/ 8c316b21, the same command prints 5401ed944174a475...)
```

## Revisions

Names that other pages of `docs/` use for steps of the design before the submitted one; [revisions.md](revisions.md) has the later steps. The commits are those of the private repository (section 0).

| Name | What it is | Commits |
|---|---|---|
| 256-word design | Program memory of 256 words in flip-flops | before `f08b33c`; for example `72eb7f9` (the 8-hour board run of bit 1110d) and `2ef649a` (the board bit of 2026-11-05) |
| 512-word design, `mem512` | 512 x 16 program memory in an IHP SRAM macro, 96 more data bytes | RTL `f08b33c`; flow setup `7c40aac` (hardened, section 10); later firmware up to `82a842f` |
| `adv` | Per-hart pin registers, extended instructions, Ethernet soft reset | `ca48120` |
| `cap2` | Deep capture: 512 entries in a second SRAM macro, triggers, pre-trigger ring | RTL `a1b1b71`, branch tip `38618fc` |
| `int1` | The 512-word design with `adv` and `cap2` | merges `bcef401`, `6df5330`, `9ff59e6` |
| `usbfs` | USB full-speed line unit | RTL `f591b5b`, branch tip `0ec2d3e` |
| `int2` | `int1` with `usbfs` | merge `72daf64`; regression at `08ed440`; second mutation campaign at `156b801` |
| `int3` | `int2` with the pad timing rule and `waitp2`; hardened as `422ec10` (the one-core RTL) | `e857907`; hardened as `422ec10` (the one-core RTL), merged in `0ba7952` |
| `int3fix` | Test files and pages for the pad rule on lines that idle low; RTL and firmware as in `0a07d60` | up to `ccb3c2c` |
| `int4` | RMII and SpaceWire line units | RTL `f340c4b` |
| `int5`, `int5b` | Two cores of two harts, SRAM data memory, 1024-word programs, then the launcher fix, the reset synchronizer and the STATUS revision ([int5.md](../evidence/docs_record_20261211/int5.md)); "before the delay lines" | `int5` up to `e606e77`; `int5b`, `src/` of `698c6c5` |
| `int5d` | `int5b` with the delay lines of P0 to P3 ([dly.md](dly.md)) | `src/` of `687b030` for the runs; then `dbf86bc`, which moves two wire declarations of `src/project.v` in front of their first use (Icarus Verilog 13 refuses the earlier order) and changes no logic |
| `int5f` | `int5d` with 46 taps per line and the fine USB edges; hardened as run H5 | `9f0336f`, `fd6911b`; hardened at `14cdf53` |
| `int6` | `int5f` with the SRAM self test, the debug unit, the tick generators and instruction additions; `333edc3a` adds an area reduction and a shift unit, v1 the Protocol Blocks in place of the line units, v2 two pin functions | merges `60d440a`, `0bf66c8`, `baecb0b`, `0346f7f`; fixes `14e8b4b`; `012c611`; panel fixes `9566b2e` to `d0e2559`; `src/` last changed in `87f8937` |

FPGA bits are named by the date of the build (month and day) and a letter: 1110c and 1110d are the 256-word design, 1110e the 512-word design. The bit of `int3` is named by its MD5, `ec1fa2bd`.

<a id="11-what-is-not-verified"></a>
## 11. Scope of the checks

What each check covers, and under which conditions.

- **RTL simulation** covers the pins at zero delay against models. The models' independence is graded module by module in [evidence_grades.md](evidence_grades.md), counted on 2026-11-13 on an earlier test tree: of 122 modules, one (`test_thirdparty`) has judges the author did not write for the bulk of its tests, 81 compare cited numbers and 40 do not. Gaps found are in [test_gaps.md](test_gaps.md).
- **Feature pairs.** No list of all pairs of features was made. [errata.md](errata.md) lists the known defects of the circuit, with their tests.
- **Formal proofs** cover the properties written in `formal/`, with the bounds of [section 3](#3-formal-proofs). Core isolation by script is bounded; the unbounded result is the proof of all four harts.
- **Gate-level equivalence** holds after reset, with the SRAM macros cut out, so any content and any read data are covered. The macros' own behaviour is not.
- **SDF simulation** covers `test/test.py` and 21 tests of six other modules on the final netlist, in three corners at 50 MHz. The other modules were not run at gate level. Setup, hold, width and recovery checks are not evaluated; static timing judges them.
- **SRAM in simulation and FPGA.** The zero-delay runs use the PDK functional model; the SDF runs its timed model (one clock-to-output value for the 16 bits); the FPGA a block RAM.
- **SRAM macro.** The IHP PDK provides the same macro for sg13cmos5l (a link to the sg13g2 SRAM library); the Tiny Tapeout memory page (tinytapeout.com/specs/memory) reports a 1024x8 macro taped out and tested, not this 512x16 on CMOS5L. The macro is a black box in LVS.
- **Input and output delays** are the flow's defaults (4 ns in and out, 0.25 ns uncertainty, 5 % derate), not derived from the Tiny Tapeout multiplexer. For the half-cycle outputs the duty and the skew inside the TD+/TD- and D+/D- pairs are not measured on the final layout.
- **Clock duty.** The Ethernet and USB full-speed modes use the falling clock edge and assume a high time of 45 to 55 %; measured in RTL simulation at 40 to 60 % ([reset_clock.md](reset_clock.md)). Not simulated with SDF. The organisers' measurement of the demonstration board's clock gives 50 %; we have not measured it.
- **Reset release** passes through a synchronizer; the final layout meets recovery and removal in the three corners ([reset_clock.md](reset_clock.md#branch-int5b-with-the-reset-synchronizer)).
- **Power and IR drop** are the flow's static analysis, typical corner: 27.6 mW in all, worst drop 1.43 mV on VPWR and 1.04 mV on VGND (`evidence/physical_v4_9cae4381_20261223/irdrop.rpt`). It is vectorless, covers the block's own power grid, and leaves out the Tiny Tapeout power switch in front of it, whose on-resistance and current rating are not known here. The average current is 27.6 mW / 1.20 V = 23.0 mA (calculated); the peak current is not estimated.
- **Magic DRC** reports 426,605 boxes and no illegal overlap on the final layout; every box lies inside the placement box of a macro, and these are waived. The sign-off DRC is the precheck's KLayout deck. The antenna and density decks of KLayout are not run; the OpenROAD antenna check reports 0.
- **Real devices.** The FPGA runs cover what [section 9](#9-fpga-boards) and [board/README.md](board/README.md) name. With the submitted RTL there was no run with a PS/2 keyboard, a WS2812B LED, a DS18B20, an RMII PHY or a SpaceWire device.
- **Linux drivers and vendor IP.** The Linux-host board runs and the vendor IP co-simulation are on earlier versions (sections 8 and 9).
- **CAN FD data phase** is not implemented: design and tick budget only ([canfd.md](canfd.md)).
