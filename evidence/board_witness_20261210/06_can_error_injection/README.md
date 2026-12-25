# 06_can_error_injection

CAN with errors put in on purpose: 28 steps, each compared with the controller's error state the CAN specification gives, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-10, the procedure registered on 2026-12-08 run again on the same bit (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`); compared with `evidence/board_witness/06_can_error_injection` in `../README.md`.

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | the KD240's CAN controller: REC, TEC, state per step in run1/03_logs |
| Judge | run1/05_scripts/judge_can_inject.py with the plan (it writes 03_logs/judge.txt, so it runs on a copy) |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `caninj_45bdd3f5_20261210_2026` as the bench wrote it. The KD240 was read over its serial console (its Ethernet port is no longer on this bench); the KD240 ran at 250 kbit/s (sample point 0.800), as on 2026-12-08, so the chip used 100 ticks a bit.
- **Verdict: `CANINJ NOT_JUDGED kd240_base.txt unreadable`**, from the registered judge (`run1/05_scripts/judge_can_inject.py`; last line of `run1/03_logs/run.txt`, no `judge.txt` written). This is the result of this run.
- Why: the KD240's `bus-errors` counter is printed negative (`-334179006` in `kd240_base.txt`), and the judge's pattern takes digits only. The counter is the kernel's unsigned 32-bit `bus_error`; iproute2 5.15 on the KD240 prints it as a signed number, in the text and in its JSON (`"bus_error":-334178983` after the run). As unsigned it is `3960788290` (`0xEC14D542`), below 2^32: a value shown signed, not a counter that went round 2^32 during the run. `rejudge/bus_errors.tsv` lists, for the base and each of the 28 steps, the printed value, the unsigned value, its hex, and the step difference (later minus earlier, mod 2^32) next to the same difference on 2026-12-08: the 28 differences are the same (0 or 1 each). The plan registered no expectation for this counter; the judge shows it per step and does not judge it.
- Pattern change, after the result was seen: `bus-off\s+(\d+)\s+(\d+)` became `bus-off\s+(-?\d+)\s+(-?\d+)` (restart and bus-error fields; `rejudge/judge_can_inject.diff`). On the same logs, 29 of 29 KD240 reads (the base and 28 steps) go from unreadable to read, so 28 of 28 steps go from not judged to judged.
- **Supplementary judgment made after the result (not the result of the run):** `rejudge/judge_can_inject.py`, the judge with that pattern, gives `CANINJ AGREES (0 of 28 steps differ)` on a copy of `run1/` (`rejudge/judge.txt`). `rejudge/selftest.sh` runs both judges on the 2026-12-08 record with every `bus-errors` value lowered by 2^31 (`rejudge/fixture_1208_negative/`, step differences unchanged): the registered judge gives `NOT_JUDGED`, the changed one every step line and the verdict of 2026-12-08.
- A judge change used for a verdict next time is registered first, as an amendment to the PREREG, before the run.

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the registered judge gives the `NOT_JUDGED` line the bench recorded, the changed judge gives `rejudge/judge.txt` (the supplementary judgment), and the self test passes.
