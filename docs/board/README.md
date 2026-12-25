# Board runs, with figures

Here the chip runs in an FPGA at its 50 MHz, joined to hardware that was not made for it. First come the runs of the submitted circuit in which the chip finds the timing of the device at the other end; the setups and screens of earlier versions follow.

| Run | The other side | What came out |
|---|---|---|
| [The host hides its timing, the chip finds it](#known-answer-the-host-hides-its-timing-the-chip-finds-it) | an STM32G474 microcontroller as SPI host; it draws its timing at random and seals it before each search | 10,000 sealed trials: every true seal fits the chip's answer, and every false one was noticed |
| [The same search on I2C](#the-same-search-on-i2c) | the I2C controller of a Zynq, run by its maker's driver | 7,200 searches at 72 clock speeds; the early end was each time within one step (20 ns) of what the host found by itself |
| [Another I2C host, over real wires](#another-i2c-host-over-real-wires) | the I2C controller of the STM32G474 | 2,880 searches: 2,863 within one step of the host's own sweep, the other 17 within two |
| [CAN, where the other side needs no program](#on-can-the-other-side-needs-no-program) | the CAN controller of the Zynq, run by its maker's driver | 7,200 searches, each within 56 ns of the read moment set in the controller |
| [Setups and screens of earlier versions](#setups-and-screens-of-earlier-versions) | a PC over USB, a KD240 board over CAN, a PC network card over 10BASE-T, an STM32 over SWD and SPI | pictures of the wiring, and of the signals as the FPGA saw them |

The other board runs are in [section 9 of verification.md](../verification.md#9-fpga-boards), and the wiring of the bench is in [wiring.md](wiring.md).

## Known answer: the host hides its timing, the chip finds it

![One trial: the host picks two secrets and seals them; the seal cannot change now; the chip searches without being told; then the seal is opened and must fit the chip's answer. One seal in 16 holds false values and must not fit.](fig_known_answer_how_en.png)

*How one trial runs: the host seals its two secret values before the chip searches, and opens the seal only after the chip has answered.*

<img src="setup_known_answer.png" width="700" alt="The wiring. The STM32 is the SPI host: its clock (PA5), select (PA4) and data (PA7) go to J55-8, J87-4 and J87-2 of the FPGA board that holds this chip. The chip's reply goes from J87-8 through 220 ohm to PA6. The PC loads the chip's program over Ethernet before the trials; over USB it gets the seal, then the chip's answer, then the opened seal.">

*How it is wired: the red wire carries the reply that the chip moves. The PC learns the hidden values only after it has the chip's answer.*

![Two panels, all 10,000 trials. Left: when the host reads, the host's secret against the chip's answer, 330 to 1290 ns. Right: how long the host's bit is, 890 to 1780 ns. All answers lie along the line of a perfect answer.](fig_known_answer_en.png)

*All 10,000 trials: the hidden value against the chip's answer, for the read instant (left) and the bit length (right).*

On the submitted RTL (v4, bit `c16c4d8b`, an FPGA emulation on the ZCU104, the wiring of the K3b runs), an STM32G474 running our own firmware is the SPI host. For each trial it draws two values at random: the length of one bit (889 to 1778 ns) and the instant at which it reads MISO. It prints a SHA-256 seal of them first. The chip then searches both ends of the host's sampling window and is not told either value. The PC writes down its estimate from the chip's two ends, and only after that is the seal opened. One seal in 16 holds false values, and those must not fit.

The rule, the limit and the files were registered and time-stamped before the first sealed trial (2026-12-25). Over 10,000 sealed trials, none unreadable, with 6,738 different settings:

- All 9,388 true seals fit: both ends were within 2.5 clocks (50 ns) of the expected line. All 612 false seals were noticed.
- The slope, fitted over all trials against the settings actually used, is 1.00032 at the upper end and 0.99863 at the lower end (1 means one for one).
- The read instant estimated from the chip's answer differs from the hidden one by 5.7 ns on average (mean absolute difference) and by 29 ns at most. The chip moves its edge in steps of one clock (20 ns), so most of this difference comes from rounding to that step.

What this does not show:

- Two constants are the delays that the wires, the pins and the host's read path add. They were fixed as open settings before the sealed trials, from 64 trials whose values were known (-0.62 and -5.94 clocks). So the test shows that the chip's answer follows the host's read instant one for one. It does not measure the absolute delay.
- The window from 28 ns before to 69 ns after the host's own SCK rising edge was left out of the measurement. There the late end of the range came out up to 3 clocks later. The excess grew and shrank with the speed setting of the host's clock pin, so we think that the rising clock edge lifts the slowly rising reply line. The host really did read those late bits right, so the chip's range is right, but the read moment cannot be computed from its late end. A second sealed run then hid settings only inside that window, where an ordinary SPI host reads, in 5,000 trials (343 false seals). The chip's map matched the host's map in every trial. Its early end stayed within 2.5 clocks of the line for every true seal (slope 1.00323), and from the early end, once the length of the bit is known, the read moment came out within 30.5 ns (mean absolute error 6.1 ns). The late end came up to 4.27 clocks late (1.25 on average, a value of the independent recount), within the registered +4.5-clock limit. Every false seal was rejected. So near the host's own SCK rise only the late end of the window is delayed; the early end still tracks the host's read moment ([evidence](../../evidence/board_known_answer_zone_c16c4d8b_20261225)).
- In both runs, in all 15,000 trials, the chip's map of right and wrong reads was the same as the host's (the chip's 48 bits equal the host's). So the range in which the host reads right is right in this window too; only working the read moment back from the late end goes wrong there.
- One board, one host, one wiring, one room temperature. The host runs our own firmware.

Evidence: [`evidence/board_known_answer_c16c4d8b_20261225`](../../evidence/board_known_answer_c16c4d8b_20261225) (registration, raw text, judge and its re-run, two recounts, dev runs, self test of the judge with a fake host, simulation).

### The same test without the launcher

The launcher is not what makes this possible. Later the same day two chip firmwares took turns against the same host, 5,000 sealed trials each: the one above, which places its reply edge with the predictive launcher on one hart, and one without any launcher instruction, which counts clocks from the host's earlier clock edge on two harts. The first was right in 5,000 of 5,000 trials, the second in 5,000 of 5,000. The read instant was off by 5.6 ns on average with the launcher and by 5.4 ns without it; the rule, stamped before the run, counts that as the same, and it was the outcome we had predicted. [What the launcher does give](../overview.md#with-and-without-the-launcher) is a shorter program: with it one hart and 274 words do what took two harts and 751 words here. Evidence: [`evidence/board_launcher_compare_c16c4d8b_20261225`](../../evidence/board_launcher_compare_c16c4d8b_20261225).

## The same search on I2C

![Left: one period of SCL, low for 12 of 22 parts and high for 10, and one bit on SDA; the controller reads at a moment in the high part, and the question is how long before the fall of SCL that is. Right: the chip's answers at 72 clock speeds, from 520 ns at a period of 2.6 µs to 1,840 ns at 9.9 µs, all on the line of 4/22 of a period.](fig_i2c_window_en.png)

*Every square stands for 100 searches of the chip at one clock speed; they differ by one step of 20 ns at most. The line is a rule that we wrote down before the run from three other speeds: 4/22 of a period, plus 30 ns.*

SPI is not the only bus on which this works. On 2026-12-25 the chip took the place of an I2C device. The host was the hard I2C controller of the Zynq device that holds the FPGA, run by the vendor's driver as it is; both were made without any knowledge of this chip. The program on the host reads eight registers and writes them back, 48 times.

- **The run:** the 72 clock speeds between 101 and 379 kHz that the driver can set and that we had not used before, 100 searches at each. The speeds, the predicted ends and the judge were time-stamped before it.
- **The result:** all 7,200 answers for the early end, which tells when the controller reads, were within one clock (20 ns) of what the host found when it swept the offsets itself, after the chip had answered. The host's sweep was within 0.83 clock of the rule. The late end is within the chip's reach at the seven fastest speeds only; there both gave the same number, and at the others the chip reported it as out of reach. In 816,552 transfers none was left unacknowledged.
- **Can it fail?** In 100 searches the host spoiled some of the values it wrote back; the chip's upper end moved to the place that this gives, each time. With the launcher left unused, the chip is an ordinary I2C device and finds no end.
- **What it does not show:** the bus stayed inside the device, so there was no wire, no pull-up and no slow rise (the next section has them). Faster I2C (1 MHz) was not tried. The rule describes this controller as we measured it; we did not find it in a manual.

Evidence: [`evidence/board_i2c_window_27f8cb46_20261225`](../../evidence/board_i2c_window_27f8cb46_20261225). Firmware, simulation and board program: [`fpga/zcu104_demo/i2c_auto`](../../fpga/zcu104_demo/i2c_auto/README.md).

### Another I2C host, over real wires

![Left: SCL and, for two hosts, the time in which the reply may change. For the controller of the Zynq it is from the moment of one read, in the high part of SCL, to the next read. For the STM32 it is from just before the fall of SCL to its rise. Right: the early end of that time at 72 clock speeds for each host. For the Zynq it grows with the period, from 520 to 1,840 ns before the fall; for the STM32 it stays at 260 to 280 ns.](fig_i2c_two_hosts_en.png)

*The same firmware on two hosts. Each square stands for all answers of the chip at one clock speed.*

On 2026-12-26 the host was outside: the I2C controller of an STM32G474 microcontroller, run by our own program, with SCL and SDA on a breadboard and 1.5 kOhm pull-ups. The chip's firmware is the same but for the two pin numbers.

- **The result:** 72 settings of the host's clock from 115 to 355 kHz, 40 searches at each. In 2,863 of 2,880 searches the ends were within one clock of the host's own sweep, and in the other 17 within two. The late end is within the chip's reach at 36 settings; at the others the chip reported it as out of reach in 1,440 of 1,440 searches.
- **Another host, another window:** the Zynq's controller reads SDA once while SCL is high, and nothing else matters. This one takes no change of SDA while SCL is high: it reports a bus error and spoils the byte. It no longer does so in the last 0.26 to 0.28 us before the fall. So here the early end does not tell when the bit is read; it tells how early this host allows a change.
- **What went wrong first:** the prediction taken over from the Zynq did not fit this host. Two short measurements showed how it behaves. Then the settings, the predicted ends and the judge were time-stamped, and the run was made once.
- **Can it fail?** In 20 searches the host spoiled some of the values it wrote back, and the upper end moved to the place that this gives, each time. With the launcher left unused the chip finds no end.
- **What it does not show:** no speed above 400 kHz, no Linux driver and no clock stretching. The program on the host is ours.

Evidence: [`evidence/board_i2c_g474_c16c4d8b_20261226`](../../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md).

## On CAN the other side needs no program

![Left: three acknowledge bits of the chip under the moment at which the controller reads. The first lasts a whole bit and is read, the second ends earlier and is still read, the third ends before that moment: it is missed, and the frame is sent again. Right: 72 settings of the controller; the read point that the chip found against the one set in the controller, from 1.6 to 8 µs, all on the line of equal values.](fig_can_ack_en.png)

*Every square is one setting of the controller, the mean of 100 searches of the chip. The line is not a fit: it is where found and set are equal, after two fixed corrections that were written down before the run.*

On SPI and I2C a small program on the host sends back what it read. CAN has this built in. Every receiver answers a frame with one bit, the acknowledge. A controller that reads this bit goes on; one that misses it sends an error flag and the frame again. So the chip, in the place of the receiver, ends its bit earlier and earlier until the controller misses it, and knows when the controller reads.

- **The run:** the hard CAN controller of the Zynq device that holds the FPGA, run by the vendor's driver as it is; its program only sent random frames. 72 settings that had not been used before, from 103 to 335 kbit/s, 100 searches at each, 15 minutes in all. Six settings share each bit rate, and the bit rate is all that the chip is told. The settings, the predicted answers and the judge were time-stamped before the run.
- **The read point:** all 7,200 answers were within 56 ns of the value in the controller's registers, and the mean of each setting within 20 ns. The chip moves its bit in steps of 40 ns.
- **More than the read point:** by starting the bit late, the chip also found the controller's unit of time (the quantum) and how far it follows a late edge (the jump width). From its five numbers and the bit rate, all four values in the controller's registers came out right at 72 of 72 settings.
- **Can it fail?** Told a time that was 160 ns wrong, the chip gave an answer 160 ns off, 100 times of 100. A rehearsal with 24 other settings failed two of our rules; we found why and wrote it into the registration, together with the new limits, before the run.
- **What it does not show:** the bus stayed inside the device, so there was no transceiver and no wire. The two clocks come from one source; simulation covers clocks that differ by 0.05 %. One controller design, up to 335 kbit/s, and no other receiver on the bus.

Finding a CAN node's read point from outside is not new ([related work](../novelty.md#related-work)). Evidence: [`evidence/board_can_sp_27f8cb46_20261225`](../../evidence/board_can_sp_27f8cb46_20261225). Firmware, simulation and board program: [`fpga/zcu104_demo/can_auto`](../../fpga/zcu104_demo/can_auto/README.md).

## Setups and screens of earlier versions

These are setups and Vivado ILA screens of the board runs of earlier RTL.

| [SWD](../overview.md#swd-the-chip-reads-an-stm32g474) | [USB](../overview.md#usb-a-pc-enumerates-the-chip) | [CAN](../overview.md#can-the-chip-and-the-kd240-at-500-kbits) | [10BASE-T](../overview.md#10base-t-a-pc-network-card-receives-the-chip) | [SPI, shift unit](../overview.md#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) |
|---|---|---|---|---|
| <img src="setup_swd.png" width="200" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up."> | <img src="setup_usb.png" width="200" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device. J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> | <img src="setup_can.png" width="200" alt="CAN setup: this chip, in an FPGA board (ZCU104), sends TXD from J55-2 and receives RXD on J55-4 through a CAN transceiver, whose CANH and CANL go to a KD240 board, the other CAN node, at 500 kbit/s."> | <img src="setup_eth.png" width="200" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card."> | <img src="setup_su_spi.png" width="200" alt="SPI setup: this chip, in an FPGA board (ZCU104), is the SPI master at 12.5 MHz. Data out goes from J55-5 to PA7 of an STM32, data in comes from PA6 to J55-7, and the clock goes from J55-8 to PA5."> |
| <img src="swd_host_ila.png" width="200" alt="Vivado ILA of an SWD read by the chip"> | <img src="usb_ila.png" width="200" alt="Vivado ILA of a USB transaction"> | <img src="can_ila.png" width="200" alt="Vivado ILA of a CAN frame sent by the chip"> | <img src="eth_ila.png" width="200" alt="Vivado ILA of a 10BASE-T frame"> | <img src="su_spi_ila.png" width="200" alt="Vivado ILA of an SPI transfer by the shift unit"> |

The setups and screens above are of bit `cc9fbbae` (2026-11-19, the RTL without the shift unit) and, for the shift unit, of bit `f6e7c3de` (2026-11-20); bit `0eeefc8d` (`src/` `333edc3a`) ran USB, CAN, SWD and 10BASE-T transmit again on 2026-11-23, with its own ILA captures in [its evidence](../../evidence/board_retest_submitted_0eeefc8d_20261123). In these copies the Tcl console text and cable serial numbers are blurred.
