# G6 second board run: registration (2026-11-23, before the run)

The first board run of this folder (2026-11-23 08:37 KST) gave `SWEEP_JUDGE DIFFERS`: every judged read returned `00 ff 00 ff` and a last byte that moved with the offset.
That result stays recorded as it is (README, Board run).
Its cause was in the host firmware, not in the chip: `g474_spi_sweep.bin` of the first run turned SPI1 off (SPE) after each transfer, so SCK floated between the lock read and the judged read and the FPGA pad pull-up took it high; switching SPE on for the judged read gave an extra SCK fall that made the launcher start learning again.

This file registers the second run before it is made.

## What is unchanged

- The prediction files are not changed:
  - `prediction_20261123.json`, SHA-256 `7f9b643a4b4178bfaa0556f7b216182936ae0247d0540fe3e3f09aa03f649f3c`;
  - `prediction_sim_20261123.txt`, SHA-256 `29cc9da6230a513298ba1ab6c8b3ecbb713518d85780981beb0ff9f9f38526c8`.

  Both were stamped on 2026-11-23 00:39 KST (`*.ots`).
- The judgement is the same as for the first run: `judge_sweep.py` on the run's `sweep.tsv`, an offset passes when all its 10 reads give `00 a5 5a c3 3c`, and the result is `SWEEP_JUDGE AGREES` only when each window end agrees with the prediction within the tolerance written in `prediction_20261123.json`.
- Everything else is the same as in the first run:
  - the bit `0eeefc8d`;
  - the chip firmware `spi_device_pel_g474.pe` and its image `images_pel_sweep.json`;
  - the board scripts;
  - the offsets: BR 6 from -30 to +30 every clock, BR 7 from -52 to +52 every 4 clocks;
  - the 10 reads per offset;
  - the wiring.

## What changes

Only where the host firmware switches SPE: `../g474_spi_master/main_sweep.c` now switches SPI1 on once per VCP command, before the lock read, keeps it on through the 2 ms pause and the judged read, and switches it off after the judged read.
SCK is therefore driven low between the two reads, as the prediction bench drives it.
The transfer itself, the SCK rates, the 2 ms pause and the bytes sent are as before.

| File | First run | Second run |
|---|---|---|
| `main_sweep.c` SHA-256 | `84714666f3f19e149f03b59ff9b4d4594543d3df4b0fa355e259342de82aeac1` | `56d987de6146b19baeb59f536f94701a545484b04b903eb281747d91abb9f8c7` |
| `g474_spi_sweep.bin` SHA-256 | `d4dd9c0298e272cff1a04b26b872a39e8ec1a9e1aa22690890230664b027b18c` (MD5 `3f2cb75a`) | `42d5d0e144bbafba1cf787922c108ff56e521c0c7a48b3135aea6cb11729b5a7` (MD5 `4ebd17b863c4e0d906f58d3ea9552fed`) |

The second-run binary is built by `../g474_spi_master/build_sweep.sh`, using the Vitis 2023.1 arm-none-eabi-gcc.

## Evidence that the change is the right one, before the run

`test_g6_replay.py` replays the first run's ILA capture sample by sample on the RTL:
- **As captured:** the replay returns the board's bytes, `00 ff 00 ff 1c`.
- **SCK held low between the pulses** (what the second-run firmware does): the replay returns `00 a5 5a c3 3c` at offset 0.

This shows the cause at offset 0 only; the window ends are what the second run measures.

## Stamps

This file and the second-run `g474_spi_sweep.bin` were sent to the OpenTimestamps calendars by `ots_stamp.py` before the run:
- `registration_run2_20261123.md.ots`
- `../g474_spi_master/g474_spi_sweep.bin.ots`
