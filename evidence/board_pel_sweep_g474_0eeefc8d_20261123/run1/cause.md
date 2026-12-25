# G6 first board run: result and cause

## Result (as registered)

`SWEEP_JUDGE DIFFERS` (`logs/judge.txt`, from `run/sweep.tsv` by `fpga/zcu104_demo/pel_sweep/judge_sweep.py`).

- **Passing offsets:** none of the 88 offsets passed. BR 6 ran from -30 to +30 and BR 7 from -52 to +52, with 10 reads each; 0 of 10 reads passed at every offset.
- **What every read returned:** `00 ff 00 ff` followed by a last byte.
  - The first four bytes carry only bit 7 of each register (A5, 5A, C3, 3C), which is the bit the firmware places with `shout`.
  - The last byte changed with the offset (`38`, `1c`, `0e`, a few others).
- **Where the last byte changed:** at the offsets the prediction gives for the window ends.
  - BR 6: from `38` to `1c` between -23 and -22, and from `1c` to `0e` between +21 and +22.
  - BR 7: from `38` to `1c` between -48 and -44, and from `1c` to `0e` between +40 and +44.

The prediction (`prediction_20261123.json`, stamped 2026-11-23 00:39 KST) is not changed by anything below.

## Cause

The cause is the host set-up, not the chip.

1. The G474 firmware of this run (`logs/g474_spi_sweep_run1.bin`, MD5 `3f2cb75a`; `main_sweep.c` before the second run) reset SPI1 and turned SPE on at the start of every transfer, and turned SPE off at its end.
2. With SPE off, SCK is not driven. The FPGA pad pull-up on J55 pad 7 (`fpga/zcu104_demo/xdc/zcu104_demo.xdc`, `PULLUP` on `j55_io[7]`) then took SCK high.
3. In the ILA capture (`ila/ila_pel6_gui.csv.xz`), SCK is high at sample 0 and falls at sample 425, together with MOSI, when SPE goes on.
   - That is 575 clocks before CS falls (sample 1000).
   - It is about 1,200 clocks before the first real SCK fall (sample 1629).
4. The launcher's reference edge is the SCK fall, and in `src/pe_pel.v` the 2 ms pause after the lock read is one long interval (`e_gap`), so the period and the lock are kept.
5. The extra fall is then followed by a second interval that does not match the period (about 1,200 clocks).
   - Two inconsistent intervals in a row are a new clock to the launcher (`e_reinit`).
   - It drops the lock and needs 32 consistent updates again, so it is locked only from about the 34th of the read's 40 SCK falls.
6. Before that, each `plaunchr` of bits 6..0 is refused (no lock), and MISO keeps the bit 7 of the byte. In the last byte the launches are made, at the predicted fall plus the offset, which is why the last byte, and only it, moves at the predicted window ends.

The prediction bench (`fpga/zcu104_demo/pel_sweep/test_pel_sweep_g474.py`, `xfer`) kept SCK driven low between transfers, so it had no extra fall.

## Replay of the board capture on the RTL

`fpga/zcu104_demo/pel_sweep/test_g6_replay.py` applies the ILA samples of pad SCK (bit 7), MOSI (bit 2) and CS (bit 4) to the chip RTL (`src/` `333edc3a`), one sample per clock. It uses firmware `spi_device_pel_g474.pe` at offset 0 and reads MISO as the G474 does, one sample before each SCK rise. The lines are in `sim/`.

| Case | Stimulus | MISO read |
|---|---|---|
| fresh (`sim/replay_fresh.txt`) | the capture once, after the load | `00 ff 00 ff 1c`. The chip's MISO changes at 1945 2301 2655 3011 3138 3272 3365 3405; the board's at 1946 2300 2656 3010 3138 3271 3366 3405 (within one clock). |
| board (`sim/replay_board.txt`) | the capture, 100,000 clocks at its last levels (SCK high, CS high), the capture again | second read `00 ff 00 ff 1c`. The two changes before CS (470, 578) appear too, as in the board capture, so the capture is of a judged read. |
| low (`sim/replay_low.txt`) | as board, with SCK held low outside the 40 pulses | second read `00 a5 5a c3 3c` |

On the board's own pin waveform the RTL gives the board's bytes. With SCK held low between the transfers, the same RTL gives the registers. The second run (`fpga/zcu104_demo/pel_sweep/registration_run2_20261123.md`) changes only where the G474 firmware switches SPE.

## Statement for the documents

The board result differs from the prediction: every read returned 00 ff 00 ff with only the last byte launched. The cause is the host set-up, not the chip: the G474 firmware turned SPE off after each transfer, so SCK floated and the FPGA pad pull-up took it high; switching SPE on for the next transfer gave an extra SCK fall about 1,200 clocks before the first real one. After the 2 ms pause that is a second long interval in a row, which the launcher treats as a new clock (src/pe_pel.v, e_reinit), so it locked again only at about the 34th SCK fall of the read. The ILA capture replayed sample by sample on the RTL gives the same bytes (00 ff 00 ff 1c, MISO changes within one clock of the board's), and the same stimulus with SCK held low between the pulses gives 00 a5 5a c3 3c. The prediction bench kept SCK driven low between transfers and so did not model this.
