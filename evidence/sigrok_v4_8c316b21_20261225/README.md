# Third-party decode with sigrok on the submitted RTL (2026-12-25)

The 22 cases of `tools/sigrok_judge.py`, its broken-waveform controls and the board capture of bit 1110e, run again on the tree of the submitted design: commit `6974dfd6` (src `8c316b21`, test `74556632`, firmware `956d066c`; the same src, firmware and macro as `e2efae78`, the commit of the final regression, whose `test/` starts the clock of the bench in another way). The earlier results ([docs/revisions.md](../../docs/revisions.md)) were of commit `f79efff` (2026-11-11).

**Verdict: AGREES, as registered.** 21 of the 22 cases agree byte for byte (or frame for frame) with what our own models judged, with no error reported by sigrok on their lines; WS2812B does not, by the decoder's 50 % duty rule, as predicted. The board capture of bit 1110e: 5 of 5. Broken waveforms: 5 of 5 flagged, none of the clean ones; the CAN row is information (the decoder has no CRC check), as on 2026-11-11. Every cocotb test passed in the run that produced its waveform. The table is `report.txt`.

## Registration

`registration/PREREG_sigrok_v4.md` (the commit, the cases, the versions and SHA-256 of the tools and decoders, the rule of 2026-11-11, the controls, the prediction), with `SHA256SUMS_prereg.txt` and its OpenTimestamps proof `SHA256SUMS_prereg.txt.ots`, made before the first run (2026-12-25 03:27). The hash list names the package list by its path in the work folder, `deb/SHA256SUMS_deb.txt`; here it is `registration/SHA256SUMS_deb.txt`, with the same SHA-256. `SHA256SUMS_deb.txt` lists the Ubuntu packages, the same SHA-256 as in [docs/sigrok.md](../../docs/sigrok.md) for sigrok-cli 0.7.2, libsigrok 0.5.2 and libsigrokdecode 0.5.3.

## How it ran

On the machine linux-mini (Ubuntu 22.04.5), Icarus Verilog 11.0 and cocotb 2.0.1, four copies of the tree (`git archive` of the commit), one case at a time per copy on cores 20 to 23, the packages unpacked without root (`runs/versions.txt`, `runs/run_sigrok_v4.sh`). Between 2026-12-25 04:06 and 08:01.

Two stops, neither a decode result; the rule was not changed:

- Group d stopped at 06:04 at its fourth case (`eeprom`): the copies of the tree lacked `spec/`, which `test/test_i2c.py` reads (`FileNotFoundError`, `runs/run_d.log`). The folders the tests read outside `test/` were counted with grep, the missing ones (`spec`, `fpga`, `host`, `docs`) were added to all four copies from the same commit, and the nine cases not yet run started again (`runs/run_sigrok_v4_d2.sh`, `runs/run_d2.log`). The three finished cases (`midi`, `onewire`, `ps2`) are kept from the first run.
- Group a finished its cases and the board capture, then stopped at the controls (07:28): they read the waveforms of the `uart`, `modbus`, `usb` and `can` cases from the same work folder, and those cases ran in other groups. Their waveforms were gathered into one folder and the board capture and the controls were run from them, without running the simulations again (`runs/run_sigrok_v4_ctl.sh`, `runs/run_ctl.log`).

## Files

- `cases/<case>/`: the edge log (`edges.log`), the cocotb log (`sim.log`) and `results.xml` of each case; `mdio` also holds the FST dump it is decoded from.
- `runs/`: every run log as written (the two stops included), the run scripts and the times each core was found free.
- `report.txt`: the judge's tables, gathered from the run logs in case order.

The logs were written on the machine that ran them and name its folders; they are kept as written.

Not in this run: the int1 board capture of 2026-11-11 (not in the repository), and the drawn protocols seatalk1, psx_pad, tm1638 and ds1302, whose sigrok checks are in [docs/flexibility.md](../../docs/flexibility.md) (on the RTL of their rounds; this tool has no case for them).
