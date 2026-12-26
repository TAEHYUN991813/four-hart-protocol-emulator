![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/gds.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/test.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/docs.yaml/badge.svg?branch=submission)

# Four-Hart Protocol Emulator

**A chip that runs bus protocols as firmware. On SPI, I2C and CAN it can also find the other side's sampling point, the moment at which it reads the data line.** \
An ASIC design for [Tiny Tapeout](https://tinytapeout.com), entered in the Jane Street Protocol Emulator ASIC Competition. It runs in an FPGA today; no silicon has been made.

**[Project page](https://taehyun991813.github.io/four-hart-protocol-emulator/)** | **[Video, two minutes](https://taehyun991813.github.io/four-hart-protocol-emulator/#video)** | **[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** | **[Change its program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)**

- **What it is.** Four small processors, called harts (hardware threads), set or read eight pins every 40 ns. A protocol is a program that is loaded into the chip; no part of the circuit is made for one protocol.
- **Flexible.** In simulation the same circuit runs all nine protocols that the competition names, from UART to USB and 10BASE-T Ethernet. It also runs 14 that a public lottery picked from our own list ([how](#can-it-run-a-protocol-that-it-was-not-designed-for)).
- **What is special.** The chip plays a device and moves its own reply until it knows when the other side reads it. That moment decides how late a device may answer. It happens inside the other chip, where a probe on the wires cannot see it.
- **Shown on an FPGA board.** In 15,000 trials a microcontroller hid its sampling point in a sealed record. The chip's answer was off by 6 ns on average and 31 ns at worst, once 64 open trials had given the two fixed delays of the setup ([how](#the-host-hid-its-timing-and-the-chip-found-it)). Eleven protocols ran over wires against the hardware units of the same microcontroller, and no error was found ([real devices](#real-devices)).

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](docs/fig/chip1_flow.png)

## Can it run a protocol that it was not designed for?

Yes, so far. In both lotteries the circuit was fixed first, and only firmware was written after the draw.

| Who chose the protocols | When the circuit was fixed | What ran |
|---|---|---|
| **A public lottery:** 8 of the <!-- num:heldout_candidates -->28<!-- /num --> on our list, among them pager messages (POCSAG), a TCP echo and a PlayStation controller | before the draw | all 8. Five failed at first: three from errors in our test models, two from errors in the firmware |
| **The same lottery, later:** 6 of the 20 that were left, among them M-Bus for meters and the Amiga keyboard | before the draw | all 6. Two failed at first, from errors in the firmware |
| **The authors of sigrok,** a program for logic analyzers. We took all 60 of its decoders that read wires directly | before the programs for 20 of the 48 were written; the others were there already | 48 of the 60 read what the chip sends, seven of them not at the protocol's own speed ([all 60](heldout/sigrok_list/README.md)) |

**How the lottery works.** We time-stamp the list, the circuit, and which future number of a public random source will decide. When that number appears, it picks the protocols; nobody can know it before. What was drawn, how long each one took and every failure: [flexibility](docs/flexibility.md).

**What it does not show.** The 14 run in simulation; none has met a real device yet. Thirteen of them need only the harts, so they say little about fast protocols. After the first draw the circuit got [four small additions](docs/revisions.md#the-steps); none of the 14 uses them, and the submitted version passes all their tests.

There are <!-- num:docs_protocol_pages -->99<!-- /num --> protocol pages in all, from SpaceWire to Morse code, and all but one (CAN FD) have firmware and tests: [protocols](docs/protocols.md). \
Add one yourself, step by step: [first protocol](docs/first_protocol/README.md).

## The nine protocols that the competition names

All nine run in simulation on the submitted circuit. For eight of them, all but USB, the recorded inputs of a test were also played into the circuit in an FPGA, and the outputs were right. The last column is about real devices, over wires.

| Protocol | The chip is | Highest speed in simulation | With a real device |
|---|---|---|---|
| [UART](docs/uart.md) | sender and receiver at once | 3.125 Mbaud | **submitted version:** 18,400,000 characters with an STM32G474, none wrong |
| [SPI](docs/spi.md) | controller or device, all four modes | controller 25 MHz, device 2.27 MHz | **submitted version:** as device, 40,000 transfers with the SPI unit of an STM32G474 at 1.125 MHz, none wrong; earlier version: as controller at 12.5 MHz |
| [I2C](docs/i2c.md) | controller, target or listener | target 556 kHz, or 1 MHz if it may hold the clock | **submitted version:** 7,000 messages with an STM32G474, up to 417 kHz, none wrong |
| [CAN 2.0](docs/can.md) | a full node | 500 kbit/s | **submitted version:** 35,100 frames with an STM32G474, up to 500 kbit/s, none wrong |
| [USB](docs/usb_fs.md) | device, low speed or full speed | 12 Mbit/s | earlier versions: a PC set it up at both speeds; the submitted version [failed](#not-done-and-what-failed) on our damaged board |
| [Ethernet, 10BASE-T](docs/ethernet_pb.md) | sender and receiver; answers a ping | 10 Mbit/s | an earlier version, with a circuit for it that has been removed: sending only, 50 of 50 frames reached a PC |
| [SWD](docs/swd.md) | host or target | target 1.2 MHz | earlier versions: read the ID of an STM32G474, and an ST-LINK read the chip's |
| [JTAG](docs/jtag.md) | host or target | host 3.125 MHz, target 2.44 MHz | an earlier version: read both IDs of an STM32F446. One has the device number of the manual, but is not the JTAG ID printed there |
| [PS/2](docs/ps2.md) | host or device | 10 to 16.7 kHz, the range of the standard | none yet |

Tests, records and limits of each: [the nine, one by one](docs/brief.md).

## How the chip finds when the other side reads

![Four replies of the chip under the host's clock, each changing at another moment. The host reads bit 1 and then bit 2. A reply that changes between the two reads is read right; one that changes before the first or after the second is read wrong.](docs/fig/fig00_claim.png)

The chip takes the place of a device and changes its reply a little earlier or later each time, in steps of 20 ns, one clock of the chip. A small program on the host sends back what it read.

The chip must change from bit 1 to bit 2 after the host has read bit 1 and before it reads bit 2. So the changes that work form a window: it begins where the host reads bit 1 and ends where it reads bit 2. A device for this host has to stay inside this window.

The wires, the pins and the host's input delay the reply, and each end of the window moves by a fixed amount. To get the moment of the read itself, these two delays are measured first, with a host whose timing is known.

**One search in numbers,** the first of the 10,000 below, in steps of 20 ns from the fall of the host's clock:

| | Early end: the host reads bit 1 | Late end: it reads bit 2 |
|---|---|---|
| The reply may change | from 20 steps before the fall | to 56 steps after it |
| It arrives later by | 0.6 steps | 5.9 steps |
| So the host reads | 19.4 steps before the fall | 61.9 steps after it: 1,239 ns |

From one read to the next is one bit: 1,626 ns. Then the seal was opened: the read came 1,236 ns after the fall, and one bit lasted 1,618 ns.

### The host hid its timing, and the chip found it

![Left: 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run of 10,000 trials 99.8 % of the answers are within 20 ns, one step of the chip. In the second run of 5,000 trials, close to the rise of the host's clock and with the length of the bit known, 99.4 % are.](docs/fig/fig_known_answer.png)

The host was an STM32G474 microcontroller with our own firmware, which can read at any moment of its clock. Before each trial it drew two secret numbers, the length of a bit and the moment of its read, and printed a SHA-256 hash of them, so that they could not be changed afterwards. The chip searched, a PC wrote down its answer, and only then did the host show the numbers.

- **10,000 trials, 50 ms each.** The answer for the moment of the read was off by 6 ns on average and 29 ns at worst. 64 open trials on the same host had first given the two fixed delays, 12 and 119 ns. So the run shows that the answer moves with the hidden read; it does not check the delays. Without them every answer would be 119 ns early ([more](docs/faq.md#12-how-good-is-the-answer-without-the-64-trials-with-known-settings)).
- **False seals.** In 612 of these trials the host sealed false numbers on purpose. All 612 were noticed, and no other trial was.
- **5,000 more trials with the read close to the rise of the host's clock,** where an ordinary SPI host reads. There the late end comes up to 85 ns late; we think that the rising clock lifts the data wire. So the answer came from the early end and the length of the bit, which was known here: off by 6 ns on average and 31 ns at worst.

In all 15,000 trials the chip's list of the replies that were read right was the same as the host's own. The rules were time-stamped before each run ([first run](evidence/board_known_answer_c16c4d8b_20261225/summary.md), [second run](evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)). [One command each](docs/claims.md#board-records-claims-4-9-and-11) opens all the seals again and counts the trials.

**[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** (or download [docs/demo/index.html](docs/demo/index.html) and open it). You hide the two numbers, and the chip, translated from its Verilog to JavaScript, finds them. A recording:

![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](docs/demo/search.gif)

### Against controllers that are not ours

The same idea worked against the SPI, I2C and CAN controllers that AMD built into the Zynq chip around the FPGA. AMD's own drivers ran them, unchanged. No wire leaves the Zynq in these runs.

| Bus | What the chip moves | How it learns what was read | What came out |
|---|---|---|---|
| SPI | its reply | a program on the host sends the bytes back | at two clock speeds, both ends within 20 ns of those that the host found when its own program tried every delay ([evidence](evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| I2C | its reply | the same | 7,200 searches at 72 speeds: the early end, which tells when the host reads, was within 20 ns of the host's own each time. The chip can reach the late end only at the seven fastest speeds ([picture](docs/board/README.md#the-same-search-on-i2c), [evidence](evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| CAN | the acknowledge, the one bit that every receiver sends; the chip shortens it in steps of 40 ns | no program needed: a controller that misses the acknowledge sends its frame again | 7,200 searches at 72 settings: the moment of the read within 56 ns of the one set in the controller each time ([picture](docs/board/README.md#on-can-the-other-side-needs-no-program), [evidence](evidence/board_can_sp_27f8cb46_20261225/summary.md)) |

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the moment that the chip found against the one set in the controller, from 1.6 to 8 microseconds, all on the line of equal values.](docs/board/fig_can_ack_en.png)

**One I2C controller works differently.** The one of the STM32G474, over wires, reports an error when the data line changes too early before the fall of the clock. In 2,880 searches the chip found, within 40 ns, how early this host allows a change. That is not the moment of its read ([picture](docs/board/README.md#another-i2c-host-over-real-wires), [evidence](evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)).

### What it is good for, and its limits

Who builds or chooses a device needs to know how late it may answer. A data sheet gives limits for every part and temperature; the chip gives the window of the one host on the bench, with its settings and its wires.

- **An example.** The host is the microcontroller's own SPI unit at 1.125 MHz. The reply may change from 24 steps (480 ns) before the fall of the clock to 15 steps (300 ns) after it. So a device whose data come later than 300 ns after the fall fails with this host ([evidence](evidence/board_k3b_v4_c16c4d8b_20261224), [picture](docs/overview.md#8-measuring-the-other-side)). Repeated for eight hours, the search gave no wrong answer ([evidence](evidence/board_k3b_v4_repeat_c16c4d8b_20261225/summary.md)).
- **The other side has to show what it read.** On CAN the controller does so by itself. On SPI and I2C a small program on the host sends it back; a host that cannot run one cannot be measured like this ([what it needs](docs/faq.md#11-what-does-the-measurement-need-from-the-host)).
- **How fast.** Up to a host clock of 1.125 MHz on the board, and 3.5 MHz in simulation with a longer program ([speeds](evidence/sim_without_launcher_20261225/README.md#shorter-bits)).
- **The host's clock has to run evenly.** With each bit up to 28 ns longer or shorter, half of the searches in simulation had an end more than two steps off, and the chip does not always notice. A longer program, without the launcher, stayed right there ([tables](evidence/sim_without_launcher_20261225/README.md#hosts-with-an-uneven-clock)).
- **What others do.** Testers that sweep a receiver's margin and tools that find a CAN node's sampling point are known. Here a device does it to its host, on the working bus ([related work](docs/novelty.md#related-work)). Another entry to this competition (`jlsviper/fipe`) has the same idea, shown in simulation with both sides on one chip ([the measuring idea](docs/novelty.md#the-measuring-idea)).

## How it is built

A PC or a microcontroller loads the programs over SPI. The harts run them. Four helpers save instructions, or do what one instruction every 40 ns cannot:

| Helper | What it does |
|---|---|
| Protocol Block | sends and receives the bits of a frame by itself, with the stuff bits, the line code and the CRC that the program sets. In simulation it runs USB at 12 Mbit/s, 10BASE-T Ethernet, and SPI as controller at 25 MHz; a hart alone reaches 3.125 MHz |
| Edge launcher | predicts the next edge of a clock on a pin, and changes a pin a chosen number of 20 ns steps before or after it ([picture](docs/overview.md#8-measuring-the-other-side)). With it the search above takes 274 instructions on one hart, and three harts stay free; without it, 751 on two. It takes 106 of the 5,081 flip-flops |
| Delay lines | move a change on four of the pins in steps of about 1 ns instead of 20 ns |
| Capture memory | records up to 512 changes of the pins and the time between them, like a small logic analyzer |

![The Protocol Block. A hart gives it words to send and takes the words that it received. On the way out a word is shifted out on one to four lanes, then the line rules add stuff bits and look the waveform up in a table. On the way in the line rules undo NRZI and stuffing, and the bits are sampled and shifted in. One bit timing, in whole or half clocks plus a fraction, serves both ways.](docs/fig/chip4_pblock.png)

**Four protocols at the same time.** Each hart has its own turn every 40 ns, so a program keeps its timing whatever runs beside it. That is proved for every program: one can affect another only through [what they share](docs/architecture.md#what-the-harts-share), such as pins and memory. In simulation SPI, UART, I2C and DShot600, a protocol for motors, ran together, and every edge came at the same clock as when its program ran alone ([more](docs/faq.md#10-why-two-cores-of-two-harts-and-not-four-threads-in-one-barrel)).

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

The sending half of [`firmware/uart.pe`](firmware/uart.pe), the smallest UART, with comments added, and its pins, recorded on the FPGA. Each line is one 16-bit instruction of 40 ns, except the two that wait: `rxb` for a byte, and `twait` for the end of a bit. `twait` ends at an exact moment, however many instructions came before it, so all bits have the same length. **[Change this program in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)** and see the wires.

**The whole chip**

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](docs/fig/chip0_full.png)

Every hart reaches all eight pins, and where two of them drive the same pin, a 0 wins, as on an open-drain bus. The two Protocol Blocks hold almost half of the flip-flops.

**On the die**

![The final layout, 1.72 mm by 0.71 mm: five memories along the lower edge, and above and between them every flip-flop in the color of its block. The edge launcher, near the upper edge, is small.](docs/fig/fig17_die.png)

*The final layout. One colored mark is one flip-flop (one stored bit), drawn where the tools placed it, in the color of its block.*

Process IHP sg13cmos5l, 8x4 tiles, 50 MHz, top module `tt_um_taehyun9999_protocol_emulator`. \
**Why not the PIO of an RP2040?** A PIO has a faster clock, eight state machines and DMA. Here bit stuffing, line codes and CRCs run in hardware that firmware sets up, and the programs cannot disturb each other. The search does not need the launcher, so a PIO may be able to do it too; we did not try ([comparison](docs/faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru)). \
More: [what is new](docs/novelty.md#in-short), [which revision is submitted](docs/revisions.md#the-submitted-design), [the full description](docs/overview.md).

## How it was tested

| Question | Answer | Where |
|---|---|---|
| Does it pass its tests? | <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs with <!-- num:sub_reg_tests -->1473<!-- /num --> tests: none fail, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped for stated reasons. GitHub's machines ran all but one of the runs again, with the same result | [evidence](evidence/regression_r6_8c316b21_20261225), [GitHub](evidence/ci_test_all_51777783606) |
| Would the tests notice a mistake? | We put <!-- num:sub_controls_caught -->477<!-- /num --> errors from our own list, one at a time, into copies of the circuit, the firmware and the test settings. The test that we had named found each of them. In the second lottery, where this test was named before its first run, it found 30 of 46; further tests found the other 16 | [evidence](evidence/controls_e80d7aa8_20261225), [lottery](docs/flexibility.md#second-draw-round-4-in-the-records) |
| Does it run in hardware? | The inputs of 130 simulated tests were played into the circuit in an FPGA. An outside decoder, sigrok, read 94 of the outputs as the tests expect; it cannot decode the other 36, and there no edge was more than one clock off. Of 50 more tests 45 matched. The other 5 count as failed: both sides drive one pin at once, which this replay cannot show | [130](evidence/board_v4_8ead8296_20261223/summary.md), [50](evidence/board_rest1_8ead8296_20261225/README.md), [more](evidence/board_rest2_8ead8296_20261225/README.md), [last](evidence/board_rest3_8ead8296_20261226/README.md) |
| What is proved? | Whatever one hart runs, it cannot change what another one does, or when, except through what they share. No protocol pin is driven until a program is started. The netlist of the final layout behaves like the source | [verification](docs/verification.md#proved-not-proved-and-tried-to-break) |
| Would the proofs notice a mistake? | Planted errors found: all <!-- num:nonint_controls -->63<!-- /num --> by the proof about the harts (51 of 57 in [its first run](evidence/noninterference_8c316b21_20261225/README.md#does-the-method-see-a-fault)), all <!-- num:sub_formal_planted -->77<!-- /num --> by seven other proofs, 12 of 15 by the proof about the netlist within its time limit. A replay of recorded inputs shows the other 3 | [evidence](docs/verification.md#the-last-verification-of-v4-16-items) |
| Does it fit? | 8x4 Tiny Tapeout tiles at 50 MHz, 81 % of the area filled. Timing in three corners, the precheck and Tiny Tapeout's gate-level test pass in the official GitHub action. It built this source five times, with the same layout each time. The smallest margins are 1.63 ns for setup and 0.078 ns for hold. The checks pass on our machine too | [official](evidence/official_ci_submission_20261226/README.md), [ours](evidence/layout_v4_local_9cae4381_20261223) |
| Were plans written before the runs? | Yes. <!-- num:ots_proofs -->242<!-- /num --> files, among them the plans, the predictions and the scripts, carry a time stamp from an outside service, OpenTimestamps. It is confirmed up to a few hours later, so for short runs only our own logs show the order | [time stamps](docs/verification.md#time-stamps-of-the-records) |

These results are for the submitted source, `src/` with the git tree `8c316b21`; many evidence folders are named after an FPGA file or a commit instead ([which is which](docs/revisions.md#the-submitted-design)).

## Real devices

**Judged by hardware that is not ours.** Our own test bench can share a mistake with our own program. So the chip, in the FPGA, exchanged data over wires with the hardware units of an STM32G474 microcontroller, which find errors by themselves.

![Ten programs of the chip, each beside the unit of a microcontroller that it talks to and what this unit checks in hardware: UART, Modbus and DMX512 with the serial unit, LIN and smart card with its special modes, CAN with the CAN unit, I2C and SMBus with the I2C unit, SPI with the SPI unit, encoder signals with a counter, a servo pulse with a timer.](docs/board/fig_units_en.png)

In 55 settings of eleven protocols nothing was wrong, neither for the units nor for our program beside them, which compares the data. In 22 more runs something was wrong on purpose, for example a planted error, and it showed each time ([one of our rules for it was wrong](#not-done-and-what-failed)). The speeds were those at which the wires of our board had worked before ([table](docs/board/README.md#judged-by-hardware-that-is-not-ours), [evidence](evidence/board_g474_units_c16c4d8b_20261226/summary.md)).

The real CAN controller also showed a limit that our simulations had not: on a full bus our program always gave way. A changed copy of the program now competes for the bus; the chip stayed as it was ([how](docs/can.md#a-node-that-starts-first-2026-12-26)).

Earlier versions met more devices ([setups and screens](docs/board/README.md#setups-and-screens-of-earlier-versions)).

## Not done, and what failed

- **No silicon yet.** Every hardware result comes from an FPGA. The pads and the multiplexer of Tiny Tapeout will add their own delays, so the two fixed delays of the search have to be measured again.
- **USB on our board.** With the submitted version a PC noticed a new device and could not read it: one of the two USB lines rose too late ([record](evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)). Our FPGA is damaged, and some of its pins are weak ([measurement](evidence/board_pin_drive_c16c4d8b_20261226/summary.md)); we have not proved that this is the cause. An earlier version passed on the same pins before the damage.
- **Two 8-hour board runs of earlier versions.** One stopped after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes at a read of an STM32F446 over SWD, and we have not found the cause. In the other, one of 10,240 rounds failed through an error in the check itself ([both](docs/submission_details.md#what-is-not-shown)). The submitted version passed an 8-hour run of six tests in a loop ([record](evidence/board_soak_v4_8h_20261223/README.md)), but with no outside device connected.
- **A 24-hour SPI run of an earlier version.** 12 of 1,589,702 transfers were wrong, all within 190 seconds, and we have not found the cause ([counts](evidence/board_su_spi_weekend_f6e7c3de_20261120/counts.txt)).
- **A rule of ours was wrong.** The run against the units of the STM32G474 has the verdict FAIL for one of its 77 rows. There 40 messages got a wrong check code on purpose, and all 40 had to be refused. But the code has only 8 bits, and for two messages the wrong one was right by chance ([record](evidence/board_g474_units_c16c4d8b_20261226/summary.md#the-row-that-failed)).
- **SPI as a device is slower over our wires than in simulation.** At 1.125 MHz all was right. At 2.25 MHz the answers of the program came one bit late; the Protocol Block was still right there, but not at 4.5 MHz ([wires](docs/board/README.md#judged-by-hardware-that-is-not-ours)).
- **One gate-level test misses our own limit.** In the slowest corner a USB edge lands 1.22 ns from its ideal time. Our limit is 1.0 ns; the USB standard allows 3.5 ns ([limits](docs/usb_fs.md)).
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

Every claim with the command that checks it: [claims](docs/claims.md). The gate-level test and the proofs: [verification](docs/verification.md).

## Docs

[Every page, in groups](docs/README.md) | [one page for judges](docs/submission.md) | [the full description](docs/overview.md) | [how AI tools were used](docs/ai-use.md)

The first line of each source file is in Korean and says what the file is for ([the same in English](docs/files.md)).

## License

Apache License 2.0 (`LICENSE`). Third-party files: [`THIRD_PARTY.md`](THIRD_PARTY.md). What was changed for publication: [`REDACTIONS.md`](REDACTIONS.md).
