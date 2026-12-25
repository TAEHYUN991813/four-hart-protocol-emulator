![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/test.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/docs.yaml/badge.svg?branch=submission)

# Four-Hart Protocol Emulator

**A chip that runs bus protocols as firmware. On SPI, I2C and CAN it can also find out when the other side reads.** \
An ASIC design for [Tiny Tapeout](https://tinytapeout.com), entered in the Jane Street Protocol Emulator ASIC Competition. It runs in an FPGA today; no silicon has been made. Four small processors, called harts (hardware threads), set or read eight pins every 40 ns, and a separate unit, the edge launcher, can place a change on any 20 ns step. A protocol is a program that is loaded into the chip, and no part of the circuit is made for one protocol: the same circuit has run UART, SPI, I2C, CAN, USB, SWD, 10BASE-T and more.

![Four replies of the chip under the host's clock, each changing at another moment. The host reads bit 1 and then bit 2. A reply that changes between the two reads is read right; one that changes before the first or after the second is read wrong.](docs/fig/fig00_claim.png)

In the place of an SPI device, the chip sends its reply a little earlier or later each time, and a small program on the host sends back what it read. The host reads a bit right only if the chip switches to that bit in time: after the read of the bit before it, and before the read of the bit itself. So the earliest and the latest switch that work show when the host reads, and how long one bit lasts. The read happens inside the host, where a logic analyser on the wires cannot see it.

## The host hid its timing, and the chip found it

![Left: 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run of 10,000 trials 99.8 % of the answers are within 20 ns, one step of the chip. In the second run of 5,000 trials, close to the rise of the host's clock and with the length of the bit known, 99.4 % are.](docs/fig/fig_known_answer.png)

The host was an STM32G474 microcontroller with our own firmware, which can read at any moment of its clock. Before each trial it drew two secret numbers at random, the length of one bit and the moment of its read, and printed their SHA-256 as a seal. The length can also be measured on the clock wire; the moment of the read shows on no wire. The seal also covers 96 random bits, so nobody can find the numbers by trying them all. The chip searched and gave the earliest and the latest switch that work. A PC turned them into nanoseconds and wrote them down, and only then did the host open the seal.

- **10,000 trials, 6,738 different pairs of numbers.** The answer for the moment of the read was off by 6 ns on average and 29 ns at worst; one step of the chip is 20 ns. Two fixed delays, 12 and 119 ns, which the wires, the pins and the input of the host add, had been taken from 64 trials with known numbers. So the test shows that the answer follows the read one for one; it does not measure these delays.
- **Can the comparison fail?** A trial passes when both ends lie within 50 ns of where the sealed numbers put them. In 612 of the trials the host sealed false numbers on purpose, with a moment at least 167 ns off. All 612 failed, and the other 9,388 passed.
- **5,000 more trials with the read close to the rise of the host's clock, where an ordinary SPI host reads.** The first run had left these moments out: there the rise disturbs the data wire of our setup, and the answer from the latest switch comes up to 85 ns late. From the earliest switch and the known length of the bit, the answer was off by 6 ns on average and 31 ns at worst. In this run the late end was allowed 90 ns, a limit set from trial runs before the time stamp; with the 80 ns that we had named first, 2 of the 4,657 true trials would have failed.
- **In all 15,000 trials** the chip's list of the positions that work was the same as the host's.

The rules were time-stamped before each run, and the logs hold every trial ([first run](evidence/board_known_answer_c16c4d8b_20261225/summary.md), [second run](evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)). [One command each](docs/claims.md#board-records-claims-4-9-and-11) opens all the seals again and counts the trials.

**Try it in your browser:** download [docs/demo/index.html](docs/demo/index.html) and open it. You hide the two numbers; the chip, translated from its Verilog to JavaScript, finds them in a few seconds. This is a recording of one search:

![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](docs/demo/search.gif)

## What the designer of a device gets

A data sheet gives limits for every part and temperature. The chip gives the range of the host on the bench, with its settings and its wires. With the microcontroller's own SPI unit as the host, at 1.125 MHz, one bit lasts 44.4 steps of 20 ns. The reply may switch at 40 of them, from 24 steps before the fall of the clock to 15 after it; at the others the host reads a wrong bit. A script on a PC had found the same two ends before ([evidence](evidence/board_k3b_v4_c16c4d8b_20261224), [picture](docs/overview.md#8-measuring-the-other-side)). In eight hours of repeats, at this clock and at half of it, the chip made 47,063 searches, and both ends were never more than one step from what the host itself had measured. In 459 more searches the host returned a wrong bit on purpose, and the chip noticed each one ([evidence](evidence/board_k3b_v4_repeat_c16c4d8b_20261225/summary.md)). On the board the search has run at host clocks up to 1.1 MHz; in simulation the same program works up to 1.4 MHz, and our fastest one up to 3.5 MHz.

An ordinary device switches its reply after the clock's fall. This chip predicts the next fall, so it can also switch before it; a program that only counts clocks from the fall before can do that too, but it is more than twice as long ([comparison](docs/overview.md#with-and-without-the-launcher)). Testers that sweep a signal to find a receiver's margin are known, and so are chips that scan their own timing; here a device does it to its host, on the working bus ([related work](docs/novelty.md#related-work)). Another entry to this competition finds when a controller reads from the side of the device, in simulation with both on one chip; here the host is an outside chip on real wires, and the reply can also come before the clock's edge.

## Three buses, and controllers that are not ours

The STM32 above ran our firmware. The chip has also met the hard SPI, I2C and CAN controllers of the Zynq device that holds the FPGA, each run by its vendor's driver as it is. No wire leaves the device in these runs.

| Bus | What the chip moves | What the program on the other side does | What came out |
|---|---|---|---|
| SPI | its reply | sends back what it read | the same two ends that a sweep by the controller had found, within one step of 20 ns, at two clock speeds ([evidence](evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| I2C | its reply | sends back what it read | 7,200 searches at 72 speeds from 101 to 379 kHz, all within one step of the controller's own sweep ([picture](docs/board/README.md#the-same-search-on-i2c), [evidence](evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| CAN | the acknowledge, the one bit that every receiver sends | nothing for the chip: it only sends frames. A controller that misses the acknowledge sends its frame again, and this tells the chip enough | 7,200 searches at 72 settings from 103 to 335 kbit/s. The moment of the read came out within 56 ns of the set one each time; two fixed corrections had been measured before, at other settings. The means also gave back all four timing values in the controller's registers, at all 72 settings ([picture](docs/board/README.md#on-can-the-other-side-needs-no-program), [evidence](evidence/board_can_sp_27f8cb46_20261225/summary.md)) |

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the moment that the chip found against the one set in the controller, from 1.6 to 8 microseconds, all on the line of equal values.](docs/board/fig_can_ack_en.png)

The speeds and settings of the I2C and CAN runs had not been tried before, and their plans, predictions and judges were time-stamped first.

## What stands behind the submitted design

| Question | Answer | Where |
|---|---|---|
| What does it run? | <!-- num:docs_protocol_pages -->99<!-- /num --> protocol pages, each with its firmware and tests (CAN FD is a design only): all the protocols that the brief names (UART, SPI, I2C, USB, Ethernet, JTAG, SWD, PS/2, CAN) and others, from SpaceWire to Morse code. In simulation SPI reaches 25 MHz, USB 12 Mb/s and Ethernet 10 Mb/s | [protocols](docs/protocols.md) |
| Why not the PIO of an RP2040? | For finding a host's limits it may do: we tried no PIO, but on this chip a program that only counts clocks did it as well as the edge launcher, at the speeds of our board tests ([evidence](evidence/board_launcher_compare_c16c4d8b_20261225/summary.md)). The launcher makes that program shorter: 274 words instead of 751. Bit stuffing, line codes and CRCs run here in hardware that firmware sets up. PIO has a faster clock, eight state machines and DMA | [FAQ](docs/faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru) |
| Is it really only firmware? | Twice we froze the circuit, and then a public source of random numbers (drand) picked protocols from our list of <!-- num:heldout_candidates -->28<!-- /num -->, 14 in all. All 14 run in simulation without a change to the circuit, and their tests also pass on the submitted version, a later one. Seven of the 14 failed at first: three because of errors in our test models, four because of errors in the firmware | [flexibility](docs/flexibility.md) |
| Does it pass its tests? | <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs with <!-- num:sub_reg_tests -->1473<!-- /num --> tests: none fail, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped for stated reasons; eight runs cut off by a PC shutdown and run again | [evidence](evidence/regression_r6_8c316b21_20261225) |
| Would the tests notice a mistake? | We put in <!-- num:sub_controls_caught -->477<!-- /num --> errors, one at a time, into copies of the circuit, the firmware and the test settings. The test named for each error failed every time. In the second draw, where the tests were fixed before the firmware was written, they caught 30 of 46 planted errors; tests that came with the firmware caught the other 16 ([list](heldout/planted_bugs_r4.md)) | [evidence](evidence/controls_e80d7aa8_20261225) |
| Does it run in hardware? | The inputs of 130 simulated tests were played into the circuit in an FPGA. For 94 of them an outside decoder, sigrok, read from the recorded outputs what the test expects. The other 36 have no such decoder; their outputs were compared with the simulation sample by sample, and no edge was more than one clock off | [evidence](evidence/board_v4_8ead8296_20261223/summary.md) |
| What is proved? | Whatever one hart runs, it cannot change what another one does, or when, except through what they share, such as the pins and a common memory ([the list](docs/architecture.md#what-the-harts-share)). This holds for every program and for any length of time. None of the eight protocol pins is driven until a program is started. The netlist of the final layout behaves like the source. We planted errors to test the proofs. The first proof caught all <!-- num:nonint_controls -->63<!-- /num --> of its own, and seven other scripts all <!-- num:sub_formal_planted -->77<!-- /num --> of theirs. The netlist proof caught 12 of 14; inputs that show the other two were found in another way, and the rule that counts them came after that result | [verification](docs/verification.md) |
| Does it fit? | 8x4 Tiny Tapeout tiles at 50 MHz, 81 % of the area filled. Timing in three corners, the precheck and the gate-level test pass on our machine, and again in the official GitHub action on a public copy of this source ([evidence](evidence/official_ci_v4_51475500121)). Its newer LibreLane routed the same netlist differently, and only its viewer job failed (GitHub Pages is off). The action's run on the final commit is still to come | [evidence](evidence/layout_v4_local_9cae4381_20261223) |
| Were plans written before the runs? | Yes: <!-- num:ots_proofs -->224<!-- /num --> files carry an OpenTimestamps proof, a time stamp from an outside service: the plans, the predictions and the scripts. The outside date comes up to a few hours after the stamp, so for runs of a few minutes the order rests on our own logs | [verification](docs/verification.md#time-stamps-of-the-records) |

Unless a row says otherwise, the results in this table are for the submitted source, `src/` with the git tree `8c316b21`. The names of the evidence folders use other hashes too ([which is which](docs/revisions.md#the-submitted-design)).

## Real devices

![The chip in an FPGA board, wired to an STM32 over SWD and SPI, to a PC over USB, to a KD240 board over CAN and to a PC network card over Ethernet](docs/board/wiring.png)

Earlier versions of the circuit met all the devices of the picture: a PC found the chip as a USB device, a KD240 board exchanged CAN frames with it, a PC network card received its 10BASE-T frames, and the chip read an STM32 over SWD and SPI ([setups and screens](docs/board/README.md)). \
The submitted version has met the STM32G474 of the measurement above and the [three controllers](#three-buses-and-controllers-that-are-not-ours) inside the Zynq device. It also exchanged [80 frames](evidence/board_ps_can_v2_27f8cb46_20261225/summary.md) with the CAN controller without an error, and served the I2C controller as a [256-byte EEPROM](evidence/board_ps_i2c_v2_add1_27f8cb46_20261225/summary.md) at 100 and 400 kHz. Its other protocols ran in simulation, and about two thirds of them also in the FPGA tests of the table.

## Not done, and what failed

- No silicon yet: every hardware result comes from an FPGA.
- An 8-hour board run of an earlier version stopped after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes: a read of an STM32F446 over SWD failed, and we have not found the cause. The submitted version passed an 8-hour run of six tests in a loop, but with no outside device connected.
- USB with the submitted version failed on our board: a PC noticed the chip as a new device, and the chip did not answer ([record](evidence/board_usb_reenum_c16c4d8b_20261225/summary.md)). The likely cause is a damaged part of the FPGA board that one USB wire passes through; we have not confirmed it yet.
- One gate-level test does not meet our own limit: in the slowest corner a USB edge, placed by the delay lines, lands 1.22 ns from its ideal time, and our limit is 1.0 ns. USB allows 3.5 ns.
- Our first prediction of the STM32G474's range, made from another wiring, was wrong by 2 to 6 steps at its ends.
- [Every known limit](docs/overview.md#12-limits-and-known-issues)

## How it is built

![Block diagram. A host loads programs over SPI into two cores of two harts each; the harts and four helper blocks set or read the eight pins](docs/fig/fig01_overview.png)

The host in this picture is the computer that loads the programs; in the test above, the host is the other side of the bus. Harts act every 40 ns. The edge launcher learns the period of a clock on a pin and makes a change at the predicted edge, or a chosen number of 20 ns steps before or after it. Delay lines move a change in steps of about 1 ns. The Protocol Blocks shift, stuff and check bits by rules that firmware sets.

Process IHP sg13cmos5l, 8x4 tiles, 50 MHz, top module `tt_um_taehyun9999_protocol_emulator`. \
More: [what the chip is and its facts](docs/submission.md#what-the-chip-is), [what is new](docs/novelty.md#in-short), [which revision is submitted](docs/revisions.md#the-submitted-design), [the full description](docs/overview.md).

## Try it

```sh
# Ubuntu 22.04 (Icarus Verilog 11.0) or 24.04 (12.0)
sudo apt-get install -y git make python3 python3-pip python3-venv iverilog
python3 -m venv ~/pe-venv
. ~/pe-venv/bin/activate
pip install -r test/requirements.txt

# assemble a firmware, run the chip's main test, run one module of the regression
python3 tools/peasm.py firmware/uart.pe -o /tmp/uart.hex
(cd test && make -B)   # the chip's main test, 19 tests
python3 tools/ci_shards.py run test_su

# compare the numbers that have an entry in docs/ledger.yaml with their raw files, and check the hash of every evidence file
python3 tools/ledger_check.py check && python3 tools/evidence_check.py check
```

The gate-level test, the proofs and their commands: [verification](docs/verification.md). The first line of each source file is in Korean and says what the file is for; the comments below it are in English.

## Docs

- [docs/README.md](docs/README.md): every page, grouped (start, design, evidence, hardware, flexibility and AI use).
- [docs/overview.md](docs/overview.md): the full description, thirteen sections.
- [docs/submission.md](docs/submission.md): one page for judges, claims, evidence and commands.
- [docs/protocols.md](docs/protocols.md): every protocol with its firmware, tests, board runs and limits.
- [docs/first_protocol/README.md](docs/first_protocol/README.md): adding a protocol yourself, step by step, with a worked example (a 74HC595 shift register: firmware, model, test, a planted bug); `docs/first_protocol/check.sh` runs it.
- [docs/ai-use.md](docs/ai-use.md): how AI tools were used, as far as the repository shows it.
- [docs/verification.md](docs/verification.md), [docs/revisions.md](docs/revisions.md), [evidence/README.md](evidence/README.md): claims and evidence, which RTL each result is from, what each evidence folder holds.

## License

The repository is under the Apache License 2.0 (the file `LICENSE`). \
Third-party files and their licenses are listed in [`THIRD_PARTY.md`](THIRD_PARTY.md). \
What was changed for publication (local paths, host names, the AMD files) is in [`REDACTIONS.md`](REDACTIONS.md).

