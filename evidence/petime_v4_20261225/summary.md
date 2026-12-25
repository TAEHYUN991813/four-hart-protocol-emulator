# The static deadline check on the submitted firmware (2026-12-25)

`tools/petime.py` asks one question of a program: can a `twait` find its period over? This folder holds its answers for the 183 firmware files of the submitted tree (`firmware/*.pe` and `firmware/gen/*.pe`, git tree `956d066c`), each file run alone, in two settings. The same folders hold 16 more files that are copies made for tests, 15 with a planted error and one with a faster clock (`ds1302_tick10us.pe`); they were run too and are counted apart in `totals.txt`: 11 `PASS`, 5 `NO-DEADLINE`. The planted errors are errors of the protocol, not late programs, and this check does not see them.

| | Data memory unknown | Every setting 0 (`--data-default 0`) |
|---|---|---|
| `PASS` | 57 | 61 |
| `NO-DEADLINE` (no `twait` to check) | 43 | 43 |
| `VIOLATION` | 3 | 5 |
| `UNDECIDED` | 73 | 67 |
| not read: the tool stops | 7 | 7 |
| `twait` that harts can reach: always in time / all | 666 / 1086 | 707 / 1055 |

- **`UNDECIDED` is not a pass.** The tool found no path that is late by itself, and could not show that there is none.
- **The violations are the known ones** ([docs/petime.md](../../docs/petime.md#cases-from-the-shipped-firmware)): `cec.pe` and `dcc.pe` are false alarms, `usb_dev.pe` uses the late flag on purpose, and with every setting 0 `glitch.pe` and `can_dist.pe` have a period of 0, which their pages forbid.
- **Seven files are not read.** The tool stops with an `AssertionError` on a file that uses `.org`: `can_gen.pe`, `eth_pb.pe`, `pocsag.pe`, `rmii_pb.pe`, `spw_pb.pe`, `usb_fs_pb.pe` and `usb_fs_pb_reenum.pe`. This check says nothing about these seven. Three of them (`eth_pb.pe`, `rmii_pb.pe`, `usb_fs_pb.pe`) have no `twait`: the Protocol Block keeps their time. The tests of the other four read the late flag in simulation. The tool was not changed for this run, because its file belongs to the sources whose fingerprint ties the claims to one commit.

This run replaces no test: at run time the late flag of the chip has the last word.

| File | Content |
|---|---|
| `results.tsv` | the verdict of every file in both settings |
| `totals.txt` | the sums of the table above |
| `out_unknown.txt`, `out_zero.txt` | the full output of the tool, file after file (the folder of the repository is cut from the paths) |
| `run_petime.sh`, `count_petime.py` | how it was run and counted |

Run it again (some hours on one core, `4` files side by side):

    bash evidence/petime_v4_20261225/run_petime.sh . /tmp/petime 4
