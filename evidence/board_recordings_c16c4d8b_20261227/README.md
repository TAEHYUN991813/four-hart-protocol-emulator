# Recordings of the submitted version on real wires

2026-12-27. The submitted circuit (`src/` `8c316b21`, bit `c16c4d8b`, an FPGA emulation at 50 MHz) talks to an STM32G474 microcontroller over wires. Vivado's logic analyzer (ILA) inside the FPGA recorded the pins: 16,384 samples, one every 20 ns, about 328 us. The pictures in the [README](../../README.md#the-chip-in-an-fpga-seen-in-vivado) are screens of these recordings.

**These recordings are for looking, not for judging.** The runs that count are others, with rules fixed before them ([list](../../docs/board/README.md)). A recording was kept if it shows the start of a transfer and what the test expects there (`run/check_ila_v4.py` knows the data of the test). In `spi_fall.vcd` that is an answer that comes too late: when the clock rises, and the microcontroller reads, 16 of the 20 bytes that should come back are wrong, in all 5 replies.

| File | What it is | What `check_ila_v4.py` found | What sigrok reads |
|---|---|---|---|
| [`uart.vcd`](uart.vcd) | UART, 1 Mbaud, both directions | G474->chip on S1: 28 bytes 5e 29 0d b9 f5 5b 96 8f a5 f3 1e ac ..; chip->G474 on S0: 26 bytes 5e 29 0d b9 f5 5b 96 8f a5 f3 1e ac ..; framing errors 0 | [55 lines](uart.txt) |
| [`i2c.vcd`](i2c.vcd) | I2C, 417 kHz, the chip is the device | START, the byte 85 (a read from address 0x42) with ACK, one data byte, 88, without ACK, STOP; it is byte 127 of the test's data | [7 lines](i2c.txt) |
| [`can.vcd`](can.vcd) | CAN, 500 kbit/s | standard id 0x531, 8 data bytes 5c 90 a6 86 4a 7b 0a c1, CRC right, one stuff bit, acknowledged; it is the first frame of the microcontroller's list | [19 lines](can.txt) |
| [`spi_fall.vcd`](spi_fall.vcd) | SPI, 4.5 MHz, the chip is the device and waits for the clock edge | 5 pairs (write 00 w, read 80); w bf9e1f7e f24dc986 24d8ab38 0649cf07 ..; sampled at the rise at the FPGA pins the read equals w in 0 of 5 (the G474 samples at its own pins); MISO edge against the SCK fall that starts the bit: median +6 clocks (+5 .. +7), 76 edges | [20 lines](spi_fall.txt) |
| [`spi_tuned.vcd`](spi_tuned.vcd) | SPI, 4.5 MHz, the same after the search | 5 pairs (write 00 w, read 80); w c9f6f11c ed7a2436 966aa9c8 a92ac441 ..; sampled at the rise at the FPGA pins the read equals w in 5 of 5 (the G474 samples at its own pins); MISO edge against the SCK fall that starts the bit: median -3 clocks (-4 .. -3), 89 edges | [20 lines](spi_tuned.txt) |
| [`sd.vcd`](sd.vcd) | SD card over SPI, 1.33 MHz, the chip is the card | CMD17 arg 00000041 crc7 ok, R1 00 after 1 bytes; token FE after 2 bytes, data 8 bytes in the window: 48 45 4c 4c 4f 20 20 20 ("HELLO   "), the same as volume.py sector 65 for 8 bytes | [17 lines](sd.txt) |

All six items were recorded. The SD card took two more runs: the first window ended after three bytes of the block, the next began after the command. `sd.vcd` is from the last one, at 09:17:51; in it the chip select is already low when the window begins. For this `check_ila_v4.py` learned to read such a window from its first sample; the other recordings give the same lines with it (`run/RESULT_lines_sd*.txt`, `run/sd_check.txt`).

## Read them with a program that is not ours

```sh
sudo apt-get install -y sigrok-cli
./read.sh          # reads every file again and compares with the texts here: RECORDINGS PASS (6 read)
./read.sh -s i2c   # shows what sigrok reads
```

The `.vcd` files also open in PulseView and GTKWave. `csv/` holds the files as Vivado wrote them. `ila_to_vcd.py` takes the four wires out of them and gives them names. One wire (S1) passes a flip-flop in the pin of the FPGA and arrives one sample late; the tool takes this back.
