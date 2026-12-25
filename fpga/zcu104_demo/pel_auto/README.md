# The chip finds the host's sampling window itself (K3, prepared 2026-11-23)

In [G6](../pel_sweep/README.md) the PC chose each launch offset and loaded the chip's firmware again for it; the chip only launched where it was told.
Here the chip chooses: in a device's place it changes its own launch offset from one read to the next, learns from the host's ordinary write-back which offsets the host read right, and settles on the middle of the passing run.
The host does nothing a SPI register driver does not do anyway: it reads four bytes and writes the same four bytes back; it does not judge them and does not know the offset.

Status: run on the board on 2026-11-23 13:58 KST, `AUTO_JUDGE AGREES` ([Results](#results-2026-11-23-auto_judge-agrees)); the prediction, the firmware and the judgement tool were frozen and time-stamped before it.

## Set-up (as G6)

- Bit `0eeefc8d` (built from `e28ae09`, `src/` `333edc3a`, not changed for this) with PADS bit 18, and the wiring of the SPI device run: G474 PA7 MOSI to P0, PA6 MISO from P1, PA5 SCK to P2, PA4 CS to P3.
- Chip firmware [`spi_device_pel_auto.pe`](spi_device_pel_auto.pe) (196 words; board image by `asm_pel_auto.py`, `images_pel_auto.json`): the SPI device of `../pel_sweep/spi_device_pel_g474.pe` (command 0x80 reads, 0x00 writes, mode 0, bit 7 of each byte at the SCK fall, bits 6..0 by the launcher) with the offset chosen by the chip:
  - **sweep**: read k (k = 0 to 31) sends `A5 5A C3 3C` launched at the predicted SCK fall + (k - 16) x 4 clocks, so -64 to +60 clocks; the next write is compared with those bytes and sets bit k of a 32-bit bitmap when it is equal; only a write moves k on;
  - **choice**: after the 32nd write, N = the middle of the longest run of passing k (the first on a tie), start + (length - 1) / 2;
  - **result**: every later read sends the bitmap (little-endian, byte 0 holds k 0 to 7) and N, launched at the offset of N, so reading them right is itself a read through the chosen offset;
  - **restart**: CS high for 491 us or more (3 timer periods of 4095 ticks) clears the state, so each host command begins a new search; the gaps inside a command must be shorter.
- G474 firmware [`../g474_spi_master/main_autooff.c`](../g474_spi_master/main_autooff.c) (`g474_spi_autooff.bin`): SPI1 master, mode 0, PA4 GPIO CS; on `6` (1.125 MHz) or `7` (562.5 kHz) a lock read, about 2 ms, 32 rounds of a 5-byte read and a 5-byte write of the same four bytes (about 100 us of CS high after each), then the 6-byte result read; it prints every round and the result. `F` and two digits change one bit of that round's write-back in the next command (the control); `R` makes the next command read the result 1000 more times, about 100 us apart, right after the first, and print how many differ.

## Prediction (to be committed and stamped before the board run)

`run_sim.sh <out>` runs [`test_pel_auto.py`](test_pel_auto.py): the chip RTL with this firmware against the G474 model of G6 (MISO read 5 ns before the SCK rise, SCK not locked to the chip clock) driven as `main_autooff.c` drives it. Three tests:

| Test | SCK | Chip's bitmap (k = 0 first) | Passing offsets | N chosen |
|---|---|---|---|---|
| `test_pel_auto_br6` | 1.125 MHz (BR 6) | `00000000000111111111110000000000` | -20 to +20 clocks (k 11 to 21) | 16 (off 0) |
| `test_pel_auto_br7` | 562.5 kHz (BR 7) | `00000111111111111111111111100000` | -44 to +40 clocks (k 5 to 26) | 15 (off -4) |
| `test_pel_auto_br6_flip` | 1.125 MHz, round 16 written back with one bit changed | `00000000000111110111110000000000` | the same, less k 16 | 13 (the first of two runs of 5) |

In each test the chip's bitmap equals what the host read (bit k is set exactly when read k came back `A5 5A C3 3C`), a second command gives the same bitmap and N (the restart works), and 20 more result reads equal the first.
The windows are those of the G6 board run on the 4-clock grid (BR 6 passed -22 to +20, BR 7 -44 to +40, [G6 results](../pel_sweep/README.md#results-2026-11-23-first-run-differs-second-run-agrees)): the window at BR 7 is about twice as wide as at BR 6, as the half period is.

[`prediction_k3_20261123.json`](prediction_k3_20261123.json) holds, per BR, the passing run (k 11 to 21 and 5 to 26) and N (16 and 15), each within one cell (4 clocks).
The simulation's lines are in [`prediction_sim_k3_20261123.txt`](prediction_sim_k3_20261123.txt) (every round's read, the bitmap, the result, `TESTS=3 PASS=3`), and the same runs as the G474 would print them in [`vcp_sim_k3_20261123.txt`](vcp_sim_k3_20261123.txt).
These files and the firmware were committed in `8f8a851` and their SHA-256 sent to two OpenTimestamps calendars on 2026-11-23 13:41 KST, before any board run (`*.ots`, made by `../pel_sweep/ots_stamp.py`; pending until Bitcoin confirms them, then `ots upgrade` and `ots verify <file>.ots` show the block time):

| File | SHA-256 |
|---|---|
| `prediction_k3_20261123.json` | `6394664f7ada4a87553cf12fa429f4b9312052e0fd79daec14333281ed1c8dce` |
| `prediction_sim_k3_20261123.txt` | `0a54b07fcbe1843b471e90bebea2d50a62ba2c70ccb3f5cae47abc95ed0510dc` |
| `vcp_sim_k3_20261123.txt` | `d0db9f43416295a67ed6af90d08748aace3fd73d9837b3a71b279d4116225f92` |
| `spi_device_pel_auto.pe` | `9b5d5a42509a424976b056d52004ded2a14827c3ff0d6842ca47a1c5b9733c81` |
| `images_pel_auto.json` | `b4f798f4a82dec68be83959f4bfab66400755cf20fb0242fc08ec2fca88d7fe0` |
| `judge_auto.py` (as of `dd0e164`, stamped 13:51 KST; the stamp of 13:47 was of `2e1b5e0`, `5d3f3fd5...`, before arguments in the wrong place were refused) | `a6aaa0a5d9a96f853656371b86a2292ffaaa16608d99da6015d0645711a2f258` |

## Judgement

`python3 judge_auto.py <G474 log>` reads only what the G474 printed, and needs nothing from the chip but its result read. Per command it requires:

1. every write-back to be the four bytes read (with the one bit of a FLIP round changed);
2. the chip's bitmap to be the host's truth, round by round;
3. N to be the middle of the bitmap's longest run;
4. without FLIP, the run's ends and N within the prediction's tolerance; with FLIP, the flipped round read right and marked failed by the chip;
5. the repeated result reads of a command armed by `R` (its `AUTO BR<b> REPEAT n=1000` line, of the same BR as the result before it) to differ 0 times from its result;

and over the whole log, for every BR with a command, at least one such line with n of 1000 or more (`--min-repeat`, default 1000), so a log without the `R` commands does not pass.

It prints `AUTO_JUDGE AGREES` or `DIFFERS`. On the simulation's log (`vcp_sim_k3_20261123.txt`, 20 repeats per BR) it agrees with `--min-repeat 20` and differs with the default 1000; it differs on a copy with one byte of read 16 of the first BR 6 command changed (round 16 then reads wrong while the chip marked it right, and its write-back is not what was read), on a copy without the `FLIP round 16 armed` line (the changed write-back is then not explained, and the run splits), on a copy without the REPEAT lines, on one whose first REPEAT line says `diff=2`, and on one whose BR 6 REPEAT line is labelled BR 7. The checks of the REPEAT lines were added on 2026-11-23 after `9b1fdaf`, before the board run (the G474 firmware's own review of the judge), and `judge_auto.py` is stamped as well.

## Results (2026-11-23): `AUTO_JUDGE AGREES`

The record, the judge's output and the wiring checks are in [evidence/board_k3_pel_auto_0eeefc8d_20261123](../../../evidence/board_k3_pel_auto_0eeefc8d_20261123). The director's session ran `6`, `7`, `F16` `6`, `R` `6`, `R` `7` with the files frozen at `f93521a`; the judge is the stamped `judge_auto.py` (`a6aaa0a5`), with its default of 1000 repeats.

| Command | Chip's bitmap (k = 0 first) | Passing offsets | N chosen | Predicted |
|---|---|---|---|---|
| `6` | `00000000000111111111110000000000` | -20 to +20 clocks | 16 (off 0) | k 11 to 21, N 16 |
| `7` | `00000111111111111111111111100000` | -44 to +40 clocks | 15 (off -4) | k 5 to 26, N 15 |
| `F16` `6` | `00000000000111110111110000000000` | as `6`, less k 16 | 13 | round 16 marked failed |
| `R` `6`, `R` `7` | as `6` and `7` | | 16, 15 | 1000 result reads each, 0 different |

In every command the chip's bitmap equals what the G474 read, round by round, and both windows equal those of the G6 second run on the 4-clock grid.
Before the run, a first wiring check had the G474's D11 and D12 the other way round (every first byte `80`); it is kept in the evidence, not judged.

So the RTL of `333edc3a`, against a plain SPI host (the vendor's SPI peripheral running our firmware, which only reads and writes back), found the passing range of its own launch offset and chose its middle by itself, at both rates where the simulation had put them.
Not shown in K3: a step finer than 4 clocks chosen by the chip (G6 has one-clock steps chosen by the PC; K3b below adds them), another host, another rate.

## K3b: the ends to one clock (prepared 2026-11-23)

K3 chose on a 4-clock grid; one-clock steps came only from G6, where the PC chose the offset.
[`spi_device_pel_auto2.pe`](spi_device_pel_auto2.pe) (274 words, `asm_pel_auto2.py`, `images_pel_auto2.json`) keeps K3 (frozen above) as its first stage and adds a second one, in the same run:

- rounds 0 to 31: the 4-clock grid of K3, (k - 16) x 4 clocks; after the 32nd write the chip takes the longest passing run lo_k..hi_k;
- rounds 32 to 39 cross the lower end one clock at a time, from the failing cell below it, (lo_k - 16) x 4 - 4, upwards; rounds 40 to 47 cross the upper end from three clocks inside it, (hi_k - 16) x 4 - 3, outwards;
- lo = the lowest offset of the passing rounds counted down from round 39, hi = the highest counted up from round 40, and the chosen offset is (lo + hi) / 2 rounded down;
- the result read (10 bytes: 00, the 48-bit bitmap, lo, hi, offset; signed) is launched at that offset; CS high for 491 us restarts, as in K3.

The host is [`../g474_spi_master/main_autooff2.c`](../g474_spi_master/main_autooff2.c) (`g474_spi_autooff2.bin`): K3's firmware with 48 rounds, the 10-byte result and `AUTO2` lines; `F` takes rounds 00 to 47.

Prediction ([`test_pel_auto2.py`](test_pel_auto2.py), `run_sim2.sh`, the G474 model of G6; `TESTS=3 PASS=3`):

| SCK | Coarse run | lo | hi | Offset chosen | G6 board window |
|---|---|---|---|---|---|
| 1.125 MHz (BR 6) | k 11 to 21 | -22 | +21 | -1 | -22 to +20 (every clock) |
| 562.5 kHz (BR 7) | k 5 to 26 | -44 | +43 | -1 | -44 to +40 (every 4 clocks; +44 failed) |

With round 37 written back with one bit changed (the control), the chip marks it failed and lo moves to -18, the next round up.
In each test the chip's 48 verdicts equal what the host read, the result is what the rule gives from them, a second command gives the same result and 20 more result reads equal the first.
[`prediction_k3b_20261123.json`](prediction_k3b_20261123.json) holds, per BR, the coarse run (within one cell) and lo, hi and the offset (each within one clock); the simulation's lines are in [`prediction_sim_k3b_20261123.txt`](prediction_sim_k3b_20261123.txt) and, as the G474 would print them, [`vcp_sim_k3b_20261123.txt`](vcp_sim_k3b_20261123.txt).

Judgement: `python3 judge_auto2.py <G474 log>` checks per command the write-backs, the chip's 48 verdicts against what the host read, lo, hi and the offset against the rule applied to those verdicts, the prediction (without FLIP) or the caught FLIP round, and the REPEAT lines (n >= 1000 per BR, diff 0); it prints the G6 window beside each result, not judged.
On the simulation's log it agrees with `--min-repeat 20` and differs with the default; it differs on copies with one byte of fine read 35 changed, with lo of the result changed, and without the `FLIP round 37 armed` line, and refuses an option after the file name.

These files were committed in `c8ceb61` (the G474 firmware in `92cec7c`) and their SHA-256 sent to two OpenTimestamps calendars on 2026-11-23 14:26 KST, before any K3b board run (`*.ots`):

| File | SHA-256 |
|---|---|
| `prediction_k3b_20261123.json` | `9f023bcf01c0aa927a573e21ffb01265cceeb8b2d08f71004885b6459d04a3d1` |
| `prediction_sim_k3b_20261123.txt` | `99e91b5a05b4b4c966f47253faab60301e433122fffe695c0d16986561589704` |
| `vcp_sim_k3b_20261123.txt` | `f7c5c865a077ebeff5df694031f6a17c8e421951f65626f754eb8d889ce4110a` |
| `spi_device_pel_auto2.pe` | `6f733074d54ceb5ee7eeffdef2029a715e36cc364bdddbe771f95136358b0c25` |
| `images_pel_auto2.json` | `fd7b79cc6a92e1cb0c773e307977e62f22462bcb8cbf76c7a4b0791d56267d7a` |
| `judge_auto2.py` | `8e95ed0a1451b514fc0eb7f41df6d0736c6fa1e3b2aaa0f00625987e52148a02` |
| `../g474_spi_master/g474_spi_autooff2.bin` | `06f51c29b3b08011c108f3f4fcec9da5efe91f4392831c97038a9cd5610eff3b` |

### K3b results (2026-11-23): `AUTO2_JUDGE AGREES`

The record and the judge's output are in [evidence/board_k3b_pel_auto2_0eeefc8d_20261123](../../../evidence/board_k3b_pel_auto2_0eeefc8d_20261123). The director's session ran `6`, `7`, `F37` `6`, `R` `6`, `R` `7` at 14:30 KST, in the K3 wiring, with the files frozen and stamped at `b94e9d0`; the judge is the stamped `judge_auto2.py` (`8e95ed0a`), with its default of 1000 repeats.

| Command | Coarse run | lo | hi | Offset chosen | Predicted | G6 (the PC choosing) |
|---|---|---|---|---|---|---|
| `6` | k 11 to 21 | -22 | +20 | -1 | -22, +21, -1 (+-1) | -22 to +20, every clock |
| `7` | k 5 to 26 | -44 | +43 | -1 | -44, +43, -1 (+-1) | -44 to +40, every 4 clocks (+44 failed) |
| `F37` `6` | k 11 to 21 | -18 | +20 | +1 | round 37 marked failed | |
| `R` `6`, `R` `7` | | | | | 1000 result reads each, 0 different | |

In every command the chip's 48 verdicts equal what the G474 read, and lo, hi and the offset are what the rule gives from them.
The cells just outside the ends read mixed bytes (-23 `ad 12 83 7c`, +21 `e7 18 c3 3c`), as in G6 (-23 mixed, +21 right in 2 of 10).

So the RTL of `333edc3a`, against a plain SPI host (the vendor's SPI peripheral running our firmware, which only reads and writes back), found both ends of its launch window to one clock (20 ns) itself, and at 1.125 MHz they equal, to the clock, the ends of the PC's one-clock sweep on the same bit and host.
Each fine offset was read once. Not shown: another host or rate, or a step below one clock.

## Files

| File | What |
|---|---|
| `spi_device_pel_auto.pe` | chip firmware |
| `asm_pel_auto.py`, `images_pel_auto.json` | its board image |
| `test_pel_auto.py`, `run_sim.sh` | the prediction simulation |
| `prediction_k3_20261123.json`, `prediction_sim_k3_20261123.txt`, `vcp_sim_k3_20261123.txt` | the prediction and the simulation it comes from |
| `judge_auto.py` | the judgement, from the G474 log alone |
| `spi_device_pel_auto2.pe`, `asm_pel_auto2.py`, `images_pel_auto2.json` | K3b chip firmware and its board image |
| `test_pel_auto2.py`, `run_sim2.sh`, `prediction_k3b_20261123.json`, `prediction_sim_k3b_20261123.txt`, `vcp_sim_k3b_20261123.txt` | the K3b prediction and its simulation |
| `judge_auto2.py` | the K3b judgement |
| `*.ots` | the OpenTimestamps stamps of the prediction and the firmware |
