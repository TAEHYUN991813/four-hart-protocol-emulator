# A longer tour

This was the first page of the repository until it got shorter. It tells the same story as the [README](../README.md) in about twenty minutes, with every number, the record behind it, and what went wrong on the way.

**A chip that runs bus protocols as firmware. On SPI, I2C and CAN it can also find the other side's sampling point, the moment at which it reads the data line.** \
An ASIC design for [Tiny Tapeout](https://tinytapeout.com), entered in the Jane Street Protocol Emulator ASIC Competition. It runs in an FPGA today; no silicon has been made.

**[Project page](https://taehyun991813.github.io/four-hart-protocol-emulator/)** | **[Video, two minutes](https://taehyun991813.github.io/four-hart-protocol-emulator/#video)** | **[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** | **[Change its program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)** | **[See 48 protocols](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html)**

- **What it is.** Four small processors, called harts (hardware threads), set or read eight pins every 40 ns. A protocol is a program that is loaded into the chip. For fast buses a general helper, the Protocol Block, shifts the bits by rules that the program sets; no block is made for one protocol.
- **Flexible.** In simulation the same circuit runs all nine protocols that the competition names, from UART to USB and 10BASE-T Ethernet. It also runs 14 that a public lottery picked from our own list, and all 17 that were made up only after the circuit was fixed ([how](#can-it-run-a-protocol-that-it-was-not-designed-for)). Five of the 14 also ran over wires against a microcontroller, checked by its own hardware units or by public code that we did not write ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)).
- **What is special.** The chip plays a device and shifts its reply in time until it knows when the other side reads. That moment decides how late a device may answer, and a probe on the wires cannot see it. Then the chip places its own reply by that moment, without being told the clock or the wires, and its replies were read right at every clock that we tried, up to 5.5 MHz. Of three programs that do not measure first, the best was right up to 4.5 MHz ([more](#what-the-found-moment-is-good-for)).
- **Shown on an FPGA board.** In 10,000 trials on SPI a microcontroller hid its sampling point in a sealed record. The chip's answer was off by 6 ns on average and 29 ns at worst, after 64 trials with known timing had calibrated the setup. In a second run the host read close to the rise of its clock, as ordinary SPI hosts do; there it was off by 26 ns on average ([how](#the-host-hid-its-timing-and-the-chip-found-it)). On I2C and CAN it was shown against controllers in the FPGA's own chip, without wires.
- **Real devices.** Thirteen protocols ran over wires against the hardware units of one microcontroller, and no error was found: nine in both directions, two that the chip only sent, and two that it only received. When eleven of them ran again for eight hours, five of 550 test runs had errors ([real devices](#real-devices)). Of the nine named protocols five ran over wires with the submitted version ([table](#the-nine-protocols-that-the-competition-names)).

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](fig/chip1_flow.png)

## Can it run a protocol that it was not designed for?

Yes, so far. In the top four rows the circuit was fixed first, and only firmware was written after the choice. The top two rows are the strictest test: protocols that did not exist before. Nobody picked by hand: before each lottery we time-stamped the list, the circuit, and which future number of a public random source would decide.

| Who chose the protocols | When the circuit was fixed | What ran |
|---|---|---|
| **A public random value:** it chose features from our table for 12 protocols that did not exist. An AI agent that knew the chip's limits, not the chip, wrote each of them down | before that value existed; this is the submitted version | all 12 pass every test that was fixed before the firmware was written. Eleven did so at the first full run of the tests. Another agent wrote each firmware from the text alone, in 27 to 94 minutes ([all twelve](../heldout/invented/README.md)) |
| **The same, faster:** 5 more protocols, one for each of five kinds of wiring in [another table](../heldout/invented_fast/features.tsv), with bits or clocks of 120 to 340 ns. The random value chose the speed, the codes, the checks and the special features | before that value existed; the same version | all five pass every test that was fixed before the firmware was written. Another agent wrote each firmware from the text alone, in 10 to 46 minutes ([the five](../heldout/invented_fast/README.md)) |
| **A public lottery:** 8 of the <!-- num:heldout_candidates -->28<!-- /num --> on our list, among them pager messages (POCSAG), a TCP echo and a PlayStation controller | before the draw | all 8. Five failed at first: three from errors in our test models, two from errors in the firmware |
| **The same lottery, later:** 6 of the 20 that were left, among them M-Bus for meters and the Amiga keyboard | before the draw | all 6. Two failed at first, from errors in the firmware |
| **The authors of sigrok,** a program for logic analyzers. We took all 60 of its decoders that read wires directly | 28 of the 48 programs are older than the final circuit, 20 are newer | 48 of the 60 read what the chip sends, seven of them not at the protocol's own speed ([all 60](../heldout/sigrok_list/README.md)) |

**An example: `inv_cd`.** An AI agent wrote this protocol down ([its text](../heldout/invented/inv_cd/spec.md)). One bit is one pulse of CLK, 2.5 us long, and the other side reads DATA when CLK falls. A parity bit follows every byte. Another agent wrote [191 instructions](../heldout/invented/inv_cd/inv_cd.pe) from the text alone, and all 14 tests passed at the first full run ([eleven of them, explained](../heldout/invented/example/README.md)). The picture shows the first two bytes of a frame: HDR, its header, and LEN, its length.

![CLK and DATA of the first request of the test example_1, simulated on the circuit. The chip sends HDR 0x5A and LEN 0x02, each with its parity bit, lowest bit first.](fig/wave_inv_cd.png)

The 14 programs of the lottery have 81 to 695 instructions. What was drawn, how long each one took and every failure: [flexibility](flexibility.md).

**Over real wires.** Five of the 14 also ran against an STM32G474: M-Bus, DS1302 and HDQ with other people's public code, unchanged, on the other side; SeaTalk 1 and the PlayStation pad with the microcontroller's own UART and SPI units ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)). No meter, clock chip, battery gauge, boat instrument or console of a maker took part.

**What it does not show.** The other nine ran in simulation only. Of the 5, 39 of 46 tests were also played into the circuit in an FPGA. All 39 gave the outputs of their simulation in two runs ([record](../evidence/board_fast_second_8ead8296_20261227/README.md)), after a first run that did not pass ([why](#not-done-and-what-failed)). Over real wires we tried three of the 5: the chip read the other side right, but the pins of our board raise its answers too slowly for these protocols ([record](../evidence/board_fast_wires_dev_c16c4d8b_20261227/README.md)). Of the 12, eight also met a microcontroller on real wires: 4,000 of 4,000 exchanges were right ([how](board/README.md#protocols-that-did-not-exist-on-real-wires)). On the FPGA, 121 of the 130 tests of the 12 gave the outputs of their simulation in two runs; 9 tests of `inv_cb`, `inv_dp`, `inv_w1` and `inv_w2` were not replayed, because their recordings are too long for the replayer. The replay plays recorded inputs into the circuit, so the other side cannot react to what the chip sends ([evidence](../evidence/board_invented_8ead8296_20261227/README.md), [with `inv_w2`](../evidence/board_fast_second_8ead8296_20261227/README.md)). Thirteen of the 14 need only the harts, so they say little about fast protocols; our list had left out everything with a pulse shorter than 640 ns. We had written it four weeks before the circuit was fixed, so the design work could see it. The 5 faster made-up protocols, with bits or clocks of 120 to 340 ns, use only speeds and codes that the chip's documents allow ([the five](../heldout/invented_fast/README.md)). After the first draw the circuit got [four small additions](revisions.md#the-steps); none of the 14 uses them, and the submitted version passes all their tests.

The other protocols of the repository have <!-- num:docs_protocol_pages -->99<!-- /num --> pages, from SpaceWire to Morse code, some of them for variants of one protocol. All but one (CAN FD) have firmware and tests: [protocols](protocols.md). \
Add one yourself, step by step: [first protocol](first_protocol/README.md). Or make one up, and let your own coding agent write its tests and its program: [your protocol](your_protocol/README.md).

**What it cannot run.** Nothing faster than its own 50 MHz clock, so no high-speed USB and no gigabit Ethernet. A program alone sends about 3 Mbit/s; faster buses need the Protocol Block, and each of the two cores has one. The pins are plain logic pins: RS-485, CAN and the like need a transceiver ([limits](overview.md#12-limits-and-known-issues)).

## The nine protocols that the competition names

All nine run in simulation on the submitted circuit. For eight of them, all but USB, we also replayed the inputs of a simulated test into the circuit in an FPGA, and the outputs were right. The last column is about real devices, over wires; "earlier version" means an older revision of the same circuit.

| Protocol | The chip is | Highest speed in simulation | With a real device |
|---|---|---|---|
| [UART](uart.md) | sender and receiver at once | 3.125 Mbaud | **submitted version:** 18,400,000 characters with an STM32G474, up to 3.125 Mbaud, none wrong |
| [SPI](spi.md) | controller or device, all four modes | controller 25 MHz, device 2.27 MHz, or 5.9 MHz after the search | **submitted version:** as device, 40,000 transfers with the SPI unit of an STM32G474 at 1.125 MHz, none wrong, and right up to 5.5 MHz when it measured the unit first; earlier version: as controller at 12.5 MHz |
| [I2C](i2c.md) | controller, target or listener | target 556 kHz, or 1 MHz if it may hold the clock | **submitted version:** 7,000 messages with an STM32G474, up to 417 kHz, none wrong |
| [CAN 2.0](can.md) | a full node | 500 kbit/s | **submitted version:** 35,100 frames with an STM32G474, up to 500 kbit/s, none wrong |
| [USB](usb_fs.md) | device, low speed or full speed | 12 Mbit/s | earlier versions: a PC set it up at both speeds; the submitted version [failed](#not-done-and-what-failed) on our damaged board |
| [Ethernet, 10BASE-T](ethernet_pb.md) | sender and receiver; answers a ping | 10 Mbit/s | an earlier version, with a circuit for it that has been removed: sending only, 50 of 50 frames reached a PC |
| [SWD](swd.md) | host or target | target 1.2 MHz | **submitted version:** as target, 100,005 transfers with ARM's probe code and OpenOCD, both unchanged, none wrong ([evidence](../evidence/board_dap_c16c4d8b_20261227/README.md)); earlier versions: read the ID of an STM32G474, and an ST-LINK read the chip's |
| [JTAG](jtag.md) | host or target | host 3.125 MHz, target 2.44 MHz | **submitted version:** as target, 60,056 scans with the same probe, none wrong ([evidence](../evidence/board_dap_c16c4d8b_20261227/README.md)); an earlier version: read two IDs of an STM32F446. One is right; the other is not the one in the manual, so our check failed the run |
| [PS/2](ps2.md) | host or device | 10 to 16.7 kHz, the range of the standard | **submitted version:** as keyboard, 6,000 scan codes to an STM32G474 and 2,000 commands from it, none wrong; its timer unit timed every clock edge ([evidence](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)) |

Tests, records and limits of each: [the nine, one by one](brief.md).

## How the chip finds when the other side reads

Whoever builds or chooses a device needs to know how late it may answer. A data sheet gives limits for every part and temperature. The chip finds the limits of the one host on the bench, with its settings and its wires.

![Four replies of the chip under the host's clock, each changing from bit 1 to bit 2 at another moment. The time from the host's read of bit 1, the early end, to its read of bit 2, the late end, is shaded and called the window. A reply that changes inside the window is read right; one that changes before or after it is read wrong.](fig/fig00_claim.png)

The chip takes the place of the device and changes its reply a little earlier or later each time, in steps of 20 ns, one clock of the chip. A small program on the host sends back what it read. The changes that are read right form the window. Each end of it marks one read of the host, so the distance between the ends is the length of one bit.

The wires and the pins delay the reply, so each end of the window is moved by a fixed amount. These two delays are measured first, with a host whose timing is known.

### The host hid its timing, and the chip found it

![Left: 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run of 10,000 trials 99.8 % of the answers are within 20 ns, one step of the chip. In the second run of 5,000 trials, close to the rise of the host's clock and with the length of the bit known, 99.4 % are.](fig/fig_known_answer.png)

The host was an STM32G474 microcontroller with our own firmware, which can read at any moment of its clock. Before each trial it drew two secret numbers, the length of a bit and the moment of its read, and printed a SHA-256 hash of them as a seal. The chip searched, a PC wrote down its answer, and only then did the host show the numbers.

- **10,000 trials, 50 ms each.** The answer for the moment of the read was off by 6 ns on average and 29 ns at worst. The wires and the pins add two constant delays, 12 ns at the early end and 119 ns at the late end, which 64 trials with known timing gave before. So the run shows that the chip follows a hidden moment; it does not check these two constants ([more](faq.md#12-how-good-is-the-answer-without-the-64-trials-with-known-settings)).
- **False seals.** In 612 of these trials the host sealed false numbers on purpose. All 612 were noticed, and no other trial was.
- **5,000 more trials with the read close to the rise of the host's clock,** where an ordinary SPI host reads. Here the late end is found up to 85 ns too late, so the chip's answer is off by 26 ns on average. With the true length of the bit, from the opened record, the early end alone is enough: off by 6 ns on average and 31 ns at worst.

In all 15,000 trials the chip's list of the replies that were read right was the same as the host's own. The rules were time-stamped before each run ([first run](../evidence/board_known_answer_c16c4d8b_20261225/summary.md), [second run](../evidence/board_known_answer_zone_c16c4d8b_20261225/summary.md)), and [one command each](claims.md#board-records-claims-4-9-and-11) counts the trials again.

**[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)**. You hide the two numbers, and the chip, translated from its Verilog to JavaScript, finds them. A recording; each mark is one try:

![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](demo/search.gif)

### Against controllers that are not ours

The same idea worked against the controllers that AMD built into the Zynq chip around the FPGA, run by AMD's own drivers, unchanged. No wire leaves the Zynq in these runs.

- **SPI.** Both ends were within 20 ns of those that the host found when its own program tried every delay ([evidence](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)).
- **I2C.** In 7,200 searches at 72 speeds the early end, which tells when the host reads, was within 20 ns of the host's own each time. The chip can reach the late end only at the seven fastest speeds ([picture](board/README.md#the-same-search-on-i2c), [evidence](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)).
- **CAN.** The other side needs no program. Every receiver sends one bit, the acknowledge, and a controller that misses it sends its frame again. The chip makes this bit shorter in steps of 40 ns. In 7,200 searches at 72 settings it found the moment of the read within 56 ns of the one set in the controller ([picture](board/README.md#on-can-the-other-side-needs-no-program), [evidence](../evidence/board_can_sp_27f8cb46_20261225/summary.md)).

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the moment that the chip found against the one set in the controller, from 1.6 to 8 microseconds, all on the line of equal values.](board/fig_can_ack_en.png)

**One I2C controller works differently.** The one of the STM32G474, over wires, reports an error when the data line changes too early. There the chip finds how early a change may come, within 40 ns in 2,880 searches, and not the moment of the read ([picture](board/README.md#another-i2c-host-over-real-wires), [evidence](../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md)).

### What the found moment is good for

A program that waits for the host's clock to fall and then changes its reply is always late, by its own reaction and by the wires. A program that has found the window can put the change in the middle of it, and nobody has to tell it the clock or the wires.

![Two replies under a fast host clock. The program that waits for the fall of the clock changes its reply after its reaction time and the delay of the wires. This comes after the host has read, so the host reads the old bit. The program that measured first changes its reply in the middle of the window and is read right.](fig/reply_aim.png)

Three programs ran over the same wires as a small memory of four bytes: the host wrote random bytes and read them back, 2,000 times at each clock. The table counts the wrong reads.

| Clock of the host | Waits for the fall | Answers at the rise, half a bit early | Measured first |
|---|---:|---:|---:|
| 1.125 MHz | 0 / 2,000 | 0 / 2,000 | 0 / 2,000 |
| 2.25 MHz | 459 / 2,000 | 0 / 2,000 | 0 / 2,000 |
| 3.0 MHz | 2,000 / 2,000 | 0 / 2,000 | 0 / 2,000 |
| 4.5 MHz | 2,000 / 2,000 | 52 / 2,000 | 0 / 2,000 |
| 5.0 MHz | not run | not run | 0 / 2,000 |
| 5.5 MHz | not run | not run | 0 / 2,000 |

The shifter of the chip, which also answers at the rise, was right up to 4.5 MHz ([evidence](../evidence/board_selftune_c16c4d8b_20261226/README.md)).

### An example, and the limits

- **An example.** The microcontroller's own SPI unit at 1.125 MHz reads data wrong that reach it later than about 420 ns after the fall of its clock ([evidence](../evidence/board_k3b_v4_c16c4d8b_20261224), [picture](overview.md#8-measuring-the-other-side)). In [eight hours](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225/summary.md) of repeats no answer was wrong.
- **The other side has to show what it read.** On CAN the controller does so by itself. On SPI and I2C the host mostly runs a small program of ours that sends it back ([what it needs](faq.md#11-what-does-the-measurement-need-from-the-host)).
- **An SD card needs no program of ours on the host.** The chip, in an FPGA, played an SD card on SPI. The host was an STM32G474 with Zephyr's own SD driver and file shell, unchanged. This driver reads a block again when its check sum is wrong, as a CAN controller sends a frame again. From these repeats alone the chip found when the host reads, at 0.664, 1.328 and 2.656 MHz. Each end was within 20 ns of the one that our own host program found. Every byte of the files was right. The driver printed a line "Bad data CRC" for each repeat ([how](board/README.md#an-sd-card-with-no-program-of-ours-on-the-host), [evidence](../evidence/board_sdcard_c16c4d8b_20261226/summary.md)).
- **A debugger that failed, and worked after the chip had searched.** At a JTAG clock of 1.70 MHz our ordinary program answers too late for ARM's probe firmware, and 0 of 100 starts of OpenOCD were right. OpenOCD sends one more reset when its check of the chain goes wrong. From this alone the chip found when the probe reads. After that 100 of 100 starts were right, with nothing changed on the PC or in the probe ([evidence](../evidence/board_dapjfind_c16c4d8b_20261227/summary.md)).
- **A debugger needs none either.** The chip played the debug port of an ARM microcontroller (SWD). OpenOCD and ARM's probe firmware, both unchanged, ask again after a wrong reply. From this the chip found when the probe reads, in 300 searches at 3 clock speeds, within 59 ns of what the probe's own timers had measured ([evidence](../evidence/board_dapfind_c16c4d8b_20261227/summary.md)).
- **How fast.** On the board the program that measured first worked at every host clock that we tried, up to 5.5 MHz. The program of the sealed trials is older and slower: 1.125 MHz on the board, 3.5 MHz in simulation with a longer version ([speeds](../evidence/sim_without_launcher_20261225/README.md#shorter-bits)).
- **The host's clock has to run evenly.** With each bit up to 28 ns longer or shorter, 6 of 12 searches in simulation were more than two steps off at one end, and the chip does not always notice ([tables](../evidence/sim_without_launcher_20261225/README.md#hosts-with-an-uneven-clock)).
- **What others do.** Testers that sweep a receiver's margin and tools that find a CAN node's sampling point are known. Here a device does it to its host, on the working bus ([related work](novelty.md#related-work)). Two other entries to this competition find when another chip reads: `jlsviper/fipe` for I2C in simulation, with both sides on one chip, and Vernier (`danieltyukov/jane-street-protocol-emulator`) for a CAN controller on a board, from the sender's side and more finely than we do ([the measuring idea](novelty.md#the-measuring-idea)). `jlsviper/fipe` also finds the sample point of a UART device in simulation, by changing its own bit rate; here one kind of low pulse, made longer step by step, gives all eight reads and the number of samples in a bit, on hardware ([UART receivers](board/README.md#when-a-uart-receiver-reads-a-bit)).

## How it is built

A PC or a microcontroller loads the programs over SPI. The harts run them. Four helpers save instructions, or do what one instruction every 40 ns cannot:

| Helper | What it does |
|---|---|
| Protocol Block | sends and receives the bits of a frame by itself, with the stuff bits, the line code and the CRC that the program sets. In simulation it runs USB at 12 Mbit/s, 10BASE-T Ethernet, and SPI as controller at 25 MHz; a hart alone reaches 3.125 MHz |
| Edge launcher | predicts the next edge of a clock on a pin, and changes a pin a chosen number of 20 ns steps before or after it ([picture](overview.md#8-measuring-the-other-side)). With it the search takes 274 instructions on one hart; without it, 751 on two. |
| Delay lines | move a change on four of the pins in steps of about 1 ns instead of 20 ns, to place data against a clock. One of their settings is only for USB: it evens out the lengths of the bits |
| Capture memory | records up to 512 changes of the pins and the time between them, like a small logic analyzer |

![The Protocol Block. A hart gives it words to send and takes the words that it received. On the way out a word is shifted out on one to four lanes, then the line rules add stuff bits and look the waveform up in a table. On the way in the line rules undo NRZI and stuffing, and the bits are sampled and shifted in. One bit timing, in whole or half clocks plus a fraction, serves both ways.](fig/chip4_pblock.png)

**Four protocols at the same time.** Each hart has its own turn every 40 ns, so a program keeps its timing whatever runs beside it. Below, one hart searches for the moment at which a host reads, while the other three run UART, I2C and DShot600, a protocol for motors.

![The pins during one reply of the search, 61 microseconds, simulated. Hart 0 plays an SPI device on P0 to P3 and searches. At the same time hart 1 sends on a UART line, hart 2 runs an I2C controller, and hart 3 sends a DShot600 frame. Every edge on P4 to P7 comes at the same clock as without the search, and every reply edge on P1 as when hart 0 runs alone.](fig/wave_search_beside.png)

In simulation, with <!-- num:sb_settings -->137<!-- /num --> different settings of the host, the search gave the same answers as alone, and no edge of the chip came a clock earlier or later ([record](../evidence/search_beside_three_20261226/README.md)); on the FPGA board too, where the fourth hart ran an I2C target in the place of DShot600, the search found both ends within one clock of its run alone and every UART and I2C edge that the chip recorded came at the predicted clock ([board record](../evidence/board_search_beside_c16c4d8b_20261226/summary.md)). It is proved that programs affect each other only through [what they share](architecture.md#what-the-harts-share): the pins, for example, or the memory that two harts have together, where one may wait 40 ns for the other.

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

![Two UART lines, recorded on the FPGA. The other side sends the letter K on P1. In the same time the chip sends the letter H on P0. Each byte has a start bit, eight data bits with the lowest first, and a stop bit. One bit lasts 2 microseconds.](fig/wave_uart.png)

The sending half of [`firmware/uart.pe`](../firmware/uart.pe), with comments added, and its pins, recorded on the FPGA. Each line is one 16-bit instruction of 40 ns, unless it waits ([all instructions](overview.md#5-the-instruction-set)). `twait` ends at an exact moment, so all bits have the same length. **[Change this program in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)** and see the wires.

**The whole chip**

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](fig/chip0_full.png)

**On the die**

![The final layout, 1.72 mm by 0.71 mm: five memories along the lower edge, and above and between them every flip-flop in the color of its block. The edge launcher, near the upper edge, is small.](fig/fig17_die.png)

Process IHP sg13cmos5l, 8x4 tiles, 50 MHz, top module `tt_um_taehyun9999_protocol_emulator`. \
**Why not the PIO of an RP2040?** A PIO has a faster clock, eight state machines and DMA. Here bit stuffing, line codes and CRCs run in hardware that firmware sets up, and the programs cannot disturb each other. The search does not need the launcher, so a PIO may be able to do it too; we did not try ([comparison](faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru)). \
More: [what is new](novelty.md#in-short), [which revision is submitted](revisions.md#the-submitted-design), [the full description](overview.md).

## How it was tested

| Question | Answer | Where |
|---|---|---|
| Does it pass its tests? | <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs with <!-- num:sub_reg_tests -->1473<!-- /num --> tests: none fail, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped for stated reasons. GitHub's machines ran all but one of the runs again, with the same result | [evidence](../evidence/regression_r6_8c316b21_20261225), [GitHub](../evidence/ci_test_all_51777783606) |
| Would the tests notice a mistake? | We put <!-- num:sub_controls_caught -->477<!-- /num --> errors from our own list, one at a time, into copies of the circuit, the firmware and the test settings. The test that we had chosen for each error found it. In the second lottery we had to choose before the first run: 30 of 46 were found, and further tests found the other 16. We also changed the circuit at random in <!-- num:mut5v4_valid -->1650<!-- /num --> ways, one at a time: the tests caught <!-- num:mut5v4_killed -->1363<!-- /num -->, further tests caught <!-- num:mut5v4_later_caught -->200<!-- /num --> of the others, <!-- num:mut5v4_same_all -->75<!-- /num --> are proven to change nothing, and <!-- num:mut5v4_unused -->4<!-- /num --> are in a module that the chip does not use. The last <!-- num:mut5v4_open -->8<!-- /num --> change a detail that no document of ours describes, so we count them as open ([record](mutation.md#fifth-campaign-v4-src-8c316b21)). | [evidence](../evidence/controls_e80d7aa8_20261225), [lottery](flexibility.md#second-draw-round-4-in-the-records) |
| Does it run in hardware? | The inputs of 180 simulated tests were played into the circuit in an FPGA. In 175 the outputs were right. The other 5 count as failed: both sides drive one pin at once, which this replay cannot show. Later the inputs of 121 tests of the 12 protocols that did not exist were played the same way: in 121 the outputs were right in two runs; 9 tests of `inv_cb`, `inv_dp`, `inv_w1` and `inv_w2` were not replayed, because their recordings are too long for the replayer. Of the 5 faster ones 39 tests were played, and all 39 were right in two runs, after a first run that failed by errors of our tools; 7 cannot be played | [130](../evidence/board_v4_8ead8296_20261223/summary.md), [50](../evidence/board_rest1_8ead8296_20261225/README.md), [more](../evidence/board_rest2_8ead8296_20261225/README.md), [last](../evidence/board_rest3_8ead8296_20261226/README.md), [12 invented](../evidence/board_invented_8ead8296_20261227/README.md), [5 faster and `inv_w2`](../evidence/board_fast_second_8ead8296_20261227/README.md) |
| What is proved? | With Yosys, Z3 and ABC: each of the 65,536 instruction words does what the manual says, from any state of the core ([evidence](../evidence/isa_proof_8c316b21_20261227/README.md)). Whatever one hart runs, it cannot change what another one does, or when, except through what they share. No protocol pin is driven until a program is started. The netlist of the final layout behaves like the source. Of 155 errors planted for the other proofs they find 152; the other 3 were [not decided in the time set](#not-done-and-what-failed) | [verification](verification.md#proved-not-proved-and-tried-to-break), [planted errors](verification.md#the-last-verification-of-v4-16-items) |
| Does it fit? | 8x4 Tiny Tapeout tiles at 50 MHz, 81 % of the area filled. Timing in three corners, the precheck and Tiny Tapeout's gate-level test pass in the official GitHub action. It built this source ten times, with the same layout each time. The smallest margins are 1.63 ns for setup and 0.078 ns for hold | [official](../evidence/official_ci_submission_20261226/README.md), [ours](../evidence/layout_v4_local_9cae4381_20261223) |
| Were plans written before the runs? | Yes. <!-- num:ots_proofs -->298<!-- /num --> files, among them the plans, the predictions and the scripts, carry a time stamp from an outside service, OpenTimestamps. It is exact to a few hours, so for short runs only our own logs show the order | [time stamps](verification.md#time-stamps-of-the-records) |

## Real devices

**Judged by hardware that is not ours.** Our own test bench can share a mistake with our own program. So the chip, in the FPGA, exchanged data over wires with the hardware units of one microcontroller, an STM32G474. Our own program starts these units; they find errors by themselves.

![Twelve programs of the chip, each beside the unit of a microcontroller that it talks to and what this unit checks in hardware or sends: UART, Modbus and DMX512 with the serial unit, LIN and smart card with its special modes, CAN with the CAN unit, I2C and SMBus with the I2C unit, SPI with the SPI unit, I2S from the SAI unit, which sends clock, word select and data, SWO from the trace unit on PB3, encoder signals with a counter, a servo pulse with a timer.](board/fig_units_en.png)

In 55 settings of eleven protocols the units found no error, and all data were right. In 22 more runs something was wrong on purpose, and it showed each time ([one of our rules for it was wrong](#not-done-and-what-failed)). All speeds had worked on these wires before ([table](board/README.md#judged-by-hardware-that-is-not-ours), [evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)).

The same list then ran ten more times in 8.3 hours, each time with new data. Of 550 test runs five failed ([what failed](#not-done-and-what-failed), [evidence](../evidence/board_g474_soak_c16c4d8b_20261226/summary.md)).

**Two protocols in one direction only.** The microcontroller also sent SWO trace at up to 500 kbit/s and I2S audio with a bit clock of up to 2 MHz, and the chip only received. In 14 settings nothing was wrong (20,000 SWO packets, 694,690 I2S frames), and in 7 more runs something was wrong on purpose and it showed each time ([table](board/README.md#two-protocols-that-the-chip-only-received), [evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md)).

The real CAN controller also showed a limit that our simulations had not: on a full bus our program always gave way. A changed copy of the program now competes for the bus; the chip stayed as it was ([how](can.md#a-node-that-starts-first-2026-12-26)).

Earlier versions met more devices ([setups and screens](board/README.md#setups-and-screens-of-earlier-versions)).

## Not done, and what failed

- **No silicon yet.** Every hardware result comes from an FPGA. On a made chip the two fixed delays of the search have to be measured again.
- **Three defects in the circuit,** found on 2026-12-27, after the freeze. A line that the edge launcher pulls or releases goes back after one clock (20 ns), if the same hart also writes a pin with a `.h` instruction in the very clock of the launch. A short conflict on a pin can go unreported while the host reads the conflict flags. And when the Protocol Block plays a device, one bit can be wrong after the host has lifted the select line for less than 40 ns. No program here is affected, all three can be avoided, and we left the circuit as it is ([errata](errata.md)).
- **USB on our board.** With the submitted version a PC noticed a new device but could not read it: one of the two USB lines rose too late ([record](../evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)). Our FPGA is damaged, and some of its pins are weak ([measurement](../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)); we have not proved that this is the cause. An earlier version passed before the damage.
- **Long runs of earlier versions.** An 8-hour run stopped after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes at a read of an STM32F446 over SWD, and in a 24-hour SPI run 12 of 1,589,702 transfers were wrong, all within 190 seconds ([counts](../evidence/board_su_spi_weekend_f6e7c3de_20261120/counts.txt)). We have not found either cause ([more](submission_details.md#what-is-not-shown)). The submitted version passed an 8-hour run of six tests in a loop with no outside device connected ([record](../evidence/board_soak_v4_8h_20261223/README.md)), and 8 hours of repeated searches against an STM32G474 with no wrong answer ([record](../evidence/board_k3b_v4_repeat_c16c4d8b_20261225/summary.md)).
- **The 8-hour run against the microcontroller failed.** All 550 test runs had to be right, and five were not, in two of the ten rounds: some of what the chip sent did not arrive, or arrived wrong. Later tests point to our test bench, not to the chip: a second board on the same wires can pull a line low ([measured](../evidence/board_line_voltage_c16c4d8b_20261226/summary.md)), and our program on the microcontroller stopped waiting for one late byte. This run did not record the voltage, so neither is proved ([record](../evidence/board_g474_soak_c16c4d8b_20261226/summary.md#the-rows-that-failed)). A second run, with both likely causes removed, passed: none of 550 test runs had an error ([record](../evidence/board_g474_soak2_c16c4d8b_20261226/summary.md)). That does not take back these five, and it does not prove the cause: ten clean rounds would come about once in nine runs even with nothing corrected.
- **The first FPGA run of the five faster made-up protocols failed.** Of 39 tests 37 gave the outputs of their simulation, two did not, and 8 of 39 input controls missed their prediction. The cause was in our tools: two of them rounded the same moment differently, and the bench for the controls showed another value than the FPGA where two sides drive one wire. An RTL simulation of the same inputs shows the same differences. One of our checks had shown the two tests before the run, and we had not looked ([record](../evidence/board_fast_first_8ead8296_20261227/README.md)). With the tools corrected all 39 passed, in two runs ([second registration](../evidence/board_fast_second_8ead8296_20261227/README.md)). Seven more tests cannot be replayed.
- **The proof about the layout missed its goal.** We planted 15 errors to test it. The proof found 12 in its time limit, two short of the goal that we had set before ([record](verification.md#the-last-verification-of-v4-16-items)). A replay of recorded inputs, added afterwards, shows the other three.
- **A rule of ours was wrong.** One of the 77 rows of the run against the STM32G474 has the verdict FAIL. Two check codes that we had made wrong were right by chance ([record](../evidence/board_g474_units_c16c4d8b_20261226/summary.md#the-row-that-failed)).
- **SPI as a device is slower over our wires than in simulation.** At 1.125 MHz all was right. At 2.25 MHz the answers of the program came one bit late; the Protocol Block was still right there, but not at 4.5 MHz ([wires](board/README.md#judged-by-hardware-that-is-not-ours)). A program that measures its host first was right at every clock that we tried, up to 5.5 MHz ([table](#what-the-found-moment-is-good-for)).
- **An SD card host that pauses after every byte.** Tested at one clock: our first correction failed ([record](../evidence/board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)); a third version passed ([record](../evidence/board_sdcard_third_c16c4d8b_20261227/summary.md)).
- **A web page over a serial line, after a failed run.** The chip answered 47,400 page requests of curl, and Chrome showed its page; the run before had failed, because our script on the PC ended before it had recorded the answer to the last packet ([both](board/README.md#a-web-page-for-chrome)). It is not a full TCP: the chip never sends again by itself, and it closes after one answer. It is no test of Ethernet.
- **Few products of other makers.** Besides the microcontroller, the submitted version met five parts of the FPGA board: a USB serial converter and four I2C parts ([record](../evidence/board_parts_8c316b21_20261227/summary.md)).
- [Every known limit](overview.md#12-limits-and-known-issues)
