Raw files of the board demonstration of 2026-11-19 (README, "Board demonstration"): bit `cc9fbbae` on the ZCU104 against four real devices, with the Vivado ILA running.

- `swd_host/`: the chip as SWD debugger, the STM32G474RE of a NUCLEO-G474RE as target. `board_swd_mem_read_during_gui_ila.txt` is the run during the capture; `ila_swdz_gui.csv.xz` the ILA samples; `openocd_stlinkv3_reference.txt` the same registers read by the NUCLEO's own ST-LINK with OpenOCD.
  The bit `ad022a41` runs of the same morning (DPIDR 20 of 20, the loop-mode and SWDIO-unplugged controls) are in [board_swd_host_g474_20261119](../board_swd_host_g474_20261119).
- `usb/`: a PC's USB host (Linux, xHCI behind a hub) enumerates `usb_dev.pe`. `usb10_runs/` holds ten runs, each `configured=True`, and the PC kernel log; `pc_usbmon1_enum.pcap` is the usbmon capture shown in Wireshark.
- `can/`: CAN at 500 kbit/s with the KD240's CAN controller through an SN65HVD230. `board_can_during_gui_ila.txt` (4 tx acked, 3 rx ok, TEC, REC, OVR 0), the KD240's `can0` settings before, during and after, and `kd240_can0_500k.pcap`.
- `eth_tx/`: 20 UDP frames from the 10BASE-T line unit to a PC network card. `board_eth_during_gui_ila.txt`, `pc_tcpdump.log`, `pc_eno1_chip_tx.pcap` (20 frames).
- `bitstream.sha256`, `built_from.txt`: the bit and the commit it was built from.
