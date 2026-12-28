#!/usr/bin/env python3
# KD240 판 USB 재열거 시험의 칩 쪽 실행기(12-25 usbre_board.py 의 사본): PYNQ mmio 대신 axi_server(JTAG-to-AXI)로 칩을 다루고, 끝에서 래퍼의 detach 대신 se0_hold.pe 로 두 선을 0 으로 잡음
"""usage: usbkd_board.py <images json> idle | run <image> <seconds> | end      (needs axi_server_usb.tcl on 127.0.0.1:$KD_AXI_PORT)
  idle  chip reset and stopped, PADS 0 (the USB and TD pins released by the wrapper); prints RTL_REV and the detach bit
  run   chip reset, the image loaded and read back, line settings as in usbfs_board_pb.py, PADS bit 24 set and hart 0 started:
        the chip's own output enables reach J2-1 (D+) and J2-2 (D-) from its first instruction. Every level on D+/D- is the chip's, the pull-up's
        or the host's. The chip keeps running when this program ends. As usbre_board.py otherwise.
  end   se0_hold.pe drives both lines to 0 (the host sees the device go). The KD240 wrapper has no pin for the ZCU104
        wrapper's detach bit, so the chip does it; the line printed says so."""
import json, os, socket, sys, time
WT = "<work>/07_WT/v4_demo_readme_director_20261225"   # read only: pe_demo.py and pehost of the v4 tree
sys.path.insert(0, WT + "/host"); sys.path.insert(0, WT + "/fpga/zcu104_demo/host")
import pe_demo  # noqa: E402
from pe_demo import R_CTRL, R_PADS, CTRL_DETACH, ID_VALUE  # noqa: E402
PADS_PINS = 1 << 24
STOP = os.path.join(os.environ.get("KD_OUT", os.path.dirname(os.path.abspath(__file__))), "STOP")


class JtagIo:
    def __init__(self, port=int(os.environ.get("KD_AXI_PORT", "25790"))):
        self.s = socket.create_connection(("127.0.0.1", port)); self.f = self.s.makefile("rw")

    def cmd(self, line):
        self.f.write(line + "\n"); self.f.flush(); r = self.f.readline().strip()
        if r.startswith("err") or not r:
            raise RuntimeError("axi server: %r for %r" % (r, line))
        return r

    def rd(self, off):
        return int(self.cmd("rd 0x%X" % off), 16)

    def wr(self, off, value):
        self.cmd("wr 0x%X %d" % (off, value & 0xFFFFFFFF))


def open_kd(io):
    """ID check, pins released, chip reset: what open_chip() of pe_demo does on the ZCU104."""
    if io.rd(pe_demo.R_ID) != ID_VALUE:
        raise SystemExit("AXI ID is not 0x%08X: is the KD240 usbsel bit loaded?" % ID_VALUE)
    io.wr(R_PADS, 0)                             # the pins released before the reset
    chip = pe_demo.DemoChip(pe_demo.DemoPins(io)); chip.hard_reset(50)   # nothing runs, all its pins are released
    chip.p.route_can(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    return chip


def load_run(chip, io, im):
    chip.stop()
    chip.prog_write(im["words"])
    same = list(chip.prog_read(len(im["words"]))) == im["words"]
    chip.xfer([0x46, 0])                        # SU_OWN: hart 0
    chip.xfer([0x02, 0])                        # hart 0 PC 0
    chip.xfer([0x01, 4])                        # soft reset (clears the line settings)
    for c in im["host"]:                        # tools/line_presets.py usb_fs
        chip.xfer(c)
    if not same:
        raise SystemExit("program read back differs, not started")
    io.wr(R_PADS, io.rd(R_PADS) | PADS_PINS)    # stopped, the chip's output enables are 0; from the start of hart 0 they reach the pins, as on the ZCU104
    chip.xfer([0x01, 1])                        # run hart 0
    return same


def main():
    images, mode = json.load(open(sys.argv[1])), sys.argv[2]
    io = JtagIo()
    chip = open_kd(io)

    def detach_bit():
        return 1 if chip.p.io.rd(R_CTRL) & CTRL_DETACH else 0

    def status():
        return " ".join("%02x" % b for b in chip.status_raw(4))

    if mode == "idle":
        chip.stop()
        print("IDLE RTL_REV 0x%02x detach %d PADS 0x%08x STATUS %s" % (chip.status().rtl_rev or 0, detach_bit(), io.rd(R_PADS), status()), flush=True)
    elif mode == "end":
        load_run(chip, io, images["se0_hold"])
        time.sleep(0.3)
        print("DETACHED detach 1 by se0_hold.pe: the chip holds D+ and D- at 0 (the KD240 wrapper has no detach pin); CTRL detach bit %d, STATUS %s" % (
            detach_bit(), status()), flush=True)
    elif mode == "run":
        name, secs = sys.argv[3], float(sys.argv[4])
        im = images[name]
        if detach_bit():
            raise SystemExit("detach bit is set: this run would not be the chip's own")
        load_run(chip, io, im)
        t0 = time.time()
        print("%.3f START %s %d words read back same, detach %d, STATUS %s" % (t0, name, len(im["words"]), detach_bit(), status()), flush=True)
        last, tick = None, 0.0
        while time.time() - t0 < secs:
            if os.path.exists(STOP):
                load_run(chip, io, images["se0_hold"])
                print("%.3f STOPPED by the STOP file, lines held low by se0_hold.pe" % (time.time() - t0), flush=True)
                sys.exit(3)
            cfg, seq = chip.data_read(0x08, 2)
            cur = (cfg, seq // 50)
            now = time.time() - t0
            if now < 5 and now >= tick:             # where the program waits (byte 2 of the status), in the first 5 s
                print("%.3f STATUS %s cfg %d" % (now, status(), cfg), flush=True); tick += 0.5
            if cur != last:
                print("%.3f STATE cfg %d seq %d status %s" % (time.time() - t0, cfg, seq, status()), flush=True)
                last = cur
            time.sleep(0.05)
        cfg, seq = chip.data_read(0x08, 2)
        print("%.3f FINAL cfg %d seq %d late %d detach %d" % (time.time() - t0, cfg, seq, (chip.status_raw(4)[3] >> 3) & 1, detach_bit()), flush=True)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
