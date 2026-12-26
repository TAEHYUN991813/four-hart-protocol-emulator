# board_g474_units_c16c4d8b_20261226

Can a hardware unit of another maker find an error in what the chip puts on a wire? The chip runs its programs in an FPGA; at the other end of the wires are the hardware units of an STM32G474 microcontroller, which find errors by themselves. Our program there starts the units, reads their flags, and checks what a unit does not: it compares the data, the DMX512 slots and the LIN checksum.

**Result: `UNITS_JUDGE FAIL`**, 55 settings and 22 controls. 76 of the 77 rows passed. Every setting was right. One control did not pass, because our rule for it was wrong ([below](#the-row-that-failed)); with the rule corrected, all rows pass on the same data.

| The chip as | Speed | The unit, and what it checks in hardware | Program of the chip | Settings | Amount | Wrong |
|---|---|---|---|---:|---|---:|
| UART, both ways | 115,200 bit/s, 1 and 3.125 Mbaud | USART1: parity, stop bit, noise | new: `uart_echo.pe` | 10 | 18,400,000 characters, sent and sent back | 0 |
| CAN, both ends | 125, 250 and 500 kbit/s | FDCAN3: stuffing, form, CRC, acknowledge | `can_gen.pe`; on a full bus a changed copy | 6 | 35,100 frames in both directions | 0 |
| I2C controller | 100 and 417 kHz | I2C2 as a target that stretches the clock at random: address, start and stop, acknowledge | `i2c_master.pe` | 2 | 7,000 messages | 0 |
| SMBus host | 417 kHz | I2C2: the CRC-8 of each message | `smbus_host.pe` | 1 | 3,000 messages | 0 |
| SMBus device | 100 and 400 kHz | I2C2 as host: the CRC-8 of each message, the acknowledge of each byte | `smbus_target.pe`, other pins | 2 | 8,000 messages | 0 |
| SPI device | 1.125 MHz, modes 0 to 3 | SPI1: the CRC of each transfer | `spi_device_mode.pe`, other pins | 4 | 40,000 transfers | 0 |
| SPI device, by the Protocol Block | 1.125 and 2.25 MHz, modes 0 to 3 | SPI1: the CRC of each transfer | test program `su_spi_slave.pe` | 8 | 960 transfers | 0 |
| SPI controller, without a select line | 0.5 and 1.04 MHz, modes 0 to 3 | USART1 as synchronous slave: a lost byte. Our program there compares the bytes; a timer and a DMA channel send the reply | `spi_master_gen.pe`, other pins | 8 | 16,000 transfers of 16 bytes | 0 |
| The same, by the Protocol Block | 0.5 and 1 MHz, modes 2 and 3 | as in the row above | test program, other pins | 4 | 8,000 transfers of 16 bytes | 0 |
| LIN slave | 9,600 and 19,200 bit/s | USART1 as LIN master: the break, stop bit, noise. Our program there checks the checksum | `lin.pe`; at 9,600 with other times | 2 | 2,800 frames | 0 |
| Smart card, ISO 7816-3 T=0 | 11,200 bit/s | USART1 as terminal: the parity of each character; it refuses a wrong one on the wire | `iso7816.pe`, other pins | 2 | 1,602 commands and answers to reset | 0 |
| DMX512, sender and receiver | 250 kbit/s | USART1: the break, the first stop bit, noise. Our program there compares the 512 slots | `dmx512_tx.pe`, `dmx512_rx.pe` | 2 | 601 packets of 512 slots | 0 |
| Modbus RTU device | 19,200 and 115,200 bit/s | USART1 and the CRC unit: parity, stop bit, noise, the CRC-16 of each answer, the silence after it | `modbus.pe`; at 115,200 with other times | 2 | 910 requests | 0 |
| Encoder signals A and B | 25,000 edges a second | TIM3: counts every edge with its direction | `abz.pe` | 1 | 26,241 edges | 0 |
| PWM signal of the servo program | 25 kHz | TIM2: period and high time, in steps of 6.94 ns | `servo.pe` | 1 | 60,000 pulses | 0 |

On a CAN bus without a pause both sides often start together, and the lower identifier has to win. In these contests the chip lost 913, 2,410 and 1,062 times at 125, 250 and 500 kbit/s, and it won at least 248, 175 and 303 times. The lower identifier won each time: the microcontroller checked that for the frames of the chip, and our host for the losses that it saw.

## The controls

Something is wrong on purpose: a planted error, two sides set differently, or, on a full CAN bus, the program that never competes for the bus. The control passes if the other side notices: the unit, or our comparison of the data.

| Wrong on purpose | What the unit reported | |
|---|---|---|
| a program that sends every parity bit wrong | parity errors 2000 | noticed |
| a program that turns one data bit | wrong characters 13 | noticed |
| the chip at 1.25 Mbaud, the unit at 1 Mbaud | framing and noise errors 329 | noticed |
| the program of the repository, which never competes with a node that starts first, so both counts must stay 0 | frames of the chip that went before a waiting frame of the G474: [0, 0] | noticed |
| a program with one wrong step in the CRC of the frames it sends | error codes 0x40 | noticed |
| the chip at 500 kbit/s, the unit at 250 | error codes 0x1e | noticed |
| the unit listens at another address | refused 20 | noticed |
| a program that refuses every byte it reads | wrong bytes read 479 | noticed |
| one message with one wrong bit in its code | wrong codes seen by the G474 1, wrong bytes 0, bus errors 0 | noticed |
| a program with the wrong polynomial | codes with the wrong polynomial refused by the G474 118 of 120, by the chip 20 of 20; right by chance 2 | noticed |
| the unit calls another address | refused 80, errors 0, registers wrong at the end 0, wrong codes refused by the chip 0 | noticed |
| the two sides in different clock modes | wrong bytes read 640 | noticed |
| a program that always takes the wrong clock level | wrong bytes read 640 | noticed |
| one answer with one wrong bit in its code | reads right 20 of 20, wrong codes 1, errors at the chip and in the writes 0 | noticed |
| the two sides in different clock modes | reads right 0 of 20, wrong codes 20, errors at the chip and in the writes 171 | noticed |
| the chip as controller in another clock mode than the unit | 100 of 100 transfers arrived whole, wrong bytes 1498 there and 0 in the answers, broken 0, flags 0 | noticed |
| a controller that sends the bits of each byte in the wrong order | 100 of 100 transfers arrived whole, wrong bytes 1491 there and 0 in the answers, broken 0, flags 0 | noticed |
| a program that leaves the carry out of the checksum | refused by the G474 12 (of them wanted 3), frames without an answer 0, bit time measured by the chip 1302 ticks | noticed |
| a card that leaves one data bit out of the parity | errors counted by the G474 25, by the card 0, characters the card repeated 50 | noticed |
| one wrong slot in each packet | wrong slots 40, other errors 0, break to break 22767 to 22767 us (set 22768) | noticed |
| a sender whose bits last 4.4 us instead of 4 | wrong slots 3250, other errors 3638, break to break 210 to 7695 us (set 22768) | noticed |
| a device that sends every parity bit wrong | characters answered 336, parity errors 336, other errors 0, registers right, counters of the chip right | noticed |

## The row that failed

In the control with the wrong polynomial the chip makes the packet error code of each SMBus message with another polynomial than the standard one. Our rule wanted every one of these codes to be refused. But the code has only 8 bits, so in about one message of 256 the wrong polynomial gives the right code. Here this happened in two of the 40 messages that the chip wrote, `84 30 04 d1 6b 08 ba` and `84 10 d8`. The microcontroller took these two and refused the other 38, as it should. (The 120 codes in the table are these 40 and those of 80 messages with which the chip looks for the microcontroller before the list starts. All 80 were refused.)

The registration says that a wrong count stays a failure, so the verdict stays FAIL. The rule was corrected before the run of eight hours that came next: the judge now finds from the seed which codes are right by chance, and wants exactly these to be taken and all the others to be refused. That judge is [`tools/judge_units_corrected.py`](tools/judge_units_corrected.py); nothing else in it is changed. On the data of this run it says PASS for every row ([`corrected/judge.txt`](corrected/judge.txt)).

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_units.md) before the run. Its time stamp was made at 10:25:01 on 2026-12-26; the bit was loaded at 10:27 and the judge spoke at 11:12 (KST). Run once.
- Both sides make the characters, frames or bytes from the same seed, so each knows what has to come. The seeds come from a hash.
- The bit is the submitted RTL (`src/` 8c316b21). The programs of the chip are those of `firmware/`. Unchanged are CAN with pauses, I2C, SMBus as host, DMX512, the Protocol Block as SPI device, encoder, servo, and LIN and Modbus at 19,200 bit/s; LIN at 9,600 and Modbus at 115,200 bit/s have other times. The other SPI device, the smart card and the SMBus device have two or three pin numbers changed, that SPI device also a fixed answer delay (on this board the input that sets it is wired to a data line). The SPI controllers have other pin numbers; the one for the Protocol Block comes from the repository's test for it. Two programs are new: a UART that sends back what it receives, and for the full CAN bus a copy of the CAN program that starts together with a node that starts first. For CAN and LIN harts of the second core join the two wires to one bus.
- The test program of the Protocol Block as SPI device moves one transfer and stops, and our script on the board loads its data again each time. So these rows are short.
- A second script, which shares no code with the judge, counts the same lines again and says the same for each row ([`recount/`](recount/recount_out.txt)), with the corrected rule.

## What was measured before

- **Why there were development runs.** Each program for the microcontroller and each rule of the judge was first tried on the board in short runs of the same runner. Their folders carry `dev` in the name and are kept, with the ones that failed. What they taught is below; every change was made before this text.
- **UART (06:47, again 07:11).** The first run stopped after one answer: the microcontroller's program used a 64-bit division that the compiler's library brings in as ARM code, which a Cortex-M4 cannot run. The program was changed and the build now refuses such code. In the second run every row and every control came out as wanted, except the PWM row, next.
- **PWM (07:11, again 07:40).** One period of 60,000 was too short, because connecting the timer to the pin gave a false first edge. The program now drops that first period. In the second run 120,000 pulses had a period of 5,758 to 5,761 counts (5,760 set) and a high time of 1,721 to 1,724 (1,728 set). The rule allows 3 counts either way for the period and 0 to 9 counts less for the high time: at the microcontroller the rise of this line arrives later than its fall.
- **CAN with pauses (06:53).** The rows at 125, 250 and 500 kbit/s and two controls came out as wanted. The chip writes one record for each frame and drops records when our host reads too slowly; it counts them. The judge therefore checks received + dropped = sent, and the microcontroller checks every frame.
- **CAN without pauses (06:53 to 08:33, seven runs).** The microcontroller sent without a pause and the chip had frames to send as well, but `can_gen.pe` never took part in an arbitration that the other side had started: it gave way and sent later. No frame was lost, but the specification of CAN lets both start together and lets the identifier decide. We wrote `can_gen_join.pe`, a copy that does so, tested it in simulation, and gave both sides a counter for the arbitrations: the chip counts those that it lost; the microcontroller counts the chip's frames that went first while a frame of its own was waiting, and whether their identifier was the lower one. Two of these runs failed through our own script: it waited for a counter of the chip that stops at 255. In the last run the chip lost 278, 381 and 411 arbitrations at the three speeds, the lower identifier won each time, and no frame was wrong. The control row runs the same frames with the unchanged program, and both counters have to stay at 0 there.
- **I2C and SMBus as controller (06:58).** All rows and controls came out as wanted. The late flag of the chip's timer is not judged here: it is raised whenever a target stretches the clock, which this target does on purpose.
- **SPI device, program (07:04, again 07:29 and 08:28).** In the first run many answers were wrong: this program reads an extra delay for its answer from input pins, and on this board one of these pins is the data line of the bus. The delay is now a constant 0. In the second run 4 x 1,000 transfers at 1.125 MHz were right in the four modes. At 2.25 MHz the microcontroller read every answer one bit late in all four modes, while what it wrote arrived right; the simulated limit for reads is 2.27 MHz, and the wires add to it. So the registered speed is 1.125 MHz, and 2.25 MHz is a limit that we found, not a result.
- **LIN (07:21).** Both rows and the control came out as wanted.
- **Smartcard (07:25, again 08:28).** Both rows were right. The rule for the control was wrong at first: it expected the terminal to give up, but both sides repeat, as the standard asks. The rule now wants the terminal's parity errors and the card's repeats.
- **The whole first list at full length (08:41, 43 rows).** 39 rows came out as wanted. The four SPI rows did not: the data in the chip were made from one fixed seed, and our new list gave each row another one, so the microcontroller compared with the wrong bytes while every CRC was right. The script on the board now makes the data from the seed of the row.
- **SMBus device, DMX512, Modbus, and the Protocol Block as SPI device (09:09, 22 rows; again 09:18 at full length, 30 rows with the corrected SPI rows).** In the first run all rows and controls came out as wanted. At full length 28 of 30 did. The other two were the Protocol Block at 4.5 MHz in modes 1 and 2: the microcontroller read 8 of 60 answers wrong, while modes 0 and 3 were right at that speed and everything that it wrote arrived right. So the registered speeds are 1.125 and 2.25 MHz.
- **The chip as SPI controller, first way (08:00, 08:16, 08:36): not possible on this board.** The microcontroller answered as if it had seen one clock for each byte. Its own ADC showed why: two of the FPGA's pins raise a line only to 1.3 to 1.4 V by themselves. The lines without a pull-up resistor can therefore not carry a clock from the chip. In this registration the chip drives only the two lines that have such a resistor. The measurement is in `evidence/board_pin_drive_c16c4d8b_20261226/`.
- **The chip as SPI controller, second way (09:43, 09:54, 10:02, 10:09).** Clock and data go out on the two lines with a resistor. The microcontroller has no SPI unit on these two pins, but its serial unit can work as a synchronous slave without a select line. A run at 09:40 ended before the first row because a tool did not start; the runner now tries that step three times. At 09:43 the microcontroller only listened: 15 rows at 0.5 to 2.1 MHz, 96,000 bytes, none wrong, and both controls were noticed. At 09:54 it also answered. The two clock modes with CPHA 1 were right in both directions. In the two others its answers were wrong from the second transfer on, by our own fault: after the last bit there is one more edge of the clock, and the request that it raised moved the next answer by one bit. In one row 77 of 6,400 bytes to the microcontroller were wrong as well. We gave that edge its own word and made the pin that answers slower. At 10:02, at full length, the first row was right. In the second, 3 of 2,000 transfers arrived without their last bytes, and the bytes that arrived were right. The chip pauses when Linux on the FPGA board pauses between two writes of one transfer, and we think that our program on the microcontroller took such a pause for the end, because it waited only 3 ms. It now waits as long as clocks are missing, and it reports the longest pause. We stopped that run and measured again at 10:09, at full length: 12 rows of 2,000 transfers of 16 bytes, no byte wrong in either direction, and both controls noticed. The longest pause inside a transfer was 15 ms.

The development runs are kept beside the run. No number of theirs is used for a claim.

## What it does not show

- No silicon. One microcontroller, one set of wires on a breadboard.
- A unit that finds no error says nothing about how close to its limits a signal was.
- The program on the microcontroller is ours. The controls show that it notices parity, speed, CRC, acknowledge and data errors; not every flag that it reads was raised once.
- Wrong data came to the chip in three kinds of rows only: SMBus writes with a wrong code, Modbus requests with a wrong CRC, and DMX512 packets with a break that is too short. How the other programs take errors was tested in simulation.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 85 of 85 files of its table are the ones that ran |
| `run/` | the run: the raw lines of the microcontroller (`run_main/`), of the board (`03_logs/`), the judge |
| `development/` | what was measured before the registration; not used for any claim |
| `rerun/`, `corrected/`, `recount/` | the registered judge run again on this copy; the judge with the corrected rule; the second count |
| `tools/` | the registered files, the programs of both sides and the scripts behind this folder |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_units.py tools/plan_main.tsv run` and `python3 tools/recount_units.py tools/plan_main.tsv run/run_main run/03_logs`. The bit is not copied (`bitstream.sha256`).
