# board_usb_kd240_f5010159_20261228

A PC uses the submitted circuit (v4, `src/` `8c316b21`), running as an FPGA emulation, as a USB device at 12 Mbit/s. **In each of three runs the PC found the chip and read 2,001 reports in 16 seconds, with none missing.**

- **The chip:** a KD240 board with the firmware `firmware/usb_fs_pb_reenum.pe`. It is a small HID device that sends a counter.
- **The other side:** a Linux PC (xHCI host) behind a hub, with the kernel's own HID driver.
- **The wires:** D+ on J2-1 and D- on J2-2, each through 33 Ohm, with 1.5 kOhm from D+ to 3.3 V.

It ran on 2026-12-28 from 14:40 to 14:44. The script's judge says `USB_REENUM_JUDGE PASS` (`run/judge.txt`).

This is the second registered run of that day. In the first, at 14:26, the PC also found the chip three times and read 2,001 reports each time, and 9 of the 10 items were as expected. The script read the speed and the driver of the new device at a fixed time, and in one of the three it read before the device was there. It now waits up to 30 seconds for the device; the judge is the same.

## What was measured

| Item | Expected | Measured |
|---|---|---|
| M: the chip drives D- alone | reads 1 from the fourth sample on; the PC sees nothing | right |
| C: firmware that leaves the wires alone, 15 s | the PC sees nothing | right |
| R1 to R3: a new full-speed device, `usbhid`, about 2,000 reports | no gap in the counter, no kernel error | 2,001 reports in each run, no gap, no error |
| W: time from the PC's packet to the chip's first answer | 4.24 to 6.12 bit times (USB asks 2 to 6.5) | 4.32 bit times |
| S, E: the 10 ms with both wires low, start and end | clean | right |
| D: the device is gone at the end | yes | yes |
| P: the PC's 16 other USB devices | the same before and after | the same |

From the start of the firmware to the new device the PC took 0.42 to 0.47 seconds (`run/extra_timing.txt`).

## Files

- `run/`: the logs, the PC's kernel lines, the captures inside the FPGA, every report, and the judge's text. The judge gives the same text on this copy (`run/rerun_judge.txt`).
- `tools/`: the scripts, the judge and the firmware images.
- `build/`: the FPGA wrapper, the result of the build, and the two register writes that start the FPGA's clock after power-on. The bit is not copied (`bitstream.sha256`).
- The names of the PC, the JTAG cable, folders and the PC's other devices are replaced by labels (`redactions.tsv`).
