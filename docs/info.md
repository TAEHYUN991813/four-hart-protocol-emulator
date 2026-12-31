<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

In this chip a bus protocol is a program. A host, for example a microcontroller, loads it over SPI, and four small processors run it. An instruction that uses a pin does so at an exact time. A new protocol needs a new program, not a new chip. For fast links the program sets up a helper circuit, the Protocol Block. In the place of a device, the chip can also find the moment at which its host reads.

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs, reads and writes part of the shared memories, and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](fig/chip0_full.png)

| Part | What it does |
|------|------------------------|
| Four harts in two cores | A hart is a processor with eight registers of one byte. The two harts of a core take turns on every clock, so each runs one instruction every 40 ns, and a hart that waits never slows another one |
| Instructions for pins | Drive a pin or let it go, shift a bit out or in, wait for a level with or without a time limit, wait for the end of a period. A period does not drift and lasts up to 335 ms |
| Pins P0 to P7 | Every hart has its own pin registers, and a 0 wins over a 1. So two harts can be two devices on one open-drain bus, for example an I2C controller and its target |
| Memory of a core | 1024 instructions of 16 bits, loaded by the host, and 1 KB of data for its two harts |
| Queues | Bytes to and from the host, and between the two cores, four bytes each |
| Checksums | A CRC unit for each hart, with any polynomial of up to 16 bits |
| Edge launcher | Learns the period of a clock on a pin and changes a pin before or after its next edge, in steps of 20 ns |
| Protocol Block | Shifts bits on its own, for links that are too fast for one instruction per bit: 10BASE-T, RMII, USB full speed, SpaceWire. Core 1 has a smaller one |
| Delay lines | Move the edges of P0 to P3 in steps of about a nanosecond, calibrated against the clock. They are bypassed after reset |
| Bit clocks | One for each hart that counts in fractions of a clock, so the standard baud and audio rates have a mean error of zero |
| Capture | Records the changes of the pins with their times: 512 entries, up to 448 of them from before the trigger |
| Self test and debug | A test of the five memories that reports the first bad address and its bits; breakpoints, single steps, and instructions from the host |

The programs in `firmware/` speak these protocols, many of them on both sides. Each has a page in `docs/`; `docs/protocols.md` lists them all with their tests.

| Kind | Protocols |
|------|------------------------|
| Serial lines | UART, LIN, MIDI, DMX512 and RDM, Modbus RTU and ASCII, PROFIBUS DP, HDLC, SLIP and PPP, SDI-12, IO-Link |
| Between chips | SPI, I2C, SMBus, PMBus, AVSBus, I3C, 1-Wire, SPMI and RFFE, MDIO, SGPIO, PECI |
| Vehicles and aircraft | CAN 2.0, K-Line, SENT, PSI5, SAE J1708 and J1850, ARINC 429, MIL-STD-1553B |
| Debug and programming | JTAG, cJTAG, SWD, SWO, UPDI, AVR ISP, PIC ICSP |
| Computers and networks | USB low and full speed, USB Power Delivery, 10BASE-T and RMII with ARP, ping and UDP echo, SpaceWire, PS/2, Apple Desktop Bus, HDMI-CEC, VGA |
| Buildings and model railways | DALI, KNX, Wiegand, DCC |
| Infrared, radio, time | NEC, RC-5, RC-6, SIRC and JVC remote controls, 433 MHz remote codes, Qi, DCF77, IRIG-B, GPS receivers (NMEA and PPS), Morse code |
| Motors, encoders, sensors | DShot, servo and fan PWM, S.BUS and CRSF, quadrature encoders, EnDat 2.2, SSI and BiSS-C, SHT1x, ZACwire, XY2-100 |
| Light, sound, keys | WS2812B, SK6812 and APA102 LEDs, MAX7219, TM1637 and HD44780 displays, I2S, S/PDIF, PDM microphones, keypads, game pads |
| In the place of a device | I2C, SPI and Microwire memories, an SD card, a smart card, DS18B20 and TMP102 thermometers, a PCA9555 port expander, the registers of an nRF24L01+, a display's EDID |
| To test another device | I2C sniffer, errors put into UART, I2C and SPI on purpose, a CAN bit disturber, a scan of the timing margins of an I2C target, the moment at which an SPI, I2C or CAN host reads (programs in `fpga/zcu104_demo/`) |
| Drawn by lot, each time after the circuit was frozen | POCSAG, TCP echo, SeaTalk 1, PlayStation controller, Spy-Bi-Wire, TM1638, HX711, RC-MM, HDQ, Commodore serial bus, X10, M-Bus, Amiga keyboard, DS1302 |

Four links use fixed pins of the Protocol Block:

| Link | Program | Pins |
|------|------|------------------------|
| 10BASE-T | `eth_pb.pe` | TD+ and TD- on uio[4] and uio[5], receive on uio[6] through an external LVDS receiver |
| USB full speed | `usb_fs_pb.pe` | D+ on uio[0], D- on uio[1] |
| RMII | `rmii_pb.pe` | TX_EN, TXD0 and TXD1 on uio[0] to uio[2]; RXD0, RXD1 and CRS_DV on uio[4] to uio[6]. The chip's clock is the PHY's REF_CLK |
| SpaceWire | `spw_pb.pe` | Data and Strobe out on uio[4] and uio[5], in on uio[6] and uio[7], through external LVDS parts |

What has been checked: every program is tested in simulation. In an FPGA at 50 MHz this version met the UART, SPI, I2C and CAN units of an STM32G474, the SPI, I2C and CAN controllers of a Zynq, ARM's debug probe with OpenOCD over SWD and JTAG, and a PC, over USB at 12 Mbit/s and with its own TCP/IP over 10BASE-T. `docs/submission.md` has the evidence.

## How to test

The clock is 50 MHz. The host is an SPI controller in mode 0 with SCK at or below 6.25 MHz (an eighth of the clock). Wait 130 clocks after reset, and keep CS_N high for at least four clocks between two commands. Pull P0 to P7 up with resistors for open-drain protocols.

First try the UART. `python3 tools/peasm.py firmware/uart.pe -o uart.hex` gives 23 words and says that hart 1 starts at word 12. Then send, each line with CS_N low:

| Bytes (hexadecimal) | What happens |
|------|------------------------|
| `03`, then read 12 bytes | the sixth is `50`, the twelfth `10`, the revision of this version |
| `10 00`, then the 23 words, high byte first | the program goes into core 0 |
| `02 0C` | hart 1 will start at word 12 |
| `01 04` | soft reset |
| `01 03` | both harts of core 0 run |
| `20 48` | P0 sends the letter H: one start bit, eight data bits with the lowest first, one stop bit, 2 microseconds each |
| `21`, then read one byte | a byte that P1 received, when `uo[1]` is high |

Core 1 has the same commands at `14` (program), `04` (start of its second hart), `05` (status, with `51` as the sixth byte), `22` and `23` (bytes); bits 3 and 4 of command `01` run its harts. All commands are in `docs/architecture.md`.

## External hardware

A host with SPI, such as a microcontroller, and the device to talk to on P0 to P7.
