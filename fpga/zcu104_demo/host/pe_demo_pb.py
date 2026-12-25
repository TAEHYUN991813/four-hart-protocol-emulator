#!/usr/bin/env python3
# ZCU104 PS 에서 범용 Protocol Block 펌웨어(usb_fs_pb.pe, eth_pb.pe)로 USB FS 장치와 10BASE-T 송신을 돌리는 시연 명령(옛 pe_demo.py 의 eth, usb 명령을 대신함)
"""Run on the ZCU104 (PYNQ, Python 3.6) as root, next to pe_demo.py, pe_demo_preset.py and host/pehost.

    sudo env PE_PRESET=1 python3 pe_demo_pb.py usb <images.json> [seconds]
        usb_fs_pb.pe (key "usb_fs_pb": words, host) on preset 1 (P0 D+, P1 D-): SE0 while it loads,
        then attach; prints the configuration value (data 0x08) and the report number (0x09).
    sudo env PE_PRESET=<p> python3 pe_demo_pb.py eth <eth_image.json> [count] [gap] [pulses]
        eth_pb.pe (words, hart1, line, frames) on hart 1, link pulses unless pulses is 0: the ARP request once, then
        the "count" frame count times. Preset 5 keeps P4/P5 inside the chip (ILA only); only a map
        that puts P4/P5 on pins (the ETH-A bit, preset 7) sends them to a NIC.
The order of the writes is that of the tests (test_usb_fs UsbPB.start, test_eth_pb PbEth.boot); the
images are those of the board runs of 2026-11-30 (usb_fs_pb: the words of firmware/usb_fs_pb.pe and the
tools/line_presets.py usb_fs commands; eth_pb: firmware/eth_pb.pe, hart 1 at 512, the line settings and two
frames, arp and count, as ETH_W/ETH_TX commands). Neither command writes ETH_CFG bits 0, 1 or 4 or ETH_RXC.
"""
import json
import sys
import time

from pe_demo_preset import open_chip  # applies PE_PRESET (PADS[23:20]) and keeps it


def status(chip):
    return " ".join("%02x" % b for b in chip.status_raw(4))


def cmd_usb(path, seconds=20.0):
    im = json.load(open(path))["usb_fs_pb"]
    chip = open_chip(); chip.p.route_can(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.p.usb_detach(True)                  # SE0 while the firmware loads
    chip.stop()
    chip.prog_write(im["words"])
    chip.xfer([0x46, 0])                     # SU_OWN: hart 0
    chip.xfer([0x02, 0])                     # hart 0 PC 0
    chip.xfer([0x01, 4])                     # soft reset (clears the line settings)
    for c in im["host"]:                     # tools/line_presets.py usb_fs: ETH_CFG (0x42, 4e name UNIT_CFG) 0, LINE_W from setting 0
        chip.xfer(c)
    chip.xfer([0x01, 1])                     # run hart 0
    print("usb_fs_pb loaded, %d words, STATUS %s" % (len(im["words"]), status(chip)), flush=True)
    time.sleep(0.5)
    t0 = time.time()
    chip.p.usb_detach(False)
    last = None
    while time.time() - t0 < seconds:
        cfg, seq = chip.data_read(0x08, 2)
        if (cfg, seq // 50) != last:    # seq: the report number
            print("%.3f STATE cfg %d seq %d status %s" % (time.time() - t0, cfg, seq, status(chip)), flush=True)
            last = (cfg, seq // 50)
        time.sleep(0.05)
    cfg, seq = chip.data_read(0x08, 2)
    print("%.3f FINAL cfg %d seq %d late %d" % (time.time() - t0, cfg, seq, (chip.status_raw(4)[3] >> 3) & 1), flush=True)
    chip.p.usb_detach(True)
    time.sleep(0.2)
    chip.stop()
    print("detached", flush=True)


def send(chip, f):
    chip.xfer(f["wr"]); chip.xfer(f["tx"])
    t1 = time.time()
    while time.time() - t1 < 0.5 and chip.status_raw(4)[0] & 0x08:   # STATUS byte 0 bit 3, as eth_pb_board.py waits
        time.sleep(0.001)


def cmd_eth(path, count=20, gap=0.5, pulses=1):
    im = json.load(open(path))
    frames = {f["name"]: f for f in im["frames"]}
    chip = open_chip(); chip.p.route_can(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.stop()
    chip.xfer([0x12, 0x18, pulses & 1] + [0] * 6)   # DATA_W 0x18: CFG bit 0 link pulses, MAC filter off
    chip.xfer([0x46, 1])                     # SU_OWN 1: hart 1 owns the Protocol Block
    chip.prog_write(im["words"])
    chip.start1(im["hart1"])
    chip.soft_reset()
    chip.run(2)
    t0 = time.time()
    while time.time() - t0 < 2 and not chip.status_raw(4)[0] & 0x80:
        time.sleep(0.01)
    for c in im["line"]:                     # host line settings (test_eth_pb.line_settings(fcs=True))
        chip.xfer(c)
    print("eth_pb running, STATUS %s" % status(chip), flush=True)
    time.sleep(1.0 if pulses else 0.3)       # link pulses only, so the NIC can see a link first
    send(chip, frames["arp"])
    print("sent arp, STATUS %s" % status(chip), flush=True)
    for n in range(count):
        time.sleep(gap)
        send(chip, frames["count"])
        print("sent count #%d, STATUS %s" % (n, status(chip)), flush=True)
    chip.stop()


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "usb":
        cmd_usb(a[1], float(a[2]) if len(a) > 2 else 20.0)
    elif len(a) >= 2 and a[0] == "eth":
        cmd_eth(a[1], int(a[2]) if len(a) > 2 else 20, float(a[3]) if len(a) > 3 else 0.5, int(a[4]) if len(a) > 4 else 1)
    else:
        raise SystemExit(__doc__)
