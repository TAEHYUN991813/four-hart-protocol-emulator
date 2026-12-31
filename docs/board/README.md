# Board runs, with figures

Here the chip runs in an FPGA at its 50 MHz, joined to hardware that was not made for it. \
First come the runs of the submitted circuit in which the chip finds the timing of the device at the other end, then those in which the two exchange data. The setups and screens of earlier versions are at the end.

| Run | The other side | What came out |
|---|---|---|
| [The host hides its timing, the chip finds it](#known-answer-the-host-hides-its-timing-the-chip-finds-it) | an STM32G474 microcontroller as SPI host; it draws its timing at random and prints a hash of it, the seal, before each search | 10,000 sealed trials: every true seal fits the chip's answer, and every false one was noticed |
| [The same search on I2C](#the-same-search-on-i2c) | the I2C controller built into a Zynq chip, run by its maker's driver | 7,200 searches at 72 clock speeds; the early end was each time within one step (20 ns) of what the host found by itself |
| [Another I2C host, over real wires](#another-i2c-host-over-real-wires) | the I2C controller of the STM32G474 | 2,880 searches: 2,863 within one step of the host's own sweep, the other 17 within two |
| [CAN, where the other side needs no program](#on-can-the-other-side-needs-no-program) | the CAN controller built into the Zynq chip, run by its maker's driver | 7,200 searches, each within 56 ns of the read moment set in the controller |
| [An SD card, with no program of ours on the host](#an-sd-card-with-no-program-of-ours-on-the-host) | an STM32G474 running Zephyr's SD driver, FAT and file shell, unchanged | from the blocks that the driver read again, at 0.664, 1.328 and 2.656 MHz: both ends within 1 clock (20 ns) of those found with our own host program; every byte of the files right |
| [A debugger that fails, and works after the chip has searched](#a-debugger-that-fails-and-works-after-the-chip-has-searched) | ARM's probe firmware on the STM32G474 and OpenOCD on the PC, both unchanged, over JTAG | at 1.70 MHz 0 of 100 starts right with our ordinary program, 100 of 100 after a search |
| [A debugger, with no program of ours behind it](#a-debugger-with-no-program-of-ours-behind-it) | ARM's probe firmware on the STM32G474 and OpenOCD on the PC, both unchanged | 300 searches at 3 clock speeds: both ends within 59 ns of the moments that the probe's own timers measured (within 35 ns by the chip's own numbers, in the table there) |
| [A device that sets its reply to its host](../../evidence/board_selftune_c16c4d8b_20261226/README.md) | the SPI unit of the STM32G474; during the search our program there sends back what it read | the program that waits for the falling clock edge was right at 1.125 MHz, not always right at 2.25 MHz and wrong at 3.0 and 4.5 MHz; the one that measured its host first was right at 1.125, 2.25, 3.0, 4.5, 5.0 and 5.5 MHz, 202,000 reads each at 1.125, 2.25 and 3.0 MHz and 2,000 at the others |
| [The same host, reading at the other clock edge](#the-same-host-reading-at-the-other-clock-edge) | the SPI unit of the STM32G474, set to read at the rising or at the falling clock edge | wrong reads, searching first: none of 1,236,000; with the fixed setting of the run above: none of 12,000 at the rising edge, all 12,000 at the falling edge |
| [When a UART receiver reads a bit](#when-a-uart-receiver-reads-a-bit) | the UART of the STM32G474, and the FT4232H USB serial converter of the FPGA board | STM32G474: 320 reads, an early and a late end of each, all within 40 ns of its manual's place; FT4232H, whose data sheet does not say: sample 5 of 10 in a bit decides |
| [A debugger that is not ours](../../evidence/board_dap_c16c4d8b_20261227/README.md) | ARM's CMSIS-DAP probe code on the STM32G474 and OpenOCD on the PC, both unchanged; the chip is the device that they debug | SWD: 100,005 transfers and 100 connections, none wrong.<br>JTAG: 60,056 scans and 60 connections, none wrong.<br>6 of 6 planted mistakes noticed |
| [Judged by hardware that is not ours](#judged-by-hardware-that-is-not-ours) | the serial, CAN, I2C, SPI, CRC and timer units of the STM32G474 | eleven protocols, nine of them in both directions, 55 settings: the units found no error; in 22 control runs they noticed what was wrong on purpose |
| [Two protocols that the chip only received](#two-protocols-that-the-chip-only-received) | the trace unit and the SAI audio unit of the STM32G474, which send | SWO and I2S, 14 settings: no error; in 7 control runs the error showed |
| [Protocols from the lottery, and PS/2](#protocols-from-the-lottery-and-ps2) | the UART, SPI, timer and DMA units of the STM32G474, and public code run unchanged on it or on the PC | M-Bus, SeaTalk 1, DS1302, HDQ, PlayStation pad and PS/2: every row passed; every control noticed |
| [Protocols that did not exist, on real wires](#protocols-that-did-not-exist-on-real-wires) | an STM32G474 with programs that other AI agents wrote from the text of each protocol, without seeing the chip's | eight of the 12 invented protocols: 4,000 of 4,000 exchanges right, 928 of them with a mistake made on purpose |
| [Faster protocols that did not exist, replayed](#faster-protocols-that-did-not-exist-replayed) | nobody: the inputs are recorded from the simulation | 39 of 39 tests as simulated, in two runs |
| [Finished parts of the FPGA board](#finished-parts-of-the-fpga-board) | an FTDI FT4232H USB serial converter and the PC's driver; an M24C08 EEPROM, an INA226 power monitor, a TCA6416A port expander and a TCA9548A I2C switch, read also by Linux | UART: PASS; I2C: PASS |
| [A web page for Chrome](#a-web-page-for-chrome) | the network stack of Linux, ping, curl and Chrome on the PC, all unchanged, over the FPGA board's USB serial converter | PASS: 47,400 page requests of curl and 2,180 pings, none answered wrong; Chrome showed the page |
| [A PC over an Ethernet cable](#a-pc-over-an-ethernet-cable) | the TCP/IP of Linux and a USB network card, unchanged | 1,000 of 1,000 pings and 200 of 200 UDP packets answered; 300 of 300 TCP connections right, and 50 of 50 with 5 % of the frames dropped |
| [USB at 12 Mbit/s](../../evidence/board_usb_kd240_f5010159_20261228/summary.md) (the record) | the USB host of a Linux PC, unchanged | found in 3 of 3 runs; 6,003 reports read, none lost |
| [The submitted version, seen in Vivado](#the-submitted-version-seen-in-vivado) | the SPI controller built into the Zynq chip, for the second screen | the circuit inside the FPGA with its timing, and the moment at which the edge launcher has learned a clock |
| [Setups and screens of earlier versions](#setups-and-screens-of-earlier-versions) | a PC over low-speed USB, a KD240 board over CAN, a PC network card over 10BASE-T, an STM32 over SWD and SPI | pictures of the wiring, and of the signals as the FPGA saw them |

The other board runs are in [section 9 of verification.md](../verification.md#9-fpga-boards), and the wiring of the bench is in [wiring.md](wiring.md).

## Known answer: the host hides its timing, the chip finds it

![One trial in four steps. The host draws two secret times: how long a bit is, and when it reads. It shows only the seal, a SHA-256 hash of them. The chip searches and answers; it is told neither time. The host opens the seal, and the PC compares both times with the chip's answer. 15 of 16 seals hold the true times, and the answer must fit; 1 of 16 holds false times, on purpose, and the answer must not fit.](fig_known_answer_how_en.png)

*How one trial runs: the host seals its two secret values before the chip searches, and opens the seal only after the chip has answered.*

<img src="setup_known_answer.png" width="700" alt="The wiring. The STM32 is the SPI host: its clock (PA5), select (PA4) and data (PA7) go to J55-8, J87-4 and J87-2 of the FPGA board that holds this chip. The chip's reply goes from J87-8 through 220 ohm to PA6. The PC loads the chip's program over Ethernet before the trials; over USB it gets the seal, then the chip's answer, then the opened seal.">

*How it is wired: the red wire carries the reply that the chip moves. \
The PC learns the hidden values only after it has the chip's answer.*

![Two panels, all 10,000 trials. Left: when the host reads, the host's secret against the chip's answer, 330 to 1290 ns. Right: how long the host's bit is, 890 to 1780 ns. All answers lie along the line of a perfect answer.](fig_known_answer_en.png)

*All 10,000 trials: the hidden value against the chip's answer, for the read instant (left) and the bit length (right).*

On the submitted circuit in an FPGA (a ZCU104 board, FPGA image `c16c4d8b`, [wiring](wiring.md)), an STM32G474 running our own firmware is the SPI host. \
For each trial it draws two values at random: the length of one bit (889 to 1778 ns) and the instant at which it reads MISO. \
It prints a SHA-256 hash of them first, the seal. \
The chip then searches for the earliest and the latest moment at which its reply may change and still be read right; we call the range between them the window. \
It is not told either value. \
The PC writes down its estimate from the chip's two ends, and only after that is the seal opened. \
One seal in 16 holds false values, and those must not fit.

The rule, the limit and the files were registered and time-stamped before the first sealed trial (2026-12-25). \
Over 10,000 sealed trials, none unreadable, with 6,738 different settings:

- All 9,388 true seals fit: both ends were within 2.5 clocks (50 ns) of the expected line. \
  All 612 false seals were noticed.
- The slope, fitted over all trials against the settings actually used, is 1.00032 at the upper end and 0.99863 at the lower end (1 means one for one).
- The read instant estimated from the chip's answer differs from the hidden one by 5.7 ns on average (mean absolute difference) and by 29 ns at most. \
  The chip moves its edge in steps of one clock (20 ns), so most of this difference comes from rounding to that step.
- One search in numbers, the first of the 10,000: the latest change that was still read right came 56 steps, or 1,120 ns, after the fall of the host's clock. \
  The change takes up to 119 ns to arrive, so the host reads 1,239 ns after the fall. \
  Then the host opened its record: 1,236 ns.

What this does not show:

- Two constants are the delays that the wires, the pins and the host's read path add. \
  They were fixed as open settings before the sealed trials, from 64 trials whose values were known (-0.62 and -5.94 clocks). \
  So the test shows that the chip's answer follows the host's read instant one for one. \
  It does not measure the absolute delay.
- Reads between 28 ns before and 69 ns after the rise of the host's clock were left out. \
  For reads there, the late end of the window came out up to 60 ns later. \
  The excess grew and shrank with the speed setting of the host's clock pin, so we think that the rising clock edge lifts the slowly rising reply line. \
  The host really did read those late bits right, so the chip's range is right, but the read moment cannot be computed from its late end. \
  A second sealed run then hid settings only inside that window, where an ordinary SPI host reads, in 5,000 trials (343 false seals). \
  The chip's map matched the host's map in every trial. \
  Its early end stayed within 50 ns of the line for every true seal (slope 1.00323), and from the early end, once the length of the bit is known, the read moment came out within 30.5 ns (mean absolute error 6.1 ns). \
  The late end came up to 85 ns late (25 ns on average with the sign, a value of the independent recount; the 26 ns of the first page is the average size), within the registered limit of 90 ns. \
  All 4,657 trials with true numbers met it. \
  The limit of 90 ns was set after 260 trial runs, before the time stamp. \
  Every false seal was rejected. \
  So near the rise of the host's clock only the late end of the window is delayed; the early end still tracks the host's read moment ([evidence](../../evidence/board_known_answer_zone_c16c4d8b_20261225)).
- In both runs, in all 15,000 trials, the chip's map of right and wrong reads was the same as the host's (the chip's 48 bits equal the host's). \
  So the range in which the host reads right is right in this window too; only working the read moment back from the late end goes wrong there.
- One board, one host, one wiring, one room temperature. \
  The host runs our own firmware.

Evidence: [`evidence/board_known_answer_c16c4d8b_20261225`](../../evidence/board_known_answer_c16c4d8b_20261225) (registration, raw text, judge and its re-run, two recounts, dev runs, self test of the judge with a fake host, simulation).

### The same test without the launcher

The launcher is not what makes this possible. \
Later the same day two chip firmwares took turns against the same host, 5,000 sealed trials each: the one above, which places its reply edge with the predictive launcher on one hart, and one without any launcher instruction, which counts clocks from the host's earlier clock edge on two harts. \
The first was right in 5,000 of 5,000 trials, the second in 5,000 of 5,000. \
The read instant was off by 5.6 ns on average with the launcher and by 5.4 ns without it; the rule, stamped before the run, counts that as the same, and it was the outcome we had predicted. \
[What the launcher does give](../overview.md#with-and-without-the-launcher) is a shorter program: with it one hart and 274 words do what took two harts and 751 words here. \
Evidence: [`evidence/board_launcher_compare_c16c4d8b_20261225`](../../evidence/board_launcher_compare_c16c4d8b_20261225).

### The same test while three other harts run

On 2026-12-26 the sealed test ran again with all four harts of the chip busy: hart 0 searched as above, hart 1 sent UART bytes, hart 2 ran an I2C controller and hart 3 an I2C target that answers it on the same two lines. \
Before that, in the same session, the search ran alone with the sealed image. \
The search found both ends within one clock of its run alone in all 64 open settings, and the sealed test's judge said `KA_JUDGE AGREES`: 9,322 of 9,322 true seals fit, 678 of 678 false ones were noticed. \
The chip's own capture memory recorded P4 to P7 at the start and at the end of that run, and in short runs of each side alone: every edge of each UART frame and I2C transaction came at the clock that a simulation of the same commands predicted, and a control with one more instruction in the target moved its ACK edges and nothing else. \
In 43,301 rounds during the sealed trials every I2C reply was right.

What this does not show: P4 to P7 are not on any pin of the board: they were seen only by the chip's capture memory, so no device of another maker took part. \
Nobody received the UART, and the I2C partner is hart 3 of the same chip. \
The target's delay input was tied to 0, because on this board it is the host's MOSI. \
One board, one host; the chip is the submitted design in an FPGA. \
The rules and the prediction were time-stamped before the run.

Evidence: [`evidence/board_search_beside_c16c4d8b_20261226`](../../evidence/board_search_beside_c16c4d8b_20261226/summary.md).

## The same search on I2C

![Left: one period of SCL, low for 12 of 22 parts and high for 10, and one bit on SDA; the controller reads at a moment in the high part, and the question is how long before the fall of SCL that is. Right: the chip's answers at 72 clock speeds, from 520 ns at a period of 2.6 µs to 1,840 ns at 9.9 µs, all on the line of 4/22 of a period plus 30 ns.](fig_i2c_window_en.png)

*Every square stands for 100 searches of the chip at one clock speed; they differ by one step of 20 ns at most. \
The line is a rule that we wrote down before the run from three other speeds: 4/22 of a period, plus 30 ns.*

SPI is not the only bus on which this works. \
On 2026-12-25 the chip took the place of an I2C device. \
The host was the I2C controller that AMD built into the Zynq chip that holds the FPGA, as a fixed circuit, run by AMD's driver as it is; both were made without any knowledge of this chip. \
The program on the host reads eight registers and writes them back, 48 times.

- **The run:** the 72 clock speeds between 101 and 379 kHz that the driver can set and that we had not used before, 100 searches at each. \
  The speeds, the predicted ends and the judge were time-stamped before it.
- **The result:** all 7,200 answers for the early end, which tells when the controller reads, were within one clock (20 ns) of what the host found in its own sweep after the chip had answered. \
  In this sweep a script on the PC set each delay of the chip's reply in turn, and the host noted which ones it read right. \
  The host's sweep was within 0.83 clock of the rule. \
  The late end is within the chip's reach at the seven fastest speeds only; there both gave the same number, and at the others the chip reported it as out of reach. \
  In 816,552 transfers none was left unacknowledged.
- **Can it fail?** In 100 searches the host spoiled some of the values it wrote back; the chip's upper end moved to the place that this gives, each time. \
  With the launcher left unused, the chip is an ordinary I2C device and finds no end.
- **What it does not show:** the bus stayed inside the device, so there was no wire, no pull-up and no slow rise (the next section has them). \
  The host's sweep also uses the chip's reply, so a fault of the chip that moved every reply by the same time would be in both numbers. \
  Only the sealed SPI trials and the CAN registers are free of this. \
  Faster I2C (1 MHz) was not tried. \
  The rule describes this controller as we measured it; we did not find it in a manual.

Evidence: [`evidence/board_i2c_window_27f8cb46_20261225`](../../evidence/board_i2c_window_27f8cb46_20261225). \
Firmware, simulation and board program: [`fpga/zcu104_demo/i2c_auto`](../../fpga/zcu104_demo/i2c_auto/README.md).

### Another I2C host, over real wires

![Left: SCL and, for two hosts, the time in which the reply may change. For the controller of the Zynq it is from the moment of one read, in the high part of SCL, to the next read. For the STM32 it is from just before the fall of SCL to its rise. Right: the early end of that time at 72 clock speeds for each host. For the Zynq it grows with the period, from 520 to 1,840 ns before the fall; for the STM32 it stays at 260 to 280 ns.](fig_i2c_two_hosts_en.png)

*The same firmware on two hosts. \
Each square stands for all answers of the chip at one clock speed.*

On 2026-12-26 the host was outside: the I2C controller of an STM32G474 microcontroller, run by our own program, with SCL and SDA on a breadboard and 1.5 kOhm pull-ups. \
The chip's firmware is the same but for the two pin numbers.

- **The result:** 72 settings of the host's clock from 115 to 355 kHz, 40 searches at each. \
  In 2,863 of 2,880 searches the ends were within one clock of the host's own sweep, and in the other 17 within two. \
  The late end is within the chip's reach at 36 settings; at the others the chip reported it as out of reach in 1,440 of 1,440 searches.
- **Another host, another window:** the Zynq's controller reads SDA once while SCL is high, and nothing else matters. \
  This one reports a bus error and spoils the byte when SDA changes while SCL is high, except in the last 0.26 to 0.28 us before the fall. \
  So here the early end does not tell when the bit is read; it tells how early this host allows a change. \
  Of the two I2C hosts only the Zynq's shows the moment of its read, and that bus stayed inside the device.
- **Where the prediction comes from:** two short measurements showed how this host behaves. \
  Then the settings, the predicted ends and the judge were time-stamped, and the run was made once.
- **Can it fail?** In 20 searches the host spoiled some of the values it wrote back, and the upper end moved to the place that this gives, each time. \
  With the launcher left unused the chip finds no end.
- **What it does not show:** no speed above 400 kHz, no Linux driver and no clock stretching. \
  The program on the host is ours.

Evidence: [`evidence/board_i2c_g474_c16c4d8b_20261226`](../../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md).

## On CAN the other side needs no program

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the read point that the chip found against the one set in the controller, from 1.6 to 8 µs, all on the line of equal values.](fig_can_ack_en.png)

*Every square is one setting of the controller, the mean of 100 searches of the chip. \
The line is not a fit: it is where found and set are equal, after two fixed corrections that were written down before the run.*

On SPI and I2C a small program on the host sends back what it read. \
CAN has this built in. \
Every receiver answers a frame with one bit, the acknowledge. \
A controller that reads this bit goes on; one that misses it sends an error flag and the frame again. \
So the chip, in the place of the receiver, ends its bit earlier and earlier until the controller misses it, and knows when the controller reads.

- **The run:** the CAN controller that AMD built into the Zynq chip as a fixed circuit, run by AMD's driver as it is; its program only sent random frames. \
  72 settings that had not been used before, from 103 to 335 kbit/s, 100 searches at each, 15 minutes in all. \
  Six settings share each bit rate, and the bit rate is all that the chip is told. \
  The settings, the predicted answers and the judge were time-stamped before the run.
- **The read point:** all 7,200 answers were within 56 ns of the value in the controller's registers, and the mean of each setting within 20 ns. \
  The chip moves its bit in steps of 40 ns.
- **More than the read point:** by starting the bit late, the chip also found the controller's unit of time (the quantum) and how far it follows a late edge (the jump width). \
  From its five numbers and the bit rate, all four values in the controller's registers came out right at 72 of 72 settings.
- **Can it fail?** Told a time that was 160 ns wrong, the chip gave an answer 160 ns off, 100 times of 100. \
  The limits were set after a rehearsal with 24 other settings and registered before the run.
- **What it does not show:** the bus stayed inside the device, so there was no transceiver and no wire. \
  The two clocks come from one source; simulation covers clocks that differ by 0.05 %. \
  One controller design, up to 335 kbit/s, and no other receiver on the bus.

Finding a CAN node's read point from outside is not new ([related work](../novelty.md#related-work)). \
Evidence: [`evidence/board_can_sp_27f8cb46_20261225`](../../evidence/board_can_sp_27f8cb46_20261225). \
Firmware, simulation and board program: [`fpga/zcu104_demo/can_auto`](../../fpga/zcu104_demo/can_auto/README.md).

## An SD card, with no program of ours on the host

On SPI and I2C the host usually runs a small program of ours that sends back what it read. \
An SD card on SPI can do without it. \
Zephyr's SD driver checks the check sum of every block that it reads. \
When it is wrong, the driver logs "Bad data CRC" and asks for the same block again. \
So the next command tells the card whether the block was read right, as on CAN.

On 2026-12-26 the chip, in an FPGA, played an SD card with a FAT volume and two files. \
The host was an STM32G474 with Zephyr v4.5.1: its SD driver, its FAT file system and its file shell, not one line changed. \
The PC typed the shell's commands. \
The card sent some blocks with every change of its reply moved by a trial offset, and watched which blocks were asked for again. \
In the comparison runs (`truth` in the record) our own host program ran over the same wires instead and sent back what it read; that gives the range to compare with.

| SPI clock | Range found by the card | Range found with our host program | Blocks of the search | Blocks after it, read again | Verdict |
|---|---|---|---|---|---|
| 0.664 MHz | -39 to 30 | -39 to 31 | 29 | 982, 0 | PASS |
| 1.328 MHz | -21 to 11 | -21 to 12 | 22 | 989, 0 | PASS |
| 2.656 MHz | -11 to 3 | -11 to 3 | 18 | 993, 0 | PASS |

Offsets are chip clocks of 20 ns from the falling clock edge; negative is before it. \
In every row of the search the files were right in every byte, and after the search 2,964 blocks went out in the middle of the range and none was asked for again. \
An ordinary card, which answers after the clock falls, worked at 0.664 and 1.328 MHz and could not be used at 2.656 MHz. \
A card that moved its blocks 320 ns later than it believed was refused each time. \
One block sent once with a wrong check sum was asked for again once. \
The program is made for a host that reads a block in one piece, as this one does. \
With a host that waits 100 ns after each byte, 4 of 60 simulated blocks reached the reader with wrong data ([limits](../../evidence/board_sdcard_c16c4d8b_20261226/summary.md#what-this-run-does-not-show)). \
With a host without DMA, which pauses longer and after every byte, the search finds no range that holds ([two more hosts](../../evidence/board_sdcard_fix_c16c4d8b_20261227/summary.md)).

**Two limits.** The driver writes `<err> sdhc_spi: Bad data CRC` on the console for each repeat, so a reader of the log sees the search; no command fails and no byte is wrong. \
The card can be mounted at 2.656 MHz because its ordinary answers come after the rising clock edge there, not because of the search, which moves only the data of the blocks of `DATA.BIN`.

**What it does not show.** One host, one driver, one set of wires. \
The host has to switch the check sums on (CMD59) and repeat a wrong block. \
The card was read only. \
The chip is the submitted design in an FPGA. \
The list of runs, the rules and the files were time-stamped before the run.

Tuning, on the host's side, the moment at which a host reads a card is known (TI's application report SPRACT9; a thread of the Parallax forums). \
We did not find an example of a device that finds it. \
Evidence: [`evidence/board_sdcard_c16c4d8b_20261226`](../../evidence/board_sdcard_c16c4d8b_20261226/summary.md).

## A debugger, with no program of ours behind it

![The chip's data wire over two clock cycles, for seven replies. The probe must read 1 at the first red line and 0 at the second. While the wire falls before the first reading, OpenOCD asks again. When it falls just behind that reading, OpenOCD goes on: the early end. Then the wire falls after the second reading and moves earlier until OpenOCD goes on again: the late end. From then on the chip changes its data in the middle.](../../evidence/board_dapfind_c16c4d8b_20261227/swd_search.png)

*The reply begins with 1, 0. \
The chip moves the fall between the two bits until OpenOCD goes on. \
Not to scale; a search needs more tries than the picture shows.*

On 2026-12-27 the chip, in an FPGA, played the debug port of an ARM microcontroller (SWD). \
The probe was an STM32G474 with ARM's own firmware (CMSIS-DAP 2.1.2), and OpenOCD ran on the PC; neither was changed. \
OpenOCD first asks for an identification number. \
After a wrong reply it asks again, and after a right one it goes on. \
The chip had no other sign. \
A hash chose the clock of every search, and nobody told it to the chip.

| Clock | Searches right | The probe reads the first bit | The chip's early end | The probe reads the second bit | The chip's late end |
|---|---|---|---|---|---|
| 0.28 MHz | 113 of 113 | 1,649 ns after the clock falls | -11 to +29 ns from it | 1,649 ns after the clock falls | -31 to +9 ns from it |
| 0.53 MHz | 93 of 93 | 816 ns after the clock falls | -18 to +22 ns from it | 816 ns after the clock falls | -18 to +2 ns from it |
| 0.82 MHz | 94 of 94 | 483 ns after the clock falls | -5 to +35 ns from it | 483 ns after the clock falls | -25 to +15 ns from it |

**How the true moments are known.** The chip was silent, and a timer of the probe's microcontroller pulled the data wire low, 7 ns later each time, while ARM's code read. \
What the code returned told which bit it had read before the fall. \
So the chip had no part in it.

**The controls.** 53 of 53 searches with a planted mistake were judged wrong: a chip that does not search, a chip that takes a wrong reply for a right one, and a clock that did not change when the list said so.

**What it does not show.** One probe firmware, one program on the PC, one set of wires. \
The host has to ask again after a wrong reply. \
Only a change from 1 to 0 was moved. \
The chip is the submitted design in an FPGA. \
The rows, the rules and the files were time-stamped before the run.

Evidence: [`evidence/board_dapfind_c16c4d8b_20261227`](../../evidence/board_dapfind_c16c4d8b_20261227/summary.md).

## A debugger that fails, and works after the chip has searched

![The chip's data wire over two clock cycles, for six cases. The probe must read 1 at the first red line and 0 at the second. At first the wire falls after the second reading, and OpenOCD sends one more reset. At each new start the wire falls 40 ns earlier. When it falls before the second reading, OpenOCD goes on: the late end. When it falls before the first reading, the extra reset comes again: the early end was the case before. From then on the chip changes its data in the middle.](../../evidence/board_dapjfind_c16c4d8b_20261227/jtag_search.png)

*The chip moves the change of its data until it has seen both ends. \
Not to scale; a search needs more tries than the picture shows.*

On 2026-12-27 the chip, in an FPGA, was the device on the JTAG port of a debug probe. \
The probe was an STM32G474 with ARM's own firmware (CMSIS-DAP 2.1.2), and OpenOCD ran on the PC; neither was changed. \
Our ordinary program puts each bit out after the falling edge of the clock, as the JTAG standard says. \
At 1.70 MHz that is too late on this bench: the probe reads before a 1 has arrived, and OpenOCD believes in a second device that does not exist.

| The chip's program | Clock | Starts of OpenOCD right | Commands to ARM's code answered right |
|---|---|---|---|
| the ordinary program | 1.70 MHz | 0 of 100 | 3 of 106 |
| the ordinary program | 1.14 MHz | 100 of 100 | 101 of 101 |
| the program with the search, after its search | 1.70 MHz | 100 of 100 | 87 of 87 |
| the program with the search, after its search | 1.14 MHz | 100 of 100 | 111 of 111 |
| the same program without a search, always as early as it can be | 1.70 MHz | 50 of 50 | 53 of 53 |
| the same program without a search, always as early as it can be | 1.14 MHz | 50 of 50 | 49 of 49 |

What OpenOCD printed at 1.70 MHz with the ordinary program:

```
Info : JTAG tap: chip.tap tap/device found: 0x03000067 (mfg: 0x033 (IDT), part: 0x3000, ver: 0x0)
Error: JTAG tap: chip.tap  expected 1 of 1: 0x4ba00477 (mfg: 0x23b (ARM Ltd), part: 0xba00, ver: 0x4)
Error: Trying to use configured scan chain anyway...
Error: auto0.tap: IR capture error; saw 0x0002 not 0x0001
```

and after a search:

```
Info : JTAG tap: chip.tap tap/device found: 0x4ba00477 (mfg: 0x23b (ARM Ltd), part: 0xba00, ver: 0x4)
```

**The only sign that the chip has.** At each start OpenOCD checks the chain with a short scan. \
If it goes wrong, OpenOCD sends one more reset. \
The chip puts its data out 40 ns earlier at each new start and watches for this reset. \
Nobody tells it the clock or what is on the other side.

**How the true ends are known.** We set each place by hand, and ARM's code said what it read there. \
Places are counted in steps of 40 ns:

| Clock | Searches right | Starts of OpenOCD for a search | ARM's code reads right at the places | The chip's early end | The chip's late end |
|---|---|---|---|---|---|
| 1.70 MHz | 11 of 11 | 15 to 17 | 2 to 15 | 2 to 3 | 14 to 15 |
| 1.14 MHz | 10 of 10 | 22 to 23 | 6 to 26 | 6 to 7 | 25 to 26 |

**The controls.** After a search with a planted mistake nothing may work: 0 of 20 connections right with the two answers exchanged and 0 of 20 connections right with every answer taken as a refusal.

**What it does not show.** That a search is needed: as the third program shows, a fixed early setting works here too, if somebody knows that it is right. \
Early data leave the rule of the JTAG standard on purpose. \
One probe firmware, one program on the PC, one set of wires. \
The chip is the submitted design in an FPGA. \
The rows, the rules and the files were time-stamped before the run.

Evidence: [`evidence/board_dapjfind_c16c4d8b_20261227`](../../evidence/board_dapjfind_c16c4d8b_20261227/summary.md).

## The same host, reading at the other clock edge

SPI hosts differ: some read a bit when the clock rises, others half a bit later, when it falls. \
We switched the microcontroller between the two at six clocks, 1.125 to 5.5 MHz, and did not tell the chip. \
In the run before, one fixed setting, "change the reply 4 clocks (80 ns) before the clock falls", would have been right at every clock. \
Here that setting runs beside the program that searches first.

| Clock | Window, host reads at the rise | Window, host reads at the fall | Fixed setting, rise: wrong reads | Fixed setting, fall: wrong reads | Searches first, rise: wrong reads | Searches first, fall: wrong reads |
|---|---|---|---:|---:|---:|---:|
| 1.125 MHz | -24 to +16 | -1 to +37 | 0 of 2,000 | 2,000 of 2,000 | 0 of 202,000 | 0 of 202,000 |
| 2.25 MHz | -13 to +5 | -1 to +15 | 0 of 2,000 | 2,000 of 2,000 | 0 of 2,000 | 0 of 2,000 |
| 3.0 MHz | -10 to +3 | -2 to +9 | 0 of 2,000 | 2,000 of 2,000 | 0 of 202,000 | 0 of 202,000 |
| 4.5 MHz | -7 to -1 | -1 to +4 | 0 of 2,000 | 2,000 of 2,000 | 0 of 202,000 | 0 of 202,000 |
| 5.0 MHz | -8 to -1 | -2 to +2 | 0 of 2,000 | 2,000 of 2,000 | 0 of 2,000 | 0 of 2,000 |
| 5.5 MHz | -6 to -2 | -1 to +2 | 0 of 2,000 | 2,000 of 2,000 | 0 of 2,000 | 0 of 2,000 |

A window is the range in which the reply may change and is still read right, in clocks of 20 ns after the falling clock edge.

Then 60 rounds with one load of the chip: a hash picked the edge and the clock for each round, and the commands to the chip were always the same. \
Wrong reads: none of 12,000.

Counted from the records, no single setting lies inside all twelve windows; it misses by 1 clock (20 ns): the latest window begins at -1, the earliest ends at -2. \
So the run shows that the setting for the first host does not carry over to the second, not that a search is the only way. \
The host has to start each search with a command and send back what it read ([record](../../evidence/board_spi_phase_c16c4d8b_20261227/README.md)).

## When a UART receiver reads a bit

![One bit of a UART line, from its start (0) to its end (1), and where in it the receiver reads. Top, the STM32G474: for each setting a bar where the chip found the read, inside a dashed box where the manual puts it. Bottom, the FT4232H converter: a bar for each speed; its data sheet does not say where it reads.](fig_uart_moment.png)

For an STM32G474, whose manual says when its UART reads, the chip found the reads where the manual puts them. \
In 8 settings from 57,600 to 921,600 baud, both ends of all 320 reads lay within 2 steps (40 ns) of that place. \
Its noise flag was set with three samples and never with one, as the manual says. \
A control whose bit was 2 % longer than the chip was told was noticed in 5 of 5 runs. \
This part is a check of the method.

The chip, the submitted circuit in the FPGA, sends one low pulse. \
The receiver takes its fall as a start bit, and every data bit that it reads inside the pulse is a zero. \
The chip lengthens the pulse in steps of 20 ns; the length at which the returned byte gains one more 0 bit is the moment of that read. \
A receiver that samples N times in a bit notices the start edge up to 1/N bit late, so each read is a zone 1/N bit wide.

**The FT4232H, measured without a known answer.** Its channel D is the USB serial converter of the FPGA board; a program on the PC sent every character back. \
Its data sheet does not say when it reads a bit. \
The earliest read of each data bit comes 40 % into the bit: 1.3998 ± 0.0002 + j bits after the start edge, for bit j. \
It samples the line 10 times in each bit, and sample 5 decides, counting the one that sees the start edge as sample 1. \
A low pulse has the same length at the converter as at the chip, to 1 ns, so its rising edge is not later than its falling edge. \
A short run before the registration had already given most of this answer.

**What this does not show.** One microcontroller, one converter and one set of wires; the chip is the submitted design in an FPGA. \
One pulse has one rising edge, so two of three samples cannot be told from one middle sample. \
In simulation, other entries find the sample point of a UART device too: one by changing its own bit rate, and one from short glitches and changed bit lengths, which also give the vote and the clock error ([compared](../novelty.md#the-measuring-idea)). \
Here one kind of low pulse, made longer step by step, gives all eight reads and the number of samples in a bit, over real wires. \
The settings, the amounts, the rules and the conditions for "no answer" were time-stamped before the runs.

Evidence: [`evidence/board_uart_moment_8c316b21_20261227`](../../evidence/board_uart_moment_8c316b21_20261227/README.md).

## Judged by hardware that is not ours

![Twelve programs of the chip, each beside the unit of a microcontroller that it talks to and what this unit checks in hardware or sends: UART, Modbus and DMX512 with the serial unit, LIN and smart card with its special modes, CAN with the CAN unit, I2C and SMBus with the I2C unit, SPI with the SPI unit, I2S from the SAI unit, which sends clock, word select and data, SWO from the trace unit on PB3, encoder signals with a counter, a servo pulse with a timer.](fig_units_en.png)

*One program of the chip at a time. \
At the other end of the wires is a hardware unit that finds errors by itself or, for SWO and I2S, sends.*

A test bench that we write can share a mistake with the program that we write. \
The hardware units of a microcontroller cannot: another company made them, and they raise a flag when a parity bit, a CRC or an acknowledge is wrong. \
On 2026-12-26 the submitted design, loaded into an FPGA (bitstream `c16c4d8b`), ran one program after another against the units of an STM32G474. \
Our own program there starts the units and reads their flags. \
It also checks what no unit checks: the data, the checksum of LIN, the 512 values of a DMX512 packet. \
The Protocol Block in the table is the chip's helper for moving, coding and checking bits.

| The chip as | Speed | The unit, and what it checks in hardware | Program of the chip | Settings | Amount | Wrong |
|---|---|---|---|---:|---|---:|
| UART, both ways | 115,200 bit/s, 1 and 3.125 Mbaud | USART1: parity, stop bit, noise | new: `uart_echo.pe` | 10 | 18,400,000 characters, sent and sent back | 0 |
| CAN, both ends | 125, 250 and 500 kbit/s | FDCAN3: stuffing, form, CRC, acknowledge | `can_gen.pe`; on a full bus a changed copy | 6 | 35,100 frames in both directions | 0 |
| I2C controller | 100 and 417 kHz | I2C2 as a target that stretches the clock at random: address, start and stop, acknowledge | `i2c_master.pe` | 2 | 7,000 messages | 0 |
| SMBus host | 417 kHz | I2C2: the CRC-8 of each message | `smbus_host.pe` | 1 | 3,000 messages | 0 |
| SMBus device | 100 and 400 kHz | I2C2 as host: the CRC-8 of each message, the acknowledge of each byte | `smbus_target.pe`, other pins | 2 | 8,000 messages | 0 |
| SPI device | 1.125 MHz, modes 0 to 3 | SPI1: the CRC of each transfer | `spi_device_mode.pe`, other pins | 4 | 40,000 transfers | 0 |
| SPI device, by the Protocol Block | 1.125 and 2.25 MHz, modes 0 to 3 | SPI1: the CRC of each transfer | test program `su_spi_slave.pe` | 8 | 960 transfers | 0 |
| SPI controller, without a select line | 0.5 and 1.04 MHz, modes 0 to 3 | USART1 as synchronous slave: a lost byte.<br>Our program there compares the bytes; a timer and a DMA channel send the reply | `spi_master_gen.pe`, other pins | 8 | 16,000 transfers of 16 bytes | 0 |
| The same, by the Protocol Block | 0.5 and 1 MHz, modes 2 and 3 | as in the row above | test program, other pins | 4 | 8,000 transfers of 16 bytes | 0 |
| LIN slave | 9,600 and 19,200 bit/s | USART1 as LIN master: the break, stop bit, noise.<br>Our program there checks the checksum | `lin.pe`; at 9,600 with other times | 2 | 2,800 frames | 0 |
| Smart card, ISO 7816-3 T=0 | 11,200 bit/s | USART1 as terminal: the parity of each character; it refuses a wrong one on the wire | `iso7816.pe`, other pins | 2 | 1,602 commands and answers to reset | 0 |
| DMX512, sender and receiver | 250 kbit/s | USART1: the break, the first stop bit, noise.<br>Our program there compares the 512 slots | `dmx512_tx.pe`, `dmx512_rx.pe` | 2 | 601 packets of 512 slots | 0 |
| Modbus RTU device | 19,200 and 115,200 bit/s | USART1 and the CRC unit: parity, stop bit, noise, the CRC-16 of each answer, the silence after it | `modbus.pe`; at 115,200 with other times | 2 | 910 requests | 0 |
| Encoder signals A and B | 25,000 edges a second | TIM3: counts every edge with its direction | `abz.pe` | 1 | 26,241 edges | 0 |
| PWM signal of the servo program | 25 kHz | TIM2: period and high time, in steps of 6.94 ns | `servo.pe` | 1 | 60,000 pulses | 0 |

In 22 more runs something was wrong on purpose: a planted error, two sides set differently, or, on a full CAN bus, the program that never competes for the bus. \
It showed each time.

**The same list again and again.** In one more run it ran ten times in a row, for 8.7 hours, each time with new data: 184 million UART characters, 351,000 CAN frames, 649,600 SPI transfers, 70,000 I2C and 110,000 SMBus messages. \
None of its 550 rows was wrong ([record](../../evidence/board_g474_soak2_c16c4d8b_20261226/summary.md)). \
What was wrong on purpose showed in all 220 control runs.

**A limit that only the real controller showed.** On a CAN bus without a pause both sides often start together, and the lower identifier has to win. \
In these contests the chip lost 913, 2,410 and 1,062 times at 125, 250 and 500 kbit/s, and it won at least 248, 175 and 303 times. \
The lower identifier won each time: the microcontroller checked that for the frames of the chip, and our host for the losses that it saw. \
Our CAN program could not do this: when the other side started first, it gave way and sent later. \
Nothing was lost, but the standard lets both start together. \
The rows with a full bus therefore run a changed copy of it ([how](../can.md#a-node-that-starts-first-2026-12-26)). \
The chip did not change.

**What these wires cannot do.** The speeds of the SPI device are those that had worked before this run. \
At 2.25 MHz the microcontroller read the answers of the program one bit late; in simulation the limit of this program, which waits for the clock edge, is 2.27 MHz. \
At 4.5 MHz the Protocol Block was right in only two of the four clock modes; an earlier version of it, with direct wires instead of 220 Ohm in each line, was right at 9 MHz in mode 3 ([record](../pblock.md)). \
The three pins of our FPGA that we measured are also weak: they raise a line to about 1.4 V only, and a pull-up resistor has to do the rest ([measurement](../../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)). \
Two lines have one, so the chip can drive only these two, and an SPI controller drives three. \
Here it sent its clock and its data, and no select. \
The serial unit of the microcontroller took one bit with each clock, and a timer with a DMA channel sent the reply bits. \
So the submitted version, as SPI controller, has not met a real SPI unit.

The seeds of the data came from a hash. \
A second script, which shares no code with the judge, gives the same result for every row.

Evidence: [`evidence/board_g474_units_c16c4d8b_20261226`](../../evidence/board_g474_units_c16c4d8b_20261226/summary.md).

### Two protocols that the chip only received

On 2026-12-26 the same bitstream ran two more programs of the chip: `swo.pe` and `i2s.pe` of `firmware/`, with their pin numbers changed. \
Here the units of the STM32G474 send, and the chip only receives. \
Its ITM and TPIU trace units put SWO on pin PB3, as NRZ (UART) or Manchester code; a debugger normally reads this line. \
Its SAI1 audio unit is the I2S controller: it makes the bit clock, the word select and the data, and the chip is the target receiver. \
The board computer compares what the chip received with the numbers that the microcontroller sent.

| The chip as | Speed | The unit that sends | Program of the chip | Settings | Amount | Wrong |
|---|---|---|---|---:|---|---:|
| SWO receiver, NRZ (UART) | 125, 250 and 500 kbit/s | ITM and TPIU, on pin PB3 | `swo.pe`, other pins | 6 | 12,000 packets | 0 |
| SWO receiver, Manchester | 125 and 250 kbit/s | ITM and TPIU, on pin PB3 | `swo.pe`, other pins | 4 | 8,000 packets | 0 |
| I2S target receiver | bit clock 500 kHz, 16-bit slots, 15,625 frames/s; bit clock 1 MHz, 32-bit slots, 15,625 frames/s; bit clock 1 MHz, 16-bit slots, 31,250 frames/s; bit clock 2 MHz, 32-bit slots, 31,250 frames/s | SAI1 as controller: bit clock, word select, data | `i2s.pe`, other pins | 4 | 694,690 frames checked, of 3,750,016 sent | 0 |

In 7 more runs something was wrong on purpose: a planted error in the chip's program, or the two sides set differently. \
It showed each time.

**What this run does not show.** The chip only received: its own SWO and I2S transmitters were not part of this run. \
SWO in Manchester code at 500 kbit/s and SWO in NRZ at 1 Mbit/s were not among the rows. \
The chip is the submitted design in an FPGA. \
The rows, their amounts and the rules were time-stamped before the run.

Evidence: [`evidence/board_g474_swo_i2s_c16c4d8b_20261226`](../../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md).

### Protocols from the lottery, and PS/2

On 2026-12-26 the same bitstream ran the firmware of five protocols that a public lottery had picked after the circuit was fixed, and PS/2, the one protocol named by the competition that had not met a real device. \
On the microcontroller's side the protocol is checked by something that we did not write: a hardware unit, or public code run unchanged ([where it comes from](../../evidence/board_g474_lottery_c16c4d8b_20261226/third_party.md)).

| Protocol | The chip as | What checked it, not ours | Result |
|---|---|---|---|
| M-Bus | meter, `mbus.pe` | libmbus, public code, unchanged, makes every request and parses every answer; USART1 checks parity, framing and noise | 6 of 6 rows passed: 600 of 600 requests made by libmbus answered as the rules want, in 60 rounds; 240 answers with the meter's data, each parsed by libmbus |
| SeaTalk 1 | talker and listener, `seatalk1.pe` | USART1 in its single-wire mode with 9-bit characters | 6 of 6 rows passed: chip to G474: 400 of 400 datagrams right; G474 to chip: 200 of 200 reported right by the chip |
| DS1302 | the clock chip, `ds1302.pe`, other pins | arduino-ds1302, public code, unchanged, compiled for the microcontroller | 3 of 3 rows passed: 6,000 rounds of driver calls: the time right 6,000 times, the RAM right 6,000 times; the clock checked in 2 rows |
| HDQ | battery gauge, `hdq_device.pe` | hdq.py of hdq_python, public code, unchanged, on the PC; USART1 in single-wire mode is its serial port | 4 of 4 rows passed: 1,280 of 1,280 register pairs printed by hdq.py as the seed has them; 22 of 22 runs of hdq.py ended without an error |
| PlayStation pad | the pad, `psx_pad.pe`, other pins | SPI1 as the console; the acknowledge line is not connected | 3 of 3 rows passed: 36,000 of 36,000 pad accesses answered right, 0 wrong; 4,000 of 4,000 memory-card accesses left unanswered, as a pad must |
| PS/2, not drawn | keyboard, `ps2_device.pe` | TIM3 captures every falling clock edge, and DMA reads or writes the data line there; the program that checks the frames is ours | 9 of 9 rows passed: keyboard to G474: 6,000 of 6,000 scan-code frames right; G474 to keyboard: 2,000 of 2,000 commands acknowledged, 2,000 answered right; 1,100 of 1,100 frames stopped by the G474 and sent again right |

In 12 more runs something was wrong on purpose; it showed each time.

**What this run does not show.** No meter, boat instrument, clock chip, battery, console or keyboard of a maker took part: the other side was one microcontroller, at 3.3 V. \
The chip as PS/2 host did not run, the acknowledge line of the pad was not connected, and no SeaTalk collision was made on the wire. \
The chip is the submitted design in an FPGA. \
The rows, their amounts and the rules were time-stamped before the run.

Evidence: [`evidence/board_g474_lottery_c16c4d8b_20261226`](../../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md).

### Protocols that did not exist, on real wires

![How the test on real wires was made. From the text of one protocol, AI agent C had written the chip's program, and AI agent D, who sees the text and the wiring but nothing of the chip, writes the other side for a microcontroller. The chip, in an FPGA, and the microcontroller meet on one to four wires. D's judge compares every byte, and every time that the text limits.](../fig/invented_wires.png)

Twelve protocols were [put together by a public random number](../../heldout/invented/README.md) after the circuit was frozen, and had run in simulation only. \
For eight of them other AI agents, three in all, wrote the other side for the STM32G474. \
They got the text of the protocol, the wiring and the number of planted errors, and nothing of the chip: not the program, not the tests, not the manual ([what they opened](../../evidence/board_invented_c16c4d8b_20261227/authors.md)). \
A fourth agent, which knows the chip's programs, put the bench together. \
It also changed how the code of the other side is compiled and stored, the moment at which `inv_od` notes one edge, and some waits in three lists of exchanges; the eight judges stayed as they were. \
The chip ran the program that had been judged in simulation (in `inv_fd` the pin numbers were changed to fit the wires, and the frozen tests pass with them). \
The rows, the amounts and the rules were time-stamped before the run.

| Protocol | Wires | Exchanges that were right | Those with a mistake made on purpose, handled as the text says | Times of the chip checked against the text |
|---|---|---|---|---|
| [`inv_w1`](../../heldout/invented/inv_w1/spec.md) | one wire, both directions | 500 of 500 | 100 of 100 | 37,416, none outside |
| [`inv_w2`](../../heldout/invented/inv_w2/spec.md) Slowtail | one wire each way | 500 of 500 | 134 of 134 | 54,048, none outside |
| [`inv_cd`](../../heldout/invented/inv_cd/spec.md) | a clock and one data wire | 500 of 500 | 100 of 100 | 610,143, none outside |
| [`inv_od`](../../heldout/invented/inv_od/spec.md) | open-drain clock and data | 500 of 500 | 152 of 152 | 109,731, none outside |
| [`inv_cb`](../../heldout/invented/inv_cb/spec.md) Longburst | bursts of a carrier, one wire each way | 500 of 500 | 100 of 100 | 766,824, none outside |
| [`inv_dp`](../../heldout/invented/inv_dp/spec.md) | two wires with opposite levels | 500 of 500 | 132 of 132 | 40,940, none outside |
| [`inv_ds`](../../heldout/invented/inv_ds/spec.md) | data and strobe, a pair each way | 500 of 500 | 110 of 110 | 62,316, none outside |
| [`inv_fd`](../../heldout/invented/inv_fd/spec.md) | a clock, a select and a data wire each way | 500 of 500 | 100 of 100 | 4,815, none outside |

A mistake on purpose is, for example, a wrong check sum, a missing answer or a wrong length. \
In 20 more runs the chip got a program with a planted error; the judge noticed each. \
All 36 lists of exchanges also ran in a simulation of the chip, with the same programs. \
The 16 without a planted error came out the same; in three of the 20 with one, the number of right exchanges was slightly different ([table](../../evidence/board_invented_c16c4d8b_20261227/simulation/board_against_simulation.tsv)).

![Vivado's logic analyzer shows the two wires of Slowtail, one of the twelve protocols that did not exist. The microcontroller asks with the letters J a n e, and the chip answers with S t r e e t. Each frame also carries the time since the last reset, 3.0 seconds, and a check.](vivado_v4_slowtail.png)

Slowtail, one of the twelve, on real wires, recorded in Vivado. \
The microcontroller asks, the chip answers, and each frame carries the time since the last reset. \
The start of a frame, its kind and the time, runs at twice the speed of the rest. \
The row below the waves was added: the same recording, read by the rules of the text. \
The recording and the program that reads it are in the folder [`picture`](../../evidence/board_invented_c16c4d8b_20261227/picture) of the evidence, [the unchanged screen](src/vivado_v4/slowtail.png) is here. \
For this picture alone the words were chosen; the test itself uses random bytes.

**What this does not show.** The other four protocols need more wires than this bench has, or more wires that the chip drives. \
The other side is one microcontroller, programmed for this test, a few centimetres away. \
The agents share one kind of AI model, so a sentence of the text that both read in the same wrong way would not show. \
The chip is the submitted design in an FPGA.

Evidence: [`evidence/board_invented_c16c4d8b_20261227`](../../evidence/board_invented_c16c4d8b_20261227/README.md).

## Faster protocols that did not exist, replayed

The [five faster protocols](../../heldout/invented_fast/README.md) have bits or clocks of 120 to 340 ns. \
The inputs that their tests give the chip in simulation were recorded and played into the submitted circuit in the FPGA, and the pins were compared with the simulation. \
No other device takes part, and nobody reacts to what the chip sends.

**It passed in two runs of two.** All 39 tests gave the outputs of their simulation, and every control did what was predicted ([record](../../evidence/board_fast_second_8ead8296_20261227/README.md)).

Seven more tests cannot be played this way: the replayer changes its outputs once per clock, and the Protocol Block samples twice.

## Finished parts of the FPGA board

The FPGA board carries parts that we did not make and cannot program. \
The submitted circuit (`src/` 8c316b21) ran at 50 MHz, in two FPGA images, one for each test:

| Part | What the chip did | What judged it | Result |
|---|---|---|---|
| FTDI FT4232H, channel D, and the Linux driver `ftdi_sio` of the PC | sent back every character that it received, at 115,200 baud to 3.1 Mbaud, in five formats | the bytes that came back, and the errors that the driver and the chip counted | PASS: 10 of 10 rows right, 5,636,096 bytes echoed without an error; 4 of 4 controls failed as they must |
| M24C08 EEPROM, INA226, TCA6416A behind a TCA9548A switch | talked to them over I2C at settings of 100 and 400 kHz (the second is about 350 kHz with these rise times, by our model), between two readings of Linux | the readings of Linux before and after each window, and a list of allowed transfers | PASS: at 100 kHz 20 of 20 windows good; at 400 kHz 20 of 20 windows good, 40,960 EEPROM bytes read in all |

On I2C the chip wrote only to the switch: the channel values 0x01 and 0x08 and the value that it had at the start. \
From the memory, the power meter and the port expander it only read, each time after sending the address of what it read. \
The contents of the EEPROM are not published, only their hash and counts. \
The UART and I2C lines pass level shifters on the board, so this says nothing about the chip's own pads ([evidence](../../evidence/board_parts_8c316b21_20261227/summary.md)).

## A web page for Chrome

![Chrome's window with the page from the chip: visit number and the level of a pin, with two links that set it. Below, five boxes from the browser to the chip: Chrome and Linux, not ours; a small script that frames packets, ours; a USB converter, not ours; this chip, the web server, ours.](web_page.png)

A program of 886 words in one core speaks UART, SLIP, IPv4, ping, and as much TCP and HTTP as one page needs. \
The partner was Linux with ping, curl and Chrome, all unchanged. \
A small script of ours stood between Linux and the USB serial converter of the FPGA board. \
It adds and removes the SLIP frame, writes down every packet, and in two rows it turns single bits.

All 15 rows passed ([record](../../evidence/board_web2_ec9efff6_20261227/README.md)):

| Bit rate | Amount | What | Packets with a turned bit | Result |
|---|---|---|---|---|
| 921,600 | 1,090 pings | pings of many sizes, data drawn by the seed | 0 | PASS |
| 3,000,000 | 1,090 pings | pings of many sizes, data drawn by the seed | 0 | PASS |
| 921,600 | 6,000 page requests | one client, one page after the other | 0 | PASS |
| 2,000,000 | 12,000 page requests | one client, one page after the other | 0 | PASS |
| 3,000,000 | 15,000 page requests | one client, one page after the other | 0 | PASS |
| 3,000,000 | 12,000 page requests | eight clients at the same time: the page, the pin to 1 and to 0, a page that is not there | 0 | PASS |
| 3,000,000 | 2,400 page requests | four clients, some packets to the chip get one turned bit | 636 | PASS |
| 921,600 | Chrome | Chrome: a window with the page, a click on the link that moves the pin, the text of the page | 0 | PASS |
| 2,000,000 | Chrome | Chrome: a window with the page, a click on the link that moves the pin, the text of the page | 0 | PASS |
| 3,000,000 | Chrome | Chrome: a window with the page, a click on the link that moves the pin, the text of the page | 0 | PASS |

Every packet from the chip was compared with the expected one, byte for byte. \
5 of 5 planted mistakes were noticed.

**What this does not show.** It is not a full TCP: the chip never sends again by itself, and it closes after one answer. \
It is no test of Ethernet, which has [its own run](#a-pc-over-an-ethernet-cable). \
The chip keeps no table of connections, and when many requests come at once it drops some, which Linux sends again. \
The pin that the page sets does not leave the FPGA in this build.

## A PC over an Ethernet cable

A cable joins the chip to the USB network card of a Linux PC. \
Nothing in the card or in the TCP/IP of Linux was made for this chip; a small program of ours carries the frames between the two. \
The Protocol Block sends and receives the frames at 10 Mbit/s. \
Two programs, loaded one after the other, answer: one ping, ARP and UDP, the other TCP. The second has no ARP, so for it the PC was told the chip's address.

| The PC | What came back |
|---|---|
| pings the chip 1,000 times | 1,000 answers |
| sends 200 UDP packets of 1 to 60 bytes | the same 200 packets |
| opens 300 TCP connections, one after the other, and sends 1 to 4,096 random bytes in each | the same bytes, 300 times |
| opens 50 more while that small program drops 5 % of the frames in each direction | the same bytes, 50 times; both sides sent the lost ones again |
| does not read for 3 seconds, 10 times | the chip waited each time and sent no more than the PC had room for |

Four more programs had a mistake put in on purpose. \
With two of them no connection worked; the other two brought back every byte, and our rules for the PC's room and for the waiting times noticed them ([record](../../evidence/board_kd240_tcp_8d3493e8_20261228/summary.md)).

<table>
<tr><th width="50%">In the FPGA (Vivado)</th><th width="50%">On the PC (Wireshark)</th></tr>
<tr><td width="50%" valign="top"><b>Ping:</b> the question on the receive line RX, and 29 us later the answer on TD+ and TD-. The short block on RX at that moment is the chip's own signal, which couples over.<br><img src="vivado_v4_ping.png" width="384" alt="Vivado recording of the receive line and of TD+ and TD-: a ping from the PC, and right after it the answer of the chip"></td>
<td width="50%" valign="top"><b>Ping:</b> first the PC asks for the chip's address, then the pings with their answers.<br><img src="wireshark_v4_ping.png" width="384" alt="Wireshark on the PC: the question for the chip's address and its answer, then pings, each with the answer of the chip"></td></tr>
<tr><td width="50%" valign="top"><b>TCP:</b> the PC asks for a connection (SYN), and the chip accepts it (SYN, ACK).<br><img src="vivado_v4_tcp.png" width="384" alt="Vivado recording of the first two frames of a TCP connection: SYN from the PC, then SYN and ACK from the chip"></td>
<td width="50%" valign="top"><b>TCP:</b> a whole connection: 48 bytes go to the chip and come back.<br><img src="wireshark_v4_tcp.png" width="384" alt="Wireshark on the PC: a TCP connection from the first frame to the last; the chip sends the data back"></td></tr>
</table>

The rows below the signals in Vivado were added by [a script](src/make_eth_wave.py), which reads the frames from the same recording; the rest is [as Vivado showed it](src/vivado_v4). \
Wireshark shows recordings of the run; the names PC and chip come from its list of names.

The chip holds one frame at a time. \
The PC sends the first data right behind its ACK, so in 279 of the 300 connections it had to send them again, 0.2 seconds later. \
In the last picture the PC sent its FIN right behind another frame, so it sent it again 0.2 seconds later; the black row is that.

**The wires:**

| Chip | KD240 | To |
|---|---|---|
| P4, TD+ | J2-3 | 33 Ohm and 0.1 uF, then the receive pair of the network card |
| P5, TD- | J2-5 | 33 Ohm and 0.1 uF, then the same pair |
| P6, receive | J2-8 | one wire of the card's transmit pair |

A 10BASE-T receiver chip would give a quiet line as 0. \
Here a pin of the FPGA reads the line, which rests at 1, and [a small circuit beside the chip](../../fpga/kd240_chip/rxsq/rx_squelch.v) makes the 0.

## The submitted version, seen in Vivado

![The Vivado window with the submitted version inside the FPGA. On the left the list of its blocks. In the middle the FPGA, with the blocks of the chip in color: the two cores, their two Protocol Blocks, the memories and, small and red, the launcher; beside them Vivado's own logic analyzer. Below, the timing summary: all timing constraints are met, with 4.019 ns to spare at 50 MHz.](vivado_v4_device.png)

This is Vivado 2023.1 with the finished design of bit `c16c4d8b`, the one that ran against the STM32G474. \
The chip is the block `u_chip`. \
Its parts have the colors of [the layout](../fig/fig17_die.png); gray is the rest of the chip. \
The logic analyzer belongs to Vivado, not to the chip. \
The timing summary covers the whole design; the 4.019 ns belong to the chip's 50 MHz clock.

![Two enlarged parts of one SPI transfer, recorded in Vivado: the clock of the host (SCK) and the data of the chip (MISO). Left, at first: the data changes 100 ns after the falling clock edge. Right, after 35 clocks: it changes 20 ns after it.](vivado_v4_launcher.png)

In the second screen the chip is an SPI device in bit `27f8cb46`. \
The host is the SPI controller built into the Zynq chip, at 977 kHz ([the run](../../evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md)). \
One sample is 20 ns.

This is the read before the ones that count: in it the launcher learns the clock. \
Until then its edges are held back, and only the first bit of each byte, which the program places by itself, reaches the pin. \
So the chip sends `00 ff 00 ff 0c` here; the right reply, `00 a5 5a c3 3c`, comes in the reads after it. \
These are all edges of the chip during the clock:

| After falling clock edge | The data changes | Who places the edge |
|---|---|---|
| 8, 16, 24, 32 and 40 | 5 samples later, 100 ns | the program |
| 36 and 38 | 1 sample later, 20 ns | the launcher, told to aim at the clock edge itself |

The samples are in [sck_edges.csv](../../evidence/board_ps_spi_v2_27f8cb46_20261225/run/04_capture_data/sck_edges.csv). \
The names and colors of the four rows were set in Vivado. \
The name tags, red boxes, titles and time marks were added by [a script](src/make_vivado_v4.py) to [the unchanged screens](src/vivado_v4). \
The picture shows two parts of the transfer; the [whole one](src/vivado_v4/spi_whole.png) has all 40 clocks, with the chip select and the data of the host.

### Recordings of the submitted version with an STM32G474

Bit `c16c4d8b`, with the four wires of [the runs with this microcontroller](#judged-by-hardware-that-is-not-ours). \
These recordings are for looking; the runs that count have rules fixed before them (last column).

| Recording | What it shows | File | The run that counts |
|---|---|---|---|
| ![Vivado recording of the UART lines to and from the chip, with the bytes that sigrok reads: the chip returns each byte it gets](vivado_v4_uart.png) | **UART**, 1 Mbaud: the microcontroller sends bytes, and the chip sends each one back. | [`uart.vcd`](../../evidence/board_recordings_c16c4d8b_20261227/uart.vcd) | [run](../../evidence/board_g474_units_c16c4d8b_20261226) |
| ![Vivado recording of I2C clock and data, with the address and the bytes that sigrok reads](vivado_v4_i2c.png) | **I2C**, 417 kHz: the microcontroller reads from the chip. | [`i2c.vcd`](../../evidence/board_recordings_c16c4d8b_20261227/i2c.vcd) | [run](../../evidence/board_g474_units_c16c4d8b_20261226) |
| ![Vivado recording of an SPI transfer: the chip's data change 120 ns after the falling clock edge, just after the rising edge at which the microcontroller reads](vivado_v4_spi_fall.png) | **SPI**, 4.5 MHz, **before the search**: the chip waits for each falling clock edge and answers 120 ns after it.<br>`BF 9E 1F 7E` should come back.<br>When the clock rises, and the microcontroller reads, the wire shows `1F CE 1F 3E`.<br>All 5 replies in the recording are wrong. | [`spi_fall.vcd`](../../evidence/board_recordings_c16c4d8b_20261227/spi_fall.vcd) | [run](../../evidence/board_selftune_c16c4d8b_20261226) |
| ![Vivado recording of the same SPI transfer after the search: the chip's data change 60 ns before the falling clock edge, and the microcontroller reads them right](vivado_v4_spi_tuned.png) | **After the search** the chip knows when it is read, and its data change 60 ns before the clock falls, long before the microcontroller reads at the next rise.<br>`C9 F6 F1 1C` comes back as it was written, and so do the other 4 replies. | [`spi_tuned.vcd`](../../evidence/board_recordings_c16c4d8b_20261227/spi_tuned.vcd) | [run](../../evidence/board_selftune_c16c4d8b_20261226) |
| ![Vivado recording of an SD card read over SPI: the first bytes of the block that the chip sends, which spell HELLO](vivado_v4_sd.png) | **SD card**: the microcontroller's driver asks for block 65, and the chip answers as the card: `HELLO`. | [`sd.vcd`](../../evidence/board_recordings_c16c4d8b_20261227/sd.vcd) | [run](../../evidence/board_sdcard_c16c4d8b_20261226) |
| ![Vivado recording of the start of a CAN frame, with the identifier, the length and the first bytes that sigrok reads](vivado_v4_can.png) | **CAN**, 500 kbit/s: a frame from the microcontroller; the chip acknowledges it. | [`can.vcd`](../../evidence/board_recordings_c16c4d8b_20261227/can.vcd) | [run](../../evidence/board_g474_units_c16c4d8b_20261226) |
| ![Vivado recording of the two SWD wires, clock and data. Below them what they say: the debugger asks A5, the chip answers OK and 0BB11477](vivado_v4_swd.png) | **SWD**, 538 kHz: ARM's CMSIS-DAP code on the microcontroller reads the ID of the chip, its debug target. sigrok calls the request `IDCODE`; its eight bits are `A5`. | [`swd.vcd`](../../evidence/board_recordings_dap_c16c4d8b_20261227/swd.vcd) | [run](../../evidence/board_dap_c16c4d8b_20261227/README.md) |
| ![Vivado recording of the four JTAG wires. Below them what they say: the debugger resets the chip's test port, and the chip sends 4BA00477](vivado_v4_jtag.png) | **JTAG**, 1.1 MHz: the same code resets the test port of the chip and shifts out its 32-bit `IDCODE`, the lowest bit first. | [`jtag.vcd`](../../evidence/board_recordings_dap_c16c4d8b_20261227/jtag.vcd) | [run](../../evidence/board_dap_c16c4d8b_20261227/README.md) |

[A script](src/make_vivado_waves.py) added the rows with the bytes of sigrok to [the unchanged screens](src/vivado_v4). \
For SWD and JTAG it was [another one](src/make_dap_wave.py). \
Everything else is Vivado's.

## Setups and screens of earlier versions

These are setups and Vivado ILA screens of the board runs of earlier RTL.

| [SWD](earlier_versions.md#swd-the-chip-reads-an-stm32g474) | [USB](earlier_versions.md#usb-a-pc-enumerates-the-chip) | [CAN](earlier_versions.md#can-the-chip-and-the-kd240-at-500-kbits) | [10BASE-T](earlier_versions.md#10base-t-a-pc-network-card-receives-the-chip) | [SPI, Protocol Block (then shift unit)](earlier_versions.md#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) |
|---|---|---|---|---|
| <img src="setup_swd.png" width="200" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up."> | <img src="setup_usb.png" width="200" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device.<br>J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> | <img src="setup_can.png" width="200" alt="CAN setup: this chip, in an FPGA board (ZCU104), sends TXD from J55-2 and receives RXD on J55-4 through a CAN transceiver, whose CANH and CANL go to a KD240 board, the other CAN node, at 500 kbit/s."> | <img src="setup_eth.png" width="200" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card."> | <img src="setup_su_spi.png" width="200" alt="SPI setup: this chip, in an FPGA board (ZCU104), is the SPI master at 12.5 MHz.<br>Data out goes from J55-5 to PA7 of an STM32, data in comes from PA6 to J55-7, and the clock goes from J55-8 to PA5."> |
| <img src="swd_host_ila.png" width="200" alt="Vivado ILA of an SWD read by the chip"> | <img src="usb_ila.png" width="200" alt="Vivado ILA of a USB transaction"> | <img src="can_ila.png" width="200" alt="Vivado ILA of a CAN frame sent by the chip"> | <img src="eth_ila.png" width="200" alt="Vivado ILA of a 10BASE-T frame"> | <img src="su_spi_ila.png" width="200" alt="Vivado ILA of an SPI transfer by the Protocol Block, then called shift unit"> |

The setups and screens above are of bit `cc9fbbae` (2026-11-19, the circuit before it had the Protocol Block, then called shift unit) and, for the Protocol Block, of bit `f6e7c3de` (2026-11-20); bit `0eeefc8d` (`src/` `333edc3a`) ran USB, CAN, SWD and 10BASE-T transmit again on 2026-11-23, with its own ILA captures in [its evidence](../../evidence/board_retest_submitted_0eeefc8d_20261123). \
In these copies the Tcl console text and cable serial numbers are blurred.
