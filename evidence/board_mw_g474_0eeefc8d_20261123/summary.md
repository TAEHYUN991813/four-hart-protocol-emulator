# Microwire: a 93LC46B emulated against the STM32G474's SPI1 master, `MW_JUDGE AGREES` (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 18, in the K3 wiring. Run by the director's session, 17:53:45 to 17:53:47 KST (`logs/run_time.txt`). The chip ran `firmware/eeprom93.pe` with only its pin defines changed (64 words filled as word n = (n << 8) | (FFh - n), programming time 100 us); the G474 (`g474_mw.bin`, flashed and verified, `logs/flash_mw.log`; its flash before: `logs/g474_flash_before_mw.bin.xz`, MD5 of the image `508e344f`) was the SPI1 master at 562.5 kHz, with CS active high, the start bit and the dummy 0 as the 93LC46B data sheet gives them. Firmware, sequence, images, prediction and judge are those of [fpga/zcu104_demo/g474_mw](../../fpga/zcu104_demo/g474_mw/README.md) (sub3's `7f880b0`, this branch `8250232`); they are not copied. The SHA-256 of the G474 binary, the prediction and the judge (with those of the other two G474 bundles of the same hour) were listed in `stamp/ots_inject_mw_jtag_20261123.sha256` and that list sent to the OpenTimestamps calendars at 17:52:34 KST (`stamp/*.ots`, pending at commit); the listed files equal those of the repository.

## Result: `MW_JUDGE AGREES`

`judge.txt` is the frozen `judge_mw.py` on `run/mw.log`; it gives the same lines on this copy. All 14 steps equal the prediction byte for byte, and the data sheet values hold:

- READ of word 5 before any write: `05FA`, dummy bit 0;
- EWEN, WRITE 3 and 4, busy polling done; READ 3 and 4: `1234`, `A5C3`;
- ERASE 3, busy done; READ 3: `FFFF`;
- READ of four words from 62: `3EC1 3FC0 00FF 01FE`, the address wrapping from 63 to 0;
- after EWDS, a WRITE to 5 refused: READ 5 still `05FA`.

The busy polls ended after 1 poll each where the simulation took 8; the judge requires only that the poll ends.

## What this shows, and what not

The chip, running its existing Microwire EEPROM firmware, answered a vendor's SPI master driven as a Microwire master exactly as the time-stamped simulation predicted. The G474 runs our firmware; no real 93LC46B was involved.
