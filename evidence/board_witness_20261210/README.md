# Board witness folders of bit `45bdd3f5`, run again on 2026-12-10

The registered board run of 2026-12-08 (`evidence/board_witness`) run again on the ZCU104 with the same bit and the same procedure (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`). Each folder has the run folder as the bench wrote it, `MD5SUMS`, and `REJUDGE`, one command that runs the judge again on the captured data. Run every one:

```sh
for t in evidence/board_witness_20261210/0*/; do (cd $t && printf '%s ' $(basename $t) && bash REJUDGE | tail -1); done
```

## Compared with 2026-12-08

| Test | 2026-12-08 (`evidence/board_witness`) | 2026-12-10 (this folder) | Same |
|---|---|---|---|
| [01_acceptance](01_acceptance) | AXI ID `0x50e0de01`, RTL_REV `0xd`, no read-back fails, 10 ILA probes | AXI ID `0x50e0de01`, RTL_REV `0xd`, no read-back fails, 10 ILA probes | yes |
| [02_sram_selftest](02_sram_selftest) | 3 runs: 10 MBIST lines each, `RESULT mbist PASS`, `RESULT bring-up PASS` | 3 runs: 10 MBIST lines each, `RESULT mbist PASS`, `RESULT bring-up PASS` | yes |
| [03_usb_full_speed](03_usb_full_speed) | `B4E_JUDGE AGREES` (3 runs, configuration 1), `ILA_USBFS AGREES` | `B4E_JUDGE AGREES` (3 runs, configuration 1, 12 Mbit/s, usbhid), `ILA_USBFS AGREES` | yes |
| [04_10base_t_transmit](04_10base_t_transmit) | `ILA_ETH AGREES` for E1, E2, E3 | `ILA_ETH AGREES` for E1, E2, E3 | yes |
| [05_can_500k](05_can_500k) | `CAN_JUDGE AGREES` (RESULT 01:3 81:4, TEC 0, REC 0, KD240 RX 4 TX 3) | the same line; the KD240 driven over its serial console | yes |
| [06_can_error_injection](06_can_error_injection) | `CANINJ AGREES (0 of 28 steps differ)`, KD240 over Ethernet, 250 kbit/s | `CANINJ NOT_JUDGED` (registered judge: the KD240's bus-error counter is printed as a negative number); a supplementary judgment made after the result, with the judge's pattern changed: 0 of 28 steps differ; KD240 over its serial console, 250 kbit/s | not judged |
| [07_stm32f446_swd_jtag](07_stm32f446_swd_jtag) | `F446_JUDGE DIFFERS (49 checks, 2 expectations missing, 3 ... DOC_MISMATCH)` | the same line; `f446.jsonl` and `judge.txt` byte-identical to 2026-12-08 on the second run of the day | yes |

The F446 JTAG-DP and SWD-shift runs of the same sequence (not witness folders on 2026-12-08 either) also matched: the JTAG-DP `f446.jsonl` byte-identical and the SWD-shift summary lines the same. The 10BASE-T judge gave 6 `ILA_ETH AGREES` lines, as on 2026-12-08. The link to the ZCU104 lost no ping during any run. The order of the day, with every step's start and end, is in `records/steps_20261210.log`.

## Conditions that differed from 2026-12-08

- **The CAN-injection run was not judged.** The registered judge's pattern takes digits only, and the KD240 printed its unsigned 32-bit bus-error counter as a signed, negative number (iproute2 5.15; `0xEC14D542`, below 2^32, not a counter that went round). After the result, the pattern was changed to take a minus sign (`bus-off\s+(\d+)\s+(\d+)` to `bus-off\s+(-?\d+)\s+(-?\d+)`; 28 of 28 steps go from not judged to judged); that supplementary judgment finds 0 of 28 steps differing, and the counter's 28 step differences are those of 2026-12-08. It is kept beside the result, not as the result (`06_can_error_injection/rejudge/`). A judge change used for a verdict next time is registered first, as a PREREG amendment.
- **The STM32's debug port keeps state from the session before.** So the first F446 run of the day differs from 2026-12-08 in two fields of one line (`ap_idr_posted`, and `ctrlstat` bit 6, READOK). The expectation for a second run was written down before that run (`07_stm32f446_swd_jtag/PRED_F446_V2_second_20261210.md`), and the second run was byte-identical. That run is the witness; the first is `07_stm32f446_swd_jtag/first_run/`.
- **The KD240 is reached over its serial console.** Its Ethernet port was taken off this bench after 2026-12-08, so both CAN runners read it over the serial console (`records/tool_changes/can500_serial_runner.diff`, `caninj_serial_runner.diff`). The CAN-injection runner's board snapshot was replaced by one that reads the ZCU104 temperatures the same way and records the KD240's `can0` over the serial console (`records/tool_changes/temp_can0_snap.sh`).
- **The KD240's `can0` was set back to its starting state before each CAN test.** It was found ERROR-PASSIVE with REC 129 before the 500 kbit/s test and again before the injection test. Each time it was restarted to ERROR-ACTIVE with REC 0 (496031 bit/s for the first test, 250 kbit/s for the second), and its state was recorded before and after the restart (`records/can0_baseline/`).
- The process lines of the hw_server snapshots in `records/` are cut after the program name, because they held another project's paths.
