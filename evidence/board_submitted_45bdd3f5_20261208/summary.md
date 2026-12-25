# The submitted design on the ZCU104 (bit 45bdd3f5), 2026-12-08

This is an FPGA emulation of the submitted RTL, not a measurement of a chip. The bit `45bdd3f5` (`bitstream.sha256`) was built from the RTL of `src/` (`RTL_REV` `0x0D`; the Verilog of commit `02469ed2`) in the ZCU104 wrapper of `fpga/zcu104_demo`.
The run was registered before it started (`run/PREREG_6_1_planA_45bdd3f5_20261208.md`, with its OpenTimestamps proof; the USB item in `run/b4e/`), with one prediction: every result the same as the run of the same items on the previous bit `60158602` that morning. Each item's run folder is packed in `packed/`.

| Item | Result | Run |
|---|---|---|
| Acceptance (AXI ID, `RTL_REV`, register read-back, ILA probes) and the SRAM self test with bring-up, 3 times | as predicted: `RTL_REV` 0x0D, MBIST PASS and bring-up PASS 3 of 3 | `accept_*_1427`, `mbist_*_1430` to `_1434` |
| USB full speed on the Protocol Block (a PC's USB host), 3 runs | `B4E_JUDGE AGREES` in 3 runs, and the ILA capture of the first answer agrees with the protocol (`ILA_USBFS AGREES`) | `b4e_pb_*_1454` |
| 10BASE-T transmit, ILA | three captures agree with the frame and pulse rules (`ILA_ETH AGREES`): two 72-byte frames in each order, decoded byte for byte, and a link pulse of 100 ns | `ethtx_pb_*_1447` |
| CAN at 500 kbit/s with the KD240's controller | `CAN_JUDGE AGREES`: the frames both ways, TEC 0, bus-off 0 | `can_*_1501` |
| CAN with errors put in on purpose | `CANINJ AGREES`, 0 of 28 steps differ | `caninj_*_1505` |
| SWD and JTAG reads of an STM32F446 | the chip's records (`f446.jsonl`, `judge.txt`) are byte-identical to those of the previous bit; the judge itself reports `DIFFERS (49 checks, 2 expectations missing, 3 of the differences classified DOC_MISMATCH)` (`run/f446/v2.out`) and, for JTAG-DP, `INCOMPLETE` (3 expectations missing), as on the previous bit | `regress_*_f446_*` |

The network link to the board lost no ping during the run. The 10BASE-T receive and E065 items run on a KD240 bit and were not repeated.
The longer run on the same bit, with its failure, is `board_soak_45bdd3f5_20261208`.

`02469ed2` is a measurement commit with the same `src/` tree (`a5e5cff8`); it is not in the history of the submission repository, where that tree is commit `1b250683`.
