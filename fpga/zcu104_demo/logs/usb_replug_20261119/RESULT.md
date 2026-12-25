# USB low-speed enumeration again, both bits (2026-11-19 08:45 to 08:47)

The 0 of 3 of the area-reduced bit on 2026-11-18 ([area_cc9fbbae_20261118](../area_cc9fbbae_20261118/RESULT.md))
came with hub 1-3.4 out of service. On 2026-11-19 at 08:45 the USB cable was plugged in again: the
hub came back and the chip is now on its port 1 (1-3.4.1). Then three runs with each bit:
- ad022a41: the submitted-chip RTL (chip src `e0716a4`, as in [usb_enum_f5t_20261118](../usb_enum_f5t_20261118/RESULT.md)),
  `02_FPGA_BUILD/zcu104_demo_mbloc2kw_e0716a4/zcu104_demo.bit`, MD5 `ad022a412dd9e3d56a4e9d14466ea426`;
- cc9fbbae: the area-reduced RTL `1ea8457` (what it differs in from `src/` of this tree: [area_cc9fbbae_20261118](../area_cc9fbbae_20261118/RESULT.md)),
  `02_FPGA_BUILD/zcu104_demo_area_1ea8457/zcu104_demo.bit`, MD5 `cc9fbbaed51ccf65747060f458f9c7f3`.

Firmware usb_dev on hart 0, PS feeder `fpga/zcu104_demo/host/pe_demo.py usb`, the breadboard of
usb_enum_f5t_20261118 (series resistors, D- pull-up, capacitors). Each run: detach, firmware load,
re-attach. `<bit>_<n>.log` is the chip side; `kernel_0844_0856.txt` is the PC kernel log of 08:44 to
08:56 (`journalctl -k`, host name removed).

| Bit | Run | Chip side | PC kernel |
|---|---|---|---|
| ad022a41 | 1 | address 38, descriptors, configuration 1: `configured=True` | 08:45:33 device 99, "New USB device found, idVendor=1209, idProduct=0001", "PE chip USB LS demo" |
| ad022a41 | 2 | address 39, configuration descriptor (18 bytes) cut, bus reset; address 40, all descriptors, `configured=True` | 08:45:51 device 100 "can't read configurations, error -32", then device 101 found, the host's own retry |
| ad022a41 | 3 | address 41, `configured=True` | 08:46:08 device 102 found |
| cc9fbbae | 1 | address 42, `configured=True` | 08:46:30 device 103 found |
| cc9fbbae | 2 | address 43, `configured=True` | 08:46:47 device 104 found |
| cc9fbbae | 3 | address 44, `configured=True` | 08:47:04 device 105 found |

Result: ad022a41 3 of 3 configured (one after the host's retry), cc9fbbae 3 of 3 configured. Six
"New USB device found 1209:0001" lines in the kernel log, one per run, and seven addresses (38 to 44)
on the chip side for the seven devices the kernel numbered (99 to 105, 100 the failed one); the runs
and kernel lines are paired by order and time. Not counted: the -71 and -32 errors at 08:45:23 to
08:45:26, right after the cable went in, before usb_dev was loaded for run 1 (the board session had
the SWD target firmware on the chip then; its record).

"poke ... not applied" lines are in passing runs as well; as in usb_enum_f5t_20261118 they point at
the Python feeder's timing on the PS (about 6 us per access), not yet separated from the chip.

`kernel_hub_1118_1119.txt`: every kernel line of hub 1-3.4 from 2026-11-18 14:20 to 2026-11-19 08:45
(`journalctl -k`, host name removed), the record of why the runs of 2026-11-18 16:53 to 17:06 got no
connection: no line between 14:30:03 and 17:07:45, then `hub_ext_port_status failed (err = -71)`
four times at 17:07 and four times at 08:02 on 2026-11-19 ([area_cc9fbbae_20261118](../area_cc9fbbae_20261118/RESULT.md)).

## Files (MD5)

| File | MD5 |
|---|---|
| `f5t_ad022a41_1.log` | `02f7a32f3aaa425714428affa2259495` |
| `f5t_ad022a41_2.log` | `7f086897eb559f8778d08c08193765bf` |
| `f5t_ad022a41_3.log` | `f50810215bc13991e844c5a6d05ed19c` |
| `area_cc9fbbae_1.log` | `3a312f727389c706362554471bb3e4b6` |
| `area_cc9fbbae_2.log` | `5c4bd736e5f048bd750b4387c6f5bf44` |
| `area_cc9fbbae_3.log` | `8ad0bd6e4f2f2bb795902dd0f588311f` |
| `kernel_0844_0856.txt` | `30b565cb1dd55749c65b7e039a79d63a` |
| `kernel_hub_1118_1119.txt` | `34705d1f1c14cfc7ae9095db8948cd3e` |

The six chip-side logs are byte-equal to the board session's originals. The same files, with SHA-256,
the bit hashes and a receipt: [evidence/board_usb_replug_20261119](../../../../evidence/board_usb_replug_20261119).
