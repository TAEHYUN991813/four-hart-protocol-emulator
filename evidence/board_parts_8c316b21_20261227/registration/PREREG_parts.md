# Registration: finished parts of the FPGA board as partners of the chip

Registered at 2026-12-27 09:44:29 (KST), after the three development runs that are told below and before the runs that count. The time stamp is `PREREG_parts.md.ots`. After it neither this text nor a file of the table is changed.

## The question

On real wires the submitted circuit has met one partner so far: a microcontroller, running programs that we wrote or public drivers that we chose. So one sentence is still true: the chip has not talked to a finished product yet.

The FPGA board (AMD ZCU104) carries finished parts that we did not make and cannot program. Does the chip talk to them without an error?

| Part on the board | What is not ours | What the chip runs |
|---|---|---|
| FTDI FT4232H, channel D: USB to serial | the converter's transmitter and receiver, and the Linux driver `ftdi_sio` of the PC, which counts parity and framing errors | `uart_echo.pe`: it sends back every character that it receives (the program of the earlier test with the microcontroller, unchanged) |
| ST M24C08-W: EEPROM, 1,024 bytes, addresses 0x54 to 0x57 | the part, and its contents, which the board's maker wrote | `i2c_master_gen.pe` of the repository, unchanged |
| TI INA226: power monitor, address 0x40 | the part, its identity registers, and the voltage that it measures | the same |
| TI TCA6416A: port expander, address 0x20 | the part and the levels at its 16 pins | the same |
| TI TCA9548A: I2C switch, address 0x74 | the part. The EEPROM and the power monitor are behind it | the same |

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The Linux of the board reads the same I2C parts with its own drivers, just before and just after the chip. The comparison is with these readings.

## The run

Two bits, one run each: `PART=i2c PARTS_GO=1 bash run_parts.sh`, then `PART=uart PARTS_GO=1 bash run_parts.sh`. (The damaged rows of this board do not allow one bit with all pins; the reason is in `pin_table.txt`.)

Right after the bit is loaded, the runner reads two supply currents. If the core supply (VCCINT) is above 6 A or the 3.3 V supply is above 1.1 A, twice in a row, it stops and puts the board back to its idle bit. The earlier bit of this circuit took 4.4 to 4.9 A. A stop of this kind is not a result about the chip, and it is told.

If a tool fails (the network of the board, the cable, the serial port cannot be opened), that part is started again once, and both attempts are kept and told. A wrong count is not a tool failure.

## Pass and fail

The judge is `judge_parts.py`. It prints PASS for a part only if every line passes.

**I2C: 20 windows at 100 kHz and 20 at 400 kHz.** The wrapper switches the two I2C pins on only during a window. A window is good if all of this is true:

- The chip read 1,024 bytes of the EEPROM, and every byte is equal to what Linux read before and after the window.
- The chip read manufacturer 0x5449 and the same die number as Linux from the INA226.
- The bus voltage that the chip read is within 1 percent of the readings of Linux before and after.
- The two input bytes of the TCA6416A are equal to those of Linux. (If Linux itself saw them change between before and after, this line is not judged.)
- Address 0x21, where no part is fitted, did not answer the chip, and did not answer Linux.
- The I2C switch has the value at the end that it had at the start, by the chip's reading and by Linux's.
- The interrupt count of the Linux I2C controller did not change during the window: Linux was silent.
- The window took less than 1 s, and both lines were high at its end.
- Every transfer that the chip was told to make is on the list below.

One bad window is a FAIL.

**UART: ten rows.** The PC sends random bytes in blocks of 4,096, the chip sends each one back while the next ones arrive, so both directions work at the same time.

| Rate at the PC | Format | Bytes each way |
|---|---|---|
| 115,200 | 8N1 | 131,072 |
| 460,800 | 8N1 | 262,144 |
| 921,600 | 8N1 | 1,048,576 |
| 921,600 | 8E1, 8O1, 7E1, 8N2 | 524,288 each |
| 1,000,000 | 8N1 | 524,288 |
| 3,100,000 | 8N1 | 1,048,576 |
| 3,100,000 | 8E1 | 524,288 |

A row is good if every byte came back right, the driver counted no parity error, framing error, overrun or break, and the chip counted none either. One wrong byte is a FAIL.

The converter divides 96 MHz by a whole number, so the real rates are 115,246, 461,538, 923,077, 1,000,000 and 3,096,774 baud. The chip's bit is a whole number of 40 ns: 216, 54, 27, 25 and 8. It is 0 to 0.9 percent shorter than the PC's, by choice. The echo has a queue of nine characters, and a slower chip would lose characters in a long block.

**Controls. Each must fail in the way named here, or the part is a FAIL.**

| Control | What is planted | What must be seen |
|---|---|---|
| empty address | nothing answers at 0x21 | the chip reports "no answer", and so does Linux |
| turned image | the EEPROM image is moved by one byte | at least 32 places differ from the true image, so equal images mean something |
| `ctl_pc_parity` | the PC sends odd parity, the chip expects even | the chip counts parity errors and sends nothing back |
| `ctl_pc_rate` | the PC's rate is 8 percent off | framing errors on both sides, and wrong bytes |
| `ctl_chip_parity` | a chip program that sends every parity bit wrong | all bytes right, but the driver counts parity errors |
| `ctl_chip_bit` | a chip program that turns one data bit after a pause, with a fitting parity | the driver counts nothing, and the comparison finds wrong bytes |

## The chip only reads

The I2C bus also carries the board's power devices. So the chip has a list of allowed transfers. The script on the board checks each transfer before it goes to the chip, and in simulation a separate reader of the two wires compares every transfer with the same list.

- Allowed: read the switch; write it only with 0x01 (EEPROM), 0x08 (INA226) or its start value; read the EEPROM after one address byte; read INA226 registers 0x02, 0xFE, 0xFF; read TCA6416A registers 0 and 1; call the empty address 0x21.
- The board's Linux must leave the bus alone. For 12 s before the first window its interrupt count must not change, or the run stops.
- Never: any transfer to 0x43, 0x44, 0x13 or 0x14 (the power devices), and any switch value with bit 2 (their channel). If the switch stands on that channel at the start, the chip stops after its first read.

## What was checked before this text

- In simulation, with models of the parts that we wrote from their data sheets, both scripts of the board and the judge ran as they are. The results are in `sim/results/`.
- The simulation also has planted faults: a line held low, a part that does not answer, one wrong bit, a host that stops in the middle of a read, a switch that is not set back, another reader on the board's Linux, and three forbidden transfers. Each one was noticed.
- The whole runner ran from its first line to its last with the simulators in the place of the board (`sim/dry/`), with fewer windows and bytes. With a part missing, and with a supply current that is too high, it stopped before the chip sent anything.
- On the board there were three short development runs, one of the I2C part and two of the UART part. What was seen, all of it: I2C (folder parts_i2c_dev_62e0e83f_20261227_0925): two windows at each of the two speeds instead of twenty, and the rules above call all four good. In each window the chip read the same 1,024 bytes as Linux, the right identity numbers, a bus voltage of 12.13 V within 1 percent of the readings of Linux, and the same two input bytes of the port expander; the empty address did not answer; the switch was found and left at the same value; the interrupt count of Linux stood still. A window took 106 to 128 ms. 38 bytes of the EEPROM are not 0xff, and 34 places differ after the turn by one byte (at least 32 are needed). UART, first run (folder parts_uart_dev_ec9efff6_20261227_0929): 4,096 characters in each of the ten rows, all came back right, and neither the driver nor the chip counted an error. The controls failed as named above, with one difference: in `ctl_chip_bit` 1,252 of 4,096 bytes were wrong, and the driver also counted 1 parity error, where the table expects none. The row before it is the one with the wrong parity bits. UART, second run (folder parts_uart_dev_ec9efff6_20261227_0941), after the change below: the ten rows were clean again. In the characters before the row `ctl_chip_bit`, which are not counted, the driver found 1 parity error, and in the row itself none. So the converter reports the state of the last character once more with its next packet. The other controls were as in the table: with the wrong parity at the PC the chip counted 255 parity errors, where its counter ends, and sent nothing back; with the wrong rate 522 of 2,048 characters came back, with framing errors on both sides; the chip program with the wrong parity bit gave right bytes and 9 parity errors in the driver. The supply currents were as before: VCCINT 4.25 to 4.38 A, 3.3 V 0.75 A.
- What was changed because of it: Only in the UART part, and no rule: before each row a new script, `pc/uart2_warm.py`, sends three bursts of 64 characters that are not counted, so that an error of the row before cannot be counted again. What the driver counts for them is written down in lines that begin with WARM. This script was not simulated; it was tried in the second development run.

## What it cannot show

- An FPGA is not the chip.
- There is one example of each part, on one board, at room temperature.
- The two UART lines pass a level shifter (TXS0108E), and the I2C lines pass another one (PCA9306). The test says nothing about the chip's own pads.
- The USB side is not ours and is not tested. The driver counts errors once per USB packet, so its number of errors is a lower limit. Only "zero" and "more than zero" are used.
- The chip only reads on I2C. Writing to the EEPROM is not tested. The speed "400 kHz" is the setting; with the rise times of the model the clock is about 350 kHz.
- The 3 Mbaud of the plan is not possible with this converter and this clock together; 3.1 Mbaud is the nearest rate that both can make.
- The EEPROM may hold the board's serial number and network address. Its contents are not published, only the hash and the counts.

## The files

| File | SHA-256 |
|---|---|
| run_parts.sh | ce29b047e76db7275bcdca016ee1e2c148366d3705911ea4680fcb128984b471 |
| judge_parts.py | f6256ee2041957b5606e2b26eeda7d1c5d1246e3d7f478653d7aa6d8f34d4dc9 |
| images_parts.json | 2b5b7100690dda3281867b4d734f2a550476014a7c1188f40c9cd703d865cf73 |
| board/i2c1_board.py | 9dec91d9eaa425d0be91ac3493f095f4f973a913fcb3c3fc571fe39202988151 |
| board/i2c1_linux.py | 5b8e7c22af4a2c99099f02c745e973eb4f67dac95310b3fc0442fb3902a77686 |
| board/i2c1_rules.py | 4b3bb9d8f90253f06fdd89236c7cf4bc5b3759e5b1e71c785d1ef2d79569913a |
| board/uart2_board.py | 2c18b26ca359b0112106b4f30fc13ae183b4efd3c66226aee41f44bb8885d09a |
| chip/uart_echo.pe | 43e9cbd617ddb74279152132e36cf63f951e5b98b82a9434c9d3886a8770823d |
| chip/uart_echo_bug_bit.pe | 3a536419e57a153b438ac4d9a72f0f47595dff195258acae7b9c461860f18889 |
| chip/uart_echo_bug_parity.pe | f77d5078cbf1c1c78b3c7fe888669741260217bb02afa4ccf80cec3a5ea40875 |
| pc/uart2_pc.py | 6ff0b0cef0d207b6853135115becd53115b11c34e9b04a1418f78fea3a413c96 |
| pc/uart2_rows.py | 998a6ed88a2f611f4bfaa9f2d109d4defcfe6f53408d695d72a1fb5d25f26e09 |
| pc/uart2_warm.py | 36e189ed7a3e7c39ed3977eaf19faea1e6574025320ede0b55ce85be70361b09 |
| sim/check_transfers.py | 1968b344f493381e17a1d52cc451a93bde81dd75d6885d9b0a6ce4aca1dddeb9 |
| sim/parts_i2c.cpp | 233e2a8c1d1e9efab0791b84504d0f84111ad44855a1e5c04669df413b0c1881 |
| sim/parts_uart.cpp | c1cf805dc744da1637e534d389ab4f411b41fa1fbafaaaf76d925e545608a14e |
| sim/sim_i2c.py | 460bd3fe6406826830db768b8d3a0b013a8ce3145d5e0911ace2e4d949db9813 |
| sim/sim_uart.py | 23f8d0f17ad662d292acb50237c39ff991ca3a86227bf5ae831481034f58b648 |
| sim/simboard.py | a1bca4676d3d0b5d8c96fd63ec0262f5ff4e3abc647a9fb8626deb46da0984b0 |
| sim/stubs.v | b44fa060e0a2e64500b0cc39d8637c9e3be0b266378cab57ed8d4b4ea1c35916 |
| sim/t_linux.py | 453ebbd2dc74ac8f79339eed145ba5cd3c4ebe6930f581b990bdddb23a183268 |
| sim/tb_i2c.v | 35e9e381439273295024b8955ff7223430055189904546c2e1dd9c9016aabcd2 |
| sim/tb_uart.v | 5d24c7ab703204e5c5356c3b31c07fb4e19d48f98866774d8b46a9728a3f5735 |
| 02_FPGA_BUILD/zcu104_demo_v4parts_8c316b21_y03_20261227/i2c/zcu104_demo_p1_strip.bit | d6e9ed94640ecc77c83bcad37036805d7f2c382a780d382c51d31ec83bf26096 |
| 02_FPGA_BUILD/zcu104_demo_v4parts_8c316b21_y03_20261227/uart/zcu104_demo_p1_strip.bit | f9d4a6f1aa953e01f41edf4ee2ff085b4accaed35cac0f4ce36313cf9c1038a5 |
