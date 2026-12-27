# The chip in ten minutes

What the chip does, what is new in it, how we know that it works, and what failed. The links lead to the records; you need no other page.

The chip has four small processors, called harts, and eight pins. A bus protocol is a program that you load into it.

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](fig/chip1_flow.png)

A program can also do what a normal bus controller cannot. This page starts with such a case. Two terms: the *host* starts a transfer and usually sends the clock, and the *device* answers.

## A question that a probe cannot answer

The device puts one bit on the data line for each clock, and the host reads the line once per bit. At which moment? That depends on the host's circuit, its settings, its pins and the wires. A probe does not show it: it shows when a line changes, not when somebody reads it.

This moment decides whether the device's answer is read right. On our board a microcontroller wrote four random bytes into a small memory and read them back, 2,000 times at each speed. The memory was our chip with a simple program: wait until the clock falls, then put out the next bit.

| Clock of the host | 1.125 MHz | 2.25 MHz | 3.0 MHz |
|---|---:|---:|---:|
| Wrong reads of 2,000 | 0 | 459 | 2,000 |

The next bit leaves the chip 100 to 120 ns after the clock falls and needs about 100 ns more through pins and wires. At 2.25 MHz the host reads 222 ns after the clock falls: sometimes the bit is late. At 3 MHz it reads after 167 ns: the bit is always late. A data sheet tells how late a bit may come for all parts of a type, at every temperature. It does not tell where the limit of this one host is, with these wires.

Can the device find out?

## Answer again and again, and watch the host

The chip plays the device and answers many times. Each time it changes the data line at another moment, in steps of 20 ns. A change at a good moment is read right. A change that comes too early or too late is read wrong.

![Four replies of the chip under the host's clock, each changing from bit 1 to bit 2 at another moment. The time from the host's read of bit 1, the early end, to its read of bit 2, the late end, is shaded and called the window. A reply that changes inside the window is read right; one that changes before or after it is read wrong.](fig/fig00_claim.png)

The good moments form a window. It begins when the host has read one bit, and ends when it reads the next. So the two ends of the window *are* the moments that we want.

The chip must learn whether an answer was read right. The host tells it, in one of three ways:

| Host | How the chip knows |
|---|---|
| **CAN** controller, with its maker's driver | Every receiver of a frame sends one bit, the acknowledge. A controller that does not see it sends the frame again |
| **SD card** host: the driver of Zephyr, an operating system for small devices, not one line changed | It asks again for a block whose check sum is wrong |
| Most **SPI** and **I2C** hosts | A small program of ours on the host sends back what it read |

The CAN case is the simplest to see. The chip makes its acknowledge bit shorter, step by step, until the frame comes again. Then it knows when the controller reads:

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the moment that the chip found against the one set in the controller, from 1.6 to 8 microseconds, all on the line of equal values.](board/fig_can_ack_en.png)

## The hard part: change the line before the clock edge

To find the early end, the chip has to change its line *before* the clock edge that belongs to the change. A program that waits for the edge cannot do this.

So the chip has a small block, the **edge launcher**. It measures the time between the clock edges of the host and predicts the next one. A program needs two instructions for it: `pelsel` chooses the clock line, and `plaunch` asks for a pin change, some steps before or after the next edge.

![The Vivado window with a recording of one SPI transfer of 40 clocks: chip select, clock and data of the host, and the data of the chip. Two parts are enlarged. In the first, the data of the chip changes 100 ns after the falling clock edge. In the second, near the end, it changes 20 ns after it.](board/vivado_v4_launcher.png)

This is a recording from the board. At first the program places the changes, 100 ns after the clock edge. After 35 clocks the launcher has learned the clock. Here it was told to aim at the edge itself, and it changes the data within 20 ns of it; in a search it aims before the edge too.

The launcher takes 2.7 % of the chip's logic. A program that only counts clocks found the same window on the board, but it needs 751 words on two harts. With the launcher it is 274 words on one ([comparison](overview.md#with-and-without-the-launcher)).

## Is the answer true?

How do you check a tool that measures what nobody can see? We wrote a host program that can read at any moment, and let it keep a secret:

1. The host draws the length of its bit and the moment of its read at random, and prints a SHA-256 hash of them.
2. The chip searches and gives its answer.
3. Only then does the host show its numbers. Anybody can check them against the hash.

We did this 10,000 times over real wires. In 612 trials the hash was of false numbers, on purpose: the comparison noticed every one, and no other trial. In the 9,388 others the chip was off by 6 ns on average and by 29 ns at worst. Two fixed delays, from wires, pins and the host's read path, had been measured before in 64 open trials and are taken off. So the answer follows the host's moment one for one; how long these delays are, the test does not show.

Most SPI hosts read close to the rise of the clock, and such reads were missing. In 5,000 more trials with only such reads the late end came out up to 85 ns too late, and the answer was off by 26 ns on average. Here a bit that came just after the read was still read right; we think that the rising clock lifts the data line. The early end stayed exact, within 31 ns in every trial. And in all 15,000 trials the chip knew without a mistake which answers the host had read right ([both runs](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it)).

![Left: the first run, 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run the answers are 6 ns off on average, as often too early as too late. In the second run, with reads close to the rise of the host's clock, they are 26 ns off on average, most of them too late.](fig/fig_two_sealed_runs.png)

Then came hosts that we did not make. Only the CAN controller has its moment in a register; the others are compared with a slow sweep:

| Host | How often | How far off |
|---|---|---|
| CAN controller of an AMD Zynq, AMD's driver | 7,200 searches, 72 settings | within 56 ns of the moment that is set in its registers ([record](../evidence/board_can_sp_27f8cb46_20261225/summary.md)) |
| I2C controller of the same Zynq, AMD's driver | 7,200 searches, 72 clock speeds | the read moment within 20 ns of a slow sweep in which the host judged every step ([record](../evidence/board_i2c_window_27f8cb46_20261225/summary.md)) |
| SPI controller of the same Zynq, AMD's driver | 2 clock speeds | both ends within 20 ns of such a sweep ([record](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)) |
| SD card host, Zephyr on a microcontroller, over wires; the card speaks SPI | 3 clock speeds | both ends within 20 ns of what a host program of ours found, and every byte of the files right ([record](../evidence/board_sdcard_c16c4d8b_20261226/summary.md)) |

## What it is good for

After the search the chip puts its change into the middle of the window. Wrong reads of 2,000, same memory, same wires ([record](../evidence/board_selftune_c16c4d8b_20261226/README.md)):

| Clock of the host | Waits for the clock | Answers half a bit early | The same, by the chip's shifter circuit | Searches first |
|---|---:|---:|---:|---:|
| 2.25 MHz | 459 | 0 | not run | 0 |
| 3.0 MHz | 2,000 | 0 | 0 | 0 |
| 4.5 MHz | 2,000 | 52 | 0 | 0 |
| 5.0 MHz | not run | not run | 504 | 0 |

With the search the chip was right at 5.5 MHz too, the fastest that we tried. The speed comes from the launcher: one setting, 80 ns before the clock falls, lies in all these windows. The search finds such a setting by itself, if the host's clock runs evenly. A hardware SPI unit is faster (up to 41 MHz), but does not tell when its host reads.

**What is not new.** Moving an edge until something fails is an old idea. Test equipment and CAN tools do it. So do two other entries to this competition: one for I2C in simulation, and one for a CAN controller on a board, as the sender of the frames and more finely than we do.

**What we found nowhere else.** A device that finds when its own host reads, on SPI, I2C or the bus of an SD card, on real hardware, and then places its answers by it ([what we searched](novelty.md)).

**UART receivers, too.** This part is not new as an idea: another entry finds the sample point of a UART device in simulation, by changing its own bit rate. Our chip does it on hardware. It sends one low pulse and makes it longer step by step; the characters that come back tell when each bit is read, and how often the receiver looks. As a check of the method, it found the reads of an STM32G474 where the manual puts them: 320 reads, an early and a late end of each, all within 40 ns. The FT4232H converter of the board is a finished part whose data sheet does not say it. It samples the line 10 times in each bit, and sample 5, 40 % into the bit, decides ([how](board/README.md#when-a-uart-receiver-reads-a-bit)).

## One chip, many protocols

The search is only one program. No block of the chip is made for one protocol. Each hart runs one instruction every 40 ns, whatever the other harts do. An instruction sets a pin, shifts out a bit or waits for an exact moment; the sending half of a UART is twelve of them. For fast buses there is the **Protocol Block**. It moves the bits of a frame by itself, and the program sets its rules for bit stuffing, line code and check sum.

In simulation the chip runs all nine protocols that the competition names, up to USB at 12 Mbit/s and Ethernet at 10 Mbit/s. But we knew these nine while we built it. So three times we froze the circuit and let a public random number choose others:

- **14 protocols from our list of <!-- num:heldout_candidates -->28<!-- /num -->,** among them a pager code, the PlayStation controller and TCP. We knew the list while we finished the circuit, and after the first draw the circuit got four small additions; none of the 14 uses them. All 14 run, with new programs only. Seven failed at first: four times the program was wrong, three times our test ([every failure](flexibility.md)).
- **12 protocols that did not exist.** Each has its own wiring; [Slowtail](../heldout/invented/inv_w2/spec.md) has one wire each way and a time stamp in each frame. The random number drew the rest from our table, and three AI agents worked as the picture shows. All 12 pass, after 27 to 94 minutes of programming ([all twelve](../heldout/invented/README.md), [one with its waveform](../heldout/invented/example/README.md)). For eight of them other agents, who saw the texts and the wiring but nothing of the chip's programs, wrote the other side for a microcontroller. An agent who knew these programs built the bench, and changed some waits after the first runs. The two sides met on real wires: 4,000 exchanges, 928 of them with a mistake made on purpose, and in every one the chip did what the text says ([how](board/README.md#protocols-that-did-not-exist-on-real-wires)).

![Five numbered steps from left to right. The circuit is frozen before step 1. 1: a public random number draws the features: speed, codes, checks and special rules. 2: AI agent A writes the protocol; it sees one page of limits, not the chip. 3: AI agent B writes the tests; it sees the protocol and the test bench. Then the tests are frozen. 4: AI agent C writes the program; it sees the protocol, the tests and the chip's manual. 5: all tests run again on the frozen circuit, and they must notice mistakes planted on purpose.](fig/invented_flow.png)

People who never saw our tests wrote the wire decoders of sigrok, a public program for logic analyzers. Of its 60 wire decoders, 48 read what the chip sends; seven of these protocols do not run at their own speed ([all 60](../heldout/sigrok_list/README.md)).

## What was wrong, and what showed it

Each of these mistakes had got through all the tests that we had at the time.

| Mistake | What showed it |
|---|---|
| On a busy CAN bus our program always let the other side go first | A real CAN controller on the wires. Our simulations had always made both sides start together. A new program competes for the bus ([how](can.md#a-node-that-starts-first-2026-12-26)) |
| Our SD card program can take a wrong block for a right one, if the host pauses for 100 ns after each byte | A simulation of such pauses. On the board the fault did not appear in 9 test runs with such a host. But another test run failed: with a host that pauses longer, after every byte, the search did not work, and the driver had to read 214 of 268 blocks again ([simulation](../evidence/board_sdcard_c16c4d8b_20261226/summary.md#what-this-run-does-not-show), [board](../evidence/board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)) |
| Our proof that harts cannot disturb each other missed six of 57 faults | We had planted the faults to test the proof. The proof tool looked for them from the start of the chip, when some parts were not yet in use. Started later, it found these, and all 63 of a longer list ([record](../evidence/noninterference_8c316b21_20261225/README.md)) |
| Three small defects in the frozen circuit: in rare cases a pin write undoes a launch, a short conflict on a pin is not reported, or one bit is wrong after a very short select pulse | New tests, written after random changes to the circuit had gone unnoticed. All three can be avoided, so we left the circuit as it is ([errata](errata.md)) |

This is why we test the tests as well as the chip:

- **None of <!-- num:sub_reg_tests -->1,473<!-- /num --> tests fails,** in <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs; <!-- num:sub_reg_skip -->38<!-- /num --> are skipped, for stated reasons. After a reset, the netlist of the final layout is proven to do the same as the source, with the memories left out on both sides.
- **Planted mistakes.** We put <!-- num:sub_controls_caught -->477<!-- /num --> into copies of the circuit, the programs and the test settings. All were found.
- **Random changes.** We changed the circuit at random in <!-- num:mut5v4_valid -->1,650<!-- /num --> ways, one at a time. The tests caught <!-- num:mut5v4_killed -->1,363<!-- /num -->. Then we took the others one by one: further tests caught <!-- num:mut5v4_later_caught -->200<!-- /num -->, <!-- num:mut5v4_same_all -->75<!-- /num --> are proven to change nothing, and <!-- num:mut5v4_unused -->4<!-- /num --> are in a module that the chip does not use. The last <!-- num:mut5v4_open -->8<!-- /num --> change a detail that no document of ours describes, so we count them as open ([record](mutation.md#fifth-campaign-v4-src-8c316b21)). The three defects in our own circuit were found on the way.
- **Rules before results.** Before a hardware run that counts, we write down what it must show, and a public service time-stamps the text. For short runs its proof is dated after the run; there the order rests on our word. A failure stays a failure, and the next list has some.

## What it cannot do, and what failed

- **There is no silicon yet.** Every hardware result comes from the circuit in an FPGA.
- **Few outside partners.** Over real wires the final version has met a microcontroller, with 19 protocols, five of them among the nine, and with eight of the 12 that did not exist before. It also worked with the USB serial converter of the FPGA board and with four of its I2C parts: a memory, a power meter, a port expander and a switch ([record](../evidence/board_parts_8c316b21_20261227/summary.md)). Ethernet, SWD and JTAG met real devices with earlier versions.
- **USB failed.** A PC noticed the final version but could not read it. One USB line rose too late. Our FPGA is damaged; that this is the cause is likely, not proved. An earlier version worked before the damage.
- **Five of 550 test runs had errors,** in eight hours with eleven protocols. Our test bench is the likely cause, not proved. A second run without the likely causes had no error in 550 test runs ([record](../evidence/board_g474_soak2_c16c4d8b_20261226/summary.md)). This proves no cause: the five came in two of ten rounds, so even with nothing corrected about one run in nine is clean by chance. The five errors stand.
- **The 12 new protocols are slow.** Their page of limits keeps two changes 200 ns apart, and the shortest bit lasts 800 ns. Three programs break a rule that no test checks.
- **The search has limits.** The host's clock must run evenly, and most SPI and I2C hosts need our small program. The 15,000 trials ran at 0.6 to 1.1 MHz, with an earlier version of the search. The controllers of the Zynq sit in the same device as the FPGA. Over real wires we found the read moment on SPI and of two UART receivers, and on I2C only how early the host allows a change.

## Try it

- **In the browser:** [hide two numbers and let the chip find them](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/), [change a program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html) and watch the wires, or [see 48 protocols](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html). All three run the chip's own Verilog, translated to JavaScript.
- **On your computer:** the [README](../README.md#try-it) has the commands. One opens the 10,000 secrets and counts the trials again, in one second; another counts the main numbers of the README again from the logs.
- **With a protocol of your own:** you write a page or two of text, your coding agent writes the tests and the program, and one command says whether the chip runs it ([how](your_protocol/README.md)). In our trial an AI agent in the role of a judge made up a hard one, with four wires each way and no clock. A second agent wrote the tests, a third the program in 30 minutes, and all ten tests pass ([trial](../evidence/your_protocol_trial_8c316b21_20261227/README.md)).
- **To look for mistakes:** [every claim, with its evidence and its limits](submission.md).
