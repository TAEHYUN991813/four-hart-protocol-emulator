# Registration: the board self test of the v4 RTL (bring-up and the SRAM self test)

Written 2026-12-25 20:41:19 (KST), before any run of these two commands on a v4 bit.

## 1. Why

`docs/flexibility.md`, section 1, lists what the submitted RTL must have behind it. One item is "the board self test once with the submitted bit (bring-up and the SRAM self test)". It was run on the v1 bit `45bdd3f5` and on earlier ones. The v4 bits have run replays, an eight-hour soak and the timing searches, but neither the bring-up nor the SRAM self test. This run closes that item.

## 2. What runs

- Board: ZCU104. Bit `27f8cb46` (MD5 `27f8cb46d04fdf56971295d73a0d15ff`): the v4 RTL (`src/` tree `8c316b21`, `RTL_REV` `0x10`) in the demo wrapper that also ran the SPI, I2C and CAN tests with the hard controllers of the Zynq device. It is an FPGA emulation, not a chip.
- Three rounds after one load of the bit. Each round is `pe_demo.py mbist`, then `pe_demo.py bringup`.
- `mbist`: the chip's own SRAM self test on its five macros, March C- and March SS, five data backgrounds (`docs/mbist.md`): ten runs.
- `bringup`: the steps of `host/pehost/bringup.py`. The eight `uio` lines are modelled inside the FPGA (the wrapper's loop mode, pin layer 0), so no pin of a header is driven.

## 3. Prediction

- Every `mbist`: ten lines `PASS`, with 51,204 clocks (March C-) and 112,644 clocks (March SS) for a program memory of 1,024 words, 25,604 and 56,324 clocks for a memory of 512 words, and the result bytes that the judge computes from the macro, the algorithm and the clock count.
- Every `bringup`: `board` skipped (this pin layer has no board step), the other 15 steps `PASS`, revision `0x10`, and the summary line "bring-up: 15 PASS, 0 FAIL, 1 SKIP; 1 check(s) inside other steps skipped (lines not wired)", as on the v1 bit apart from the revision.
- Result: `SELFTEST_JUDGE PASS 3 of 3 rounds`.

## 4. Judgement

`judge_selftest.py` reads the six outputs. PASS needs all three rounds as predicted. Anything else is NOT_PASS and is reported as it is; a later run does not replace it.
Before the board is touched the judge is tried on the outputs of the v1 bit (`v1_transcript/`): it must refuse the v1 bring-up only for its revision `0x0d`, and must see each of seven changes put into those texts.

## 5. What stops the run

As in the earlier runs on this bit: another user of the board, a file that differs from the table below, the pin check before the load, a 3.3 V current above 1,100 mA twice in a row, a reboot of the board. A run that stops before the first command of round 1 gives no result and may be started again; its folder is kept.

## 6. What it does not show

Nothing about silicon. The pads and the wires outside the FPGA are not exercised. The SRAMs are block RAMs of the FPGA behind the same collars, so the self test here checks the test logic and the host commands, not SRAM cells of the chip.

## 7. Files (SHA-256)

| File | What | SHA-256 |
|---|---|---|
| `run_selftest.sh` | the runner | `ca38cd04118b7b897be07b0dc57702ab5732dc7997ea31aed502d887c05f7d82` |
| `judge_selftest.py` | the judge | `5527e01f4dc00238d071ad4dc661daed1f089f1242a6c585680724d0cb76b56a` |
| `ps_common.sh` | the common board sequence (load, pin check, current, reboot check, clean-up), as in the SPI, I2C and CAN runs on this bit | `c8c1b9fc2505bb77a0614d7d7d7d137035c4f98cd37aeb0eaf98953f847e55c0` |
| `zcu104_demo_strip.bit` | the bit, MD5 27f8cb46 | `8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17` |
| `zcu104_demo.ltx` | its probe file (not used here) | `a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c` |
| `pe_demo.py` | the host program on the board: `mbist` and `bringup` | `0f16590ad40bc2bdd51c8f9696d89e78059fb3145dfddb1f89014a94bc3bd0d0` |
| `__init__.py` | `host/pehost/` | `db00983d6643dffe273d4aa852d7b8a8492947d551f2205003aea5d33fc55f5c` |
| `bringup.py` | `host/pehost/`: the bring-up steps | `39f04cfb47018a24f272887cfd24d1ba6ac7917fcab87081733ceafaa5409934` |
| `chip.py` | `host/pehost/` | `f67f002faa05746eaef89ddfe80560928ff36c75cf46571d1d591be25d65c614` |
| `images.py` | `host/pehost/` | `7409bcccdb7f21c254058e8280f0acaca38b56fa2777f92092c975a3195fea05` |
| `pins.py` | `host/pehost/` | `ead6fba53400b40f21876fe4f536f637be78fb4a9011ee6b25a27bf7a93d0059` |
