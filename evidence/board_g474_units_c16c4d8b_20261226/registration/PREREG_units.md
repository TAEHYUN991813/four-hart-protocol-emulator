# Registration: the hardware units of an STM32G474 as judges of the chip

Written 2026-12-26 10:24 (KST), before the run. A time stamp (`PREREG_units.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A program of the chip can agree with a test bench that its author wrote and still be wrong on a real wire. Here the other side of the wire is not a model: it is a hardware unit of a microcontroller of another maker, which finds errors by itself.

| Unit of the microcontroller | What it checks in its own hardware | The chip runs |
|---|---|---|
| USART1 | the parity, the stop bit and the noise of every character | `uart_echo.pe`: it sends back what it receives, on two harts |
| FDCAN3 | bit stuffing, the form, the CRC and the acknowledge of every frame, and who wins an arbitration | `can_gen.pe` of the repository, unchanged. On a bus without a pause that program always gives way to a controller that starts first, so the rows with a full bus run `can_gen_join.pe`: the same program, which then starts together with the other node and counts the arbitrations that it loses. Two more harts (`relay2.pe`) join the two wires to one bus |
| I2C2, target, which stretches the clock at random | address, start and stop, acknowledge | `i2c_master.pe` of the repository, unchanged |
| I2C2 with its SMBus packet error code, target | the CRC-8 of every message | `smbus_host.pe` of the repository, unchanged |
| I2C2 with its SMBus packet error code, host | the same, and the acknowledge of every byte | `smbus_target.pe` of the repository with its two pin numbers changed |
| SPI1, controller, all four clock modes | the CRC-8 or CRC-16 of every transfer | `spi_device_mode.pe` of the repository with three pin numbers changed, and the extra delay of its answer fixed at 0 instead of read from input pins, which this wiring uses for something else |
| SPI1, controller, all four clock modes, against the Protocol Block | the CRC-8 of every transfer | `su_spi_slave.pe` of the repository, unchanged: the chip's Protocol Block moves the bits, the program only fills and empties it |
| USART1 as a synchronous slave, all four clock modes: the chip is the SPI controller | it takes one bit with every clock of the chip and notices a byte that it lost. Our program there compares the bytes. The answer is put on its line by timer TIM3 and a DMA channel, not by an SPI unit. There is no select line, because the FPGA can drive only the two lines that have a pull-up resistor (see below) | `spi_master_gen.pe` of the repository with two pin numbers exchanged; and in modes 2 and 3 the chip's Protocol Block as controller, with the program of the repository's test for it and other pin numbers |
| USART1 in LIN mode, the master | the break of every frame, the stop bit and the noise of every character; the checksum is checked by our program on the microcontroller | `lin.pe` of the repository, unchanged (the slave hart), for 9600 bit/s with its five times doubled; one more hart joins the two wires of the board to one bus |
| USART1 in smartcard mode, the terminal | the parity of every character; it refuses a wrong one on the wire and repeats what the card refuses | `iso7816.pe` of the repository with three pin numbers changed (the card side) |
| USART1 at 250 kbit/s with two stop bits, DMX512 | the first stop bit and the noise of every slot, and the break in front of every packet; the slots are compared by our program there | `dmx512_tx.pe` and `dmx512_rx.pe` of the repository, unchanged |
| USART1 with parity, its receiver's time limit, and the CRC unit: a Modbus master | the parity, the stop bit and the noise of every character, the CRC-16 of every answer, the silence after it | `modbus.pe` of the repository, unchanged; for 115200 bit/s with its five times changed |
| TIM3 as encoder counter | every edge of two signals and their order | `abz.pe` of the repository, unchanged (the generator hart) |
| TIM2 as pulse meter, 6.94 ns | period and high time of every pulse | `servo.pe` of the repository, unchanged (the PWM hart) |

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, joined to the microcontroller by wires on a breadboard. The microcontroller runs our program, which starts its units and reads their error flags; the units themselves are the maker's. What a unit does not check, our program there does, and the table says so. Both sides make the characters, frames or bytes from the same seed, so each knows what has to come.

## The run

`PLAN=plan_main.tsv UNITS_GO=1 bash run_units.sh`, once: 77 rows, 22 of them controls. The seeds come from a hash, so nobody picks them. If a tool fails (the cable, the debugger, the board's network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure: it stays a failure and is told as one.

## The rules

The judge is `judge_units.py`. It prints PASS only if every row passes, and a control passes when the unit notices what was planted.

```
Rules, by the first word of the row's name (every number in them was fixed before the registered run):
  uart_<baud>_<format>   every echo run: sent = got = n, no wrong character, no parity, framing, noise or overrun flag at the G474;
                         the chip counted no error of its own (bytes 07 and 09 to 0C of its data memory are 0) and no hart was late
  can_<kbit>             the G474: all its frames acknowledged, the whole list of the chip received in order, nothing else, no error code,
                         error counters 0; the chip: the whole list of the G474 received in order, error counters 0, no hart late. The chip may
                         drop the record of a frame of its own while the host writes the next one (docs/can.md, Overrun count): it has to have
                         counted every such record, and the frame itself has to be in the list of the G474
  can_<kbit>_arb         the G474 sends without a pause, so a frame of the chip has to win its place against the next one (can_gen_join.pe): the
                         lists of the G474 as above; at least ARB_MIN frames of the chip went before a waiting frame of the G474, each with the
                         lower identifier (counted by the G474); the chip lost at least ARB_MIN arbitrations (its own count), each loss that the
                         host saw to a lower identifier, and sent the frame again. The chip's receive filter keeps most frames of the G474 from
                         the host; a missing record of a frame that passes it, or of an own frame, has to be in the chip's count of dropped records
  i2c_<kHz>              the chip is the controller, the G474's I2C2 the target: every message acknowledged and counted on both sides, every byte right
                         in both directions, one NACK at the end of each read, no bus error, lost arbitration or overrun. The late flag of the hart
                         that makes the clock is not a fault here: the G474 holds the clock low for up to 50 us at random, longer than the half
                         period that the hart had set, and i2c_master.pe waits for the clock line and goes on
  smb_<kHz>              the same with SMBus messages and their packet error code, checked by the hardware of the G474 and by the chip
  spi_m<mode>_<kHz>      the chip is a device with 128 registers, SPI1 of the G474 the controller, which checks the CRC of every transfer in its
                         hardware: every read right, a planted wrong CRC noticed every time, every write in the registers of the chip at the
                         end, the other registers as before, no framing error counted by the chip
  lin_<baud>             the chip is the LIN slave of lin.pe, USART1 of the G474 in its LIN mode the master. Every frame of every round: the break
                         seen by the LIN break detector (the framing error of the break itself is the only one), no noise or overrun, the data and
                         the checksum right in both directions, classic and enhanced; frame 0x12, which the chip answers with the other kind of
                         checksum, refused by the G474 every time. The chip measured this bit time, counted every header and every frame as right,
                         and holds the data of the last round
  card_<seed>            the chip is a smart card (ISO 7816-3, T=0), USART1 of the G474 in its smartcard mode the terminal: the same answer to reset
                         every time, every command answered with the status word, the procedure bytes and the data that follow from the seed, no
                         parity error, repetition or timeout on either side, and the file of the card as the last round left it
  smbt_<kHz>             the chip is an SMBus device with 16 word and 16 byte registers, I2C2 of the G474 the host, which adds and checks the packet
                         error code in its hardware: every message acknowledged, every byte read back right, no bus error, lost arbitration or
                         timeout; two writes with a wrong code refused by the chip at that byte and not carried out; the chip counted the values
                         written and the two wrong codes, holds the registers that follow from the seed, and no hart was late
  dmx_tx                 the chip is a DMX512 controller, USART1 of the G474 receives at 250 kbit/s, 8N2: every packet begins with a break and has 512
                         slots with the bytes of the seed, no framing error but that of the break, no noise or overrun, and the time from break to
                         break is within DMX_PER us of the time that follows from the chip's settings
  dmx_rx                 the chip is a DMX512 fixture, the G474 sends: the chip holds the 512 channels of the seed; it took the packet with the
                         shortest break allowed (92 us), and neither the one with a break of 60 us nor the one with another start code, which
                         carry other channels; no framing error counted by the chip, no hart late
  modbus_<baud>          the chip is a Modbus slave with 48 registers, USART1 of the G474 the master, with parity, the receiver's time limit and the
                         CRC unit: 13 requests a round (reads, writes, three kinds of error, another slave, a broadcast, a wrong CRC), each answered
                         as a slave written here from the standard answers, or not at all; no parity, framing, noise or overrun error; the
                         counters and the registers of the chip at the end as that slave has them, no hart late
  pbspi_m<mode>_<kHz>    the chip's Protocol Block is the SPI device, SPI1 of the G474 the controller with its CRC-8: every byte read and written right,
                         every CRC right on both sides, no hart late
  spic_m<mode>_<kHz>     the chip is the SPI controller. USART1 of the G474, as a synchronous slave without a select line, takes one bit with every
                         clock of the chip; the answer is put on its line by a timer channel that catches the other edge of the clock and starts
                         a DMA transfer. Every transfer of the chip arrived whole, every byte right, no framing, noise or overrun flag (compared
                         and counted by our program there); every byte of the answer right at the chip; no hart late
  pbspic_m<mode>_<kHz>   the same with the chip's Protocol Block as the controller
  enc_*                  the count of TIM3 after each move is the number of states of that move, with the sign of its direction
  pwm_*                  period of every pulse within PWM_PER counts of 144 MHz of the setting, high time from PWM_HIGH[0] to PWM_HIGH[1] counts
                         beside it: on this wiring the G474 measured a high time 4 to 7 counts of 6.9 ns shorter than the setting (the cause was not
                         measured); one tick of the chip more or less (5.8 counts) leaves the window
  ctl_*                  a planted error or a wrong setting: the row passes when the G474 notices it in the way named here
```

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

## What it cannot show

- An FPGA is not the chip. The microcontroller and the wires are one example each.
- A unit that finds no error says nothing about how close to its limits the signal was.
- The program of the microcontroller is ours. If it read the wrong flag, an error could pass; the controls are there to show that the flags work.

## The files

| File | SHA-256 |
|---|---|
| plan_main.tsv | `1857f63d73f08b106c3d753f838ee9887785ca48a90ed6bbe73019c9af0444be` |
| run_units.sh | `d550e27956dfa3b127947b52b4f365b1b0fed75c0a2e2d8fe42a92a4d51897b9` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| board/can_board.py | `3e0b67165f3e33def637f42a8dd86cc7231c3a7b010c6416cb7d57464833f31f` |
| board/can_frames.py | `868c711e38f892d052a564dcbbce1c356e00553b8532692056a4ea5109f14f2f` |
| board/card_board.py | `00728ae86cad884986a6f321a9d113a0c21b8cce14899ded74a75b26dfef5128` |
| board/dmx_board.py | `6830153ddb7048c8399acf081833ac6eaa002fccdb2066fd67928ea414611e83` |
| board/i2c_board.py | `b295125319d84abbd9e7b526b861e82cbe24b65648f3cbb8eeab37c322a8d1cc` |
| board/lin_board.py | `52bc8749f0f840d98e880b3d02a02c91dbdc71502b50cdb6e0536ec6478f4cac` |
| board/modbus_board.py | `5c990df342d8795a4fe145e2b70458639216cc23e67a245e88be7a1fada876e3` |
| board/smbt_board.py | `7308995922b16621a3848f8644c9365513bf47056ae2370109eb03cc73ab21c6` |
| board/spi_board.py | `6d06097b4615d148ddb58a4a5b9dbf22687dacac1f4795c46395c72da8607f93` |
| board/spic_board.py | `a031601bbea9ca0a92ca829f9b39486d30bbb3cbbd736d4471b8726bebf43f6a` |
| board/spidpb_board.py | `4d50ad61bccc2853097aedcc8af2a5e8aae2fe1634f5c49e445c3eaa7b796011` |
| board/units_board.py | `d210791a5efa2fc0a5a6ce3c7cec9151391c7512a4b80737336be69674bb8c8b` |
| chip/can_gen_bug_crc.pe | `00462ab2758511902974ccfaab77356b628671ade35d783d567f760f390b3cd5` |
| chip/can_gen_join.pe | `f384357711cdf239aad23a521807afd54571eff19931c1812a8ef32108a556e0` |
| chip/dmx512_tx_bug_bit.pe | `c3520b303a62f7dd2aafa807e98a49e3aa7229e3854ab0bb0570a3a1492fe94a` |
| chip/i2c_master.pe | `e0ca96d2c544e6e910a0ed2bcc6cc56b4b46a85990e0338808f0ad75ea47dab8` |
| chip/i2c_master_bug_nack.pe | `912738d15575266dad593ef7d64130a79e5078be2e26420b2a3f0cb5585bcc03` |
| chip/iso7816_card.pe | `d5774b7cfd7db78673384e15c51051c5353046b325b31157a2d05fb14f8d6db7` |
| chip/iso7816_card_bug_parity7.pe | `50f7b3281808089327d8c1f09c98658a29e640a38fc4f96ae38cd09b641134b3` |
| chip/lin_9600.pe | `fe85ee78bbd9122023bc862bae09e8fe28bcaaa3908f63f2d07ca1d05d324083` |
| chip/lin_bug_carry.pe | `de7d65437bbb421cf7317718b5b37ed47b0bf0ec8ef54a4ab5223fd7ebb9206a` |
| chip/modbus_115k.pe | `c435258c4607aa7db9df4f710b2db001599a95f60fee40515b08b3f26975ce7b` |
| chip/modbus_bug_par.pe | `ae70675101b2d6b88521659bcfc96dbbba552bffb3aec7bafad96d030260621a` |
| chip/relay2.pe | `b12f906b4529a4a1414bed91f3dbbeac899244c1e6ade8cf0631c9f5f779c86e` |
| chip/relay_p1p0.pe | `25f20a1c0a4f67edc2ec983e300edb9800cd52b06d20dc74c40d0a56db9546d5` |
| chip/smbus_host.pe | `764855c41d5fe764654509ad32149f879098bb80149631646091a1a2d481756d` |
| chip/smbus_host_bug_poly.pe | `19010072a9a1ee1b2f2546bcde697898d085c9611c58773151fbe4ac4e0ffab0` |
| chip/smbus_target_g474.pe | `139a8791955c817967c6275b8008087479a3dcb28680b7dd7e09949ed16bc730` |
| chip/spi_device_mode_g474.pe | `17930dfcd000f766685aff733926e02e014f70d46f47b62c56c72918e8a7b757` |
| chip/spi_device_mode_g474_bug_level.pe | `c3a3652999b1163072a909da42c7fc206c423c74d4fce33a89410d8137ba2cd5` |
| chip/spi_master_gen_g474.pe | `a0b8e293a0b7ad0c4bce00fabdefb45c8062dca88c8c2b2439b157a8c240229d` |
| chip/spi_master_gen_g474_bug_order.pe | `ff2083b7dd6f9304691b3ae1118ad353ec9c0e067d0fedef3955160ff0167e92` |
| chip/su_spi_master_g474.pe | `a348680826385d9ae107e1fe9abbc144472f033160beb789e13c7a5db7223b44` |
| chip/su_spi_slave_g474.pe | `0828a23088a197bf34fce952aa795a9be419ca62b099b6017fc9b15be3b03180` |
| chip/uart_echo.pe | `43e9cbd617ddb74279152132e36cf63f951e5b98b82a9434c9d3886a8770823d` |
| chip/uart_echo_bug_bit.pe | `3a536419e57a153b438ac4d9a72f0f47595dff195258acae7b9c461860f18889` |
| chip/uart_echo_bug_parity.pe | `f77d5078cbf1c1c78b3c7fe888669741260217bb02afa4ccf80cec3a5ea40875` |
| g474/build/g474_can_unit_flash.bin | `7ca76965866c197ae3f9659d19b83560bf3003175c13df29d389cda879771ee4` |
| g474/build/g474_card_unit_flash.bin | `eea2d7c332c017711d9edc208e67bea1143c5dcb46e8a677c658875dc98bb617` |
| g474/build/g474_dmx_unit_flash.bin | `2e47fb15261aa164de15f76a76720f31077ef21a0eef91f893d09d8774e055f3` |
| g474/build/g474_i2c_unit_flash.bin | `21369246085dca47c5000ca549bdfc02932e9fd452e518169b15a97497b12b91` |
| g474/build/g474_lin_unit_flash.bin | `5b9dddf8cd228b76ace5c3cfacd63d88ec4724d9baff4a97c379d02b26aebb02` |
| g474/build/g474_modbus_unit_flash.bin | `53dc7a9e55a5fe3220021a516a813805fceb084ee52099df9fa3c6a8cc27dbd0` |
| g474/build/g474_smbt_unit_flash.bin | `4b8c44d9af6edc57a0525e92295b3c4c46ffb51c8335043f5cff34caa03da401` |
| g474/build/g474_spi_unit_flash.bin | `d7e5611094d0a9cc89e8715549b68733c566f75209559f2c83f6c4cbebe3a4f9` |
| g474/build/g474_spic_unit_flash.bin | `e8e8967f708f018e42fc1543f95d4fe7ba47994d59e760daa8410970ec115d6c` |
| g474/build/g474_uart_unit_flash.bin | `8e57be8f10c0c01a891c472aa60c106db927b3729b615d9cdb4a5ccda28c5985` |
| g474/common.h | `96393d9252b2e3d3e3edafb88a0a13174db5d979372666829d83a70e6c919b9e` |
| g474/g474_can_unit.c | `df177fb90c49e57923cd878a61c658c0ce0ae7f9e83338118cd52faa1f1b2922` |
| g474/g474_card_unit.c | `1e5e467b683ca458c07961d5ac82a6afcc4f515b627149bc8dfd4906eced5045` |
| g474/g474_dmx_unit.c | `4b8564419f2e61d754642911c0cfe591f4dbb0a29d452716cabd9277bf352769` |
| g474/g474_i2c_unit.c | `fb22d3d3beedf97fbc61c06486b6cdc7b98fa81941293ea7e18d835bd98fd5eb` |
| g474/g474_lin_unit.c | `fdd31707e01cfc6ea0eb28abfdb0c6c538665d163db36247d561c63fd2dfe6ac` |
| g474/g474_modbus_unit.c | `162c4bd1acfdb0cc643419943c0a6623dc16620b3277a08bb1d28e62e10906c3` |
| g474/g474_smbt_unit.c | `251b149bc3d8547ac3bfb628c70d1eec7dc6dac1f07c1664b09aeb2b0ad141fe` |
| g474/g474_spi_unit.c | `b605294a6d1744fe852c997ff177d0f5557f30c79b38462896604df5e69bb52a` |
| g474/g474_spic_unit.c | `7d76038713b91138935d9f3cc1b8bda6c584512a8156a583041e93a39d3d6f36` |
| g474/g474_uart_unit.c | `d5b7d952df1683350aa60e406a8dfceaa9adbd5e661ee730051df27fa8bdfcd0` |
| g474/startup_flash.c | `b73ef977496bc0dbd38e5935c95a5610eb322a2029ae02c3ea894702dddfd55c` |
| images_can.json | `ac31c75ce25746f260272ccbaa8f3c31604c728ea0faf41c4146163d6e9ce89d` |
| images_card.json | `518178695edb70020993cfe2237084a99ecd58f0514ee70ddc0ebb2b516cf090` |
| images_dmx.json | `dc923044a010fd52b3a3c99a56ca017beb7ea08d063f6eb478a2475c8ed00ea7` |
| images_i2c.json | `7bfc3f8ee1508f39b79e03fcc17a71d6e556e3445dcae7cc312e98c8cab61978` |
| images_lin.json | `512f3e7fa67c88b5b94488589fb0f6b719d53329c448fd91645958aeb28b01e3` |
| images_modbus.json | `d40c57351c442e5a3004174467b58fa368f414e5f10efb821c56c68d1f43da7d` |
| images_smbt.json | `b2f3d0a8670888e20acc25622200bff3abae985be161b41deb773eb36f24063e` |
| images_spi.json | `94e4f814c30375b00ba613ff661c95b91cc8e5615b3b11c69abc505729e8621e` |
| images_spic.json | `ea07387ad9fc707f99be2768fd1360f5ae5b4a47a47a3bc605ea1b6832385b56` |
| images_spidpb.json | `7a41ef026cacbb6c51365927b21c3ffa284b73f9d3c6c762651b74bbbfabca1a` |
| images_uart.json | `5fbe5a4be99aeee4fdf9b21bf741a554497471e40ccbd058b5a4edcb74e1137d` |
| judge_units.py | `5d18f945dc88f37574fd5919bb640c276673162c9a5e1bf9e6a41d23a3509218` |
| pc/can_pc.py | `3c20bd3eaf434af242b5c6166c415d8e82cee6424017a76883544d6ae7344daf` |
| pc/card_pc.py | `aeebf2f35c1af62b66337bf49245530e5f221b970e56da5b3e0d28afdb69299f` |
| pc/dmx_pc.py | `30670091923948dec1b919c48499935433da0014e022e2011bb12785f8a50da5` |
| pc/i2c_pc.py | `f9bae4e22ce781f2b756a802b98e0bd486449aa28ca7605eb5e51b2103d9ab64` |
| pc/lin_pc.py | `d6a24cb7750f779f9b16a723e01296f3cf6e6f4372eabf019482193068b091c3` |
| pc/modbus_pc.py | `51c4c9a4dacbe8ad9183cd8eaa796caa10c83ff853217a43ae815aafdaac4f77` |
| pc/smbt_pc.py | `9b50ef3b4963b4f9636485ad00d7a8bd1361ed886235cf511fdd6f53fa3c0f86` |
| pc/spi_pc.py | `54f1836995d6f57fcdb6aa6838989005fc58e75bec65de336ca6a40dfa404321` |
| pc/spic_pc.py | `85442fb31b63b5e46ef7b98cbf0919195e37276f0525e3fdec1ea5e02eb239d3` |
| pc/spidpb_pc.py | `3bb389f23fe3a7be124dc292ceec7578a3a4077e2a9d34b5ca92483148221ab4` |
| pc/units_pc.py | `b3f5368141d2799f8ff95f5212cc5587ab27e9ecbb5ef37fba06a3d2e444e82d` |
