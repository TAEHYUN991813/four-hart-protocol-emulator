# Logs that a later run replaces

The logs in this folder are kept as they were written. A log listed here is superseded: it is
of an RTL or a property file that is no longer the one in the tree, or it ended in a failure
that a later commit removed. Cite the replacing log instead.

| Log | What it is | Superseded by |
|---|---|---|
| `por_20261114_143729` | `POR_ALL PASS` on branch `int6_tick` (the tick generators on int5f `f5f5660`), before the debug unit, the SRAM self test and the fixes of 2026-11-14 | `por_20261114_230257` |
| `por_20261114_183115` | run on merge `0346f7f`: `main.kind.log` FAILED (the TICK claim did not know the second clock of a debug step) and planted bug 17 no longer applied to `project.v`, so the run could only end in `POR_ALL FAIL` | `por_20261114_230257` (property fixed in commit A2, planted bug 17 re-targeted in commit A1 of branch `int6_rtl2`) |
| `iso_20261114_194454` | came in with merge `0346f7f`: `main.kind.log` and `main.bmc.log` FAILED | `iso_20261114_230257` (also compares the masks of hart 0's waiting `.h` write) |
| `usb_fs_20261111_163629` | `USB_ALL PASS` before the fine USB edges of part D2 (no property on `tsel`) | `usb_fs_20261114_230257` |
