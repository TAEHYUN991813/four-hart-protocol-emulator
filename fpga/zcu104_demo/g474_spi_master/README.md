# NUCLEO-G474RE as SPI master for the chip's shift unit in device mode

Firmware for [su_spi_slave](../su_spi_slave/README.md), run on the board on 2026-11-22 (results there).

## Files

| File | What |
|---|---|
| `main.c`, `startup.c`, `g474.ld`, `build.sh` | register level, no HAL; `startup.c` and `g474.ld` are those of `g474_spi_slave`; `build.sh` uses the `arm-none-eabi-gcc` of Vitis 2023.1 |
| `g474_spi_master.elf`, `.bin`, `.hex` | the built firmware (flash at `0x08000000`) |
| `main_med.c`, `build_med.sh`, `g474_spi_master_med.elf`, `.bin`, `.hex` | the same with PA4 to PA7 at medium speed (`OSPEEDR` 01 instead of 11): slower edges on the breadboard; with it 9 MHz `early` was right 260 of 260 times, against 57 of 60 at very high speed. Bin MD5 `f82c9deb`, as loaded; the `.elf` differs only in the source file name it records |
| `main_autooff.c`, `build_autooff.sh`, `g474_spi_autooff.elf`, `.bin`, `.hex` | K3 (the chip picks its launch offset): mode 0 as `main_sweep.c`; on `6` or `7` a lock read, 32 reads with each four bytes written back unchanged, a 6-byte result read; `F`kk flips one bit in round kk as the control; `R` adds 1000 result reads in the same run, counted against the first. The G474 judges nothing. Built only, not loaded; byte format as `spi_device_pel_auto.pe` (see the source header) |
| `main_autooff2.c`, `build_autooff2.sh`, `g474_spi_autooff2.elf`, `.bin`, `.hex` | K3b (fine steps, `spi_device_pel_auto2.pe`): `main_autooff.c` with 48 rounds, a 10-byte result read (48-bit bitmap, lo, hi, chosen offset) and lines tagged `AUTO2`; `F`kk for kk 00..47, `R` as before. `main_autooff.c` stays frozen with the K3 judgement. Built only, not loaded |

## What it does

- Clock, flash wait states and the VCP (LPUART1, PA2 and PA3, 115200 8N1) as in `g474_spi_slave`: 144 MHz for SYSCLK, AHB, APB1 and APB2.
- SPI1 master (APB2), mode 3, 8 bits, MSB first, software slave management (`SSM` = 1, `SSI` = 1) so the NSS pin cannot raise a mode fault; PA5 SCK, PA6 MISO, PA7 MOSI in AF5; CS on PA4 as a GPIO output, set high before it becomes an output.
- On `1` from the VCP one transfer at `BR` = 3 (fPCLK / 16 = 9 MHz), on `2` at `BR` = 2 (fPCLK / 8 = 18 MHz). PCLK2 stays 144 MHz.
- A transfer: SPI1 reset and set up, `SPE` on while CS is still high (SCK settles high), CS low, 1 us or more, 32 bytes of `G474 SPI1 master to the PE chip.` with at most three bytes ahead of those received, wait for `BSY` low, `SPE` off, CS high.
- Then one line: `MASTER 9 MHz MISO:` (or `18 MHz`) and the 32 bytes read.

## Checked against RM0440

From the text of RM0440 Rev 9 (`2026_integration_code/docs/st_docs_1119/rm0440.txt`) and the CMSIS header `stm32g474xx.h`: `SPI_CR1` `BR[2:0]` at bits 5:3 (011 fPCLK/16, 010 fPCLK/8), `MSTR` bit 2, `SSI` bit 8, `SSM` bit 9, `SPE` bit 6; `SPI_CR2` `DS[3:0]` 0111 for 8 bits, `FRXTH` bit 12 (RXNE at 8 bits); `SPI_SR` `BSY` bit 7; `RCC_APB2ENR` `SPI1EN` and `RCC_APB2RSTR` `SPI1RST` bit 12; `GPIOx_BSRR` at offset 0x18 (bits 15:0 set, 31:16 reset); `LPUART_ISR` `RXNE` bit 5, `LPUART_RDR` at offset 0x24.
The board run is still the test.
