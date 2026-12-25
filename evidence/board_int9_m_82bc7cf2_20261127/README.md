# Board 1, 2026-11-27 afternoon: the published RTL (`10a3853f`) on map `s1m9u`, and its ILA regression (stopped after three items, finished after a power cycle)

Bit `82bc7cf2`: map `map1c_f446_b1pb_s1m9u` (S1 on J87-8, USB D+ on J87-6, J55-4 undriven), chip tree `10a3853f` (the merge of
`int9_line` and `mem512` this branch publishes; its `src/` is that of `a456e9f8`). Copies of the bench folders of
`40_BOARD_EVIDENCE_20261119`; CSVs compressed with xz; `.ila` files are the native ILA archives written beside each CSV.

| Folder | What | Verdict |
|---|---|---|
| `accept_82bc7cf2_20261127_1417` | bit acceptance: PS load, AXI ID, STATUS, memories, ILA hub | `BIT_ACCEPT PASS` |
| `b4e_82bc7cf2_20261127_1419` | USB full speed (board bundle 4e, `usb_fs`, on the dedicated `pe_usb_fs`), `usb_fs.pe` of this tree with its FINE_PRE lines (on the FPGA the delay lines are wires, so the fine edges stay off), 5 runs, PC host | `B4E_JUDGE AGREES`, ILA AGREES (turnaround 4.56 bit times to the first K; the prediction of this tree 4.24 to 6.12) |
| `s1_read_20261127_1447` | S1 known 0, 1 and released from an STM32G474 pin | `S1_READS_OK` |
| `regress_g5a_82bc7cf2_20261127_1450` | G5-a, edge learning and Manchester classify on the Protocol Block (P6 reads S0) | `G5A_JUDGE AGREES` |
| `regress_82bc7cf2_f446_jtag_swd_v2_20261127_1453` | F446 JTAG and SWD host script v2 | `F446_JUDGE DIFFERS` (49 checks, 2 expectations missing, 3 of the differences DOC_MISMATCH), the same pattern as its 2026-11-26 runs: the debug TAP's IDCODE `0x4BA00477` reads right at both clock rates; the boundary-scan TAP's IDCODE differs from the manual's value (DOC_MISMATCH); the SWD part of this script read no DPIDR (ACK 5 or 7, also after one retry) |

| `regress_82bc7cf2_f446_jtagdp_20261127_1529` | F446 over JTAG-DP | `JTAGDP_JUDGE INCOMPLETE` (48 checks, 3 expectations missing), as on 2026-11-26 |
| `regress_82bc7cf2_f446_swdsh_20261127_1532` | F446 SWD host, firmware with short SWCLK high (`swdsh`) | **regression not passed**: 0 of 21 sessions, ILA bit string `1100111111000101000000001011101010011` = NO MODEL (it passed 23 of 23 at 00:26 and at 06:14, before the rewiring of this day) |
| `regress_b5e3a119_f446_swdsh_20261127_1555` | the same F446 SWD host test with bit `b5e3a119` (map `s1m9`, RTL `d03e8749`), which passed 23 of 23 at 06:14 before the rewiring; USB cable unplugged at the PC (this bit drives J87-6 as TD+) | **not passed**: 0 sessions at every rate, NO MODEL (`1100111111000110000000111111001111111`, first difference at bit 7 as with `82bc7cf2`) |
| `regress_82bc7cf2_j87_20261127_1535` | J87 bundle: CAN at 500 kbit/s with the KD240, SWD target (the chip as target of an ST-Link), KD240 UART; USB low speed SKIPPED (usbfs wiring, J55-4 input damaged), 10BASE-T transmit skipped (off since 2026-11-26) | CAN 4 of 4 acknowledged, 3 of 3 received, TEC/REC 0; SWD target DPIDR `0x1ba01477` at 5 of 7 speeds; KD240 UART both ways right at three rates except KD240 -> chip at the fastest (4 of 6 bytes), the same as before |

**F446 SWD host: provisional hypothesis, waiting for its test (not a result).** The FPGA side of the capture (SWCLK, host bits, turnaround,
the target's reply delay) is the same as at 06:14; the target's bits are the correct ones with one extra SWCLK edge counted at two of
its SWDIO 1 -> 0 changes (bits 7 and 34), the pattern of 2026-11-26. The new S1 jumper 27j -> 9j lies over rows 10 to 26 of the
breadboard, across the SWCLK row 11 and row 14. The 06:14 bit on today's wiring (15:55) failed the same way, so a difference of the bits is ruled out; confirming a wiring cause needs the jumper moved or shaken while the test runs (not done yet). That capture is not fully explained by extra edges alone (first difference at bit 7 as before, five bits left with up to three extra edges).
USB host activity was nil during the failing runs (the PC had given up enumerating at 14:28), so coupling from the USB lines is
unlikely. `swdsh_degrade_analysis_ko.md` holds the analysis.

**The regression stopped after three items, then finished.** During the F446 run (14:53 to 14:55) the ZCU104 stopped answering, its JTAG chain
included ("DR shift through all ones"), and it could not be recovered without a power cycle. After the user power-cycled the
board (about 15:22) the three remaining items ran (15:29 to 15:42, no stop in that time, ping every 20 s). Candidates noted, not established: the board's state after
earlier JTAG loads of bits while Linux ran (four PS stops on this day followed one); the ZCU104's JTAG USB and the
breadboard USB cable share one PC hub (ports 3 and 2 of hub 1-3.2), whose port 2 was power-cycled twice by the PC on
this day.

## Figures (`figures/`)

- `*_ila_en.png`, `*_ila_ko.png`: the saved ILA archives reopened in Vivado 2023.1 Hardware Manager without the board
  (`read_hw_ila_data`, `display_hw_ila_data`), the whole capture and zoomed views pasted unchanged by
  `docs/board/src/make_ila_overview.py` (mode `reopened`); only red boxes and labels are added, the Tcl console is blurred
  (it shows local paths). `captures/` holds the screens. Two zoom panels (G5-a Z2) were given their sample range by
  eye because the tool's ruler reading added 1,000 (`compose.py`, `FIX`); the other ranges come from the ruler reading.
  The SWD figure is not used in the documents because this run's SWD part failed.
- `usb_en.png`, `usb_ko.png`: the USB packet redrawn from the CSV (no `.ila` was saved for that run) with
  `fig-waveform` (`usb_*.yaml`).
