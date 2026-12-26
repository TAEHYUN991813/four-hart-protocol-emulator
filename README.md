![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/gds.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/test.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/docs.yaml/badge.svg?branch=submission)

# Four-Hart Protocol Emulator

**A chip with four small processors, called harts. Every bus protocol is a program that you load. When the chip plays a device, it can also find out when the host reads each bit.** \
An entry to the Jane Street Protocol Emulator ASIC Competition, made for [Tiny Tapeout](https://tinytapeout.com). It runs in an FPGA today; there is no silicon yet.

**[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** | **[Video, two minutes](https://taehyun991813.github.io/four-hart-protocol-emulator/#video)** | **[Every claim and its evidence](docs/submission.md)** | **[A longer tour](docs/tour.md)**

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](docs/fig/chip1_flow.png)

- **Flexible.** In simulation the same circuit runs all nine protocols that the competition names, from UART to USB and Ethernet. No block is made for one protocol. Three times we froze the circuit and then let a public random number choose: 14 protocols from our list, and 12 invented for this test. All 26 run, with new programs only.
- **Special.** A probe on the wires shows the edges, but not the moment when the other side reads a bit. This chip finds it. It plays a device and changes its answer a little earlier or later each time. The host sends back what it read, or asks again. The moment is where the wrong bits begin.
- **With software that nobody changed.** Zephyr, an operating system for small devices, read files from the chip as from an SD card. Its driver asks again for a block that it read wrong; from these repeats alone the chip found when the host reads ([how](#how-the-chip-finds-when-the-other-side-reads)).
- **Useful.** After this search the chip answers at the best moment. Over real wires, as an SPI device, it was right at every clock that we tried, up to 5.5 MHz; without the search, up to 4.5 MHz.
- **On real wires.** The chip, in an FPGA, ran 19 protocols with a microcontroller, five of the nine among them. USB failed on our damaged board ([what failed](#not-done-and-what-failed)).

## A protocol is a program

This is the sending half of a UART, [`firmware/uart.pe`](firmware/uart.pe), and below it the wire:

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

![The sending half of the UART program above the letter H on the wire. The instruction low TX makes the start bit, shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop bit. Every bit lasts 2 microseconds, the time that twait waits for.](docs/fig/wave_uart_send.png)

Each line is one instruction and takes 40 ns, unless it waits. `twait` ends at an exact moment, so all bits have the same length. **[Change this program in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)** and watch the wires.

## Can it run a protocol that it was not designed for?

Yes, so far. Three times we froze the circuit and let a public random number choose protocols. For them we wrote only programs and tests.

| Protocols | Who chose them | Result in simulation |
|---|---|---|
| **12 invented for this test** | Each has its own kind of wiring, from our table: one wire, a clock and data, four data wires and so on. The random number chose the speed, the codes, the checks and the special features. An AI agent wrote each protocol down. Of the chip it knew only [one page of limits](heldout/invented/limits.md), for example eight wires and no two changes closer than 200 ns | All 12 pass. A second agent wrote the tests, and we froze them. Then a third wrote the program, in 27 to 94 minutes. Eleven passed at the first full run ([all twelve](heldout/invented/README.md), [an example](heldout/invented/example/README.md)) |
| **14 from our list of <!-- num:heldout_candidates -->28<!-- /num -->** | Two random draws: a pager code, the PlayStation controller, the Amiga keyboard, TCP over Ethernet and ten more | All 14 pass. Seven failed at first: four times our program was wrong, three times our test ([every failure](docs/flexibility.md)) |

**On real wires.** Five of the 14 also ran against a microcontroller, checked by its hardware units or by other people's public code ([evidence](evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)).

**A real bus found a mistake, and a new program repaired it.** On a busy CAN bus our program always let the other side go first; our simulations had not shown this. The new program competes for the bus ([how](docs/can.md#a-node-that-starts-first-2026-12-26)).

**What this does not show.** Speed: the shortest bit of the twelve lasts 800 ns, and our list left out protocols with pulses under 640 ns. Only TCP is faster: it runs on the chip's Ethernet program, which is older than the draw. A third test asks for faster ones, with bits of 110 to 210 ns; its rules are fixed and time-stamped, and it has no result yet ([rules](heldout/invented_fast/README.md)). Three of the 12 programs break a rule of their protocol that no test checks ([which](heldout/invented/README.md#results)). We knew the list of 28 while we finished the circuit. After the first draw the circuit got [four small additions](docs/revisions.md#the-steps). None of the 14 uses them, and the 12 came after them.

**What it cannot run.** Nothing faster than its 50 MHz clock: no high-speed USB, no gigabit Ethernet. RS-485 and CAN need a transceiver ([limits](docs/overview.md#12-limits-and-known-issues)).

The repository has [<!-- num:docs_protocol_pages -->99<!-- /num --> protocol pages](docs/protocols.md), from SpaceWire to Morse code, each with its program and its tests. [Add your own, step by step](docs/first_protocol/README.md).

## The nine protocols that the competition names

All nine run in simulation. The last column is the same circuit in an FPGA. A host starts a transfer; a device answers.

| Protocol | The chip is | Fastest in simulation | On real wires |
|---|---|---|---|
| [UART](docs/uart.md) | sender and receiver | 3.125 Mbaud | 18,400,000 characters, up to 3.125 Mbaud, none wrong ([a later run had errors](#not-done-and-what-failed)) |
| [SPI](docs/spi.md) | host or device | host 25 MHz; device 2.27 MHz when it waits for the clock, 5.9 MHz after the search | device: 40,000 transfers at 1.125 MHz, none wrong; up to 5.5 MHz after the search |
| [I2C](docs/i2c.md) | host, device or listener | 1 MHz, with clock stretching | 7,000 messages, up to 417 kHz, none wrong |
| [CAN 2.0](docs/can.md) | a full node | 500 kbit/s | 35,100 frames, up to 500 kbit/s, none wrong |
| [USB](docs/usb_fs.md) | device | 12 Mbit/s | **failed** on our damaged board; an earlier version worked with a PC |
| [Ethernet, 10BASE-T](docs/ethernet_pb.md) | sender and receiver | 10 Mbit/s | not run; an earlier version, which had an Ethernet circuit, sent 50 of 50 frames to a PC |
| [SWD](docs/swd.md) | host or device | device 1.2 MHz | an earlier version read the ID of a microcontroller, and an ST-LINK read its own |
| [JTAG](docs/jtag.md) | host or device | host 3.125 MHz | an earlier version read two IDs of a microcontroller; one was not as in its manual |
| [PS/2](docs/ps2.md) | host or device | 16.7 kHz, the limit of the standard | keyboard: 6,000 key codes, none wrong |

**Also on real wires:** SMBus, LIN, smart card, DMX512, Modbus, encoder and servo signals (only sent), SWO and I2S (only received), and five of the 26 above.

For the submitted version the other side was an STM32G474. Its hardware units check parity, CRC and acknowledge, and cannot share a mistake with our programs. Our own test code checks the rest, for example on PS/2 ([every run](docs/board/README.md#judged-by-hardware-that-is-not-ours), [the nine, one by one](docs/brief.md)).

## How the chip finds when the other side reads

**The question.** An SPI host reads the data line near its clock edge. How near depends on the host, its settings, its pins and the wires. The device does not know it. How late may it answer? A data sheet gives limits that fit all chips of a type; this chip finds the limit of the one host in front of it.

![Four replies of the chip under the host's clock, each changing from bit 1 to bit 2 at another moment. The time from the host's read of bit 1, the early end, to its read of bit 2, the late end, is shaded and called the window. A reply that changes inside the window is read right; one that changes before or after it is read wrong.](docs/fig/fig00_claim.png)

**The method.** The chip plays the device. It answers again and again, and moves the change between two bits in steps of 20 ns. The change can also come before the clock edge, because the chip predicts the edge. The host sends back what it read. A change too early or too late is read wrong. In between is the window: it begins when the host has read one bit, and ends when it reads the next.

**On CAN no help is needed.** Every receiver answers a frame with one bit, the acknowledge. A controller that does not see this bit sends the frame again. So the chip makes its bit shorter, step by step, until the frame comes again. Now it knows when the controller reads.

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the moment that the chip found against the one set in the controller, from 1.6 to 8 microseconds, all on the line of equal values.](docs/board/fig_can_ack_en.png)

We tried this with the CAN, SPI and I2C controllers of an AMD Zynq, run by AMD's drivers. They sit in the same device as the FPGA, so there were no wires. On [CAN](docs/board/README.md#on-can-the-other-side-needs-no-program) the answer was within 56 ns of the controller's setting in all 7,200 searches. On [SPI](evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md) and [I2C](docs/board/README.md#the-same-search-on-i2c) a script then tried the chip's delays one by one, and the host noted what it read right. Both ways agreed within 20 ns. On I2C the late end was in reach at only 7 of 72 clock speeds.

**An SD card's host helps without knowing it.** Its driver checks every block of 512 bytes and reads it again when the check sum is wrong. The chip took the place of the card. The host, a microcontroller, ran Zephyr with its driver unchanged. From these repeats alone the chip found when the host reads, at 0.664, 1.328 and 2.656 MHz. Every byte of the files was right; the driver printed a line for each repeat ([record](evidence/board_sdcard_c16c4d8b_20261226/summary.md)).

**Is the answer right?** A microcontroller ran a host program of ours that can read at any moment. It chose a secret moment and printed a SHA-256 hash of it. The chip searched, over real wires, and gave its answer. Only then did the microcontroller show the secret. We did this 10,000 times. In 612 of these trials the hash was of a wrong moment on purpose, and the check noticed every one. In the other 9,388 the answer was off by 6 ns on average and 29 ns at worst.

These trials left out reads close to the rise of the clock, where most SPI hosts read. In 5,000 more trials we took only those. All 343 wrong hashes were noticed again. In the other 4,657 the answer was up to 85 ns too late, 26 ns off on average. The host did read such late changes right, probably because the rising clock lifts the reply line. So the window still matched what the host read, in all 15,000 trials, and a device needs no more. Two fixed delays of the wires and pins were calibrated before, in 64 trials with known moments ([both runs](docs/board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it)).

![Left: the first run, 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run the answers are 6 ns off on average, as often too early as too late. In the second run, with reads close to the rise of the host's clock, they are 26 ns off on average, most of them too late.](docs/fig/fig_two_sealed_runs.png)

**What is it good for?** A program that waits for the clock edge answers 100 to 120 ns after it: sometimes too late at 2.25 MHz, always at 3.0 MHz. After the search the chip answers before the edge, in the middle of the window, and nobody has to tune it by hand. Wrong reads out of 2,000, over the same wires ([evidence](evidence/board_selftune_c16c4d8b_20261226/README.md)):

| Clock of the host | Waits for the clock | Answers half a bit early | Searches first |
|---|---:|---:|---:|
| 1.125 MHz | 0 | 0 | 0 |
| 2.25 MHz | 459 | 0 | 0 |
| 3.0 MHz | 2,000 | 0 | 0 |
| 4.5 MHz | 2,000 | 52 | 0 |
| 5.5 MHz | not run | not run | 0 |

The chip's shifter, which also answers half a bit early, was right up to 4.5 MHz.

**Limits.** On I2C, and on SPI with most hosts, the host needs a small program that sends back what it read. Its clock must run evenly. Over real wires we found the read moment on SPI only. The 15,000 trials ran at 0.6 to 1.1 MHz, with an earlier version of the search. A hardware SPI unit answers faster than our programs (the data sheet of the STM32G474 allows 41 MHz as a device), but it does not tell when its host reads.

**What is new?** Test equipment and CAN tools can find such limits too. An SD host tunes its read to the card; here the device tunes its answer to the host. Two other entries find such a moment: one for I2C in simulation, and one for CAN on a board, from the sender's side and more finely than we do ([related work](docs/novelty.md#the-measuring-idea)).

## How it is built

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](docs/fig/chip0_full.png)

A hart runs one instruction every 40 ns. For what is faster, four helpers stand beside the harts:

| Helper | What it does |
|---|---|
| Protocol Block | sends and receives the bits of a frame by itself; the program sets the stuffing, the line code and the CRC. In simulation it runs USB and Ethernet, and SPI at 25 MHz; a hart alone reaches about 3 MHz |
| Edge launcher | predicts the next clock edge of the other side and changes a pin before or after it |
| Delay lines | move a change on four of the pins in steps of about 1 ns |
| Capture memory | records 512 pin changes with their times |

**One block instead of four.** Earlier versions had special circuits for USB, Ethernet, RMII and SpaceWire. We removed all four; the Protocol Block does their work ([the steps](docs/revisions.md#the-steps)).

**Four protocols at the same time.** Each hart has its own turn every 40 ns. While one hart searched for a read moment, the others ran UART, I2C and DShot600, a protocol for motors. No edge moved, not even by one clock ([simulation](evidence/search_beside_three_20261226/README.md)); on the board, the answers beside UART and I2C were within one step (20 ns) of those alone ([record](evidence/board_search_beside_c16c4d8b_20261226/summary.md)).

![The pins during one reply of the search, 61 microseconds, simulated. Hart 0 plays an SPI device on P0 to P3 and searches. At the same time hart 1 sends on a UART line, hart 2 runs an I2C controller, and hart 3 sends a DShot600 frame. Every edge on P4 to P7 comes at the same clock as without the search, and every reply edge on P1 as when hart 0 runs alone.](docs/fig/wave_search_beside.png)

**Why not the PIO of an RP2040?** It has a faster clock, eight state machines and DMA. Here stuffing, line codes and CRC run in hardware that the program sets up, and a launcher predicts the next clock edge. The search could run on a PIO too. Here the launcher makes it short: 274 words of program on one hart. Without it the chip needs [751 words on two harts](docs/board/README.md#the-same-test-without-the-launcher) ([comparison](docs/faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru)).

![The final layout, 1.72 mm by 0.71 mm: five memories along the lower edge, and above and between them every flip-flop in the color of its block. The edge launcher, near the upper edge, is small.](docs/fig/fig17_die.png)

The final layout: IHP sg13cmos5l, 8x4 tiles, 50 MHz ([full description](docs/overview.md)).

## The chip in an FPGA, seen in Vivado

There is no silicon yet, so every hardware test runs the circuit in an FPGA, at 50 MHz. Vivado is the design tool of this FPGA. Here it shows the submitted version, in the colors of the layout above.

![The Vivado window with the submitted version inside the FPGA. On the left the list of its blocks. In the middle the FPGA, with the blocks of the chip in color: the two cores, their two Protocol Blocks, the memories and, small and red, the launcher; beside them Vivado's own logic analyzer. Below, the timing summary: all timing constraints are met, with 4.019 ns to spare at 50 MHz.](docs/board/vivado_v4_device.png)

Vivado also records the pins while the chip runs. Below, the submitted version is an SPI device, and a host reads it for the first time. **1:** at first the program reacts to each clock edge, and the data changes 100 ns later. **2:** after 35 clocks the edge launcher has learned the clock and predicts its edges; now the data changes within 20 ns ([about both screens](docs/board/README.md#the-submitted-version-seen-in-vivado)).

![The Vivado window with a recording of one SPI transfer of 40 clocks: chip select, clock and data of the host, and the data of the chip. Two parts are enlarged. In the first, the data of the chip changes 100 ns after the falling clock edge. In the second, near the end, it changes 20 ns after it.](docs/board/vivado_v4_launcher.png)

Earlier versions of the chip ran on the same board with real devices. From top to bottom: the wiring, the pins recorded in Vivado, and what the other side saw. Click a picture to enlarge it ([more](docs/overview.md#board-demonstration-earlier-rtl-against-real-devices)).

| [SWD](docs/overview.md#swd-the-chip-reads-an-stm32g474): the chip reads a microcontroller | [USB](docs/overview.md#usb-a-pc-enumerates-the-chip): a PC recognizes the chip | [CAN](docs/overview.md#can-the-chip-and-the-kd240-at-500-kbits): frames to and from another board | [Ethernet](docs/overview.md#10base-t-a-pc-network-card-receives-the-chip): a PC receives frames | [SPI](docs/overview.md#spi-the-shift-unit-against-an-stm32g474-at-125-mhz): 32 bytes to a microcontroller |
|---|---|---|---|---|
| <img src="docs/board/setup_swd.png" width="200" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up."> | <img src="docs/board/setup_usb.png" width="200" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device. J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> | <img src="docs/board/setup_can.png" width="200" alt="CAN setup: this chip, in an FPGA board (ZCU104), sends TXD from J55-2 and receives RXD on J55-4 through a CAN transceiver, whose CANH and CANL go to a KD240 board, the other CAN node, at 500 kbit/s."> | <img src="docs/board/setup_eth.png" width="200" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card."> | <img src="docs/board/setup_su_spi.png" width="200" alt="SPI setup: this chip, in an FPGA board (ZCU104), is the SPI master at 12.5 MHz. Data out goes from J55-5 to PA7 of an STM32, data in comes from PA6 to J55-7, and the clock goes from J55-8 to PA5."> |
| <img src="docs/board/swd_host_ila.png" width="200" alt="Vivado ILA of an SWD read by the chip"> | <img src="docs/board/usb_ila.png" width="200" alt="Vivado ILA of a USB transaction"> | <img src="docs/board/can_ila.png" width="200" alt="Vivado ILA of a CAN frame sent by the chip"> | <img src="docs/board/eth_ila.png" width="200" alt="Vivado ILA of a 10BASE-T frame"> | <img src="docs/board/su_spi_ila.png" width="200" alt="Vivado ILA of an SPI transfer by the Protocol Block, then called shift unit"> |
| <img src="docs/board/swd_host_cubeprogrammer.png" width="200" alt="STM32CubeProgrammer reads the same ID, 0x20036469, at 0xE0042000"> | <img src="docs/board/usb_wireshark.png" width="200" alt="Wireshark on the PC shows the device descriptor that the chip sent"> | <img src="docs/board/can_wireshark.png" width="200" alt="Wireshark on the KD240 shows the frames of both sides"> | <img src="docs/board/eth_wireshark.png" width="200" alt="Wireshark on the PC shows 20 UDP frames from the chip"> | The microcontroller printed the right 32 bytes, 30 times of 30. |

## How it was tested

| Question | Answer |
|---|---|
| Do the tests pass? | <!-- num:sub_reg_tests -->1,473<!-- /num --> tests in <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs: none fails, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped for stated reasons ([evidence](evidence/regression_r6_8c316b21_20261225), [238 of the runs again on GitHub](evidence/ci_test_all_51777783606)) |
| Would they see a mistake? | We put <!-- num:sub_controls_caught -->477<!-- /num --> mistakes into copies of the circuit, the programs and the test settings. All were found ([evidence](evidence/controls_e80d7aa8_20261225)). In a harder trial, tests written before the programs found 30 of 46 mistakes, and tests added later found the other 16 ([lottery](docs/flexibility.md#second-draw-round-4-in-the-records)). In a random sample of <!-- num:mut5v4_valid -->1,650<!-- /num --> changes to the circuit, the tests caught <!-- num:mut5v4_killed -->1,363<!-- /num --> (<!-- num:mut5v4_raw_pct -->82.6<!-- /num --> %), <!-- num:mut5v4_equivalent -->19<!-- /num --> were proven to behave as before and <!-- num:mut5v4_survived -->268<!-- /num --> were not caught: a lower bound ([evidence](evidence/mutation_v4_042dc351_20261227)) |
| Do others understand the chip? | 48 of the 60 wire decoders of sigrok, a public program for logic analyzers, read what the chip sends, seven of them not at the protocol's own speed ([all 60](heldout/sigrok_list/README.md)) |
| Does the circuit work in hardware? | We played the inputs of 180 simulated tests into an FPGA. 175 gave the right outputs. The other five count as failed: there both sides drive one pin at once, and this replay cannot show that ([evidence](docs/submission.md#8-the-design-runs-on-an-fpga-at-50-mhz)) |
| What is formally proved? | A hart cannot change what another one does, or when, except through what they share. No protocol pin is driven before a program starts. After a reset, the netlist of the final layout does the same as the source; the memories were left out on both sides ([verification](docs/verification.md#proved-not-proved-and-tried-to-break)) |
| Does it fit? | Yes. 81 % of the area is filled, and the timing holds at 50 MHz ([layout](docs/overview.md#11-physical-implementation)). The official flow of Tiny Tapeout passes, with its precheck and its gate-level test ([official](evidence/official_ci_submission_20261226/README.md)) |

Before each hardware run that counts we wrote down what it had to show, and a public service time-stamped the text ([how](docs/verification.md#time-stamps-of-the-records)).

## Not done, and what failed

- **No silicon.** Every hardware result comes from an FPGA. On silicon the two fixed delays must be measured again.
- **Two defects in the circuit,** found after the freeze. A line that the edge launcher pulls or releases goes back after 20 ns, if the program also writes a pin with a `.h` instruction in the very same clock. And a short conflict on a pin can go unreported while the host reads the conflict flags. No program here is affected, and both can be avoided ([errata](docs/errata.md)).
- **USB.** A PC noticed the submitted version but could not read it: one USB line rose too late. Our FPGA is damaged and some pins are weak; we have not proved that this is the cause. An earlier version worked before the damage ([record](evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)).
- **Five of 550.** Eleven protocols ran for eight hours against a microcontroller. In five of 550 test runs some UART or SPI data of the chip was lost or wrong. Later tests point to our test bench: a second board on the same wires can pull a line low. This is not proved ([record](evidence/board_g474_soak_c16c4d8b_20261226/summary.md#the-rows-that-failed)). A second run began on 2026-12-26; its result will be told here, whatever it is.
- **No finished products.** Over real wires the submitted version worked only with a microcontroller. Earlier versions also worked with a PC and an ST-LINK ([more](docs/board/README.md#setups-and-screens-of-earlier-versions)).
- **More failures,** also of earlier versions: [the longer tour](docs/tour.md#not-done-and-what-failed), [every known limit](docs/overview.md#12-limits-and-known-issues).

## Try it

**In your browser:** [hide two numbers and let the chip find them](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/). It runs the chip's Verilog, translated to JavaScript.

![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](docs/demo/search.gif)

**On your computer:**

```sh
git clone --depth 1 https://github.com/TAEHYUN991813/four-hart-protocol-emulator    # about 160 MB
cd four-hart-protocol-emulator

# one second, only Python: open the 10,000 secrets and count the trials again
E=evidence/board_known_answer_c16c4d8b_20261225
python3 $E/tools/recount.py $E/run/run_main/vcp.txt.gz

# simulate the chip (Ubuntu 22.04 or 24.04)
sudo apt-get install -y git make python3 python3-pip python3-venv iverilog
python3 -m venv ~/pe-venv && . ~/pe-venv/bin/activate
pip install -r test/requirements.txt
python3 tools/ci_shards.py run test_su    # the tests of the Protocol Block, about two minutes
(cd test && make -B)                      # the chip's main test, 19 tests, about 14 minutes
```

[Every claim, with its command and its time](docs/claims.md).

## More

[Every page, in groups](docs/README.md) | [questions and answers](docs/faq.md) | [how AI tools were used](docs/ai-use.md)

Apache License 2.0 ([`LICENSE`](LICENSE)). [Third-party files](THIRD_PARTY.md). [Local paths and names removed for publication](REDACTIONS.md).
