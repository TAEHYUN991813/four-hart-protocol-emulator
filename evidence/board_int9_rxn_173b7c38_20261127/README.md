# Board 1, 2026-11-27 evening: the RXN RTL (`45aba6af`, the `src/` of `90786402`) on map `s1m9u`, regression against `82bc7cf2`

Bit `173b7c38`: map `map1c_f446_b1pb_s1m9u` (S1 on J87-8, USB D+ on J87-6, J55-4 undriven), chip tree `45aba6af` (RXN read on
the Protocol Block). Its `src/` is that of `90786402` and `e2c0d85c`. Build: WNS 5.520 ns, WHS 0.015 ns, no critical warning.
Copies of the bench folders of `40_BOARD_EVIDENCE_20261119`; CSVs compressed with xz; `.ila` files are the native ILA archives
written beside each CSV. The ZCU104 fan had been plugged back in at 16:36 (see below); the PL stayed at 67 to 68 C through the run.

The same items as the `82bc7cf2` run of the afternoon ([board_int9_m_82bc7cf2_20261127](../board_int9_m_82bc7cf2_20261127)).
At 17:10 to 17:11, while the F446 JTAG-DP item ran, the user pressed the SWD clock path (breadboard rows 11 to 14, the S3 line)
fully home; nothing was unplugged. The column "press" marks each item as before, during or after that.

| Folder | What | `82bc7cf2` (14:17 to 16:01) | `173b7c38` (16:58 to 17:32) | press |
|---|---|---|---|---|
| `accept_173b7c38_20261127_1658` | bit acceptance | `BIT_ACCEPT PASS` | `BIT_ACCEPT PASS` | before |
| `s1_read_20261127_1700` | S1 known 0, 1 and released | `S1_READS_OK` | `S1_READS_OK` (Yz, Y0, Y1 = 3279, 31, 3279 mV) | before |
| `regress_g5a_173b7c38_20261127_1703` | G5-a on the Protocol Block | `G5A_JUDGE AGREES` | `G5A_JUDGE AGREES` | before |
| `regress_173b7c38_f446_jtag_swd_v2_20261127_1706` | F446 JTAG and SWD host script v2 | `F446_JUDGE DIFFERS` (49 checks, 2 missing, 3 DOC_MISMATCH) | the same | before |
| `regress_173b7c38_f446_jtagdp_20261127_1709` | F446 over JTAG-DP | `JTAGDP_JUDGE INCOMPLETE` (48 checks, 3 missing) | the same; its SWD bit string `swd_gen_h10` is correct | during (the contact may have moved) |
| `regress_173b7c38_f446_swdsh_20261127_1712` | F446 SWD host, short SWCLK high | regression not passed: 0 of 23 sessions (21 + 2), every first failure on transaction 0 | **regression not passed: 17 of 23** (short high 17 of 21: HALF 10 5/6, 20 4/5, 50 5/5, 100 3/5; plain HALF 10 0 of 2); ILA first answer correct (`1100111011100010100000000101110101000`); the failures are scattered in the middle (transactions 1, 2, 12) | after |
| `regress_173b7c38_j87_20261127_1714` | J87 bundle: CAN with the KD240, SWD target, KD240 UART; USB low speed SKIPPED, 10BASE-T transmit skipped | CAN 4 of 4 acknowledged, 3 of 3 received, TEC/REC 0; SWD target DPIDR at 5 of 7 speeds; KD240 UART as before | the same (the UART table is byte for byte the same) | after |
| `b4e_173b7c38_20261127_1720` | USB full speed, 5 runs, PC host | `B4E_JUDGE AGREES`, ILA AGREES | `B4E_JUDGE AGREES` 5 of 5, ILA AGREES | after |
| `b4e_173b7c38_20261127_1754` | USB full speed, 1 run, with the corrected restore (below) | - | `B4E_JUDGE AGREES`, ILA AGREES (turnaround 4.56 bit times), cfg 1, 2001 HID reports in 16 s; restore log `RESTORE_NO_MMIO` | - |

**F446 SWD host:** the same test passed 23 of 23 at 00:26 and at 06:14 (before the rewiring of this day) and 0 of 23 before the
press. After the press it reaches 17 of 23 with a correct first answer, and the failures moved from transaction 0 to the middle.
This supports the hypothesis that the S3 contact had worked loose; it does not establish it, and the path has not fully recovered.
(The S1 jumper was ruled out as the coupling line: S1 is held still by the G474 during the SWD tests.)

## Why the ZCU104 stopped on this day (two causes)

1. **The fan.** The repeated stops of the afternoon came with the PL temperature climbing (90.9 C two minutes after a load,
   101.3 C at five, VCCINT current rising with it). At 16:31 the board's fan plug was found out of its header; it was plugged
   back in at 16:36. From then on the PL stayed at 57 to 69 C under the same loads.
2. **An MMIO on a bit without the chip.** At 17:31, after the last USB run of this regression, the PS stopped again at a normal
   temperature (67.6 C). The pin gate leaves its last health bit (`health_pd`, no AXI slave at the chip's addresses) in the PL,
   and the USB script's exit handler then wrote the chip's detach register over the PS; that access waits for a bus answer that
   never comes. The director reproduced it at 17:40 (health bit by PYNQ, then the same command: 60 s timeout, ssh gone, the
   four A53 cores still running). The stop of 14:28 had the same shape.
   The fix: the USB scripts write the chip only while the PL holds the chip bit (set once the load is confirmed, cleared before
   each gate), and every load chains the chip access after a confirmed load (`download | grep BIT_LOADED && ...`). The 17:54
   run above checked it on the board: `RESTORE_NO_MMIO` in the restore log, no new DOWN in the board guard's log, the PS
   answering afterwards.
