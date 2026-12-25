# Predictions for B4 of the 24 h MISO analysis: the same runs with the G474's hardware NSS (written 2026-11-23, before the run)

## Setup

As B2:

- bit `0eeefc8d`, PADS bit 17;
- `su_spi_weekend.py images_su_spi_map.json 0.5` (MAP, then LONG 30 min at 12.5 MHz, SMP 1, 50 ms gap);
- `vcp_logger2.py` on the PC.

The only change is the G474 firmware: `g474_spi_nss_count.bin` (`main_nss_count.c`). This is B2's edge counter with PA4 as SPI1_NSS, so the slave shifts only while the chip's CS (P3, J55-2, `low 3` ... `high 3` in `SPI_FW`) is low. Between transfers, CS is driven high by the halted chip; during a load it is released. B1 measured PA4 at 3.3 V when released, which is the pull-up with no LED on that line.

## Predictions

1. Every G474 line is the chip's 32 bytes `SU SPI 12.5 MHz from the PE chip`, whatever its `extra`.
2. The board has no LONG_BAD and no TIMEOUT. In MAP, the SMP pattern of the 24 h run reappears (12.5 MHz: SMP 1 and 2 right, 0 and 3 wrong by one bit). These are the chip's own sample-point limits, and they are not B4 failures.
3. `extra` may be above 0: edges on PA5 that EXTI sees while NSS is high and the slave ignores. If B2 showed extra edges, B4 should show them at a similar rate, with no wrong line.
4. `judge_nss.py <vcp> <board log>` prints `NSS_JUDGE AGREES`.

H1 is contradicted if a G474 line is wrong or the board has a LONG_BAD while NSS was in use.
