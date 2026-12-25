# Retest of the submitted bit against real devices (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`, the submitted RTL with the shift unit; `bitstream.sha256`, `built_from.txt`) on the ZCU104, after the user rewired the board on 2026-11-23 (a second rewiring at 10:37 KST for SWD and 10BASE-T). Run by the director's session. `pads_reset.txt`: the PADS register at its default and the chip ID read before the runs.

## USB: PASS, 10 of 10 at 15 s per run (the first batch at 6 s: 9 of 10)

`usb/usb_host.txt`: `pe_demo.py usb` with `usb_dev.pe` from the current `images_demo.json` (MD5 `169bdf45`). A PC's USB host:
1. reset the bus twice;
2. set address 19;
3. read the device, configuration and string descriptors;
4. set configuration 1 (`RESULT configured=True`).

Then `pe_demo.py usb` was repeated, with the chip loaded again for each run (finished 09:42 and 09:45 KST).

- **15 s per run, 10 of 10 configured** (`usb/usb_repeat10_15s.txt`, one log per run in `usb/repeat15/run1.txt` to `run10.txt`). Each run went through the 9 setup packets above to `CONFIGURED`. This is the same form as the 10 of 10 of bit `cc9fbbae` on 2026-11-19.
- **The first batch, with 6 s per run: 9 of 10** (`usb/usb_repeat10_6s.txt`).
  - Run 2 ended with `configured=False`: the enumeration did not finish within the 6 s.
  - Why is not known; that batch kept no per-run log.
  - Its column of new `1209:0001` lines in the PC's kernel log cannot judge single runs: the kernel's clock and the PC's clock differ.

`usb/usb_dmesg.txt`: the PC's kernel log of the same enumeration (09:22:17 KST): a low-speed device `1209:0001`, `PE chip USB LS demo`, `Jane Street PE`. `usb/dmesg_before.txt` and `usb/pc_time_before.txt` mark where the log starts.

**ILA, 10:13 KST** (`usb/ila/`). A Vivado ILA capture of one more enumeration (`board_usb_during_gui_ila.txt`: configured, address 50), 16,384 samples at 50 MHz, trigger when the chip starts to drive the lines (`pad_oe[2]` = 1, sample 12000).
- **Run:** `sudo python3 pe_demo.py usb images_demo.json 15` on the ZCU104.
- **Decoded** (`decode_usb.txt`, from `ila_usb_gui.csv.xz`): the host's SETUP `2d 00 10`, then DATA0 `c3 00 05 32 00 00 00 00 00 ee e6`, a SET_ADDRESS to 0x32 = 50; the chip answers ACK `d2`.
- **Figures:** the first GUI screen at capture time (`gui_vivado_hw_ila_usb_first.png`); the saved data (`hw_ila_data_usb.ila.xz`) reopened in the GUI, whole (`02_...`) and three zooms (`03_...` to `05_...`); `01_overview_whole_with_zoom_boxes_en.png` and `_ko.png` join them with boxes made by `docs/board/src/make_ila_overview.py` (argument `reopened`).

## CAN: PASS at 250 and 500 kbit/s with `can_sp.py`

The chip ran `can_gen.pe` of this tree (the `can_gen` of `images_demo.json` MD5 `169bdf45`, 512 words, equal to `firmware/can_gen.pe` MD5 `1ce65447` assembled), against the KD240's SocketCAN controller.

Both runs used `fpga/zcu104_demo/host/can_sp.py` on the ZCU104 (the copy run was byte for byte the file of this tree) and `kd_can.py` on the KD240.

| Run | Chip to KD240 | KD240 to chip | Errors |
|---|---|---|---|
| 250 kbit/s (`can/board_can_250_cansp.txt`, `can/kd240_kd_can_250_cansp.log`) | 4 frames, all acked; the KD240 received the 4 (`RESULT rx=4`) | 3 of 3 recorded right | TEC 0, REC 0, OVR 0 |
| 500 kbit/s (`can/board_can_500_cansp.txt`, `can/kd240_kd_can_500_cansp.log`) | 4 of 4 acked; KD240 `rx=4` | 3 of 3 | TEC 0, REC 0, OVR 0 |

The chip sent standard and extended identifiers with 8 data bytes, and the KD240 sent 8, 3 and 0 data bytes. `can/kd240_can0_restored.txt`: the KD240's controller after the runs, set back to 250 kbit/s at sample point 0.8, error active, both error counts 0.

**ILA, 10:06 KST** (`can/ila/`). A Vivado ILA capture of one more frame at 500 kbit/s (`board_can500_during_gui_ila.txt`: acked, TEC 0, REC 0), 100 samples per bit, trigger at the chip's SOF (`pad_in[4]` = 0, sample 1000).
- **Run:** `sudo python3 pe_demo.py can images_demo.json 3 500 100:0123456789ABCDEF` with the `pe_demo.py` of `a60d9d0` on the ZCU104; the KD240's can0 at 500 kbit/s (the controller makes 496,031 bit/s), sample point 0.857, set back after the test (about 10:20 KST) to its usual 250 kbit/s, sample point 0.8.
- **Decoded** (`decode_can500.txt`, from `ila_can500_gui.csv.xz`, stuff bits removed): the chip's TXD and the bus both carry ID 0x100, DLC 8, data `01 23 45 67 89 AB CD EF`, CRC 0x1C4A. The CRC-15 computed over SOF to data is 0x1C4A (checked again for this summary).
- **ACK slot:** recessive (1) on the chip's TXD and dominant (0) on the bus, so the KD240 acknowledged.
- **Figures:** the first GUI screen, the saved data (`hw_ila_data_can500.ila.xz`) reopened whole and in three zooms (SOF, identifier and control; data; CRC, ACK and EOF), and the joined `01_overview_*` figures in English and Korean.

## SWD: PASS, 20 of 20

After the second rewiring, `swd_host.pe` on the chip read an STM32G474 (NUCLEO-G474RE) over SWD: SWCLK on chip P0 (J55-5 to PA14), SWDIO on P1 (J55-7 to PA13).

- **DPIDR, 20 runs:** `swd/swd_dpidr20.txt` (`swd_host_run.py`), DPIDR 0x2BA01477, ACK OK and the parity bit right in each, `RESULT 20/20`.
- **Memory read:** `swd/swd_mem_read.txt` (`swd_mem_read.py`). After the JTAG-to-SWD sequence and the debug power-up through the DP, the chip read CPUID 0x410FC241 (Cortex-M4 r0p1) and DBGMCU_IDCODE 0x20036469 (DEV_ID 0x469) through the MEM-AP.
- **ILA, 10:38 KST** (`swd/ila/`): one DPIDR read (`board_swd_during_gui_ila.txt`, 1 of 1), 40 samples per SWCLK period (1.25 MHz), trigger SWDIO low while the chip drives P0 to P2 (`pad_in[3]` = 0, `pad_oe` = 07, sample 1000).
  - Decoded (`decode_swd.txt`, from `ila_swd_gui.csv.xz`): the request `10100101` (start, DP, read, address 0 = DPIDR, parity, stop, park), the turnaround, ACK `100` = OK, the data 0x2BA01477 and its parity bit 0, the even parity of the data (checked again for this summary).
  - The zoom Z1 starts at sample 665, 27 samples after the SWCLK rise of the start bit (639), so the start bit's rise is in Z2, not in Z1.
  - Figures as for USB and CAN: the first GUI screen, the saved data (`hw_ila_data_swd.ila.xz`) reopened whole and in three zooms, and the joined `01_overview_*` figures.

## 10BASE-T transmit: PASS, 20 of 20 with the link up

`pe_demo.py eth 20` on the ZCU104 sent 20 UDP broadcasts (`PE chip 10BASE-T #0000` to `#0019`, 64-byte frames, one every 0.5 s) to the PC's network card `eno1`, twice. The PC recorded them with `tcpdump`.

| Run | Board | PC | Note |
|---|---|---|---|
| 1 (`eth/board_eth_send.txt`, `eth/pc_eno1_chip.pcap`, `eth/tcpdump.out`) | 20 sent | 19 captured, `#0001` to `#0019` | `eth/pc_eno1_before.txt`: `eno1` had no carrier at the start (`NO-CARRIER`, state DOWN); the first frame went while the link came up. RX errors 0 before and after (`eth/pc_eno1_after.txt`). |
| 2 (`eth/board_eth_send_run2.txt`, `eth/pc_eno1_chip_run2.pcap`, `eth/tcpdump_run2.out`) | 20 sent | 20 captured, `#0000` to `#0019` | the link up from the start |

The CRC-32 of the first frame of run 2 (64 bytes from the pcap, without the FCS; on the wire 64 bytes and the 4-byte FCS) is 0x422F80DE, the FCS that the ILA decode reads (checked again for this summary).

- **ILA, 10:46 KST** (`eth/ila/`): the first frame of one more run (`board_eth_during_gui_ila.txt`), 5 samples per bit (10 Mbit/s Manchester at 50 MHz), trigger TD- high (`pad_in[1]` = 1, sample 500).
  - Decoded (`decode_eth.txt`, from `ila_eth_gui.csv.xz`, TD+ = `pad_in[0]`, TD- = `pad_in[1]`): preamble 7 x `55`, SFD `d5`, destination broadcast, source `02:00:00:00:00:01`, IPv4 UDP <private address>:9999 to 255.255.255.255:9999, payload `PE chip 10BASE-T #0000`, 64 frame bytes, FCS 0x422F80DE equal to the CRC-32 over them; then TP_IDL.
  - Figures: the first GUI screen, the saved data (`hw_ila_data_eth.ila.xz`) reopened whole (one frame), preamble start and frame end, and the joined `01_overview_*` figures.

## The failed runs before, and their cause

The first CAN runs used `pe_demo.py can` with the same image.

| Run | KD240 sample point | Chip's frames | KD240 | Chip's counters |
|---|---|---|---|---|
| `can/board_can_250.txt.xz` | 0.8 | 9,397 ack errors and 9 bit errors | received nothing (`can/kd240_kd_can_250.log`); went error passive with REC 128 (`can/kd240_can0_after.txt`) | TEC 128, OVR 255 |
| `can/board_can_250_sp68.txt.xz` | 0.68 | 9,455 ack errors and 1 bit error | received nothing (`can/kd240_kd_can_250_sp68.log`) | TEC 128, OVR 255 |

The same wiring and bit with the board's earlier image (`can/old_images_demo_1de4b9e2.json`, whose `can_gen` is the `can_gen.pe` of `5bce2b8`, 2026-11-12) passed through `pe_demo.py can`: 2 of 2 acked and 1 of 1 received (`can/board_can_250_oldimg.txt`, `can/kd240_oldimg.log`). `can/new_images_demo_169bdf45.json` is the current image; it differs from the old one in `can_gen` only.

**Cause:** `can_settings()` of `pe_demo.py` still wrote the 19-byte settings of `can_gen.pe` before `d5d2341` (2026-11-18). The current firmware reads TT1 as SP - 3 and a new TT2 = BIT - SP - 8 at data memory 24 and 25. The old writer put RST - 2 in TT1 and nothing in TT2, so the chip timed its transmitted bits wrongly. `docs/can.md` said so since 2026-11-18, and `can_sp.py` writes the new layout. The firmware and the RTL were not at fault. The simulation builds its own settings in the new layout, so it did not show the mismatch. `pe_demo.py` writes the new layout since `a60d9d0` (`docs/can.md`, section on the earlier board runs).

**The fixed `pe_demo.py` on the board** (`a60d9d0`, 09:36 KST; `can/board_can_250_pedemo_a60d9d0.txt`, `can/kd240_kd_can_250_pedemo_a60d9d0.log`): `pe_demo.py can` with the same image at 250 kbit/s, the KD240 at its usual sample point 0.8. The chip's 2 frames were acked and the KD240 received both (`rx=2`); the KD240's frame was recorded right (1 of 1). TEC 0, REC 0, OVR 0.
