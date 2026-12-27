# Recordings of the chip as a debug target, on real wires

2026-12-27. The submitted circuit (`src/` `8c316b21`, bit `c16c4d8b`, an FPGA emulation at 50 MHz) is the target of a debugger. On the other side of the wires an STM32G474 runs ARM's own probe code, CMSIS-DAP, unchanged. For the recording a small program of ours on the PC ([`run/dap_one.py`](run/dap_one.py)) gave it one command, so that the reset and the read follow each other within the 328 us that Vivado's logic analyzer (ILA) can hold: 16,384 samples, one every 20 ns.

**These recordings are for looking, not for judging.** The run that counts is [another one](../board_dap_c16c4d8b_20261227/README.md), with rules fixed before it.

| File | What it is | What `run/check_dap.py` found | What sigrok reads |
|---|---|---|---|
| [`swd.vcd`](swd.vcd) | SWD: line reset, then one read of the ID register (request `A5`) | line reset of 56 clocks at sample 64; request A5 (DP read 0x0) at sample 6131; ACK OK; data 0BB11477 parity 1 ok; chip drives pad 3 in 3192 of 3192 samples of ACK and data, 0 of 715 of the request; clock period median 1860 ns (538 kHz) | [swd.txt](swd.txt) |
| [`jtag.vcd`](jtag.vcd) | JTAG: reset of the TAP, then one read of the IDCODE | TAP reset (TMS high 5 clocks) at sample 240; IDCODE 4BA00477 (32 bits shifted, Exit1-DR at sample 2065): version 4, part BA00, maker 23B, bit 0 = 1; clock period median 880 ns (1136 kHz) | [jtag.txt](jtag.txt) |

The run that recorded SWD stopped after this recording. The check of the microcontroller's pins found: PA6 is not an input; PA7 is not an input. Our program on the PC had not told ARM's code to let the wires go (`DAP_Disconnect`). So it made no recording of JTAG. We corrected the program (`run/dap_one_jtag.py`), and a second run recorded JTAG; there the check of the pins passed at the end too.

`./read.sh` reads the files again with sigrok, a public program, and compares. The `.vcd` files also open in PulseView and GTKWave. `csv/` holds what Vivado wrote. The pin of the data line (SWDIO, TDO) passes one flip-flop more in the FPGA and arrives one sample late; `run/dap_vcd.py` takes this back. `redactions.tsv` lists the files in which local paths and serial numbers were replaced.
