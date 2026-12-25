# board_ps_spi_v2_27f8cb46_20261225

The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 `27f8cb46`, not a chip) runs the K3b self search firmware against a host inside the same device: the hard SPI controller of the Zynq UltraScale+ processing system (SPI0), driven by the vendor's bare-metal driver (embeddedsw `spips_v3_8`, unmodified) from a plain user program that reads and writes back what it read. The signals stay inside the programmable logic (EMIO). Stage 1: the host sweeps fixed offsets of the chip's reply and measures its own window. Stage 2: the chip finds lo, hi and offset itself; the registered judge compares the two.

## At a glance

- **`AUTO2_JUDGE AGREES`** (`run/judge_main.txt`, made again by this tool byte for byte: `rerun/judge_main.txt`).
- STAGE1 BR6 offsets 125 (-64..+60), window lo -22 hi +25, passing outside the window 0, files without 48 rounds 0
- STAGE1 BR7 offsets 125 (-64..+60), window lo -48 hi +50, passing outside the window 0, files without 48 rounds 0
- Stage 2 (the chip), from `run/03_logs/main.raw.txt` by the recount:
  - BR6          lo -23 hi +25 offset +1 coarse k 11..22 map 00000000000111111111111000000000 0111111111111000
  - BR6          against the host's window -22/+25 (+-1 clock): same
  - BR7          lo -49 hi +50 offset +0 coarse k 4..28 map 00001111111111111111111111111000 0001111111111100
  - BR7          against the host's window -48/+50 (+-1 clock): same
  - BR6 FLIP 37  lo -18 hi +25 offset +3 coarse k 11..22 map 00000000000111111111111000000000 0111101111111000
  - FLIP round 37 reads 0 in the chip's map (the host answered wrong on purpose there)
  - BR6          lo -23 hi +25 offset +1 coarse k 11..22 map 00000000000111111111111000000000 0111111111111000
  - BR6          against the host's window -22/+25 (+-1 clock): same
  - BR7          lo -48 hi +50 offset +1 coarse k 4..28 map 00001111111111111111111111111000 0000111111111100
  - BR7          against the host's window -48/+50 (+-1 clock): same
  - BR6 repeat reads 1000, different 0
  - BR7 repeat reads 1000, different 0
- `RECOUNT stage 2 against stage 1: AGREES`; controls: `C2 AUTO2_JUDGE DIFFERS (expected DIFFERS)`, `C3 WIRING FAIL 0/48 right, first bad round 0 read ff ff ff ff ff (expected WIRING FAIL)`.

## Run

- Runner standard output written 2026-12-25 08:09:52 to 2026-12-25 08:15:37 (file birth and last change); run folder made 2026-12-25 08:09:53.
- `SCK spi0_ref 62500000 Hz: BR6 = /64 = 976562 Hz (51.2 clk/bit), BR7 = /128 = 488281 Hz (102.4 clk/bit)`
- `WIRING PASS 48/48`
- `SCK_INTERVALS min 51 max 54 (information only)`
- `CLK start -> end of run: CLK_SAME | lines 197 197`
- Recount: CURRENT 3.3 V mA: [750] (5 samples 2026-12-25 08:09:54 to 2026-12-25 08:13:57)
- Recount: SCK falls 40 in the first CS-low window of the ILA capture; intervals (samples = clocks) min 51 max 54
- Recount: CLK start vs after run: file byte for byte the same; clock rows 197 197, rates same
- Recount: WIRING rounds 48, right 48/48
- Recount: C3 rounds 48, right 0/48, first bad round 0 read ff ff ff ff ff
- Recount: C2 against the G474 prediction (prediction_k3b_v4_stage1.json): 4 of 4 results outside -> DIFFERS
- Stage-1 file `run/prediction_ps.json` (by `make_prediction.py`, made again byte for byte): `PREDICTION BR6 lo -22 hi +25 offset +1 BR7 lo -48 hi +50 offset +1`
- Pin gate: `2026-12-25 08:10:00 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before ps_spi`
- Pin gate: `2026-12-25 08:14:30 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after ps_spi`

## Spread (information only, 50 searches per rate)

- SPREAD BR6 n=50 lo -23 x48 -22 x2
- SPREAD BR6 n=50 hi +25 x50
- SPREAD BR6 n=50 off +1 x50
- SPREAD BR7 n=50 lo -49 x26 -48 x24
- SPREAD BR7 n=50 hi +50 x42 +51 x8
- SPREAD BR7 n=50 off +0 x21 +1 x29

## History

1. The first registration (`registration/PREREG_ps_spi.md`, OpenTimestamps proof of 2026-12-25 07:19:27) used the Linux driver (spi-cadence, spidev) and a device-tree overlay. It never ran a measurement.
2. The director's addendum 1 (`registration/PREREG_ps_spi_ADD1.md`, proof of 2026-12-25 07:51:03) corrected the simulation numbers of the first registration (a doubled clock generator in the test bench).
3. The attempt under the first registration (`attempt_0751/`, last result line 2026-12-25 07:54:08) stopped before the test: the kernel refused the overlay (`request failed for node 35: -13`, `set divider failed for spi0_ref_div1, ret = -13`); the boot image's PMU firmware has no access entry for SPI0 (node 35). Last line: `PS_OVL dmesg [63918.660017] cdns-spi: probe of ff040000.spi failed with error -13`.
4. A development measurement before the stamp (`devmeas_0804/`, no window, no verdict): offset 0 only, 800 of 800 reads right. These reads are the same kind as the wiring check of the run, so that check had been seen before the stamp; the window (stage 1) and the chip's search (stage 2) had not.
5. Registration v2 (`registration/PREREG_ps_spi_v2.md`, proof of 2026-12-25 08:09:14): the vendor's bare-metal driver instead of Linux, no clock register written, the same order, judges and controls. Then this run.

## What this shows and what it does not (registration v2, section 10)

- Shown: against the hard SPI controller inside the same device and the vendor's driver (embeddedsw spips, unmodified), used by a plain user program, the window the chip found was the same as the window the host measured (`AUTO2_JUDGE AGREES`).
- Not shown: a Linux driver, an external device, board wiring, levels or rise times, silicon. The window positions are those of this host (the EMIO path). Registered limit: in simulation this self-search firmware returned every read one bit late at 29.9 clocks per bit; the two rates here (51.2 and 102.4 clocks) are longer.

## Files

- `registration/`: the first registration, the director's addendum 1 and registration v2, each with its OpenTimestamps proof, byte for byte. `registration_check.txt`: their sha256 lists against the files at build time (v2: every file the same).
- `run/`: the registered run folder (result lines, judges' outputs, stage-1 files and their raw text, main and spread raw text, logs, the ILA SCK capture as CSV; the Vivado `.ila` copy left out) and the runner's standard output. `rerun/`: the judges run again here.
- `recount/`: `evidence/board_ps_spi_v2_27f8cb46_20261225/tools/recount_ps_spi_v2.py` (reads only raw files, imports no judge) and its output.
- `attempt_0751/`, `devmeas_0804/`: the stopped attempt of the first registration and the development measurement, with their runner outputs.
- `tools/`: the files named in the three registrations, the runner, the board-side programs, the shim around the vendor driver and its build, the wrapper RTL, the bit gates (`evidence/board_ps_spi_v2_27f8cb46_20261225/tools/build/`), the K3b judges, prediction and chip images (`evidence/board_ps_spi_v2_27f8cb46_20261225/tools/k3b/`), this tool. `review/`: the review of the plan.
- Archives (`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, xz): `run/run_sweep.tar.xz` (251 files), `run/run_sweep6.tar.xz` (375 files), `run/run_sweep7.tar.xz` (375 files), `evidence/board_ps_spi_v2_27f8cb46_20261225/tools/sim/points_add1.tar.xz` (24 files), `attempt_0751/05_scripts.tar.xz` (24 files). Beside each, `<name>.tar.xz.sha256` lists its members; check with `tar xJf <name>.tar.xz && LC_ALL=C sha256sum -c <name>.tar.xz.sha256` in that folder. The recount reads the stage-1 files from the archives (`recount/recount_on_evidence_copy.txt`, the same output as on the run folder).
- `bitstream.sha256`: the bit (the bit itself is not copied). `original_files.sha256`: the hash of every original copied.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the ST-LINK serial as `<ST-LINK serial>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/` and in `run/05_scripts/PREREG_ps_spi_v2.md`, whose time stamp needs the original bytes; `redactions.tsv` gives the hash of each file before the change.
