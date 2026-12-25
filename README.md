![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/test.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/docs.yaml/badge.svg?branch=submission)

# Four-Hart Protocol Emulator

**A chip that runs bus protocols as firmware. On SPI, I2C and CAN it can also find out when the other side reads.** \
An ASIC design for [Tiny Tapeout](https://tinytapeout.com), entered in the Jane Street Protocol Emulator ASIC Competition. It runs in an FPGA today; no silicon has been made.

**[Project page](https://taehyun991813.github.io/four-hart-protocol-emulator/)** | **[Video, two minutes](https://taehyun991813.github.io/four-hart-protocol-emulator/#video)** | **[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** | **[Change its program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)**

- **What it is.** Four small processors, called harts (hardware threads), set or read eight pins every 40 ns. A protocol is a program loaded into the chip; no part of the circuit is made for one protocol. In simulation the same circuit runs all nine protocols that the brief names, from UART to USB and 10BASE-T Ethernet, and 14 more that a public lottery picked from our own list, with the circuit frozen before each draw. Earlier versions also met [real devices](#real-devices).
- **What is special.** The chip can find the moment at which the other side reads a bit. That moment sets the timing margin of a real link, and it happens inside the other chip, where a probe on the wires cannot see it. The other side only has to send back what it read; on CAN not even that.
- **What was shown.** On an FPGA board an STM32 host, running our firmware, hid that moment in a sealed record 10,000 times. The chip's answer was off by 6 ns on average and 29 ns at worst. That run left out reads close to the rise of the host's clock; [5,000 more trials](#the-host-hid-its-timing-and-the-chip-found-it) looked there. The same search worked against the SPI, I2C and CAN controllers built into the Zynq chip (AMD) that holds the FPGA, run by AMD's own drivers.

![Four replies of the chip under the host's clock, each changing at another moment. The host reads bit 1 and then bit 2. A reply that changes between the two reads is read right; one that changes before the first or after the second is read wrong.](docs/fig/fig00_claim.png)

**How the search works.** The chip takes the place of a device and sends its reply a little earlier or later each time, in steps of 20 ns, one clock of the chip at 50 MHz. The other side must tell it what was read: a small program on the host sends the bits back, or, on CAN, the controller sends a frame again when it has missed the acknowledge. A bit is read right only if the chip switches to it after the host has read the bit before, and before the host reads this one. So the switch moments that work form a window. It ends where the host reads this bit, and it begins one bit earlier, where the host read the bit before. The wires, the pins and the host's input add a fixed delay to each end, which makes the window a few steps shorter than the bit; the delays are measured once, beforehand.

## The host hid its timing, and the chip found it

![Left: 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run of 10,000 trials 99.8 % of the answers are within 20 ns, one step of the chip. In the second run of 5,000 trials, close to the rise of the host's clock and with the length of the bit known, 99.4 % are.](docs/fig/fig_known_answer.png)

The host was an STM32G474 microcontroller with our own firmware, which can read at any moment of its clock. Before each trial it drew two secret numbers, the length of one bit and the moment of its read, and printed their SHA-256 hash with 96 random bits as a seal: the numbers stay hidden and cannot be changed afterwards. The length can also be measured on the clock wire; the moment of the read shows on no wire. The chip searched, a PC wrote down its two ends in nanoseconds, and only then did the host open the seal.

- **10,000 trials, 6,738 different pairs of numbers.** The answer for the moment of the read was off by 6 ns on average and 29 ns at worst; one step of the chip is 20 ns. The two fixed delays, 12 and 119 ns in this setup, came from 64 trials with known numbers. So the test shows that the answer follows the read; it does not measure the delays themselves ([the answer without them](docs/faq.md#12-how-good-is-the-answer-without-the-64-trials-with-known-settings)).
- **Can the comparison fail?** A trial passes when both ends lie within 50 ns of where the sealed numbers put them. In 612 of the trials the host sealed false numbers on purpose, at least 167 ns off. All 612 failed, and the other 9,388 passed.
- **5,000 more trials with the read close to the rise of the host's clock,** where an ordinary SPI host reads and where the first run had not looked. There the answer from the latest switch comes up to 85 ns late; we think that the rising clock lifts the data wire. From the earliest switch and the known length of the bit, the answer was off by 6 ns on average and 31 ns at worst. The limit for the late end was 90 ns, set from trial runs before the time stamp; with the 80 ns named first, 2 of the 4,657 true trials would have failed.
- **In all 15,000 trials** the chip's list of the positions that work was the same as the host's.

The rules were time-stamped before each run, and the logs hold every trial ([first run](evidence/board_known_answer_c16c4d8b_20261225/summary.md), [second run](evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)). [One command each](docs/claims.md#board-records-claims-4-9-and-11) opens all the seals again and counts the trials.

**[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** (or download [docs/demo/index.html](docs/demo/index.html) and open it). You hide the two numbers; the chip, translated from its Verilog to JavaScript, finds them, usually in less than a minute. This is a recording of one search:

![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](docs/demo/search.gif)

## Three buses, and controllers that are not ours

The STM32 above ran our firmware. The chip has also met the hard SPI, I2C and CAN controllers built into the Zynq chip that holds the FPGA, each run by AMD's driver as it is: their timing logic is not ours. No wire leaves the device in these runs.

| Bus | What the chip moves | What the program on the other side does | What came out |
|---|---|---|---|
| SPI | its reply | sends back what it read | the same two ends that a sweep by the controller had found, within one step of 20 ns, at two clock speeds ([evidence](evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| I2C | its reply | sends back what it read | 7,200 searches at 72 speeds from 101 to 379 kHz. The early end, which tells when the controller reads, was each time within one step of the controller's own sweep. The late end was the same at the seven fastest speeds; at the others it is out of the chip's reach, and the chip said so ([picture](docs/board/README.md#the-same-search-on-i2c), [evidence](evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| CAN | the acknowledge, the one bit that every receiver sends, in steps of 40 ns | nothing for the chip: a controller that misses the acknowledge sends its frame again, and that tells the chip enough | 7,200 searches at 72 settings from 103 to 335 kbit/s. Told only the length of a bit, the chip found the moment of the read within 56 ns of the one set in the controller each time, after two fixed corrections measured before at other settings. From the means of the 100 searches at a setting, all four timing values in the controller's registers came out right at every setting; a single search gave them in 7,062 of 7,200 cases ([picture](docs/board/README.md#on-can-the-other-side-needs-no-program), [evidence](evidence/board_can_sp_27f8cb46_20261225/summary.md)) |

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the moment that the chip found against the one set in the controller, from 1.6 to 8 microseconds, all on the line of equal values.](docs/board/fig_can_ack_en.png)

The speeds and settings of the I2C and CAN runs had not been tried before, and their plans, predictions and judges were time-stamped first.

**The same over real wires.** The I2C controller of an STM32G474 microcontroller, run by our own program, has another window: it takes no change of the data line while the clock is high, except in the last 0.26 to 0.28 us before the clock falls. The same firmware found that window too, at 72 speeds from 115 to 355 kHz. In 2,863 of 2,880 searches its ends were within one step of the host's own sweep, and in the other 17 within two; the late end is within the chip's reach at 36 of the speeds. This plan was time-stamped before the run as well ([picture](docs/board/README.md#another-i2c-host-over-real-wires), [evidence](evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)).

## What the designer of a device gets

A data sheet gives limits for every part and temperature. The chip gives the window of the host on the bench, with its settings and its wires.

- **An example.** The host is the microcontroller's own SPI unit at 1.125 MHz, where one bit lasts 44.4 steps of 20 ns. The reply may switch at 40 of them, from 24 steps before the fall of the clock to 15 after it; at the other 4, around the moment of the read, the host gets a wrong bit. A script on a PC had found the same ends ([evidence](evidence/board_k3b_v4_c16c4d8b_20261224), [picture](docs/overview.md#8-measuring-the-other-side)).
- **Eight hours of repeats,** at this clock and at half of it. In 47,063 searches both ends were never more than one step from what the host itself had measured. In 459 more searches the host returned a wrong bit on purpose, and the chip noticed each one ([evidence](evidence/board_k3b_v4_repeat_c16c4d8b_20261225/summary.md)).
- **How fast.** On the board the search has run at host clocks up to 1.1 MHz. In simulation the same program works up to 1.4 MHz, and our fastest one up to 3.5 MHz ([speeds](evidence/sim_without_launcher_20261225/README.md#shorter-bits)).

An ordinary device switches its reply after the clock's fall. This chip predicts the next fall, so it can also switch before it ([comparison](docs/overview.md#with-and-without-the-launcher)). Testers that sweep a receiver's margin and chips that scan their own timing are known; here a device does it to its host, on the working bus ([related work](docs/novelty.md#related-work)). Another entry to this competition (`jlsviper/fipe`) finds when a controller reads from the side of the device, in simulation with both on one chip; here the host is an outside chip on real wires, and the reply can also come before the clock's edge ([the measuring idea](docs/novelty.md#the-measuring-idea)).

## How it is built

![Three numbered steps from left to right. 1: a host, a PC or a microcontroller, loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per step. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](docs/fig/chip1_flow.png)

A protocol is a program. Here the host is the computer that loads it; in the tests above, it is the other side of the bus. Each helper saves instructions, or does what one instruction every 40 ns cannot:

| Helper | What it adds |
|---|---|
| Protocol Block | shifts, stuffs, codes and checks bits by rules that firmware sets. In simulation it runs USB at 12 Mb/s, 10BASE-T Ethernet, and SPI at 25 MHz, where a hart alone reaches 3.125 MHz |
| Edge launcher | changes a pin before the next clock edge of the other side. With it the search above takes 274 instructions on one hart; without it, 751 on two |
| Delay lines | move a change on four of the pins in steps of about 1 ns instead of 20 ns |
| Capture memory | records up to 512 changes of the pins and the time between them, like a small logic analyser |

**A program and its pins**

```asm
        high TX             ; the line rests high
tx:     rxb r0              ; wait for a byte from the computer
        tset BIT            ; from here on, count bit times of 2 us
        low TX              ; the start bit
        ldi r1, 8
txbit:  twait               ; wait for the end of this bit time
        shout.lsb r0, TX    ; put the next bit on the pin, lowest first
        djnz r1, txbit      ; eight times
        twait
        high TX             ; the stop bit
        twait
        jmp tx
```

![Two UART lines, recorded on the FPGA. The other side sends the letter K on P1. In the same time the chip sends the letter H on P0. Each byte has a start bit, eight data bits with the lowest first, and a stop bit. One bit lasts 2 microseconds.](docs/fig/wave_uart.png)

**[Change this program in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)**: the page runs it in the chip, translated from its Verilog, and shows the wires and what the other side reads.

This is the sending half of [`firmware/uart.pe`](firmware/uart.pe), the smallest UART, with comments added. Each line is one 16-bit instruction and takes one step of 40 ns. `twait` ends at an exact moment, however many instructions came before it, so all bits have the same length to the clock. A second hart runs the receiving half at the same time. Below the program are its pins, recorded on the FPGA. The same picture for [SPI](docs/spi.md), [I2C](docs/i2c.md), [CAN](docs/can.md), [JTAG](docs/jtag.md), [SWD](docs/swd.md) and [PS/2](docs/ps2.md), and from simulation for [USB](docs/usb_fs.md) and [10BASE-T](docs/ethernet_pb.md).

**The whole chip**

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](docs/fig/chip0_full.png)

Every hart reaches all eight pins, and where two of them drive the same pin, a 0 wins, as on an open-drain bus. Each hart has its own turn every 40 ns, so a program that works alone keeps its timing beside others; only [what they share](docs/architecture.md#what-the-harts-share), such as pins and memory, can join them. That is proved for every program. The two Protocol Blocks hold almost half of the flip-flops.

**The edge launcher**

![Top, six steps in a row: the other side's clock, measure its period, predict the next edge, add an offset in steps of 20 ns, change the pin, the other side reads. A hart arms the change. Below, the same in time: the clock with one measured period, the next edge predicted one period later, and three replies that change three steps before that edge, on it, and three steps after it.](docs/fig/chip3_launcher.png)

It learns the period of a clock on a pin, predicts the next edge, and changes the reply on that edge or a chosen number of 20 ns steps before or after it.

**On the die**

![The final layout, 1.72 mm by 0.71 mm: five memories along the lower edge, and above and between them every flip-flop in the color of its block. The edge launcher, near the upper edge, is small.](docs/fig/fig17_die.png)

*The final layout. One colored mark is one flip-flop (one stored bit), drawn where the tools placed it, in the color of its block. The edge launcher, which times the reply in the searches on SPI and I2C, takes 106 of the 5,081 flip-flops.*

Process IHP sg13cmos5l, 8x4 tiles, 50 MHz, top module `tt_um_taehyun9999_protocol_emulator`. \
More: [what the chip is and its facts](docs/submission.md#what-the-chip-is), [what is new](docs/novelty.md#in-short), [which revision is submitted](docs/revisions.md#the-submitted-design), [the full description](docs/overview.md).

## What stands behind the submitted design

| Question | Answer | Where |
|---|---|---|
| What does it run? | <!-- num:docs_protocol_pages -->99<!-- /num --> protocol pages, and all but one (CAN FD) have firmware and tests: the nine protocols of the brief (UART, SPI, I2C, USB, Ethernet, JTAG, SWD, PS/2, CAN) and others, from SpaceWire to Morse code | [protocols](docs/protocols.md) |
| Why not the PIO of an RP2040? | Bit stuffing, line codes and CRCs run here in hardware that firmware sets up. A PIO has a faster clock, eight state machines and DMA. We did not try whether a PIO can find the moment of a read. On this chip a program that only counts clocks finds it too, at the speeds of our board tests, in 751 words on two harts; with the edge launcher it takes 274 words on one ([evidence](evidence/board_launcher_compare_c16c4d8b_20261225/summary.md)) | [FAQ](docs/faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru) |
| Is it really only firmware? | Twice we froze the circuit, and then a public source of random numbers (drand) picked protocols from our list of <!-- num:heldout_candidates -->28<!-- /num --> candidates: 8, and later 6 of the 20 that were left, 14 in all. All 14 run in simulation without a change to the circuit, and also on the submitted version, which is a later one. Seven of the 14 failed at first: three from errors in our test models, four from errors in the firmware. The list was ours, and older than parts of the circuit, so we also took sigrok's: of its 60 decoders that read wires directly, 48 read what the chip sends ([all 60](heldout/sigrok_list/README.md)) | [flexibility](docs/flexibility.md) |
| Does it pass its tests? | <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs with <!-- num:sub_reg_tests -->1473<!-- /num --> tests: none fail, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped for stated reasons; eight runs, cut off by a PC shutdown, were run again. GitHub's machines then ran all of them but one, which is too long for a job there, and every test gave the same result ([record](evidence/ci_test_all_51777783606)) | [evidence](evidence/regression_r6_8c316b21_20261225) |
| Would the tests notice a mistake? | We put <!-- num:sub_controls_caught -->477<!-- /num --> errors, one at a time, into copies of the circuit, the firmware and the test settings. The test named for each error failed every time. In the second draw the tests were fixed before the firmware was written: they caught 30 of 46 planted errors, and tests that came with the firmware caught the other 16 ([list](heldout/planted_bugs_r4.md)) | [evidence](evidence/controls_e80d7aa8_20261225) |
| Does it run in hardware? | The inputs of 130 simulated tests were played into the circuit in an FPGA. For 94 of them an outside decoder, sigrok, read from the outputs what the test expects. The other 36 have no such decoder; compared with the simulation, no edge was more than one clock off. Of 50 more tests, 45 gave the simulated outputs in two runs. The other 5 count as failed: there both sides drive one pin at once with different values, which this replay cannot show. The 20 new firmware of the sigrok list also gave the simulated outputs in two runs, on a second attempt after a tool fault | [evidence](evidence/board_v4_8ead8296_20261223/summary.md), [first set](evidence/board_rest1_8ead8296_20261225/README.md), [second set](evidence/board_rest2_8ead8296_20261225/README.md), [third set](evidence/board_rest3_8ead8296_20261226/README.md), [sigrok list](evidence/board_sg_8ead8296_20261226/README.md) |
| What is proved? | Whatever one hart runs, it cannot change what another one does, or when, except through what they share, such as the pins and a common memory ([the list](docs/architecture.md#what-the-harts-share)). This holds for every program and any length of time. No protocol pin is driven until a program is started. The netlist of the final layout behaves like the source. Errors planted to test the proofs: the first proof caught all <!-- num:nonint_controls -->63<!-- /num --> (51 of 57 in [its first run](evidence/noninterference_8c316b21_20261225/README.md#does-the-method-see-a-fault)), seven other proof scripts all <!-- num:sub_formal_planted -->77<!-- /num -->, and the netlist proof 12 of 14 ([the last two](docs/verification.md#the-last-verification-of-v4-16-items)) | [verification](docs/verification.md) |
| Does it fit? | 8x4 Tiny Tapeout tiles at 50 MHz, 81 % of the area filled. Timing in three corners, the precheck and the gate-level test pass on our machine, and again in the official GitHub action on this source ([evidence](evidence/official_ci_v4_51475500121)). Its newer LibreLane routed the same netlist differently; only its viewer job failed (GitHub Pages was off) | [evidence](evidence/layout_v4_local_9cae4381_20261223) |
| Were plans written before the runs? | Yes: <!-- num:ots_proofs -->241<!-- /num --> files carry an OpenTimestamps proof, a time stamp from an outside service: the plans, the predictions and the scripts. The outside date comes up to a few hours after the stamp, so for runs of a few minutes the order rests on our own logs | [verification](docs/verification.md#time-stamps-of-the-records) |

Unless a row says otherwise, these results are for the submitted source, `src/` with the git tree `8c316b21`; evidence folders are also named by other hashes ([which is which](docs/revisions.md#the-submitted-design)).

## Real devices

![The chip in an FPGA board, wired to an STM32 over SWD and SPI, to a PC over USB, to a KD240 board over CAN and to a PC network card over Ethernet](docs/board/wiring.png)

Earlier versions of the circuit met all the devices of the picture: USB to a PC, CAN to a KD240 board, 10BASE-T to a PC network card, SWD and SPI to an STM32 ([setups and screens](docs/board/README.md#setups-and-screens-of-earlier-versions)). \
The submitted version has met the STM32G474 of the measurements above, over SPI and over I2C, and the [three controllers](#three-buses-and-controllers-that-are-not-ours) inside the Zynq device. It also exchanged [80 frames](evidence/board_ps_can_v2_27f8cb46_20261225/summary.md) with the CAN controller without an error, and served the I2C controller as a [256-byte EEPROM](evidence/board_ps_i2c_v2_add1_27f8cb46_20261225/summary.md) at 100 and 400 kHz. Its other protocols ran in simulation, and about two thirds of them also in the FPGA tests of the table; so did the 20 new firmware of the [sigrok list](heldout/sigrok_list/README.md) ([record](evidence/board_sg_8ead8296_20261226/README.md)).

## Not done, and what failed

- No silicon yet: every hardware result comes from an FPGA.
- An 8-hour board run of an earlier version stopped after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes: a read of an STM32F446 over SWD failed, and we have not found the cause. The submitted version passed an 8-hour run of six tests in a loop ([record](evidence/board_soak_v4_8h_20261223/README.md)), but with no outside device connected.
- USB with the submitted version failed on our board, twice: a PC noticed the chip as a new device and could not read it. In the second test the chip's answer started in time, but one of the two USB pins of the board rose 20 to 40 ns late, where one bit lasts 83 ns ([record](evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)). The settings of that pin lie in a damaged part of our FPGA. On 2026-12-26 another pin of the damaged part, with a light load, was not late ([test](evidence/board_pin_late_29a6e79a_20261226/summary.md)). So the cause is not proved. With an earlier version, before the damage, the same pins passed.
- One gate-level test does not meet our own limit: in the slowest corner a USB edge, placed by the delay lines, lands 1.22 ns from its ideal time, and our limit is 1.0 ns. The USB standard allows 3.5 ns for a full-speed device ([limits](docs/usb_fs.md)).
- Our first prediction of the STM32G474's range, made from another wiring, was wrong by 2 to 6 steps at its ends ([record](evidence/board_k3b_v2_504654b1_20261223/README.md)).
- The search needs a host clock that runs evenly. In simulation, a clock that now and then stops for 0.35 us inside a transfer gave a wrong window in most searches ([limits](docs/overview.md#12-limits-and-known-issues)).
- On silicon, the pads and the multiplexer of Tiny Tapeout will add their own delays. They will change the two fixed delays of the search, which then have to be measured again.
- [Every known limit](docs/overview.md#12-limits-and-known-issues)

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

The gate-level test, the proofs and their commands: [verification](docs/verification.md). Every claim with the command that checks it: [claims](docs/claims.md). The first line of each source file is in Korean and says what the file is for ([the same in English](docs/files.md)); the comments below it are in English.

## Docs

- [docs/README.md](docs/README.md): every page, grouped (start, design, evidence, hardware, flexibility and AI use).
- [docs/overview.md](docs/overview.md): the full description, thirteen sections.
- [docs/submission.md](docs/submission.md): one page for judges, claims, evidence and commands.
- [docs/protocols.md](docs/protocols.md): every protocol with its firmware, tests, board runs and limits.
- [docs/first_protocol/README.md](docs/first_protocol/README.md): adding a protocol yourself, step by step, with a worked example (a 74HC595 shift register: firmware, model, test, a planted bug); `docs/first_protocol/check.sh` runs it.
- [docs/verification.md](docs/verification.md), [docs/revisions.md](docs/revisions.md), [evidence/README.md](evidence/README.md): claims and evidence, which RTL each result is from, what each evidence folder holds.
- [docs/ai-use.md](docs/ai-use.md): how AI tools were used, as far as the repository shows it.

## License

The repository is under the Apache License 2.0 (the file `LICENSE`). \
Third-party files and their licenses are listed in [`THIRD_PARTY.md`](THIRD_PARTY.md). \
What was changed for publication (local paths, host names, the AMD files) is in [`REDACTIONS.md`](REDACTIONS.md).
