# The launcher's sweep against an STM32G474 as SPI host (G6, prepared 2026-11-23)

The claim of [overview section 8](../../../docs/overview.md#8-measuring-the-other-side), measured again with the RTL of `333edc3a`: from a device's place the chip learns the host's SCK and places each MISO edge at the predicted SCK fall plus an offset, before or after it, and stepping the offset finds both ends of the host's sampling window.
The board result in the overview is of an older RTL against Xilinx AXI Quad SPI under Linux; this folder repeats it with the submitted RTL against the SPI1 peripheral of an STM32G474.
What is the chip's own here is only those two points: the launcher that learns the host's clock and can reply before its edge, and measuring an unmodified third-party host's window from the device side.

## Set-up: no new bit, no rewiring

- Bit `0eeefc8d` (built from `e28ae09`, `src/` `333edc3a`) with PADS bit 18, and the wiring of the SPI device run ([su_spi_slave](../su_spi_slave/README.md)): G474 PA7 MOSI to P0, PA6 MISO from P1, PA5 SCK to P2, PA4 CS to P3.
- Chip firmware `spi_device_pel_g474.pe`: `firmware/spi_device_pel.pe` (the firmware of the 2026-11-05 run) with two changes only, the pins of this wiring and the offset read from data memory `0x00` (signed clocks) instead of the GPI pins; its board image is made by `asm_pel_sweep.py`.
- G474 firmware `../g474_spi_master/main_sweep.c` (`build_sweep.sh`, `g474_spi_sweep.bin`): SPI1 master, mode 0, PA4 GPIO CS; on `6` (SCK 144 MHz / 128 = 1.125 MHz) or `7` (562.5 kHz) one 5-byte read to lock the launcher, about 2 ms, then the judged read `80 00 00 00 00`, and one VCP line `SWEEP BR<b> MISO: ...`. The chip answers `00 A5 5A C3 3C`.
- Mode 0, not mode 3: the firmware waits for SCK levels and takes SCK low as idle.

**The host: the vendor's SPI peripheral, running our firmware.** The G474's SPI1 is the vendor's silicon peripheral: it shifts MOSI out and samples MISO at the SCK rise in hardware (RM0440). The firmware on the G474 is ours: it only writes the peripheral's documented registers (mode, prescaler) and moves bytes; it cannot move the peripheral's sampling point, so the window measured is the peripheral's. It is not an unmodified host in the sense of the 2026-11-05 run (AXI Quad SPI driven by a Linux driver we did not write), and that firmware was changed between the first and the second run (below). A firmware built on ST's own HAL would make the driver the vendor's as well; it is not needed for the claim and is not done.

## Prediction (committed before the board run)

`run_sim.sh` runs `test_pel_sweep_g474.py`: the chip RTL with this firmware against a model of the G474 master (MISO read 5 ns before the SCK rise, SCK not locked to the chip clock, bytes back to back, the same lock read and pause as on the board). The board must agree with [`prediction_20261123.json`](prediction_20261123.json); the simulation's lines are in [`prediction_sim_20261123.txt`](prediction_sim_20261123.txt).
Both files were committed in `a011a9c` and their SHA-256 sent to the OpenTimestamps calendars on 2026-11-23 00:39 KST, before the board run (`prediction_20261123.json.ots`, `prediction_sim_20261123.txt.ots`; the attestations are pending until Bitcoin confirms them, then `ots upgrade` and `ots verify <file>.ots` show the block time). The SHA-256 values: `7f9b643a4b4178bfaa0556f7b216182936ae0247d0540fe3e3f09aa03f649f3c` (json), `29cc9da6230a513298ba1ab6c8b3ecbb713518d85780981beb0ff9f9f38526c8` (simulation lines).

| SCK (BR) | offsets run | pass, predicted | below the window | above it |
|---|---|---|---|---|
| 1.125 MHz (6), half period 22.22 clocks | -30 to +30, every clock | -22 to +21 (each end within 1 clock) | bits 6..0 one place early | one place late (the edge offset mixed) |
| 562.5 kHz (7), half period 44.44 clocks | -52 to +52, every 4 clocks (the grid of 2026-11-05) | -44 to +40 (each end within one step) | early | late (+44 mixed) |

Why the ends sit there: the host reads MISO at each SCK rise, half a period before and after the SCK fall the launcher aims at. A MISO change launched at the fall plus `off` clocks reaches the pin `L` later (the launcher's prediction error and the pad register, under a clock); the host reads the right bit while `-H + t_hold < off x 20 ns + L < H - t_setup`, with `H` the half period. At 1.125 MHz `H` = 444.4 ns, so the window is about +-22 clocks; at 562.5 kHz about +-44. The board adds a few ns of wire and pad delay and the G474's own setup and hold, which this repository has no data sheet value for: they can move an end by one step, which is the tolerance.

## Board run (the director's session)

1. Load bit `0eeefc8d`; flash `../g474_spi_master/g474_spi_sweep.bin` (after a read of the flash); stop any other VCP reader.
2. Copy `pe_demo.py` (and its `pehost`), `pel_sweep_board.py` and `images_pel_sweep.json` to `~/pe_spis` on the ZCU104.
3. On the PC: `python3 drive_pel_sweep.py <out> 6 10 -30:30:1` and `python3 drive_pel_sweep.py <out> 7 10 -52:52:4` (10 reads per offset).
4. Judge: `python3 judge_sweep.py <out>/sweep.tsv` prints each offset's class, the window and `SWEEP_JUDGE AGREES` or `DIFFERS`. An offset passes when all its reads pass.
5. An ILA capture of one read at an offset near each end (MISO change against the SCK rise) is useful but not part of the judgement.

### Results (2026-11-23): first run DIFFERS, second run AGREES

The record, the judge lines and the flash logs of both runs are in [evidence/board_pel_sweep_g474_0eeefc8d_20261123](../../../evidence/board_pel_sweep_g474_0eeefc8d_20261123).

**First run, 08:37 to 08:47 KST: `SWEEP_JUDGE DIFFERS`.**
- **Passing offsets:** none of the 88 offsets passed; at every offset 0 of 10 reads passed.
- **What every read returned:** `00 ff 00 ff` and a last byte.
  - The first four bytes are only the bit 7 of each register, the bit `shout` places.
  - The last byte moved with the offset at the predicted window ends:
    - BR 6: `38` to `1c` between -23 and -22, and `1c` to `0e` between +21 and +22;
    - BR 7: `38` to `1c` between -48 and -44, and `1c` to `0e` between +40 and +44.
- **Cause:** the host set-up, not the chip ([cause.md](../../../evidence/board_pel_sweep_g474_0eeefc8d_20261123/run1/cause.md)).
  - The G474 firmware turned SPE off after each transfer, so SCK floated and the FPGA pad pull-up took it high.
  - Switching SPE on for the judged read gave an extra SCK fall about 1,200 clocks before the first real one. After the 2 ms pause that is a second long interval in a row, which the launcher treats as a new clock (`src/pe_pel.v`, `e_reinit`), so it locked again only at about the 34th SCK fall of the read.
  - `test_g6_replay.py` replays the run's ILA capture sample by sample on the RTL:
    - as captured, the replay gives the board's bytes, `00 ff 00 ff 1c`, with MISO changes within one clock of the board's;
    - with SCK held low between the pulses, it gives `00 a5 5a c3 3c`.
  - The prediction bench had kept SCK driven low between transfers, so it did not show this.

**Second run, 08:59 KST: `SWEEP_JUDGE AGREES`.**
- **Registration before the run:** [registration_run2_20261123.md](registration_run2_20261123.md), stamped at 08:58 KST together with the new G474 binary (`*.ots`).
  - The prediction files and the judgement are unchanged.
  - Only the host firmware changed: `main_sweep.c` now keeps SPI1 on, and so SCK driven low, from before the lock read to after the judged read (bin MD5 `4ebd17b8`).
- **BR 6:** pass from -22 to +20 clocks, 10 of 10 at each offset; predicted -22 (+-1) to +21 (+-1).
  - +21 passed 2 of 10 (the reads varied) and -23 was mixed.
  - Below -23 every read was early, above +21 late.
- **BR 7:** pass from -44 to +40, 10 of 10 at each offset; predicted -44 (+-4) to +40 (+-4).
  - +44 passed 0 of 10 (the reads varied).
  - -48 and -52 were early, +48 and +52 late.

So the submitted RTL (`src/` `333edc3a`, bit `0eeefc8d`), in a device's place, found both ends of the sampling window of an STM32G474's SPI1 peripheral at both rates, where the simulation committed before the run had put them.
The peripheral samples MISO in hardware; our G474 firmware only sets its registers and moves bytes.

Times (KST, this PC's clock):

| Event | Time | Source |
|---|---|---|
| prediction and simulation lines committed | 00:37:05 | `a011a9c` |
| their SHA-256 sent to two OpenTimestamps calendars | 00:39 | `prediction_*.ots` (Bitcoin block 977072) |
| first run | 08:37 to 08:47 | `run1/run/sweep.tsv` |
| second run registered: `registration_run2_20261123.md` and the G474 binary sent to the calendars | 08:58 | `*.ots` (Bitcoin block 977129) |
| second run | 08:59:37 to 08:59:46 | `run2/run/sweep.tsv` |
| registration committed | 09:00:30 | `5b9c66d`, after the run |

So the second run's registration rests on the calendar submission at 08:58, not on its git commit, which came 44 s after the run; the Bitcoin blocks came later and bound the times from above only.
The first run's result stays as it was: it is the registered outcome for the first host firmware, and its cause is explained above, not removed.

## Files

| File | What |
|---|---|
| `spi_device_pel_g474.pe` | chip firmware |
| `asm_pel_sweep.py`, `images_pel_sweep.json` | its board image |
| `test_pel_sweep_g474.py`, `run_sim.sh` | the prediction simulation |
| `prediction_20261123.json`, `prediction_sim_20261123.txt` | the prediction |
| `pel_sweep_board.py`, `drive_pel_sweep.py` | board and PC sides of the run |
| `judge_sweep.py` | the judgement, from the record alone |
| `ots_stamp.py`, `*.ots` | the OpenTimestamps stamps of the prediction (the SHA-256 posted to two public calendars; no `ots` client needed to make them) |
| `registration_run2_20261123.md` | the registration of the second run, before it was made |
| `test_g6_replay.py` | the first run's ILA capture replayed on the RTL (cases fresh, board, low) |
