# The chip in ten minutes

What the chip does, what is new in it, and how we know that it works. \
The links lead to the records; you need no other page.

The chip has four small processors, called harts, and eight pins. \
A bus protocol is a program that you load into it.

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](fig/chip1_flow.png)

Can it run a protocol that it was not designed for? \
Yes: after we had frozen the circuit, a public random number chose 31, and 17 of them were made up for this test. \
All 31 run in simulation with new programs only, and 13 also ran over real wires ([how, and on which circuit](#one-chip-many-protocols)).

A program can also do what a normal bus controller does not do. \
This page starts with such a case. \
Two terms: the *host* starts a transfer and usually sends the clock, and the *device* answers.

## A question that a probe cannot answer

The device puts one bit on the data line for each clock, and the host reads the line once per bit. \
At which moment? \
That depends on the host's circuit, its settings, its pins and the wires. \
A probe does not show it: it shows when a line changes, not when somebody reads it.

This moment decides whether the device's answer is read right. \
On our board the chip played a small memory: a microcontroller wrote four random bytes into it and read them back, 2,000 times at each speed. \
The chip's program was simple: wait until the clock falls, then put out the next bit.

| Clock of the host | 1.125 MHz | 2.25 MHz | 3.0 MHz |
|---|---:|---:|---:|
| Wrong reads of 2,000 | 0 | 459 | 2,000 |

The next bit leaves the chip 100 to 120 ns after the clock falls. \
A 1 needs about 100 ns more to arrive: the pins of our FPGA board that we measured lift a line only halfway, and a resistor does the rest ([measured](../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)). \
At 2.25 MHz the host reads 222 ns after the clock falls: sometimes the bit is late. \
At 3 MHz it reads after 167 ns: the bit is always late. \
So these limits belong to this board; on pins that lift the line fully the simple program may work at faster clocks. \
A data sheet tells how late a bit may come for all parts of a type, at every temperature. \
It does not tell where the limit of this one host is, with these wires.

Can the device find out?

## Answer again and again, and watch the host

The chip plays the device and answers many times. \
Each time it changes the data line at another moment, in steps of 20 ns. \
A change at a good moment is read right. \
A change that comes too early or too late is read wrong.

![Four replies of the chip under the host's clock, each changing from bit 1 to bit 2 at another moment. The time from the host's read of bit 1, the early end, to its read of bit 2, the late end, is shaded and called the window. A reply that changes inside the window is read right; one that changes before or after it is read wrong.](fig/fig00_claim.png)

The good moments form a window. \
It begins when the host has read one bit, and ends when it reads the next. \
So the two ends of the window *are* the moments that we want.

The chip must learn whether an answer was read right. \
The host shows it, in one of these ways:

| Host | How the chip knows |
|---|---|
| **CAN** controller, with its maker's driver | Every receiver of a frame sends one bit, the acknowledge.<br>A controller that does not see it sends the frame again |
| **SD card** host: the driver of Zephyr, an operating system for small devices, not one line changed | It asks again for a block whose check sum is wrong |
| **OpenOCD**, a program that debugs microcontrollers, with ARM's debug probe, neither changed | After a wrong reply it sends one more reset |
| Most **SPI** and **I2C** hosts | A small program of ours on the host sends back what it read |

The CAN case is the simplest to see. \
The chip makes its acknowledge bit shorter, step by step, until the frame comes again. \
Then it knows when the controller reads:

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the moment that the chip found against the one set in the controller, from 1.6 to 8 microseconds, all on the line of equal values.](board/fig_can_ack_en.png)

## The hard part: change the line before the clock edge

To find the early end, the chip has to change its line *before* the clock edge that it normally waits for. \
A program that waits for the edge cannot do this: it has to predict the edge. \
A program can do so by counting clocks, but that makes it long. \
So the chip has a small block for it, the **edge launcher**, which measures the time between the clock edges of the host and predicts the next one. \
A program needs two instructions for it: `pelsel` chooses the clock pin and its edge, and `plaunch` asks for a pin change, some steps before or after the next edge.

![Two Vivado recordings of the same SPI transfer at 4.5 MHz, a few clocks each. Left, before the search: the chip changes its data 120 ns after the clock falls, just after the microcontroller reads at the rising edge, so it reads 1F CE 1F 3E instead of BF 9E 1F 7E. Right, after the search: the chip changes its data 60 ns before the clock falls, long before the next read, and C9 F6 F1 1C comes back right.](board/vivado_v4_search.png)

These are two recordings from the board, with an SPI clock of 4.5 MHz (SCK). \
Left, the simple program: it waits for the clock to fall and changes the line (MISO) 120 ns later. \
By then the host has read, and it gets wrong bytes. \
Right, after the search: the launcher changes the line 60 ns *before* the clock falls, and the host reads right. \
Where the middle of the window lies depends on the host; for this one it is before the fall. \
The launcher needs about 35 clocks to learn a new clock, and it keeps it for the next transfers.

What the launcher saves is program. \
We wrote the same search without it, with a program that counts the chip's own clock from one edge of the host to the next. \
On the board the two took turns at 0.6 to 1.1 MHz, and both were right in all of their 5,000 hidden settings. \
Without the launcher the search takes 751 words (a word holds one instruction) on two harts, and with it 274 words on one ([comparison](overview.md#with-and-without-the-launcher)). \
The launcher takes 2.7 % of the chip's logic.

## Is the answer true?

How do you check a tool that measures what nobody can see? \
We wrote a host program that can read at any moment, and let it keep a secret:

1. The host draws the length of its bit and the moment of its read at random, and prints a SHA-256 hash of them and of a random number of 12 bytes, so that nobody can guess them from the hash.
2. The chip searches and gives its answer.
3. Only then does the host show its numbers. \
   Anybody can check them against the hash.

We did this 10,000 times over real wires, at clocks of 0.6 to 1.1 MHz. \
In 612 trials the hash was of false numbers, on purpose: the comparison noticed every one, and no other trial. \
In the 9,388 others the chip was off by 6 ns on average and by 29 ns at worst. \
Two fixed delays, 12 and 119 ns, from wires, pins and the host's read path, are taken off; they had been measured before, in 64 trials with known numbers. \
So this test shows that the answer moves with the host's moment, one for one. \
It does not check the fixed part.

Most SPI hosts read close to the rise of the clock. \
In 5,000 more trials with only such reads the late end came out up to 85 ns too late, and the answer was off by 26 ns on average. \
Here a bit that came just after the read was still read right; we think that the rising clock couples into the data line. \
The early end stayed within 31 ns in every trial of this run too. \
And in all 15,000 trials the chip knew without a mistake which answers the host had read right ([both runs](board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it)).

![Left: the first run, 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run the answers are 6 ns off on average, as often too early as too late. In the second run, with reads close to the rise of the host's clock, they are 26 ns off on average, most of them too late.](fig/fig_two_sealed_runs.png)

Then came hosts that we did not make. \
We compared the chip's answer with the best other value that we had for each:

| Host | How often | Compared with | Largest difference |
|---|---|---|---:|
| CAN controller of an AMD Zynq | 7,200 searches, 72 settings | the moment set in its registers | [56 ns](../evidence/board_can_sp_27f8cb46_20261225/summary.md) |
| I2C controller of the same Zynq | 7,200 searches, 72 clock speeds | a slow sweep, in which the host judged every step | [20 ns](../evidence/board_i2c_window_27f8cb46_20261225/summary.md) |
| SPI controller of the same Zynq | 2 clock speeds | such a sweep | [20 ns](../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md) |
| SD card host, Zephyr on a microcontroller | 3 clock speeds | a host program of ours | [20 ns](../evidence/board_sdcard_c16c4d8b_20261226/summary.md) |
| ARM's debug probe with OpenOCD, JTAG | 21 searches | the two places that the probe showed | [40 ns](../evidence/board_dapjfind_c16c4d8b_20261227/summary.md) |
| The same probe, SWD | 300 searches, 3 clock speeds | the probe's own timers | [59 ns](../evidence/board_dapfind_c16c4d8b_20261227/summary.md) |

Each number in the last column leads to its record. \
The sweeps and the SD card program move in steps of 20 ns, and the JTAG run in steps of 40 ns, so a difference can hide up to one more step. \
The Zynq hosts ran AMD's own drivers. \

## What it is good for

After the search the chip puts its change into the middle of the window.

**Hosts that cannot be changed.** Often the driver, the controller and the wires of a host are given, and only the device can adapt. \
What such a host does after a wrong read is enough for the chip:

- **SD card.** Zephyr's driver asks for the block again. \
  After the searches 2,964 blocks went out in the middle of the window, at three clocks, and none was asked for again ([record](../evidence/board_sdcard_c16c4d8b_20261226/summary.md)).
- **CAN.** The controller of the Zynq sends its frame again, and so the chip found its read moment in all 72 settings.
- **OpenOCD.** After a wrong reply it sends one more reset. \
  Over JTAG at 1.70 MHz 0 of 100 starts of OpenOCD were right with our ordinary program, and 100 of 100 after a search. \
  A fixed earlier setting, chosen by hand, works there too (50 of 50).

**Faster than waiting for the clock.** Wrong reads of 2,000 on SPI, same memory, same wires ([record](../evidence/board_selftune_c16c4d8b_20261226/README.md)):

| Clock of the host | Waits for the clock to fall | Answers at the clock's rise, half a bit earlier | The same, done by a Protocol Block, a helper circuit | Searches first |
|---|---:|---:|---:|---:|
| 2.25 MHz | 459 | 0 | not run | 0 |
| 3.0 MHz | 2,000 | 0 | 0 | 0 |
| 4.5 MHz | 2,000 | 52 | 0 | 0 |
| 5.0 MHz | not run | not run | 504 | 0 |

With the search the chip was right at 5.5 MHz too, the fastest that we tried. \
The speed comes from the early change: one setting, 80 ns before the clock falls, lies in all these windows, so for a host that you know no search is needed. \
The search finds such a setting by itself, if the host's clock runs evenly. \
A hardware SPI unit is faster (up to 41 MHz), but does not tell when its host reads.

**The host reads at the other edge.** SPI hosts differ: some read a bit when the clock rises, others half a bit later, when it falls. \
We switched the microcontroller between the two at six clocks, 1.125 to 5.5 MHz, and did not tell the chip. \
One fixed setting was right for the first host at every clock: none of 12,000 reads was wrong. With the second host all 12,000 were. \
Wrong reads of the program that searches first: none of 1,236,000, with 60 rounds among them in which a hash picked the edge and the clock. \
On this bench no single setting works for both hosts at all six clocks; the best one misses by 20 ns. ([record](../evidence/board_spi_phase_c16c4d8b_20261227/README.md))

**What is not new.** Moving an edge until something fails is an old idea. \
Test equipment and CAN tools do it, and so do other entries to this competition: \
one finds when an I2C controller reads, in simulation, and one finds when a CAN controller on a board reads, as the sender of the frames and more finely than we do.

**What we did not find.** Among the entries that we read, none does all five of these: \
it stands in the device's place, on real hardware, moves its reply to both sides of the clock edge, chooses and judges each step by itself, and was checked against hidden answers ([the nearest ones, compared](novelty.md#the-measuring-idea)).

**UART receivers, too.** This part is not new as an idea: in simulation one entry finds the sample point of a UART device by changing its own bit rate, and another finds how a UART receiver is built from short pulses. \
Our chip does it on hardware. \
It sends one low pulse and makes it longer step by step; the characters that come back tell when each bit is read, and how often the receiver looks. \
As a check of the method, it found the reads of an STM32G474 where the manual puts them: 320 reads, an early and a late end of each, all within 40 ns. \
The FT4232H converter of the board is a finished part whose data sheet does not say it. \
It samples the line 10 times in each bit, and sample 5, 40 % into the bit, decides ([how](board/README.md#when-a-uart-receiver-reads-a-bit)).

## Why there is no circuit for one protocol

A circuit made for one protocol is of little use for the next one. \
A program is free, but it needs three to seven instructions of 40 ns for each bit, so alone it ends near 3 MHz, and USB needs 12 Mbit/s. \
So each core has a **Protocol Block**, and nothing in it knows a protocol. \
The program writes the rules into registers: how long a bit is and which shape it has, one to four lines, bit stuffing, check sums and frames. \
Then it hands over whole words, and the block moves the bits.

| What it gives | What it costs |
|---|---|
| One block carries SPI at 25 MHz, USB at 12 Mbit/s, Ethernet and SpaceWire, in simulation | 2,346 of the chip's 5,081 flip-flops, 46 %, for the two blocks |
| It also carries five fast protocols that did not exist when the circuit was fixed | One program of a core can use its block at a time, and the block of core 1 is a smaller copy, without frames |

Slow protocols do not need it ([the block](pblock.md), [every decision and its cost](architecture.md#why-it-is-built-this-way)).

## One chip, many protocols

The search is only one program. \
The four harts sit in two cores, and each hart runs one instruction every 40 ns, whatever the others do. \
This is the sending half of a UART, [`firmware/uart.pe`](../firmware/uart.pe), and below it the wire:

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

![The sending half of the UART program above the letter H on the wire. The instruction low TX makes the start bit, shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop bit. Every bit lasts 2 microseconds, the time that twait waits for.](fig/wave_uart_send.png)

An instruction is a word of 16 bits, and each core holds 1,024 of them. \
A few of them ([the whole list](overview.md#5-the-instruction-set)):

| What for | Instructions |
|---|---|
| Set, release or read a pin | `low` `high` `rel`, `shout` (one bit of a register out), `shin` (one bit in) |
| Wait | `waitp` (for a level on a pin), `tset` and `twait` (for an exact moment) |
| Bytes from and to the computer | `rxb` `txb` |
| Calculate and branch | `add` `xor` `cmp`, `crc` (any CRC of up to 16 bits), `jmp` `djnz` |
| Change a pin at a predicted clock edge | `pelsel` (which clock pin and edge), `plaunch` (how long before or after it) |

**Several devices at once.** On one I2C bus the chip can be a thermometer, a port expander and an EEPROM at the same time. \
While the thermometer goes on answering, the other two are replaced by a power supply. \
In 31 simulated changes none of 365 temperature reads was lost or wrong ([the picture, and how to run it](../examples/three_devices/README.md)). \
This works because each core has its own program memory and its own run bits, and the debug unit can send a stopped hart to the first word of a new program.

In simulation the chip runs all nine protocols that the competition names. \
Three times the circuit was frozen, and a public random number chose others. \
The submitted circuit was fixed before 23 of the 31 were drawn. \
The first eight were drawn on an earlier version; their programs use none of the four small additions made since, and pass on the submitted circuit too ([versions](revisions.md#the-steps)).

- **14 protocols from our list of <!-- num:heldout_candidates -->28<!-- /num -->,** among them a pager code, the PlayStation controller and a small TCP server over Ethernet. \
  All 14 run, with new programs only ([each one](flexibility.md)).
- **12 protocols that did not exist.** Each has its own wiring; [Slowtail](../heldout/invented/inv_w2/spec.md) has one wire each way and a time stamp in each frame. \
  The random number drew speed, codes, checks and special rules from our table, and three AI agents worked as the picture shows. \
  All 12 pass their tests, after 27 to 94 minutes of programming. ([results](../heldout/invented/README.md#results)).
- **Eight of these 12 met a partner over wires.** Other agents, who saw the texts and the wiring but nothing of the chip's programs, wrote the other side for a microcontroller. \
  The two sides then met on real wires: 4,000 exchanges, 928 of them with a mistake made on purpose, and in every one the chip did what the text says. \
  For the wires some waits of the other side had been made longer; the chip's programs stayed as they were ([how](board/README.md#protocols-that-did-not-exist-on-real-wires)).
- **5 faster ones that did not exist,** with bits or clocks of 120 to 340 ns. \
  All five pass all their tests in simulation; the tests were fixed before the programs were written ([all five](../heldout/invented_fast/README.md)).

The tests do not look at every rule. \
In each of the two groups that did not exist, the authors found three places where a program breaks a rule that no test looks at; the two pages above list them.

![Five numbered steps from left to right. The circuit is frozen before step 1. 1: a public random number draws the features: speed, codes, checks and special rules. 2: AI agent A writes the protocol; it sees one page of limits, not the chip. 3: AI agent B writes the tests; it sees the protocol and the test bench. Then the tests are frozen. 4: AI agent C writes the program; it sees the protocol, the tests and the chip's manual. 5: all tests run again on the frozen circuit, and they must notice mistakes planted on purpose.](fig/invented_flow.png)

People who never saw our tests wrote the wire decoders of sigrok, a public program for logic analyzers. \
It has 60 decoders that read the recorded wires directly, and 48 of them read what the chip sends ([all 60](../heldout/sigrok_list/README.md)).

## How we know that it works

We test the chip, and we test the tests:

- **None of <!-- num:sub_reg_tests -->1,473<!-- /num --> tests fails,** in <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs; <!-- num:sub_reg_skip -->38<!-- /num --> are skipped, for stated reasons. \
  After a reset, the netlist of the final layout is proven to do the same as the source, with the memories left out on both sides.
- **The manual, checked against the circuit.** A model of the instruction set was written from the manual alone. \
  A proof compared it with the circuit: each of the 65,536 instruction words does the same in both, from any state of the core ([proof](../evidence/isa_proof_8c316b21_20261227/README.md)).
- **Planted mistakes.** We put <!-- num:sub_controls_caught -->477<!-- /num --> into copies of the circuit, the programs and the test settings. \
  All were found.
- **Random changes.** We changed the circuit at random in <!-- num:mut5v4_valid -->1,650<!-- /num --> ways, one at a time. \
  The tests caught 1,563; 79 change nothing, and <!-- num:mut5v4_open -->8<!-- /num --> change a detail that no document of ours describes ([record](mutation.md#fifth-campaign-v4-src-8c316b21)).
- **Rules before results.** Before a hardware run that counts, we write down what it must show, and a public service time-stamps the text ([how](verification.md#time-stamps-of-the-records)).

## What it has worked with

Over real wires the chip, in an FPGA, has worked with:

- **a microcontroller, an STM32G474,** in 21 protocols, seven of them among the nine that the competition names, and in eight of the 12 that did not exist before;
- **OpenOCD and ARM's own probe code,** as a device for SWD and JTAG ([record](../evidence/board_dap_c16c4d8b_20261227/README.md));
- **a PC, over USB at 12 Mbit/s:** it found the chip in three of three runs and read 6,003 reports, none lost ([record](../evidence/board_usb_kd240_f5010159_20261228/summary.md));
- **the same PC's TCP/IP, over an Ethernet cable:** 1,000 of 1,000 pings answered, and 300 of 300 TCP connections right ([record](../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md));
- **five parts of the FPGA board:** a USB serial converter, a memory, a power meter, a port expander and a switch ([record](../evidence/board_parts_8c316b21_20261227/summary.md));
- **Linux and Chrome:** a program of 886 words serves a small web page over a serial line. \
  It answered 47,400 page requests of curl and 2,180 pings, none wrong ([record](../evidence/board_web2_ec9efff6_20261227/README.md)).

## Try it

- **In the browser:** [hide two numbers and let the chip find them](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/), [change a program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html) and watch the wires, [draw your own protocol](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/draw.html), or [see 48 protocols](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html). \
  All three run the chip's own Verilog, translated to JavaScript.
- **The finished layout in the browser:** [run its gates, and break one](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/gates.html).
- **On your computer:** the [README](../README.md#try-it) has the commands. \
  One counts its main numbers again from the logs. \
  [Another](claims.md) opens the 10,000 secrets and counts the trials again, in one second.
- **With a protocol of your own:** you write a page or two of text, your coding agent writes the tests and the program, and one command says whether the chip runs it ([how](your_protocol/README.md)). \
  A hard one, with four wires each way and no clock, took an AI agent 30 minutes of programming and passes all ten tests ([trial](../evidence/your_protocol_trial_8c316b21_20261227/README.md)).
- **To check a claim:** [every claim, with its evidence](submission.md).
