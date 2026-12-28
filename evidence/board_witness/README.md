# Board witness folders of bit `45bdd3f5`

One folder per test of the registered board run of the submitted RTL on the ZCU104 (2026-12-08). Each holds the run folder as the bench wrote it (input, capture, judge output), `MD5SUMS`, and `REJUDGE`, one command that runs the judge again on the captured data. Nothing here was run on the board again. Run every one:

```sh
for t in evidence/board_witness/0*/; do (cd $t && printf '%s ' $(basename $t) && bash REJUDGE | tail -1); done
```

The soak of the same bit, which ended after 31 minutes, is in `evidence/board_soak_45bdd3f5_20261208`; the SWD-shift record compared with the morning bit is in `evidence/board_submitted_45bdd3f5_20261208` (packed, `regress_45bdd3f5_f446_swdsh_*`).

| Folder | Test |
|---|---|
| [01_acceptance](01_acceptance) | Acceptance: AXI ID, RTL_REV, register read-back of the data and program memories, ILA probes |
| [02_sram_selftest](02_sram_selftest) | SRAM self test (MBIST, March C- and March SS on the five SRAMs) with the bring-up checks, 3 runs |
| [03_usb_full_speed](03_usb_full_speed) | USB full speed on the Protocol Block, enumerated by a PC's USB host, 3 runs, with the ILA capture of the first answer |
| [04_10base_t_transmit](04_10base_t_transmit) | 10BASE-T transmit from the Protocol Block, three ILA captures: two 72-byte frames in each order and a link pulse |
| [05_can_500k](05_can_500k) | CAN 2.0 at 500 kbit/s between the chip and the KD240's CAN controller, both ways |
| [06_can_error_injection](06_can_error_injection) | CAN with errors put in on purpose: 28 steps, each compared with the controller's error state the CAN specification gives |
| [07_stm32f446_swd_jtag](07_stm32f446_swd_jtag) | SWD and JTAG reads of an STM32F446 by the chip, with ILA captures of both buses |
