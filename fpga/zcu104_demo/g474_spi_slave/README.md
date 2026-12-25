# SPI demonstration of the shift unit: NUCLEO-G474RE as SPI slave

The chip's shift unit (int8_su) as SPI master at SCK 12.5 MHz, mode 3, against the STM32G474RE
of a NUCLEO-G474RE as SPI slave. Run on 2026-11-20 with bit `f6e7c3de`: results below and in
[evidence/board_su_spi_f6e7c3de_20261120](../../../evidence/board_su_spi_f6e7c3de_20261120).

## Result (mode 3, 50 ms between transfers)

- Chip to G474 (MOSI): the G474 received `SU SPI 12.5 MHz from the PE chip`, 32 bytes, right in 30 of 30 transfers.
- G474 to chip (MISO, stored by the chip from `0xC0`): right in 10 of 10 with SMP 1 and 10 of 10 with SMP 2; with SMP 3 0 of 10, each one bit late (the sample point past the end of the window).
- Vivado ILA: the chip drives SCK high between bytes and gives 256 rising and 256 falling edges (32 x 8), no other edge.

## Hardware NSS (2026-11-21)

The same bit and wiring with CS (chip P3, J55-2) on PA4 (A2) as SPI1_NSS of the G474, in
[evidence/board_su_spi_nss_f6e7c3de_20261121](../../../evidence/board_su_spi_nss_f6e7c3de_20261121):

- Firmware `main_nss.c` (`build_nss.sh`, bin MD5 `42f7eb60`): `main.c` with three changes, PA4 in
  alternate function AF5 (SPI1_NSS) beside PA5 to PA7, `SSM` = 0 in SPI1_CR1 (the slave is
  selected by the NSS pin), and the banner.
- Chip images: `SPI_FW` as it is, and a control with `low 3` changed to `high 3`, so CS stays high
  through the same transfer (one word of 40 differs).
- 50 ms between transfers: with CS, MISO `00` to `1f` 20 of 20 and one G474 line per transfer;
  with CS held high, MISO `ff` 10 of 10 (the pull-up: the G474 did not drive MISO) and no G474
  line. With CS at 50 to 500 ms between transfers, 104 of 104 right. All 130 G474 lines are the 32
  bytes sent.
- A first run with an older copy of `su_spi_run.py` on the board, without the 50 ms wait, read 6
  of 20 right: the back-to-back effect below. The board copy is now the one of this folder.
- Vivado ILA, one transfer each: with CS, CS low for 1,050 samples (21.0 us) and all 256 SCK rises inside it; without CS, CS high throughout and 256 SCK rises; the pads read the same MOSI bytes in both, MISO `00` to `1f` and all ones.
- Not done: CS raised in the middle of a transfer.

## What failed first, and why

- With mode 0 the G474 received every byte shifted by one or two bits, while the ILA showed exactly 256 rising SCK edges from the chip.
- The FPGA pull-up of J55 pad 7 holds SCK high while the chip releases the pin (during a load), and a mode 0 slave, idle low, counts that rise as a bit. Mode 3 (idle high) on both sides removes it: CLKC `0xD0` on the chip, CPOL and CPHA in SPI1_CR1 of the G474.
- The first transfer after the G474 firmware was loaded was one bit late; the later ones were right.
- Back to back, MISO repeated its last value: the G474 demo firmware prints a line on the VCP (about 10 ms at 115200) and does not fill its SPI FIFO meanwhile. `su_spi_run.py` waits 50 ms before each transfer.

## Files

| File | What |
|---|---|
| `main.c`, `startup.c`, `g474.ld`, `build.sh` | the G474 firmware, register level, no HAL; `build.sh` builds it with the `arm-none-eabi-gcc` 12.2 of Vitis 2023.1 |
| `g474_spi_slave.elf`, `.bin`, `.hex` | the built firmware (flash at `0x08000000`) |
| `asm_su_spi.py`, `images_su_spi.json` | the chip side: `SPI_FW` of `test/test_su_chip.py` assembled with `tools/peasm.py`, three images with the sample delay SMP 1, 2 and 3 |
| `spi_probe.c`, `build_probe.sh`, `g474_spi_probe.bin` | B1 of the 24 h MISO analysis: PA5 (SCK) and PA4 (CS) in analog mode, read with ADC2 on the VCP command `A` (64 conversions, average, minimum, maximum, mV at VDDA 3300 mV, VREFINT raw) |
| `main_count.c`, `build_count.sh`, `g474_spi_count.bin`, `judge_count.py` | B2: `main.c` with the PA5 falling edges between transfers counted (EXTI 5 pending bit, DWT stamps); `falls` and `extra` (edges more than 2 us before the first byte) at the end of each VCP line; `judge_count.py` pairs `extra` with the bit delay of the MOSI bytes and the board's LONG_BAD lines |
| `predictions_spi24h_b1b2_20261123.md` | the predictions of B1 and B2, timestamped before the runs |
| `main_nss_count.c`, `build_nss_count.sh`, `g474_spi_nss_count.bin`, `judge_nss.py` | B4: B2's edge counter with the hardware NSS of `main_nss.c`; `judge_nss.py` requires every transfer right whatever the extra edges |
| `predictions_spi24h_b4_20261123.md` | the predictions of B4, timestamped before the run |
| `su_spi_run.py` | the board side on the ZCU104 PS, beside `pe_demo.py`: SPI pad mode on, load, run, read the 32 MISO bytes the chip stored |
| `main_nss.c`, `build_nss.sh`, `g474_spi_slave_nss.elf`, `.bin`, `.hex` | the hardware NSS variant (PA4 SPI1_NSS, `SSM` = 0); the `.bin` and `.hex` equal those the board ran, the `.elf` differs only in the source file name it records |

## The G474 firmware

- Clock: HSI16 to the PLL (M 4, N 72, R 2), 144 MHz for SYSCLK, AHB, APB1 and APB2, flash 4 wait
  states. An STM32 SPI slave takes SCK up to fPCLK / 2, so the 16 MHz of reset would not do.
- SPI1 slave, mode 3 (CPOL 1, CPHA 1), 8 bits, MSB first, software NSS (always selected; CS is not needed).
- MISO: `0x00`, `0x01`, `0x02` ... from the first byte of each transfer (the first four are in the
  TX FIFO before SCK starts).
- After about 1 ms without a byte it prints one line on the VCP, `SPI <n> bytes: xx xx ...`, and
  resets SPI1 so the next transfer starts again at `0x00`. A banner line at start.
- VCP: LPUART1 on PA2 (TX) and PA3 (RX), 115200 8N1, to the STLINK-V3 of the NUCLEO.

The register addresses and bit positions were written from the STM32G4 reference manual (RM0440)
from memory and then checked against the text of RM0440 by the director's session (2026-11-20):
the RCC offsets, the PLLCFGR fields (VCO 288 MHz), 4 flash wait states (range 1 normal, up to
150 MHz), the AHB / 2 step, the LPUART BRR (256 x 144 MHz / 115200 = 320000), the SPI CR1 and CR2
bits and the alternate functions AF5 and AF12 agree. The board run is still the test.

## The chip side

`SPI_FW` drives MOSI on P0, reads MISO on P1, drives SCK on P2 from the unit and CS on P3 from the
hart. Data memory: `0x00` CLKC `0xD0` (mode 3, clocked), `0x01` DIVI 2 (50 MHz / 4 = 12.5 MHz),
`0x02` SMP, `0x03` n = 32; the 32 bytes at `0xA0` are `SU SPI 12.5 MHz from the PE chip`; the
received MISO bytes go to `0xC0`. In simulation (`test_su_chip_spi_master`, int8_su regression)
mode 0 at 12.5 MHz reads MISO right for SMP 1 and 2; on the board the wires and the G474's output
delay add to the round trip, so SMP 3 is there as well.

## Wiring

The FPGA's PADS bit 17 (`Pins.spi_out(True)` in `pe_demo.py`, set by `su_spi_run.py`) brings chip
P2 and P3 out. J55 pin numbers as in the runs of 2026-11-19 (P0 on J55-5, P1 on J55-7); pads 0 to 3
are J55-1, 3, 5, 7 and pads 4 to 7 are J55-2, 4, 6, 8.

| Chip | FPGA pad | J55 | NUCLEO-G474RE |
|---|---|---|---|
| P0 MOSI | 2 | 5 | PA7: CN10-15 (Arduino D11) |
| P1 MISO | 3 | 7 | PA6: CN10-13 (Arduino D12) |
| P2 SCK | 7 | 8 | PA5: CN10-11 (Arduino D13; the green LED LD2 also hangs on PA5) |
| P3 CS | 4 | 2 | PA4: Arduino A2; needed by `main_nss.c` (hardware NSS), not by `main.c` (software NSS) |
| GND | | GND | CN10-9 or CN7-19 |

Before the run:
- Take the USB parts off the P0 and P1 lines: 220 ohm in series and 220 pF to ground give an RC of
  about 48 ns, longer than the 40 ns half period of a 12.5 MHz SCK. The 1.5 k pull-up on P1 may stay.
- Pad 4 is the CAN TX line when CAN is routed; with the SPI mode on it carries CS, so leave the CAN
  transceiver off pad 4 (or unpowered) during the run.
- The NUCLEO pin numbers are from the Nucleo-64 user manual as remembered (UM2505); check them
  against the board's silk screen.

## Run

1. Flash `g474_spi_slave.bin` at `0x08000000` (STM32CubeProgrammer, after a backup of the flash).
2. Open the VCP at 115200: the banner line.
3. ZCU104: `sudo python3 su_spi_run.py images_su_spi.json 1 2 3`.
4. Expected: on the VCP, `SPI 32 bytes:` and the 32 MOSI bytes in hex
   (`53 55 20 53 50 49 20 31 32 2e 35 20 4d 48 7a 20 ...`); on the ZCU104,
   `MISO 00 01 02 ... 1f OK` for the SMP that fits.
