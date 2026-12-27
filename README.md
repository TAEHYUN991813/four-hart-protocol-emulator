![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/gds.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/test.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/docs.yaml/badge.svg?branch=submission)

# Four-Hart Protocol Emulator

**Load a program, and this chip speaks a bus protocol. As a device it can also find out when its host reads each bit. A probe cannot show that moment: it shows when a line changes, not when somebody reads it.** \
Everything that the chip speaks is a program for its four small processors, called harts: the nine protocols that the competition names, and 31 others, drawn with a public random number after the circuit was frozen: 14 known ones, and 17 that had not existed before.

An entry to the Jane Street Protocol Emulator ASIC Competition, made for [Tiny Tapeout](https://tinytapeout.com). It runs in an FPGA today; there is no silicon yet.

**[The whole story in ten minutes](docs/writeup.md)** | **[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** | **[Video, two minutes](https://taehyun991813.github.io/four-hart-protocol-emulator/#video)** | **[Every claim and its evidence](docs/submission.md)**

![Four replies of the chip under the host's clock, each changing from bit 1 to bit 2 at another moment. The time from the host's read of bit 1, the early end, to its read of bit 2, the late end, is shaded and called the window. A reply that changes inside the window is read right; one that changes before or after it is read wrong.](docs/fig/fig00_claim.png)

The chip answers its host again and again, and each time it changes the data line at another moment. The answers that are read right form a window, and its two ends are the moments when the host reads. Then the chip answers in the middle. **Why it matters:** a timing that fits one host can fail with the next. One fixed setting was right for one SPI host at six clocks, up to 5.5 MHz. When the host read at the other clock edge, the same setting got all 12,000 reads wrong. The program that searches first got none of 1,236,000 wrong ([run](evidence/board_spi_phase_c16c4d8b_20261227/README.md)).

**How does the chip know what was read right?** The host has to show it. CAN and SD card hosts repeat a bad transfer by themselves. OpenOCD, a program that debugs microcontrollers, asks again or sends one more reset. Most SPI and I2C hosts need a small program of ours that sends back what it read.

- **Flexible.** Three times we froze the circuit and let a public random number choose protocols. All 31 pass their tests in simulation, with new programs only; 17 of them had not existed before.
- **Checked.** A microcontroller kept its read moment secret until the chip had answered. In 9,388 trials, after one calibration, the answers were 6 ns off on average. When the host read close to the rise of the clock, as most SPI hosts do, it was 26 ns ([both runs](#is-the-answer-true)).
- **On real wires.** With a microcontroller the chip ran 29 protocols, among them seven of the nine. USB failed on our damaged board.
- **Understood by others.** 48 of the 60 wire decoders of [sigrok](https://sigrok.org), a public program, read what the chip sends.

## A protocol is a program

A PC or a microcontroller loads the program into the chip over SPI. The harts run it and set or read eight pins, each hart one instruction every 40 ns, whatever the others do. This is the sending half of a UART, [`firmware/uart.pe`](firmware/uart.pe), and below it the wire:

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

`twait` waits for an exact moment, so all bits have the same length. **[Change this program in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)**.

No block of the chip is made for one protocol. For slow buses a program sets and reads the pins itself. For fast ones, such as USB and Ethernet, two circuits, the **Protocol Blocks**, move the bits of a frame, and the program sets their rules for bit stuffing, line code and check sum. They hold 46 % of the chip's flip-flops. Each of the two cores has room for 1,024 instructions: the UART takes 23, a USB device 657, and our largest program 833.

## Can it run a protocol that it was not designed for?

Every one that was drawn so far. We knew the nine protocols while we built the chip, so three times we froze the circuit and let a public random number choose others:

| Drawn | Pass in simulation | Ran over real wires |
|---|---|---|
| **14 from our list of <!-- num:heldout_candidates -->28<!-- /num -->,** among them a pager code, the PlayStation controller and TCP over Ethernet ([all](docs/flexibility.md)) | all 14 | [5](evidence/board_g474_lottery_c16c4d8b_20261226/summary.md) |
| **12 that did not exist,** each with its own wiring, codes and rules ([all twelve](heldout/invented/README.md), [an example](heldout/invented/example/README.md)) | all 12 | [8](docs/board/README.md#protocols-that-did-not-exist-on-real-wires) |
| **5 that did not exist and are faster,** with bits or clocks of 120 to 340 ns ([all five](heldout/invented_fast/README.md)) | all 5 | not run |

Of the 14, seven failed at first: four times our program was wrong, three times our test, never the circuit. After the first draw the circuit got four small additions; no drawn program uses them, and all 14 pass again on the submitted circuit. The other 17 did not exist: the number drew only their features, and AI agents made them in this way, with 10 to 94 minutes of programming for each:

![Five numbered steps from left to right. The circuit is frozen before step 1. 1: a public random number draws the features: speed, codes, checks and special rules. 2: AI agent A writes the protocol; it sees one page of limits, not the chip. 3: AI agent B writes the tests; it sees the protocol and the test bench. Then the tests are frozen. 4: AI agent C writes the program; it sees the protocol, the tests and the chip's manual. 5: all tests run again on the frozen circuit, and they must notice mistakes planted on purpose.](docs/fig/invented_flow.png)

**Eight of the 17 met a partner over wires.** Other agents wrote its side for a microcontroller, from the text alone; after the first runs we made some of its waits longer. 4,000 exchanges, 928 of them with a mistake made on purpose: the chip always did what the text says. Later, new agents wrote second tests from the text alone, for the nine that had not met a real partner: 89 of 90 passed at the first run, and the last one was a mistake in the new test; corrected, it passes too. They noticed 23 of 27 planted mistakes ([record](evidence/second_tests_8c316b21_20261227/README.md)).

![Vivado's logic analyzer shows the two wires of Slowtail, one of the twelve protocols that did not exist. The microcontroller asks with the letters J a n e, and the chip answers with S t r e e t. Each frame also carries the time since the last reset, 3.0 seconds, and a check.](docs/board/vivado_v4_slowtail.png)

[Slowtail](heldout/invented/inv_w2/spec.md), one of the twelve, over real wires, recorded in Vivado. The microcontroller asks with `Jane`, and the chip answers `Street`.

**Try your own.** You write a page or two of text, your coding agent writes the tests and the program, and one command gives the verdict ([how](docs/your_protocol/README.md)). A hard one, with four wires each way and no clock, took 30 minutes and passes all ten tests ([trial](evidence/your_protocol_trial_8c316b21_20261227/README.md)). Or look at our [<!-- num:docs_protocol_pages -->99<!-- /num --> protocol pages](docs/protocols.md).

**What this does not show.** We knew the list of 28 while we built much of the circuit, the second core among it ([what changed](docs/flexibility.md)). The 12 are slow: two changes are at least 200 ns apart. Three of their programs broke a rule of the text that no test checked; each now has a repaired version beside it. One rule is beyond the chip alone, because a program cannot see that the queue to the computer is empty; its repair needs an extra wire and ran only in simulation ([which](heldout/invented/README.md#results)). And fast buses such as high-speed USB are out of reach: the chip follows an SPI clock of up to 5.9 MHz and sends one of up to 25 MHz ([limits](docs/overview.md#12-limits-and-known-issues)).

## The nine protocols that the competition names

A host starts a transfer; a device answers. The last column is the same circuit in an FPGA.

| Protocol | The chip is | Fastest in simulation | On real wires |
|---|---|---|---|
| [UART](docs/uart.md) | sender and receiver | 3.125 Mbaud | 18,400,000 characters, up to 3.125 Mbaud, none wrong |
| [SPI](docs/spi.md) | host or device | as host 25 MHz, as device 5.9 MHz | as device: 40,000 transfers at 1.125 MHz, none wrong; up to 5.5 MHz with the edge launcher |
| [I2C](docs/i2c.md) | host, device or listener | 1 MHz, with clock stretching | 7,000 messages, up to 417 kHz, none wrong |
| [CAN 2.0](docs/can.md) | a full node | 500 kbit/s | 35,100 frames, up to 500 kbit/s, none wrong |
| [PS/2](docs/ps2.md) | host or device | 16.7 kHz, the limit of the standard | keyboard: 6,000 key codes, none wrong |
| [SWD](docs/swd.md) | host or device | device 1.2 MHz | as device: 100,005 transfers, up to 0.96 MHz, none wrong. As host: only an earlier version |
| [JTAG](docs/jtag.md) | host or device | host 3.125 MHz | as device: 60,056 scans, up to 1.14 MHz, none wrong. As host: only an earlier version |
| [USB](docs/usb_fs.md) | device | 12 Mbit/s | **failed** on our damaged board. An earlier version worked with a PC at 12 Mbit/s |
| [Ethernet, 10BASE-T](docs/ethernet_pb.md) | sender and receiver | 10 Mbit/s | not run. An earlier version, which had an Ethernet circuit, sent 50 of 50 frames to a PC |

The partner was a microcontroller, an STM32G474. Its own circuits check parity, CRC and acknowledge, and cannot share a mistake with our programs. For SWD and JTAG it ran ARM's own probe program, with OpenOCD on the PC, neither changed. Our test code checks the rest ([every run](docs/board/README.md#judged-by-hardware-that-is-not-ours), [the nine, one by one](docs/brief.md)). A later run of eight hours had errors in [five of 550 tests](#not-done-and-what-failed). With this partner the chip also ran 14 known protocols that are not in this table: SMBus, LIN, smart card, DMX512, Modbus, encoder and servo (only sent), SWO and I2S (only received), and five of the drawn ones: M-Bus, SeaTalk, HDQ, DS1302 and the PlayStation controller.

## How the chip finds when the other side reads

For each clock the host reads the data line once. The moment depends on the host, its settings and the wires, and a data sheet gives only limits that fit every chip of a type.

The chip tries 48 moments: first in steps of 80 ns, then in steps of 20 ns around the two ends of the window. The early end can lie *before* the clock edge that a program waits for, and then the program is too late to find it. So a small circuit, the **edge launcher**, measures the host's clock and predicts the next edge.

![Two Vivado recordings of the same SPI transfer at 4.5 MHz, a few clocks each. Left, before the search: the chip changes its data 120 ns after the clock falls, just after the microcontroller reads at the rising edge, so it reads 1F CE 1F 3E instead of BF 9E 1F 7E. Right, after the search: the chip changes its data 60 ns before the clock falls, long before the next read, and C9 F6 F1 1C comes back right.](docs/board/vivado_v4_search.png)

The real wires, recorded in Vivado, with an SPI clock of 4.5 MHz (SCK). Before the search the chip waits for the clock to fall, and its bit (MISO) comes after the microcontroller has read. After the search it changes the line 60 ns *before* the clock falls.

<a href="https://taehyun991813.github.io/four-hart-protocol-emulator/demo/"><img src="docs/demo/search.gif" width="620" alt="A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off."></a>

The same search in your browser: you hide two numbers, and the simulated chip finds both ([open the page](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)).

### Is the answer true?

A microcontroller chose its read moment at random. Before the chip's answer it printed a hash of this moment and of a long random number, and after the answer the moment itself ([both runs](docs/board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it)):

| 10,000 trials over real wires | 5,000 more, with the read close to the rise of the clock, as most SPI hosts do it |
|---|---|
| 6 ns off on average, 29 ns at worst | 26 ns off on average, 85 ns at worst |

In 612 of the first the hash was false on purpose, and all 612 were noticed. Two fixed delays, from wires, pins and the host, are taken off; they were measured before, in 64 trials with known numbers.

It also works with hosts that we did not make: the SPI, I2C and CAN controllers of an AMD processor, the SD card driver of a public operating system, and ARM's debug probe. Over JTAG at 1.70 MHz, our ordinary program got 0 of 100 starts of OpenOCD right on this board, and 100 of 100 after a search; a fixed earlier setting works there too ([run](evidence/board_dapjfind_c16c4d8b_20261227/summary.md)). On a UART it finds when the receiver reads ([each host, and how far off](docs/writeup.md#is-the-answer-true)).

**What is it good for?** When a host starts the search, the chip sets its own timing for it. It was right as an SPI device up to 5.5 MHz, the fastest clock that we tried. Our programs without the launcher made their first errors at 2.25, 4.5 and 5.0 MHz ([table](docs/writeup.md#what-it-is-good-for)). The launcher gives the speed: on our board one fixed setting, 80 ns before the clock falls, fits all these clocks. The search finds such a setting by itself, also for a host that reads at the other clock edge.

**What is new?** A device that finds when its own host reads, on SPI, I2C or an SD card, on real hardware. We found this nowhere else ([what we searched](docs/novelty.md#the-measuring-idea), [what is not new](docs/writeup.md#what-it-is-good-for), [limits](docs/writeup.md#what-it-cannot-do-and-what-failed)).

## How it is built

![Simplified block diagram, from left to right: your PC or microcontroller, SPI, the host link, the two cores, the pin logic and the eight pins. Each core has a program memory, a shared memory and two harts. Four helpers have numbers. 1: a Protocol Block in each core, the one in core 1 a smaller copy. 2: the edge launcher and 4: the capture memory, both at the pin logic. 3: the delay lines between the pin logic and the pins.](docs/fig/chip_helpers.png)

Two cores hold two harts each, which take turns. Beside the harts stand four helpers (yellow) that a program sets up: the Protocol Blocks, the edge launcher, the delay lines, which move a change in steps of about 1 ns, and the capture memory, which records 512 pin changes with their times. On the board one hart searched while others ran UART and I2C programs, whose pins reached no other device; its answer was the same within 20 ns ([record](evidence/board_search_beside_c16c4d8b_20261226/summary.md)). More: [every block and path](docs/architecture.md), [compared with the PIO of an RP2040](docs/faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru).

<img src="docs/fig/fig17_die.png" width="620" alt="The final layout, 1.72 mm by 0.71 mm: five memories along the lower edge, and above and between them every flip-flop in the color of its block. The edge launcher, near the upper edge, is small.">

The final layout: IHP sg13cmos5l, 8x4 tiles, 50 MHz ([full description](docs/overview.md)).

## How it was tested

| Question | Answer |
|---|---|
| What is proved? | Each of the 65,536 instruction words does what the manual says, on both harts of a core, from any state ([proof](evidence/isa_proof_8c316b21_20261227/README.md)). Harts cannot disturb each other, except through what they share, such as pins, the launcher and the memory of their core. After a reset, the netlist of the final layout does the same as the source, with the memories left out of both ([verification](docs/verification.md#proved-not-proved-and-tried-to-break)) |
| Would the tests see a mistake? | We changed the circuit at random in <!-- num:mut5v4_valid -->1,650<!-- /num --> ways, one at a time. The tests caught 1,563, 200 of them only after we had added tests; 79 change nothing, and <!-- num:mut5v4_open -->8<!-- /num --> are open ([record](docs/mutation.md#fifth-campaign-v4-src-8c316b21)). All <!-- num:sub_controls_caught -->477<!-- /num --> mistakes that we planted ourselves were found ([evidence](evidence/controls_e80d7aa8_20261225)) |
| Do the tests pass? | <!-- num:sub_reg_tests -->1,473<!-- /num --> tests in <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs: none fails, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped for stated reasons ([evidence](evidence/regression_r6_8c316b21_20261225), [238 of the runs again on GitHub](evidence/ci_test_all_51777783606), where the last one takes too long) |
| Do others understand the chip? | 48 of the 60 wire decoders of sigrok read what the chip sends; seven of these protocols do not run at their own speed ([all 60](heldout/sigrok_list/README.md)) |
| Does the circuit work in hardware? | We played 180 simulated tests into an FPGA. 175 gave the right outputs. The other five count as failed: both sides drive one pin at once, which this replay cannot show ([evidence](docs/submission.md#8-the-design-runs-on-an-fpga-at-50-mhz)) |
| Does it fit? | Yes: 81 % of the area is filled, and the timing holds at 50 MHz ([layout](docs/overview.md#11-physical-implementation)). The Tiny Tapeout flow passes, with precheck and gate-level test ([official](evidence/official_ci_submission_20261226/README.md)) |

We wrote down what a hardware run had to show before it started, and a public service stamped the text ([how, and what this proves](docs/verification.md#time-stamps-of-the-records)).

## Not done, and what failed

- **No silicon.** Every hardware result comes from an FPGA. The delay lines exist only in the layout, and there only in simulation ([record](docs/dly.md#sdf-gate-level-run-of-the-final-netlist)).
- **USB.** A PC noticed the submitted version but could not read it. Our FPGA is damaged, which is the likely cause, not proved ([record](evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)).
- **Three small defects in the circuit,** found after the freeze: in rare cases a pin write undoes a launch, a short conflict on a pin is not reported, or one bit is wrong after a very short select pulse. No program here is affected ([errata](docs/errata.md)).
- **Five of 550.** In eight hours, five of 550 test runs had lost or wrong UART or SPI data; a second run, with the likely causes corrected, had none in 550, which can also be chance. Our test bench is the likely cause, not proved ([both](evidence/board_g474_soak2_c16c4d8b_20261226/summary.md)).
- **An SD card host that pauses after every byte.** Tested at one clock: our first correction failed ([record](evidence/board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)); a third version passed ([record](evidence/board_sdcard_third_c16c4d8b_20261227/summary.md)).
- **Few products of other makers.** Besides the microcontroller, the submitted version met five parts of the FPGA board: a USB serial converter and four I2C parts ([record](evidence/board_parts_8c316b21_20261227/summary.md)).
- **A web page over a serial line, after a failed run.** The chip answered 47,400 page requests of curl, and Chrome showed its page; the run before had failed, because our script on the PC ended before it had recorded the answer to the last packet ([both](docs/board/README.md#a-web-page-for-chrome)). It is not a full TCP: the chip never sends again by itself, and it closes after one answer. It is no test of Ethernet.
- **More:** [failures, also of earlier versions](docs/tour.md#not-done-and-what-failed), [every known limit](docs/overview.md#12-limits-and-known-issues).

## Try it

**In your browser:** [hide two numbers and let the chip find them](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/), [change a program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html), or [see 48 protocols](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html). All three run the chip's Verilog, translated to JavaScript.

<a href="https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html"><img src="docs/demo/protocols_top.png" width="620" alt="The page: a table of buttons, one for each of the 48 protocols, in six groups from chips on a board to debugging and codes. All are marked green, and a line below says that 48 of 48 ran in the browser and gave the recorded outputs."></a>

**On your computer:**

```sh
# download: about 170 MB
git clone --depth 1 https://github.com/TAEHYUN991813/four-hart-protocol-emulator
cd four-hart-protocol-emulator

# under a minute, only Python: count the main numbers of this page again from the logs
python3 tools/recheck.py

# simulate the chip (Ubuntu 22.04 or 24.04)
sudo apt-get install -y git make python3 python3-pip python3-venv iverilog
python3 -m venv ~/pe-venv && . ~/pe-venv/bin/activate
pip install -r test/requirements.txt
(cd test && make -B)                      # the chip's main test, 19 tests, about 14 minutes
```

[More commands, one for each claim, with the time each takes](docs/claims.md); one of them opens the 10,000 secrets and counts the trials again, in one second.

## The chip in an FPGA, seen in Vivado

Vivado, the design tool of the FPGA, shows the submitted version here, at 50 MHz and in the colors of the layout above ([about these screens](docs/board/README.md#the-submitted-version-seen-in-vivado)).

<img src="docs/board/vivado_v4_device.png" width="620" alt="The Vivado window with the submitted version inside the FPGA. On the left the list of its blocks. In the middle the FPGA, with the blocks of the chip in color: the two cores, their two Protocol Blocks, the memories and, small and red, the launcher; beside them Vivado's own logic analyzer. Below, the timing summary: all timing constraints are met, with 4.019 ns to spare at 50 MHz.">

The edge launcher at work: at first the program waits for the clock edge and answers 100 ns after it. After 35 clocks the launcher has learned the clock. It was told to aim at the edge itself, and now the answer comes within 20 ns.

![The Vivado window with a recording of one SPI transfer of 40 clocks: chip select, clock and data of the host, and the data of the chip. Two parts are enlarged. In the first, the data of the chip changes 100 ns after the falling clock edge. In the second, near the end, it changes 20 ns after it.](docs/board/vivado_v4_launcher.png)

The same version talks to a microcontroller over wires. The rows below the signals are what sigrok reads in the same recording ([the files](evidence/board_recordings_c16c4d8b_20261227)).

<table>
<tr><td width="50%" valign="top"><b>UART</b>, 1 Mbaud: the chip sends each byte back<br><img src="docs/board/vivado_v4_uart.png" width="384" alt="Vivado recording of the UART lines to and from the chip, with the bytes that sigrok reads: the chip returns each byte it gets"></td><td width="50%" valign="top"><b>I2C</b>, 417 kHz: the microcontroller reads from the chip<br><img src="docs/board/vivado_v4_i2c.png" width="384" alt="Vivado recording of I2C clock and data, with the address and the bytes that sigrok reads"></td></tr>
<tr><td width="50%" valign="top"><b>SD card</b>: the driver asks for block 65, and the chip answers: <code>HELLO</code><br><img src="docs/board/vivado_v4_sd.png" width="384" alt="Vivado recording of an SD card read over SPI: the first bytes of the block that the chip sends, which spell HELLO"></td><td width="50%" valign="top"><b>CAN</b>, 500 kbit/s: the chip acknowledges a frame<br><img src="docs/board/vivado_v4_can.png" width="384" alt="Vivado recording of the start of a CAN frame, with the identifier, the length and the first bytes that sigrok reads"></td></tr>
<tr><td width="50%" valign="top"><b>SWD</b>, 538 kHz: ARM's probe program asks for the ID, and the chip answers (<a href="evidence/board_recordings_dap_c16c4d8b_20261227">files</a>)<br><img src="docs/board/vivado_v4_swd.png" width="384" alt="Vivado recording of the two SWD wires, clock and data. Below them what they say: the debugger asks A5, the chip answers OK and 0BB11477"></td><td width="50%" valign="top"><b>JTAG</b>, 1.1 MHz: the same question over JTAG<br><img src="docs/board/vivado_v4_jtag.png" width="384" alt="Vivado recording of the four JTAG wires. Below them what they say: the debugger resets the chip's test port, and the chip sends 4BA00477"></td></tr>
</table>

<details>
<summary><b>Earlier versions: SWD, USB and Ethernet.</b> For each the wiring, the recording in Vivado, and what the other side saw (open here)</summary>

| [SWD](docs/overview.md#swd-the-chip-reads-an-stm32g474): the chip reads a microcontroller | [USB](docs/overview.md#usb-a-pc-enumerates-the-chip): a PC recognizes the chip | [Ethernet](docs/overview.md#10base-t-a-pc-network-card-receives-the-chip): a PC receives frames |
|---|---|---|
| <img src="docs/board/setup_swd.png" width="270" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up."> | <img src="docs/board/setup_usb.png" width="270" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device. J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> | <img src="docs/board/setup_eth.png" width="270" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card."> |
| <img src="docs/board/swd_host_ila.png" width="270" alt="Vivado ILA of an SWD read by the chip"> | <img src="docs/board/usb_ila.png" width="270" alt="Vivado ILA of a USB transaction"> | <img src="docs/board/eth_ila.png" width="270" alt="Vivado ILA of a 10BASE-T frame"> |
| <img src="docs/board/swd_host_cubeprogrammer.png" width="270" alt="STM32CubeProgrammer reads the same ID, 0x20036469, at 0xE0042000"> | <img src="docs/board/usb_wireshark.png" width="270" alt="Wireshark on the PC shows the device descriptor that the chip sent"> | <img src="docs/board/eth_wireshark.png" width="270" alt="Wireshark on the PC shows 20 UDP frames from the chip"> |

[More, with CAN and SPI](docs/board/README.md#setups-and-screens-of-earlier-versions).

</details>

## More

[Every page, in groups](docs/README.md) | [a longer tour](docs/tour.md) | [questions and answers](docs/faq.md) | [how AI tools were used](docs/ai-use.md)

Apache License 2.0 ([`LICENSE`](LICENSE)). [Third-party files](THIRD_PARTY.md). [Local paths and names removed for publication](REDACTIONS.md).
