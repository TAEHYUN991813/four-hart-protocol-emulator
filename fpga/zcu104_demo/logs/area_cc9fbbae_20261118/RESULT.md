# Board run of the area-reduced RTL bitstream (2026-11-18 16:52 to 17:06)

Bitstream cc9fbbae (MD5 `cc9fbbaed51ccf65747060f458f9c7f3`, SHA-256 `2143fa0d57f77c79...`,
7,099,028 bytes; `02_FPGA_BUILD/zcu104_demo_area_1ea8457/zcu104_demo.bit` on the author's machine,
not in the repository), Vivado 2023.1.1, WNS 5.962 ns, WHS 0.010 ns, built with
`fpga/zcu104_demo/scripts/build.tcl` from the `src/` of `1ea8457` (tree `3f2f637b`; the build read a
copy whose 28 files are byte-equal to that commit's), RTL_REV 0x05.

What differs from the `src/` of this tree (`c74b3267`), by `git diff 1ea8457 a3aed55 -- src`:
- the SRAM control and address input buffers of `a4861cf` in `pe_progmem.v`, `pe_progmem1k.v` and
  `pe_shm.v`; they exist under `PE_DLY_CELLS` only and are wires otherwise, and `build.tcl` leaves
  that define out, so on the FPGA they are wires;
- the two declaration lines of `src/project.v` moved by `a3aed55` (the same circuit: yosys
  equivalence 17,491 of 17,491 `$equiv`, commit message of `a3aed55`);
- `src/config.json`: layer RC estimates and antenna repair settings of the hardening flow, not its
  `VERILOG_DEFINES`, the only part the FPGA build reads.

Board: ZCU104 with the chip at 50 MHz, host script `fpga/zcu104_demo/host/pe_demo.py` on the PS; the KD240 on CAN
(SocketCAN, through a transceiver); the PC network card eno1 for 10BASE-T; the PC xHCI behind a
USB 2.1 hub (1-3.4, chip on port 3) for USB. The bit loaded is named by the folder name and the
board session's record; the logs do not carry the bit hash, and the submitted-chip bit ad022a41
reports the same RTL revision 0x05.

| Check | Result | Files |
|---|---|---|
| load | BIT_OK, chip ID 0x50 | `load.txt` |
| bring-up | 15 PASS, 0 FAIL, 1 SKIP (`board`, not on this pin layer); inside `gpio`, gpi 4 not wired | `bringup.txt` |
| SRAM self test | 10 of 10: March C- and March SS on the program memory and the shared SRAM of each core and on the capture memory, each with the wanted clock count; RESULT mbist PASS | `mbist.txt` |
| CAN 250 kbit/s, chip to KD240 | 50 of 50 frames acknowledged, and the KD240 received the same 50 (IDs and data equal, standard and extended alternating) | `zcu_can.log`, `kd_can.log` |
| CAN, KD240 to chip | 20 of 20 frames received, IDs and data equal; chip TEC 0, REC 0, bus-off 0, OVR 0 | `zcu_can.log`, `kd_can.log` |
| 10BASE-T, chip to PC | `eth2.pcap`: 50 of 50 frames byte-exact, sequence complete (`fpga/zcu104_demo/host/eth_judge.py`: PASS). `eth.pcap` (first run): 49 of 49 byte-exact, the first frame lost while the link came up (sequence FAIL), as on the submitted-chip bit ([f5t_ad022a41_ifaces_20261118](../f5t_ad022a41_ifaces_20261118/RESULT.md)) | `eth*.pcap`, `eth_send*.txt`, `tcpdump*.err` |
| USB low speed, enumeration | 0 of 3 (`configured=False`: a bus reset, then no SETUP from the host). A host-side fault, not the chip (below); measured again on 2026-11-19: 3 of 3 configured ([usb_replug_20261119](../usb_replug_20261119/RESULT.md)) | `usb_1.log` to `usb_3.log`, `usb_f5t_check.log` |

The CAN counts were checked from the logs: the chip's 50 transmit requests, its 50 acknowledged
frames and the KD240's 50 received frames are the same list; the KD240's 20 sent frames and the
chip's 20 received ones are the same list.

## USB 0 of 3: the hub, not the chip

- The kernel log of the PC (`../usb_replug_20261119/kernel_hub_1118_1119.txt`, every line of hub
  1-3.4 from 2026-11-18 14:20 to 2026-11-19 08:45, `journalctl -k`) has no line for the hub or its
  ports between 14:30:03 and 17:07:45. The three runs (16:53 to 16:54) and the check below each
  attached the chip, and the host did not see one connection.
- The same check with the submitted-chip bit ad022a41 at 17:06, which the same host had enumerated
  10 of 10 times at 13:21 to 13:23 ([usb_enum_f5t_20261118](../usb_enum_f5t_20261118/RESULT.md)),
  also gave `configured=False` (`usb_f5t_check.log`). `usb_1.log`, `usb_3.log` and
  `usb_f5t_check.log` are byte-equal: the logs carry no time, and each shows a bus reset and then nothing.
- At 17:07 the board session read `disable=1` on all four ports of hub 1-3.4 in sysfs (its record;
  not kept in a file), and the kernel logged `hub 1-3.4:1.0: hub_ext_port_status failed (err = -71)`
  four times at 17:07:45 to 17:07:54 and four times at 08:02:03 on 2026-11-19.
- Before that, at 14:28, the hub had come back after a disconnect with the chip on port 3 failing
  to enumerate (-71, -32) and a Xilinx JTAG cable (FT2232H) taking port 1; at 14:30 port 1
  logged "Cannot enable. Maybe the USB cable is bad?".
- On 2026-11-19 at 08:45 the cable was plugged in again (the hub came back, the chip on port 1), and
  both bits enumerated 3 of 3 ([usb_replug_20261119](../usb_replug_20261119/RESULT.md)).

## Files (MD5)

| File | MD5 |
|---|---|
| `bringup.txt` | `ee85e40b107a6bbaa989800de49fd4fe` |
| `eth.pcap` | `4265a117f995cb753675ad3a23fd64df` |
| `eth2.pcap` | `71834850b4b9b514e31820e9bce63e24` |
| `eth_send.txt`, `eth_send2.txt` | `8456f212b2828bccc1d53971ff7fe7ed` (both) |
| `kd_can.log` | `3687e13de364df3801fe552b7f35b95c` |
| `load.txt` | `32ee91b98f07f31ba82468ef26d5de73` |
| `mbist.txt` | `70b6d47762010d136b83ec33cdb1ab76` |
| `tcpdump.err` | `b409e5090ae8a8377284d7c2df9ef956` |
| `tcpdump2.err` | `cfaa0d8d54f33f71a34d8bf7e08c1252` |
| `usb_1.log`, `usb_3.log`, `usb_f5t_check.log` | `e545568354ddb8b3bfa57b07d1436d34` (all three) |
| `usb_2.log` | `30abe1d48702e00fd0fec69aab988ce8` |
| `zcu_can.log` | `72c6f9952e338629eb9c952426ff179e` |

The same files, with SHA-256, the bit hashes and a receipt: [evidence/board_area_cc9fbbae_20261118](../../../../evidence/board_area_cc9fbbae_20261118).
