# The 12 wrong MISO transfers of the 24-hour SPI run: three short board runs (B1, B2, B4, 2026-11-23)

The 24-hour run of the shift unit as SPI master against an STM32G474 as slave ([evidence/board_su_spi_weekend_f6e7c3de_20261120](../board_su_spi_weekend_f6e7c3de_20261120), 2026-11-20 to 21) read 1,589,690 of 1,589,702 transfers right. In each of the 12 wrong ones the G474's MISO bytes are its message advanced by whole bits (k = 3, 6, 8, 2, 3, 1, 1, 1, 2, 1, 1, 1; all 256 bits match the shifted message): the shape of a slave that counted k extra SCK edges before the transfer. That slave ran without NSS, and all 12 fall within 190 s around a re-enumeration of the PC's USB hub that carries the NUCLEO's ST-LINK.

These three runs used bit `0eeefc8d` (`bitstream.sha256`, `built_from.txt`; PADS bit 17, the chip's SCK and CS out on J55) and G474 firmwares written for them, with predictions and judges committed and time-stamped before the runs ([fpga/zcu104_demo/g474_spi_slave](../../fpga/zcu104_demo/g474_spi_slave/README.md); the binaries, judges and predictions as run are those files and are not copied). Run by the director's session.

## B1: the level of the released SCK (16:00:23 to 16:00:54 KST)

`b1/run1/vcp.txt`: `g474_spi_probe.bin` read PA5 (SCK) and PA4 (CS) with the G474's ADC in three states of the chip, three times each: driven after the image ran (D), released by stop and soft reset (R), PADS bit 17 off (O).

| State | PA5 (SCK) | PA4 (CS) |
|---|---|---|
| R, released | 2,505 mV (ADC 3,109 of 4,095) | 3,300 mV |
| O, PADS off | 2,505 mV | 3,300 mV |
| D, driven (second time) | 3,300 mV | 3,300 mV |

- `b1/run1/vdda_note.txt`: with VDDA 3.279 V from VREFINT the released SCK is 2.489 V, 0.76 of VDD. The first D was loaded without the image data and drove SCK low; R and O do not depend on it.
- Against the prediction (`predictions_spi24h_b1b2_20261123.md`): 2.6 V or more would have contradicted a released SCK near the input threshold, 1.0 to 2.3 V would have fitted it. 2.49 V lies between: B1 neither supports nor contradicts that premise, and is not used below as evidence for a cause.

## B2: the edges counted by a slave without NSS (16:01:20 to 16:31:40 KST)

`g474_spi_count.bin` (slave without NSS, as in the 24-hour run, counting the SCK falls between transfers); the board ran `su_spi_weekend.py` (the map, then LONG at 12.5 MHz, SMP 1, 50 ms between transfers).

- `b2/judge.txt`: the frozen `judge_count.py` prints `COUNT_JUDGE H1_CONTRADICTED`, and the verdict stays as printed.
- `b2/NOTE_judge_scope.txt` (the director's reading, not a change of the judge): the G474 printed 33,377 transfers, 33,376 right; the one other, the first after the firmware started (16:01:27), had one extra SCK fall before it and its bytes delayed by one bit. The board's LONG phase read 33,137 of 33,137 right; the one event lies in the map phase before it (`b2/board_b2.log`: `MAP d4 smp0 run 0 ... DIFF`, the expected bytes shifted by one bit, k = 1). The judge compares the G474's extra edges with the board's LONG_BAD only, so it counts the map event as unmatched; matched against the map and LONG together, the two sides are equal ([1] and [1]).
- So one extra SCK fall between transfers shifted one whole transfer by exactly one bit on both sides: the shape of the 24-hour errors.

## B4: the same with the G474's hardware NSS (16:32:51 to 17:03:11 KST)

`g474_spi_nss_count.bin`: the same counter with PA4 as SPI1_NSS, so the slave shifts only while the chip's CS is low.

- `b4/judge.txt`: the frozen `judge_nss.py` prints `NSS_JUDGE AGREES`: 33,351 G474 lines (the board's map 240 and LONG 33,111 transfers), wrong 0; one line with an extra SCK fall (extra 1), the first transfer, as in B2, and its bytes right. The board's LONG read 33,111 of 33,111 right.
- The same kind of event as B2's was ignored by the slave with NSS.

## What this shows, and what not

An extra SCK edge between transfers, on the line the chip releases (2.49 V there), was counted as a clock by the G474 slave without NSS and shifted that whole transfer by one bit; with NSS the same event was ignored and the bytes were right; in both runs every other transfer, sent and received, was right. That is the shape of the 12 wrong transfers of the 24-hour run.
Not shown: that the 24-hour errors had this cause (the samples are two 30-minute runs with one event each, at the first transfer after the G474's firmware started, not during a USB re-enumeration), how often such an edge comes, or where it comes from.

The judges reproduce `b2/judge.txt` and `b4/judge.txt` on these logs (unpack `vcp_b2.txt.xz`, MD5 of the text `3b66434f`, and `vcp_b4.txt.xz`, `f3600e6a`). `logs/drand_at_start.json` in each folder is the drand beacon read when the run started. `b1/logs/g474_flash_before_b1.bin.xz`: the G474's flash before B1 (MD5 of the image `597cf565`).
