# USB full speed against a PC host on the FPGA board (prepared 2026-11-23)

This would be the first board run of `firmware/usb_fs.pe` and the full-speed line unit. Until now only the low-speed device `usb_dev.pe` met a PC host ([docs/usb_ls.md](../../../docs/usb_ls.md)); [docs/usb_fs.md](../../../docs/usb_fs.md) says "Simulation only" for full speed.

> - Old line unit (`pe_usb_fs`, chips up to b8d62230): `usbfs_board.py` here, and `host/pe_demo.py eth` for the old 10BASE-T transmitter; neither works on a chip without those units.
> - Protocol Block (any chip): `host/pe_demo_pb.py usb` (`firmware/usb_fs_pb.pe`) and `host/pe_demo_pb.py eth` (`firmware/eth_pb.pe`).

## What the FPGA run can and cannot show

- It can show the following:
  - a real host enumerates the line unit and the firmware at 12 Mb/s;
  - the descriptors arrive byte for byte;
  - the reports come.
- It cannot show the fine edges. On the FPGA a delay tap is a wire, so `dlyr.cal` reads 46, out of range ([docs/dly.md](../../../docs/dly.md), "In any other synthesis than the hardening flow"). The first lines of `usb_fs.pe` then leave the lines off (`fq_off`).
- On the FPGA the pins therefore carry the clock grid: up to 6.67 ns from the ideal one. That is inside the receiver tolerance of a host connected directly or through at most two hubs ([docs/usb_fs.md](../../../docs/usb_fs.md), section 1).
- The fine-edge timing is shown by the post-route SDF simulation of the submitted netlist instead (`test_usb_fs_fw_fine_sdf`, [evidence/usb_fw_fine_20261123](../../../evidence/usb_fw_fine_20261123)).

## Wiring

Use a USB device connector (micro-B, or a cut cable) with short leads, as [docs/usb_fs.md](../../../docs/usb_fs.md) "Demonstration with a Linux host" asks:

| Connector | Through | J55 | Chip pin |
|---|---|---|---|
| D+ | 22 to 27 Ω in series | J55-5 | P0 (`uio[0]`) |
| D- | 22 to 27 Ω in series | J55-7 | P1 (`uio[1]`) |
| D+ (connector side of its series resistor) | 1.5 kΩ | J55-8 | P2 (`uio[2]`), the attach switch; PADS bit 17 makes it an output |
| GND | | GND | |
| VBUS | not connected | | |

- **Take R5 (1.5 kΩ on P1) off.** A pull-up on D- tells the host "low speed".
- The G474 leads on J55-5, -7 and -8 come off for this run. Their stubs would sit on D+ and D-.
- While the firmware loads, `usb_detach` drives J55-5 and J55-7 low (SE0), so the host sees a disconnect. Then the firmware switches the D+ pull-up through P2.

## Run (the director)

1. Load bit `0eeefc8d`.
2. Copy `usbfs_board.py` and `images_usbfs.json` to `~/pe_spis` on the ZCU104, beside `pe_demo.py`. The image is `usb_fs.pe` with the fine-edge lines, 446 words; `asm_usbfs.py` writes it and records the source SHA-256.
3. Plug the connector into a port of the PC, directly or through at most two hubs.
4. On the PC run `python3 drive_usbfs.py <out> 120`. It starts the board script over ssh, waits for the attach and reads sysfs without root: speed, descriptors, HID report descriptor. If `/dev/hidrawN` can be read, it also reads 20 reports. It then saves the kernel log.
5. Run `python3 judge_usbfs.py <out>/usbfs.json`.

`judge_usbfs.py` agrees only when all of the following hold:

- a drand round is recorded;
- the device is found at speed 12;
- the sysfs descriptors equal DEVICE + CONFIG of `test/test_usb_fs.py` byte for byte, and the report descriptor equals REPORT;
- the kernel log names a new full-speed device and shows no enumeration error;
- when reports were read, they count up.

Controls on records made by hand: the unchanged copy AGREES. Each of these DIFFERS:

- speed 1.5;
- one descriptor byte changed;
- a "device descriptor read" error;
- a gap in the report sequence;
- no drand.

A wrong number of arguments exits with 2.

## Where in tomorrow's order

The order of `WIRING_ORDER_20261124.md` (on the work disk), with this run put in after the G474 flash:

1. spi_master_gen on the present wiring (done on 2026-11-23).
2. Flash the G474 with `g474_i2c.bin`.
3. **USB full speed (this run):** take the three G474 leads off J55-5, -7 and -8, take R5 off, and wire the connector as above. No G474 is involved.
4. Wiring B, JTAG: the four J55 leads go to PA14, PA13, PA15 and PB3.
5. Wiring A, I2C, then UART: R5 goes back on P1, because it is the SDA pull-up there.

Putting USB between the flash and wiring B means no lead goes back to where it was, and R5 comes off only for the USB run.
